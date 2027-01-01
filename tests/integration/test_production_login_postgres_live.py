"""Live PostgreSQL coverage for the production login and workspace surface.

Run with ``CONSTRUCTION_PM_POSTGRES_DSN`` pointing at a disposable database:

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://postgres@127.0.0.1:55432/cubi_prod_test \
        PYTHONPATH=src python -m pytest -q tests/integration/test_production_login_postgres_live.py

These tests drive the exact WSGI application that ``api/index.py`` exports on
Vercel, through real HTTP semantics (cookies, CSRF, origin, refresh), with
PostgreSQL persistence. They never rely on preview/demo identities.
"""

from __future__ import annotations

import io
import json
import os
import uuid
from pathlib import Path

import pytest

from construction_pm.deployment.production_runtime import (
    ProductionRuntime,
    ProductionSettings,
)
from construction_pm.identity_session import IdentityUser, PostgresIdentityStore, hash_password

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

ORIGIN = "https://cubi.example.test"
SECRET = "integration-session-secret-0123456789abcdef"
PASSWORD = "correct horse battery staple"
VIEWER_PASSWORD = "viewer horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"


@pytest.fixture(scope="module")
def runtime() -> ProductionRuntime:
    settings = ProductionSettings(
        database_url=os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        session_secret=SECRET,
        public_origin=ORIGIN,
        secure_cookies=True,
        static_root=WEB_ROOT,
        max_pool_size=2,
    )
    instance = ProductionRuntime(settings)
    instance._initialize()

    suffix = uuid.uuid4().hex[:10]
    tenant_a = f"tenant-a-{suffix}"
    tenant_b = f"tenant-b-{suffix}"
    project_a = f"project-a-{suffix}"
    project_b = f"project-b-{suffix}"
    users = {
        "admin": IdentityUser(
            user_id=f"user-admin-{suffix}",
            tenant_id=tenant_a,
            email=f"admin-{suffix}@example.test",
            display_name="Admin",
            roles=frozenset({"project_admin", "enterprise_admin"}),
            password_hash=hash_password(PASSWORD),
        ),
        "viewer": IdentityUser(
            user_id=f"user-viewer-{suffix}",
            tenant_id=tenant_a,
            email=f"viewer-{suffix}@example.test",
            display_name="Viewer",
            roles=frozenset({"viewer", "enterprise_viewer"}),
            password_hash=hash_password(VIEWER_PASSWORD),
        ),
        "planner": IdentityUser(
            user_id=f"user-planner-{suffix}",
            tenant_id=tenant_a,
            email=f"planner-{suffix}@example.test",
            display_name="Planner",
            roles=frozenset({"planner", "enterprise_user"}),
            password_hash=hash_password(PASSWORD),
        ),
        "outsider": IdentityUser(
            user_id=f"user-outsider-{suffix}",
            tenant_id=tenant_b,
            email=f"outsider-{suffix}@example.test",
            display_name="Outsider",
            roles=frozenset({"project_admin", "enterprise_admin"}),
            password_hash=hash_password(PASSWORD),
        ),
        # CUBI-ARCH-ROLE-001 §8: this account carries no Enterprise token at all.
        # It witnesses the unified rule (an Engineering role needs no separate
        # Enterprise grant), not the retired Enterprise-entitlement model.
        "unentitled": IdentityUser(
            user_id=f"user-unentitled-{suffix}",
            tenant_id=tenant_a,
            email=f"unentitled-{suffix}@example.test",
            display_name="Project Admin Without Enterprise Tokens",
            roles=frozenset({"project_admin"}),
            password_hash=hash_password(PASSWORD),
        ),
    }
    connection = instance.pool.acquire()
    try:
        store = PostgresIdentityStore(connection)
        for user in users.values():
            store.upsert_user(user)
        for tenant, project, name in (
            (tenant_a, project_a, "Authorized Project"),
            (tenant_b, project_b, "Other Tenant Project"),
        ):
            connection.execute(
                "INSERT INTO project_lifecycle_projects "
                "(tenant_id, project_id, name) VALUES (%s, %s, %s) "
                "ON CONFLICT (tenant_id, project_id) DO NOTHING",
                (tenant, project, name),
            )
        for user in users.values():
            connection.execute(
                "INSERT INTO project_lifecycle_memberships "
                "(tenant_id, project_id, user_id) VALUES (%s, %s, %s) "
                "ON CONFLICT DO NOTHING",
                (
                    user.tenant_id,
                    project_a if user.tenant_id == tenant_a else project_b,
                    user.user_id,
                ),
            )
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)

    instance.test_ids = {  # type: ignore[attr-defined]
        "users": users,
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
        "project_a": project_a,
        "project_b": project_b,
        # Failed logins are throttled per source IP for 15 minutes and the
        # throttle state is durable. A per-run address keeps the module
        # repeatable against a long-lived database.
        "client_ip": f"2001:db8::{suffix}",
    }
    yield instance
    instance.close()


def call(runtime, method, path, *, body=None, cookie="", csrf="", query="", headers=None):
    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    environ["QUERY_STRING"] = query
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    environ["HTTP_X_FORWARDED_PROTO"] = "https"
    environ["HTTP_X_FORWARDED_FOR"] = runtime.test_ids.get("client_ip", "203.0.113.7")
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
    headers_out: dict[str, list[str]] = {}
    for key, value in captured["headers"]:
        headers_out.setdefault(key.lower(), []).append(value)
    return int(str(captured["status"]).split()[0]), headers_out, payload


def login(runtime, user_key: str, password: str = PASSWORD) -> tuple[str, str]:
    from urllib.parse import unquote

    user = runtime.test_ids["users"][user_key]
    status, headers, body = call(
        runtime, "POST", "/api/session", body={"email": user.email, "password": password}
    )
    assert status == 200, body
    cookies = headers["set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf = next(value for value in cookies if value.startswith("cubi_csrf="))
    assert "Secure" in session and "HttpOnly" in session
    return (
        session.split(";", 1)[0],
        unquote(csrf.split(";", 1)[0].split("=", 1)[1]),
    )


def test_health_readiness_uses_the_database(runtime):
    status, _, body = call(runtime, "GET", "/api/health/live")
    assert status == 200
    assert json.loads(body)["status"] == "ok"

    status, _, body = call(runtime, "GET", "/api/health/ready")
    assert status == 200
    assert json.loads(body)["status"] == "ready"


def test_unauthenticated_app_is_gated_and_api_rejects(runtime):
    status, headers, _ = call(runtime, "GET", "/app", query="project=x&view=live")
    assert status == 302
    assert headers["location"][0].startswith("/login?next=")

    status, _, body = call(runtime, "GET", "/api/session")
    assert status == 401
    assert json.loads(body)["code"] == "SESSION_REQUIRED"


def test_wrong_password_is_generic_and_does_not_issue_a_session(runtime):
    user = runtime.test_ids["users"]["admin"]
    status, headers, body = call(
        runtime, "POST", "/api/session", body={"email": user.email, "password": "wrong password value"}
    )
    assert status == 401
    assert json.loads(body)["code"] == "AUTHENTICATION_FAILED"
    assert "set-cookie" not in headers


def test_admin_full_flow_login_projects_open_workspace_refresh_logout(runtime):
    ids = runtime.test_ids
    cookie, csrf = login(runtime, "admin")

    status, _, body = call(runtime, "GET", "/api/session", cookie=cookie)
    assert status == 200
    session = json.loads(body)
    assert session["user_id"] == ids["users"]["admin"].user_id
    assert session["tenant_id"] == ids["tenant_a"]
    assert cookie.split("=", 1)[1] not in body.decode()

    status, _, body = call(runtime, "GET", "/api/projects", cookie=cookie)
    assert status == 200
    listed = json.loads(body)["projects"]
    assert [project["project_id"] for project in listed] == [ids["project_a"]]

    status, _, body = call(
        runtime, "POST", f"/api/projects/{ids['project_a']}/open", cookie=cookie
    )
    assert status == 403
    assert json.loads(body)["code"] == "CSRF_TOKEN_INVALID"

    status, _, body = call(
        runtime,
        "POST",
        f"/api/projects/{ids['project_a']}/open",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    context = json.loads(body)["context"]
    # The five fields the pre-decision contract carried, plus the standing this
    # account holds in *this* project. The members window and the WBS scope read
    # them from the open response instead of asking the collaboration store again.
    assert context == {
        "tenant_id": ids["tenant_a"],
        "project_id": ids["project_a"],
        "revision": 0,
        "user_id": ids["users"]["admin"].user_id,
        "shared_reference": False,
        "account_type": "pro_user",
        "project_level": "",
        "is_project_owner": False,
        "can_manage_members": False,
        "can_manage_settings": False,
        "wbs_scope_limited": False,
        "wbs_roots": [],
        "legacy_unclassified": True,
    }

    status, _, body = call(
        runtime,
        "GET",
        "/api/v2/workspace/control-room/read",
        cookie=cookie,
        headers={
            "X-Tenant-Id": ids["tenant_a"],
            "X-Project-Id": ids["project_a"],
            "X-Project-Revision": "0",
        },
    )
    assert status == 200, body
    workspace = json.loads(body)
    assert workspace["contract_version"] == "workspace-control-room-read.v2"

    status, _, body = call(
        runtime, "GET", "/app", cookie=cookie, query="project=" + ids["project_a"] + "&view=live"
    )
    assert status == 200
    assert b"<html" in body.lower()

    # Refresh: the same cookie still resolves to the same project scope.
    status, _, body = call(runtime, "GET", "/api/session", cookie=cookie)
    assert status == 200
    status, _, body = call(runtime, "GET", "/api/projects", cookie=cookie)
    assert status == 200
    assert [project["project_id"] for project in json.loads(body)["projects"]] == [
        ids["project_a"]
    ]

    status, _, _ = call(runtime, "DELETE", "/api/session", cookie=cookie, csrf=csrf)
    assert status == 204

    status, _, body = call(runtime, "GET", "/api/session", cookie=cookie)
    assert status == 401
    status, headers, _ = call(runtime, "GET", "/app", cookie=cookie)
    assert status == 302


def test_viewer_can_read_but_not_mutate(runtime):
    ids = runtime.test_ids
    cookie, csrf = login(runtime, "viewer", VIEWER_PASSWORD)

    status, _, body = call(
        runtime, "GET", f"/api/projects/{ids['project_a']}", cookie=cookie
    )
    assert status == 200
    revision = json.loads(body)["project"]["revision"]

    status, _, _ = call(
        runtime,
        "GET",
        "/api/v2/workspace/control-room/read",
        cookie=cookie,
        headers={
            "X-Tenant-Id": ids["tenant_a"],
            "X-Project-Id": ids["project_a"],
            "X-Project-Revision": str(revision),
        },
    )
    assert status == 200

    status, _, body = call(
        runtime,
        "POST",
        f"/api/projects/{ids['project_a']}/p6/udfs/p6-field-registry.v1",
        cookie=cookie,
        csrf=csrf,
        body={
            "udf_id": "UDF-LIVE-VIEWER",
            "subject_area": "Activity",
            "display_name": "Viewer Attempt",
            "data_type": "string",
        },
    )
    assert status == 403
    assert json.loads(body)["code"] == "AUTHORIZATION_PERMISSION_DENIED"


def test_planner_can_write_project_but_not_administer(runtime):
    ids = runtime.test_ids
    cookie, csrf = login(runtime, "planner")

    status, _, body = call(
        runtime,
        "POST",
        f"/api/projects/{ids['project_a']}/p6/udfs/p6-field-registry.v1",
        cookie=cookie,
        csrf=csrf,
        body={
            "udf_id": "UDF-LIVE-PLANNER",
            "subject_area": "Activity",
            "display_name": "Planner Field",
            "data_type": "string",
        },
    )
    assert status == 200, body

    status, _, body = call(
        runtime,
        "POST",
        "/api/projects",
        cookie=cookie,
        csrf=csrf,
        body={"project_id": f"planner-created-{uuid.uuid4().hex[:6]}", "name": "Nope"},
    )
    assert status == 403


def test_admin_can_create_a_project(runtime):
    ids = runtime.test_ids
    cookie, csrf = login(runtime, "admin")
    project_id = f"admin-created-{uuid.uuid4().hex[:8]}"
    status, _, body = call(
        runtime,
        "POST",
        "/api/projects",
        cookie=cookie,
        csrf=csrf,
        body={"project_id": project_id, "name": "New Project"},
    )
    assert status == 201, body
    created = json.loads(body)["context"]
    assert created["project_id"] == project_id
    assert created["tenant_id"] == ids["tenant_a"]


def _signup(runtime, username: str, password: str = PASSWORD):
    """``POST /api/signup`` on the deployed WSGI app, returning its own cookies.

    The flow signs the visitor in as it registers them, so the session and CSRF
    cookies arrive on the 201 itself. Nothing here is seeded by an administrator:
    the account is exactly what a person gets by using the product.
    """

    from urllib.parse import unquote

    status, headers, body = call(
        runtime,
        "POST",
        "/api/signup",
        body={"username": username, "password": password, "display_name": "Self Service"},
    )
    assert status == 201, body
    account = json.loads(body)
    cookies = headers["set-cookie"]
    session = next(v for v in cookies if v.startswith("cp_session=")).split(";", 1)[0]
    csrf = unquote(
        next(v for v in cookies if v.startswith("cubi_csrf="))
        .split(";", 1)[0]
        .split("=", 1)[1]
    )
    return account, session, csrf


def _seed_account(runtime, key: str, user: IdentityUser) -> IdentityUser:
    """Write one identity row through the production store, then register it for ``login``."""

    connection = runtime.pool.acquire()
    try:
        PostgresIdentityStore(connection).upsert_user(user)
        connection.commit()
    finally:
        runtime.pool.release(connection, healthy=True)
    runtime.test_ids["users"][key] = user
    return user


def test_self_registered_account_creates_its_own_project_over_http(runtime):
    """F-1, end to end on real PostgreSQL: sign up, create, own, and stay inside the tenant.

    This is the request the deployed product answered with 403. The account carries
    only what ``/api/signup`` writes - a ``viewer`` token and no membership anywhere -
    so a pass here can only come from the account-level rule, never from a grant.
    """

    suffix = uuid.uuid4().hex[:10]
    account, cookie, csrf = _signup(runtime, f"f1live{suffix}")
    # The flow hands out the least-privilege profile; there is no project.admin to lean on.
    assert account["roles"] == ["viewer"]

    # A personal space starts empty: the register reads the same membership rows the policy does.
    status, _, body = call(runtime, "GET", "/api/projects", cookie=cookie)
    assert status == 200, body
    assert json.loads(body)["projects"] == []

    project_id = f"f1-live-project-{suffix}"
    status, _, body = call(
        runtime,
        "POST",
        "/api/projects",
        cookie=cookie,
        csrf=csrf,
        body={"project_id": project_id, "name": "My Own Project"},
    )
    assert status == 201, body
    created = json.loads(body)["context"]
    assert created["project_id"] == project_id
    # Ownership lands in the account's own tenant, minted by sign-up, not a named one.
    assert created["tenant_id"] == account["tenant_id"]
    assert created["user_id"] == account["user_id"]
    assert created["tenant_id"] != runtime.test_ids["tenant_a"]

    # The creator owns the project it made: owner standing and the member privilege.
    status, _, body = call(
        runtime, "POST", f"/api/projects/{project_id}/open", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    context = json.loads(body)["context"]
    assert context["is_project_owner"] is True
    assert context["can_manage_members"] is True
    assert context["project_level"] == "write"

    status, _, body = call(runtime, "GET", "/api/projects", cookie=cookie)
    assert status == 200, body
    assert [project["project_id"] for project in json.loads(body)["projects"]] == [project_id]

    # ...and the account still reaches nothing outside its own tenant.
    status, _, _ = call(
        runtime,
        "POST",
        f"/api/projects/{runtime.test_ids['project_b']}/open",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 403

    # An established organization admin cannot read the personal project either.
    admin_cookie, admin_csrf = login(runtime, "admin")
    status, _, _ = call(
        runtime, "POST", f"/api/projects/{project_id}/open", cookie=admin_cookie, csrf=admin_csrf
    )
    assert status == 403

    # A replay is a conflict, named as one: 409 with the stable code and no retry
    # invitation. Before the store asked first, this same request answered 503
    # SERVICE_UNAVAILABLE (the driver's unique violation reached the runtime boundary),
    # which told the client a server fault had happened on a non-idempotent POST.
    status, _, body = call(
        runtime,
        "POST",
        "/api/projects",
        cookie=cookie,
        csrf=csrf,
        body={"project_id": project_id, "name": "Replayed Name"},
    )
    assert status == 409, body
    refusal = json.loads(body)
    assert refusal["code"] == "PROJECT_ALREADY_EXISTS"
    assert refusal["retryable"] is False
    status, _, body = call(runtime, "GET", "/api/projects", cookie=cookie)
    assert status == 200, body
    listed = json.loads(body)["projects"]
    assert [project["project_id"] for project in listed] == [project_id]
    assert listed[0]["name"] == "My Own Project"


def test_free_account_is_separated_from_a_self_registered_pro_account(runtime):
    """The two refusals stay apart: an account type outranks a role token at creation.

    The seeded account carries ``project_admin`` - the legacy grant that used to be
    the whole test - but is a Free User, so ``/api/projects`` must still refuse it.
    """

    suffix = uuid.uuid4().hex[:10]
    _seed_account(
        runtime,
        f"free{suffix}",
        IdentityUser(
            user_id=f"user-free-{suffix}",
            tenant_id=f"tenant-free-{suffix}",
            email=f"free-{suffix}@example.test",
            display_name="Free With Admin Token",
            roles=frozenset({"project_admin"}),
            password_hash=hash_password(PASSWORD),
            username=f"free{suffix}",
            account_type="free_user",
        ),
    )
    cookie, csrf = login(runtime, f"free{suffix}")

    # The account signs in - it is a real row - and is then refused Engineering.
    status, _, body = call(
        runtime,
        "POST",
        "/api/projects",
        cookie=cookie,
        csrf=csrf,
        body={"project_id": f"free-project-{suffix}", "name": "Should Not Exist"},
    )
    assert status == 403, body
    denial = json.loads(body)
    assert denial["code"] == "MODULE_ACCESS_DENIED"
    assert denial["details"]["reason"] == "account_type_free_user"

    # Help's rule is an entry rule, so the register itself answers the same way
    # before any project data is read (project_lifecycle_routes.py:750-757): a Free
    # User has no Engineering environment, only the form surface it was made for.
    status, _, body = call(runtime, "GET", "/api/projects", cookie=cookie)
    assert status == 403, body
    assert json.loads(body) == denial


def test_cross_tenant_scope_is_rejected(runtime):
    ids = runtime.test_ids
    cookie, csrf = login(runtime, "admin")

    # Tenant A's admin cannot open tenant B's project.
    status, _, _ = call(
        runtime, "POST", f"/api/projects/{ids['project_b']}/open", cookie=cookie, csrf=csrf
    )
    assert status == 403

    # Nor can the request header redirect the read to another tenant.
    status, _, body = call(
        runtime,
        "GET",
        "/api/v2/workspace/control-room/read",
        cookie=cookie,
        headers={
            "X-Tenant-Id": ids["tenant_b"],
            "X-Project-Id": ids["project_a"],
            "X-Project-Revision": "0",
        },
    )
    assert status == 403
    assert json.loads(body)["code"] == "CROSS_SCOPE_ACCESS"

    # The tenant B user holds a membership in tenant B's project only.
    outsider_cookie, outsider_csrf = login(runtime, "outsider")
    status, _, _ = call(
        runtime, "POST", f"/api/projects/{ids['project_a']}/open", cookie=outsider_cookie, csrf=outsider_csrf
    )
    assert status == 403

    outsider_cookie, _ = login(runtime, "outsider")
    status, _, body = call(runtime, "GET", "/api/projects", cookie=outsider_cookie)
    assert status == 200
    assert [project["project_id"] for project in json.loads(body)["projects"]] == [
        ids["project_b"]
    ]
    status, _, body = call(runtime, "GET", "/api/projects", cookie=outsider_cookie)
    assert status == 200
    assert ids["project_a"] not in body.decode()


def test_stale_revision_is_rejected(runtime):
    ids = runtime.test_ids
    cookie, _ = login(runtime, "admin")
    status, _, body = call(
        runtime,
        "GET",
        "/api/v2/workspace/control-room/read",
        cookie=cookie,
        headers={
            "X-Tenant-Id": ids["tenant_a"],
            "X-Project-Id": ids["project_a"],
            "X-Project-Revision": "999",
        },
    )
    assert status == 409
    assert json.loads(body)["code"] == "STALE_WORKSPACE_READ_SCOPE"


def test_login_rate_limit_returns_429(runtime):
    user = runtime.test_ids["users"]["planner"]
    attempt = {"email": user.email, "password": "definitely wrong password"}
    statuses = [
        call(runtime, "POST", "/api/session", body=attempt)[0] for _ in range(6)
    ]
    assert statuses[:5] == [401] * 5
    assert statuses[5] == 429
    status, headers, _ = call(runtime, "POST", "/api/session", body=attempt)
    assert status == 429
    assert headers["retry-after"] == ["900"]


def test_health_probes_and_api_survive_a_database_outage(runtime, monkeypatch):
    def unavailable():
        raise RuntimeError("database is down")

    monkeypatch.setattr(runtime.pool, "acquire", unavailable)

    status, _, body = call(runtime, "GET", "/api/health/live")
    assert status == 200
    assert json.loads(body)["status"] == "ok"

    status, _, body = call(runtime, "GET", "/api/health/ready")
    assert status == 503
    assert json.loads(body)["status"] == "not_ready"
    assert json.loads(body)["components"][0] == {"name": "database", "healthy": False}

    status, _, body = call(runtime, "GET", "/api/projects")
    assert status == 503
    assert json.loads(body)["code"] == "SERVICE_UNAVAILABLE"



def test_enterprise_task_api_uses_production_session_csrf_and_project_authorization(runtime):
    ids = runtime.test_ids
    cookie, csrf = login(runtime, "admin")
    request = {
        "contract_version": "cubi-enterprise-task.v1",
        "title": "Production Task API smoke test",
    }

    # The production web boundary must reject a state-changing task request
    # before the Enterprise middleware is reached when the CSRF token is absent.
    status, _, body = call(
        runtime,
        "POST",
        "/api/enterprise/tasks",
        cookie=cookie,
        body=request,
        headers={"Idempotency-Key": "production-task-personal-1"},
    )
    assert status == 403
    assert json.loads(body)["code"] == "CSRF_TOKEN_INVALID"

    status, _, body = call(
        runtime,
        "POST",
        "/api/enterprise/tasks",
        cookie=cookie,
        csrf=csrf,
        body=request,
        headers={"Idempotency-Key": "production-task-personal-1"},
    )
    assert status == 201, body
    personal = json.loads(body)["task"]
    assert personal["created_by_user_id"] == ids["users"]["admin"].user_id
    assert personal["tenant_id"] == ids["tenant_a"]

    status, _, body = call(
        runtime, "GET", "/api/enterprise/tasks", cookie=cookie
    )
    assert status == 200, body
    assert personal["task_id"] in {
        task["task_id"] for task in json.loads(body)["tasks"]
    }

    project_request = {
        "contract_version": "cubi-enterprise-task.v1",
        "title": "Authorized project task",
        "project_id": ids["project_a"],
    }
    status, _, body = call(
        runtime,
        "POST",
        "/api/enterprise/tasks",
        cookie=cookie,
        csrf=csrf,
        body=project_request,
        headers={"Idempotency-Key": "production-task-project-1"},
    )
    assert status == 201, body
    project_task = json.loads(body)["task"]

    status, _, body = call(
        runtime,
        "GET",
        "/api/enterprise/tasks",
        cookie=cookie,
        query="project_id=" + ids["project_a"],
    )
    assert status == 200, body
    assert project_task["task_id"] in {
        task["task_id"] for task in json.loads(body)["tasks"]
    }

    status, _, body = call(
        runtime,
        "PATCH",
        "/api/enterprise/tasks/" + project_task["task_id"],
        cookie=cookie,
        csrf=csrf,
        body={
            "contract_version": "cubi-enterprise-task.v1",
            "expected_revision": 1,
            "status": "completed",
        },
    )
    assert status == 200, body
    completed = json.loads(body)["task"]
    assert completed["completed_by_user_id"] == ids["users"]["admin"].user_id


def test_enterprise_task_api_follows_the_unified_role_model(runtime):
    # CUBI-ARCH-ROLE-001 §8: the Enterprise registers answer from the Engineering
    # role model. A project administrator needs no Enterprise token and no
    # Enterprise grant to read the register, and an Engineering read role is
    # still not a write role — both halves are answered by the shared model,
    # never by a hidden Enterprise entitlement list.
    cookie, _ = login(runtime, "unentitled")
    status, _, body = call(runtime, "GET", "/api/enterprise/tasks", cookie=cookie)
    assert status == 200, body
    assert "tasks" in json.loads(body)

    cookie, csrf = login(runtime, "viewer", VIEWER_PASSWORD)
    status, _, body = call(runtime, "GET", "/api/enterprise/tasks", cookie=cookie)
    assert status == 200, body
    assert "tasks" in json.loads(body)

    status, _, body = call(
        runtime,
        "POST",
        "/api/enterprise/tasks",
        cookie=cookie,
        csrf=csrf,
        body={
            "contract_version": "cubi-enterprise-task.v1",
            "title": "Must be denied to an Engineering read role",
        },
        headers={"Idempotency-Key": "viewer-enterprise-task-write-1"},
    )
    assert status == 403, body
    assert json.loads(body)["code"] == "ENTERPRISE_WRITE_DENIED"
