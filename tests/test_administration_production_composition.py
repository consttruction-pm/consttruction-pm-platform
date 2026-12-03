"""The Administration surface must be reachable through the composed app.

The preview runtime has always passed ``administration_api`` into the router;
the production composition did not, so every ``/administration`` request on a
deployment answered ``ROUTE_NOT_FOUND``. These tests compose the same WSGI app
the production seam builds (with a SQLite store in place of PostgreSQL) and
prove the reads answer 200 instead of falling through to the 404 tail.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from io import BytesIO

from construction_pm.administration_api import AdministrationAPI
from construction_pm.administration_application import AdministrationApplicationService
from construction_pm.administration_persistence import SQLiteAdministrationStore
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)

TENANT = "T-1"
PROJECT = "P-1"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
BASE = f"/api/projects/{PROJECT}/administration"


class _Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class _Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary(PROJECT, tenant_id, "Project One", 9),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Project One", 9)

    def create_for_user(self, tenant_id, user_id, project_id, name, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


def _app(connection: sqlite3.Connection, *, with_administration: bool):
    store = SQLiteAdministrationStore(connection)
    store.initialize()
    session = AuthenticatedSession(
        "s1", "u1", TENANT, frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    lifecycle_api = ProjectLifecycleAPI(
        ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
    )
    kwargs = {}
    if with_administration:
        kwargs["administration_api"] = AdministrationAPI(
            AdministrationApplicationService(
                store, default_project_policy(), SQLiteTransactionManager(connection)
            )
        )
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle_api,
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(connection),
        calendar_registry_factory=lambda: _EmptyRegistry(),
        calculation_context_repository=SQLiteCalculationContextRepository(connection),
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        **kwargs,
    )


class _EmptyRegistry:
    def resolve(self, reference):
        raise KeyError(reference)


def _get(app, path: str) -> tuple[int, dict]:
    captured: dict[str, object] = {}

    def start_response(status, headers) -> None:
        captured["status"] = status

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(b""),
        "HTTP_COOKIE": "cp_session=s1",
    }
    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks or b"{}")


def _connection(tmp_path) -> sqlite3.Connection:
    connection = sqlite3.connect(tmp_path / "admin.sqlite3")
    return connection


def test_administration_reads_answer_200_through_composed_app(tmp_path) -> None:
    app = _app(_connection(tmp_path), with_administration=True)

    status, matrix = _get(app, f"{BASE}/permission-matrix")
    assert status == 200
    assert matrix["contract_version"] == "p6-administration-api.v1"
    assert {role["role"] for role in matrix["roles"]} >= {"project_admin", "viewer"}

    status, preferences = _get(app, f"{BASE}/preferences")
    assert status == 200, preferences
    assert preferences["revision"] == 0

    status, dictionary = _get(app, f"{BASE}/dictionaries")
    assert status == 200, dictionary
    assert dictionary["entries"] == []

    status, history = _get(app, f"{BASE}/history")
    assert status == 200, history
    assert history["events"] == []


def test_administration_reads_are_route_not_found_without_the_api(tmp_path) -> None:
    app = _app(_connection(tmp_path), with_administration=False)

    status, body = _get(app, f"{BASE}/permission-matrix")

    assert status == 404
    assert body["code"] == "ROUTE_NOT_FOUND"
