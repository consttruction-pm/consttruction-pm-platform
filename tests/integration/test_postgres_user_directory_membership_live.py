"""Live PostgreSQL acceptance for Admin > Users and the Project Access tab.

G1 closes the gap that the user-directory and membership flows were only ever
proven against the preview SQLite file. Production serves the same routes over
PostgreSQL through different stores - :class:`~construction_pm.user_directory.UserDirectoryStore`
with ``dialect="postgres"``, the profile store, and the lifecycle membership
repository - so this file drives the real HTTP surface against a throwaway schema
and then reads the rows back with plain SQL:

* the created account exists in ``identity_users`` with the login name, e-mail and
  a password hash the directory password verifies against,
* a password reset through the window really replaces that hash and the new
  credential logs in,
* the Module Access checkbox lands in ``user_module_access``,
* an assigned global security profile lands in ``user_security_profiles``,
* the Project Access Assign/Remove buttons write and delete exactly one
  ``project_lifecycle_memberships`` row, and the account's own project list
  follows that row.

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_postgres_user_directory_membership_live.py

``tests/integration/test_postgres_*.py`` is the path the PostgreSQL Integration
workflow runs, and the full ``ci.yml`` run supplies ``P6_TEST_POSTGRES_DSN``.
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
    verify_password,
)

if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.getenv("P6_TEST_POSTGRES_DSN")

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

ORIGIN = "https://cubi.example.test"
SECRET = "user-directory-session-secret-01234567"
# The two seeded logins are longer than the policy window accepts because they
# enter through the identity store, not through the Users window: the policy in
# security_privileges.py:1092 judges a password an administrator is setting now,
# and login never calls it. Accounts this file creates over HTTP use the
# policy-shaped constants below.
ADMIN_PASSWORD = "admin horse battery staple"
VIEWER_PASSWORD = "viewer horse battery staple"
DIRECTORY_PASSWORD = "Directory-2026-Live"
# The shipped Admin Preferences policy is on by default (administration_persistence.py:69)
# and accepts 8-20 characters (security_privileges.py:1076-1077), so this reset
# password sits inside the window instead of arguing with it.
RESET_PASSWORD = "Directory-2026-New"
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
    environ["HTTP_X_FORWARDED_FOR"] = "203.0.113.41"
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


def _cookies(headers):
    return [value for key, value in headers if key.lower() == "set-cookie"]


def _login(runtime, email, password):
    """Sign in and return the ``(cookie, csrf)`` pair the window sends."""

    status, headers, body = _call(
        runtime, "POST", "/api/session", body={"email": email, "password": password}
    )
    assert status == 200, body
    cookies = _cookies(headers)
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf_values = [value for value in cookies if value.startswith("cubi_csrf=")]
    csrf = ""
    if csrf_values:
        csrf = unquote(csrf_values[0].split(";", 1)[0].split("=", 1)[1])
    return session.split(";", 1)[0], csrf


def _sql(runtime, statement, params=()):
    connection = runtime.pool.acquire()
    try:
        cursor = connection.execute(statement, params)
        rows = cursor.fetchall()
        connection.commit()
        return rows
    finally:
        runtime.pool.release(connection, healthy=True)


def _one(runtime, statement, params=()):
    rows = _sql(runtime, statement, params)
    return rows[0] if rows else None


@pytest.fixture(scope="module")
def runtime():
    import psycopg

    schema = f"cubi_userdir_{uuid.uuid4().hex[:10]}"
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
            scheduling_worker_token="user-directory-worker-token-012345",
        )
    )
    instance._initialize()

    suffix = uuid.uuid4().hex[:8]
    tenant = f"tenant-ud-{suffix}"
    project = f"project-ud-{suffix}"
    granted = f"project-ud-granted-{suffix}"
    admin = IdentityUser(
        user_id=f"user-ud-admin-{suffix}",
        tenant_id=tenant,
        email=f"ud-admin-{suffix}@example.test",
        display_name="Directory Admin",
        roles=frozenset({"project_admin"}),
        password_hash=hash_password(ADMIN_PASSWORD),
    )
    viewer = IdentityUser(
        user_id=f"user-ud-viewer-{suffix}",
        tenant_id=tenant,
        email=f"ud-viewer-{suffix}@example.test",
        display_name="Directory Viewer",
        roles=frozenset({"viewer"}),
        password_hash=hash_password(VIEWER_PASSWORD),
    )
    connection = instance.pool.acquire()
    try:
        store = PostgresIdentityStore(connection)
        for user in (admin, viewer):
            store.upsert_user(user)
        for name, project_id in (("Administration Scope", project), ("Granted Scope", granted)):
            connection.execute(
                "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) "
                "VALUES (%s, %s, %s)",
                (tenant, project_id, name),
            )
        # The administrator reaches the window through the scope project; the
        # granted project is deliberately *not* membership-linked, because writing
        # that row is the behaviour under test.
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
        "granted": granted,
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


@pytest.fixture(scope="module")
def session(runtime):
    ids = runtime.test_ids
    return _login(runtime, ids["admin"].email, ADMIN_PASSWORD)


def _base(runtime) -> str:
    return f"/api/projects/{runtime.test_ids['project']}/administration"


def _create_account(runtime, cookie, csrf, login_name, *, password=DIRECTORY_PASSWORD):
    ids = runtime.test_ids
    email = f"{login_name}.{ids['tenant']}@example.test"
    status, _, body = _call(
        runtime,
        "POST",
        f"{_base(runtime)}/users",
        body={
            "login_name": login_name,
            "personal_name": login_name.replace(".", " ").title(),
            "password": password,
            "email": email,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    payload = json.loads(body)
    assert payload["contract_version"] == "p6-administration-api.v1"
    return payload["user"]["user_id"], email


def test_directory_writes_reach_the_live_postgres_rows(runtime, session):
    """The Users window is not a SQLite-only surface: its rows live in PostgreSQL."""

    cookie, csrf = session
    base = _base(runtime)
    before = _sql(runtime, "SELECT count(*) FROM identity_users")

    status, _, body = _call(runtime, "GET", f"{base}/users", cookie=cookie, csrf=csrf)
    assert status == 200, body
    listing = json.loads(body)
    assert listing["contract_version"] == "p6-administration-api.v1"
    assert listing["can_edit_users"] is True
    # The production directory lists the tenant's accounts, including the seeded
    # administrator this session belongs to.
    assert runtime.test_ids["admin"].user_id in [
        entry["user_id"] for entry in listing["users"]
    ]

    user_id, email = _create_account(runtime, cookie, csrf, "ud.live")

    # The account row is a real PostgreSQL row, keyed on the login name (p. 59).
    row = _one(
        runtime,
        "SELECT username, email, display_name, active, roles_json, password_hash "
        "FROM identity_users WHERE user_id = %s",
        (user_id,),
    )
    assert row is not None, "the directory wrote nothing to identity_users"
    username, stored_email, display_name, active, roles_json, password_hash = row
    # The flag is asserted on its meaning, not on the driver's rendering: this
    # column is BOOLEAN under PostgreSQL (identity_session.py:892) and INTEGER on
    # the SQLite preview file, so ``str(active)`` differs by dialect while the
    # stored account state does not.
    assert (username, stored_email, display_name, bool(active)) == (
        "ud.live",
        email,
        "Ud Live",
        True,
    )
    assert json.loads(roles_json) == ["viewer"]
    # The hash the window stored is the directory password, in the shared format.
    assert verify_password(DIRECTORY_PASSWORD, password_hash)

    # p. 74: a new account is assigned the scope's default global profile.
    assert _sql(
        runtime,
        "SELECT profile_id FROM user_security_profiles WHERE user_id = %s AND scope = %s",
        (user_id, "global"),
    ) == [("sp-global-read-only",)]

    listed = json.loads(_call(runtime, "GET", f"{base}/users", cookie=cookie, csrf=csrf)[2])
    assert user_id in [entry["user_id"] for entry in listed["users"]]

    # Module Access checkbox (p. 60) lands in the production table.
    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/users/{user_id}/modules",
        body={"modules": ["engineering"]},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    modules = _sql(
        runtime,
        "SELECT module_key, granted FROM user_module_access WHERE user_id = %s",
        (user_id,),
    )
    assert [key for key, granted in modules if granted] == ["engineering"]

    # A global security profile assignment is stored the same way (p. 76).
    profiles = json.loads(
        _call(runtime, "GET", f"{base}/security-profiles", cookie=cookie, csrf=csrf)[2]
    )
    # Pick a real non-default global profile so the write is observable: the
    # account starts on the default profile, and ends on this one.
    chosen = next(
        profile["profile_id"]
        for profile in profiles["profiles"]
        if profile["scope"] == "global"
        and not profile["is_default"]
        and profile["profile_id"] != "sp-global-admin-superuser"
    )
    assert chosen == "sp-portfolio-manager", chosen
    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/users/{user_id}/profiles",
        body={"scope": "global", "profile_id": chosen},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assert json.loads(body)["user"]["global_profile_id"] == chosen
    assert _sql(
        runtime,
        "SELECT profile_id FROM user_security_profiles WHERE user_id = %s AND scope = %s",
        (user_id, "global"),
    ) == [(chosen,)]

    # The account is deleted through the same window, and the rows leave with it.
    status, _, body = _call(
        runtime, "DELETE", f"{base}/users/{user_id}", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    assert _one(runtime, "SELECT 1 FROM identity_users WHERE user_id = %s", (user_id,)) is None
    assert (
        _sql(
            runtime,
            "SELECT count(*) FROM user_security_profiles WHERE user_id = %s",
            (user_id,),
        )[0][0]
        == 0
    )
    assert _sql(runtime, "SELECT count(*) FROM identity_users") == before


def test_a_password_reset_through_the_window_replaces_the_live_hash(runtime, session):
    """Reset Changes Password (p. 65) is proven against the stored credential."""

    cookie, csrf = session
    base = _base(runtime)
    user_id, email = _create_account(runtime, cookie, csrf, "ud.reset")
    original = _one(
        runtime, "SELECT password_hash FROM identity_users WHERE user_id = %s", (user_id,)
    )[0]

    # The old credential signs in - the directory account is a real session subject.
    old_cookie, _ = _login(runtime, email, DIRECTORY_PASSWORD)
    assert old_cookie.startswith("cp_session=")

    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/users/{user_id}/password",
        body={"password": RESET_PASSWORD},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body

    updated = _one(
        runtime, "SELECT password_hash FROM identity_users WHERE user_id = %s", (user_id,)
    )[0]
    assert updated != original
    assert verify_password(RESET_PASSWORD, updated)
    assert not verify_password(DIRECTORY_PASSWORD, updated)

    # And the live authentication path agrees with the stored hash.
    status, _, body = _call(
        runtime, "POST", "/api/session", body={"email": email, "password": DIRECTORY_PASSWORD}
    )
    assert status == 401, body
    _login(runtime, email, RESET_PASSWORD)

    status, _, body = _call(
        runtime, "DELETE", f"{base}/users/{user_id}", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    assert _one(runtime, "SELECT 1 FROM identity_users WHERE user_id = %s", (user_id,)) is None


def test_project_access_assign_and_remove_move_the_live_membership_row(runtime, session):
    """The Project Access tab writes the row the project gate reads (p. 75, p. 84)."""

    cookie, csrf = session
    ids = runtime.test_ids
    base = _base(runtime)
    granted = ids["granted"]
    user_id, email = _create_account(runtime, cookie, csrf, "ud.member")

    # Engineering module access first, so the project list is reachable at all.
    assert (
        _call(
            runtime,
            "PUT",
            f"{base}/users/{user_id}/modules",
            body={"modules": ["engineering"]},
            cookie=cookie,
            csrf=csrf,
        )[0]
        == 200
    )

    member_cookie, member_csrf = _login(runtime, email, DIRECTORY_PASSWORD)

    def visible() -> list[str]:
        status, _, body = _call(
            runtime, "GET", "/api/projects", cookie=member_cookie, csrf=member_csrf
        )
        assert status == 200, body
        return [project["project_id"] for project in json.loads(body)["projects"]]

    assert granted not in visible()
    assert (
        _sql(
            runtime,
            "SELECT count(*) FROM project_lifecycle_memberships WHERE user_id = %s",
            (user_id,),
        )[0][0]
        == 0
    )

    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/users/{user_id}/project-access",
        body={"project_id": granted},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assigned = json.loads(body)
    assert assigned["action"] == "assigned"
    assert assigned["changed"] == 1
    assert assigned["project_id"] == granted
    assert user_id in assigned["members"]

    # Exactly one PostgreSQL row, and the account's own list follows it.
    assert (
        _sql(
            runtime,
            "SELECT count(*) FROM project_lifecycle_memberships "
            "WHERE tenant_id = %s AND project_id = %s AND user_id = %s",
            (ids["tenant"], granted, user_id),
        )[0][0]
        == 1
    )
    assert granted in visible()

    # Assigning twice is the idempotent Assign button, not a second row.
    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/users/{user_id}/project-access",
        body={"project_id": granted},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assert json.loads(body)["changed"] == 0
    assert (
        _sql(
            runtime,
            "SELECT count(*) FROM project_lifecycle_memberships "
            "WHERE project_id = %s AND user_id = %s",
            (granted, user_id),
        )[0][0]
        == 1
    )

    status, _, body = _call(
        runtime,
        "PUT",
        f"{base}/users/{user_id}/project-access",
        body={"project_id": granted, "remove": True},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    removed = json.loads(body)
    assert removed["action"] == "removed"
    assert removed["changed"] == 1
    assert user_id not in removed["members"]
    assert (
        _sql(
            runtime,
            "SELECT count(*) FROM project_lifecycle_memberships "
            "WHERE project_id = %s AND user_id = %s",
            (granted, user_id),
        )[0][0]
        == 0
    )
    assert granted not in visible()

    status, _, body = _call(
        runtime, "DELETE", f"{base}/users/{user_id}", cookie=cookie, csrf=csrf
    )
    assert status == 200, body


def test_a_viewer_cannot_write_the_directory_over_postgres(runtime):
    """p. 63's named privilege is enforced by the production composition too."""

    ids = runtime.test_ids
    viewer_cookie, viewer_csrf = _login(runtime, ids["viewer"].email, VIEWER_PASSWORD)
    base = _base(runtime)
    status, _, body = _call(
        runtime,
        "GET",
        f"{base}/users",
        cookie=viewer_cookie,
        csrf=viewer_csrf,
    )
    assert status == 200, body
    assert json.loads(body)["can_edit_users"] is False

    for method, path, payload in [
        (
            "POST",
            f"{base}/users",
            {
                "login_name": "ud.forbidden",
                "personal_name": "Forbidden",
                "password": DIRECTORY_PASSWORD,
            },
        ),
        (
            "PUT",
            f"{base}/users/{ids['admin'].user_id}",
            {"personal_name": "Renamed By Viewer"},
        ),
    ]:
        status, _, body = _call(
            runtime, method, path, body=payload, cookie=viewer_cookie, csrf=viewer_csrf
        )
        assert status == 403, (method, body[:300])
        assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED", (method, body[:300])

    assert _one(
        runtime, "SELECT 1 FROM identity_users WHERE username = %s", ("ud.forbidden",)
    ) is None
    assert (
        _one(
            runtime,
            "SELECT display_name FROM identity_users WHERE user_id = %s",
            (ids["admin"].user_id,),
        )[0]
        == "Directory Admin"
    )
