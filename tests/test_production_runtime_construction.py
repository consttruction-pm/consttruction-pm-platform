"""Composing the canonical runtime must never need a database connection.

The Vercel entrypoint builds the WSGI application once per warm instance, outside
any request, through ``get_runtime()``. Every repository in that composition is
handed the ``RequestConnection`` proxy, whose statements only reach a real socket
after ``ProductionRuntime._request`` has bound a pooled connection to it. So a
store that runs its DDL during ``_build()`` raises
``RuntimeError('REQUEST_CONNECTION_MISSING')`` while the app is still being built,
and the deployment then answers *every* route with the failure this repo shipped
on 2026-12-07: ``cubi: runtime configuration failed (RuntimeError)`` in the
function log, ``{"code": "CONFIGURATION_REQUIRED"}`` for ``/api/*`` and an HTML
stub for the shells, while ``/api/health/live`` kept returning 200. CB-15 did
exactly that by calling ``PostgresReportOrganizationStore.initialize()`` inside
``_build()``; the tables belong to migration step 43 instead.

No test built the canonical runtime without a database before this file, which is
why CI stayed green: Preview deployments of ``main`` serve fixtures and never
reach ``get_runtime()``. These gates compose the runtime with no connection bound,
with a recording connection bound, and through the environment path a deployment
uses. None of them opens a socket.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from construction_pm.deployment import production_runtime as runtime_module
from construction_pm.deployment.production_runtime import (
    ProductionRuntime,
    ProductionSettings,
    RequestConnection,
)

ORIGIN = "https://cubi.example.test"
SECRET = "construction-gate-session-secret-0123456789"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"
# Port 1 is never a PostgreSQL listener: if composition ever dials it, the test
# fails on the connection error instead of silently passing on a real database.
DEAD_DSN = "postgresql://gate:gate@127.0.0.1:1/cubi_construction_gate"


class _RecordingConnection:
    """Records every statement composition tries to run."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str, params: tuple[object, ...] = ()):
        self.statements.append(sql)
        raise AssertionError(
            "runtime composition must not execute SQL: it runs outside a request"
        )

    def __getattr__(self, name: str):  # pragma: no cover - defensive
        raise AssertionError(f"runtime composition touched connection.{name}")


def _settings(**overrides: object) -> ProductionSettings:
    payload: dict[str, object] = {
        "database_url": DEAD_DSN,
        "session_secret": SECRET,
        "public_origin": ORIGIN,
        "secure_cookies": True,
        "static_root": WEB_ROOT,
        "max_pool_size": 2,
        "schema": "",
    }
    payload.update(overrides)
    return ProductionSettings(**payload)  # type: ignore[arg-type]


def test_composition_needs_no_bound_request_connection() -> None:
    # ``get_runtime()`` runs in exactly this state: the ContextVar is empty, so
    # the proxy raises for any statement. Building the app must still succeed.
    assert RequestConnection._current.get(None) is None

    runtime = ProductionRuntime(_settings())

    assert runtime.web_app is not None
    assert runtime.api_app is not None
    # Nothing connected either; the pool only dials on the first request.
    assert runtime.pool._created == 0


def test_composition_executes_no_statement_even_with_a_connection_bound() -> None:
    # The gate that catches the whole defect class, not only the missing-proxy
    # symptom: any store that initializes itself inside ``_build()`` is recorded
    # here even when a request connection happens to exist.
    recording = _RecordingConnection()
    token = RequestConnection._current.set(recording)
    try:
        ProductionRuntime(_settings())
    finally:
        RequestConnection._current.reset(token)

    assert recording.statements == []


def test_the_environment_path_a_deployment_uses_composes(monkeypatch) -> None:
    # ``api/index.py`` and ``api/shell.py`` call ``get_runtime()`` with the
    # process environment, so this is the deployed code path, reproduced without
    # a database.
    environment = {
        "CONSTRUCTION_PM_DATABASE_URL": DEAD_DSN,
        "CONSTRUCTION_PM_SESSION_SECRET": SECRET,
        "CONSTRUCTION_PM_PUBLIC_ORIGIN": ORIGIN,
        "CUBI_WEB_ROOT": str(WEB_ROOT),
    }
    monkeypatch.setattr(runtime_module, "_RUNTIME", None)

    runtime = runtime_module.get_runtime(environment)

    assert isinstance(runtime, ProductionRuntime)
    assert runtime.settings.database_url == DEAD_DSN
    assert runtime.pool._created == 0


def test_a_missing_database_url_still_reports_the_configuration_code() -> None:
    # The 503 must stay a readable configuration code, never an opaque import or
    # composition error: that distinction is what told the incident apart.
    from construction_pm.deployment.production_runtime import (
        ProductionConfigurationError,
    )

    with pytest.raises(ProductionConfigurationError) as raised:
        ProductionSettings.from_environment(
            {
                "CONSTRUCTION_PM_SESSION_SECRET": SECRET,
                "CONSTRUCTION_PM_PUBLIC_ORIGIN": ORIGIN,
            }
        )

    assert str(raised.value) == "CONSTRUCTION_PM_DATABASE_URL_INVALID"
