from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
import json
import sqlite3

import pytest

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import AuthenticatedSession, ProjectSummary
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.schedule_calculation_context_repository import SQLiteCalculationContextRepository, build_persisted_context
from construction_pm.schedule_input_snapshot_repository import SQLiteScheduleInputSnapshotRepository, build_snapshot
from construction_pm.scheduling.activity import Activity
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleInput, AuthoritativeScheduleMode
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarReference, CalendarResolverRegistry
from construction_pm.scheduling.schedule_options import ScheduleOptions
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.resource_leveling import (
    BackwardLevelingActivity,
    LevelingActivity,
    ResourceCapacity,
    ResourceDemand,
    ResourceLevelingOptions,
)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def __init__(self) -> None:
        self.items = {"P-1": ("P-1", "Project One", 9)}

    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[ProjectSummary, ...]:
        return tuple(
            ProjectSummary(project_id, tenant_id, name, revision)
            for project_id, (project_id, name, revision) in self.items.items()
        )

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        item = self.items.get(project_id)
        if item is None:
            return None
        return ProjectSummary(item[0], tenant_id, item[1], item[2])

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        self.items[project_id] = (project_id, name, 0)
        return ProjectSummary(project_id, tenant_id, name, 0)


def _lifecycle_api(now: datetime) -> ProjectLifecycleAPI:
    session = AuthenticatedSession(
        "s1", "u1", "T-1", frozenset({"project_admin"}), now + timedelta(hours=1)
    )
    from construction_pm.application.project_lifecycle import ProjectLifecycleService

    service = ProjectLifecycleService(
        Sessions(session),
        Projects(),
        default_project_policy(),
    )
    return ProjectLifecycleAPI(service)


def test_production_composition_wires_persisted_context_into_schedule_query_route():
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    now = datetime(2026, 9, 30, tzinfo=timezone.utc)

    source = AuthoritativeScheduleInput(
        snapshot_id="S-PROD",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2),),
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
        calculation_timestamp=now.isoformat(),
        input_snapshot_id="S-PROD",
        tenant_id="T-1",
        actor_id="authoritative-actor",
    )
    snapshot_repo.save(build_snapshot(source, context, now))
    context_repo.save(build_persisted_context(BackendScope("T-1", "P-1", 9), context))

    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
    )

    payload = {
        "contract_version": "schedule-query.v1",
        "query_id": "Q-PROD",
        "scope": {"tenant_id": "T-1", "project_id": "P-1", "project_revision": 9},
        "requested_by": "u1",
        "query_text": "show schedule",
        "kind": "fact",
        "language": "en",
        "constraints": {"snapshot_id": "S-PROD"},
    }
    body = json.dumps(payload).encode()

    status_line: list[str] = []
    result: list[bytes] = []
    environ = {"REQUEST_METHOD": "POST", "PATH_INFO": "/api/v1/schedule/query", "HTTP_COOKIE": "cp_session=s1", "CONTENT_LENGTH": str(len(body)), "wsgi.input": BytesIO(body)}

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        status_line.append(status)

    result.extend(app(environ, start_response))
    payload_out = json.loads(b''.join(result))

    assert status_line == ["200 OK"]
    assert payload_out["contract_version"] == "schedule-query-result.v1"
    assert payload_out["query_id"] == "Q-PROD"
    assert payload_out["scope"] == {"tenant_id": "T-1", "project_id": "P-1", "project_revision": 9}
    assert payload_out["data"]["project_finish"] == "2026-09-22"
    assert payload_out["data"]["calculation_run_identity"]

def test_production_composition_executes_snapshot_bound_resource_leveling():
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    start = date(2026, 9, 21)
    end = date(2026, 9, 22)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-PROD-LEVEL", tenant_id="T-1", project_id="P-1", project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED, project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2),), relationships=(), activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(level_all_resources=True), project_start=start,
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp=now.isoformat(), input_snapshot_id="S-PROD-LEVEL",
        tenant_id="T-1", actor_id="authoritative-actor",
    )
    snapshot = build_snapshot(source, context, now)
    snapshot_repo.save(snapshot)
    context_repo.save(build_persisted_context(BackendScope("T-1", "P-1", 9), context))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    demand = ResourceDemand("R-1", start, Decimal("4"), "A")
    leveling_input = SchedulerLevelingInput(
        forward_activities=(LevelingActivity("A", start, end, 0, (demand,)),),
        backward_activities=(BackwardLevelingActivity("A", start, end, start, end, (demand,)),),
        capacities=(ResourceCapacity("R-1", start, Decimal("8"), "RC-1", "v1", "a" * 64),),
        options=ResourceLevelingOptions(level_all_resources=True),
        source_snapshot_id=snapshot.snapshot_id, source_snapshot_hash=snapshot.snapshot_hash,
        source_calculation_identity=context.calculation_identity,
        resource_facts_hash="b" * 64, calendar_manifest_hash="c" * 64,
    )
    resolver_calls = []
    def resolve_leveling(loaded_snapshot, loaded_context, loaded_registry, loaded_auth_context):
        resolver_calls.append((loaded_snapshot.snapshot_hash, loaded_auth_context.tenant_id, loaded_auth_context.project_id, loaded_auth_context.user_id))
        return leveling_input

    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now), snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
        leveling_input_resolver=resolve_leveling,
    )
    payload = {
        "contract_version": "schedule-query.v1", "query_id": "Q-PROD-LEVEL",
        "scope": {"tenant_id": "T-1", "project_id": "P-1", "project_revision": 9},
        "requested_by": "u1", "query_text": "level resources", "kind": "fact",
        "language": "en", "constraints": {"snapshot_id": "S-PROD-LEVEL"},
    }
    body = json.dumps(payload).encode()
    status_line, result = [], []
    environ = {
        "REQUEST_METHOD": "POST", "PATH_INFO": "/api/v1/schedule/query",
        "HTTP_COOKIE": "cp_session=s1", "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    def start_response(status, headers):
        status_line.append(status)
    result.extend(app(environ, start_response))
    output = json.loads(b"".join(result))
    assert status_line == ["200 OK"]
    assert resolver_calls == [(snapshot.snapshot_hash, "T-1", "P-1", "u1")]
    assert output["data"]["project_finish"] == "2026-09-22"
    assert output["data"]["calculation_run_identity"]


class FakeBackendP0API:
    def read_workspace_control_room(self, *, tenant_id, project_id, revision, auth_context):
        return {
            "contract_version": "workspace-control-room.v1",
            "scope": {
                "tenant_id": tenant_id,
                "project_id": project_id,
                "project_revision": revision,
            },
            "rows": [],
        }


def test_production_composition_wires_backend_p0_workspace_control_room():
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    backend_p0_api = FakeBackendP0API()

    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        backend_p0_api=backend_p0_api,
        clock=type("Clock", (), {"now": lambda self: now})(),
    )

    status_line: list[str] = []
    result: list[bytes] = []
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": "/api/v1/workspace/control-room/read",
        "HTTP_COOKIE": "cp_session=s1",
        "HTTP_X_TENANT_ID": "T-1",
        "HTTP_X_PROJECT_ID": "P-1",
        "HTTP_X_PROJECT_REVISION": "9",
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(b""),
    }

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        status_line.append(status)

    result.extend(app(environ, start_response))
    payload_out = json.loads(b"".join(result))

    assert status_line == ["200 OK"]
    assert payload_out["contract_version"] == "workspace-control-room.v1"
    assert payload_out["scope"] == {
        "tenant_id": "T-1",
        "project_id": "P-1",
        "project_revision": 9,
    }


def test_leveling_enabled_snapshot_without_immutable_leveling_input_returns_structured_query_error():
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    scope = BackendScope("T-1", "P-1", 9)

    source = AuthoritativeScheduleInput(
        snapshot_id="S-LEVELING-MISSING",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2),),
        relationships=(),
        activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(level_all_resources=True),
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
        calculation_timestamp=now.isoformat(),
        input_snapshot_id="S-LEVELING-MISSING",
        tenant_id="T-1",
        actor_id="authoritative-actor",
    )
    snapshot_repo.save(build_snapshot(source, context, now))
    context_repo.save(build_persisted_context(scope, context))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
    )
    payload = {
        "contract_version": "schedule-query.v1",
        "query_id": "Q-LEVELING-MISSING",
        "scope": {"tenant_id": "T-1", "project_id": "P-1", "project_revision": 9},
        "requested_by": "u1",
        "query_text": "level resources",
        "kind": "fact",
        "language": "en",
        "constraints": {"snapshot_id": "S-LEVELING-MISSING"},
    }
    body = json.dumps(payload).encode()
    status_line: list[str] = []
    result: list[bytes] = []
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/v1/schedule/query",
        "HTTP_COOKIE": "cp_session=s1",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        status_line.append(status)

    result.extend(app(environ, start_response))
    payload_out = json.loads(b"".join(result))

    assert status_line == ["400 Bad Request"]
    assert payload_out["error"]["category"] == "validation"
    assert payload_out["error"]["code"] == "SCHEDULE_LEVELING_INPUT_REQUIRED"
    assert payload_out["error"]["retryable"] is False
    assert "data" not in payload_out
    conn.close()


def test_production_composition_exposes_operational_health_endpoints() -> None:
    conn = sqlite3.connect(":memory:")
    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: CalendarResolverRegistry(),
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
        environment={},
        operational_endpoints=True,
    )

    def request(path: str):
        captured: dict[str, object] = {}

        def start_response(status: str, headers: list[tuple[str, str]]) -> None:
            captured["status"] = status
            captured["headers"] = dict(headers)

        body = b"".join(
            app({"REQUEST_METHOD": "GET", "PATH_INFO": path}, start_response)
        )
        return captured, body

    captured, body = request("/api/health/live")
    assert captured["status"] == "200 OK"
    assert json.loads(body)["status"] == "alive"
    assert "X-Request-ID" in captured["headers"]

    captured, body = request("/api/health/ready")
    assert captured["status"] == "200 OK"
    payload = json.loads(body)
    assert payload["status"] in {"ready", "degraded"}
    assert any(component["name"] == "configuration" for component in payload["components"])
    conn.close()


def test_production_composition_reads_the_assistant_flag_from_its_environment(
    monkeypatch,
) -> None:
    """Verify CUBI_AI_ENABLED flag controls orchestrator creation (provider-free)."""
    from construction_pm.http import production_composition

    # The ambient process environment says enabled; the supplied mapping says no.
    monkeypatch.setenv("CUBI_AI_ENABLED", "true")

    conn = sqlite3.connect(":memory:")
    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    
    # When CUBI_AI_ENABLED=false in environment mapping, orchestrator is not created
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
        environment={"CUBI_AI_ENABLED": "false"},
    )
    # App should be created successfully without orchestrator
    assert app is not None

    # Enabled through the supplied mapping: the composition then correctly refuses
    # to expose the assistant without a durable AI action runtime.
    with pytest.raises(
        AIActionRuntimeError, match="AI_ASSISTANT_ACTION_RUNTIME_REQUIRED"
    ):
        build_project_lifecycle_wsgi_app(
            lifecycle_api=_lifecycle_api(now),
            snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
            calendar_registry_factory=lambda: registry,
            calculation_context_repository=SQLiteCalculationContextRepository(conn),
            authorization_policy=default_project_policy(),
            clock=type("Clock", (), {"now": lambda self: now})(),
            environment={"CUBI_AI_ENABLED": "true"},
        )
    
    conn.close()


def _durable_job_fixture(now: datetime):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-PROD",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2), Activity("B", 1)),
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
        calculation_timestamp=now.isoformat(),
        input_snapshot_id="S-PROD",
        tenant_id="T-1",
        actor_id="authoritative-actor",
    )
    snapshot_repo.save(build_snapshot(source, context, now))
    context_repo.save(build_persisted_context(BackendScope("T-1", "P-1", 9), context))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    return snapshot_repo, context_repo, registry


def _call(app, method, path, *, body: bytes = b"", cookie: str | None = None, headers=None):
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for name, value in (headers or {}).items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    status_line: list[str] = []
    chunks: list[bytes] = []

    def start_response(status, response_headers):
        status_line.append(status)

    chunks.extend(app(environ, start_response))
    return status_line[0], json.loads(b"".join(chunks) or b"{}")


def test_production_composition_wires_durable_job_routes_when_a_repository_exists():
    from construction_pm.scheduling_job_lifecycle import InMemorySchedulingJobRepository

    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    snapshot_repo, context_repo, registry = _durable_job_fixture(now)
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
        scheduling_job_repository=InMemorySchedulingJobRepository(),
        scheduling_worker_token="composition-token",
    )

    status, view = _call(
        app,
        "POST",
        "/api/v1/schedule/projects/P-1/jobs",
        body=json.dumps({"snapshot_id": "S-PROD"}).encode(),
        cookie="s1",
    )
    assert status == "202 Accepted"
    assert view["state"] == "QUEUED"
    job_id = view["job_id"]

    status, tick = _call(
        app,
        "POST",
        "/api/v1/schedule/worker/tick",
        body=b"{}",
        headers={"X-Worker-Token": "composition-token"},
    )
    assert status == "200 OK"
    assert tick["outcome"]["succeeded"] == 1

    status, read = _call(
        app,
        "GET",
        f"/api/v1/schedule/projects/P-1/jobs/{job_id}",
        cookie="s1",
    )
    assert status == "200 OK"
    assert read["state"] == "SUCCEEDED"

    status, result = _call(
        app,
        "GET",
        f"/api/v1/schedule/projects/P-1/jobs/{job_id}/result",
        cookie="s1",
    )
    assert status == "200 OK"
    assert result["result"]["payload"]["activity_count"] == 2


def test_production_composition_refuses_process_mode_without_an_explicit_runner():
    from construction_pm.scheduling_job_lifecycle import InMemorySchedulingJobRepository

    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    snapshot_repo, context_repo, registry = _durable_job_fixture(now)
    with pytest.raises(ValueError) as error:
        build_project_lifecycle_wsgi_app(
            lifecycle_api=_lifecycle_api(now),
            snapshot_repository=snapshot_repo,
            calendar_registry_factory=lambda: registry,
            calculation_context_repository=context_repo,
            authorization_policy=default_project_policy(),
            clock=type("Clock", (), {"now": lambda self: now})(),
            scheduling_job_repository=InMemorySchedulingJobRepository(),
            scheduling_execution_mode="process",
        )
    assert str(error.value) == "SCHEDULING_PROCESS_MODE_REQUIRES_RUNNER"
# ---------------------------------------------------------------------------
# SCH-006: the stored population served with the numbers it is compared to


def _post_schedule_query(app, body: bytes):
    status_line: list[str] = []
    result: list[bytes] = []

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        status_line.append(status)

    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/v1/schedule/query",
        "HTTP_COOKIE": "cp_session=s1",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    result.extend(app(environ, start_response))
    return status_line[0], json.loads(b"".join(result))


def _stored_population_fixture(conn, stored_ids, snapshot_ids, now, activities=None):
    """One composed app over an Activity Master holding ``stored_ids``."""
    from construction_pm.activity_master_repository import (
        ActivityMaster,
        SQLiteActivityMasterRepository,
    )
    from construction_pm.scheduling.time_duration import DurationUnit

    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    activities = activities or SQLiteActivityMasterRepository(conn)
    for activity_id in stored_ids:
        activities.save(
            ActivityMaster(
                BackendScope("T-1", "P-1", 9),
                activity_id,
                Decimal("2"),
                DurationUnit.WORKING_DAY,
                date(2026, 9, 21),
                0,
                None,
            )
        )
    source = AuthoritativeScheduleInput(
        snapshot_id="S-STORED",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=tuple(Activity(item, 2) for item in snapshot_ids),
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
        calculation_timestamp=now.isoformat(),
        input_snapshot_id="S-STORED",
        tenant_id="T-1",
        actor_id="authoritative-actor",
    )
    snapshot_repo.save(build_snapshot(source, context, now))
    context_repo.save(build_persisted_context(BackendScope("T-1", "P-1", 9), context))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
        activity_master_repository=activities,
    )
    payload = {
        "contract_version": "schedule-query.v1",
        "query_id": "Q-STORED",
        "scope": {"tenant_id": "T-1", "project_id": "P-1", "project_revision": 9},
        "requested_by": "u1",
        "query_text": "show schedule",
        "kind": "fact",
        "language": "en",
        "constraints": {"snapshot_id": "S-STORED"},
    }
    return _post_schedule_query(app, json.dumps(payload).encode())


def test_served_answer_states_the_stored_population_next_to_the_count_it_counted():
    """Matrix §5's comparison, in one served document.

    Four persisted activities, a snapshot that carried those four, a calculation that
    produced those four and a projection that returned them: the document has to say so
    with four equal numbers and name where the stored one came from. Before SCH-006 the
    persisted number existed only as a list of rows, and the served answer named one
    count with no population attached to it.
    """
    stored_ids = tuple("A-%d" % index for index in range(1, 5))
    status, payload = _stored_population_fixture(
        sqlite3.connect(":memory:"), stored_ids, stored_ids, datetime(2026, 9, 30, tzinfo=timezone.utc)
    )
    document = payload["data"]["schedule_completeness"]

    assert status == "200 OK"
    assert document["counts"]["stored"] == 4
    assert document["counts"]["snapshot"] == 4
    assert document["counts"]["output"] == 4
    assert document["counts"]["returned_facts"] == 4
    assert document["stored_count_source"] == "activity_master_count"
    assert document["equality"] == {
        "stored_equals_snapshot": True,
        "snapshot_equals_output": True,
        "output_equals_facts": True,
    }
    assert document["excluded"] == []
    assert document["unnamed_stored_shortfall"] == 0
    assert document["consistent"] is True
    # The count the rest of the answer is divided by is the same number.
    assert document["activity_count"] == payload["data"]["activity_count"] == 4


def test_served_answer_names_a_stored_table_that_outgrew_the_snapshot():
    """Growth after an immutable snapshot is reported, not hidden and not refused.

    The stored side is a mutable table; the snapshot is not. A read must not fail
    because someone added an activity, and it must not pretend the two populations are
    the same size either.
    """
    status, payload = _stored_population_fixture(
        sqlite3.connect(":memory:"),
        tuple("A-%d" % index for index in range(1, 5)),
        ("A-1", "A-2"),
        datetime(2026, 9, 30, tzinfo=timezone.utc),
    )
    document = payload["data"]["schedule_completeness"]

    assert status == "200 OK"
    assert document["counts"]["stored"] == 4
    assert document["counts"]["snapshot"] == 2
    assert document["equality"]["stored_equals_snapshot"] is False
    assert document["unnamed_stored_shortfall"] == 2
    assert document["consistent"] is False
    # Nothing was lost by the calculation, so the answer itself stays servable.
    assert document["unexplained_activity_ids"] == []
    assert document["counts"]["output"] == 2


def test_served_answer_without_an_activity_master_leaves_the_stored_side_unmeasured():
    """A missing repository is a stated gap, never a zero that makes the chain agree."""
    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-STORED",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A-1", 2),),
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
        calculation_timestamp=now.isoformat(),
        input_snapshot_id="S-STORED",
        tenant_id="T-1",
        actor_id="authoritative-actor",
    )
    snapshot_repo.save(build_snapshot(source, context, now))
    context_repo.save(build_persisted_context(BackendScope("T-1", "P-1", 9), context))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(now),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: now})(),
        # deliberately not passed: no Activity Master in this composition
    )
    payload = json.dumps(
        {
            "contract_version": "schedule-query.v1",
            "query_id": "Q-STORED",
            "scope": {"tenant_id": "T-1", "project_id": "P-1", "project_revision": 9},
            "requested_by": "u1",
            "query_text": "show schedule",
            "kind": "fact",
            "language": "en",
            "constraints": {"snapshot_id": "S-STORED"},
        }
    ).encode()

    status, served = _post_schedule_query(app, payload)
    document = served["data"]["schedule_completeness"]

    assert status == "200 OK"
    assert document["counts"]["stored"] is None
    assert document["stored_count_source"] == "not_supplied"
    assert document["equality"]["stored_equals_snapshot"] is None
    assert document["consistent"] is True
