"""Live PostgreSQL acceptance for the production project-exchange surface.

``GET/POST /api/projects/{id}/exchange/*`` backs the Exchange window: the
dataset catalogue, CSV/xlsx export, import preview/apply and the import run
history. Before this module existed the Exchange API was never passed to
``build_project_lifecycle_wsgi_app``, so the deployed app answered
``ROUTE_NOT_FOUND`` for every exchange route even though the handler,
repositories and migration existed. These tests drive the real WSGI application
exported by ``api/index.py`` against a throw-away PostgreSQL schema and prove
the export/import register reads and writes durable rows.

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_production_exchange_postgres_live.py
"""

from __future__ import annotations

import io
import json
import os
import uuid
from pathlib import Path
from urllib.parse import unquote

import pytest

from construction_pm.deployment.production_runtime import (
    ProductionRuntime,
    ProductionSettings,
)
from construction_pm.identity_session import (
    IdentityUser,
    PostgresIdentityStore,
    hash_password,
)

if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.getenv("P6_TEST_POSTGRES_DSN")

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

ORIGIN = "https://cubi.example.test"
SECRET = "exchange-session-secret-0123456789abcdef"
ADMIN_PASSWORD = "admin horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"


def _call(runtime, method, path, *, body=None, cookie="", csrf=""):
    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    path_only, _, query_string = path.partition("?")
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path_only
    environ["QUERY_STRING"] = query_string
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    environ["HTTP_X_FORWARDED_PROTO"] = "https"
    environ["HTTP_X_FORWARDED_FOR"] = "203.0.113.12"
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(raw))
    environ["wsgi.input"] = io.BytesIO(raw)
    if body is not None:
        environ["CONTENT_TYPE"] = "application/json"
    environ["HTTP_COOKIE"] = cookie
    if csrf:
        environ["HTTP_X_CSRF_TOKEN"] = csrf
    captured: dict[str, object] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = response_headers

    payload = b"".join(runtime(environ, start_response))
    return int(str(captured["status"]).split()[0]), captured["headers"], payload


@pytest.fixture(scope="module")
def runtime():
    import psycopg

    schema = f"cubi_exchange_{uuid.uuid4().hex[:10]}"
    setup = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    setup.execute(f'CREATE SCHEMA "{schema}"')
    setup.close()

    instance = ProductionRuntime(
        ProductionSettings(
            database_url=os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
            session_secret=SECRET,
            public_origin=ORIGIN,
            secure_cookies=True,
            static_root=WEB_ROOT,
            max_pool_size=2,
            schema=schema,
        )
    )
    instance._initialize()

    suffix = uuid.uuid4().hex[:8]
    tenant = f"tenant-{suffix}"
    project = f"project-{suffix}"
    admin = IdentityUser(
        user_id=f"user-admin-{suffix}",
        tenant_id=tenant,
        email=f"admin-{suffix}@example.test",
        display_name="Admin",
        roles=frozenset({"project_admin", "enterprise_admin"}),
        password_hash=hash_password(ADMIN_PASSWORD),
    )
    connection = instance.pool.acquire()
    try:
        PostgresIdentityStore(connection).upsert_user(admin)
        connection.execute(
            "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) "
            "VALUES (%s, %s, %s)",
            (tenant, project, "Exchange Project"),
        )
        connection.execute(
            "INSERT INTO project_lifecycle_memberships (tenant_id, project_id, user_id) "
            "VALUES (%s, %s, %s)",
            (tenant, project, admin.user_id),
        )
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)

    instance.test_ids = {  # type: ignore[attr-defined]
        "schema": schema,
        "tenant": tenant,
        "project": project,
        "admin": admin,
    }
    yield instance
    instance.close()
    teardown = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        teardown.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        teardown.close()


def _login(runtime):
    admin = runtime.test_ids["admin"]
    status, headers, body = _call(
        runtime,
        "POST",
        "/api/session",
        body={"email": admin.email, "password": ADMIN_PASSWORD},
    )
    assert status == 200, body
    cookies = [value for key, value in headers if key.lower() == "set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf_cookie = next(value for value in cookies if value.startswith("cubi_csrf="))
    csrf = unquote(csrf_cookie.split(";", 1)[0].split("=", 1)[1])
    return session.split(";", 1)[0], csrf


def test_exchange_routes_are_mounted(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime)
    base = f"/api/projects/{project}/exchange"

    status, _, body = _call(runtime, "GET", f"{base}/datasets", cookie=cookie, csrf=csrf)
    assert status == 200, body
    catalogue = json.loads(body)
    assert catalogue["contract_version"] == "p6-exchange-api.v1"
    datasets = {item["dataset"] for item in catalogue["datasets"]}
    assert {"activities", "resources", "wbs"} <= datasets

    status, _, body = _call(runtime, "GET", f"{base}/imports", cookie=cookie, csrf=csrf)
    assert status == 200, body
    assert json.loads(body)["runs"] == []


def test_export_and_import_round_trip(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime)
    base = f"/api/projects/{project}/exchange"

    # CSV export returns the documented JSON envelope with CSV content.
    status, _, body = _call(
        runtime,
        "GET",
        f"{base}/export?dataset=activities&format=csv",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    exported = json.loads(body)
    assert exported["format"] == "csv"
    assert exported["content_type"].startswith("text/csv")
    # An empty project still exports the header row, never a fabricated row.
    assert exported["row_count"] == 0
    content = exported["content"]
    assert content.strip()

    # XLSX export is a binary spreadsheet, not a JSON error envelope.
    status, headers, body = _call(
        runtime,
        "GET",
        f"{base}/export?dataset=activities&format=xlsx",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assert body[:2] == b"PK"  # zip/OOXML magic

    # The exported CSV previews as a valid import against the same register.
    status, _, body = _call(
        runtime,
        "POST",
        f"{base}/import/preview",
        body={"dataset": "activities", "content": content, "format": "csv"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    preview = json.loads(body)
    assert preview["valid"] is True
    assert preview["row_count"] == 0

    # The preview run is now part of the durable import history.
    status, _, body = _call(runtime, "GET", f"{base}/imports", cookie=cookie, csrf=csrf)
    assert status == 200, body
    runs = json.loads(body)["runs"]
    assert len(runs) == 1
    assert runs[0]["dataset"] == "activities"
    assert runs[0]["mode"] == "preview"
