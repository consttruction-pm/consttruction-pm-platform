"""G57530-01 §4 Admin Preferences: view is open, editing belongs to the named box.

Authority, quoted from the guide archived in this repository
(docs/reference/help/administration-v26):

* p.36: "While all users can view these settings, a user must have special
  security privileges to edit them. There are two types of settings:
  Administrative Preferences and Administrative Categories."
* p.66: "Edit Admin Preferences option - Determines whether the profile will enable
  users to modify administrative preferences as defined in the Admin Preferences
  dialog box."
* p.61: "Add/Edit/Delete Categories option - Determines whether the profile will
  enable users to modify administrative categories as defined in the Admin
  Categories dialog box", and p.45 edits the WBS category name on that dialog's WBS
  Category tab.

CUBI keeps the WBS category display name on the preferences row
(src/construction_pm/administration_persistence.py:297), so the last scenario here
applies both boxes at the one route instead of inventing a third answer.

Accounts and profiles are created through the Administration routes and deleted
again before each test returns; no real credential is involved (preview sessions
are opaque server-held tokens and the password field only satisfies the create
form on p.76).
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"

PASSWORD = "Pref-2026-Test-1"  # a throwaway test password, never the owner's
PREFERENCES_PRIVILEGE = "global.edit_admin_preferences"
CATEGORIES_PRIVILEGE = "global.add_edit_delete_categories"
READ_ONLY_PROFILE = "sp-global-read-only"

# The deployed Preview owner holds ``global_admin``; the preview composition has no
# such demo persona, so that identity is composed here (tests/
# test_privilege_gates_http.py does the same).
OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(status: int, body: bytes):
    assert status == 200, body[:400]
    return json.loads(body)


def _read_preferences(app, cookie: str) -> dict:
    return _json(*_request(app, "GET", f"{BASE}/preferences", cookie=cookie))


def _write_preferences(app, cookie: str, **overrides) -> tuple[int, bytes]:
    preferences = _read_preferences(app, cookie)
    payload = {
        "currency": preferences["currency"],
        "unit_of_measure": preferences["unit_of_measure"],
        "date_display": preferences["date_display"],
        "decimal_places": preferences["decimal_places"],
        "fiscal_year_start_month": preferences["fiscal_year_start_month"],
        "wbs_category_name": preferences["wbs_category_name"],
        "expected_revision": preferences["revision"],
    }
    payload.update(overrides)
    return _request(app, "PUT", f"{BASE}/preferences", body=payload, cookie=cookie)


def _global_profiles(app, cookie: str) -> list[str]:
    payload = _json(
        *_request(app, "GET", f"{BASE}/security-profiles?scope=global", cookie=cookie)
    )
    return sorted(profile["profile_id"] for profile in payload["profiles"])


def _create_profile(app, owner: str, *, name: str, privileges: list[str]) -> str:
    profile_id = _json(
        *_request(
            app,
            "POST",
            f"{BASE}/security-profiles",
            body={"scope": "global", "name": name, "privileges": privileges},
            cookie=owner,
        )
    )["profile"]["profile_id"]
    return str(profile_id)


def _assign_profile(app, owner: str, user_id: str, profile_id: str) -> None:
    assert (
        _request(
            app,
            "PUT",
            f"{BASE}/users/{user_id}/profiles",
            body={"scope": "global", "profile_id": profile_id},
            cookie=owner,
        )[0]
        == 200
    )


def _gate_account(
    runtime, owner: str, login_name: str, *, roles: frozenset[str]
) -> tuple[str, str]:
    """Add an account through Admin > Users, give it membership, sign it in."""

    created = _json(
        *_request(
            runtime.app,
            "POST",
            f"{BASE}/users",
            body={
                "login_name": login_name,
                "personal_name": f"Preferences {login_name}",
                "password": PASSWORD,
                "modules": ["engineering"],
            },
            cookie=owner,
        )
    )["user"]
    user_id = str(created["user_id"])
    # p.76: the new account inherits the shipped default profile, which switches the
    # coarse-role bridge off for it.
    assert created["global_profile_id"] == READ_ONLY_PROFILE, created
    # Project membership has no Administration route in CUBI yet, so this one row is
    # written through the preview store; everything asserted after it is HTTP.
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    cookie = runtime.sessions.create(
        DemoUser(user_id, "Preferences Gate", "کاربر آزمون", "planner", roles)
    ).session_id
    return user_id, cookie


def _assert_denied(status: int, body: bytes, label: str) -> None:
    assert status == 403, (label, body[:300])
    assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED", (label, body[:300])


def _cleanup(runtime, owner: str, user_id: str, profile_ids: list[str]) -> None:
    assert _request(runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner)[0] == 200
    for profile_id in profile_ids:
        assert (
            _request(
                runtime.app, "DELETE", f"{BASE}/security-profiles/{profile_id}",
                cookie=owner,
            )[0]
            == 200
        )
    assert "preferences-gate" not in [
        user["login_name"]
        for user in _json(*_request(runtime.app, "GET", f"{BASE}/users", cookie=owner))["users"]
    ]


def test_preferences_reads_are_open_and_writes_need_the_named_box(
    tmp_path: Path,
) -> None:
    """§4 p.36: everyone views the settings; only Edit Admin Preferences edits them."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        profiles_before = _global_profiles(runtime.app, owner)

        # The shipped administrator has no profile assigned, so the coarse-role
        # bridge keeps its write path: the gate adds no regression for it.
        assert _write_preferences(runtime.app, admin, decimal_places=3)[0] == 200

        user_id, client = _gate_account(
            runtime, owner, "preferences-gate", roles=frozenset({"project_admin"})
        )

        # "all users can view these settings" - and this account can, at the full
        # dialog shape, while it cannot save a single field.
        readable = _read_preferences(runtime.app, client)
        assert readable["wbs_category_name"] == "Project Phase", readable
        assert readable["contract_version"] == "p6-administration-api.v1"
        _assert_denied(
            *_write_preferences(runtime.app, client, decimal_places=2), "preferences-write"
        )
        # The stored row is untouched, so the refusal is the privilege's answer.
        assert _read_preferences(runtime.app, admin)["decimal_places"] == 3

        granted = _create_profile(
            runtime.app, owner, name="Preferences Writer",
            privileges=[PREFERENCES_PRIVILEGE],
        )
        _assign_profile(runtime.app, owner, user_id, granted)
        saved = _json(*_write_preferences(runtime.app, client, decimal_places=2))
        assert saved["decimal_places"] == 2, saved
        assert saved["revision"] == readable["revision"] + 1

        # Clear the box: the same account is locked out of writing again.
        _assign_profile(runtime.app, owner, user_id, READ_ONLY_PROFILE)
        _assert_denied(
            *_write_preferences(runtime.app, client, decimal_places=1), "preferences-clear"
        )

        # The owner is never restricted by a profile (p.67 Admin Superuser holds
        # every global privilege).
        owner_id, owner_client = _gate_account(
            runtime,
            owner,
            "preferences-owner",
            roles=frozenset({"global_admin", "project_admin"}),
        )
        assert _write_preferences(runtime.app, owner_client, decimal_places=2)[0] == 200
        assert (
            _request(runtime.app, "DELETE", f"{BASE}/users/{owner_id}", cookie=owner)[0]
            == 200
        )

        _cleanup(runtime, owner, user_id, [granted])
        assert _global_profiles(runtime.app, owner) == profiles_before
    finally:
        runtime.close()


def test_wbs_category_rename_additionally_needs_the_categories_box(
    tmp_path: Path,
) -> None:
    """pp.45/61: renaming the WBS category is an Admin Categories action."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        profiles_before = _global_profiles(runtime.app, owner)
        user_id, client = _gate_account(
            runtime, owner, "preferences-gate", roles=frozenset({"project_admin"})
        )

        preferences_only = _create_profile(
            runtime.app, owner, name="Preferences Only",
            privileges=[PREFERENCES_PRIVILEGE],
        )
        _assign_profile(runtime.app, owner, user_id, preferences_only)

        # An ordinary preference save is inside this box...
        assert _write_preferences(runtime.app, client, decimal_places=2)[0] == 200
        # ...while the same route renaming the WBS category is not: p.45 puts that
        # rename on the Admin Categories dialog, so p.61's box decides it.
        _assert_denied(
            *_write_preferences(runtime.app, client, wbs_category_name="Project Stage"),
            "wbs-rename",
        )
        assert _read_preferences(runtime.app, client)["wbs_category_name"] == "Project Phase"

        both = _create_profile(
            runtime.app, owner, name="Preferences And Categories",
            privileges=[PREFERENCES_PRIVILEGE, CATEGORIES_PRIVILEGE],
        )
        _assign_profile(runtime.app, owner, user_id, both)
        renamed = _json(
            *_write_preferences(runtime.app, client, wbs_category_name="Project Stage")
        )
        assert renamed["wbs_category_name"] == "Project Stage", renamed

        # The §5 tab follows the rename, which is why the categories box governs it.
        tabs = _json(*_request(runtime.app, "GET", f"{BASE}/categories", cookie=client))
        wbs = next(tab for tab in tabs["tabs"] if tab["code"] == "wbs_category")
        assert wbs["en"] == "Project Stage", wbs

        _cleanup(runtime, owner, user_id, [preferences_only, both])
        assert _global_profiles(runtime.app, owner) == profiles_before
    finally:
        runtime.close()
