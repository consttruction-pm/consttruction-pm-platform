"""Live PostgreSQL acceptance for the production activity presentation seed.

A project created through the production lifecycle had no ``p6_field_registry``
rows and no default layout, so ``GET .../p6/fields/p6-field-registry.v1``
returned ``fields: []`` and the Activity Grid rendered no cells (its CSV export
was a set of blank lines). These tests drive the real WSGI application against a
throw-away PostgreSQL schema and prove the canonical catalogue and default
layout are materialised on first read and that the workspace read projects real
columns.

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_production_field_registry_seed_postgres_live.py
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
SECRET = "field-seed-session-secret-0123456789a"
ADMIN_PASSWORD = "admin horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"

GRID_FIELD_IDS = {
    "activity.id",
    "activity.name",
    "activity.early_start",
    "activity.early_finish",
    "activity.total_float",
}


def _call(runtime, method, path, *, body=None, cookie="", csrf="", headers=None):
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
    environ["HTTP_X_FORWARDED_FOR"] = "203.0.113.13"
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(raw))
    environ["wsgi.input"] = io.BytesIO(raw)
    if body is not None:
        environ["CONTENT_TYPE"] = "application/json"
    environ["HTTP_COOKIE"] = cookie
    if csrf:
        environ["HTTP_X_CSRF_TOKEN"] = csrf
    for name, value in (headers or {}).items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = response_headers

    payload = b"".join(runtime(environ, start_response))
    return int(str(captured["status"]).split()[0]), captured["headers"], payload


@pytest.fixture(scope="module")
def runtime():
    import psycopg

    schema = f"cubi_fieldseed_{uuid.uuid4().hex[:10]}"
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
            (tenant, project, "Field Seed Project"),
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


def test_field_registry_is_seeded_on_first_read(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime)

    status, _, body = _call(
        runtime,
        "GET",
        f"/api/projects/{project}/p6/fields/p6-field-registry.v1",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    listing = json.loads(body)
    field_ids = {item["field_id"] for item in listing["fields"]}
    assert GRID_FIELD_IDS <= field_ids, field_ids


def test_workspace_read_projects_real_columns_after_seed(runtime):
    project = runtime.test_ids["project"]
    tenant = runtime.test_ids["tenant"]
    cookie, csrf = _login(runtime)

    status, _, body = _call(
        runtime,
        "GET",
        "/api/v2/workspace/control-room/read",
        cookie=cookie,
        csrf=csrf,
        headers={
            "X-Tenant-Id": tenant,
            "X-Project-Id": project,
            "X-Project-Revision": "0",
        },
    )
    assert status == 200, body
    payload = json.loads(body)
    columns = payload.get("columns") or (payload.get("workspace") or {}).get("columns")
    assert columns, payload
    column_ids = {column.get("id") for column in columns}
    assert "activity.id" in column_ids
    # The grid must render cells, not an empty table.
    assert len(column_ids) >= len(GRID_FIELD_IDS)
