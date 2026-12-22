from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_issue_api import P6_ISSUE_API_VERSION, P6IssueAPI
from construction_pm.p6_issue_repository import (
    P6IssuePersistenceError,
    P6Issue,
    SQLiteP6IssueRepository,
)
from construction_pm.tracking_layout import TrackingLayoutError

SCOPE = BackendScope("t1", "p1", 3)
AT = "2026-11-12T08:00:00+00:00"


def api() -> P6IssueAPI:
    return P6IssueAPI(SQLiteP6IssueRepository(sqlite3.connect(":memory:")), default_project_policy())


def planner() -> AuthorizationContext:
    return AuthorizationContext("t1", "p1", "planner-1", frozenset({"planner"}))


def viewer() -> AuthorizationContext:
    return AuthorizationContext("t1", "p1", "viewer-1", frozenset({"viewer"}))


def issue(**overrides) -> P6Issue:
    payload = {
        "scope": SCOPE,
        "issue_id": "ISSUE-API-1",
        "title": "Utility clash at zone B",
        "description": "Storm line clashes with the foundation.",
        "issue_type": "scope",
        "status": "open",
        "priority": "normal",
        "owner": "u-owner",
        "date_identified": "2026-11-05",
    }
    payload.update(overrides)
    return P6Issue(**payload)  # type: ignore[arg-type]


def test_planner_creates_reads_and_lists_issues() -> None:
    service = api()
    created = service.create(issue(), auth_context=planner(), occurred_at=AT)
    assert created["contract_version"] == P6_ISSUE_API_VERSION
    assert created["issue"]["issue_id"] == "ISSUE-API-1"
    assert created["issue"]["record_revision"] == 1
    assert created["scope"]["project_revision"] == 3

    listed = service.list(SCOPE, auth_context=viewer())
    assert [item["issue"]["issue_id"] for item in listed] == ["ISSUE-API-1"]
    assert service.get(SCOPE, "missing", auth_context=viewer()) is None


def test_viewer_cannot_write_or_comment() -> None:
    service = api()
    with pytest.raises(AuthorizationError):
        service.create(issue(), auth_context=viewer(), occurred_at=AT)
    service.create(issue(), auth_context=planner(), occurred_at=AT)
    with pytest.raises(AuthorizationError):
        service.update(issue(title="Changed"), expected_revision=1,
                       auth_context=viewer(), occurred_at=AT)
    with pytest.raises(AuthorizationError):
        service.add_comment(SCOPE, "ISSUE-API-1", comment="note", expected_revision=1,
                            auth_context=viewer(), occurred_at=AT)
    with pytest.raises(AuthorizationError):
        service.delete(SCOPE, "ISSUE-API-1", expected_revision=1,
                       auth_context=viewer(), occurred_at=AT)


def test_cross_scope_is_denied() -> None:
    service = api()
    service.create(issue(), auth_context=planner(), occurred_at=AT)
    other_tenants = AuthorizationContext("t2", "p1", "x", frozenset({"planner"}))
    other_projects = AuthorizationContext("t1", "p2", "x", frozenset({"planner"}))
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        service.get(SCOPE, "ISSUE-API-1", auth_context=other_tenants)
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        service.list(SCOPE, auth_context=other_projects)


def test_update_and_history_payloads_keep_identity_and_revision() -> None:
    service = api()
    service.create(issue(), auth_context=planner(), occurred_at=AT)
    updated = service.update(
        issue(priority="high", responsible_manager="m-1"),
        expected_revision=1,
        auth_context=planner(),
        occurred_at="2026-11-12T09:00:00+00:00",
    )
    assert updated["issue"]["record_revision"] == 2
    assert updated["issue"]["priority"] == "high"
    assert updated["issue"]["responsible_manager"] == "m-1"

    history = service.history(SCOPE, "ISSUE-API-1", auth_context=viewer())
    assert [item["event"]["event_type"] for item in history] == ["created", "updated"]
    assert history[-1]["event"]["detail"]["fields"] == ["priority", "responsible_manager"]
    assert history[-1]["event"]["actor_id"] == "planner-1"


class ResourceDictionary:
    """The resource master as the issue boundary sees it.

    Only :meth:`get_any_revision` is called, and it answers the way
    ``SQLiteP6ResourceRepository`` does: the identity regardless of the revision it was written
    at, or ``None`` when this project has no such resource (p6_resource_master_repository.py:72).
    """

    def __init__(self, known: dict[str, bool]) -> None:
        self.known = known
        self.asked: list[tuple[str, str, str]] = []

    def get_any_revision(self, tenant_id: str, project_id: str, resource_id: str):
        self.asked.append((tenant_id, project_id, resource_id))
        if resource_id not in self.known:
            return None
        return SimpleNamespace(resource_id=resource_id, is_active=self.known[resource_id])


class LayoutRegister:
    """The tracking layout register, answering with the store's own error contract."""

    def __init__(self, visible: tuple[str, ...], *, refusal: str | None = None) -> None:
        self.visible = visible
        self.refusal = refusal
        self.asked: list[tuple[str, str, str, str]] = []

    def get(self, *, tenant_id: str, project_id: str, layout_id: str, actor_user_id: str):
        self.asked.append((tenant_id, project_id, layout_id, actor_user_id))
        if layout_id not in self.visible:
            raise TrackingLayoutError(
                self.refusal or "TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id
            )
        return layout_id


def api_with_links(
    *, resources: ResourceDictionary | None = None, layouts: LayoutRegister | None = None
) -> P6IssueAPI:
    return P6IssueAPI(
        SQLiteP6IssueRepository(sqlite3.connect(":memory:")),
        default_project_policy(),
        resource_repository=resources,
        tracking_layout_store=layouts,
    )


def test_an_issue_can_only_name_a_resource_this_project_has() -> None:
    """Help makes "Assign an issue to a resource" an operation on the record, not free text.

    Project Issues window, printed Page 44 of 79. The rule is the one an assignment write already
    enforces (p6_resource_write_api.py:107-116): an unknown id is refused, and a resource that
    exists but is inactive cannot take new work.
    """

    dictionary = ResourceDictionary({"R-CIVIL": True, "R-RETIRED": False})
    service = api_with_links(resources=dictionary)
    created = service.create(
        issue(resource_id="R-CIVIL"), auth_context=planner(), occurred_at=AT
    )
    assert created["issue"]["resource_id"] == "R-CIVIL"
    assert created["issue"]["tracking_layout_id"] is None

    with pytest.raises(P6IssuePersistenceError) as unknown:
        service.create(issue(issue_id="ISSUE-API-2", resource_id="R-MAGIC"),
                       auth_context=planner(), occurred_at=AT)
    assert str(unknown.value) == "ISSUE_RESOURCE_NOT_FOUND"

    with pytest.raises(P6IssuePersistenceError) as retired:
        service.create(issue(issue_id="ISSUE-API-3", resource_id="R-RETIRED"),
                       auth_context=planner(), occurred_at=AT)
    assert str(retired.value) == "ISSUE_RESOURCE_INACTIVE"

    # Every question went to this project's dictionary, in the order the writes arrived, and the
    # unassigned issue below asks it nothing at all.
    assert dictionary.asked == [
        ("t1", "p1", "R-CIVIL"),
        ("t1", "p1", "R-MAGIC"),
        ("t1", "p1", "R-RETIRED"),
    ]
    assert service.create(issue(issue_id="ISSUE-API-4"), auth_context=planner(), occurred_at=AT)
    assert len(dictionary.asked) == 3


def test_an_issue_can_only_name_a_tracking_layout_the_actor_can_open() -> None:
    """Assign a tracking layout to an issue (Help, printed Page 44 of 79).

    The register's own rule is that not-visible is not-found, so the issue write refuses the id
    with that word instead of confirming a layout exists that the actor may not open.
    """

    register = LayoutRegister(("TL-WEEKLY",))
    service = api_with_links(layouts=register)
    created = service.create(
        issue(tracking_layout_id="TL-WEEKLY"), auth_context=planner(), occurred_at=AT
    )
    assert created["issue"]["tracking_layout_id"] == "TL-WEEKLY"
    assert register.asked == [("t1", "p1", "TL-WEEKLY", "planner-1")]

    with pytest.raises(P6IssuePersistenceError) as missing:
        service.create(issue(issue_id="ISSUE-API-5", tracking_layout_id="TL-OTHER"),
                       auth_context=planner(), occurred_at=AT)
    assert str(missing.value) == "TRACKING_LAYOUT_NOT_FOUND"
    assert service.get(SCOPE, "ISSUE-API-5", auth_context=viewer()) is None


def test_a_refusal_that_is_not_absence_is_reported_as_itself() -> None:
    """Only a not-found becomes "no such layout"; the boundary must not invent a reason."""

    service = api_with_links(layouts=LayoutRegister(("TL-WEEKLY",), refusal="TRACKING_LAYOUT_LOCKED"))
    with pytest.raises(P6IssuePersistenceError) as refused:
        service.create(issue(tracking_layout_id="TL-OTHER"), auth_context=planner(), occurred_at=AT)
    assert str(refused.value) == "TRACKING_LAYOUT_REFUSED:TRACKING_LAYOUT_LOCKED"


def test_both_links_are_updated_and_read_back_together() -> None:
    service = api_with_links(
        resources=ResourceDictionary({"R-CIVIL": True, "R-ELECTRIC": True}),
        layouts=LayoutRegister(("TL-WEEKLY", "TL-MONTHLY")),
    )
    created = service.create(
        issue(resource_id="R-CIVIL", tracking_layout_id="TL-WEEKLY"),
        auth_context=planner(),
        occurred_at=AT,
    )
    assert (created["issue"]["resource_id"], created["issue"]["tracking_layout_id"]) == (
        "R-CIVIL",
        "TL-WEEKLY",
    )
    moved = service.update(
        issue(resource_id="R-ELECTRIC", tracking_layout_id=None),
        expected_revision=1,
        auth_context=planner(),
        occurred_at="2026-11-13T08:00:00+00:00",
    )
    assert moved["issue"]["record_revision"] == 2
    assert (moved["issue"]["resource_id"], moved["issue"]["tracking_layout_id"]) == (
        "R-ELECTRIC",
        None,
    )
    assert moved["issue"]["document_refs"] == created["issue"]["document_refs"]


def test_a_deployment_that_has_not_wired_the_dictionaries_still_answers() -> None:
    """The collaborators are optional on purpose.

    ``P6ResourceWriteAPI.assignment_service`` sets the precedent: an existing composition stays
    readable and writable while it catches up. What that costs is stated in the API docstring, and
    both real compositions - preview/runtime.py and deployment/production_runtime.py - do wire them.
    """

    service = api()
    created = service.create(
        issue(resource_id="R-ANYWHERE", tracking_layout_id="TL-ANYWHERE"),
        auth_context=planner(),
        occurred_at=AT,
    )
    assert created["issue"]["resource_id"] == "R-ANYWHERE"
    assert created["issue"]["tracking_layout_id"] == "TL-ANYWHERE"


class UserDirectory:
    """The Users window as the notify boundary sees it: an identity in, a person out.

    ``get_user`` answers the way ``UserDirectoryStore.get_user`` does (user_directory.py:471) - a
    ``DirectoryUser`` or ``None`` - so an address is taken from the directory rather than typed by
    the browser, and a name the directory does not hold stays an honest gap.
    """

    def __init__(self, people: dict[str, object | None]) -> None:
        self.people = people
        self.asked: list[tuple[str, str]] = []

    def get_user(self, tenant_id: str, user_id: str):
        self.asked.append((tenant_id, user_id))
        return self.people.get(user_id)


def api_with_directory(directory: UserDirectory | None = None) -> P6IssueAPI:
    return P6IssueAPI(
        SQLiteP6IssueRepository(sqlite3.connect(":memory:")),
        default_project_policy(),
        user_directory=directory,
    )


def test_notify_asks_the_record_for_its_audience_and_sends_nothing() -> None:
    """Help's Issue Navigator button, with no mail transport behind it.

    "Notify: Sends email about the selected issue." (printed Page 92 of 187). This product has no
    transport - ledger row 113, "Enter email settings", is that gap - so the honest answer is the
    recorded request, the same shape the Status of User Acceptance tab's Email already gives
    (administration_api.py:847). The audience comes from the two people the record itself names.
    """

    service = api_with_directory()
    service.create(
        issue(owner="u-owner", responsible_manager="u-mgr"), auth_context=planner(), occurred_at=AT
    )
    receipt = service.notify(SCOPE, "ISSUE-API-1", auth_context=planner(), occurred_at=AT)
    assert receipt["contract_version"] == P6_ISSUE_API_VERSION
    assert receipt["kind"] == "p6_issue_notify"
    assert receipt["delivered"] is False
    assert receipt["reason"] == "NO_MAIL_TRANSPORT"
    assert receipt["audience_source"] == "issue-owner-and-responsible-manager"
    assert [
        (row["user_id"], row["responsibility"]) for row in receipt["recipients"]
    ] == [("u-owner", "Owner"), ("u-mgr", "Responsible Manager")]
    # Nothing resolved an address, and saying so is the point: a dropped recipient is invisible.
    assert receipt["unresolved"] == ["u-mgr", "u-owner"]
    assert receipt["subject"] == "Utility clash at zone B"
    assert receipt["contents"].startswith("Issue: ISSUE-API-1 - Utility clash at zone B")
    assert receipt["contents"].splitlines()[1] == "Type: scope | Status: open | Priority: normal"
    assert receipt["record_revision"] == 1
    assert receipt["event_sequence"] == 2
    history = service.history(SCOPE, "ISSUE-API-1", auth_context=viewer())
    assert [item["event"]["event_type"] for item in history] == ["created", "notified"]
    assert history[-1]["event"]["detail"]["delivered"] is False


def test_notify_reads_each_address_from_the_users_directory() -> None:
    directory = UserDirectory({
        "u-owner": SimpleNamespace(personal_name="D. Patel", email="d.patel@tower.example"),
        "u-mgr": SimpleNamespace(personal_name="M. Ito", email=""),
    })
    service = api_with_directory(directory)
    service.create(
        issue(owner="u-owner", responsible_manager="u-mgr"), auth_context=planner(), occurred_at=AT
    )
    receipt = service.notify(SCOPE, "ISSUE-API-1", auth_context=planner(), occurred_at=AT)
    assert directory.asked == [("t1", "u-owner"), ("t1", "u-mgr")]
    assert receipt["recipients"][0] == {
        "user_id": "u-owner",
        "name": "D. Patel",
        "email": "d.patel@tower.example",
        "responsibility": "Owner",
    }
    # A person the directory holds but has no address for is still a recipient; the gap is named.
    assert receipt["recipients"][1]["name"] == "M. Ito"
    assert receipt["unresolved"] == ["u-mgr"]


def test_an_operator_may_name_the_audience_and_type_their_own_addition() -> None:
    """Help: "Contents: Displays the selected issue's details. Type additional details and comments
    in this field." (printed Page 106 of 187) - the typed part is appended to the record's details,
    never allowed to replace them, and an operator-named list replaces the derived one."""

    service = api_with_directory(UserDirectory({"u-a": None, "u-b": None}))
    service.create(
        issue(
            owner="u-owner",
            responsible_manager="u-mgr",
            resource_id="R-CIVIL",
            tracking_layout_id="TL-WEEKLY",
            document_refs=("DOC-1", "DOC-2"),
        ),
        auth_context=planner(),
        occurred_at=AT,
    )
    receipt = service.notify(
        SCOPE,
        "ISSUE-API-1",
        recipients=[" u-a ", "u-a", "u-b"],
        addition="  Please attend the weekly review. ",
        auth_context=planner(),
        occurred_at=AT,
    )
    assert receipt["audience_source"] == "operator"
    assert [row["user_id"] for row in receipt["recipients"]] == ["u-a", "u-b"]
    assert receipt["contents"].endswith("\nPlease attend the weekly review.")
    # Only the links the record carries are written into the body.
    assert "Resource: R-CIVIL" in receipt["contents"]
    assert "Tracking layout: TL-WEEKLY" in receipt["contents"]
    assert "Documents: DOC-1, DOC-2" in receipt["contents"]
    assert "WBS:" not in receipt["contents"] and "Activity:" not in receipt["contents"]
    assert "Resolution:" not in receipt["contents"]


def test_notify_refuses_what_help_does_not_offer() -> None:
    service = api_with_directory(UserDirectory({}))
    service.create(issue(), auth_context=planner(), occurred_at=AT)
    with pytest.raises(AuthorizationError):
        service.notify(SCOPE, "ISSUE-API-1", auth_context=viewer(), occurred_at=AT)
    with pytest.raises(P6IssuePersistenceError, match="ISSUE_NOT_FOUND"):
        service.notify(SCOPE, "ISSUE-GONE", auth_context=planner(), occurred_at=AT)
    # A bare string would read back as single characters, which is an audience nobody chose.
    for shape in ("u-owner", {"user_id": "u-owner"}, 4):
        with pytest.raises(P6IssuePersistenceError) as refused:
            service.notify(SCOPE, "ISSUE-API-1", recipients=shape, auth_context=planner(), occurred_at=AT)
        assert str(refused.value) == "ISSUE_NOTIFY_RECIPIENTS_INVALID"
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        service.notify(
            SCOPE, "ISSUE-API-1", auth_context=AuthorizationContext(
                "t2", "p1", "x", frozenset({"planner"})
            ),
            occurred_at=AT,
        )


def test_a_notification_leaves_the_record_at_the_revision_it_reported() -> None:
    """Notify reports on the issue; it does not edit it.

    Because ``record_revision`` is untouched, an operator who notifies a colleague and then saves a
    real change still succeeds against the revision the window last read - and the route needs no
    expected revision for a verb that changes nothing.
    """

    service = api_with_directory(UserDirectory({"u-owner": None}))
    service.create(issue(), auth_context=planner(), occurred_at=AT)
    receipt = service.notify(SCOPE, "ISSUE-API-1", auth_context=planner(), occurred_at=AT)
    assert receipt["record_revision"] == 1
    moved = service.update(
        issue(title="Utility clash at zone B (revised)"),
        expected_revision=1,
        auth_context=planner(),
        occurred_at="2026-11-12T09:00:00+00:00",
    )
    assert moved["issue"]["record_revision"] == 2
    events = service.history(SCOPE, "ISSUE-API-1", auth_context=viewer())
    assert [item["event"]["event_type"] for item in events] == ["created", "notified", "updated"]
    assert events[1]["event"]["detail"]["record_revision"] == 1
