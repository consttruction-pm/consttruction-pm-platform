"""The Status Updates HTTP surface: five reads, five actions, one privilege box (PCT-001).

``test_status_update.py`` measures the state machine and
``test_status_update_persistence.py`` the three registers. What is proven here is the boundary the
dialog calls: that each documented route answers with the dialog's own vocabulary, that a refusal
carries a code and a ``message_key`` rather than prose, and that every write answers to the one box
the reference product prints for the activity write Approve performs --

    "you must have the 'Add/Edit Activities Except Relationships' privilege, which is set in the
    Security Profiles dialog box." (G57535-02 Ch.11, printed "Page 29 of 31")

-- while browsing stays on the ordinary project read, because Ch.11 gates the processing and not the
opening of the window. Approve is checked where it matters most: the submitted values reach the
activity master through the platform's own register, the card leaves the pending view because that
write happened, and a write that could not happen leaves no approval behind.

Every status, code and key below was read off the live router rather than written from its
docstring, so this file also documents ``p6-status-update.v1`` at the boundary.
"""

from __future__ import annotations

import inspect
import json
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    ActivityPersistenceError,
    DurationUnit,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import AuthorizationContext, AuthorizationError
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.backend_p0.models import BackendScope
from construction_pm import status_update as status_update_module
from construction_pm.http import status_update_routes as status_update_routes_module
from construction_pm.http.status_update_routes import (
    SESSION_COOKIE,
    STATUS_UPDATE_NAMESPACE,
    StatusUpdateHttpRoutes,
    _BAD_REQUEST,
    _CONFLICT,
    _FORBIDDEN,
    _NOT_FOUND,
    _UNAVAILABLE,
    _message_key,
    _parse_scope,
    _status_for,
)
from construction_pm.privilege_gates import (
    ENGINEERING_MODULE,
    GateDecision,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    route_privilege,
)
from construction_pm.status_update import (
    APPROVAL_RULES,
    DISCUSSION_FILTERS,
    DISCUSSION_SORTS,
    PROGRESS_TRACKED_FIELDS,
    STATUS_UPDATE_ACTIONS,
    STATUS_UPDATE_CONTRACT_VERSION,
    STATUS_UPDATE_FILTERS,
    STATUS_UPDATE_GROUPS,
    STATUS_UPDATE_PRIVILEGE,
    STATUS_UPDATE_STATES,
    LeaseReviewReadiness,
    StatusUpdateService,
    catalogue,
)
from construction_pm.status_update_persistence import SQLiteStatusUpdateRegister
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster

SCOPE = BackendScope("T1", "P1", 3)
BASE = "/api/projects/P1/p6/status-update"
FIXED_NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)

#: The submitted record: one date and one percentage, the two columns the card prints.
PROPOSED = {"percent_complete": "55", "actual_start": "2026-12-05"}


class Clock:
    """One object for both clocks the family needs: ``.now()`` for the router, callable for the
    service, ticking by the hour so any two stamps in a test are ordered."""

    def __init__(self) -> None:
        self._ticks = iter(FIXED_NOW + timedelta(hours=step) for step in range(96))

    def now(self) -> datetime:
        return next(self._ticks)


class RecordingAudit:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def record(self, **row: Any) -> None:
        self.rows.append(row)

    def actions(self) -> list[str]:
        return [str(row["action"]) for row in self.rows]

    def last(self, action: str) -> dict[str, Any]:
        matches = [row for row in self.rows if row["action"] == action]
        assert matches, action
        return matches[-1]


class ExplodingAudit:
    def record(self, **row: Any) -> None:
        raise RuntimeError("the audit store is down")


class Gateway:
    """A session whose project, roles and scope can each be made to fail.

    ``user_id`` defaults to a reviewer who *is* on the card, because the route takes the reviewer
    from the session and no body field can name another -- which is what makes this knob the only
    way to speak for a different reviewer.
    """

    def __init__(
        self,
        *,
        user_id: str = "rev-1",
        roles: tuple[str, ...] = ("planner",),
        unknown_session: bool = False,
        no_project: bool = False,
        foreign_tenant: bool = False,
        context_project: str = SCOPE.project_id,
    ) -> None:
        self.user_id = user_id
        self.roles = roles
        self.unknown_session = unknown_session
        self.no_project = no_project
        self.foreign_tenant = foreign_tenant
        self.context_project = context_project
        self.seen: list[tuple[str, str]] = []

    def get_session(self, session_id: str, *, now: datetime) -> Any:
        self.seen.append(("session", session_id))
        if self.unknown_session:
            raise SessionError("expired")
        return type(
            "S",
            (),
            {"user_id": self.user_id, "tenant_id": SCOPE.tenant_id, "roles": self.roles},
        )()

    def open_project(self, session_id: str, project_id: str, *, now: datetime) -> Any:
        self.seen.append(("project", project_id))
        if self.no_project:
            raise ProjectLifecycleError("not a member")

        class Context:
            revision = SCOPE.project_revision
            tenant_id = SCOPE.tenant_id

            def __init__(self, project_id: str, *, auth_tenant: str, user_id: str) -> None:
                self.project_id = project_id
                self.auth_tenant = auth_tenant
                self.user_id = user_id

            def authorization_context(self, roles):
                # ``auth_tenant`` differing from the context's own tenant is the only way the
                # router's cross-scope guard can be seen to fire.
                return AuthorizationContext(
                    tenant_id=self.auth_tenant,
                    project_id=self.project_id,
                    user_id=self.user_id,
                    roles=frozenset(roles),
                )

        return type(
            "R",
            (),
            {
                "context": Context(
                    self.context_project,
                    auth_tenant="tenant-2" if self.foreign_tenant else SCOPE.tenant_id,
                    user_id=self.user_id,
                )
            },
        )()


class AdministrationApi:
    """Answers the two matrices the router asks: the Module Access checkbox and the profile box."""

    def __init__(
        self, *, module_allowed: bool = True, decision: GateDecision | None = None
    ) -> None:
        self.module_allowed = module_allowed
        self.decision = decision
        self.route_keys: list[Any] = []

    def module_gate(self, *, user_id: str, tenant_id: str, roles: Any) -> GateDecision:
        return GateDecision(
            allowed=self.module_allowed,
            reason="module-off" if not self.module_allowed else "module-on",
        )

    def mutation_gate(self, auth: Any, *, route: Any) -> GateDecision:
        self.route_keys.append(None if route is None else route.key)
        if self.decision is not None:
            # The matrix never refuses in the abstract: whatever it answers carries the route it
            # was asked about, which is what puts the privilege's own name in the refusal.
            return (
                self.decision
                if self.decision.route is not None
                else replace(self.decision, route=route)
            )
        return GateDecision(allowed=True, reason="profile-allowed", route=route)


class FakeLease:
    """The object the composition root already hands the activity APIs, reduced to one read."""

    def __init__(self, holder: str = "") -> None:
        self.holder = holder

    def checked_out_by(self, scope: BackendScope) -> str:
        return self.holder


class Codes:
    def __init__(self, rows=None, *, raises: bool = False) -> None:
        self.rows = list(rows or [])
        self.raises = raises
        self.seen: list[str] = []

    def activity_codes(self, scope, activity_id, *, auth_context=None):
        self.seen.append(activity_id)
        if self.raises:
            raise RuntimeError("code register unreadable")
        return self.rows


class Udfs:
    def __init__(self, rows=None) -> None:
        self.rows = list(rows or [])

    def activity_udf_values(self, scope, activity_id, *, auth_context=None):
        return self.rows


class Gate:
    """The service's second look at the same question, for the composition that supplies one."""

    def __init__(self, denial: str | None = None) -> None:
        self.denial = denial
        self.seen: list[str] = []

    def allow(self, action: str, auth_context: AuthorizationContext) -> str | None:
        self.seen.append(action)
        return self.denial


class ProgressThroughRepository:
    """Approve's write, performed on the platform's own activity master register."""

    def __init__(self, repository: SQLiteActivityMasterRepository) -> None:
        self.repository = repository
        self.calls: list[tuple[str, int]] = []

    def update(self, activity, *, expected_revision, auth_context):
        self.calls.append((activity.activity_id, expected_revision))
        saved = self.repository.save(activity, expected_revision=expected_revision)
        return {"record_revision": saved.record_revision, "fields_tracked": 2}


class Refusing:
    """A write boundary that answers with the exception production raises, not a status."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.calls: list[str] = []

    def update(self, activity, *, expected_revision, auth_context):
        self.calls.append(activity.activity_id)
        raise self.error


def _activity(aid: str, **overrides: Any) -> ActivityMaster:
    row = ActivityMaster(
        scope=SCOPE,
        activity_id=aid,
        duration_value=Decimal("10"),
        duration_unit=DurationUnit.WORKING_DAY,
        name=f"{aid} name",
        wbs_id="W1",
        primary_resource_id="R-1" if aid == "A-1" else "R-2",
        percent_complete=10.0,
        remaining_duration=8,
    )
    return replace(row, **overrides) if overrides else row


@pytest.fixture()
def connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    wbs = SQLiteWBSMasterRepository(connection)
    for wbs_id, parent, code, name, sequence in (
        ("ROOT", None, "1", "Tower", 1),
        ("W1", "ROOT", "1.1", "Foundation", 2),
        ("W2", "ROOT", "1.2", "Structure", 3),
    ):
        wbs.save(
            WBSMaster(
                scope=SCOPE,
                wbs_id=wbs_id,
                parent_kind=WBSParentKind.PROJECT if parent is None else WBSParentKind.WBS,
                parent_wbs_id=parent,
                code=code,
                name=name,
                sequence_number=sequence,
            )
        )
    activities = SQLiteActivityMasterRepository(connection)
    activities.save(_activity("A-1"))
    activities.save(_activity("A-2", wbs_id="W2", primary_resource_id="R-2"))
    return connection


class Harness:
    """Real registers and a real progress write, with a session and a matrix that can fail.

    ``api=None`` is a deliberate state, not a default to be filled in: it is the deployment with no
    administration matrices wired, where the coarse role permission is the only answer available.
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        *,
        gateway: Gateway | None = None,
        api: AdministrationApi | None = None,
        audit: Any | None = None,
        readiness: Any | None = None,
        gate: Gate | None = None,
        codes: Any | None = None,
        udf: Any | None = None,
        progress: Any = "default",
        clock: Clock | None = None,
        project_name: str = "Tower Phase 1",
    ) -> None:
        self.connection = connection
        self.activities = SQLiteActivityMasterRepository(connection)
        self.register = SQLiteStatusUpdateRegister(connection)
        self.gateway = gateway if gateway is not None else Gateway()
        self.api = api
        self.audit = audit if audit is not None else RecordingAudit()
        self.gate = gate if gate is not None else Gate()
        self.codes = codes
        self.udf = udf
        self.clock = clock if clock is not None else Clock()
        self.progress = (
            ProgressThroughRepository(self.activities) if progress == "default" else progress
        )
        self.service = StatusUpdateService(
            register=self.register,
            activities=self.activities,
            progress=self.progress,
            gate=self.gate,
            readiness=readiness
            if readiness is not None
            else LeaseReviewReadiness(lease=FakeLease()),
            codes=codes,
            udf=udf,
            clock=self.clock.now,
            # The same name source feeds the Project List and the card's own Project cell, which is
            # what the composition does; one window cannot print two names.
            project_name=lambda scope: project_name,
        )
        self.routes = StatusUpdateHttpRoutes(
            service=self.service,
            sessions=self.gateway,
            administration_api=api,
            audit_recorder=self.audit,
            clock=self.clock,
            project_name=lambda scope: project_name,
        )

    def call(
        self, method: str, tail: str = "", *, body: Any = None, query: str = ""
    ) -> tuple[int, dict[str, str], dict[str, Any]]:
        raw = b"" if body is None else json.dumps(body).encode("utf-8")
        answered = self.routes.handle(
            method,
            f"{BASE}{tail}{('?' + query) if query else ''}",
            cookies={SESSION_COOKIE: "sess-1"},
            body=raw,
        )
        assert answered is not None, (method, tail)
        status, headers, payload = answered
        assert headers["Content-Type"] == "application/json; charset=utf-8"
        return status, headers, json.loads(payload.decode("utf-8"))

    def submitted(self, aid: str = "A-1", **overrides: Any) -> dict[str, Any]:
        """Submit a card and hand back its row, so a test never hard-codes a derived id."""
        body = {
            "activity_id": aid,
            "expected_revision": self.activities.get(SCOPE, aid).record_revision,
            "proposed": dict(PROPOSED),
            "reviewer_ids": ["rev-1", "rev-2"],
            "required_reviewer_ids": ["rev-1"],
            "approval_rule": "any",
            "submitted_user": "team-1",
        }
        body.update(overrides)
        status, _, payload = self.call("POST", "/submit", body=body)
        assert status == 201, payload
        return payload["update"]

    def review_actions(self, update_id: str) -> list[str]:
        return [
            row.action
            for row in self.register.reviews(SCOPE.tenant_id, SCOPE.project_id, update_id)
        ]


@pytest.fixture()
def harness(connection: sqlite3.Connection) -> Harness:
    return Harness(connection, api=AdministrationApi())


# -- routing ---------------------------------------------------------------


def test_the_router_owns_only_its_namespace(connection: sqlite3.Connection) -> None:
    routes = Harness(connection).routes
    assert STATUS_UPDATE_NAMESPACE == "status-update"
    assert routes.owns(BASE)
    assert routes.owns(BASE + "/cards?state=pending")
    assert routes.owns("/api/projects/P1/p6/status-update/TDSU-A-1/discussion")
    assert not routes.owns("/api/projects/P1/p6/top-down-estimation")
    assert not routes.owns("/api/projects/P1/status-update")
    assert not routes.owns("/api/projects//p6/status-update")
    # An unowned path is answered ``None`` so the next router in the composition can take it.
    assert routes.handle("GET", "/api/projects/P1/p6/tracking-layouts") is None
    assert _parse_scope(BASE + "/") == ("P1", [])


def test_a_reserved_tail_can_never_be_read_as_an_update_id(harness: Harness) -> None:
    # ``TDSU-`` ids are derived from activity ids, so no card can collide with these names; the
    # router relies on that when it sends ``/cards`` to the list and ``/TDSU-A-1`` to More… .
    status, _, payload = harness.call("GET", "/submit")
    assert (status, payload["code"]) == (405, "METHOD_NOT_ALLOWED")
    assert harness.call("GET", "/cards")[0] == 200


# -- the session and the two matrices ---------------------------------------


def test_a_request_without_a_session_is_refused_before_the_project_is_opened(
    connection: sqlite3.Connection,
) -> None:
    harness = Harness(connection, api=AdministrationApi())
    answered = harness.routes.handle("GET", BASE)
    assert answered is not None
    status, _, payload = answered
    body = json.loads(payload.decode("utf-8"))
    assert (status, body["code"]) == (401, "SESSION_REQUIRED")
    assert body["contract_version"] == STATUS_UPDATE_CONTRACT_VERSION
    assert harness.gateway.seen == []


def test_an_expired_session_stays_a_401(connection: sqlite3.Connection) -> None:
    harness = Harness(connection, gateway=Gateway(unknown_session=True))
    status, _, payload = harness.call("GET", "/cards")
    assert (status, payload["code"]) == (401, "SESSION_REQUIRED")


def test_a_project_the_session_cannot_open_is_denied_not_reported_missing(
    connection: sqlite3.Connection,
) -> None:
    # Ch.11 gives the window to a reviewer of *this* project; saying "no such project" to a
    # non-member would leak the id list.
    harness = Harness(connection, gateway=Gateway(no_project=True))
    status, _, payload = harness.call("GET", "/cards")
    assert (status, payload["code"]) == (403, "AUTHORIZATION_DENIED")


def test_a_context_from_another_tenant_never_reaches_the_service(
    connection: sqlite3.Connection,
) -> None:
    harness = Harness(connection, api=AdministrationApi())
    harness.submitted()
    outsider = Harness(
        connection, api=AdministrationApi(), gateway=Gateway(foreign_tenant=True)
    )
    status, _, payload = outsider.call("GET", "/cards")
    assert (status, payload["code"]) == (403, "CROSS_SCOPE_ACCESS")
    assert harness.register.updates(SCOPE.tenant_id, SCOPE.project_id)


def test_the_engineering_module_checkbox_is_asked_before_anything_else(
    connection: sqlite3.Connection,
) -> None:
    off = Harness(connection, api=AdministrationApi(module_allowed=False))
    status, _, payload = off.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert (status, payload["code"]) == (403, MODULE_DENIED)
    assert payload["message_key"] == "error.module.denied"
    assert payload["details"]["module"] == ENGINEERING_MODULE
    denial = off.audit.last("module.denied")
    assert denial["entity_kind"] == "security"
    assert denial["entity_id"] == ENGINEERING_MODULE
    assert denial["actor_user_id"] == "rev-1"
    # The project was never opened, so nothing of it was read.
    assert [kind for kind, _ in off.gateway.seen] == ["session"]


def test_a_read_needs_only_the_project_read_and_a_write_needs_more(
    connection: sqlite3.Connection,
) -> None:
    Harness(connection, api=AdministrationApi()).submitted()
    # With no administration matrices wired, the coarse role permission is the whole answer.
    viewer = Harness(connection, gateway=Gateway(roles=("viewer",)))
    assert viewer.call("GET", "/cards")[0] == 200  # browsing is not a privilege box
    status, _, payload = viewer.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert (status, payload["code"]) == (403, "STATUS_UPDATE_WRITE_NOT_AUTHORIZED")
    assert payload["message_key"] == "error.status_update.write_not_authorized"
    denial = viewer.audit.last("status_update.denied")
    assert denial["entity_id"] == "STATUS_UPDATE_WRITE_NOT_AUTHORIZED"
    assert denial["actor_user_id"] == "rev-1"
    assert viewer.activities.get(SCOPE, "A-1").percent_complete == 10.0

    stranger = Harness(connection, gateway=Gateway(roles=("observer",)))
    status, _, payload = stranger.call("GET", "/cards")
    assert (status, payload["code"]) == (403, "AUTHORIZATION_DENIED")


@pytest.mark.parametrize(
    "decision, expected_code, expected_key",
    [
        # An assigned profile that cleared the box answers with the box's own name, because that
        # is the thing the user is told to tick.
        (
            GateDecision(allowed=False, reason="profile-denied"),
            PRIVILEGE_DENIED,
            "error.privilege.denied",
        ),
        # Anything else about the account is this window's own refusal.
        (
            GateDecision(allowed=False, reason="role-denied"),
            "STATUS_UPDATE_WRITE_NOT_AUTHORIZED",
            "error.status_update.write_not_authorized",
        ),
    ],
)
def test_the_profile_matrix_decides_a_write_before_the_route_does(
    connection: sqlite3.Connection,
    decision: GateDecision,
    expected_code: str,
    expected_key: str,
) -> None:
    api = AdministrationApi(decision=decision)
    harness = Harness(connection, api=api)
    # The card is submitted by an account that can, because submit is a write of this same family
    # and a refused account would never have a card to hold. The register is the shared one.
    Harness(connection, api=AdministrationApi()).submitted()
    status, _, payload = harness.call("POST", "/hold", body={"update_ids": ["TDSU-A-1"]})
    assert status == 403
    assert payload["code"] == expected_code
    assert payload["message_key"] == expected_key
    if expected_code == PRIVILEGE_DENIED:
        assert payload["details"]["privilege"] == STATUS_UPDATE_PRIVILEGE
        assert payload["details"]["privilege_label"] == (
            "Add/Edit Activities Except Relationships"
        )
        assert payload["details"]["reason"] == "profile-denied"
        assert harness.audit.last("privilege.denied")["entity_kind"] == "security"
    else:
        assert harness.audit.last("status_update.denied")["entity_id"] == (
            "STATUS_UPDATE_WRITE_NOT_AUTHORIZED"
        )
    # Nothing moved while the account was being decided.
    assert harness.register.updates(SCOPE.tenant_id, SCOPE.project_id)[0].state == "pending"


def test_a_profile_holding_the_box_reaches_the_service(connection: sqlite3.Connection) -> None:
    api = AdministrationApi(decision=GateDecision(allowed=True, reason="profile-allowed"))
    harness = Harness(connection, api=api, gateway=Gateway(roles=("viewer",)))
    harness.submitted()
    # The assigned profile outranks the coarse role: a viewer whose profile ticks the box can
    # process the card, which is the whole point of the Security Profiles dialog.
    assert harness.call("POST", "/hold", body={"update_ids": ["TDSU-A-1"]})[0] == 200
    # Two asks, one box: submit is a write of this family too, and the hold is the second.
    assert api.route_keys == [STATUS_UPDATE_PRIVILEGE, STATUS_UPDATE_PRIVILEGE]


def test_every_write_of_the_family_answers_to_one_box(connection: sqlite3.Connection) -> None:
    api = AdministrationApi()
    harness = Harness(connection, api=api)
    harness.submitted()
    for tail in ("/submit", "/approve", "/reject", "/hold", "/remove-hold", "/override"):
        assert route_privilege("POST", BASE + tail, b"{}").key == STATUS_UPDATE_PRIVILEGE, tail
    assert route_privilege(
        "POST", BASE + "/TDSU-A-1/discussion", b"{}"
    ).key == STATUS_UPDATE_PRIVILEGE
    assert route_privilege("POST", BASE + "/TDSU-A-1/email", b"{}").key == (
        STATUS_UPDATE_PRIVILEGE
    )
    for tail in ("", "/cards", "/projects", "/catalogue", "/TDSU-A-1", "/TDSU-A-1/reviewers"):
        assert route_privilege("GET", BASE + tail, b"") is None, tail
    harness.call("POST", "/hold", body={"update_ids": ["TDSU-A-1"]})
    # submit (in ``harness.submitted``) and hold: both writes of the dialog asked the one box.
    assert api.route_keys == [STATUS_UPDATE_PRIVILEGE, STATUS_UPDATE_PRIVILEGE]


# -- the reads ---------------------------------------------------------------


def test_the_window_route_prints_the_dialogs_own_vocabulary(harness: Harness) -> None:
    status, _, payload = harness.call("GET", "")
    assert status == 200
    assert payload["contract_version"] == STATUS_UPDATE_CONTRACT_VERSION
    assert payload["privilege"] == STATUS_UPDATE_PRIVILEGE
    assert payload["states"] == list(STATUS_UPDATE_STATES)
    assert payload["filters"] == list(STATUS_UPDATE_FILTERS)
    assert payload["groups"] == list(STATUS_UPDATE_GROUPS)
    assert payload["actions"] == list(STATUS_UPDATE_ACTIONS)
    assert payload["approval_rules"] == list(APPROVAL_RULES)
    assert payload["discussion_filters"] == list(DISCUSSION_FILTERS)
    assert payload["discussion_sorts"] == list(DISCUSSION_SORTS)
    assert [row["field"] for row in payload["fields"]] == list(PROGRESS_TRACKED_FIELDS)
    assert payload["review_possible"] is True
    assert payload["refusal"] is None
    # Ch.14's two printed button rules, carried to the client rather than re-typed there.
    assert payload["button_rules"] == {
        "hold": "available in Pending view",
        "remove_hold": "available in Held view",
    }


def test_ch11s_note_blocks_the_window_and_every_action(connection: sqlite3.Connection) -> None:
    """"You cannot review status updates for… projects that are checked out" (Ch.11)."""
    harness = Harness(
        connection,
        api=AdministrationApi(),
        readiness=LeaseReviewReadiness(lease=FakeLease("other-user")),
    )
    status, _, payload = harness.call("GET", "")
    assert payload["review_possible"] is False
    assert payload["refusal"]["code"] == "PROJECT_CHECKED_OUT"
    assert payload["refusal"]["detail"] == {"checked_out_by": "other-user"}
    assert harness.call("GET", "/cards")[0] == 200  # the queue is still readable
    harness.submitted()
    status, _, payload = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert (status, payload["code"]) == (409, "PROJECT_CHECKED_OUT")
    assert payload["message_key"] == "error.status_update.project_checked_out"
    assert payload["retryable"] is False  # 409 says no to the request as it stands
    assert harness.audit.last("status_update.refused")["entity_id"] == "PROJECT_CHECKED_OUT"
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 10.0


def test_the_offline_clause_of_the_same_note_is_reported_when_a_runtime_can_observe_it(
    connection: sqlite3.Connection,
) -> None:
    harness = Harness(
        connection,
        api=AdministrationApi(),
        readiness=LeaseReviewReadiness(lease=FakeLease(), offline=lambda: True),
    )
    status, _, payload = harness.call("GET", "")
    assert payload["refusal"]["code"] == "OFFLINE_MODE"
    harness.submitted()
    assert harness.call("POST", "/hold", body={"update_ids": ["TDSU-A-1"]})[0] == 409


def test_the_catalogue_route_answers_both_locales(harness: Harness) -> None:
    status, _, payload = harness.call("GET", "/catalogue")
    assert status == 200
    assert payload["contract_version"] == STATUS_UPDATE_CONTRACT_VERSION
    assert payload == {
        **catalogue(locale="en"),
        "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
    }
    _, _, fa = harness.call("GET", "/catalogue", query="locale=fa")
    assert fa["locale"] == "fa"
    assert fa["title"] == "بروزرسانی‌های وضعیت"
    # Only the labels move with the locale: the ids are the contract the client posts back.
    assert [row["id"] for row in fa["states"]] == list(STATUS_UPDATE_STATES)
    assert [row["id"] for row in fa["actions"]] == list(STATUS_UPDATE_ACTIONS)
    assert [row["label"] for row in fa["states"]] != [
        row["label"] for row in payload["states"]
    ]
    # Ch.14 prints the five buttons themselves, so a Persian window cannot be left reading English
    # captions between Persian ones. The ids the client posts back stay exactly as shipped.
    assert [row["label"] for row in fa["actions"]] == [
        "تأیید", "رد", "نگه‌داشت", "برداشتن نگه‌داشت", "بازنویسی",
    ]
    assert [row["label"] for row in payload["actions"]] == [
        "Approve", "Reject", "Hold", "Remove Hold", "Override",
    ]


def test_the_cards_route_honours_the_toolbar(harness: Harness) -> None:
    harness.submitted("A-1")
    harness.submitted("A-2")
    status, _, payload = harness.call("GET", "/cards")
    assert status == 200
    assert payload["contract_version"] == STATUS_UPDATE_CONTRACT_VERSION
    assert payload["state"] is None
    assert payload["group_by"] == "project"
    assert payload["total"] == 2
    assert payload["counts"] == {"pending": 2, "held": 0, "rejected": 0}
    assert [row["key"] for row in payload["groups"]] == [SCOPE.project_id]
    assert [row["activity_id"] for row in payload["groups"][0]["cards"]] == ["A-2", "A-1"]
    card = payload["groups"][0]["cards"][0]
    assert card["update_id"] == "TDSU-A-2"
    assert card["activity_name"] == "A-2 name"
    assert card["wbs_id"] == "W2"
    assert card["resource_id"] == "R-2"
    assert [row["field"] for row in card["changes"]] == ["actual_start", "percent_complete"]
    # ``newest=no`` prints the queue in submission order, the other reading of the same list.
    _, _, oldest = harness.call("GET", "/cards", query="newest=no")
    assert [row["activity_id"] for row in oldest["groups"][0]["cards"]] == ["A-1", "A-2"]
    # Group By: "select whether to group the list by Project, Resource, or Review".
    _, _, by_resource = harness.call("GET", "/cards", query="group_by=resource")
    assert [row["key"] for row in by_resource["groups"]] == ["R-1", "R-2"]
    assert [row["count"] for row in by_resource["groups"]] == [1, 1]
    _, _, by_review = harness.call("GET", "/cards", query="group_by=review")
    assert [row["label"] for row in by_review["groups"]] == ["Review Required"]
    # The Search box over the cards.
    _, _, searched = harness.call("GET", "/cards", query="search=a-2")
    assert searched["total"] == 1
    assert searched["groups"][0]["cards"][0]["activity_id"] == "A-2"
    assert searched["counts"] == {"pending": 2, "held": 0, "rejected": 0}  # counts stay the queue's
    _, _, filtered = harness.call("GET", "/cards", query="state=held")
    assert filtered["total"] == 0
    assert filtered["state"] == "held"
    _, _, only_r2 = harness.call("GET", "/cards", query="resource_id=R-2")
    assert [row["activity_id"] for row in only_r2["groups"][0]["cards"]] == ["A-2"]


def test_a_card_reports_the_activity_it_was_submitted_against(harness: Harness) -> None:
    """The Out-of-date column is a read of the live master, not a stored flag."""
    card = harness.submitted()
    harness.activities.save(
        replace(harness.activities.get(SCOPE, "A-1"), percent_complete=30.0),
        expected_revision=1,
    )
    _, _, payload = harness.call("GET", "/TDSU-A-1")
    assert payload["outdated"] is True
    _, _, cards = harness.call("GET", "/cards")
    printed = cards["groups"][0]["cards"][0]
    assert printed["outdated"] is True
    assert printed["drifted_fields"] == ["percent_complete"]
    assert printed["activity_exists"] is True
    assert printed["activity_status"]
    # The card keeps the submitted Old column even though the master has moved.
    assert [row["old"] for row in printed["changes"]] == [None, "10.0"]
    assert card["state"] == "pending"


def test_an_unknown_view_or_group_is_a_400_naming_the_value(harness: Harness) -> None:
    status, _, payload = harness.call("GET", "/cards", query="state=archived")
    assert (status, payload["code"]) == (400, "INVALID_STATE")
    assert payload["details"] == {"state": "archived"}
    assert payload["message_key"] == "error.status_update.invalid_state"
    status, _, payload = harness.call("GET", "/cards", query="group_by=wbs")
    assert (status, payload["code"]) == (400, "INVALID_GROUP_BY")


def test_the_project_list_prints_the_three_counts_beside_the_project(harness: Harness) -> None:
    harness.submitted("A-1")
    harness.submitted("A-2")
    harness.call("POST", "/hold", body={"update_ids": ["TDSU-A-2"]})
    status, _, payload = harness.call("GET", "/projects")
    assert status == 200
    assert payload["contract_version"] == STATUS_UPDATE_CONTRACT_VERSION
    assert payload["projects"] == [
        {
            "project_id": "P1",
            "project_name": "Tower Phase 1",
            "searchable": "tower phase 1 p1",
            "pending": 1,
            "held": 1,
            "rejected": 0,
            "total": 2,
        }
    ]
    assert harness.call("GET", "/projects", query="search=harbour")[2]["projects"] == []
    assert harness.call("GET", "/projects", query="search=tower")[2]["projects"] == (
        payload["projects"]
    )


def test_more_dialog_columns_come_from_the_registers_that_own_them(
    connection: sqlite3.Connection,
) -> None:
    """Ch.14's More…: "Activity codes and their values, and UDFs and their values"."""
    rows = [{"code": "Discipline", "name": "Discipline", "value": "Structural"}]
    wired = Harness(connection, api=AdministrationApi(), codes=Codes(rows),
                    udf=Udfs([{"udf": "Pour", "value": "3"}]))
    card = wired.submitted()
    status, _, payload = wired.call("GET", "/" + card["update_id"])
    assert status == 200
    assert payload["update_id"] == "TDSU-A-1"
    assert payload["activity_id"] == "A-1"
    assert payload["activity_name"] == "A-1 name"
    assert payload["project"] == "Tower Phase 1"
    assert payload["wbs"] == "W1"
    assert payload["submitted_user"] == "team-1"
    assert payload["submitted_date"]
    assert payload["activity_codes"] == rows
    assert payload["codes_from"] == "code-assignments"
    assert payload["udf_values"] == [{"udf": "Pour", "value": "3"}]
    assert payload["udfs_from"] == "udf-values"
    assert payload["held_date_available"] is False
    assert payload["rejected_date_available"] is False
    assert payload["outdated"] is False
    assert wired.codes.seen == ["A-1"]

    # An unwired register says so instead of printing an empty column; an unreadable one says
    # that too, because a code list this session cannot read is not a code list that is empty.
    bare = Harness(connection, api=AdministrationApi())
    assert bare.submitted()["update_id"] == "TDSU-A-1-2"
    _, _, payload = bare.call("GET", "/TDSU-A-1-2")
    assert payload["codes_from"] == "activity-master"
    assert payload["udfs_from"] == "activity-master"
    broken = Harness(connection, api=AdministrationApi(), codes=Codes(raises=True))
    broken_card = broken.submitted("A-2")
    _, _, payload = broken.call("GET", "/" + broken_card["update_id"])
    assert payload["codes_from"] == "code-assignments:unavailable"
    assert payload["activity_codes"] == []


def test_an_update_this_project_does_not_have_is_a_404(harness: Harness) -> None:
    for tail in ("/TDSU-NOPE", "/TDSU-NOPE/reviewers", "/TDSU-NOPE/discussion"):
        status, _, payload = harness.call("GET", tail)
        assert (status, payload["code"]) == (404, "UNKNOWN_UPDATE"), tail
        assert payload["message_key"] == "error.status_update.unknown_update"
        assert payload["retryable"] is False


def test_the_reviewers_card_prints_the_rule_and_who_has_acted(harness: Harness) -> None:
    harness.submitted("A-1", approval_rule="all", required_reviewer_ids=["rev-1", "rev-2"])
    harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    status, _, payload = harness.call("GET", "/TDSU-A-1/reviewers")
    assert status == 200
    assert payload["update_id"] == "TDSU-A-1"
    assert payload["approval_rule"] == "all"
    assert payload["rule_label"] == "All assigned reviewers must approve before it is accepted"
    assert payload["assigned_reviewer_ids"] == ["rev-1", "rev-2"]
    assert payload["required_reviewer_ids"] == ["rev-1", "rev-2"]
    assert payload["approved_by"] == ["rev-1"]
    assert payload["pending_reviewer_ids"] == ["rev-2"]
    assert [row["action"] for row in payload["reviews"]] == ["approve"]
    # "approved by any one of the assigned reviewers" is the other label, for the other rule.
    other = harness.submitted("A-2")
    _, _, reviewers = harness.call("GET", "/" + other["update_id"] + "/reviewers")
    assert reviewers["rule_label"] == "Any one assigned reviewer can approve"


def test_the_discussion_dialog_honours_its_two_option_rows(harness: Harness) -> None:
    harness.submitted()
    harness.call("POST", "/TDSU-A-1/discussion", body={"body": "Why 55?"})
    other = Harness(
        harness.connection, clock=harness.clock, gateway=Gateway(user_id="rev-2")
    )
    other.call("POST", "/TDSU-A-1/discussion", body={"body": "Site report says 60."})
    _, _, payload = harness.call("GET", "/TDSU-A-1/discussion")
    assert payload["order"] == "oldest"  # the thread reads top-down, as the dialog does
    assert [row["author"] for row in payload["entries"]] == ["rev-1", "rev-2"]
    _, _, newest = harness.call("GET", "/TDSU-A-1/discussion", query="order=newest")
    assert [row["author"] for row in newest["entries"]] == ["rev-2", "rev-1"]
    _, _, sent = harness.call("GET", "/TDSU-A-1/discussion", query="show=sent&viewer=rev-1")
    assert [row["author"] for row in sent["entries"]] == ["rev-1"]
    _, _, received = harness.call(
        "GET", "/TDSU-A-1/discussion", query="show=received&viewer=rev-1"
    )
    assert [row["author"] for row in received["entries"]] == ["rev-2"]
    # Ch.11's two option rows speak of "you", and the browser is never told a user id, so the session
    # is the honest source for the split: rev-1's read without ?viewer= still calls its own entry sent.
    _, _, blind = harness.call("GET", "/TDSU-A-1/discussion", query="show=sent")
    assert blind["viewer"] == "rev-1"
    assert [row["author"] for row in blind["entries"]] == ["rev-1"]
    # The same thread, read by the other author, has the halves swapped — which is what makes the
    # label mean something to whoever is looking at it rather than to whoever wrote the query.
    _, _, theirs = other.call("GET", "/TDSU-A-1/discussion", query="show=received")
    assert theirs["viewer"] == "rev-2"
    assert [row["author"] for row in theirs["entries"]] == ["rev-1"]
    status, _, payload = harness.call("GET", "/TDSU-A-1/discussion", query="show=mine")
    assert (status, payload["code"]) == (400, "INVALID_DISCUSSION_FILTER")


# -- the writes ---------------------------------------------------------------


def test_submit_records_the_update_and_touches_nothing(harness: Harness) -> None:
    """Ch.11: updates "must be approved before they are applied"."""
    before = harness.activities.get(SCOPE, "A-1")
    status, _, payload = harness.call("POST", "/submit", body={
        "activity_id": "A-1",
        "expected_revision": before.record_revision,
        "proposed": dict(PROPOSED),
        "reviewer_ids": ["rev-1"],
        "approval_rule": "any",
        "submitted_user": "team-1",
    })
    assert status == 201
    assert payload["result"] == "submitted"
    card = payload["update"]
    assert card["update_id"] == "TDSU-A-1"  # the id the client needs to re-open the card
    assert card["state"] == "pending"
    assert [row["field"] for row in card["changes"]] == ["actual_start", "percent_complete"]
    assert [row["new"] for row in card["changes"]] == ["2026-12-05", "55"]
    assert card["required_reviewer_ids"] == ["rev-1"]
    assert harness.activities.get(SCOPE, "A-1") == before  # nothing applied
    assert harness.progress.calls == []
    assert harness.audit.last("status_update.submit")["entity_id"] == "TDSU-A-1"


def test_a_submit_cannot_claim_a_before_value_the_activity_never_had(harness: Harness) -> None:
    status, _, payload = harness.call("POST", "/submit", body={
        "activity_id": "A-1",
        "expected_revision": 99,
        "changes": [{"field": "percent_complete", "old": "40", "new": "55"}],
        "reviewer_ids": ["rev-1"],
    })
    assert (status, payload["code"]) == (409, "ACTIVITY_REVISION_STALE")
    assert payload["details"] == {"activity_id": "A-1", "stored_revision": 1}
    unknown = harness.call("POST", "/submit", body={
        "activity_id": "A-9",
        "expected_revision": 1,
        "changes": [{"field": "percent_complete", "new": "55"}],
        "reviewer_ids": ["rev-1"],
    })
    assert (unknown[0], unknown[2]["code"]) == (404, "ACTIVITY_NOT_FOUND")
    # The change set the client sent is read from the stored record, not from this claim: the Old
    # column it printed is the one the register keeps.
    assert harness.register.updates(SCOPE.tenant_id, SCOPE.project_id) == []


def test_approve_writes_the_progress_onto_the_activity(harness: Harness) -> None:
    """Ch.14's Approve button: "Applies the data from the selected status updates to the
    associated activities", which is what the register and the master must both show."""
    harness.submitted()
    status, _, payload = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert status == 200
    assert payload["result"] == "approve"
    assert (payload["selected"], payload["applied"], payload["refused"]) == (1, 1, 0)
    receipt = payload["receipts"][0]
    assert receipt["state"] == "approved"
    assert receipt["applied"] is True
    assert receipt["awaiting_reviewer_ids"] == []
    assert receipt["applied_revision"] == 2
    assert receipt["write"]["fields_tracked"] == 2

    written = harness.activities.get(SCOPE, "A-1")
    assert written.percent_complete == 55.0
    assert written.record_revision == 2
    assert written.actual_start == date(2026, 12, 5)
    assert harness.progress.calls == [("A-1", 1)]
    assert harness.review_actions("TDSU-A-1") == ["approve"]

    # The card leaves the Pending view because its state was written, and the counts follow.
    _, _, cards = harness.call("GET", "/cards", query="state=pending")
    assert cards["total"] == 0
    _, _, projects = harness.call("GET", "/projects")
    assert projects["projects"][0]["total"] == 0
    assert harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})[2]["receipts"][0][
        "error"
    ] == "STATE_NOT_ALLOWED"


def test_an_approve_that_cannot_write_leaves_no_approval_behind(
    connection: sqlite3.Connection,
) -> None:
    """A card must not read "approved" over data that was never applied."""
    harness = Harness(connection, api=AdministrationApi(), progress=None)
    harness.submitted()
    status, _, payload = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert status == 200
    assert payload["applied"] == 0 and payload["refused"] == 1
    assert payload["receipts"][0]["error"] == "PROGRESS_WRITE_UNAVAILABLE"
    assert harness.review_actions("TDSU-A-1") == []
    assert harness.register.updates(SCOPE.tenant_id, SCOPE.project_id)[0].state == "pending"
    assert _status_for("PROGRESS_WRITE_UNAVAILABLE") == 503
    # Once the deployment gap closes the same reviewer can approve it: the refusal was not
    # recorded as a decision.
    harness.service.progress = ProgressThroughRepository(harness.activities)
    again = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert (again[0], again[2]["applied"]) == (200, 1)
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 55.0


@pytest.mark.parametrize(
    "error, expected_code, expected_status",
    [
        (ActivityPersistenceError("REVISION_CONFLICT"), "ACTIVITY_WRITE_REFUSED", 409),
        (AuthorizationError("cross scope"), "PROGRESS_WRITE_FORBIDDEN", 403),
    ],
)
def test_a_refusal_from_the_write_boundary_is_the_cards_error_not_a_500(
    connection: sqlite3.Connection, error: Exception, expected_code: str, expected_status: int
) -> None:
    harness = Harness(connection, api=AdministrationApi(), progress=Refusing(error))
    harness.submitted()
    status, _, payload = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert status == 200  # the batch still answers per card
    assert payload["receipts"][0]["error"] == expected_code
    assert _status_for(expected_code) == expected_status
    assert _message_key(expected_code) == "error.status_update." + expected_code.lower()
    assert harness.review_actions("TDSU-A-1") == []
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 10.0


def test_a_batch_processes_each_card_on_its_own_merit(harness: Harness) -> None:
    """Ch.11's procedure selects "one or more status update cards"."""
    harness.submitted("A-1")
    harness.submitted("A-2", reviewer_ids=["rev-2"], required_reviewer_ids=["rev-2"])
    status, _, payload = harness.call(
        "POST", "/approve", body={"update_ids": ["TDSU-A-1", "TDSU-NOPE", "TDSU-A-2"]}
    )
    assert status == 200
    assert (payload["selected"], payload["applied"], payload["refused"]) == (3, 1, 2)
    assert [row["update_id"] for row in payload["receipts"]] == [
        "TDSU-A-1",
        "TDSU-NOPE",
        "TDSU-A-2",
    ]
    assert payload["receipts"][1]["error"] == "UNKNOWN_UPDATE"
    assert payload["receipts"][2]["error"] == "NOT_A_ASSIGNED_REVIEWER"
    assert _status_for("NOT_A_ASSIGNED_REVIEWER") == 403
    assert payload["receipts"][2]["detail"] == {
        "update_id": "TDSU-A-2",
        "reviewer_id": "rev-1",
    }
    # The first card was applied and the third was not; one flat failure would have hidden that.
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 55.0
    assert harness.activities.get(SCOPE, "A-2").percent_complete == 10.0


def test_the_reviewer_is_the_session_and_the_body_cannot_name_another(harness: Harness) -> None:
    harness.submitted("A-2", reviewer_ids=["rev-2"], required_reviewer_ids=["rev-2"])
    status, _, payload = harness.call(
        "POST",
        "/approve",
        body={"update_ids": ["TDSU-A-2"], "reviewer": "rev-2", "reviewer_id": "rev-2"},
    )
    assert status == 200
    assert payload["receipts"][0]["error"] == "NOT_A_ASSIGNED_REVIEWER"
    assert payload["receipts"][0]["detail"]["reviewer_id"] == "rev-1"  # the session's own id
    # And the same card does approve when its own reviewer opens the window.
    reviewer = Harness(harness.connection, clock=harness.clock, gateway=Gateway(user_id="rev-2"))
    status, _, payload = reviewer.call("POST", "/approve", body={"update_ids": ["TDSU-A-2"]})
    assert (status, payload["applied"]) == (200, 1)
    assert reviewer.activities.get(SCOPE, "A-2").percent_complete == 55.0
    assert reviewer.review_actions("TDSU-A-2") == ["approve"]


def test_hold_and_remove_hold_follow_the_printed_view_rules(harness: Harness) -> None:
    harness.submitted()
    status, _, payload = harness.call(
        "POST", "/hold", body={"update_ids": ["TDSU-A-1"], "reason": "await the survey"}
    )
    assert status == 200
    held = payload["receipts"][0]
    assert held["state"] == "held"
    assert held["held_at"]
    assert held["hold_reason"] == "await the survey"
    assert harness.review_actions("TDSU-A-1") == ["hold"]
    # Hold is printed in the Pending view and Remove Hold in the Held view; each answer from the
    # other view is that card's own refusal.
    _, _, again = harness.call("POST", "/hold", body={"update_ids": ["TDSU-A-1"]})
    assert again["receipts"][0]["error"] == "STATE_NOT_ALLOWED"
    assert again["receipts"][0]["detail"]["state"] == "held"
    _, _, cards = harness.call("GET", "/cards", query="state=held")
    assert [row["update_id"] for row in cards["groups"][0]["cards"]] == ["TDSU-A-1"]
    status, _, payload = harness.call("POST", "/remove-hold", body={"update_ids": ["TDSU-A-1"]})
    assert status == 200
    back = payload["receipts"][0]
    assert back["state"] == "pending"
    assert back["held_at"] == ""
    assert back["hold_reason"] == "await the survey"  # the reason stays in the register
    assert harness.review_actions("TDSU-A-1") == ["hold", "remove_hold"]
    _, _, details = harness.call("GET", "/TDSU-A-1")
    assert details["held_date_available"] is False  # the held date cleared with the hold


def test_reject_carries_the_dialogs_per_field_reasons_and_notify_box(harness: Harness) -> None:
    harness.submitted()
    status, _, payload = harness.call(
        "POST",
        "/reject",
        body={
            "update_ids": ["TDSU-A-1"],
            "comments": "the site report disagrees",
            "reasons": {"percent_complete": "counted before the pour cured"},
            "notify": "true",
        },
    )
    assert status == 200
    card = payload["receipts"][0]
    assert card["state"] == "rejected"
    assert card["rejected_at"]
    assert card["rejection_comments"] == "the site report disagrees"
    assert card["notify_submitter"] is True
    assert card["applied_revision"] is None
    reasons = {row["field"]: row["rejection_reason"] for row in card["changes"]}
    assert reasons["percent_complete"] == "counted before the pour cured"
    assert reasons["actual_start"] == ""
    assert harness.review_actions("TDSU-A-1") == ["reject"]
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 10.0
    # Rejected is the recorded terminal state: the card cannot be approved after it.
    _, _, rejected = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert rejected["receipts"][0]["error"] == "STATE_NOT_ALLOWED"
    _, _, cards = harness.call("GET", "/cards", query="state=rejected")
    assert cards["total"] == 1


def test_override_retypes_the_new_column_and_leaves_the_card_awaiting_approval(
    harness: Harness,
) -> None:
    harness.submitted()
    status, _, payload = harness.call(
        "POST",
        "/override",
        body={"update_ids": ["TDSU-A-1"], "values": {"percent_complete": "48"}, "notify": True},
    )
    assert status == 200
    card = payload["receipts"][0]
    assert card["state"] == "pending"
    assert card["overridden_at"]
    assert card["notify_submitter"] is True
    overridden = {row["field"]: row for row in card["changes"]}
    assert overridden["percent_complete"]["override"] == "48"
    assert overridden["percent_complete"]["proposed"] == "48"
    assert overridden["actual_start"]["override"] is None
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 10.0
    assert harness.review_actions("TDSU-A-1") == ["override"]
    # A field the card never changed is refused as that card's error, with the names listed. Checked
    # while the card is still reviewable: an approved card is refused on its state instead, and that
    # is a different rule (see the last three lines of this test).
    _, _, bogus = harness.call(
        "POST", "/override", body={"update_ids": ["TDSU-A-1"], "values": {"at_completion": "9"}}
    )
    assert bogus["receipts"][0]["error"] == "OVERRIDE_FIELD_NOT_IN_UPDATE"
    assert bogus["receipts"][0]["detail"] == {"fields": ["at_completion"]}
    # The refused override wrote nothing: the card still awaits this reviewer's approval.
    assert harness.review_actions("TDSU-A-1") == ["override"]
    # "After you have changed the data entered for the update, you can later approve the update."
    later = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert later[2]["receipts"][0]["applied"] is True
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 48.0
    # Approved is a processed state, so the same override now answers on the state, not the field.
    _, _, after = harness.call(
        "POST", "/override", body={"update_ids": ["TDSU-A-1"], "values": {"percent_complete": "9"}}
    )
    assert after["receipts"][0]["error"] == "STATE_NOT_ALLOWED"


def test_per_card_override_values_are_keyed_by_the_card(harness: Harness) -> None:
    harness.submitted("A-1")
    harness.submitted("A-2")
    _, _, payload = harness.call(
        "POST",
        "/override",
        body={
            "update_ids": ["TDSU-A-1", "TDSU-A-2"],
            "values": {
                "TDSU-A-1": {"percent_complete": "20"},
                "TDSU-A-2": {"percent_complete": "40"},
            },
        },
    )
    assert [row["changes"][1]["override"] for row in payload["receipts"]] == ["20", "40"]


def test_a_discussion_post_is_created_and_edited_in_place(harness: Harness) -> None:
    harness.submitted()
    status, _, payload = harness.call(
        "POST", "/TDSU-A-1/discussion", body={"body": "Confirm the pour date."}
    )
    assert status == 201
    entry = payload["entry"]
    assert entry["author"] == "rev-1"  # the session, never the body
    assert entry["body"] == "Confirm the pour date."
    assert entry["posted_at"]
    assert payload["result"] == "posted"
    status, _, again = harness.call(
        "POST",
        "/TDSU-A-1/discussion",
        body={"body": "Confirm the pour date, please.", "entry_id": entry["entry_id"]},
    )
    assert status == 201
    assert again["entry"]["entry_id"] == entry["entry_id"]
    _, _, thread = harness.call("GET", "/TDSU-A-1/discussion")
    assert [row["body"] for row in thread["entries"]] == ["Confirm the pour date, please."]
    empty = harness.call("POST", "/TDSU-A-1/discussion", body={"body": "   "})
    assert (empty[0], empty[2]["code"]) == (400, "EMPTY_DISCUSSION_ENTRY")
    missing = harness.call("POST", "/TDSU-NOPE/discussion", body={"body": "hello"})
    assert (missing[0], missing[2]["code"]) == (404, "UNKNOWN_UPDATE")


def test_send_email_records_the_request_without_claiming_a_transport(harness: Harness) -> None:
    harness.submitted()
    status, _, payload = harness.call(
        "POST",
        "/TDSU-A-1/email",
        body={"note": "please re-check", "recipients": ["team-1", "rev-2"]},
    )
    assert status == 200
    assert payload["result"] == "recorded"
    assert payload["delivered"] is False
    assert payload["recipients"] == ["team-1", "rev-2"]
    assert payload["update_id"] == "TDSU-A-1"
    assert harness.review_actions("TDSU-A-1") == ["email"]
    _, _, reviews = harness.call("GET", "/TDSU-A-1/reviewers")
    emailed = [row for row in reviews["reviews"] if row["action"] == "email"]
    assert [row["reviewer_id"] for row in emailed] == ["rev-1"]
    assert emailed[0]["detail"]["delivered"] is False
    # With no recipient list the card's own submitter is the audience Ch.14 implies.
    _, _, fallback = harness.call("POST", "/TDSU-A-1/email", body={"note": "ping"})
    assert fallback["recipients"] == ["team-1"]


# -- the request shape --------------------------------------------------------


def test_a_write_with_no_selection_is_refused_as_the_dialogs_own_rule(harness: Harness) -> None:
    harness.submitted()
    for tail in ("/approve", "/reject", "/hold", "/override"):
        status, _, payload = harness.call("POST", tail, body={})
        assert (status, payload["code"]) == (409, "NO_CARDS_SELECTED"), tail
        # ``update_id`` alone is the single-card form of the same selection.
        single = harness.call("POST", tail, body={"update_id": "TDSU-A-1"})
        assert single[0] == 200, (tail, single[2])
    scalar = harness.call("POST", "/approve", body={"update_ids": "TDSU-A-1"})
    assert (scalar[0], scalar[2]["code"]) == (400, "STATUS_UPDATE_IDS_REQUIRED")
    blank = harness.call("POST", "/approve", body={"update_ids": ["", "  "]})
    assert (blank[0], blank[2]["code"]) == (409, "NO_CARDS_SELECTED")


def test_a_malformed_body_is_answered_before_the_service_is_asked(harness: Harness) -> None:
    for raw in (b"not json", b"[1,2]", b'"a string"', b"\xff\xfe"):
        answered = harness.routes.handle(
            "POST", BASE + "/approve", cookies={SESSION_COOKIE: "sess-1"}, body=raw
        )
        status, _, payload = answered
        assert (status, json.loads(payload)["code"]) == (400, "REQUEST_BODY_INVALID"), raw
    assert harness.audit.actions() == []


def test_a_field_the_platform_does_not_track_is_a_400(harness: Harness) -> None:
    status, _, payload = harness.call("POST", "/submit", body={
        "activity_id": "A-1",
        "expected_revision": 1,
        "proposed": {"expected_duration": "7"},
        "reviewer_ids": ["rev-1"],
    })
    assert (status, payload["code"]) == (400, "UNKNOWN_PROGRESS_FIELD")
    assert payload["details"] == {"field": "expected_duration"}
    no_reviewers = harness.call("POST", "/submit", body={
        "activity_id": "A-1",
        "expected_revision": 1,
        "proposed": dict(PROPOSED),
    })
    assert (no_reviewers[0], no_reviewers[2]["code"]) == (400, "NO_REVIEWERS_ASSIGNED")
    bad_rule = harness.call("POST", "/submit", body={
        "activity_id": "A-1",
        "expected_revision": 1,
        "proposed": dict(PROPOSED),
        "reviewer_ids": ["rev-1"],
        "approval_rule": "majority",
    })
    assert (bad_rule[0], bad_rule[2]["code"]) == (400, "INVALID_APPROVAL_RULE")
    nothing = harness.call("POST", "/submit", body={
        "activity_id": "A-1",
        "expected_revision": 1,
        "reviewer_ids": ["rev-1"],
    })
    assert (nothing[0], nothing[2]["code"]) == (400, "NO_CHANGES_SUBMITTED")
    bad_revision = harness.call("POST", "/submit", body={
        "activity_id": "A-1",
        "expected_revision": "soon",
        "proposed": dict(PROPOSED),
        "reviewer_ids": ["rev-1"],
    })
    assert (bad_revision[0], bad_revision[2]["code"]) == (400, "INVALID_EXPECTED_REVISION")


def test_only_post_writes_and_get_reads_are_offered(harness: Harness) -> None:
    # The window has five buttons and one submit surface; a PUT to one of them is not a thing
    # Ch.14 prints, so it is refused rather than quietly reinterpreted.
    for verb in ("PUT", "PATCH", "DELETE"):
        status, _, payload = harness.call(verb, "/approve", body={"update_ids": ["TDSU-A-1"]})
        assert (status, payload["code"]) == (405, "METHOD_NOT_ALLOWED"), verb
    for tail in ("/submit/again", "/TDSU-A-1/discussion/1", "/TDSU-A-1/approve", "/cards/x"):
        status, _, payload = harness.call("POST", tail, body={})
        assert (status, payload["code"]) == (405, "METHOD_NOT_ALLOWED"), tail


def test_the_service_gate_is_a_second_answer_at_the_boundary(
    connection: sqlite3.Connection,
) -> None:
    # The composition root can hand the service the same privilege question; when it says no the
    # boundary passes that code through instead of inventing its own.
    harness = Harness(connection, gate=Gate("NOT_A_ASSIGNED_REVIEWER"))
    harness.submitted()
    status, _, payload = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert status == 403
    assert payload["code"] == "NOT_A_ASSIGNED_REVIEWER"
    assert harness.gate.seen == ["approve"]
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 10.0


# -- the envelope -------------------------------------------------------------


def test_every_answer_carries_the_contract_version(harness: Harness) -> None:
    harness.submitted()
    answers = [
        harness.call("GET", ""),
        harness.call("GET", "/catalogue"),
        harness.call("GET", "/cards"),
        harness.call("GET", "/projects"),
        harness.call("GET", "/TDSU-A-1"),
        harness.call("GET", "/TDSU-A-1/reviewers"),
        harness.call("GET", "/TDSU-A-1/discussion"),
        harness.call("POST", "/hold", body={"update_ids": ["TDSU-A-1"]}),
        harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]}),
        harness.call("GET", "/TDSU-NOPE"),
        harness.call("POST", "/approve", body={}),
        harness.call("PUT", "/hold", body={}),
    ]
    assert [payload["contract_version"] for _, _, payload in answers] == [
        STATUS_UPDATE_CONTRACT_VERSION
    ] * len(answers)
    for _, _, payload in answers:
        if payload.get("code"):
            assert payload["message_key"]
            assert isinstance(payload["available_actions"], list)


def test_a_refusal_is_exactly_the_documented_envelope(harness: Harness) -> None:
    status, _, payload = harness.call("GET", "/TDSU-NOPE")
    assert status == 404
    assert payload == {
        "code": "UNKNOWN_UPDATE",
        "retryable": False,
        "message_key": "error.status_update.unknown_update",
        "available_actions": [],
        "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
        "details": {"update_id": "TDSU-NOPE"},
    }


def test_the_status_table_is_exhaustive_for_the_services_vocabulary() -> None:
    expected = {
        "ACTIVITY_NOT_FOUND": 404,
        "UNKNOWN_UPDATE": 404,
        "NOT_A_ASSIGNED_REVIEWER": 403,
        "PROGRESS_WRITE_FORBIDDEN": 403,
        "ALREADY_APPROVED_BY_REVIEWER": 409,
        "OFFLINE_MODE": 409,
        "PROJECT_CHECKED_OUT": 409,
        "PROJECT_OPENED_EXCLUSIVELY": 409,
        "STATE_NOT_ALLOWED": 409,
        "NO_CARDS_SELECTED": 409,
        "ACTIVITY_REVISION_STALE": 409,
        "ACTIVITY_WRITE_REFUSED": 409,
        "PROGRESS_WRITE_UNAVAILABLE": 503,
        "EMPTY_DISCUSSION_ENTRY": 400,
        "EMPTY_PROGRESS_CHANGE": 400,
        "NO_CHANGES_SUBMITTED": 400,
        "NO_REVIEWERS_ASSIGNED": 400,
        "OVERRIDE_FIELD_NOT_IN_UPDATE": 400,
        "UNKNOWN_ACTION": 400,
        "UNKNOWN_PROGRESS_FIELD": 400,
        "INVALID_STATE": 400,
        "INVALID_GROUP_BY": 400,
        "INVALID_DISCUSSION_FILTER": 400,
        "INVALID_APPROVAL_RULE": 400,
        "INVALID_EXPECTED_REVISION": 400,
        "STATUS_UPDATE_IDS_REQUIRED": 400,
        "STATUS_UPDATE_FIELD_UNKNOWN": 400,
        "AUTHENTICATION_REQUIRED": 401,
        # A body that is not a JSON object is refused with the platform-wide name, whose key stays
        # generic on purpose: every p6 window answers it the same way.
        "REQUEST_BODY_INVALID": 400,
    }
    for code, status in expected.items():
        assert _status_for(code) == status, code
        if code == "REQUEST_BODY_INVALID":
            assert _message_key(code) == "error.request.invalid", code
            continue
        # A code that already carries the window's own namespace does not say it twice in the key.
        assert _message_key(code) == (
            "error.status_update." + code.removeprefix("STATUS_UPDATE_").lower()
        ), code
    assert _status_for("SOMETHING_NEW") == 400
    assert _message_key("SOMETHING_NEW") == "error.request.invalid"
    assert _message_key("STATUS_UPDATE_WRITE_NOT_AUTHORIZED") == (
        "error.status_update.write_not_authorized"
    )
    # Every name the boundary maps has to be a name this family can actually produce. A table entry
    # with no raise site is how a dead code survives review and then misleads the next reader of the
    # status map, so it is measured rather than trusted: the code has to be quoted in a product
    # module at least twice -- once in the set, once where it is raised.
    declared = _BAD_REQUEST | _NOT_FOUND | _FORBIDDEN | _CONFLICT | _UNAVAILABLE
    # The table is the whole map: every name a status set carries is listed here, and the names it
    # adds beyond those sets answer through the helpers' own branches -- the ``INVALID_`` query
    # refusals by the 400 default, the session refusal by its explicit test.
    assert declared <= set(expected), sorted(declared - set(expected))
    assert set(expected) - declared <= {
        code
        for code in expected
        if code.startswith("INVALID_")
        or code in {"AUTHENTICATION_REQUIRED", "REQUEST_BODY_INVALID"}
    }, sorted(set(expected) - declared)
    product = inspect.getsource(status_update_module) + inspect.getsource(
        status_update_routes_module
    )
    for code in sorted(declared):
        assert product.count(f'"{code}"') >= 2, code


def test_an_audit_failure_never_costs_the_user_their_action(
    connection: sqlite3.Connection,
) -> None:
    harness = Harness(connection, audit=ExplodingAudit())
    harness.submitted()
    status, _, payload = harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1"]})
    assert status == 200
    assert payload["applied"] == 1
    assert harness.activities.get(SCOPE, "A-1").percent_complete == 55.0
    assert harness.review_actions("TDSU-A-1") == ["approve"]


def test_a_write_that_reaches_the_service_is_audited_with_the_cards_it_touched(
    harness: Harness,
) -> None:
    harness.submitted("A-1")
    harness.submitted("A-2")
    harness.call("POST", "/approve", body={"update_ids": ["TDSU-A-1", "TDSU-NOPE"]})
    row = harness.audit.last("status_update.approve")
    assert row["tenant_id"] == SCOPE.tenant_id
    assert row["project_id"] == SCOPE.project_id
    assert row["actor_user_id"] == "rev-1"
    assert row["entity_kind"] == "status_update"
    assert row["detail"]["update_ids"] == ["TDSU-A-1", "TDSU-NOPE"]
    assert row["detail"]["applied"] == 1
    # The proposed values are not copied into the audit trail; the register already holds them.
    assert "changes" not in json.dumps(row["detail"])
    assert harness.audit.actions().count("status_update.submit") == 2
    assert harness.audit.actions().count("status_update.approve") == 1


def test_an_encoded_card_id_reaches_the_register_decoded(harness: Harness) -> None:
    harness.submitted()
    status, _, payload = harness.call("GET", "/TDSU%2DA-1")
    assert status == 200
    assert payload["update_id"] == "TDSU-A-1"
