"""Live PostgreSQL acceptance for the production P6 mutation routes.

Covers the surfaces that returned ``404 ROUTE_NOT_FOUND`` on Preview:

* ``GET/POST /p6/activity-period-actuals`` — the API was built but never passed
  to the production composition.
* ``DELETE /p6/activities/{id}`` — delegates to the audited, revision-checked
  activity-operation delete instead of a silent route miss.
* ``PATCH /p6/resource-assignments/{id}`` — resolves the append-only assignment
  contract (idempotent ack, IMMUTABLE conflict, domain not-found) instead of a
  silent route miss.

These drive the real WSGI application against a throw-away PostgreSQL schema.

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_production_p6_mutation_routes_postgres_live.py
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
SECRET = "p6-mutation-session-secret-0123456789"
ADMIN_PASSWORD = "admin horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"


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
    environ["HTTP_X_FORWARDED_FOR"] = "203.0.113.14"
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

    schema = f"cubi_p6mut_{uuid.uuid4().hex[:10]}"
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
            (tenant, project, "P6 Mutation Project"),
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


def test_activity_period_actuals_are_mounted(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime)

    status, _, body = _call(
        runtime,
        "GET",
        f"/api/projects/{project}/p6/activity-period-actuals",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    listing = json.loads(body)
    assert listing["activity_period_actuals"] == []


def test_delete_activity_reaches_the_operation_engine(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime)

    # A missing id must resolve to the domain not-found, proving the REST DELETE
    # reached the activity-operation delete rather than falling through to a
    # route-not-found.
    status, _, body = _call(
        runtime,
        "DELETE",
        f"/api/projects/{project}/p6/activities/MISSING-ACTIVITY",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 404, body
    assert json.loads(body)["code"] == "P6_ACTIVITY_NOT_FOUND"


def test_patch_assignment_resolves_the_append_only_contract(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime)

    status, _, body = _call(
        runtime,
        "PATCH",
        f"/api/projects/{project}/p6/resource-assignments/MISSING-ASSIGNMENT",
        body={"units": "8"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 404, body
    assert json.loads(body)["code"] == "P6_RESOURCE_ASSIGNMENT_NOT_FOUND"
