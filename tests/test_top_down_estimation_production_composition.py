"""Tools ▸ Top Down Estimation in the composed application: mounted, DDL-free, written once (TOOLS-006).

``test_top_down_estimation_routes.py`` measures the boundary against a hand-built service, which is
the only way to reach every refusal. That freedom is also its blind spot: nothing in it proves that
the application the runtime actually builds reaches the same router, or that the router it reaches
shares the connection the activities, assignments and history rows live on. Help v26's window is a
write ("Click Apply, then click OK", printed "Page 29 of 31"), so an answered ``GET`` on a preview
store while ``Apply`` writes elsewhere would still look green here and be wrong in the field.

So this file pins four composition decisions and one live path:

* the family mounts on whichever engine the authoritative Activity Master uses, and on *its*
  connection (:func:`_register_backend`) -- the same rule the Global Change, tracking-layout and
  leveling-log registers follow;
* a repository this composition cannot trust leaves the namespace unmounted, which is the deployed
  ``ROUTE_NOT_FOUND``, rather than a window that previews an estimate it cannot apply;
* boot creates no table on PostgreSQL -- migration step 64 owns ``top_down_estimation_weight`` and
  ``top_down_estimation_record`` -- while the SQLite branch still builds its own schema;
* the clock arrives in the two shapes the two halves ask for: the router keeps the object (it needs
  ``.now()`` for session expiry) and the service gets the callable (one timestamp per Apply).

The rest drives ``build_project_lifecycle_wsgi_app`` and asserts the numbers a real Apply leaves in
the real tables: two assignments split 60/40, their cost columns untouched, one history row marked
applied once.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import nullcontext
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    PostgresActivityMasterRepository,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.production_composition import (
    _build_top_down_estimation_routes,
    _register_backend,
    build_project_lifecycle_wsgi_app,
)
from construction_pm.http.top_down_estimation_routes import TopDownEstimationHttpRoutes
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    SQLiteP6ResourceRepository,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
    build_persisted_context,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.scheduling.activity import Activity, ActivityStatus
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarReference, CalendarResolverRegistry
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.top_down_estimation import P6_TOP_DOWN_ESTIMATION_CONTRACT
from construction_pm.top_down_estimation_application import TopDownEstimationService
from construction_pm.top_down_estimation_persistence import (
    TOP_DOWN_ESTIMATION_TABLES,
    PostgresTopDownEstimationRegister,
    SQLiteTopDownEstimationRegister,
)
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
SCOPE = BackendScope("T-1", "P-1", 9)
BASE = "/api/projects/P-1/p6/top-down-estimation"
WEIGHT_ROWS = [
    {"scope_kind": "activity", "scope_id": "A-1", "weight": 60},
    {"scope_kind": "activity", "scope_id": "A-2", "weight": 40},
]
LABOR_ESTIMATE = {
    "method": "prior_experience",
    "resource_class": "labor",
    "wbs_id": "W-1",
    "units": 100,
}


# ------------------------------------------------------- the mount decision


class _Stub:
    """A repository of the right shape and no behaviour: the mount never calls into these."""


class _OtherRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection


class _FakeResult:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _FakeRequestConnection:
    """``deployment.production_runtime.RequestConnection``: statements work, nothing else is bound.

    The real proxy has no ``in_transaction`` and raises when a write is attempted before a request
    binds a pooled connection, which is why the PostgreSQL register holds its connection and says
    nothing until a route asks.
    """

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.transactions_opened = 0
        self.commits = 0
        self.rollbacks = 0

    def execute(self, sql: str, params=()) -> _FakeResult:
        self.statements.append(sql)
        return _FakeResult()

    def transaction(self):
        self.transactions_opened += 1
        return nullcontext()

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def ddl(self) -> list[str]:
        return [s for s in self.statements if "CREATE TABLE" in s.upper()]


def _routes(**overrides: Any):
    kwargs: dict[str, Any] = {
        "activities": _Stub(),
        "wbs": _Stub(),
        "assignments": _Stub(),
        "resources": _Stub(),
        "lifecycle_api": _Stub(),
        "administration_api": None,
        "audit_recorder": None,
        "clock": None,
    }
    kwargs.update(overrides)
    return _build_top_down_estimation_routes(**kwargs)  # type: ignore[arg-type]


def test_the_sqlite_activity_store_carries_the_family_on_its_own_connection() -> None:
    """One connection for the reads and the write is what makes an Apply atomic (Ch.11 step 8)."""

    conn = sqlite3.connect(":memory:")
    try:
        activities = SQLiteActivityMasterRepository(conn)
        assert _register_backend(activities) == ("sqlite", conn)
        routes = _routes(activities=activities)
        assert isinstance(routes, TopDownEstimationHttpRoutes)
        service = routes._service  # noqa: SLF001 - the composition's own wiring
        assert isinstance(service, TopDownEstimationService)
        assert isinstance(service.register, SQLiteTopDownEstimationRegister)
        assert service.connection is conn
        assert service.assignments is not None and service.resources is not None
    finally:
        conn.close()


def test_the_sqlite_branch_creates_its_two_relations_at_composition() -> None:
    """The preview runtime has no migration runner, so its register builds its own schema --
    the same two names step 64 creates on the deployment, which is what keeps the dialects from
    drifting apart."""

    conn = sqlite3.connect(":memory:")
    try:
        assert _routes(activities=SQLiteActivityMasterRepository(conn)) is not None
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert set(TOP_DOWN_ESTIMATION_TABLES) <= tables, sorted(tables)
    finally:
        conn.close()


def test_the_deployment_repository_mounts_the_family_without_touching_the_database() -> None:
    """Boot runs before a request binds the pooled connection: one statement here and every route
    in the application raises ``REQUEST_CONNECTION_MISSING`` (the deployed symptom UTIL-001 closed).
    """

    connection = _FakeRequestConnection()
    activities = PostgresActivityMasterRepository(connection)
    assert _register_backend(activities) == ("postgres", connection)
    routes = _routes(activities=activities)
    assert isinstance(routes, TopDownEstimationHttpRoutes)
    assert isinstance(routes._service.register, PostgresTopDownEstimationRegister)  # noqa: SLF001
    assert routes._service.connection is connection  # noqa: SLF001
    assert connection.statements == [], connection.statements
    assert connection.ddl() == []
    assert (connection.commits, connection.rollbacks) == (0, 0)


@pytest.mark.parametrize(
    "missing",
    ["activities", "wbs", "assignments"],
)
def test_a_scope_the_window_cannot_evaluate_stays_unmounted(missing: str) -> None:
    """Row, weights and Apply all need the WBS subtree, the statuses and the assignments. Half a
    read model would answer a dialog that refuses its own button, so the mount is a decision."""

    assert _routes(**{missing: None}) is None


def test_an_unrecognised_repository_leaves_the_namespace_as_route_not_found() -> None:
    """``_register_backend`` knows two engines. A third gets nothing mounted, which is the honest
    deployed answer, instead of a window that can plan but cannot write."""

    assert _register_backend(None) is None
    assert _register_backend(_OtherRepository(object())) is None
    assert _register_backend(_OtherRepository(None)) is None
    assert _routes(activities=_OtherRepository(_FakeRequestConnection())) is None


def test_the_resource_master_is_optional_and_the_family_still_mounts() -> None:
    """Without the resource master no assignment can be classed labour, nonlabour or material, so
    Ch.14's dialog would list the WBS and refuse every Apply. That is a stated emptiness, not a
    vanished window, so the read side mounts and says so."""

    conn = sqlite3.connect(":memory:")
    try:
        routes = _routes(activities=SQLiteActivityMasterRepository(conn), resources=None)
        assert isinstance(routes, TopDownEstimationHttpRoutes)
        assert routes._service.resources is None  # noqa: SLF001
    finally:
        conn.close()


def test_the_clock_reaches_the_router_whole_and_the_service_as_a_callable() -> None:
    """The router asks the clock itself for ``.now()`` on every request (session expiry, audit
    stamps); the service wants one callable it may call once per Apply. Handing either side the
    wrong shape is a ``TypeError`` at the first click, so the split is pinned."""

    class Clock:
        def now(self) -> datetime:
            return NOW

    conn = sqlite3.connect(":memory:")
    try:
        clock = Clock()
        routes = _routes(activities=SQLiteActivityMasterRepository(conn), clock=clock)
        assert routes is not None
        assert routes._clock is clock  # noqa: SLF001
        service_clock = routes._service.clock  # noqa: SLF001
        # A bound method is a fresh object per attribute access, so identity is proved through
        # ``__self__``: the service reads the same clock the router was handed, not a copy.
        assert service_clock == clock.now and service_clock.__self__ is clock
        assert service_clock() == NOW
    finally:
        conn.close()


def test_a_composition_with_no_clock_still_mounts_the_family() -> None:
    """``clock=None`` is how the callers that manage their own timestamps compose the app; the
    service then derives its own stamp rather than being handed a dead callable."""

    conn = sqlite3.connect(":memory:")
    try:
        routes = _routes(activities=SQLiteActivityMasterRepository(conn), clock=None)
        assert routes is not None
        assert routes._service.clock is None  # noqa: SLF001
    finally:
        conn.close()


# --------------------------------------------- the composed application


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[ProjectSummary, ...]:
        return (ProjectSummary("P-1", tenant_id, "Project One", 9),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != "P-1":
            return None
        return ProjectSummary("P-1", tenant_id, "Project One", 9)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


def _lifecycle_api() -> ProjectLifecycleAPI:
    session = AuthenticatedSession(
        "s1", "u1", "T-1", frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    service = ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    return ProjectLifecycleAPI(service)


def _seed(conn: sqlite3.Connection) -> None:
    """One WBS element, two estimable activities, one crew, two assignments with 20h and 10h left."""

    snapshot = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-TD",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A-1", 2), Activity("A-2", 2)),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp=NOW.isoformat(),
        input_snapshot_id="S-TD",
        tenant_id="T-1",
        actor_id="u1",
    )
    snapshot.save(build_snapshot(source, context, NOW))
    context_repo.save(build_persisted_context(SCOPE, context))
    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(SCOPE, "W-1", WBSParentKind.PROJECT, None, "1", "Foundation", 1)
    )
    activities = SQLiteActivityMasterRepository(conn)
    activities.save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A-1",
            duration_value=Decimal("2"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Excavate",
            wbs_id="W-1",
            status=ActivityStatus.NOT_STARTED,
        )
    )
    activities.save(
        replace(
            ActivityMaster(
                scope=SCOPE,
                activity_id="A-2",
                duration_value=Decimal("2"),
                duration_unit=DurationUnit.WORKING_DAY,
                name="Pour footings",
                wbs_id="W-1",
            ),
            status=ActivityStatus.IN_PROGRESS,
        )
    )
    SQLiteP6ResourceRepository(conn).save(
        P6Resource("T-1", "P-1", 9, "R-1", "Crew", resource_type="labor")
    )
    assignments = SQLiteP6ResourceAssignmentRepository(conn)
    assignments.upsert(
        P6ResourceAssignment(
            scope=SCOPE,
            assignment_id="RA-1",
            activity_id="A-1",
            resource_id="R-1",
            units=Decimal("40"),
            actual_units=Decimal("20"),
            remaining_units=Decimal("20"),
            planned_cost=Decimal("800"),
            actual_cost=Decimal("400"),
            remaining_cost=Decimal("400"),
            currency="USD",
        )
    )
    assignments.upsert(
        P6ResourceAssignment(
            scope=SCOPE,
            assignment_id="RA-2",
            activity_id="A-2",
            resource_id="R-1",
            units=Decimal("10"),
            actual_units=Decimal("0"),
            remaining_units=Decimal("10"),
            planned_cost=Decimal("600"),
            actual_cost=Decimal("0"),
            remaining_cost=Decimal("600"),
            currency="USD",
        )
    )


def _app(conn: sqlite3.Connection, *, with_assignment_source: bool = True):
    _seed(conn)
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    kwargs: dict[str, Any] = {}
    if with_assignment_source:
        kwargs = {
            "tracking_resource_assignment_repository":
                SQLiteP6ResourceAssignmentRepository(conn),
            "tracking_resource_repository": SQLiteP6ResourceRepository(conn),
        }
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=default_project_policy(),
        activity_master_repository=SQLiteActivityMasterRepository(conn),
        wbs_master_repository=SQLiteWBSMasterRepository(conn),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        **kwargs,
    )


def _call(app, method: str, path: str, body: Any = None, query: str = ""):
    status: list[str] = []
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "HTTP_COOKIE": "cp_session=s1",
        "QUERY_STRING": query,
    }
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(payload))
    environ["wsgi.input"] = __import__("io").BytesIO(payload)
    chunks = list(app(environ, lambda line, headers: status.append(line)))
    text = b"".join(chunks).decode("utf-8")
    return status[0], (json.loads(text) if text else None)


def test_the_composed_application_answers_the_dialog_read() -> None:
    """Not a hand-built router: the namespace as the runtime mounts it, listing the WBS browse
    options and the Current Units Ch.14's dialog shows before a number is typed."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        status, body = _call(app, "GET", BASE)
        assert status.startswith("200"), body
        assert body["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
        assert body["selected_wbs"]["wbs_id"] == "W-1"
        assert body["current_units"] == "30.00"
        assert body["units_by_class"] == {"labor": "30.00", "nonlabor": "0.00", "material": "0.00"}
        assert [row["wbs_id"] for row in body["wbs_options"]] == ["W-1"]
        assert [row["resource_id"] for row in body["resource_options"]] == ["R-1"]
        assert body["weights_recorded"] == {"wbs": 0, "activity": 0}
        assert body["privilege"]["key"] == "project.add_edit_activities_except_relationships"
        catalogue = _call(app, "GET", BASE + "/catalogue")
        assert catalogue[0].startswith("200"), catalogue[1]
        assert [m["key"] for m in catalogue[1]["methods"]] == ["prior_experience", "function_point"]
    finally:
        conn.close()


def test_the_composed_application_keeps_the_weights_the_dialog_types() -> None:
    """The register the window writes is the register the composition built -- the same SQLite
    connection the activities came from, which is the only reason a later Apply can split by the
    weights in the first place."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        status, body = _call(app, "PUT", BASE + "/weights", body={"weights": WEIGHT_ROWS})
        assert status.startswith("200"), body
        stored = SQLiteTopDownEstimationRegister(conn).weights("T-1", "P-1")
        assert [(w.scope_id, str(w.weight)) for w in stored] == [("A-1", "60"), ("A-2", "40")]
        answered = _call(app, "GET", BASE + "/weights")[1]
        assert [row["scope_id"] for row in answered["weights"]] == ["A-1", "A-2"]
        assert _call(app, "GET", BASE)[1]["weights_recorded"] == {"wbs": 0, "activity": 2}
    finally:
        conn.close()


def test_an_apply_through_the_composed_application_writes_the_stored_rows() -> None:
    """The unit's real claim: 100h split by Estimated Weight 60/40 lands in the assignment table the
    repository reads, the cost columns stay put, and the history row says one apply."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        _call(app, "PUT", BASE + "/weights", body={"weights": WEIGHT_ROWS})
        status, body = _call(
            app, "POST", BASE + "/apply", body={**LABOR_ESTIMATE, "name": "Foundation",
                                                 "confirm": "yes"}
        )
        assert status.startswith("201"), body
        assert body["assignments_updated"] == 2
        assert [row["remaining_units_after"] for row in body["rows"]] == ["60.00", "40.00"]
        repo = SQLiteP6ResourceAssignmentRepository(conn)
        rows = repo.list(SCOPE, "A-1") + repo.list(SCOPE, "A-2")
        assert [str(row.remaining_units) for row in rows] == ["60.00", "40.00"]
        assert [str(row.planned_cost) for row in rows] == ["800", "600"]
        history = _call(app, "GET", BASE + "/history")
        assert history[1]["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
        saved = history[1]["estimates"]
        assert len(saved) == 1
        assert saved[0]["name"] == "Foundation"
        assert saved[0]["wbs_id"] == "W-1"
        assert saved[0]["apply_count"] == 1
        assert saved[0]["applied_at"] == NOW.isoformat()
        # The row in the list is the summary; the plan blob belongs to the opened estimate.
        assert "plan" not in saved[0]
        opened = _call(app, "GET", "%s/%s" % (BASE, saved[0]["estimation_id"]))[1]
        assert opened["plan"]["total_units"] == "100.00"
    finally:
        conn.close()


def test_an_unmounted_assignment_source_leaves_the_namespace_unanswered() -> None:
    """No assignment repository means no Apply, and Ch.11 gates the whole window on applying, so
    the family is absent and the path belongs to the lifecycle router's 404 again."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, with_assignment_source=False)
        status, body = _call(app, "GET", BASE)
        assert status.startswith("404"), body
        assert body["code"] == "ROUTE_NOT_FOUND"
        assert SQLiteWBSMasterRepository(conn).get(SCOPE, "W-1") is not None
    finally:
        conn.close()


def test_the_namespace_does_not_shadow_the_lifecycle_routes_it_sits_next_to() -> None:
    """The mount is additive: ``.../p6/top-down-estimation`` answers here and every other
    ``.../p6/...`` path still reaches the unchanged lifecycle router."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        other = _call(app, "GET", "/api/projects/P-1/tracking/read")
        assert other[0].startswith("200"), other[1]
        assert other[1]["contract_version"] == "tracking-read-model.v1"
        assert _call(app, "GET", BASE + "/nope/nope")[0].startswith("405")
    finally:
        conn.close()
