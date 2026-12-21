"""Tools ▸ Job Services in the composed application: mounted, DDL-free, refused by the box (TOOLS-004).

``test_job_services.py`` measures the dialog's rules against a hand-built service,
``test_job_services_routes.py`` the boundary against a hand-built router, and
``test_job_services_persistence.py`` the row against both engines. None of them can show the two things
this unit is about. First, that the application the runtimes build reaches this router at all — the
window is only real if the composed ``extra_routes`` tuple carries it into the preview and the deployed
process. Second, that the write answers to the profile box rather than to the coarse role:

    "Administer Job Services option Determines whether the profile will enable users to set up the
    Apply Actuals, Batch Reports, Export, Schedule, and Summarize services to run at specific time
    intervals using the Job Service" (G57535-02 Ch.12, PDF p.485, footer "Page 31 of 49")

So this file pins the mount decision, then drives the real composed application:

* the family mounts on whichever engine the authoritative Activity Master uses, on *its* connection
  (:func:`_register_backend`), because the dictionary lists the tenant's projects/EPS nodes and must not
  be read from a second store;
* a composition with no activity store or no administration surface leaves the namespace unmounted — the
  deployed ``ROUTE_NOT_FOUND`` — rather than a dialog that paints Add and then writes without a decision;
* boot creates no table on PostgreSQL, because migration step 67 owns ``p6_job_service``, while the
  SQLite branch still builds its own schema in its constructor;
* the composition injects the leg dispatcher, so a due run reaches ``POST /p6/apply-actuals/run`` and
  ``POST /p6/summarize`` as the caller of the tick, and refuses a service type with no reachable engine
  by name instead of reporting it as executed; a Summarize row is run end-to-end here and its rollup is
  read back from the register, so the row's ``OK`` is the engine's answer rather than this file's;
* the route the profile matrix is asked about is ``global.administer_job_services`` at v26 page 485, and
  a profile denial does not fall through to the coarse role.
"""

from __future__ import annotations

import inspect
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
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.job_services_routes import (
    JOB_SERVICES_NAMESPACE,
    JobServicesHttpRoutes,
)
from construction_pm.http.production_composition import (
    _build_job_services_routes,
    _register_backend,
    build_project_lifecycle_wsgi_app,
)
from construction_pm.job_service_dispatcher import (
    EngineJobDispatcher,
    JobFileLogSink,
)
from construction_pm.job_services import (
    JOB_SERVICE_TYPES,
    P6_JOB_SERVICE_CONTRACT,
    JobService,
    JobServiceRunContext,
    JobServiceService,
)
from construction_pm.job_services_persistence import (
    JOB_SERVICE_TABLES,
    PostgresJobServiceRegister,
    SqliteJobServiceRegister,
)
from construction_pm.privilege_gates import (
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    GateDecision,
    _V26_PAGES,
    route_privilege,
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
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
)
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
TENANT = "T-JOB"
PROJECT = "P-JOB"
SCOPE = BackendScope(TENANT, PROJECT, 9)
BASE = f"/api/projects/{PROJECT}/p6/{JOB_SERVICES_NAMESPACE}"
PRIVILEGE_KEY = "global.administer_job_services"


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

    The real proxy raises when a write is attempted before a request binds a pooled connection, which is
    why the deployed register holds its connection and says nothing until a route asks.
    """

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.commits = 0
        self.rollbacks = 0

    def execute(self, sql: str, params=()) -> _FakeResult:
        self.statements.append(sql)
        return _FakeResult()

    def transaction(self):
        return nullcontext()

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def ddl(self) -> list[str]:
        return [s for s in self.statements if "CREATE TABLE" in s.upper()]


class _Administration:
    """The two reads :class:`JobServicesHttpRoutes` asks of the platform's administration surface.

    Records the route object it was handed so the test can name the privilege key and the v26 page the
    gate cites, rather than trusting the rule table alone.

    ``preferences`` is the read Tools ▸ Summarize's own route asks of the same surface (Ch.11 printed p.9
    puts the summarization section in Admin, Preferences). This stub stores nothing, and the route's own
    answer for an unreadable section is to write no spreads and say so —
    ``project_lifecycle_routes.py:961`` returns ``(None, None)`` rather than falling back to shipped
    defaults — so the stub returns an empty document instead of inventing a confirmed section.
    """

    def __init__(self, *, module_allowed: bool = True, write_allowed: bool = True) -> None:
        self.module_allowed = module_allowed
        self.write_allowed = write_allowed
        self.modules: list[dict[str, Any]] = []
        self.routes: list[Any] = []

    def module_gate(self, *, user_id: str, tenant_id: str, roles: Any) -> GateDecision:
        self.modules.append({"user_id": user_id, "tenant_id": tenant_id, "roles": tuple(roles)})
        if self.module_allowed:
            return GateDecision(True, "module-granted")
        return GateDecision(False, "module-denied")

    def mutation_gate(self, auth: Any, *, route: Any) -> GateDecision:
        self.routes.append(route)
        if self.write_allowed:
            return GateDecision(True, "profile-granted", route)
        return GateDecision(False, "profile-denied", route)

    def preferences(self, *, tenant_id: str, project_id: str, context: Any) -> dict[str, Any]:
        return {}


def _routes(**overrides: Any):
    kwargs: dict[str, Any] = {
        "activities": _Stub(),
        "lifecycle_api": _Stub(),
        "administration_api": _Stub(),
        "authorization_policy": None,
        "audit_recorder": None,
        "clock": None,
    }
    kwargs.update(overrides)
    return _build_job_services_routes(**kwargs)  # type: ignore[arg-type]


def test_the_sqlite_activity_store_carries_the_dictionary_on_its_own_connection() -> None:
    """The dialog lists the tenant's projects/EPS nodes, so its rows belong to the store that knows
    those nodes. A second connection would answer a dictionary of ids the open project cannot show."""

    conn = sqlite3.connect(":memory:")
    try:
        activities = SQLiteActivityMasterRepository(conn)
        assert _register_backend(activities) == ("sqlite", conn)
        routes = _routes(activities=activities)
        assert isinstance(routes, JobServicesHttpRoutes)
        service = routes._service  # noqa: SLF001 - the composition's own wiring
        assert isinstance(service, JobServiceService)
        register = service._register  # noqa: SLF001
        assert isinstance(register, SqliteJobServiceRegister)
        assert register.connection is conn
    finally:
        conn.close()


def test_the_sqlite_branch_creates_its_relation_at_composition() -> None:
    """The preview runtime has no migration runner, so its register builds its own schema — the one
    name step 67 creates on the deployment, which is what keeps the dialects from drifting apart."""

    conn = sqlite3.connect(":memory:")
    try:
        assert _routes(activities=SQLiteActivityMasterRepository(conn)) is not None
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert set(JOB_SERVICE_TABLES) <= tables, sorted(tables)
    finally:
        conn.close()


def test_the_deployment_repository_mounts_the_family_without_touching_the_database() -> None:
    """Boot runs before a request binds the pooled connection: one statement here and every route in
    the application raises ``REQUEST_CONNECTION_MISSING`` (the deployed symptom UTIL-001 closed). Step
    67 owns ``p6_job_service``, so this branch must stay silent."""

    connection = _FakeRequestConnection()
    activities = PostgresActivityMasterRepository(connection)
    assert _register_backend(activities) == ("postgres", connection)
    routes = _routes(activities=activities)
    assert isinstance(routes, JobServicesHttpRoutes)
    register = routes._service._register  # noqa: SLF001
    assert isinstance(register, PostgresJobServiceRegister)
    assert register.connection is connection
    assert connection.statements == [], connection.statements
    assert connection.ddl() == []
    assert (connection.commits, connection.rollbacks) == (0, 0)


@pytest.mark.parametrize("missing", ["activities", "administration_api"])
def test_a_composition_that_cannot_answer_for_the_dictionary_leaves_it_unmounted(
    missing: str,
) -> None:
    """No activity store means no project/EPS list to assign; no administration surface means the
    Ch.12 box cannot be consulted. Mounting anyway would paint a dialog whose every Add either
    invents targets or writes unasked."""

    assert _routes(**{missing: None}) is None


def test_an_unrecognised_repository_leaves_the_namespace_as_route_not_found() -> None:
    """``_register_backend`` knows two engines. A third gets nothing mounted, which is the honest
    deployed answer, instead of a window that can store jobs it can never resolve nodes against."""

    assert _register_backend(None) is None
    assert _register_backend(_OtherRepository(object())) is None
    assert _register_backend(_OtherRepository(None)) is None
    assert _routes(activities=_OtherRepository(_FakeRequestConnection())) is None


def test_the_clock_reaches_the_router_whole_and_the_service_as_a_callable() -> None:
    """The router asks the clock for ``.now()`` per request (session expiry, audit stamps); the
    service wants one callable it may call once per write, and it derives the Next Run slot from it.
    Handing either side the wrong shape is a ``TypeError`` at the first click."""

    class Clock:
        def now(self) -> datetime:
            return NOW

    conn = sqlite3.connect(":memory:")
    try:
        clock = Clock()
        routes = _routes(activities=SQLiteActivityMasterRepository(conn), clock=clock)
        assert routes is not None
        assert routes._clock is clock  # noqa: SLF001
        service_clock = routes._service._clock  # noqa: SLF001
        assert service_clock == clock.now and service_clock.__self__ is clock
        assert service_clock() == NOW
    finally:
        conn.close()


def test_the_composition_injects_a_leg_dispatcher_that_refuses_by_name_without_engines() -> None:
    """Ch.14's precondition — "The Job Service Server component must be installed to use the Job Services
    feature" (pages.txt:23560-23561) — is still unsatisfied: this deployment ships no daemon. What it does
    have is an executor composed from route families, and the composition installs it. Given no route
    family, the dispatcher it installs refuses every service type by name, so the row's Last Run Status is
    still a refusal the operator can read rather than a claim that work happened."""

    conn = sqlite3.connect(":memory:")
    try:
        routes = _routes(activities=SQLiteActivityMasterRepository(conn))
        assert routes is not None
        dispatcher = routes._service._dispatcher  # noqa: SLF001
        assert isinstance(dispatcher, EngineJobDispatcher)
        assert dispatcher.requires_principal is True, "an anonymous tick must not reach an engine"
        for service_type in JOB_SERVICE_TYPES:
            assert dispatcher._runners.for_type(service_type) is None  # noqa: SLF001
            result = dispatcher(
                JobService(
                    tenant_id="T1", job_num=1, job_name="Nightly", service_type=service_type
                ),
                ["p-a"],
                JobServiceRunContext(session_id="s-1", tenant_id="T1"),
            )
            assert result.state == "refused", service_type
            assert result.detail == f"JOB_SERVICE_ENGINE_UNAVAILABLE:{service_type}"
    finally:
        conn.close()


def test_the_route_families_handed_to_the_composition_are_the_legs_a_row_can_reach() -> None:
    """``apply_actuals_routes=`` and ``lifecycle_routes=`` are not decoration. Hand them over and exactly
    the two service types this deployment has a reachable engine for become runnable, while Batch Reports,
    Export and Schedule keep the named refusal — the honest half of Ch.14's five. ``CUBI_JOB_LOG_ROOT`` is
    likewise read here rather than in a leg, because Ch.11's "Log to File checkbox to send log information
    on the current job to a file you specify" (lines 23592-23593) needs a root the deployment owns."""

    conn = sqlite3.connect(":memory:")
    try:
        routes = _routes(
            activities=SQLiteActivityMasterRepository(conn),
            apply_actuals_routes=_Stub(),
            lifecycle_routes=_Stub(),
            environment={"CUBI_JOB_LOG_ROOT": "/tmp/cubi-jobs"},
        )
        assert routes is not None
        dispatcher = routes._service._dispatcher  # noqa: SLF001
        legs = {
            service_type: dispatcher._runners.for_type(service_type) is not None  # noqa: SLF001
            for service_type in JOB_SERVICE_TYPES
        }
        assert legs == {
            "apply_actuals": True,
            "batch_reports": False,
            "export": False,
            "schedule": False,
            "summarize": True,
        }
        assert isinstance(dispatcher._log_sink, JobFileLogSink)  # noqa: SLF001
        # With the variable unset the run still happens; the row says the log had nowhere to go.
        without_root = _routes(
            activities=SQLiteActivityMasterRepository(sqlite3.connect(":memory:")),
            apply_actuals_routes=_Stub(),
            lifecycle_routes=_Stub(),
            environment={},
        )
        assert without_root is not None
        assert without_root._service._dispatcher._log_sink is None  # noqa: SLF001
    finally:
        conn.close()


def test_a_due_summarize_job_runs_through_the_project_s_own_route_in_the_composed_app() -> None:
    """The claim TOOLS-004 exists to earn: a stored service runs on its stated trigger, and it runs by
    asking the project's own engine. Nothing here is a stand-in for the rollup — the tick reaches the same
    ``POST /api/projects/<id>/p6/summarize`` the Tools ▸ Summarize dialog posts to, that route resolves the
    tick's own session and its own module/mutation gates, and the row reports what the engine answered.
    An ``OK`` here belongs to the route family, not to the dispatcher.
    """

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(
            conn,
            administration_api=_Administration(),
            wbs_master_repository=SQLiteWBSMasterRepository(conn),
        )
        # The surface the leg posts to is really mounted: it answers on its own, before any job exists.
        direct = _call(
            app,
            "POST",
            f"/api/projects/{PROJECT}/p6/summarize",
            body={"scope": "open_projects", "open_project_ids": [PROJECT]},
        )
        assert direct[0].startswith("200"), direct[1]
        created = _call(
            app,
            "POST",
            BASE,
            body={"job_name": "Rolled", "service_type": "summarize", "run_job": "every_week",
                  "weekday": 0, "run_time": "02:00", "timezone_name": "UTC"},
        )[1]
        job_num = created["job_num"]
        assert _call(
            app,
            "POST",
            f"{BASE}/{job_num}/assign",
            body={"add": [{"kind": "project", "node_id": PROJECT}], "remove": [], "revision": 1},
        )[0].startswith("200")
        conn.execute(
            "UPDATE p6_job_service SET next_run_at=? WHERE tenant_id=? AND job_num=?",
            ("2026-12-19T08:00:00+00:00", TENANT, job_num),
        )
        conn.commit()
        assert not _call(app, "GET", f"{BASE}/{job_num}")[1]["last_run_status"], "no run yet"
        due = _call(app, "POST", BASE + "/run-due")[1]
        assert (due["checked"], due["ran"], due["refused"]) == (1, 1, 0), due
        result = due["results"][0]
        assert result["state"] == "ok", result
        assert "summarized 1 rows" in result["detail"], result
        assert PROJECT in result["detail"], result
        row = _call(app, "GET", f"{BASE}/{job_num}")[1]
        assert row["last_run_status"] == "OK", row
        assert row["last_run_detail"] == result["detail"]
        assert row["last_run_at"] == "2026-12-19T09:00:00+00:00", row
        assert row["next_run_at"] > row["last_run_at"], "a run keeps the schedule Ch.11 stored"
        # The roll is stored data the run wrote, not a sentence the tick composed: the read behind the
        # Summarize dialog shows the register filled.
        summary = _call(app, "GET", f"/api/projects/{PROJECT}/p6/summarize")[1]
        assert summary.get("rollup"), summary
        # A tick with nobody authenticated behind it never reaches the engine: the route refuses it, and
        # the row still carries the run the authenticated tick made.
        anonymous = _call(app, "POST", BASE + "/run-due", cookie="")
        assert anonymous[0].startswith("401"), anonymous
        assert _call(app, "GET", f"{BASE}/{job_num}")[1]["last_run_detail"] == result["detail"]
    finally:
        conn.close()


def test_both_runtimes_compose_through_the_builder_that_mounts_the_family() -> None:
    """The family is added to the ``extra_routes`` tuple of :func:`build_project_lifecycle_wsgi_app`,
    which is the single builder the preview and the deployed process call. A mount only in one of them
    is a window that works in the preview and answers 404 in production."""

    builder = inspect.getsource(build_project_lifecycle_wsgi_app)
    assert "job_services_routes = _build_job_services_routes(" in builder
    assert "job_services_routes," in builder
    from construction_pm.deployment import production_runtime
    from construction_pm.preview import runtime as preview_runtime

    for module in (preview_runtime, production_runtime):
        source = inspect.getsource(module)
        assert "build_project_lifecycle_wsgi_app(" in source, module.__name__


# --------------------------------------------- the composed application


class _Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None

    def get_session(self, session_id: str, *, now: datetime):
        return self.get(session_id)


class _Projects:
    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[ProjectSummary, ...]:
        return (ProjectSummary(PROJECT, tenant_id, "Bridge Package", 9),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Bridge Package", 9)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


def _lifecycle_api(*, roles: Any = frozenset({"project_admin"})) -> ProjectLifecycleAPI:
    session = AuthenticatedSession(
        "s1", "u1", TENANT, roles, NOW + timedelta(hours=1)
    )
    service = ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
    return ProjectLifecycleAPI(service)


def _seed(conn: sqlite3.Connection) -> None:
    """One project row, so ``open_project`` has an authoritative store to answer against."""

    snapshot = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-JOB",
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A-1", 2),),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id=PROJECT,
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp=NOW.isoformat(),
        input_snapshot_id="S-JOB",
        tenant_id=TENANT,
        actor_id="u1",
    )
    snapshot.save(build_snapshot(source, context, NOW))
    context_repo.save(build_persisted_context(SCOPE, context))
    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(SCOPE, "W-1", WBSParentKind.PROJECT, None, "1", "Bridge", 1)
    )
    SQLiteActivityMasterRepository(conn).save(
        replace(
            ActivityMaster(
                scope=SCOPE,
                activity_id="A-1",
                duration_value=Decimal("5"),
                duration_unit=DurationUnit.WORKING_DAY,
                name="Pour deck",
                wbs_id="W-1",
            ),
            status=ActivityStatus.IN_PROGRESS,
        )
    )
    conn.commit()


def _app(
    conn: sqlite3.Connection,
    *,
    administration_api: Any = None,
    activities: Any = None,
    lifecycle_api: Any = None,
    **extra: Any,
):
    _seed(conn)
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle_api or _lifecycle_api(),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=default_project_policy(),
        activity_master_repository=(
            SQLiteActivityMasterRepository(conn) if activities is None else activities
        ),
        administration_api=administration_api,
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        **extra,
    )


def _call(app, method: str, path: str, body: Any = None, query: str = "", cookie: str = "cp_session=s1"):
    from io import BytesIO

    status: list[str] = []
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "HTTP_COOKIE": cookie,
        "QUERY_STRING": query,
    }
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(payload))
    environ["wsgi.input"] = BytesIO(payload)
    chunks = list(app(environ, lambda line, headers: status.append(line)))
    text = b"".join(chunks).decode("utf-8")
    return status[0], (json.loads(text) if text else None)


def test_the_composed_application_answers_the_dictionary_read() -> None:
    """Not a hand-built router: the namespace as the runtime mounts it, with the vocabulary Ch.14's
    Job Services dialog is built from."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration())
        status, body = _call(app, "GET", BASE)
        assert status.startswith("200"), body
        assert body["contract_version"] == P6_JOB_SERVICE_CONTRACT
        assert body["jobs"] == []
        assert body["catalogue"]["privilege"] == PRIVILEGE_KEY
        catalogue = _call(app, "GET", BASE + "/catalogue")
        assert catalogue[0].startswith("200"), catalogue[1]
        assert [row["value"] for row in catalogue[1]["service_types"]] == list(JOB_SERVICE_TYPES)
        assert catalogue[1]["statuses"] == ["enabled", "disabled"]
        assert len(catalogue[1]["run_job_modes"]) == 4
        assert catalogue[1]["job_name_max"] == 100
    finally:
        conn.close()


def test_an_add_through_the_composed_application_lands_on_the_activity_connection() -> None:
    """The one-store claim: the row a click writes is a row of the same database the Activity Master
    was opened from, so the same application can list it and the dialog can show its Next Run slot."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration())
        status, body = _call(
            app,
            "POST",
            BASE,
            body={
                "job_name": "Nightly schedule",
                "service_type": "schedule",
                "status": "enabled",
                "run_job": "every_week",
                "weekday": 0,
                "run_time": "02:00",
                "timezone_name": "UTC",
            },
        )
        assert status.startswith("201"), body
        assert body["next_run_at"] is not None
        assert body["revision"] == 1
        listed = _call(app, "GET", BASE)[1]
        assert [row["job_num"] for row in listed["jobs"]] == [body["job_num"]]
        assert [t["node_id"] for t in listed["jobs"][0]["targets"]] == []
        stored = conn.execute(
            "SELECT job_name, service_type, run_job FROM p6_job_service WHERE tenant_id=?",
            (TENANT,),
        ).fetchone()
        assert stored == ("Nightly schedule", "schedule", "every_week"), stored
    finally:
        conn.close()


def test_the_write_is_asked_of_the_matrix_as_the_job_services_box() -> None:
    """The composition hands the router the platform's own administration surface, so the route the
    gate sees is Ch.12's global box on its v26 page — not a project-scoped guess invented here."""

    conn = sqlite3.connect(":memory:")
    try:
        administration = _Administration()
        app = _app(conn, administration_api=administration)
        status, _ = _call(
            app,
            "POST",
            BASE,
            body={"job_name": "Weekly", "service_type": "schedule", "run_job": "every_week",
                  "weekday": 0, "run_time": "02:00", "timezone_name": "UTC"},
        )
        assert status.startswith("201")
        assert [route.key for route in administration.routes] == [PRIVILEGE_KEY]
        assert [route.v26_page for route in administration.routes] == [_V26_PAGES[PRIVILEGE_KEY]]
        assert administration.modules[0]["tenant_id"] == TENANT
    finally:
        conn.close()


def test_a_profile_without_the_box_is_refused_before_the_register_is_touched() -> None:
    """Ch.12's sentence is a profile permission, and Ch.14 repeats it as a precondition. The refusal
    must be the profile's ``PRIVILEGE_DENIED``, not a fall-through to the coarse project role that
    would let an ungranted account write the tenant's dictionary."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration(write_allowed=False))
        status, body = _call(
            app,
            "POST",
            BASE,
            body={"job_name": "Ungranted", "service_type": "schedule", "run_job": "every_week",
                  "weekday": 0, "run_time": "02:00", "timezone_name": "UTC"},
        )
        assert status.startswith("403"), body
        assert body["code"] == PRIVILEGE_DENIED
        # The box is named in the detail, which is what lets the dialog say which permission to ask for.
        assert body["details"]["privilege"] == PRIVILEGE_KEY, body
        assert body["details"]["reason"] == "profile-denied", body
        assert body["details"]["v26_page"] == _V26_PAGES[PRIVILEGE_KEY], body
        assert body["details"]["privilege_label"], body
        assert conn.execute("SELECT COUNT(*) FROM p6_job_service").fetchone()[0] == 0
        # Reads are not setup: the dialog still lists what the tenant holds.
        assert _call(app, "GET", BASE)[0].startswith("200")
    finally:
        conn.close()


def test_a_module_denial_closes_the_window_before_a_project_is_opened() -> None:
    """Admin ▸ Users ▸ Module Access decides entry before the profile matrix decides commands, so a
    tenant the module is off for cannot even list the dictionary."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration(module_allowed=False))
        status, body = _call(app, "GET", BASE)
        assert status.startswith("403"), body
        assert body["code"] == MODULE_DENIED
    finally:
        conn.close()


def test_a_composition_with_no_administration_surface_still_reads_but_cannot_write() -> None:
    """``administration_api=None`` is how a caller without the profile store composes the app. Here
    that means no mount at all: a window that could not consult the box is worse than no window."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=None)
        status, body = _call(app, "GET", BASE)
        assert status.startswith("404"), body
        assert body["code"] == "ROUTE_NOT_FOUND"
    finally:
        conn.close()


def test_a_service_with_no_reachable_engine_is_refused_by_name_and_keeps_its_schedule() -> None:
    """The composed application installs the leg dispatcher, and Schedule is the type this deployment
    cannot run: ``SchedulingJobAPI.submit`` wants the ``snapshot_id`` a scheduling pass publishes
    (``scheduling_job_api.py:127``), which a job-service leg has no business inventing. So the tick reports
    the refusal in the two columns Help's Job Details tab prints — naming the type rather than hiding
    behind a generic word — and the row keeps its Next Run slot."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration())
        created = _call(
            app,
            "POST",
            BASE,
            body={"job_name": "Nightly", "service_type": "schedule", "run_job": "every_week",
                  "weekday": 0, "run_time": "02:00", "timezone_name": "UTC"},
        )[1]
        job_num = created["job_num"]
        assigned = _call(
            app,
            "POST",
            f"{BASE}/{job_num}/assign",
            body={"add": [{"kind": "project", "node_id": PROJECT}], "remove": [], "revision": 1},
        )
        assert assigned[0].startswith("200"), assigned[1]
        # Compose cannot wind its own clock forward, and the tick's premise is a date that arrived, so
        # the row is stepped back the way a stored schedule would be by the time a server reaches it.
        conn.execute(
            "UPDATE p6_job_service SET next_run_at=? WHERE tenant_id=? AND job_num=?",
            ("2026-12-19T08:00:00+00:00", TENANT, job_num),
        )
        conn.commit()
        status, body = _call(app, "POST", BASE + "/run-due")
        assert status.startswith("200"), body
        assert (body["checked"], body["ran"], body["refused"]) == (1, 0, 1), body
        assert body["results"][0]["detail"] == "JOB_SERVICE_ENGINE_UNAVAILABLE:schedule"
        assert body["results"][0]["projects"] == [PROJECT], body
        row = _call(app, "GET", f"{BASE}/{job_num}")[1]
        assert row["last_run_status"] == "refused"
        assert row["last_run_detail"] == "JOB_SERVICE_ENGINE_UNAVAILABLE:schedule"
        assert row["last_run_at"] == "2026-12-19T09:00:00+00:00", row
        assert row["next_run_at"] > "2026-12-19T09:00:00", "a refusal does not cancel the schedule"
        history = _call(app, "GET", f"{BASE}/{job_num}/history")[1]
        assert history["last_run_status"] == "refused"
        assert history["next_run_at"] == row["next_run_at"]
    finally:
        conn.close()


def test_a_job_with_no_assigned_node_reports_the_missing_target_rather_than_running() -> None:
    """Ch.11 has the operator Assign projects before the job can do anything; the composition cannot
    expand an EPS it was never given, so the row says why the run did nothing instead of failing."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration())
        created = _call(
            app,
            "POST",
            BASE,
            body={"job_name": "Empty", "service_type": "summarize", "run_job": "every_week",
                  "weekday": 0, "run_time": "02:00", "timezone_name": "UTC"},
        )[1]
        conn.execute(
            "UPDATE p6_job_service SET next_run_at=? WHERE tenant_id=? AND job_num=?",
            ("2026-12-19T08:00:00+00:00", TENANT, created["job_num"]),
        )
        conn.commit()
        body = _call(app, "POST", BASE + "/run-due")[1]
        assert body["refused"] == 1 and body["ran"] == 0, body
        row = _call(app, "GET", f"{BASE}/{created['job_num']}")[1]
        assert row["last_run_detail"] == "JOB_SERVICE_NO_TARGETS", row
        # The Add path is a write the box allows; the refusal is a run fact, never an HTTP status.
        assert _call(app, "GET", BASE)[0].startswith("200")
    finally:
        conn.close()


def test_the_namespace_does_not_shadow_the_routes_it_sits_next_to() -> None:
    """The mount is additive: ``…/p6/job-services`` answers here, a path the family does not own
    belongs to the lifecycle router again, and an unknown verb on its own path is its 405."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration())
        # A word where a job number belongs is this family's own refusal, and an action tail read by
        # GET is its 405; neither is handed back to the lifecycle router.
        bad = _call(app, "GET", BASE + "/nope/nope")
        assert bad[0].startswith("400"), bad[1]
        assert bad[1]["code"] == "INVALID_JOB_SERVICE_NUM"
        reserved = _call(app, "GET", BASE + "/history")
        assert reserved[0].startswith("405"), reserved[1]
        other = _call(app, "GET", f"/api/projects/{PROJECT}/tracking/read")
        assert other[0].startswith("200"), other[1]
        assert other[1]["contract_version"] == "tracking-read-model.v1"
    finally:
        conn.close()


def test_the_gate_rule_for_this_family_is_the_one_the_router_asks() -> None:
    """The composition mounts a router whose route table is :data:`GATE_RULES`; pin the pair so a rule
    renamed there cannot leave the window asking a key no profile can ever hold."""

    route = route_privilege("POST", BASE, b"{}", project_id=PROJECT)
    assert route is not None and route.key == PRIVILEGE_KEY
    assert route_privilege("GET", BASE, b"", project_id=PROJECT) is None
