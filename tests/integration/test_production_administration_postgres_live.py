"""Live PostgreSQL acceptance for the project Administration surface.

Covers the endpoints the Administration window loads on open:
``permission-matrix``, ``preferences`` (read/update), ``dictionaries`` and
``history``. It also reproduces the production 503 that broke the window: a
warm instance's pooled connection is closed by the peer while idle, and the
next request — the window's first read — used to answer the boundary's generic
``503``. The pool now proves an idle connection is alive before reuse, so the
request recovers instead.

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_production_administration_postgres_live.py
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
SECRET = "administration-session-secret-0123456789"
ADMIN_PASSWORD = "admin horse battery staple"
VIEWER_PASSWORD = "viewer horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"


def _call(runtime, method, path, *, body=None, cookie="", csrf="", headers=None):
    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    environ["HTTP_X_FORWARDED_PROTO"] = "https"
    environ["HTTP_X_FORWARDED_FOR"] = "203.0.113.13"
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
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


def _login(runtime, user, password):
    status, headers, body = _call(
        runtime, "POST", "/api/session", body={"email": user.email, "password": password}
    )
    assert status == 200, body
    cookies = [value for key, value in headers if key.lower() == "set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf_cookie = next(value for value in cookies if value.startswith("cubi_csrf="))
    csrf = unquote(csrf_cookie.split(";", 1)[0].split("=", 1)[1])
    return session.split(";", 1)[0], csrf


@pytest.fixture(scope="module")
def runtime():
    import psycopg

    schema = f"cubi_admin_{uuid.uuid4().hex[:10]}"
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
            scheduling_worker_token="administration-worker-token-0123456789",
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
    viewer = IdentityUser(
        user_id=f"user-viewer-{suffix}",
        tenant_id=tenant,
        email=f"viewer-{suffix}@example.test",
        display_name="Viewer",
        roles=frozenset({"viewer", "enterprise_viewer"}),
        password_hash=hash_password(VIEWER_PASSWORD),
    )
    connection = instance.pool.acquire()
    try:
        store = PostgresIdentityStore(connection)
        for user in (admin, viewer):
            store.upsert_user(user)
        connection.execute(
            "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) "
            "VALUES (%s, %s, %s)",
            (tenant, project, "Administration Project"),
        )
        for user in (admin, viewer):
            connection.execute(
                "INSERT INTO project_lifecycle_memberships "
                "(tenant_id, project_id, user_id) VALUES (%s, %s, %s)",
                (tenant, project, user.user_id),
            )
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)

    instance.test_ids = {  # type: ignore[attr-defined]
        "schema": schema,
        "tenant": tenant,
        "project": project,
        "admin": admin,
        "viewer": viewer,
    }
    yield instance
    instance.close()
    teardown = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        teardown.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        teardown.close()


def test_administration_surface_round_trips(runtime):
    project = runtime.test_ids["project"]
    admin = runtime.test_ids["admin"]
    cookie, csrf = _login(runtime, admin, ADMIN_PASSWORD)
    base = f"/api/projects/{project}/administration"

    status, _, body = _call(
        runtime, "GET", f"{base}/permission-matrix", cookie=cookie, csrf=csrf
    )
    assert status == 200, body

    status, _, body = _call(
        runtime, "GET", f"{base}/preferences", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    preferences = json.loads(body)
    assert preferences["revision"] == 0
    assert preferences["currency"] == "USD"

    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/preferences",
        body={
            "expected_revision": 0,
            "currency": "IRR",
            "unit_of_measure": "day",
            "date_display": "jalali",
            "decimal_places": 0,
            "fiscal_year_start_month": 4,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    updated = json.loads(body)
    assert updated["revision"] == 1
    assert updated["currency"] == "IRR"
    assert updated["date_display"] == "jalali"

    status, _, body = _call(
        runtime, "GET", f"{base}/preferences", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    assert json.loads(body)["revision"] == 1

    status, _, body = _call(
        runtime,
        "POST",
        f"{base}/dictionaries",
        body={
            "dictionary_code": "risk_category",
            "entry_id": "TECH",
            "label": "Technical",
            "sequence": 1,
            "is_active": True,
        },
        headers={"Idempotency-Key": "admin-live-risk-tech"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body

    status, _, body = _call(
        runtime, "GET", f"{base}/dictionaries?dictionary_code=risk_category", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    entries = json.loads(body)["entries"]
    assert [entry["entry_id"] for entry in entries] == ["TECH"]

    status, _, body = _call(runtime, "GET", f"{base}/history", cookie=cookie, csrf=csrf)
    assert status == 200, body
    actions = [event["action"] for event in json.loads(body)["events"]]
    assert "updated" in actions
    assert "created" in actions


def test_viewer_cannot_write_preferences(runtime):
    project = runtime.test_ids["project"]
    viewer = runtime.test_ids["viewer"]
    cookie, csrf = _login(runtime, viewer, VIEWER_PASSWORD)
    status, _, body = _call(
        runtime,
        "PUT",
        f"/api/projects/{project}/administration/preferences",
        body={
            "expected_revision": 1,
            "currency": "EUR",
            "unit_of_measure": "day",
            "date_display": "gregorian",
            "decimal_places": 2,
            "fiscal_year_start_month": 1,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 403, body
    assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED"


def test_dead_pooled_connection_does_not_fail_the_next_window_read(runtime):
    """The reproduced production 503: a peer-closed idle pooled connection.

    A warm instance keeps one idle connection. Supabase (or a network drop)
    closes it while the instance is frozen. The window's first read used to hit
    that socket, raise ``OperationalError`` on its first statement and answer
    ``503``. The pool now probes the idle socket, replaces it and the request
    succeeds.
    """

    import psycopg

    project = runtime.test_ids["project"]
    admin = runtime.test_ids["admin"]
    cookie, csrf = _login(runtime, admin, ADMIN_PASSWORD)

    # Make sure the pool holds live idle connections, then close them from the
    # server side exactly as an idle reaper would.
    connection = runtime.pool.acquire()
    runtime.pool.release(connection, healthy=True)
    dead_pids = [idle.info.backend_pid for idle in runtime.pool._idle]
    assert dead_pids

    killer = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        terminated = killer.execute(
            "SELECT count(*) FROM unnest(%s::int[]) AS pid "
            "WHERE pg_terminate_backend(pid)",
            (dead_pids,),
        ).fetchone()
    finally:
        killer.close()
    assert terminated[0] == len(dead_pids)

    status, _, body = _call(
        runtime,
        "GET",
        f"/api/projects/{project}/administration/preferences",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assert json.loads(body)["contract_version"] == "p6-administration-api.v1"
    # The dead sockets were replaced, not handed back to the next request.
    live_pids = [idle.info.backend_pid for idle in runtime.pool._idle]
    assert live_pids and not set(live_pids) & set(dead_pids)
