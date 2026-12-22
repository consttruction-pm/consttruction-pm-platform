from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import AuthenticatedSession, ProjectSummary
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.application.project_lifecycle import ProjectLifecycleService
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_issue_api import P6IssueAPI
from construction_pm.p6_issue_repository import SQLiteP6IssueRepository

NOW = datetime(2026, 11, 12, 9, 30, tzinfo=timezone.utc)


class Sessions:
    def __init__(self, session): self.session = session
    def get(self, session_id): return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id, user_id):
        return (ProjectSummary("p1", tenant_id, "Project One", 2),)

    def get_for_user(self, tenant_id, project_id, user_id):
        if project_id != "p1": return None
        return ProjectSummary("p1", tenant_id, "Project One", 2)

    def create_for_user(self, tenant_id, user_id, project_id, name, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class Dictionary:
    """Stand-in for the resource master, answering only what the issue boundary asks."""

    def __init__(self, known: dict[str, bool]) -> None:
        self.known = known

    def get_any_revision(self, tenant_id, project_id, resource_id):
        if resource_id not in self.known:
            return None
        return type("Resource", (), {"is_active": self.known[resource_id]})()


class Register:
    """Stand-in for the tracking layout store, raising the store's own not-found error."""

    def __init__(self, visible: tuple[str, ...]) -> None:
        self.visible = visible

    def get(self, *, tenant_id, project_id, layout_id, actor_user_id):
        from construction_pm.tracking_layout import TrackingLayoutError

        if layout_id not in self.visible:
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
        return layout_id


class Directory:
    """Stand-in for Admin > Users, answering the way ``UserDirectoryStore.get_user`` does."""

    def __init__(self, people: dict[str, tuple[str, str] | None]) -> None:
        self.people = people
        self.asked: list[tuple[str, str]] = []

    def get_user(self, tenant_id, user_id):
        self.asked.append((tenant_id, user_id))
        person = self.people.get(user_id)
        if person is None:
            return None
        name, email = person
        return type("User", (), {"personal_name": name, "email": email})()


def routes(
    roles: frozenset[str] = frozenset({"planner"}),
    *,
    resources: Dictionary | None = None,
    layouts: Register | None = None,
    directory: Directory | None = None,
):
    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    api = P6IssueAPI(
        SQLiteP6IssueRepository(sqlite3.connect(":memory:")),
        default_project_policy(),
        resource_repository=resources,
        tracking_layout_store=layouts,
        user_directory=directory,
    )
    return ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        p6_issue_api=api,
    )


def _call(router, method, path, payload=None, roles_cookie="s1"):
    body = b"" if payload is None else json.dumps(payload).encode()
    status, _, raw = router.handle(
        method, path, cookies={"cp_session": roles_cookie}, body=body
    )
    return status, json.loads(raw) if raw else {}


def _payload(**overrides):
    payload = {
        "issue_id": "ISSUE-1",
        "title": "Late structural drawings",
        "description": "Drawing package arrived after the planned start.",
        "issue_type": "schedule",
        "status": "open",
        "priority": "high",
        "owner": "u-owner",
        "responsible_manager": "u-manager",
        "date_identified": "2026-11-01",
        "due_date": "2026-11-20",
        "wbs_id": "WBS-1",
        "activity_id": "A100",
        "document_refs": ["DOC-1"],
    }
    payload.update(overrides)
    return payload


def test_issue_http_create_read_list_and_filter() -> None:
    router = routes()
    status, created = _call(router, "POST", "/api/projects/p1/p6/issues", _payload())
    assert status == 200, created
    assert created["issue"]["issue_id"] == "ISSUE-1"
    assert created["issue"]["record_revision"] == 1
    assert created["issue"]["document_refs"] == ["DOC-1"]
    assert created["scope"]["project_revision"] == 2

    status, listed = _call(router, "GET", "/api/projects/p1/p6/issues")
    assert status == 200, listed
    assert [item["issue"]["issue_id"] for item in listed["issues"]] == ["ISSUE-1"]

    status, filtered = _call(router, "GET", "/api/projects/p1/p6/issues?priority=critical")
    assert status == 200 and filtered["issues"] == []
    status, searched = _call(router, "GET", "/api/projects/p1/p6/issues?search=drawings")
    assert status == 200 and len(searched["issues"]) == 1

    status, read = _call(router, "GET", "/api/projects/p1/p6/issues/ISSUE-1")
    assert status == 200 and read["issue"]["owner"] == "u-owner"
    status, missing = _call(router, "GET", "/api/projects/p1/p6/issues/none")
    assert status == 404 and missing["code"] == "P6_ISSUE_NOT_FOUND"


def test_issue_http_update_conflict_comment_history_and_delete() -> None:
    router = routes()
    assert _call(router, "POST", "/api/projects/p1/p6/issues", _payload())[0] == 200

    status, updated = _call(
        router, "PUT", "/api/projects/p1/p6/issues/ISSUE-1",
        _payload(priority="critical", expected_revision=1),
    )
    assert status == 200, updated
    assert updated["issue"]["record_revision"] == 2

    status, conflict = _call(
        router, "PUT", "/api/projects/p1/p6/issues/ISSUE-1",
        _payload(priority="low", expected_revision=1),
    )
    assert status == 409 and conflict["code"] == "ISSUE_REVISION_CONFLICT"

    status, commented = _call(
        router, "POST", "/api/projects/p1/p6/issues/ISSUE-1/comments",
        {"comment": "Recovery plan agreed", "expected_revision": 2},
    )
    assert status == 200 and commented["issue"]["record_revision"] == 3

    status, history = _call(router, "GET", "/api/projects/p1/p6/issues/ISSUE-1/history")
    assert status == 200
    assert [item["event"]["event_type"] for item in history["events"]] == [
        "created", "updated", "commented",
    ]
    assert history["events"][-1]["event"]["actor_id"] == "u1"

    status, stale_delete = _call(
        router, "DELETE", "/api/projects/p1/p6/issues/ISSUE-1",
        {"expected_revision": 1},
    )
    assert status == 409 and stale_delete["code"] == "ISSUE_REVISION_CONFLICT"

    status, deleted = _call(
        router, "DELETE", "/api/projects/p1/p6/issues/ISSUE-1",
        {"expected_revision": 3},
    )
    assert status == 200 and deleted["deleted"] is True
    status, _ = _call(router, "GET", "/api/projects/p1/p6/issues/ISSUE-1")
    assert status == 404
    # A deleted record is no longer addressable, and its 404 carries the same
    # public code as the record read instead of the internal repository code.
    status, missing_history = _call(router, "GET", "/api/projects/p1/p6/issues/ISSUE-1/history")
    assert status == 404 and missing_history["code"] == "P6_ISSUE_NOT_FOUND"


def test_issue_http_denies_viewer_writes() -> None:
    router = routes(frozenset({"viewer"}))
    status, denied = _call(router, "POST", "/api/projects/p1/p6/issues", _payload())
    assert status == 403
    assert "AUTHORIZATION_PERMISSION_DENIED" in denied["code"]
    status, listed = _call(router, "GET", "/api/projects/p1/p6/issues")
    assert status == 200 and listed["issues"] == []


def test_issue_http_rejects_invalid_payload_and_bad_filter() -> None:
    router = routes()
    status, invalid = _call(router, "POST", "/api/projects/p1/p6/issues", _payload(priority="urgent"))
    assert status == 400 and invalid["code"] == "INVALID_PRIORITY"
    status, bad_filter = _call(router, "GET", "/api/projects/p1/p6/issues?status=unknown")
    assert status == 400


def test_the_two_issue_assignments_travel_over_http() -> None:
    """Help's Project Issues tasks are operations a client can actually perform.

    "Assign a tracking layout to an issue", "Assign an issue to a resource" (printed Page 44 of 79)
    have to be reachable from the register's own HTTP surface, and clearing one has to read back as
    unassigned rather than as a validation error, because the window lets the choice be undone.
    """

    router = routes()
    status, created = _call(
        router, "POST", "/api/projects/p1/p6/issues",
        _payload(resource_id="R-CIVIL", tracking_layout_id="TL-WEEKLY"),
    )
    assert status == 200, created
    assert created["issue"]["resource_id"] == "R-CIVIL"
    assert created["issue"]["tracking_layout_id"] == "TL-WEEKLY"

    status, cleared = _call(
        router, "PATCH", "/api/projects/p1/p6/issues/ISSUE-1",
        dict(_payload(resource_id="", tracking_layout_id=None), expected_revision=1),
    )
    assert status == 200, cleared
    assert cleared["issue"]["resource_id"] is None
    assert cleared["issue"]["tracking_layout_id"] is None
    assert cleared["issue"]["record_revision"] == 2

    status, hostile = _call(
        router, "POST", "/api/projects/p1/p6/issues",
        _payload(issue_id="ISSUE-H", resource_id=17),
    )
    assert status == 400 and hostile["code"] == "INVALID_ISSUE_LINK", hostile


def test_http_refuses_an_issue_naming_a_dictionary_entry_that_is_not_there() -> None:
    """The refusal is a stable client-visible code, not a 500 from inside the store."""

    router = routes(resources=Dictionary({"R-CIVIL": True}), layouts=Register(("TL-WEEKLY",)))
    status, ok = _call(
        router, "POST", "/api/projects/p1/p6/issues",
        _payload(resource_id="R-CIVIL", tracking_layout_id="TL-WEEKLY"),
    )
    assert status == 200 and ok["issue"]["resource_id"] == "R-CIVIL"

    status, unknown = _call(
        router, "POST", "/api/projects/p1/p6/issues",
        _payload(issue_id="ISSUE-X", resource_id="R-MAGIC"),
    )
    assert status == 400 and unknown["code"] == "ISSUE_RESOURCE_NOT_FOUND", unknown
    status, _ = _call(router, "GET", "/api/projects/p1/p6/issues/ISSUE-X")
    assert status == 404

    status, ghost_layout = _call(
        router, "PATCH", "/api/projects/p1/p6/issues/ISSUE-1",
        dict(_payload(tracking_layout_id="TL-GHOST"), expected_revision=1),
    )
    assert status == 400 and ghost_layout["code"] == "TRACKING_LAYOUT_NOT_FOUND", ghost_layout
    # The refused patch left the stored assignment alone.
    status, read = _call(router, "GET", "/api/projects/p1/p6/issues/ISSUE-1")
    assert status == 200 and read["issue"]["tracking_layout_id"] == "TL-WEEKLY"


def test_http_notify_records_the_request_without_moving_the_revision() -> None:
    """Help's Notify is reachable from the register's own surface, and answers honestly.

    "Notify: Sends email about the selected issue." (Issue Navigator dialog box, printed Page 92 of
    187); the Subject and Contents come from the record, the recipient rows from the Users directory
    (printed Page 106 of 187). No route in this build can send mail, so the answer is 200 with
    ``delivered: false`` and the issue stays at the revision it was reported at.
    """

    directory = Directory({
        "u-owner": ("D. Patel", "d.patel@tower.example"),
        "u-manager": ("M. Ito", ""),
    })
    router = routes(directory=directory)
    status, created = _call(router, "POST", "/api/projects/p1/p6/issues", _payload())
    assert status == 200 and created["issue"]["record_revision"] == 1

    status, receipt = _call(router, "POST", "/api/projects/p1/p6/issues/ISSUE-1/notify", {})
    assert status == 200, receipt
    assert receipt["kind"] == "p6_issue_notify"
    assert receipt["issue_id"] == "ISSUE-1"
    assert receipt["delivered"] is False
    assert receipt["reason"] == "NO_MAIL_TRANSPORT"
    assert receipt["subject"] == "Late structural drawings"
    assert receipt["contents"].startswith("Issue: ISSUE-1 - Late structural drawings")
    assert [(row["name"], row["email"], row["responsibility"]) for row in receipt["recipients"]] == [
        ("D. Patel", "d.patel@tower.example", "Owner"),
        # No address in the directory is a gap the receipt names, not a recipient it hides.
        ("M. Ito", "", "Responsible Manager"),
    ]
    assert receipt["unresolved"] == ["u-manager"]
    assert receipt["record_revision"] == 1
    assert directory.asked == [("t1", "u-owner"), ("t1", "u-manager")]

    status, history = _call(router, "GET", "/api/projects/p1/p6/issues/ISSUE-1/history")
    assert status == 200
    assert [item["event"]["event_type"] for item in history["events"]] == ["created", "notified"]

    # Nothing was edited, so the revision the browser already holds still writes.
    status, moved = _call(
        router, "PUT", "/api/projects/p1/p6/issues/ISSUE-1",
        dict(_payload(priority="low"), expected_revision=1),
    )
    assert status == 200 and moved["issue"]["record_revision"] == 2


def test_http_notify_accepts_an_operator_named_audience_and_note() -> None:
    router = routes(directory=Directory({"u-a": ("A. Na", "a@tower.example")}))
    _call(router, "POST", "/api/projects/p1/p6/issues", _payload())
    status, receipt = _call(
        router, "POST", "/api/projects/p1/p6/issues/ISSUE-1/notify",
        {"recipients": ["u-a", "u-ghost"], "addition": "Please attend the weekly review.",
         "subject": "Ignore the register", "contents": "typed elsewhere"},
    )
    assert status == 200, receipt
    assert receipt["audience_source"] == "operator"
    assert [row["user_id"] for row in receipt["recipients"]] == ["u-a", "u-ghost"]
    assert receipt["unresolved"] == ["u-ghost"]
    assert receipt["contents"].endswith("\nPlease attend the weekly review.")
    # Help reads both fields from the record (printed Page 106 of 187), so a body that tries to
    # supply them is ignored rather than trusted.
    assert receipt["subject"] == "Late structural drawings"


def test_http_notify_refuses_a_viewer_and_a_record_that_is_not_there() -> None:
    router = routes(frozenset({"viewer"}))
    status, denied = _call(router, "POST", "/api/projects/p1/p6/issues/ISSUE-1/notify", {})
    assert status == 403, denied
    assert "AUTHORIZATION_PERMISSION_DENIED" in denied["code"]

    writer = routes()
    status, missing = _call(writer, "POST", "/api/projects/p1/p6/issues/ISSUE-GONE/notify", {})
    assert status == 404 and missing["code"] == "P6_ISSUE_NOT_FOUND", missing
    _call(writer, "POST", "/api/projects/p1/p6/issues", _payload())
    status, shapeless = _call(
        writer, "POST", "/api/projects/p1/p6/issues/ISSUE-1/notify", {"recipients": "u-owner"}
    )
    assert status == 400 and shapeless["code"] == "ISSUE_NOTIFY_RECIPIENTS_INVALID", shapeless
