"""Live PostgreSQL acceptance for the central audit register.

Drives the real production WSGI runtime against a throw-away schema:

* migration step 30 creates ``cubi_audit_event``;
* a project create and an activity create each leave a central event with the
  project/activity identifiers in ``detail``;
* ``GET /api/projects/{id}/audit`` returns the project trail and
  ``GET /api/audit`` returns the tenant trail to the platform owner;
* the table rejects UPDATE/DELETE (append-only).

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_production_central_audit_postgres_live.py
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
SECRET = "central-audit-session-secret-0123456789"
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

    schema = f"cubi_audit_{uuid.uuid4().hex[:10]}"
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
    admin = IdentityUser(
        user_id=f"user-admin-{suffix}",
        tenant_id=f"tenant-{suffix}",
        email=f"admin-{suffix}@example.test",
        display_name="Admin",
        roles=frozenset({"global_admin"}),
        password_hash=hash_password(ADMIN_PASSWORD),
    )
    connection = instance.pool.acquire()
    try:
        PostgresIdentityStore(connection).upsert_user(admin)
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)

    instance.test_admin = admin  # type: ignore[attr-defined]
    instance.test_project = f"project-{suffix}"  # type: ignore[attr-defined]
    instance.test_schema = schema  # type: ignore[attr-defined]
    yield instance
    instance.close()
    teardown = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        teardown.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        teardown.close()


def _login(runtime):
    admin = runtime.test_admin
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


def test_project_and_activity_writes_leave_a_central_trail(runtime):
    project = runtime.test_project
    cookie, csrf = _login(runtime)

    status, _, body = _call(
        runtime,
        "POST",
        "/api/projects",
        body={"project_id": project, "name": "Central Audit Project"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 201, body

    activity_id = f"ACT-{uuid.uuid4().hex[:6]}"
    status, _, body = _call(
        runtime,
        "POST",
        f"/api/projects/{project}/p6/activities",
        body={
            "activity_id": activity_id,
            "name": "Audited activity",
            "duration_value": 5,
            "duration_unit": "working-day",
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 201, body

    status, _, body = _call(
        runtime,
        "GET",
        f"/api/projects/{project}/audit?limit=20",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    listing = json.loads(body)
    assert listing["contract_version"] == "cubi-central-audit.v1"
    actions = [event["action"] for event in listing["events"]]
    assert "project.create" in actions
    assert "activity.create" in actions

    project_event = next(
        event for event in listing["events"] if event["action"] == "project.create"
    )
    assert project_event["detail"]["project_id"] == project
    activity_event = next(
        event for event in listing["events"] if event["action"] == "activity.create"
    )
    assert activity_event["detail"]["project_id"] == project
    assert activity_event["detail"]["activity_id"] == activity_id

    status, _, body = _call(runtime, "GET", "/api/audit", cookie=cookie, csrf=csrf)
    assert status == 200, body
    tenant_actions = {event["action"] for event in json.loads(body)["events"]}
    assert {"project.create", "activity.create"} <= tenant_actions


def test_central_audit_table_is_append_only(runtime):
    import psycopg

    connection = runtime.pool.acquire()
    try:
        with pytest.raises(psycopg.errors.RaiseException):
            connection.execute(
                "UPDATE cubi_audit_event SET action='tampered' WHERE audit_id > 0"
            )
        connection.rollback()
    finally:
        runtime.pool.release(connection, healthy=True)
