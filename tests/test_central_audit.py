"""Focused tests for the central, append-only audit register.

The register exists so project, activity and baseline writes leave a durable
central trail. These tests cover the store contract, the best-effort recorder,
the authorization boundary of both read endpoints, and the route-level emission
points that do not need a PostgreSQL instance.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    Permission,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.central_audit import (
    CentralAuditAPI,
    CentralAuditEvent,
    CentralAuditRecorder,
    SQLiteCentralAuditStore,
)
from construction_pm.http.project_lifecycle_routes import (
    ProjectLifecycleHttpRoutes,
    _parse_audit_limit,
)

NOW = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary("p1", tenant_id, "Project One", 2),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id == "missing":
            return None
        return ProjectSummary(project_id, tenant_id, "Project One", 2)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class RecordingRecorder:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def record(self, **event: object) -> None:
        self.events.append(event)


class FakeBaselineCapture:
    def capture(self, scope, **kwargs):
        return {
            "baseline_id": kwargs.get("baseline_id") or "B-1",
            "replayed": False,
        }


class FakeActivityOperation:
    def execute(self, scope, operation, activity_ids, **kwargs):
        return {"operation": operation, "activity_ids": list(activity_ids)}


def _store() -> tuple[sqlite3.Connection, SQLiteCentralAuditStore]:
    connection = sqlite3.connect(":memory:")
    store = SQLiteCentralAuditStore(connection)
    store.initialize()
    return connection, store


def _event(tenant: str = "t1", project: str | None = "p1", action: str = "project.create"):
    return CentralAuditEvent(
        tenant_id=tenant,
        project_id=project,
        actor_user_id="u1",
        action=action,
        entity_kind="project",
        entity_id=project,
        detail={"project_id": project, "name": "Project One"},
    )


def _router(
    *,
    roles: frozenset[str] = frozenset({"planner"}),
    store: SQLiteCentralAuditStore | None = None,
    recorder: object | None = None,
    baseline: object | None = None,
    activity_master: object | None = None,
    activity_operation: object | None = None,
) -> ProjectLifecycleHttpRoutes:
    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(
        Sessions(session), Projects(), default_project_policy()
    )
    return ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        central_audit_api=(
            None
            if store is None
            else CentralAuditAPI(store, default_project_policy())
        ),
        central_audit_recorder=recorder,  # type: ignore[arg-type]
        p6_baseline_capture_api=baseline,  # type: ignore[arg-type]
        p6_activity_master_api=activity_master,  # type: ignore[arg-type]
        p6_activity_operation_api=activity_operation,  # type: ignore[arg-type]
    )


def _call(router, method: str, path: str, payload: dict | None = None):
    body = b"" if payload is None else json.dumps(payload).encode()
    status, _, raw = router.handle(
        method, path, cookies={"cp_session": "s1"}, body=body
    )
    return status, json.loads(raw) if raw else {}


def test_store_returns_newest_first_and_filters_project() -> None:
    _, store = _store()
    store.append(_event(action="first"))
    store.append(
        CentralAuditEvent(
            tenant_id="t1",
            project_id="p2",
            actor_user_id="u1",
            action="other-project",
            entity_kind="project",
        )
    )
    store.append(_event(action="newest"))

    rows = store.list_events("t1", project_id="p1")
    assert [row.action for row in rows] == ["newest", "first"]
    assert store.list_events("t1", limit=1)[0].action == "newest"
    assert store.list_events("t2") == ()


def test_recorder_never_raises_when_the_store_fails() -> None:
    class BrokenStore:
        def append(self, event):
            raise RuntimeError("store down")

    recorder = CentralAuditRecorder(BrokenStore())  # type: ignore[arg-type]
    recorder.record(
        tenant_id="t1",
        project_id="p1",
        actor_user_id="u1",
        action="project.create",
        entity_kind="project",
    )


def test_recorder_ignores_incomplete_events() -> None:
    calls: list[object] = []

    class CountingStore:
        def append(self, event):
            calls.append(event)
            return event

    recorder = CentralAuditRecorder(CountingStore())  # type: ignore[arg-type]
    recorder.record(
        tenant_id="",
        project_id="p1",
        actor_user_id="u1",
        action="project.create",
        entity_kind="project",
    )
    assert calls == []


def test_project_api_enforces_scope_and_permission() -> None:
    _, store = _store()
    policy = default_project_policy()
    api = CentralAuditAPI(store, policy)
    auth = AuthorizationContext(
        tenant_id="t1",
        project_id="p1",
        user_id="u1",
        roles=frozenset({"planner"}),
    )
    assert api.list_project(BackendScope("t1", "p1", 2), auth_context=auth) == ()

    with pytest.raises(AuthorizationError):
        api.list_project(BackendScope("t2", "p1", 2), auth_context=auth)

    viewer = AuthorizationContext(
        tenant_id="t1",
        project_id="p1",
        user_id="u2",
        roles=frozenset({"viewer"}),
    )
    assert policy.is_allowed(viewer, Permission.PROJECT_READ) is True


def test_read_routes_return_project_and_tenant_events() -> None:
    _, store = _store()
    store.append(_event(action="project.create"))
    store.append(
        CentralAuditEvent(
            tenant_id="t1",
            project_id="p2",
            actor_user_id="u1",
            action="activity.create",
            entity_kind="activity",
        )
    )

    router = _router(store=store)
    status, payload = _call(router, "GET", "/api/projects/p1/audit?limit=10")
    assert status == 200
    assert payload["contract_version"] == "cubi-central-audit.v1"
    assert [row["action"] for row in payload["events"]] == ["project.create"]

    owner = _router(roles=frozenset({"global_admin"}), store=store)
    status, payload = _call(owner, "GET", "/api/audit")
    assert status == 200
    assert {row["action"] for row in payload["events"]} == {
        "project.create",
        "activity.create",
    }

    status, payload = _call(router, "GET", "/api/audit")
    assert status == 403
    assert payload["code"] == "AUTHORIZATION_DENIED"


def test_read_routes_answer_404_when_not_composed() -> None:
    router = _router()
    status, payload = _call(router, "GET", "/api/projects/p1/audit")
    assert status == 404
    status, payload = _call(router, "GET", "/api/audit")
    assert status == 404


def test_project_create_and_baseline_capture_emit_central_events() -> None:
    recorder = RecordingRecorder()
    router = _router(
        roles=frozenset({"project_admin"}),
        recorder=recorder,
        baseline=FakeBaselineCapture(),
    )

    status, payload = _call(
        router, "POST", "/api/projects", {"project_id": "p9", "name": "New"}
    )
    assert status == 201, payload
    assert recorder.events[-1]["action"] == "project.create"
    assert recorder.events[-1]["detail"] == {
        "project_id": "p9",
        "name": "New",
    }

    status, payload = _call(
        router,
        "POST",
        "/api/projects/p1/p6/baselines/capture",
        {"baseline_id": "B-9", "name": "Baseline 9"},
    )
    assert status == 201, payload
    last = recorder.events[-1]
    assert last["action"] == "baseline.capture"
    assert last["detail"]["project_id"] == "p1"
    assert last["detail"]["baseline_id"] == "B-9"


def test_activity_delete_emits_a_central_event() -> None:
    recorder = RecordingRecorder()
    router = _router(
        recorder=recorder,
        activity_master=object(),
        activity_operation=FakeActivityOperation(),
    )

    status, payload = _call(router, "DELETE", "/api/projects/p1/p6/activities/A-9")
    assert status == 200, payload
    last = recorder.events[-1]
    assert last["action"] == "activity.delete"
    assert last["entity_kind"] == "activity"
    assert last["entity_id"] == "A-9"
    assert last["detail"] == {
        "project_id": "p1",
        "activity_id": "A-9",
        "operation": "delete",
    }


def test_limit_is_clamped() -> None:
    assert _parse_audit_limit(None) == 50
    assert _parse_audit_limit("") == 50
    assert _parse_audit_limit("abc") == 50
    assert _parse_audit_limit("0") == 1
    assert _parse_audit_limit("5000") == 500
    assert _parse_audit_limit("12") == 12
