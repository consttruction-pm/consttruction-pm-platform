"""The Top Down Estimation HTTP surface: twelve routes, one envelope, one privilege box (TOOLS-006).

``test_top_down_estimation.py`` measures the arithmetic and
``test_top_down_estimation_persistence.py`` the register. What is proven here is the boundary the
window actually calls: that every documented route answers, that a refusal carries the code and the
``message_key`` the client needs instead of a prose error, and that the one box the reference
product names for this window decides every write —

    "To apply top-down estimations to a project, you must have the "Add/Edit Activities Except
    Relationships" privilege, which is set in the Security Profiles dialog box." (printed "Page 29
    of 31")

— while the browsing stays on the ordinary project read, because Ch.11 gates the apply and not the
dialog. The Apply half is checked where it matters most: that it moved only Remaining Units, that
its receipt reports that as an observed fact, and that a write refused half-way leaves neither a
history row nor a changed assignment behind.

Every code, status and key name below was read off the live router rather than written from the
docstring, so this file also documents ``p6-top-down-estimation.v1`` at the boundary.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.top_down_estimation_routes import (
    SESSION_COOKIE,
    TopDownEstimationHttpRoutes,
    _message_key,
    _parse_scope,
    _status_for,
)
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_repository import P6Resource, SQLiteP6ResourceRepository
from construction_pm.privilege_gates import (
    ENGINEERING_MODULE,
    GateDecision,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    route_privilege,
)
from construction_pm.scheduling.activity import ActivityStatus
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.top_down_estimation import (
    P6_TOP_DOWN_ESTIMATION_CONTRACT,
    SYSTEM_CHARACTERISTICS,
)
from construction_pm.top_down_estimation_application import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
    TopDownEstimationService,
)
from construction_pm.top_down_estimation_persistence import (
    RECORD_COLUMNS,
    SQLiteTopDownEstimationRegister,
    TOP_DOWN_ESTIMATION_TABLES,
    WEIGHT_COLUMNS,
    TopDownEstimationPersistenceError,
)
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster

SCOPE = BackendScope("tenant-1", "proj-1", 7)
BASE = "/api/projects/proj-1/p6/top-down-estimation"
FIXED_NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)

WEIGHT_HELP = 'Ch.11: "you must first assign estimation weights to WBS elements and activities"'
ACTIVITY_WEIGHTS = [
    {"scope_kind": "activity", "scope_id": "A1", "weight": 60},
    {"scope_kind": "activity", "scope_id": "A2", "weight": 40},
]
LABOR_PLAN = {"method": "prior_experience", "resource_class": "labor", "wbs_id": "W1", "units": 100}
# The fourteen characteristics in the order the catalogue lists them, scored to the total Ch.11's
# example needs: 3+3+2+2+3+4+3+3+3+4+2+3+2+3 is the TDI 40 that makes VAF 1.05.
CHARACTERISTIC_SCORES = [3, 3, 2, 2, 3, 4, 3, 3, 3, 4, 2, 3, 2, 3]
CHARACTERISTIC_BODY = dict(zip(SYSTEM_CHARACTERISTICS, CHARACTERISTIC_SCORES))


class Clock:
    """The router wants ``.now()``; the service wants a callable — both are honoured here."""

    def now(self) -> datetime:
        return FIXED_NOW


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
    """A session whose project, roles and scope can each be made to fail."""

    def __init__(
        self,
        *,
        roles: tuple[str, ...] = ("planner",),
        unknown_session: bool = False,
        no_project: bool = False,
        foreign_tenant: bool = False,
        context_project: str = SCOPE.project_id,
    ) -> None:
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
        return type("S", (), {"user_id": "user-1", "tenant_id": SCOPE.tenant_id,
                              "roles": self.roles})()

    def open_project(self, session_id: str, project_id: str, *, now: datetime) -> Any:
        self.seen.append(("project", project_id))
        if self.no_project:
            raise ProjectLifecycleError("not a member")

        class Context:
            revision = SCOPE.project_revision
            tenant_id = SCOPE.tenant_id

            def __init__(self, project_id: str, *, auth_tenant: str) -> None:
                self.project_id = project_id
                self.auth_tenant = auth_tenant

            def authorization_context(self, roles):
                # A real context hands back the scope it was opened for; an ``auth_tenant`` that
                # differs from the context's own tenant is the only way the router's cross-scope
                # guard can be seen to fire, so that asymmetry is what this stub allows.
                return AuthorizationContext(
                    tenant_id=self.auth_tenant,
                    project_id=self.project_id,
                    user_id="user-1",
                    roles=frozenset(roles),
                )

        return type("R", (), {"context": Context(
            self.context_project,
            auth_tenant="tenant-2" if self.foreign_tenant else SCOPE.tenant_id,
        )})()


class AdministrationApi:
    """Answers the two matrices the router asks: the module checkbox and the profile box."""

    def __init__(self, *, module_allowed: bool = True, decision: GateDecision | None = None) -> None:
        self.module_allowed = module_allowed
        self.decision = decision
        self.route_keys: list[Any] = []

    def module_gate(self, *, user_id: str, tenant_id: str, roles: Any) -> GateDecision:
        return GateDecision(allowed=self.module_allowed, reason="module-off" if not self.module_allowed else "module-on")

    def mutation_gate(self, auth: Any, *, route: Any) -> GateDecision:
        self.route_keys.append(None if route is None else route.key)
        if self.decision is not None:
            # The matrix never refuses in the abstract: whatever it answers carries the route it
            # was asked about, which is what puts the privilege's own name in the refusal.
            return self.decision if self.decision.route is not None else replace(
                self.decision, route=route)
        return GateDecision(allowed=True, reason="profile-allowed", route=route)


@pytest.fixture()
def connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    wbs = SQLiteWBSMasterRepository(connection)
    for wbs_id, parent, code, name, sequence in (
        ("ROOT", None, "1", "Project", 1),
        ("W1", "ROOT", "1.1", "Foundation", 2),
        ("W2", "ROOT", "1.2", "Structure", 3),
        ("W3", "ROOT", "1.3", "Empty", 4),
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
    for activity_id, wbs_id, status in (
        ("A1", "W1", ActivityStatus.NOT_STARTED),
        ("A2", "W1", ActivityStatus.IN_PROGRESS),
        ("A3", "W2", ActivityStatus.COMPLETED),
        ("A4", "W1", ActivityStatus.NOT_STARTED),  # zero remaining units: finished in effect
        ("A5", "W3", ActivityStatus.NOT_STARTED),  # no labor assignment at all
    ):
        activities.save(
            ActivityMaster(
                scope=SCOPE,
                activity_id=activity_id,
                duration_value=Decimal("5"),
                duration_unit=DurationUnit.WORKING_DAY,
                name=activity_id,
                status=status,
                wbs_id=wbs_id,
            )
        )
    resources = SQLiteP6ResourceRepository(connection)
    for resource_id, name, kind, unit in (
        ("crew", "Crew", "labor", None),
        ("conc", "Concrete", "material", "m3"),
    ):
        resources.save(
            P6Resource(
                tenant_id=SCOPE.tenant_id,
                project_id=SCOPE.project_id,
                project_revision=SCOPE.project_revision,
                resource_id=resource_id,
                name=name,
                resource_type=kind,
                unit_of_measure=unit,
            )
        )
    assignments = SQLiteP6ResourceAssignmentRepository(connection)
    for assignment_id, activity_id, resource_id, remaining, units, cost in (
        ("RA1", "A1", "crew", "20", "40", "800"),
        ("RA2", "A2", "crew", "10", "30", "600"),
        ("RA3", "A3", "crew", "5", "25", "500"),
        ("RA4", "A4", "crew", "0", "16", "320"),
        ("RA5", "A5", "conc", "9", "9", "180"),
    ):
        assignments.upsert(
            P6ResourceAssignment(
                scope=SCOPE,
                assignment_id=assignment_id,
                activity_id=activity_id,
                resource_id=resource_id,
                units=Decimal(units),
                actual_units=Decimal("0"),
                remaining_units=Decimal(remaining),
                planned_cost=Decimal(cost),
                actual_cost=Decimal("0"),
                remaining_cost=Decimal(cost),
            )
        )
    connection.commit()
    return connection


class Harness:
    def __init__(self, *, connection: sqlite3.Connection, assignments: Any | None = None,
                 gateway: Gateway | None = None, api: AdministrationApi | None = None,
                 audit: RecordingAudit | None = None) -> None:
        self.connection = connection
        self.activities = SQLiteActivityMasterRepository(connection)
        self.wbs = SQLiteWBSMasterRepository(connection)
        self.assignments = assignments or SQLiteP6ResourceAssignmentRepository(connection)
        self.resources = SQLiteP6ResourceRepository(connection)
        self.register = SQLiteTopDownEstimationRegister(connection)
        self.gateway = gateway or Gateway()
        self.api = api
        self.audit = audit or RecordingAudit()
        self.routes = TopDownEstimationHttpRoutes(
            service=TopDownEstimationService(
                activities=self.activities,
                wbs=self.wbs,
                assignments=self.assignments,
                resources=self.resources,
                register=self.register,
                connection=connection,
                clock=Clock().now,
            ),
            sessions=self.gateway,
            administration_api=api,
            audit_recorder=self.audit,
            clock=Clock(),
        )

    def call(
        self,
        verb: str,
        tail: str = "",
        *,
        query: str = "",
        body: Any = None,
        raw: bytes | None = None,
        cookies: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], dict[str, Any]]:
        got = self.routes.handle(
            verb,
            BASE + tail + query,
            cookies={SESSION_COOKIE: "s1"} if cookies is None else cookies,
            body=(
                raw
                if raw is not None
                else (b"" if body is None else json.dumps(body).encode("utf-8"))
            ),
        )
        assert got is not None, (verb, tail, query)
        status, headers, payload = got
        return status, headers, json.loads(payload)


@pytest.fixture()
def harness(connection: sqlite3.Connection) -> Harness:
    return Harness(connection=connection)


def envelope(body: dict[str, Any]) -> dict[str, Any]:
    """The five keys every refusal answers with, plus the optional ``details``."""

    return {key: body[key] for key in body if key != "details"}


# -- the namespace -----------------------------------------------------------


def test_only_the_documented_namespace_is_claimed(harness: Harness) -> None:
    assert harness.routes.owns(BASE) is True
    assert harness.routes.owns(BASE + "/weights?scope_kind=wbs") is True
    assert harness.routes.owns("/api/projects/proj-1/p6/apply-actuals") is False
    # A near-miss namespace answers no route at all rather than shadowing another family.
    for foreign in (BASE + "x", "/api/projects//p6/top-down-estimation", "/api/projects/p1/top-down-estimation"):
        assert harness.routes.handle("GET", foreign, cookies={SESSION_COOKIE: "s1"}) is None, foreign
        assert _parse_scope(foreign) is None, foreign
    assert _parse_scope(BASE + "/history/td-1/apply") == (
        "proj-1",
        ["history", "td-1", "apply"],
    )


def test_a_request_without_a_session_is_answered_before_the_project_is_read(
    harness: Harness,
) -> None:
    status, _, body = harness.call("GET", "", cookies={})
    assert (status, body["code"]) == (401, "SESSION_REQUIRED")
    assert harness.gateway.seen == []  # the session was never looked up
    gone = Harness(connection=harness.connection, gateway=Gateway(unknown_session=True))
    status, _, body = gone.call("GET", "")
    assert (status, body["code"]) == (401, "SESSION_REQUIRED")


def test_no_membership_and_a_foreign_tenant_are_both_refused(harness: Harness) -> None:
    outside = Harness(connection=harness.connection, gateway=Gateway(no_project=True))
    status, _, body = outside.call("GET", "")
    assert (status, body["code"]) == (403, "AUTHORIZATION_DENIED")

    # A context whose tenant is not the project's tenant is a cross-scope read, not a
    # permission question: the row this window would show belongs to somebody else.
    crossed = Harness(connection=harness.connection, gateway=Gateway(foreign_tenant=True))
    status, _, body = crossed.call("GET", "")
    assert (status, body["code"], body["message_key"]) == (
        403,
        "CROSS_SCOPE_ACCESS",
        "error.authorization.denied",
    )


def test_a_read_needs_only_the_project_read_and_a_write_needs_more(harness: Harness) -> None:
    viewer = Harness(connection=harness.connection, gateway=Gateway(roles=("viewer",)))
    assert viewer.call("GET", "")[0] == 200  # browsing is not a privilege box
    status, _, body = viewer.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    assert (status, body["code"]) == (403, "TOP_DOWN_WRITE_NOT_AUTHORIZED")
    assert body["message_key"] == "error.top_down_estimation.write_not_authorized"
    # The refusal is audited against the box that is missing, not against the payload.
    denial = viewer.audit.last("top_down_estimation.denied")
    assert denial["entity_id"] == "TOP_DOWN_WRITE_NOT_AUTHORIZED"
    assert denial["actor_user_id"] == "user-1"

    stranger = Harness(connection=harness.connection, gateway=Gateway(roles=("observer",)))
    status, _, body = stranger.call("GET", "")
    assert (status, body["code"]) == (403, "AUTHORIZATION_DENIED")


def test_the_engineering_module_checkbox_is_asked_before_anything_else(
    connection: sqlite3.Connection,
) -> None:
    off = Harness(connection=connection, api=AdministrationApi(module_allowed=False))
    status, _, body = off.call("GET", "")
    assert (status, body["code"]) == (403, MODULE_DENIED)
    assert body["message_key"] == "error.module.denied"
    assert body["details"]["module"] == ENGINEERING_MODULE
    assert body["details"]["help_page"] == 60 and body["details"]["v26_page"] == 480
    assert off.audit.last("module.denied")["entity_id"] == ENGINEERING_MODULE


@pytest.mark.parametrize(
    "decision, expected_code, expected_key",
    [
        # An assigned profile that cleared the box answers with the box's own name, because
        # that is the thing the user is told to tick.
        (GateDecision(allowed=False, reason="profile-denied"), PRIVILEGE_DENIED, "error.privilege.denied"),
        # Anything else about the account is this window's own refusal.
        (GateDecision(allowed=False, reason="role-denied"), "TOP_DOWN_WRITE_NOT_AUTHORIZED",
         "error.top_down_estimation.write_not_authorized"),
    ],
)
def test_the_profile_matrix_decides_a_write_before_the_route_does(
    connection: sqlite3.Connection, decision: GateDecision, expected_code: str, expected_key: str
) -> None:
    api = AdministrationApi(decision=decision)
    harness = Harness(connection=connection, api=api)
    status, _, body = harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    assert status == 403
    assert body["code"] == expected_code
    assert body["message_key"] == expected_key
    if expected_code == PRIVILEGE_DENIED:
        # The refusal names the box Ch.11 names, in the words the Security Profiles dialog uses.
        assert body["details"]["privilege"] == "project.add_edit_activities_except_relationships"
        assert body["details"]["privilege_label"] == "Add/Edit Activities Except Relationships"
        assert body["details"]["reason"] == "profile-denied"
        assert (body["details"]["help_page"], body["details"]["v26_page"]) == (72, 492)
        assert harness.audit.last("privilege.denied")["entity_kind"] == "security"
    else:
        assert harness.audit.last("top_down_estimation.denied")["entity_id"] == (
            "TOP_DOWN_WRITE_NOT_AUTHORIZED"
        )


def test_the_route_the_gate_asks_is_the_top_down_box(harness: Harness) -> None:
    # Every write of this family answers to one box; the reads answer to none.
    api = AdministrationApi()
    gated = Harness(connection=harness.connection, api=api)
    assert gated.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})[0] == 200
    assert gated.call("POST", "/plan", body=LABOR_PLAN)[0] == 200
    assert gated.call("POST", "/save", body={**LABOR_PLAN, "name": "Box check"})[0] == 201
    assert api.route_keys == ["project.add_edit_activities_except_relationships"] * 3
    assert gated.call("GET", "/weights")[0] == 200
    assert len(api.route_keys) == 3  # a read never reaches the matrix
    declared = route_privilege("DELETE", BASE + "/weights", b"")
    assert declared is not None and declared.key == "project.add_edit_activities_except_relationships"


# -- the reads ---------------------------------------------------------------


def test_the_dialog_row_carries_the_browse_list_and_the_recorded_weights(harness: Harness) -> None:
    status, headers, row = harness.call("GET", "")
    assert status == 200
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert row["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
    assert [option["wbs_id"] for option in row["wbs_options"]] == ["ROOT", "W1", "W2", "W3"]
    root = row["wbs_options"][0]
    assert root["is_root"] is True and root["activities"] == 0
    assert row["wbs_options"][1]["activities"] == 3  # the element's own subtree
    # Nothing chosen yet: Help's "To estimate the entire project, select the root WBS element"
    # (printed "Page 27 of 31") is what the window opens on.
    assert row["selected_wbs"] == {
        "wbs_id": "ROOT", "code": "1", "name": "Project",
        "elements_in_scope": 4, "total_activities": 5,
    }
    assert row["resource"] is None
    assert [option["resource_id"] for option in row["resource_options"]] == ["conc", "crew"]
    assert row["resource_classes"] == ["labor", "nonlabor", "material"]
    assert row["methods"] == ["prior_experience", "function_point"]
    # Unfiltered, every class the project carries is counted; Current Units is the labor half only,
    # because material is estimated per resource ("their units of measure may differ").
    assert row["units_by_class"] == {"labor": "30.00", "material": "9.00", "nonlabor": "0.00"}
    assert row["current_units"] == "30.00"
    assert row["eligible_activities"] == 3
    assert row["weights_recorded"] == {"wbs": 0, "activity": 0}
    # The one box Ch.11 names, spelled for the client rather than for the log.
    assert row["privilege"]["key"] == "project.add_edit_activities_except_relationships"
    assert 'must have the "Add/Edit Activities Except Relationships" privilege' in (
        row["privilege"]["help"]
    )
    assert '(printed "Page 29 of 31")' in row["privilege"]["help"]


def test_the_row_answers_a_selected_wbs_and_resource(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    _, _, row = harness.call("GET", "", query="?wbs_id=W1&resource_id=crew")
    assert row["selected_wbs"]["wbs_id"] == "W1"
    assert row["selected_wbs"]["name"] == "Foundation"
    assert row["resource"]["resource_id"] == "crew"
    assert row["current_units"] == "30.00"  # RA1 20 + RA2 10, the two live crew assignments
    # The resource filter is a filter: Concrete sits on A5 in W3, so nothing material is counted.
    assert row["units_by_class"] == {"labor": "30.00", "material": "0.00", "nonlabor": "0.00"}
    assert row["eligible_activities"] == 2  # A4 is out at zero remaining, A5 has no crew
    assert row["weights_recorded"] == {"wbs": 0, "activity": 2}
    # An element of this project that holds no labour is still a legitimate selection: it answers
    # with the material it does hold rather than refusing.
    _, _, empty = harness.call("GET", "", query="?wbs_id=W3")
    assert empty["selected_wbs"]["wbs_id"] == "W3" and empty["eligible_activities"] == 1
    assert empty["current_units"] == "0.00"
    assert empty["units_by_class"] == {"labor": "0.00", "material": "9.00", "nonlabor": "0.00"}


def test_the_project_the_context_carries_decides_what_is_visible(
    connection: sqlite3.Connection,
) -> None:
    """The path names a project; the session's context is what the register is read for.

    A window that trusted the path would answer one project's history to another project's user,
    so the boundary is pinned here rather than only in the repository's WHERE clause.
    """

    home = Harness(connection=connection)
    home.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    saved = home.call("POST", "/save", body={**LABOR_PLAN, "name": "Ours"})[2]

    elsewhere = Harness(
        connection=connection,
        gateway=Gateway(context_project="proj-2"),
    )
    # Nothing of ours is visible: no WBS, so the row itself says which name it could not find.
    status, _, row = elsewhere.call("GET", "")
    assert (status, row["code"]) == (404, "TOP_DOWN_WBS_NOT_FOUND")
    assert row["details"] == {"wbs_id": ""}
    assert elsewhere.call("GET", "/weights")[2]["weights"] == []
    assert elsewhere.call("GET", "/history")[2]["estimates"] == []
    assert elsewhere.call("GET", "/" + saved["estimation_id"])[2]["code"] == (
        "TOP_DOWN_ESTIMATE_NOT_FOUND"
    )


def test_the_catalogue_answers_the_vocabularies_the_dialog_draws(harness: Harness) -> None:
    _, _, catalogue = harness.call("GET", "/catalogue")
    assert catalogue["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
    assert catalogue["complexity_levels"] == ["low", "average", "high"]
    assert [row["key"] for row in catalogue["function_point_element_types"]] == [
        "ILF", "EIF", "EI", "EO", "EQ"
    ]
    ilf = catalogue["function_point_element_types"][0]
    assert ilf["label"] == "Internal Logical File (ILF)"
    assert ilf["weights"] == {"low": "7", "average": "10", "high": "15"}
    assert len(catalogue["system_characteristics"]) == 14
    assert catalogue["system_characteristics"][0]["characteristic"] == "Data communications"
    assert [item["value"] for item in catalogue["system_characteristics"][0]["values"]] == [
        0, 1, 2, 3, 4, 5
    ]
    assert catalogue["system_characteristics"][0]["values"][0]["description"] == "No influence."
    # Help v26 gives the count and the scale but not the fourteen names, so the catalogue says so.
    assert "not the fourteen names" in catalogue["characteristics_basis"]
    assert [row["key"] for row in catalogue["resource_classes"]] == ["labor", "nonlabor", "material"]
    assert [row["key"] for row in catalogue["methods"]] == ["prior_experience", "function_point"]
    assert {row["key"]: row["resource_required"] for row in catalogue["resource_classes"]} == {
        "labor": False, "nonlabor": False, "material": True
    }
    assert catalogue["rules"]["privilege"] == (
        "project.add_edit_activities_except_relationships (printed \"Page 29 of 31\")"
    )
    assert catalogue["rules"]["expenses"] == (
        "a top-down estimation writes no cost column (printed \"Page 27 of 31\")"
    )
    # Ch.11's worked example is the arithmetic the client must not re-derive on its own.
    assert catalogue["rules"]["adjustment"] == (
        "adjusted_units = estimated_units * (1 + adjustment_percent / 100)"
    )
    assert "400.00h adjusted at 50% displays 600.00h" in catalogue["rules"]["adjustment_help"]
    # Where the weights requirement comes from, in the catalogue's own words and with its page.
    assert "estimated weights of the WBS elements and the activities" in (
        catalogue["rules"]["distribution"]
    )
    # Every rule but the bare formula states the Help page it was read from.
    uncited = [key for key, rule in catalogue["rules"].items() if '(printed "Page' not in rule]
    assert uncited == ["adjustment"]


def test_the_history_list_filters_pages_and_answers_newest_first(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    first = harness.call("POST", "/save", body={**LABOR_PLAN, "name": "First"})[2]
    second = harness.call(
        "POST", "/save",
        body={**LABOR_PLAN, "wbs_id": "ROOT", "name": "Second", "assumptions": "whole project"},
    )[2]
    _, _, listed = harness.call("GET", "/history")
    assert listed["limit"] == DEFAULT_LIST_LIMIT and listed["max_limit"] == MAX_LIST_LIMIT
    assert listed["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
    ids = [row["estimation_id"] for row in listed["estimates"]]
    assert set(ids) == {first["estimation_id"], second["estimation_id"]}
    row = [item for item in listed["estimates"] if item["estimation_id"] == first["estimation_id"]][0]
    assert row["name"] == "First"
    assert row["method_label"] == "Prior Experience"
    assert row["adjusted_units"] == "100.00"
    assert row["units"] == "100"
    assert row["total_activities"] == 2
    assert row["apply_count"] == 0 and row["applied_at"] is None
    # The Date column of Ch.14's History list is what the order comes from, and both saves here
    # carry the same instant, so the order that survives is the register's own.
    _, _, narrowed = harness.call("GET", "/history", query="?wbs_id=W1")
    assert [item["estimation_id"] for item in narrowed["estimates"]] == [first["estimation_id"]]
    _, _, by_method = harness.call("GET", "/history", query="?method=function_point")
    assert by_method["estimates"] == []
    _, _, paged = harness.call("GET", "/history", query="?limit=1")
    assert len(paged["estimates"]) == 1 and paged["limit"] == 1


@pytest.mark.parametrize("query", ["?limit=0", "?limit=-3", "?limit=abc", "?limit=%d" % (MAX_LIST_LIMIT + 1)])
def test_a_page_size_outside_the_contract_is_refused(harness: Harness, query: str) -> None:
    status, _, body = harness.call("GET", "/history", query=query)
    assert status == 400 and body["code"] == "TOP_DOWN_LIMIT_INVALID"
    assert body["message_key"] == "error.top_down_estimation.limit"


def test_one_saved_estimate_opens_with_the_plan_it_was_saved_with(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    _, _, saved = harness.call("POST", "/save", body={**LABOR_PLAN, "name": "Foundation estimate",
                                                     "assumptions": "based on the last plant",
                                                     "notes": "reviewed"})
    status, _, record = harness.call("GET", "/" + saved["estimation_id"])
    assert status == 200
    assert record["name"] == "Foundation estimate"
    assert record["assumptions"] == "based on the last plant"
    assert record["notes"] == "reviewed"
    assert record["details"] == {}  # Ch.14: Details is blank for Prior Experience
    assert [row["activity_id"] for row in record["plan"]["rows"]] == ["A1", "A2"]
    assert record["plan"]["total_units"] == "100.00"
    # The same row through the list, without the plan blob.
    _, _, listed = harness.call("GET", "/history")
    assert "plan" not in listed["estimates"][0]


def test_an_estimate_this_project_does_not_have_is_404_not_an_empty_body(harness: Harness) -> None:
    status, _, body = harness.call("GET", "/no-such-estimate")
    assert status == 404
    assert envelope(body) == {
        "code": "TOP_DOWN_ESTIMATE_NOT_FOUND",
        "retryable": False,
        "message_key": "error.top_down_estimation.estimate_not_found",
        "available_actions": [],
        "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
    }
    assert body["details"] == {"estimation_id": "no-such-estimate"}
    replay = harness.call("POST", "/history/no-such-estimate/apply", body={"confirm": True})
    assert (replay[0], replay[2]["code"]) == (404, "TOP_DOWN_ESTIMATE_NOT_FOUND")


# -- the weights page --------------------------------------------------------


def test_weights_are_stored_named_and_can_be_forgotten_one_at_a_time(harness: Harness) -> None:
    _, _, empty = harness.call("GET", "/weights")
    assert empty["weights"] == []
    assert empty["scope_kinds"] == ["wbs", "activity"]
    assert WEIGHT_HELP in empty["help"]

    status, _, written = harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    assert status == 200 and written["updated"] == 2
    # The write answer carries no names; the read resolves them, which is what the page shows.
    assert "name" not in written["weights"][0]
    _, _, stored = harness.call("GET", "/weights")
    assert [(row["scope_id"], row["name"], row["weight"]) for row in stored["weights"]] == [
        ("A1", "A1", "60"),
        ("A2", "A2", "40"),
    ]
    assert stored["weights"][0]["scope_kind_label_en"] == "Activity"
    assert "updated_at" in stored["weights"][0]

    _, _, removed = harness.call("DELETE", "/weights", query="?scope_kind=activity&scope_id=A1")
    assert removed["deleted"] is True and removed["scope_id"] == "A1"
    _, _, after = harness.call("GET", "/weights")
    assert [row["scope_id"] for row in after["weights"]] == ["A2"]
    _, _, again = harness.call("DELETE", "/weights", query="?scope_kind=activity&scope_id=A1")
    assert again["deleted"] is False
    # The row also reads its scope out of a body, for a client that cannot send a query.
    assert harness.call("DELETE", "/weights", body={"scope_kind": "activity", "scope_id": "A2"})[2][
        "deleted"
    ] is True


def test_a_weight_the_wbs_does_not_have_is_not_stored(harness: Harness) -> None:
    status, _, body = harness.call(
        "PUT", "/weights", body={"weights": [{"scope_kind": "wbs", "scope_id": "W9", "weight": 5}]}
    )
    assert status == 404 and body["code"] == "TOP_DOWN_WEIGHT_TARGET_UNKNOWN"
    # The refusal names the row the user has to correct, and quotes the sentence that needs it.
    assert body["details"]["targets"] == [{"scope_kind": "wbs", "scope_id": "W9"}]
    assert WEIGHT_HELP in body["details"]["help"]
    assert harness.call("GET", "/weights")[2]["weights"] == []


@pytest.mark.parametrize(
    "body, expected_code",
    [
        ({}, "TOP_DOWN_WEIGHTS_EMPTY"),
        ({"weights": None}, "TOP_DOWN_WEIGHTS_EMPTY"),
        ({"weights": []}, "TOP_DOWN_WEIGHTS_EMPTY"),
        ({"weights": "abc"}, "TOP_DOWN_WEIGHT_ROW_INVALID"),
        ({"weights": [{}]}, "TOP_DOWN_WEIGHT_ROW_INVALID"),
        # A row without its number is the engine's own field refusal, which the boundary passes
        # through unchanged: the rule (an estimated weight has to be a finite decimal) is Ch.11's.
        ({"weights": [{"scope_kind": "wbs", "scope_id": "ROOT"}]}, "INVALID_WEIGHT"),
        ({"weights": [{"scope_kind": "wbs", "scope_id": "ROOT", "weight": "abc"}]},
         "INVALID_WEIGHT"),
    ],
)
def test_a_weights_body_that_is_not_a_list_of_rows_is_refused_at_the_edge(
    harness: Harness, body: dict[str, Any], expected_code: str
) -> None:
    status, _, answer = harness.call("PUT", "/weights", body=body)
    assert status == 400 and answer["code"] == expected_code
    assert answer["message_key"] == _message_key(expected_code)
    assert harness.call("GET", "/weights")[2]["weights"] == []  # a refused row stores nothing


def test_a_scope_kind_that_is_not_a_weighted_level_is_refused(harness: Harness) -> None:
    status, _, body = harness.call("DELETE", "/weights", query="?scope_kind=project&scope_id=ROOT")
    assert status == 400 and body["code"] == "TOP_DOWN_WEIGHT_SCOPE_KIND_INVALID"
    assert body["details"] == {"scope_kind": "project"}
    # Nothing named at all is the same refusal, with the empty value shown back.
    assert harness.call("DELETE", "/weights")[2]["details"] == {"scope_kind": ""}
    # In a stored row the same mistake is a row problem, and the row is quoted back.
    refused = harness.call("PUT", "/weights", body={"weights": [
        {"scope_kind": "project", "scope_id": "ROOT", "weight": 5}]})[2]
    assert refused["code"] == "TOP_DOWN_WEIGHT_ROW_INVALID"
    assert refused["details"] == {"scope_kind": "project", "scope_id": "ROOT"}
    assert harness.call("GET", "/weights")[2]["weights"] == []


# -- the two Calculate buttons ----------------------------------------------


def test_function_points_answer_the_way_help_tables_them(harness: Harness) -> None:
    _, _, answer = harness.call(
        "POST",
        "/function-points",
        body={
            "counts": {
                "ILF": {"low": 4, "average": 3, "high": 0},
                "EIF": {"low": 1, "average": 2, "high": 0},
                "EI": {"low": 4, "average": 6, "high": 2},
                "EO": {"low": 1, "average": 3, "high": 1},
                "EQ": {"low": 3, "average": 4, "high": 2},
            },
            "characteristics": dict(CHARACTERISTIC_BODY),
            "average_productivity": 69,
        },
    )
    assert answer["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
    points = answer["function_points"]
    # The six figures the dialog lists, with the source of each: Ch.11 step 7 has the table's
    # total land in the UFP field, and the characteristics' sum in TDI.
    assert points["ufp"] == "202"
    assert points["tdi"] == 40
    assert points["value_adjustment_factor"] == "1.05"
    assert points["final_adjusted_function_points"] == "212.10"
    assert points["estimated_units"] == "14634.90"
    assert points["average_productivity"] == "69"
    assert (points["ufp_source"], points["tdi_source"]) == ("calculated", "calculated")
    assert points["characteristics_counted"] == 14
    assert {row["element_type"]: row["points"] for row in answer["data_and_transactions"]} == {
        "ILF": "58", "EIF": "19", "EI": "48", "EO": "40", "EQ": "37"
    }
    assert answer["data_and_transactions"][0]["weights"] == {"low": "7", "average": "10", "high": "15"}
    assert len(answer["system_characteristics"]) == 14
    assert answer["system_characteristics"][0] == {
        "characteristic": "Data communications", "value": 3,
        "value_description": "Average influence.",
    }


def test_calculate_answers_ufp_before_any_productivity_exists(harness: Harness) -> None:
    """Ch.11 types the productivity at step 11, after steps 5-7 read UFP off the table.

    So the dialog's first Calculate must answer with no multiplier in hand at all: the figures
    that do not need it stay the server's arithmetic, and the two that do are stated as null
    instead of invented from a default the user never entered.
    """

    _, _, answer = harness.call(
        "POST",
        "/function-points",
        body={
            "counts": {
                "ILF": {"low": 4, "average": 3, "high": 0},
                "EIF": {"low": 1, "average": 2, "high": 0},
                "EI": {"low": 4, "average": 6, "high": 2},
                "EO": {"low": 1, "average": 3, "high": 1},
                "EQ": {"low": 3, "average": 4, "high": 2},
            },
            "tdi": 40,
        },
    )
    points = answer["function_points"]
    assert points["ufp"] == "202"
    assert points["tdi"] == 40
    assert points["value_adjustment_factor"] == "1.05"
    assert points["final_adjusted_function_points"] == "212.10"
    assert points["average_productivity"] is None
    assert points["estimated_units"] is None
    assert (points["ufp_source"], points["tdi_source"]) == ("calculated", "entered")


def test_step_11_derives_the_units_from_the_figures_the_dialog_lists(harness: Harness) -> None:
    """Ch.11 step 11 types the productivity into the same dialog, with no counts in hand.

    The dialog therefore asks for the derivation alone, sending the UFP and the TDI it already
    shows; both are named as entered values and Estimated Units is the server's product of the
    final adjusted count and that multiplier.
    """

    _, _, answer = harness.call(
        "POST",
        "/function-points",
        body={"average_productivity": "12", "tdi": 40, "ufp": "202"},
    )
    points = answer["function_points"]
    assert points["ufp"] == "202"
    assert points["value_adjustment_factor"] == "1.05"
    assert points["final_adjusted_function_points"] == "212.10"
    assert points["average_productivity"] == "12"
    assert points["estimated_units"] == "2545.20"
    assert (points["ufp_source"], points["tdi_source"]) == ("entered", "entered")
    assert answer["data_and_transactions"] == []
    assert answer["system_characteristics"] == []


def test_a_field_the_dialog_does_not_have_is_refused_not_ignored(harness: Harness) -> None:
    """A near-miss name must not quietly change the arithmetic the user typed.

    ``adjustment`` instead of ``adjustment_percent`` would otherwise plan the unadjusted figure,
    and Ch.11's worked example (400.00h at 50% is 600.00h, printed "Page 28 of 31") would be wrong
    on the screen with nothing said about why.
    """

    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    status, _, body = harness.call("POST", "/plan", body={**LABOR_PLAN, "adjustment": 50})
    assert status == 400 and body["code"] == "INVALID_ESTIMATE_FIELD"
    assert body["details"]["fields"] == ["adjustment"]
    assert "adjustment_percent" in body["details"]["accepted"]
    # The same discipline on the nested function-point figures and on the Calculate body.
    nested = harness.call("POST", "/plan", body={
        **LABOR_PLAN, "method": "function_point", "units": None,
        "function_points": {"ufp": 202, "tdi": 40, "average_productivity": 69, "vaf": "1.05"},
    })[2]
    assert nested["code"] == "INVALID_FUNCTION_POINT_FIELD"
    assert nested["details"]["fields"] == ["vaf"]
    calculated = harness.call("POST", "/function-points", body={
        "counts": {"ILF": {"low": 1}}, "tdi": 40, "vaf": 1.05})[2]
    assert calculated["code"] == "TOP_DOWN_FIELD_UNKNOWN"
    assert calculated["details"]["fields"] == ["vaf"]
    # The accepted spelling, by contrast, is the number Help works the example with.
    marked = harness.call("POST", "/plan", body={**LABOR_PLAN, "adjustment_percent": 50})[2]
    assert marked["estimate"]["adjusted_units"] == "150.00"


def test_an_incomplete_characteristic_set_is_refused(harness: Harness) -> None:
    status, _, body = harness.call(
        "POST", "/function-points",
        body={"counts": {"ILF": {"low": 1}}, "characteristics": {"Data communications": 3}},
    )
    assert status == 400 and body["code"] == "SYSTEM_CHARACTERISTICS_INCOMPLETE"
    # TDI is the sum over all fourteen, so the refusal lists what is still missing.
    assert len(body["details"]["missing"]) == 13
    assert "Transaction rate" in body["details"]["missing"]
    assert harness.call("POST", "/function-points", body={
        "counts": {"ILF": {"low": 1}},
        "characteristics": {"Data communications": 9},
    })[2]["code"] == "INVALID_SYSTEM_CHARACTERISTIC_VALUE"


# -- plan, save, apply -------------------------------------------------------


def test_a_plan_is_a_preview_that_leaves_the_project_alone(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    before = {row: str(getattr(harness.assignments.get(SCOPE, row), "remaining_units"))
              for row in ("RA1", "RA2")}
    status, _, answer = harness.call("POST", "/plan", body={**LABOR_PLAN, "adjustment_percent": 50})
    assert status == 200
    assert answer["estimate"]["adjusted_units"] == "150.00"
    assert answer["estimate"]["apply_adjustment"] is True
    assert answer["plan"]["total_units"] == "150.00"
    assert [row["remaining_units_after"] for row in answer["plan"]["rows"]] == ["90.00", "60.00"]
    assert [row["estimated_weight"] for row in answer["plan"]["rows"]] == ["60", "40"]
    # Ch.11: a completed activity is not affected — here A4 is finished by having no units left.
    assert [row["activity_id"] for row in answer["plan"]["excluded"]] == ["A4"]
    assert answer["plan"]["excluded"][0]["reason"] == "zero_remaining_units"
    assert answer["plan"]["cost_written"] is False
    after = {row: str(getattr(harness.assignments.get(SCOPE, row), "remaining_units"))
             for row in ("RA1", "RA2")}
    assert after == before == {"RA1": "20", "RA2": "10"}
    assert harness.call("GET", "/history")[2]["estimates"] == []  # a preview saves nothing


def test_a_scope_with_nothing_to_estimate_is_a_conflict_that_says_why(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": [{"scope_kind": "wbs", "scope_id": "W3",
                                                       "weight": 5}]})
    status, _, body = harness.call("POST", "/plan", body={
        "method": "prior_experience", "resource_class": "labor", "wbs_id": "W3", "units": 10})
    assert status == 409 and body["code"] == "TOP_DOWN_NO_ELIGIBLE_ACTIVITIES"
    assert body["details"]["excluded"][0]["reason"] == "no_assignments_in_class"
    assert "remaining labor/nonlabor units are updated" in body["details"]["help"]


def test_a_missing_weight_is_refused_with_the_rows_that_need_one(harness: Harness) -> None:
    status, _, body = harness.call("POST", "/plan", body=LABOR_PLAN)
    assert status == 409
    assert body["code"] == "ESTIMATION_WEIGHT_MISSING"
    assert body["message_key"] == "error.top_down_estimation.estimation_weight_missing"
    assert body["details"]["level"] == "activity"
    assert body["details"]["ids"] == ["A1", "A2"]
    assert WEIGHT_HELP in body["details"]["help"]


@pytest.mark.parametrize(
    "payload, expected_code",
    [
        ({**LABOR_PLAN, "resource_class": "material"}, "MATERIAL_RESOURCE_REQUIRED"),
        ({**LABOR_PLAN, "method": "function_point"}, "FUNCTION_POINT_VALUES_REQUIRED"),
        ({"method": "prior_experience", "resource_class": "labor", "wbs_id": "W1"},
         "INVALID_ESTIMATED_UNITS"),
        ({**LABOR_PLAN, "resource_class": "bogus"}, "INVALID_RESOURCE_CLASS"),
        ({**LABOR_PLAN, "wbs_id": ""}, "INVALID_WBS_ID"),
    ],
)
def test_the_engine_s_refusals_reach_the_boundary_unchanged(
    harness: Harness, payload: dict[str, Any], expected_code: str
) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    status, _, body = harness.call("POST", "/plan", body=payload)
    assert status == _status_for(expected_code), expected_code
    assert body["code"] == expected_code
    assert body["message_key"] == _message_key(expected_code)
    assert set(envelope(body)) == {
        "code", "retryable", "message_key", "available_actions", "contract_version"
    }


def test_save_as_keeps_the_estimate_without_touching_an_activity(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    before = str(harness.assignments.get(SCOPE, "RA1").remaining_units)
    status, _, saved = harness.call("POST", "/save", body={**LABOR_PLAN, "name": "Foundation"})
    assert status == 201
    assert saved["name"] == "Foundation"
    assert saved["apply_count"] == 0 and saved["applied_at"] is None
    assert saved["adjusted_units"] == "100.00"
    assert saved["estimation_id"].startswith("td-")
    assert str(harness.assignments.get(SCOPE, "RA1").remaining_units) == before == "20"
    # Ch.11 step 13 is "save the estimate without applying it"; the register proves it.
    assert harness.register.records(SCOPE.tenant_id, SCOPE.project_id)[0].apply_count == 0


def test_an_apply_without_the_yes_click_is_refused(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    status, _, body = harness.call("POST", "/apply", body={**LABOR_PLAN, "name": "No click"})
    assert status == 409
    assert body["code"] == "TOP_DOWN_CONFIRMATION_REQUIRED"
    assert body["message_key"] == "error.top_down_estimation.confirmation_required"
    assert harness.call("GET", "/history")[2]["estimates"] == []  # nothing was kept either
    assert str(harness.assignments.get(SCOPE, "RA1").remaining_units) == "20"


@pytest.mark.parametrize("confirm", [True, "yes", "YES", 1, "true"])
def test_any_spelling_of_the_yes_click_is_a_confirmation(harness: Harness, confirm: Any) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    status, _, answer = harness.call("POST", "/apply", body={**LABOR_PLAN, "name": "Click %s" % confirm,
                                                            "confirm": confirm})
    assert status == 201
    assert answer["applied"] is True


def test_an_apply_writes_remaining_units_and_proves_nothing_else_moved(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    columns = ("units", "actual_units", "remaining_units", "planned_cost", "actual_cost",
               "remaining_cost")

    def snapshot() -> dict[str, dict[str, str]]:
        return {
            assignment_id: {
                column: str(getattr(harness.assignments.get(SCOPE, assignment_id), column))
                for column in columns
            }
            for assignment_id in ("RA1", "RA2", "RA3", "RA4", "RA5")
        }

    before = snapshot()
    status, _, answer = harness.call("POST", "/apply", body={
        **LABOR_PLAN, "name": "Foundation estimate", "assumptions": "crew only",
        "notes": "checked", "confirm": "yes"})
    assert status == 201
    assert answer["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
    assert answer["assignments_updated"] == 2 and answer["activities_updated"] == 2
    assert answer["total_units"] == "100.00"
    assert answer["cost_written"] is False
    assert "do not affect project expenses" in answer["cost_help"]
    assert [row["remaining_units_after"] for row in answer["rows"]] == ["60.00", "40.00"]
    assert [row["remaining_units_stored"] for row in answer["rows"]] == ["60.00", "40.00"]
    assert all(row["cost_columns_unchanged"] is True for row in answer["rows"])
    assert answer["apply_count"] == 1 and answer["applied_at"] == FIXED_NOW.isoformat()
    assert answer["excluded"][0]["activity_id"] == "A4"
    # Ch.11's two procedures answer with one receipt shape, so a plain Apply states which one it was
    # instead of leaving ``from_history`` for the client to infer from its absence.
    assert answer["from_history"] is False
    assert "stored_plan" not in answer

    after = snapshot()
    # Only Remaining Units changed, and only on the two assignments in scope. The receipt's
    # ``cost_written`` is therefore an observed fact here, not a restatement of intent.
    assert set(key for key in before if before[key] != after[key]) == {"RA1", "RA2"}
    for assignment_id, expected in (("RA1", "60.00"), ("RA2", "40.00")):
        changed = [column for column in columns if before[assignment_id][column] != after[assignment_id][column]]
        assert changed == ["remaining_units"], (assignment_id, changed)
        assert after[assignment_id]["remaining_units"] == expected
    written = harness.audit.last("top_down_estimation.apply")
    assert written["entity_id"] == answer["estimation_id"]
    assert written["detail"] == {
        "action": "apply", "assignments_updated": 2, "activities_updated": 2,
        "apply_count": 1, "cost_written": False,
    }


def test_a_history_apply_replays_the_saved_numbers_against_live_data(harness: Harness) -> None:
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    _, _, saved = harness.call("POST", "/save", body={**LABOR_PLAN, "name": "Foundation"})
    estimation_id = saved["estimation_id"]
    status, _, answer = harness.call("POST", "/history/%s/apply" % estimation_id,
                                    body={"confirm": True})
    assert status == 201
    assert answer["from_history"] is True
    assert answer["estimation_id"] == estimation_id
    assert answer["assignments_updated"] == 2
    assert answer["stored_plan"]["total_units"] == "100.00"  # the plan as it was saved
    assert [row["remaining_units_after"] for row in answer["rows"]] == ["60.00", "40.00"]
    # The record itself is marked applied, and the next replay counts again.
    _, _, opened = harness.call("GET", "/" + estimation_id)
    assert opened["apply_count"] == 1 and opened["applied_at"] == FIXED_NOW.isoformat()
    assert harness.call("POST", "/history/%s/apply" % estimation_id,
                        body={"confirm": True})[2]["apply_count"] == 2
    # A path that names nothing usable is a malformed request, not an apply against a different
    # estimate: the id comes from the path alone.
    assert harness.call("POST", "/history/%20/apply", body={"confirm": True})[2]["code"] == (
        "TOP_DOWN_BODY_INVALID"
    )
    # The button fields of the first estimate cannot follow it into the replay.
    _, _, listed = harness.call("GET", "/history")
    target = [row for row in listed["estimates"] if row["estimation_id"] == estimation_id][0]
    assert target["apply_count"] == 2


def test_a_refused_write_leaves_no_history_row_and_no_moved_units(harness: Harness) -> None:
    """All-or-nothing, measured by breaking the second assignment mid-Apply.

    A cost column that moves under the Apply is the reference product's own red line
    ("Top-down estimations do not affect project expenses"), and the service refuses on it.
    Half an estimate is worse than none: the first assignment would carry units nobody chose.
    """

    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    inner = SQLiteP6ResourceAssignmentRepository(harness.connection)
    calls = {"n": 0}

    class CostMoving:
        def __init__(self) -> None:
            self.__dict__["_inner"] = inner

        def __getattr__(self, name: str) -> Any:
            return getattr(self.__dict__["_inner"], name)

        def record_progress_units(self, scope, assignment_id, **kwargs):
            updated = self.__dict__["_inner"].record_progress_units(scope, assignment_id, **kwargs)
            calls["n"] += 1
            if calls["n"] == 2:
                harness.connection.execute(
                    "UPDATE p6_resource_assignment SET planned_cost = planned_cost + 100 "
                    "WHERE assignment_id = 'RA2'"
                )
                return self.__dict__["_inner"].get(scope, assignment_id)
            return updated

    rigged = Harness(connection=harness.connection, assignments=CostMoving())
    rigged.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    status, _, body = rigged.call("POST", "/apply", body={**LABOR_PLAN, "name": "Half apply",
                                                          "confirm": "yes"})
    assert status == 409 and body["code"] == "TOP_DOWN_COST_COLUMN_MOVED"
    assert body["details"]["assignment_id"] == "RA2"
    assert body["details"]["columns"] == ["planned_cost"]
    assert calls["n"] == 2  # the first assignment really was written before the refusal
    still = SQLiteP6ResourceAssignmentRepository(harness.connection)
    assert str(still.get(SCOPE, "RA1").remaining_units) == "20"
    assert str(still.get(SCOPE, "RA2").remaining_units) == "10"
    assert str(still.get(SCOPE, "RA2").planned_cost) == "600"
    assert SQLiteTopDownEstimationRegister(harness.connection).records(
        SCOPE.tenant_id, SCOPE.project_id
    ) == []
    assert rigged.audit.last("top_down_estimation.refused")["entity_id"] == (
        "TOP_DOWN_COST_COLUMN_MOVED"
    )


# -- the envelope ------------------------------------------------------------


@pytest.mark.parametrize(
    "code, expected_status",
    [
        ("INVALID_UNITS", 400),
        ("TOP_DOWN_WEIGHTS_EMPTY", 400),
        ("MATERIAL_RESOURCE_REQUIRED", 400),
        ("ESTIMATION_WEIGHT_MISSING", 409),
        ("TOP_DOWN_CONFIRMATION_REQUIRED", 409),
        ("WEIGHT_TOTAL_ZERO", 409),
        ("TOP_DOWN_ESTIMATE_NOT_FOUND", 404),
        ("TOP_DOWN_WBS_NOT_FOUND", 404),
        ("TOP_DOWN_REGISTER_UNREADABLE", 500),
        ("SOMETHING_NEW", 400),  # an unknown code is never answered as success
    ],
)
def test_every_code_maps_to_the_status_and_key_the_client_reads(
    code: str, expected_status: int
) -> None:
    assert _status_for(code) == expected_status, code
    key = _message_key(code)
    assert key.startswith("error.top_down_estimation.") or key == "error.request.invalid", code


def test_a_refusal_carries_no_retry_and_an_unreadable_register_offers_one(
    connection: sqlite3.Connection,
) -> None:
    """``*_UNREADABLE`` is the family's server-failure code, and it is the only retryable answer.

    A register this service cannot read is not the caller's mistake, so the client is told it may
    ask again; a refusal that *is* the caller's mistake must not offer a retry it cannot honour.
    """

    class Unreadable:
        def weights(self, *args: Any, **kwargs: Any) -> Any:
            raise TopDownEstimationPersistenceError("TOP_DOWN_REGISTER_UNREADABLE")

    harness = Harness(connection=connection)
    refused = harness.call("POST", "/apply", body={**LABOR_PLAN, "confirm": True})
    assert refused[2]["retryable"] is False and refused[2]["available_actions"] == []

    harness.routes._service = replace(  # noqa: SLF001 - the boundary's own fallback
        harness.routes._service, register=Unreadable()  # noqa: SLF001
    )
    status, _, body = harness.call("GET", "")
    assert status == 500
    assert body["code"] == "TOP_DOWN_REGISTER_UNREADABLE"
    assert body["retryable"] is True
    assert body["available_actions"] == ["retry"]


def test_a_malformed_body_is_refused_before_the_estimate_is_built(harness: Harness) -> None:
    for raw in (b"not json", b"[1, 2]", b'"a string"', b"12", b"\xff\xfe"):
        status, _, body = harness.call("POST", "/plan", raw=raw)
        assert status == 400, raw
        assert body["code"] == "REQUEST_BODY_INVALID", raw
        assert body["message_key"] == "error.request.invalid", raw


@pytest.mark.parametrize(
    "verb, tail",
    [
        ("POST", "/catalogue"),
        ("PATCH", "/plan"),
        ("POST", "/history/apply"),
        ("PUT", "/plan"),
        ("DELETE", "/plan"),
    ],
)
def test_a_verb_the_window_does_not_document_is_405(harness: Harness, verb: str, tail: str) -> None:
    status, _, body = harness.call(verb, tail, body={})
    assert status == 405 and body["code"] == "METHOD_NOT_ALLOWED"
    assert body["message_key"] == "error.route.method_not_allowed"


def test_an_audit_store_that_is_down_does_not_fail_the_request(harness: Harness) -> None:
    harness.routes._audit_recorder = ExplodingAudit()  # noqa: SLF001 - the router's own policy
    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    status, _, body = harness.call("POST", "/apply", body={**LABOR_PLAN, "confirm": "yes"})
    assert status == 201 and body["assignments_updated"] == 2


def test_a_button_field_cannot_change_the_estimate_it_is_sent_with(harness: Harness) -> None:
    """``name``/``assumptions``/``notes``/``confirm`` belong to the button, not the estimate."""

    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    _, _, planned = harness.call("POST", "/plan", body={**LABOR_PLAN, "name": "x", "confirm": "yes"})
    assert set(planned["estimate"]) == {
        "resource_class", "method", "wbs_id", "resource_id", "units", "adjustment_percent",
        "adjusted_units", "apply_adjustment", "function_points",
    }
    _, _, saved = harness.call("POST", "/save", body={**LABOR_PLAN, "name": "Named",
                                                     "estimation_id": "hijack"})
    assert saved["estimation_id"] != "hijack"  # the id is derived, never taken from the body


def test_the_register_columns_are_the_order_the_router_reads(harness: Harness) -> None:
    """The wire documents are positional-decoded, so a reordered column is a silent corruption."""

    harness.call("PUT", "/weights", body={"weights": ACTIVITY_WEIGHTS})
    _, _, saved = harness.call("POST", "/save", body={**LABOR_PLAN, "name": "Column order"})
    declared = {
        table: [
            line.strip().split()[0]
            for line in harness.connection.execute(
                "SELECT sql FROM sqlite_master WHERE name = ?", (table,)
            ).fetchone()[0]
            .split("(")[1]
            .splitlines()
            if line.strip() and not line.strip().upper().startswith(("PRIMARY KEY", ")"))
        ]
        for table in TOP_DOWN_ESTIMATION_TABLES
    }
    weight_table, record_table = TOP_DOWN_ESTIMATION_TABLES
    assert declared[weight_table] == list(WEIGHT_COLUMNS)
    assert declared[record_table][: len(RECORD_COLUMNS)] == list(RECORD_COLUMNS)
    for columns in declared.values():
        # Every register of this family is addressed by tenant and project before anything else,
        # which is what keeps two projects' estimates apart on a shared deployment.
        assert columns[:2] == ["tenant_id", "project_id"], columns
    assert saved["name"] == "Column order"
