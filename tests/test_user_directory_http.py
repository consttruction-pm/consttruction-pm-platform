"""Runtime evidence for Admin > Users over the preview WSGI app.

The domain rules are covered in ``tests/test_user_directory_v26.py``; this file
drives the real routes the Users window calls against the same composition the
deployed Preview runs (:func:`open_preview_runtime`), so a green result means the
surface is reachable and enforced end to end. Every account created here is
deleted again before the test returns, and the last assertion of each cycle
confirms the list is back to what it was - which, since the preview ships its
demo identities as real directory rows (``construction_pm.preview.identity_accounts``),
means the accounts this file created are gone, not that the window lists nobody.

Guide basis: Administration Guide G57530-01, Chapter 8, PDF pages 58-78.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.identity_session import verify_password
from construction_pm.preview.identity_accounts import demo_accounts
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS,
    DEMO_USERS_BY_ROLE,
    DEMO_USER_IDS,
    PREVIEW_TENANT_ID,
    DemoUser,
)

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"

# The product owner account on the deployed Preview holds ``global_admin``. The
# preview composition has no such demo persona, so the owner-role tests reuse the
# administrator identity with that role attached. No password is involved:
# preview sessions are opaque server-held tokens.
OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str | None = None):
    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "HTTP_HOST": "preview",
        "wsgi.url_scheme": "http",
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


# The demo identities are directory rows now, so the window lists six accounts before a test
# writes anything. These helpers keep every "the list is back to what it was" assertion about the
# accounts that test created - which is what those assertions always meant - and they subtract the
# shipped rows rather than ignoring them, so a seeded account that changes shape still fails here.
SEED_ROWS = demo_accounts(DEMO_USERS)
SEED_IDS = frozenset(DEMO_USER_IDS)
SEED_LOGINS = frozenset(row.login_name for row in SEED_ROWS)
SEED_MODULE_TOTALS = {
    module_key: sum(1 for row in SEED_ROWS if module_key in row.modules)
    for module_key in ("engineering", "enterprise")
}


def _rows(body: bytes) -> list[dict]:
    return list(_json(body)["users"])


def _created_rows(body: bytes) -> list[dict]:
    return [user for user in _rows(body) if user["user_id"] not in SEED_IDS]


def _created_logins(body: bytes) -> list[str]:
    return [user["login_name"] for user in _created_rows(body)]


def _created_names(view: dict, module_key: str) -> list[str]:
    """The Count strip's (p. 74) login list for one module, demo accounts removed."""

    names = (view["counts"][module_key] or {}).get("login_names") or []
    return [name for name in names if name not in SEED_LOGINS]


def _create(runtime, cookie: str, **fields):
    body = {
        "login_name": "temp.user",
        "personal_name": "Temporary User",
        "password": "Temporary-2026",
        **fields,
    }
    return _request(runtime.app, "POST", f"{BASE}/users", body=body, cookie=cookie)


def test_users_window_lists_accounts_modules_and_counts(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        status, body = _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)
        assert status == 200, body[:400]
        data = _json(body)
        assert data["contract_version"] == "p6-administration-api.v1"
        # The accounts the preview environment is built on are directory rows, in the order the
        # window sorts them (p. 73: the list is by login name), and none of them is the platform
        # owner, so every one of them is manageable from here.
        assert [user["login_name"] for user in data["users"]] == sorted(SEED_LOGINS)
        assert {user["user_id"] for user in data["users"]} == set(SEED_IDS)
        assert all(user["protected"] is False for user in data["users"]), data["users"]
        # The signed-in account is among them, which is the row the window badges as "you" and the
        # one whose Module Access an administrator comes here to read.
        assert data["current_user_id"] in {user["user_id"] for user in data["users"]}
        # p. 60: Module Access offers one row per product the account can enter, and the Free User
        # - which storage states has no entry into the Engineering environment - enters neither.
        grants = {
            user["login_name"]: [
                key for key, granted in sorted(user["module_access"].items()) if granted
            ]
            for user in data["users"]
        }
        assert grants["preview-free"] == []
        assert grants["preview-enterprise"] == ["engineering", "enterprise"]
        assert grants["preview-planner"] == ["engineering"]
        assert data["counts"]["engineering"]["total"] == SEED_MODULE_TOTALS["engineering"]
        assert data["counts"]["enterprise"]["total"] == SEED_MODULE_TOTALS["enterprise"]
        assert [module["key"] for module in data["modules"]] == ["engineering", "enterprise"]
        assert all(module["page"] == 60 for module in data["modules"])
        assert set(data["counts"]) == {"engineering", "enterprise"}
        assert data["can_edit_users"] is True
        assert data["current_user_id"] == "preview-admin"
        # G57530-01 p. 59 prints the password rule for both states and no starting
        # state; ch. 14 printed p. 72 is the page that says the checkbox is marked by
        # default, so an unconfigured project reports the 8+alpha+digit rule (D-605).
        assert data["password_policy"] == {
            "enabled": True,
            "login_name_max_length": 255,
            "resource_node_max": 5,
        }
    finally:
        runtime.connection.close()


def test_full_account_cycle_through_the_window(tmp_path: Path) -> None:
    """Add -> edit General/Contact -> Password -> Module Access -> Global Access ->
    Delete, exactly the order the guide walks through (pp. 73-76)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id

        status, body = _create(
            runtime,
            owner,
            email="temp.user@example.com",
            office_phone="+98 21 8800 1234",
            modules=["engineering"],
        )
        assert status == 200, body[:400]
        created = _json(body)
        user_id = created["user"]["user_id"]
        # pp. 73-74: a new account lands on the default global profile.
        assert created["assigned_default_profile"] is True
        assert created["user"]["global_profile_id"] == "sp-global-read-only"
        # p. 59: resources are not reachable unless the account is given them.
        assert created["user"]["resource_all_access"] is False
        assert created["user"]["module_access"] == {
            "engineering": True,
            "enterprise": False,
        }
        assert created["user"]["office_phone"] == "+98 21 8800 1234"
        assert created["user"]["revision"] == 1

        status, body = _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)
        listed = _json(body)
        assert _created_logins(body) == ["temp.user"]
        # p. 74: the Count strip names the logins that hold each module, and its total is the
        # length of that same list; the account added without an Enterprise checkbox shows up on
        # the Engineering row only.
        assert _created_names(listed, "engineering") == ["temp.user"]
        assert listed["counts"]["engineering"]["total"] == len(
            listed["counts"]["engineering"]["login_names"]
        )
        assert _created_names(listed, "enterprise") == []
        assert listed["counts"]["enterprise"]["total"] == SEED_MODULE_TOTALS["enterprise"]

        # The Account tab: personal name, email and the calendar resource (p. 73).
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}",
            body={
                "expected_revision": 1,
                "personal_name": "Temporary Operator",
                "calendar_resource_id": "RES-77",
                "resource_all_access": True,
                "resource_nodes": ["R1", "R2"],
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        edited = _json(body)["user"]
        assert edited["personal_name"] == "Temporary Operator"
        assert edited["calendar_resource_id"] == "RES-77"
        assert edited["resource_nodes"] == ["R1", "R2"]
        assert edited["revision"] == 2

        # A stale form must not silently overwrite the newer one.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}",
            body={"expected_revision": 1, "personal_name": "Lost Update"},
            cookie=owner,
        )
        assert status == 409, body[:400]
        assert _json(body)["code"] == "USER_REVISION_CONFLICT"

        # The Password button (p. 75). p. 59 allows 1-20 characters only while the
        # checkbox is clear, and ch. 14 printed p.72 marks it by default, so the test
        # clears it rather than assuming the shipped state.
        preferences = _json(_request(runtime.app, "GET", f"{BASE}/preferences", cookie=owner)[1])
        assert preferences["password_policy_enabled"] is True
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences",
            body={
                **preferences,
                "expected_revision": preferences["revision"],
                "password_policy_enabled": False,
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/password",
            body={"password": "Short-9"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["password_changed"] is True
        assert "Short-9" not in body.decode("utf-8")
        stored = runtime.connection.execute(
            "SELECT password_hash FROM identity_users WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
        assert stored and "Short-9" not in stored

        # The Module Access tab (p. 76): switch Enterprise on, Engineering off.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/modules",
            body={"modules": ["enterprise"]},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["module_access"] == {
            "engineering": False,
            "enterprise": True,
        }

        # The Global Access tab (p. 76): put a profile on the account and read the
        # privileges that result - the matrix is applied, not just stored.
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/security-profiles?scope=global",
            cookie=owner,
        )
        profiles = {profile["name"]: profile for profile in _json(body)["profiles"]}
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "global",
                "profile_id": profiles["Resource Manager"]["profile_id"],
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        assigned = _json(body)
        assert assigned["user"]["global_profile_id"] == (
            profiles["Resource Manager"]["profile_id"]
        )
        assert assigned["profile"]["name"] == "Resource Manager"
        assert assigned["effective_privileges"] == profiles["Resource Manager"]["privileges"]

        # Only the owner may apply the Admin Superuser profile (p. 60).
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "global",
                "profile_id": profiles["Admin Superuser"]["profile_id"],
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert len(_json(body)["effective_privileges"]) == 55  # pp. 61-67

        # Remove (p. 76) and confirm nothing of the account is left behind.
        status, body = _request(
            runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner
        )
        assert status == 200, body[:400]
        assert _json(body)["deleted"]["login_name"] == "temp.user"
        status, body = _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)
        assert _created_logins(body) == []
        after = _json(body)
        assert _created_names(after, "engineering") == []
        assert _created_names(after, "enterprise") == []
        # The Count strip is back to the shipped accounts' totals it started from, which is the proof
        # the delete took the account's module rows with it rather than leaving a phantom tally.
        assert after["counts"]["engineering"]["total"] == SEED_MODULE_TOTALS["engineering"]
        assert after["counts"]["enterprise"]["total"] == SEED_MODULE_TOTALS["enterprise"]
        for table in (
            "identity_users",
            "user_security_profiles",
            "user_module_access",
            "user_directory_extras",
        ):
            assert runtime.connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user_id,)
            ).fetchone()[0] == 0, table
    finally:
        runtime.connection.close()


def test_admin_preferences_toggle_changes_what_add_accepts(tmp_path: Path) -> None:
    """p. 59 sets the rule (password must contain a minimum of eight characters,
    including one alphabetic and one numeric character) and ch. 14 printed p. 72 adds
    the starting state: the Enable password policy checkbox is marked by default, and
    password limitations are not put into effect until the box is marked."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        current = _json(
            _request(runtime.app, "GET", f"{BASE}/preferences", cookie=owner)[1]
        )
        # A project nobody has configured yet shows the printed marked default.
        assert current["password_policy_enabled"] is True

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences",
            body={**current, "expected_revision": current["revision"], "password_policy_enabled": True},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["password_policy_enabled"] is True

        # The Users list now reports the rule it will enforce.
        status, body = _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)
        assert _json(body)["password_policy"]["enabled"] is True

        # p. 75: a weak password on the Add dialog is refused.
        for weak in ("abc", "abcdefgh", "12345678"):
            status, body = _create(runtime, owner, login_name=f"weak.{len(weak)}", password=weak)
            assert status == 400, (weak, body[:300])
            payload = _json(body)
            assert payload["code"] == "USER_PASSWORD_REJECTED"
            assert payload["details"]["policy_enabled"] is True

        status, body = _create(runtime, owner, login_name="policy.ok", password="Passw0rd")
        assert status == 200, body[:400]
        user_id = _json(body)["user"]["user_id"]
        # The same rule judges a later Password entry (p. 59, p. 75).
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/password",
            body={"password": "nodigits"},
            cookie=owner,
        )
        assert status == 400, body[:400]
        assert _json(body)["code"] == "USER_PASSWORD_REJECTED"

        # Clearing the checkbox returns to the 1-20 character rule (p. 59).
        status, body = _request(
            runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner
        )
        assert status == 200, body[:400]
        refreshed = _json(
            _request(runtime.app, "GET", f"{BASE}/preferences", cookie=owner)[1]
        )
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences",
            body={**refreshed, "expected_revision": refreshed["revision"], "password_policy_enabled": False},
            cookie=owner,
        )
        assert status == 200, body[:400]
        status, body = _create(runtime, owner, login_name="short.pass", password="abc123")
        assert status == 200, body[:400]
        short_id = _json(body)["user"]["user_id"]

        # A payload that does not carry the checkbox leaves it unchanged (p. 59),
        # and once the test accounts are removed the list is back to the accounts the preview ships.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences",
            body={**_json(_request(runtime.app, "GET", f"{BASE}/preferences", cookie=owner)[1]),
                  "expected_revision": _json(
                      _request(runtime.app, "GET", f"{BASE}/preferences", cookie=owner)[1]
                  )["revision"],
                  "currency": "IRR"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["currency"] == "IRR"
        assert _json(body)["password_policy_enabled"] is False

        status, body = _request(
            runtime.app, "DELETE", f"{BASE}/users/{short_id}", cookie=owner
        )
        assert status == 200, body[:400]
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        ) == []
    finally:
        runtime.connection.close()


def test_the_confirmation_entry_is_enforced_over_http(tmp_path: Path) -> None:
    """The Add and Password dialogs type the credential twice (G57530-01 pp. 73,
    75; G57535-02 pp. 493, 495).

    Over the routes the window calls: a differing confirmation is refused with a
    stable code before the account exists, the refusal carries neither entry, and
    a matching confirmation writes. A request that names no confirmation is
    answered exactly as it was before this rule existed.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        baseline = _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])
        before = len(baseline["users"])

        status, body = _create(
            runtime, owner, login_name="confirm.bad", password_confirm="Temporary-2026x"
        )
        assert status == 400, body[:400]
        refused = _json(body)
        assert refused["code"] == "USER_PASSWORD_CONFIRM_MISMATCH", refused
        # The refusal describes the mismatch, it does not repeat the credential.
        assert b"Temporary-2026" not in body
        assert len(
            _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])["users"]
        ) == before

        # A blank second entry is an unanswered field, not an absent one.
        status, body = _create(
            runtime, owner, login_name="confirm.bad", password_confirm=""
        )
        assert status == 400, body[:400]
        assert _json(body)["code"] == "USER_PASSWORD_CONFIRM_MISMATCH"

        status, body = _create(
            runtime,
            owner,
            login_name="confirm.ok",
            password_confirm="Temporary-2026",
        )
        assert status == 200, body[:400]
        user_id = _json(body)["user"]["user_id"]
        assert len(
            _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])["users"]
        ) == before + 1

        stored = str(
            runtime.connection.execute(
                "SELECT password_hash FROM identity_users WHERE user_id = ?", (user_id,)
            ).fetchone()[0]
        )
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/password",
            body={"password": "Rotated-2026", "password_confirm": "Rotated-2026z"},
            cookie=owner,
        )
        assert status == 400, body[:400]
        assert _json(body)["code"] == "USER_PASSWORD_CONFIRM_MISMATCH"
        assert (
            str(
                runtime.connection.execute(
                    "SELECT password_hash FROM identity_users WHERE user_id = ?",
                    (user_id,),
                ).fetchone()[0]
            )
            == stored
        )

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/password",
            body={"password": "Rotated-2026", "password_confirm": "Rotated-2026"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["password_changed"] is True
        assert verify_password(
            "Rotated-2026",
            str(
                runtime.connection.execute(
                    "SELECT password_hash FROM identity_users WHERE user_id = ?",
                    (user_id,),
                ).fetchone()[0]
            ),
        )

        status, body = _request(
            runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner
        )
        assert status == 200, body[:400]
        assert len(
            _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])["users"]
        ) == before
    finally:
        runtime.connection.close()


def test_owner_account_is_out_of_reach_of_every_route(tmp_path: Path) -> None:
    """Product-owner constraint, proven at the HTTP boundary.

    The deployed Preview holds one account whose ``roles_json`` contains
    ``global_admin``; that row reproduces it. None of the Users routes may change
    or remove it - not its name, email, status, password, modules, profile, and
    not even its existence - and the request must not get far enough to report a
    secondary rule it also broke.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        status, body = _create(runtime, owner, login_name="holder", email="holder@example.com")
        assert status == 200, body[:400]
        user_id = _json(body)["user"]["user_id"]
        tenant_id = runtime.connection.execute(
            "SELECT tenant_id FROM identity_users WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
        runtime.connection.execute(
            "UPDATE identity_users SET roles_json = '[\"global_admin\"]',"
            " username = 'GLOBAL_ADMIN', display_name = 'Platform Owner'"
            " WHERE user_id = ?",
            (user_id,),
        )
        runtime.connection.commit()

        attempts = [
            ("PUT", f"{BASE}/users/{user_id}", {"personal_name": "Renamed Owner"}),
            ("PUT", f"{BASE}/users/{user_id}", {"email": "attacker@example.com"}),
            ("PUT", f"{BASE}/users/{user_id}", {"status": "inactive"}),
            ("PUT", f"{BASE}/users/{user_id}", {"resource_all_access": False}),
            ("PUT", f"{BASE}/users/{user_id}/password", {"password": "AttackerPass1"}),
            ("PUT", f"{BASE}/users/{user_id}/modules", {"modules": []}),
            ("PUT", f"{BASE}/users/{user_id}/profiles", {"scope": "global", "profile_id": "sp-global-read-only"}),
            ("PUT", f"{BASE}/users/{user_id}/profiles", {"scope": "global", "remove": True}),
            ("DELETE", f"{BASE}/users/{user_id}", None),
        ]
        for method, path, payload in attempts:
            status, body = _request(
                runtime.app, method, path, body=payload, cookie=owner
            )
            assert status == 403, (method, path, body[:300])
            refused = _json(body)
            assert refused["code"] == "GLOBAL_ADMIN_PROTECTED", (method, path)
            assert refused["details"]["user_id"] == user_id

        # Nothing changed, and the list still marks the row as untouchable.
        row = runtime.connection.execute(
            "SELECT display_name, email, active, roles_json FROM identity_users"
            " WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        assert [str(value) for value in row] == [
            "Platform Owner",
            "holder@example.com",
            "1",
            '["global_admin"]',
        ]
        listed = _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])
        # The reproduction row is the only untouchable one. The accounts the preview ships are
        # ordinary ones - no demo persona holds the owner token - so every row a reviewer sees
        # here is an account the window is allowed to manage.
        assert [user["protected"] for user in listed["users"] if user["user_id"] == user_id] == [True]
        assert [
            user["protected"] for user in listed["users"] if user["user_id"] in SEED_IDS
        ] == [False] * len(SEED_IDS)
        assert len(listed["users"]) == len(SEED_IDS) + 1
        # The owner-role persona can still administer everyone else (p. 60).
        status, body = _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)
        assert _json(body)["can_edit_users"] is True

        # Clean up the reproduction row through the direct store, since no route
        # is allowed to delete it - which is the point of the invariant.
        runtime.connection.execute(
            "DELETE FROM user_security_profiles WHERE user_id = ?", (user_id,)
        )
        runtime.connection.execute(
            "DELETE FROM user_module_access WHERE user_id = ?", (user_id,)
        )
        runtime.connection.execute(
            "DELETE FROM user_directory_extras WHERE user_id = ?", (user_id,)
        )
        runtime.connection.execute(
            "DELETE FROM identity_users WHERE user_id = ?", (user_id,)
        )
        runtime.connection.commit()
        assert tenant_id
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        ) == []
    finally:
        runtime.connection.close()


def test_a_plain_administrator_cannot_create_accounts(tmp_path: Path) -> None:
    """Reads stay inside the administration scope; writes need the privilege the
    guide names on p. 63 (Add/Edit/Delete Users) on top of project administration."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        status, body = _request(runtime.app, "GET", f"{BASE}/users", cookie=viewer)
        assert status == 200, body[:400]
        data = _json(body)
        assert data["can_edit_users"] is False
        assert data["current_user_id"] == DEMO_USERS_BY_ROLE["viewer"].user_id

        for method, path, payload in [
            ("POST", f"{BASE}/users", {"login_name": "nope", "personal_name": "Nope", "password": "Nope-2026"}),
            ("DELETE", f"{BASE}/users/usr-missing", None),
            ("PUT", f"{BASE}/users/usr-missing/modules", {"modules": ["engineering"]}),
        ]:
            status, body = _request(
                runtime.app, method, path, body=payload, cookie=viewer
            )
            assert status == 403, (method, path, body[:300])
            assert _json(body)["code"] == "ADMIN_PERMISSION_DENIED"
    finally:
        runtime.connection.close()


def test_validation_and_unknown_ids_answer_with_the_mapped_codes(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        status, body = _create(runtime, owner, login_name="", personal_name="No Login")
        assert status == 400, body[:400]
        assert _json(body)["code"] == "USER_LOGIN_NAME_INVALID"

        status, body = _create(runtime, owner, login_name="bad email", personal_name="Spaces")
        assert status == 400, body[:400]
        assert _json(body)["code"] == "USER_LOGIN_NAME_INVALID"

        status, body = _create(runtime, owner, login_name="not.an.email", email="nope")
        assert status == 400, body[:400]
        assert _json(body)["code"] == "USER_EMAIL_INVALID"

        status, body = _create(runtime, owner, login_name="known.login", personal_name="First")
        assert status == 200, body[:400]
        user_id = _json(body)["user"]["user_id"]

        # p. 59: the login name identifies the account, so it cannot be reused.
        status, body = _create(runtime, owner, login_name="KNOWN.LOGIN", personal_name="Second")
        assert status == 409, body[:400]
        assert _json(body)["code"] == "USER_LOGIN_NAME_TAKEN"

        status, body = _request(runtime.app, "GET", f"{BASE}/users?q=known", cookie=owner)
        assert [user["login_name"] for user in _json(body)["users"]] == ["known.login"]
        # Add without Module Access grants nothing (p. 60: the checkboxes decide). The demo
        # accounts keep their own grants, so the filter is measured on the account this test added.
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users?module=engineering", cookie=owner)[1]
        ) == []
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/modules",
            body={"modules": ["engineering"]},
            cookie=owner,
        )
        assert status == 200, body[:400]
        status, body = _request(runtime.app, "GET", f"{BASE}/users?module=engineering", cookie=owner)
        assert _created_logins(body) == ["known.login"]
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users?module=enterprise", cookie=owner)[1]
        ) == []

        status, body = _request(
            runtime.app, "PUT", f"{BASE}/users/usr-none", body={"personal_name": "Ghost"}, cookie=owner
        )
        assert status == 404, body[:400]
        assert _json(body)["code"] == "USER_NOT_FOUND"

        # The Count dialog is a read, and it survives an empty filter.
        status, body = _request(runtime.app, "GET", f"{BASE}/users?status=nonsense", cookie=owner)
        assert status == 200, body[:400]

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}",
            body={"resource_nodes": ["r1", "r2", "r3", "r4", "r5", "r6"]},
            cookie=owner,
        )
        assert status == 400, body[:400]
        assert _json(body)["code"] == "USER_RESOURCE_NODES_LIMIT"

        status, body = _request(
            runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner
        )
        assert status == 200, body[:400]
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        ) == []
    finally:
        runtime.connection.close()


DESK = DEMO_USERS_BY_ROLE["admin"]


def test_only_an_admin_superuser_maintains_an_admin_superuser_over_http(
    tmp_path: Path,
) -> None:
    """G57530-01 p. 60 at the HTTP boundary (G57535-02 p. 480).

    "Only an Admin Superuser can add, edit, or delete Admin Superusers or change
    an Admin Superuser's password." The administrator below is deliberately an
    account that passes the p. 63 Add/Edit/Delete Users gate through the
    project_admin bridge, so the 403 can only come from the profile-bound rule on
    p. 60 and not from a missing privilege. The platform owner then performs the
    same request and succeeds, which is the owner invariant (D-44) proven rather
    than assumed. Every account this cycle creates is deleted again.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        status, body = _create(
            runtime, owner, login_name="super.one", personal_name="Super One"
        )
        assert status == 200, body[:400]
        super_id = _json(body)["user"]["user_id"]
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{super_id}/profiles",
            body={"scope": "global", "profile_id": "sp-global-admin-superuser"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        before = _json(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        )["users"]

        desk = runtime.sessions.create(DESK).session_id
        for method, path, payload in [
            ("PUT", f"{BASE}/users/{super_id}", {"personal_name": "Renamed By Desk"}),
            ("PUT", f"{BASE}/users/{super_id}/password", {"password": "Desk-Reset-1"}),
            ("PUT", f"{BASE}/users/{super_id}/modules", {"modules": []}),
            ("DELETE", f"{BASE}/users/{super_id}", None),
        ]:
            status, body = _request(
                runtime.app, method, path, body=payload, cookie=desk
            )
            assert status == 403, (method, path, body[:300])
            refused = _json(body)
            assert refused["code"] == "ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED", (
                method,
                path,
            )
            assert refused["details"]["user_id"] == super_id
            assert refused["details"]["actor_user_id"] == DESK.user_id
            # The desk persona is the same identity the owner leg signs in with,
            # minus the owner role, so the 403 can only come from the p. 60 rule.
            assert DESK.user_id == OWNER.user_id
        # The four attempts moved nothing: same display name, same active flag,
        # same stored credential, same module rows, same profile rows.
        assert _json(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        )["users"] == before

        # The owner may, because nothing in Administration restricts the owner.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{super_id}",
            body={"personal_name": "Renamed By Owner"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["user"]["personal_name"] == "Renamed By Owner"

        # Back to the accounts the preview itself ships, which is where the cycle started.
        for user_id in (super_id,):
            status, body = _request(
                runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner
            )
            assert status == 200, (user_id, body[:300])
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        ) == []
    finally:
        runtime.connection.close()


def test_a_project_profile_keyed_on_an_obs_element_over_http(tmp_path: Path) -> None:
    """G57530-01 pp. 60, 77 at the HTTP boundary.

    "When you assign a project profile to a user, you also associate the project
    profile with an OBS element/responsible manager", and the procedure is
    "Double-click the OBS element/responsible manager whose project information you
    want to allow the user to access ... Double-click the Security Profile field,
    then select a profile" (p. 77, steps 4-5). The element itself is created
    through the route that owns it (:file:`/api/projects/<p>/p6/obs-nodes`), so the
    assignment is answered against real OBS data rather than a fixture, and an
    element that does not exist is answered as a missing referent (404) rather than
    as a malformed request. The node is left behind deliberately: the Administration
    window has no delete verb for OBS elements, and the database is this test's own
    temporary file. The account is deleted again, as every account here is.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        status, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{PROJECT}/p6/obs-nodes",
            body={"obs_id": "obs-http-alpha", "code": "OBS-HTTP-ALPHA",
                  "name": "HTTP Engineering"},
            cookie=owner,
        )
        assert status == 200, (status, body[:400])
        assert _json(body)["obs_node"]["obs_id"] == "obs-http-alpha"

        status, body = _create(
            runtime, owner, login_name="obs.assigned", personal_name="OBS Assigned"
        )
        assert status == 200, body[:400]
        user_id = _json(body)["user"]["user_id"]

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "project",
                "obs_id": "obs-http-alpha",
                "profile_id": "sp-project-manager-project",
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        assigned = _json(body)
        assert assigned["obs_id"] == "obs-http-alpha"
        assert assigned["obs_element"]["name"] == "HTTP Engineering"
        assert isinstance(assigned["governs_projects"], list)
        assert "project.schedule_projects" in assigned["effective_privileges"]

        listed = _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])
        row = next(u for u in listed["users"] if u["user_id"] == user_id)
        assert row["obs_project_profiles"] == [
            {"obs_id": "obs-http-alpha", "profile_id": "sp-project-manager-project"}
        ]
        # The element row is a second key, not a rename of the project one: the
        # per-project list stays empty because no project row was written.
        assert row["project_profiles"] == []

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "project",
                "obs_id": "obs-never-created",
                "profile_id": "sp-project-manager-project",
            },
            cookie=owner,
        )
        assert status == 404, (status, body[:300])
        refused = _json(body)
        assert refused["code"] == "OBS_ELEMENT_NOT_FOUND"
        assert refused["details"]["obs_id"] == "obs-never-created"
        after = _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])
        assert next(u for u in after["users"] if u["user_id"] == user_id) == row

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "project",
                "obs_id": "obs-http-alpha",
                "profile_id": "sp-project-manager-project",
                "remove": True,
            },
            cookie=owner,
        )
        assert status == 200, body[:300]
        cleared = _json(_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1])
        assert next(
            u for u in cleared["users"] if u["user_id"] == user_id
        )["obs_project_profiles"] == []

        status, body = _request(
            runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner
        )
        assert status == 200, body[:300]
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        ) == []
    finally:
        runtime.connection.close()


def test_the_project_access_tab_reads_back_over_http(tmp_path: Path) -> None:
    """G57530-01 pp. 59, 60, 75, 77, 78 at the HTTP boundary.

    "On the Project Access tab, click Assign to assign the user to an OBS element
    (responsible manager), then select an existing project security profile" (p. 59,
    step 5), and "To remove the user's current access to project information
    associated with a specific responsible manager, select the manager, then click
    Remove" (p. 75, step 4). The tab is read through
    ``GET {ADMIN}/users/<id>/project-access``, against the same composition the
    deployed Preview runs, so the row the guide describes - element, responsible
    manager, profile, and the projects the element governs (p. 60) - is checked as the
    answer an operator would see, not as a store query. The element is created through
    the route that owns it, and the project names it at creation time, which is
    Chapter 10's order (p. 84: "Set up the EPS structure and select the responsible
    manager (OBS name) ... Assign a project profile to the user"). Every account is
    deleted again and the list is confirmed empty; the element and the project stay in
    the file, because the Administration window has no delete verb for either and the
    database is this test's own temporary file.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id

        status, body = _create(
            runtime, owner, login_name="pa.manager", personal_name="Parisa Manager"
        )
        assert status == 200, body[:400]
        manager_id = _json(body)["user"]["user_id"]
        status, body = _create(
            runtime, owner, login_name="pa.planner", personal_name="Payam Planner"
        )
        assert status == 200, body[:400]
        user_id = _json(body)["user"]["user_id"]

        # p. 77, step 4: the Assign button double-clicks an element that exists.
        status, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{PROJECT}/p6/obs-nodes",
            body={
                "obs_id": "obs-tab-alpha",
                "code": "OBS-TAB-ALPHA",
                "name": "Tab Engineering",
                "manager_user_id": manager_id,
            },
            cookie=owner,
        )
        assert status == 200, (status, body[:400])

        # p. 60: the projects that name the element are the width of the row.
        status, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            body={
                "project_id": "PRJ-TAB-ALPHA",
                "name": "Tab Scope",
                "obs_id": "obs-tab-alpha",
            },
            cookie=owner,
        )
        assert status in (200, 201), (status, body[:400])

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "project",
                "obs_id": "obs-tab-alpha",
                "profile_id": "sp-project-manager-project",
            },
            cookie=owner,
        )
        assert status == 200, body[:400]

        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/users/{user_id}/project-access",
            cookie=owner,
        )
        assert status == 200, body[:400]
        tab = _json(body)
        assert tab["contract_version"] == "p6-administration-api.v1"
        assert tab["user"]["personal_name"] == "Payam Planner"
        assert [row["obs_id"] for row in tab["rows"]] == ["obs-tab-alpha"]
        row = tab["rows"][0]
        assert row["element"]["name"] == "Tab Engineering"
        assert row["page"] == 75
        # The manager label on the row is the account record, not a typed string.
        assert row["responsible_manager"] == {
            "user_id": manager_id,
            "personal_name": "Parisa Manager",
        }
        assert row["profile"]["profile_id"] == "sp-project-manager-project"
        assert row["governs_projects"] == [
            {"project_id": "PRJ-TAB-ALPHA", "name": "Tab Scope"}
        ]
        assert tab["access"]["mode"] == "project-profiles"
        assert tab["access"]["accessible_projects"] == ["PRJ-TAB-ALPHA"]
        assert "obs-tab-alpha" not in [
            item["obs_id"] for item in tab["elements_without_a_row"]
        ]

        # p. 78: "unless a user's global profile is Admin Superuser, a user cannot
        # access project information without a project profile" - so the profile, once
        # applied, is reported as reaching every project (p. 61).
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={"scope": "global", "profile_id": "sp-global-admin-superuser"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        widened = _json(
            _request(
                runtime.app,
                "GET",
                f"{BASE}/users/{user_id}/project-access",
                cookie=owner,
            )[1]
        )
        assert widened["access"]["mode"] == "all-projects"
        assert widened["access"]["reason"] == "admin-superuser"
        assert widened["access"]["all_projects"] is True
        assert "PRJ-TAB-ALPHA" in widened["access"]["accessible_projects"]
        # The row is a fact about assignments, so it stays listed under the exception.
        assert [item["obs_id"] for item in widened["rows"]] == ["obs-tab-alpha"]

        # p. 75, step 4: Remove takes the manager out of the tab again.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "project",
                "obs_id": "obs-tab-alpha",
                "profile_id": "sp-project-manager-project",
                "remove": True,
            },
            cookie=owner,
        )
        assert status == 200, body[:300]
        cleared = _json(
            _request(
                runtime.app,
                "GET",
                f"{BASE}/users/{user_id}/project-access",
                cookie=owner,
            )[1]
        )
        assert cleared["rows"] == []
        assert "obs-tab-alpha" in [
            item["obs_id"] for item in cleared["elements_without_a_row"]
        ]
        # The element row is gone, but p. 78's exception still stands on its own: an
        # Admin Superuser with no Project Access row reaches every project.
        assert cleared["access"]["mode"] == "all-projects"
        assert "PRJ-TAB-ALPHA" in cleared["access"]["accessible_projects"]

        # Take the global profile away as well and the same tab has to answer with the
        # other half of p. 78: "a user cannot access project information without a
        # project profile".
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={
                "scope": "global",
                "profile_id": "sp-global-admin-superuser",
                "remove": True,
            },
            cookie=owner,
        )
        assert status == 200, body[:300]
        bare = _json(
            _request(
                runtime.app,
                "GET",
                f"{BASE}/users/{user_id}/project-access",
                cookie=owner,
            )[1]
        )
        assert bare["rows"] == []
        assert bare["access"] == {
            "mode": "no-project-profile",
            "reason": "no-assigned-row",
            "help_page": 78,
            "decision": "",
            "all_projects": False,
            "accessible_projects": [],
            "project_count": 0,
        }

        # An account the window has never heard of is a missing referent, not an empty
        # tab (p. 73 opens the window on an existing user).
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/users/usr-never-created/project-access",
            cookie=owner,
        )
        assert status == 404, (status, body[:300])
        assert _json(body)["code"] == "USER_NOT_FOUND"

        for account in (user_id, manager_id):
            assert (
                _request(runtime.app, "DELETE", f"{BASE}/users/{account}", cookie=owner)[0]
                == 200
            )
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        ) == []
    finally:
        runtime.connection.close()


def test_the_platform_owner_keeps_full_access_with_no_security_profile_row(
    tmp_path: Path,
) -> None:
    """D-44 witnessed rather than assumed: the owner needs no grant of its own.

    Every write path in Administration is named by a security-profile privilege,
    and Admin Superuser maintenance additionally demands an Admin Superuser
    *profile* on the actor (G57530-01 p. 60). The preview store opens with no rows
    in ``user_security_profiles`` for anybody, so this test pins that the platform
    owner's full access cannot come from such a row: it walks Add, the Admin
    Superuser global profile, rename, password reset, Module Access, the Project
    Access tab and Delete, and re-counts the rows the owner itself holds after every phase.
    The read of the Security Profiles dialog answers ``assigned_profile_ids: []``
    and ``effective_privileges: []`` for the owner while still reporting
    ``can_edit_users: true`` - the owner exception, not a hidden grant. The same
    identity minus ``global_admin``, with the same zero rows, is refused on the
    superuser path, which is what keeps the owner leg a witness instead of a
    tautology.
    """

    def owner_rows() -> int:
        return runtime.connection.execute(
            "SELECT count(*) FROM user_security_profiles WHERE user_id = ?",
            (OWNER.user_id,),
        ).fetchone()[0]

    def total_rows() -> int:
        return runtime.connection.execute(
            "SELECT count(*) FROM user_security_profiles"
        ).fetchone()[0]

    def rows_for(user_id: str) -> list[tuple[str, str]]:
        return runtime.connection.execute(
            "SELECT scope, profile_id FROM user_security_profiles"
            " WHERE user_id = ? ORDER BY scope, profile_id",
            (user_id,),
        ).fetchall()

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        assert owner_rows() == 0
        assert total_rows() == 0

        # The Security Profiles dialog: no profile applied to the actor, yet the
        # write privileges are theirs.
        status, body = _request(runtime.app, "GET", f"{BASE}/security-profiles", cookie=owner)
        assert status == 200, body[:400]
        view = _json(body)
        assert view["assigned_profile_ids"] == []
        # Invariant 1 of the profile module: the owner holds every privilege of
        # the scope unconditionally, so with no row of its own the answer is still
        # the whole catalogue - it cannot come from a grant.
        assert sorted(view["effective_privileges"]) == sorted(
            privilege["key"] for privilege in view["privileges"]
        )
        assert "global.add_edit_delete_users" in view["effective_privileges"]
        assert "global.add_edit_delete_security_profiles" in view["effective_privileges"]
        assert view["can_edit_users"] is True
        assert view["can_edit_security_profiles"] is True

        # Add a plain account and open the Project Access tab on it (p. 75).
        status, body = _create(
            runtime, owner, login_name="g4.member", personal_name="G4 Member"
        )
        assert status == 200, body[:400]
        member_id = _json(body)["user"]["user_id"]
        status, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            body={"project_id": "PRJ-G4-ACCESS", "name": "Owner Without Profile"},
            cookie=owner,
        )
        assert status in (200, 201), body[:400]
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{member_id}/project-access",
            body={"project_id": "PRJ-G4-ACCESS"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assigned = _json(body)
        assert assigned["action"] == "assigned"
        assert member_id in assigned["members"]
        # No parallel membership truth: the route wrote the very store the
        # project gate reads, and Remove takes it away again (p. 75 step 4).
        assert member_id in runtime.store.member_ids(
            PREVIEW_TENANT_ID, "PRJ-G4-ACCESS"
        )
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/users/{member_id}/project-access",
            body={"project_id": "PRJ-G4-ACCESS"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert member_id not in runtime.store.member_ids(
            PREVIEW_TENANT_ID, "PRJ-G4-ACCESS"
        )
        # The tab itself still reads for an administrator who holds no profile.
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/users/{member_id}/project-access",
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert owner_rows() == 0, "the access writes must not grant the actor a profile"

        # Now the path that a normal administrator may only walk from an Admin
        # Superuser profile: create one, then maintain it.
        status, body = _create(
            runtime, owner, login_name="g4.super", personal_name="G4 Super"
        )
        assert status == 200, body[:400]
        super_id = _json(body)["user"]["user_id"]
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{super_id}/profiles",
            body={"scope": "global", "profile_id": "sp-global-admin-superuser"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["user"]["global_profile_id"] == "sp-global-admin-superuser"
        # Every row in the store was written *about* another account: Add applied
        # the scope's default global profile to the new member (p. 74: "when you
        # create new users, they are automatically assigned the default global
        # profile"), and the superuser row is the one just assigned. The owner has
        # none of its own, which is exactly the state D-44 protects.
        assert rows_for(super_id) == [("global", "sp-global-admin-superuser")]
        assert rows_for(member_id) == [("global", "sp-global-read-only")]
        assert owner_rows() == 0
        assert total_rows() == 2

        for method, path, payload in [
            ("PUT", f"{BASE}/users/{super_id}", {"personal_name": "Renamed By Owner"}),
            ("PUT", f"{BASE}/users/{super_id}/password", {"password": "Owner-Reset-1"}),
            ("PUT", f"{BASE}/users/{super_id}/modules", {"modules": ["engineering"]}),
            (
                "PUT",
                f"{BASE}/users/{super_id}/project-access",
                {"project_id": "PRJ-G4-ACCESS"},
            ),
        ]:
            status, body = _request(
                runtime.app, method, path, body=payload, cookie=owner
            )
            assert status == 200, (method, path, body[:300])
            assert owner_rows() == 0

        # Same identity, same zero rows, no ``global_admin``: the profile-bound rule
        # bites, so the owner result above came from the owner exception.
        desk = runtime.sessions.create(DESK).session_id
        assert (
            runtime.connection.execute(
                "SELECT count(*) FROM user_security_profiles WHERE user_id = ?",
                (DESK.user_id,),
            ).fetchone()[0]
            == 0
        )
        desk_view = _json(
            _request(runtime.app, "GET", f"{BASE}/security-profiles", cookie=desk)[1]
        )
        # Same identity, still no profile row: without ``global_admin`` the
        # privileges come from the scope's default profile only (p. 74), which is
        # strictly less than the owner's unconditional catalogue above.
        assert desk_view["assigned_profile_ids"] == []
        assert set(desk_view["effective_privileges"]) < set(view["effective_privileges"])
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{super_id}",
            body={"personal_name": "Renamed By Desk"},
            cookie=desk,
        )
        assert status == 403, body[:300]
        refused = _json(body)
        assert refused["code"] == "ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED"
        assert refused["details"]["actor_user_id"] == DESK.user_id

        # The owner deletes both accounts again, still without a profile row.
        for account in (member_id, super_id):
            status, body = _request(
                runtime.app, "DELETE", f"{BASE}/users/{account}", cookie=owner
            )
            assert status == 200, (account, body[:300])
        assert _created_logins(
            _request(runtime.app, "GET", f"{BASE}/users", cookie=owner)[1]
        ) == []
        assert owner_rows() == 0
        # The directory accounts are gone; the profile rows leave with them, so
        # the store returns to the no-profile state this test started from.
        assert rows_for(member_id) == []
        assert rows_for(super_id) == []
        assert total_rows() == 0
    finally:
        runtime.connection.close()
