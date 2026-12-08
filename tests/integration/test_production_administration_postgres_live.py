"""Live PostgreSQL acceptance for the project Administration surface.

Covers the endpoints the Administration window loads on open:
``permission-matrix``, ``preferences`` (read/update), ``dictionaries`` and
``history``, plus the Security Profiles half of the window: ``privileges`` and
``security-profiles`` for both scopes, their create/rename/delete write path, the
``users/<id>/profiles`` assignment and ``security/effective``. It also reproduces the production 503 that broke the window: a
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
OWNER_PASSWORD = "owner horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"


def _call(runtime, method, path, *, body=None, cookie="", csrf="", headers=None):
    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    # A query belongs in QUERY_STRING; leaving it inside PATH_INFO makes the
    # router match "/preferences?x" as the bare route and silently answer with
    # the default scope, so a scope-filtered read would look green while it
    # returned the wrong list.
    route, marker, query = path.partition("?")
    environ["PATH_INFO"] = route
    environ["QUERY_STRING"] = query if marker else ""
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
    owner = IdentityUser(
        user_id=f"user-owner-{suffix}",
        tenant_id=tenant,
        email=f"owner-{suffix}@example.test",
        display_name="Owner",
        roles=frozenset({"global_admin", "project_admin"}),
        password_hash=hash_password(OWNER_PASSWORD),
    )
    # A coarse-role administrator with no global_admin: the legacy role bridge
    # is what lets it edit the matrix until a profile is actually assigned.
    elevated = IdentityUser(
        user_id=f"user-elevated-{suffix}",
        tenant_id=tenant,
        email=f"elevated-{suffix}@example.test",
        display_name="Legacy Admin",
        roles=frozenset({"project_admin"}),
        password_hash=hash_password(ADMIN_PASSWORD),
    )
    connection = instance.pool.acquire()
    try:
        store = PostgresIdentityStore(connection)
        for user in (admin, viewer, owner, elevated):
            store.upsert_user(user)
        connection.execute(
            "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) "
            "VALUES (%s, %s, %s)",
            (tenant, project, "Administration Project"),
        )
        for user in (admin, viewer, owner, elevated):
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
        "owner": owner,
        "elevated": elevated,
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


def test_privilege_catalogue_is_served_on_postgres(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime, runtime.test_ids["owner"], OWNER_PASSWORD)
    base = f"/api/projects/{project}/administration"

    for scope, expected in (("global", 55), ("project", 44)):
        status, _, body = _call(
            runtime, "GET", f"{base}/privileges?scope={scope}", cookie=cookie, csrf=csrf
        )
        assert status == 200, body
        data = json.loads(body)
        assert data["scope"] == scope
        assert len(data["privileges"]) == expected
        assert all(item["scope"] == scope for item in data["privileges"]), scope
        assert data["contract_version"] == "p6-administration-api.v1"
        assert data["groups"] and all(isinstance(g, str) and g for g in data["groups"])
        assert {p["group"] for p in data["privileges"]} == set(data["groups"])
        assert data["can_edit_security_profiles"] is True

    status, _, body = _call(
        runtime, "GET", f"{base}/privileges?scope=nonsense", cookie=cookie, csrf=csrf
    )
    assert status == 400, body
    assert json.loads(body)["code"] == "INVALID_PRIVILEGE_SCOPE"


def test_security_profiles_matrix_reads_both_scopes_on_postgres(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime, runtime.test_ids["owner"], OWNER_PASSWORD)
    base = f"/api/projects/{project}/administration"

    for scope, expected in (("global", 55), ("project", 44)):
        status, _, body = _call(
            runtime, "GET", f"{base}/privileges?scope={scope}", cookie=cookie, csrf=csrf
        )
        assert status == 200, body
        catalogue = json.loads(body)

        status, _, body = _call(
            runtime,
            "GET",
            f"{base}/security-profiles?scope={scope}",
            cookie=cookie,
            csrf=csrf,
        )
        assert status == 200, body
        data = json.loads(body)
        assert {"contract_version", "scope", "profiles", "privileges", "groups",
                "can_edit_security_profiles", "can_edit_users", "assigned_profile_ids",
                "effective_privileges"} <= set(data), sorted(data)
        assert data["scope"] == scope
        assert len(data["privileges"]) == expected
        assert len(data["effective_privileges"]) == expected  # owner invariant
        # One source for the section ordering, so the two panes cannot disagree.
        assert data["groups"] == catalogue["groups"]
        by_name = {p["name"]: p for p in data["profiles"]}
        superuser = "Admin Superuser" if scope == "global" else "Project Superuser"
        assert by_name[superuser]["is_builtin"] is True
        assert by_name[superuser]["editable"] is False
        assert data["can_edit_security_profiles"] is True
        assert data["assigned_profile_ids"] == []

    status, _, body = _call(
        runtime, "GET", f"{base}/security/effective", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    view = json.loads(body)
    assert view["protected"] is True
    assert len(view["effective_privileges"]["global"]) == 55


def test_security_profiles_writes_round_trip_on_postgres(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime, runtime.test_ids["owner"], OWNER_PASSWORD)
    base = f"/api/projects/{project}/administration"

    status, _, body = _call(
        runtime,
        "POST",
        f"{base}/security-profiles",
        body={
            "scope": "global",
            "name": "Secure Codes",
            "privileges": ["global.add_delete_secure_codes"],
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    profile = json.loads(body)["profile"]
    assert profile["privileges"] == [
        "global.add_delete_secure_codes",
        "global.assign_secure_codes",
        "global.edit_secure_codes",
        "global.view_secure_codes",
    ]
    assert profile["revision"] == 1
    assert profile["editable"] is True
    profile_id = profile["profile_id"]

    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/security-profiles/{profile_id}",
        body={"expected_revision": 1, "name": "Renamed"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assert json.loads(body)["profile"]["revision"] == 2

    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/security-profiles/{profile_id}",
        body={"expected_revision": 1, "name": "Stale"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 409, body
    assert json.loads(body)["code"] == "REVISION_CONFLICT"

    # The listed view reflects the saved row, so the dialog shows what persisted.
    status, _, body = _call(
        runtime,
        "GET",
        f"{base}/security-profiles?scope=global",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    names = [p["name"] for p in json.loads(body)["profiles"]]
    assert "Renamed" in names

    # p. 61: the shipped superuser profile cannot be deleted.
    builtins = {
        p["name"]: p for p in json.loads(body)["profiles"]
    }
    status, _, body = _call(
        runtime,
        "DELETE",
        f"{base}/security-profiles/{builtins['Admin Superuser']['profile_id']}",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 409, body
    assert json.loads(body)["code"] == "PROFILE_IS_BUILTIN"

    status, _, body = _call(
        runtime,
        "POST",
        f"{base}/security-profiles",
        body={
            "scope": "project",
            "name": "Templates Only",
            "privileges": ["project.add_edit_delete_template_documents"],
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 400, body
    refused = json.loads(body)
    assert refused["code"] == "PRIVILEGE_PREREQUISITE_MISSING"
    assert refused["details"]["privileges"] == [
        {
            "privilege": "project.add_edit_delete_template_documents",
            "requires": ["project.add_edit_delete_documents"],
        }
    ]

    status, _, body = _call(
        runtime,
        "DELETE",
        f"{base}/security-profiles/{profile_id}",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assert json.loads(body)["deleted"] == profile_id


def test_viewer_reads_the_matrix_but_cannot_write_on_postgres(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime, runtime.test_ids["viewer"], VIEWER_PASSWORD)
    base = f"/api/projects/{project}/administration"

    status, _, body = _call(
        runtime,
        "GET",
        f"{base}/security-profiles?scope=global",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    data = json.loads(body)
    assert data["can_edit_security_profiles"] is False
    assert data["effective_privileges"] == []

    status, _, body = _call(
        runtime,
        "POST",
        f"{base}/security-profiles",
        body={"scope": "global", "name": "Not Allowed", "privileges": []},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 403, body
    assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED"


def test_assigned_profile_replaces_the_role_bridge_on_postgres(runtime):
    """The stored matrix is applied on PostgreSQL, not just persisted.

    ``administration_api.security_write_allowed`` (844-848) lets a coarse
    ``project_admin`` edit the matrix only while no global profile is assigned.
    Assigning the shipped Read Only profile has to take that away, which is the
    difference between a matrix that is stored and one that is enforced.
    """

    project = runtime.test_ids["project"]
    target = runtime.test_ids["elevated"]
    owner_cookie, owner_csrf = _login(runtime, runtime.test_ids["owner"], OWNER_PASSWORD)
    cookie, csrf = _login(runtime, target, ADMIN_PASSWORD)
    base = f"/api/projects/{project}/administration"

    status, _, body = _call(
        runtime, "GET", f"{base}/security-profiles?scope=global", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    before = json.loads(body)
    assert before["can_edit_security_profiles"] is True
    assert before["effective_privileges"] == []
    read_only = next(
        profile["profile_id"] for profile in before["profiles"]
        if profile["name"] == "Read Only"
    )

    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/users/{target.user_id}/profiles",
        body={"scope": "global", "profile_id": read_only},
        cookie=owner_cookie,
        csrf=owner_csrf,
    )
    assert status == 200, body

    status, _, body = _call(
        runtime, "GET", f"{base}/security-profiles?scope=global", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    after = json.loads(body)
    assert after["assigned_profile_ids"] == [read_only]
    assert after["can_edit_security_profiles"] is False
    assert after["effective_privileges"] == []

    status, _, body = _call(
        runtime,
        "POST",
        f"{base}/security-profiles",
        body={"scope": "global", "name": "Too Late", "privileges": []},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 403, body
    assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED"
