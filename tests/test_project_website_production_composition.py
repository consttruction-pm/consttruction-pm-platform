"""Project Web Site Publisher in the composed application: mounted, DDL-free on Postgres, gated."""

from __future__ import annotations

import inspect
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from construction_pm.activity_master_repository import (
    ActivityMaster,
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
from construction_pm.http.production_composition import (
    _build_project_website_routes,
    build_project_lifecycle_wsgi_app,
)
from construction_pm.http.project_website_routes import (
    PROJECT_WEBSITE_NAMESPACE,
    ProjectWebsiteHttpRoutes,
)
from construction_pm.privilege_gates import (
    PRIVILEGE_DENIED,
    GateDecision,
    _V26_PAGES,
    route_privilege,
)
from construction_pm.project_website import (
    P6_PROJECT_WEBSITE_CONTRACT,
    WEBSITE_PRIVILEGE,
    ProjectWebsiteService,
)
from construction_pm.project_website_persistence import (
    PROJECT_WEBSITE_TABLES,
    SqliteProjectWebsiteRegister,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
    build_persisted_context,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.scheduling.activity import Activity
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

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
TENANT = "T-WEB"
PROJECT = "P-WEB"
SCOPE = BackendScope(TENANT, PROJECT, 9)
BASE = f"/api/projects/{PROJECT}/p6/{PROJECT_WEBSITE_NAMESPACE}"
PRIVILEGE_KEY = WEBSITE_PRIVILEGE


class _Stub:
    """A repository of the right shape and no behaviour: the mount never calls into these."""


class _OtherRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection


class _Administration:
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


def _routes(**overrides: Any):
    kwargs: dict[str, Any] = {
        "activities": _Stub(),
        "wbs": _Stub(),
        "lifecycle_api": _Stub(),
        "administration_api": _Stub(),
        "authorization_policy": None,
        "audit_recorder": None,
        "clock": None,
    }
    kwargs.update(overrides)
    return _build_project_website_routes(**kwargs)  # type: ignore[arg-type]


def test_the_sqlite_activity_store_carries_the_publisher_on_its_own_connection() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        activities = SQLiteActivityMasterRepository(conn)
        routes = _routes(activities=activities)
        assert isinstance(routes, ProjectWebsiteHttpRoutes)
        service = routes._service  # noqa: SLF001
        assert isinstance(service, ProjectWebsiteService)
        register = service._register  # noqa: SLF001
        assert isinstance(register, SqliteProjectWebsiteRegister)
        assert register.connection is conn
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert set(PROJECT_WEBSITE_TABLES) <= tables
    finally:
        conn.close()


def test_a_composition_without_activities_or_wbs_leaves_the_family_unmounted() -> None:
    assert _routes(activities=None) is None
    assert _routes(wbs=None) is None
    assert _routes(activities=_OtherRepository(None)) is None


def test_both_runtimes_compose_through_the_builder_that_mounts_the_family() -> None:
    builder = inspect.getsource(build_project_lifecycle_wsgi_app)
    assert "project_website_routes = _build_project_website_routes(" in builder
    assert "project_website_routes," in builder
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
    session = AuthenticatedSession("s1", "u1", TENANT, roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
    return ProjectLifecycleAPI(service)


def _seed(conn: sqlite3.Connection) -> None:
    snapshot = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-WEB",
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
        input_snapshot_id="S-WEB",
        tenant_id=TENANT,
        actor_id="u1",
    )
    snapshot.save(build_snapshot(source, context, NOW))
    context_repo.save(build_persisted_context(SCOPE, context))
    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(SCOPE, "W-1", WBSParentKind.PROJECT, None, "1", "Bridge", 1)
    )
    SQLiteActivityMasterRepository(conn).save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A-1",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Pour deck",
            wbs_id="W-1",
        )
    )
    conn.commit()


def _app(
    conn: sqlite3.Connection,
    *,
    administration_api: Any = None,
    activities: Any = None,
):
    _seed(conn)
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=default_project_policy(),
        activity_master_repository=(
            SQLiteActivityMasterRepository(conn) if activities is None else activities
        ),
        administration_api=administration_api,
        wbs_master_repository=SQLiteWBSMasterRepository(conn),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
    )


def _call_raw(app: Any, method: str, path: str, body: Any = None):
    from io import BytesIO

    status: list[str] = []
    headers: list[tuple[str, str]] = []
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "HTTP_COOKIE": "cp_session=s1",
    }
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(payload))
    environ["wsgi.input"] = BytesIO(payload)
    chunks = list(app(environ, lambda line, items: (status.append(line), headers.extend(items))))
    return status[0], dict(headers), b"".join(chunks)


def _call(app: Any, method: str, path: str, body: Any = None):
    status, _, raw = _call_raw(app, method, path, body)
    text = raw.decode("utf-8")
    return status, (json.loads(text) if text else None)


def test_the_composed_application_publishes_and_serves_the_site() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration())
        status, body = _call(app, "GET", BASE)
        assert status.startswith("200"), body
        assert body["contract_version"] == P6_PROJECT_WEBSITE_CONTRACT
        assert body["websites"] == []
        assert body["privilege"] == PRIVILEGE_KEY

        status, body = _call(
            app,
            "POST",
            BASE,
            body={
                "name": "Bridge Site",
                "description": "Published from the composed app",
                "directory": "bridge-site",
                "topics": ["general", "dates"],
            },
        )
        assert status.startswith("201"), body
        wid = body["website"]["website_id"]
        row = conn.execute(
            "SELECT name, directory, scheme_id FROM p6_project_website WHERE tenant_id=?",
            (TENANT,),
        ).fetchone()
        assert row == ("Bridge Site", "bridge-site", "default"), row

        status, headers, raw = _call_raw(app, "GET", f"{BASE}/{wid}/files/index.html")
        assert status.startswith("200"), raw[:200]
        assert headers.get("Content-Type") == "text/html; charset=utf-8"
        index = raw.decode("utf-8")
        assert "Bridge Site" in index
        assert "Bridge Package" in index
        assert "Published from the composed app" in index

        status, _, raw = _call_raw(app, "GET", f"{BASE}/{wid}/files/activities.html")
        assert status.startswith("200")
        activities_page = raw.decode("utf-8")
        assert "A-1" in activities_page and "Pour deck" in activities_page
        status, _, raw = _call_raw(app, "GET", f"{BASE}/{wid}/files/activities/A-1.html")
        assert status.startswith("200")
        page = raw.decode("utf-8")
        assert 'data-topic="general"' in page and 'data-topic="dates"' in page
        status, _, raw = _call_raw(app, "GET", f"{BASE}/{wid}/files/wbs.html")
        assert "Bridge" in raw.decode("utf-8")

        status, conflict = _call(
            app, "POST", BASE, body={"name": "Again", "directory": "bridge-site"}
        )
        assert status.startswith("409"), conflict
        assert conflict["code"] == "WEBSITE_DIRECTORY_NOT_EMPTY"

        status, deleted = _call(app, "DELETE", f"{BASE}/{wid}")
        assert status.startswith("200"), deleted
        assert deleted["deleted"] == wid
        assert _call(app, "GET", BASE)[1]["websites"] == []
    finally:
        conn.close()


def test_the_write_is_asked_of_the_matrix_as_the_publish_project_website_box() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        administration = _Administration()
        app = _app(conn, administration_api=administration)
        status, body = _call(
            app, "POST", BASE, body={"name": "Bridge Site", "directory": "bridge-site"}
        )
        assert status.startswith("201"), body
        assert [route.key for route in administration.routes] == [PRIVILEGE_KEY]
        assert _V26_PAGES[PRIVILEGE_KEY] == 491
        assert route_privilege("POST", BASE, project_id=PROJECT).key == PRIVILEGE_KEY  # type: ignore[union-attr]
    finally:
        conn.close()


def test_a_profile_denial_stops_the_publish_before_any_file_is_rendered() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, administration_api=_Administration(write_allowed=False))
        status, body = _call(
            app, "POST", BASE, body={"name": "Bridge Site", "directory": "bridge-site"}
        )
        assert status.startswith("403"), body
        assert body["code"] == PRIVILEGE_DENIED
        assert body["details"]["privilege"] == PRIVILEGE_KEY
        assert body["details"]["v26_page"] == 491
        assert conn.execute("SELECT COUNT(*) FROM p6_project_website").fetchone()[0] == 0
    finally:
        conn.close()
