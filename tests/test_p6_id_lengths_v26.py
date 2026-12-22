"""The Admin Preferences ID Lengths tab, applied to the six codes it names.

Authority, quoted from the documents archived in this repository:

* G57530-01 §4 p. 39, "Define maximum ID lengths (P6 Professional Only)":
  "Click the ID Lengths tab, then specify the number of characters each code may
  have. Valid values are 1-40.", with the Note "If you change the maximum number of
  characters in a code length, your change only applies when you add new codes or
  edit existing codes."
* G57535-02 p. 608, "ID Lengths tab - Admin Preferences dialog box": "The ID Lengths
  tab enables you to specify the maximum number of characters for codes, from 1 to
  40", then six fields - Project ID, WBS Code, Resource ID, Activity ID, Cost
  Account ID and Role ID maximum characters.

Before this file, CUBI had no administrative maximum at all: each master record
checked only that its identifier was present (for example
src/construction_pm/activity_master_repository.py:62), and the preferences row had
no place to put the tab. Reading the tab back, refusing a value outside 1-40, and
refusing a code that is longer than the stored maximum on the next add or edit are
all driven here over the shipped preview composition, so a green run means the
written value is the value the write paths obey.

Each scenario runs on its own freshly created preview database
(``open_preview_runtime(..., reset=True)``), so nothing a test adds can leak into
another; the accounts and profiles the gate scenario creates are still deleted
through the Administration routes and the preferences row is restored before it
returns.  Passwords here are throwaway test values, never the owner's.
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
ADMIN = f"/api/projects/{PROJECT}/administration"
P6 = f"/api/projects/{PROJECT}/p6"

# G57535-02 p. 608, in the order the tab lists them.
DOCUMENTED_FIELDS = (
    "project_id",
    "wbs_code",
    "resource_id",
    "activity_id",
    "cost_account_id",
    "role_id",
)

PASSWORD = "IdLen-2026-Test-1"  # throwaway, never the owner's
PREFERENCES_PRIVILEGE = "global.edit_admin_preferences"
READ_ONLY_PROFILE = "sp-global-read-only"

OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)

# A separate account id so the exemption scenario below never shares a user row with
# the project-administrator persona the other scenarios sign in as.
PLATFORM_OWNER = DemoUser(
    "idl-platform-owner",
    "Platform owner",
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


def _payload(status: int, body: bytes) -> dict:
    assert status == 200, body[:400]
    return _json(body)


def _read(app, cookie: str) -> dict:
    status, body = _request(app, "GET", f"{ADMIN}/preferences", cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _set_tab(app, cookie: str, **lengths) -> tuple[int, bytes]:
    """Save the preferences row with the ID Lengths tab set to ``lengths``."""

    current = _read(app, cookie)
    tab = dict(current["id_lengths"])
    tab.update(lengths)
    return _request(
        app,
        "PUT",
        f"{ADMIN}/preferences",
        body={
            "currency": current["currency"],
            "unit_of_measure": current["unit_of_measure"],
            "date_display": current["date_display"],
            "decimal_places": current["decimal_places"],
            "fiscal_year_start_month": current["fiscal_year_start_month"],
            "wbs_category_name": current["wbs_category_name"],
            "password_policy_enabled": current["password_policy_enabled"],
            "view_currency": current.get("view_currency", ""),
            "id_lengths": tab,
            "expected_revision": current["revision"],
        },
        cookie=cookie,
    )


def _tab(app, cookie: str) -> dict:
    return _read(app, cookie)["id_lengths"]


def _post(path: str, app, cookie: str, body: dict):
    return _request(app, "POST", path, body=body, cookie=cookie)


# Every seeded preview project already owns its project root (the register allows
# one, and a second add answers WBS_PROJECT_ROOT_ALREADY_EXISTS), so activities
# are filed under that root and the WBS scenarios add children to it.  An
# activity without a node is refused outright (activity_master_repository.py:410).
ROOT_WBS = "WBS-RPS-ROOT"


def _activity(app, cookie: str, activity_id: str, **extra):
    extra.setdefault("wbs_id", ROOT_WBS)
    return _post(
        f"{P6}/activities",
        app,
        cookie,
        {
            "activity_id": activity_id,
            "name": f"Activity {activity_id}",
            "duration_value": "5",
            "duration_unit": "working-day",
            **extra,
        },
    )


def _wbs(app, cookie: str, wbs_id: str):
    """A child node under the seeded root: id and code are both typed here."""

    return _post(
        f"{P6}/wbs",
        app,
        cookie,
        {
            "wbs_id": wbs_id,
            "parent_kind": "wbs",
            "parent_wbs_id": ROOT_WBS,
            "code": wbs_id,
            "name": f"WBS {wbs_id}",
            "sequence_number": 1,
        },
    )


def _resource(app, cookie: str, resource_id: str):
    return _post(
        f"{P6}/resources",
        app,
        cookie,
        {"resource_id": resource_id, "name": f"Resource {resource_id}", "resource_type": "labor"},
    )


def _role(app, cookie: str, role_id: str):
    return _post(
        f"{P6}/roles", app, cookie, {"role_id": role_id, "name": f"Role {role_id}"}
    )


def _cost_account(app, cookie: str, account_id: str):
    return _post(
        f"{P6}/cost-accounts",
        app,
        cookie,
        {"account_id": account_id, "name": f"Cost account {account_id}"},
    )


def _code(body: bytes) -> str:
    return str(_json(body).get("code", ""))


# --------------------------------------------------------------------- the tab
def test_the_id_lengths_tab_lists_the_six_documented_codes(tmp_path: Path) -> None:
    """G57535-02 p. 608 names exactly six fields, and none of them existed."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        tab = _tab(runtime.app, admin.session_id)
        assert sorted(tab) == sorted(DOCUMENTED_FIELDS), tab
        # No shipped number is documented, so an unset tab keeps the widest length
        # the dialog accepts and today's behaviour (presence checked, not length).
        assert set(tab.values()) == {40}, tab

        # The tab is one row of the revision-guarded preferences record.
        before = _read(runtime.app, admin.session_id)["revision"]
        status, body = _set_tab(runtime.app, admin.session_id, activity_id=12)
        assert status == 200, body[:400]
        saved = _tab(runtime.app, admin.session_id)
        assert saved["activity_id"] == 12 and saved["project_id"] == 40, saved
        assert _read(runtime.app, admin.session_id)["revision"] == before + 1
    finally:
        runtime.close()


def test_the_tab_refuses_what_the_dialog_does_not_offer(tmp_path: Path) -> None:
    """p. 39: "Valid values are 1-40", and the tab has no seventh field."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cases = [
            ({"activity_id": 0}, "ADMIN_ID_LENGTH_OUT_OF_RANGE"),
            ({"activity_id": 41}, "ADMIN_ID_LENGTH_OUT_OF_RANGE"),
            ({"project_id": -1}, "ADMIN_ID_LENGTH_OUT_OF_RANGE"),
            ({"role_id": "8"}, "INVALID_ADMIN_ID_LENGTH"),
            ({"wbs_code": True}, "INVALID_ADMIN_ID_LENGTH"),
            ({"cost_account_id": None}, "INVALID_ADMIN_ID_LENGTH"),
            ({"resource_id": 1.5}, "INVALID_ADMIN_ID_LENGTH"),
            ({"obs_id": 5}, "UNKNOWN_ADMIN_ID_LENGTH_FIELD"),
        ]
        for tab, expected in cases:
            status, body = _set_tab(runtime.app, admin.session_id, **tab)
            assert status == 400, (tab, status, body[:300])
            assert _code(body) == expected, (tab, body[:300])
        # Nothing was written: the row still carries the widest tab, and the
        # rejected saves did not even burn a revision.
        assert set(_tab(runtime.app, admin.session_id).values()) == {40}

        # 1 and 40 are inside the dialog, so they are accepted.
        assert _set_tab(runtime.app, admin.session_id, activity_id=1)[0] == 200
        assert _tab(runtime.app, admin.session_id)["activity_id"] == 1
    finally:
        runtime.close()


def test_a_payload_that_omits_the_tab_keeps_the_stored_maximum(tmp_path: Path) -> None:
    """The Note's "only applies when you add or edit" means an untouched tab stays."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _set_tab(runtime.app, admin.session_id, activity_id=3)[0] == 200
        current = _read(runtime.app, admin.session_id)
        status, body = _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/preferences",
            body={
                "currency": current["currency"],
                "unit_of_measure": current["unit_of_measure"],
                "date_display": current["date_display"],
                "decimal_places": current["decimal_places"],
                "fiscal_year_start_month": current["fiscal_year_start_month"],
                "wbs_category_name": "Project Phase",
                "expected_revision": current["revision"],
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        assert _tab(runtime.app, admin.session_id)["activity_id"] == 3
    finally:
        runtime.close()


# ------------------------------------------------------------------ enforcement
def test_a_saved_maximum_bounds_the_next_activity_id_added(tmp_path: Path) -> None:
    """Activity ID maximum characters, applied when the code is added."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _set_tab(runtime.app, admin.session_id, activity_id=4)[0] == 200

        status, body = _activity(runtime.app, admin.session_id, "A-TOO-LONG")
        assert status == 400, body[:300]
        assert _code(body) == "ACTIVITY_ID_TOO_LONG", body[:300]
        listed = _payload(*_request(runtime.app, "GET", f"{P6}/activities", cookie=admin.session_id))
        assert "A-TOO-LONG" not in {
            item["activity"]["activity_id"] for item in listed["activities"]
        }

        # Four characters fits the same tab, so the refusal is the length.
        status, body = _activity(runtime.app, admin.session_id, "A444")
        assert status in (200, 201), body[:300]

        # Raising the maximum is enough; no restart, because the tab is read live.
        assert _set_tab(runtime.app, admin.session_id, activity_id=40)[0] == 200
        status, body = _activity(runtime.app, admin.session_id, "A-TOO-LONG")
        assert status in (200, 201), body[:300]
    finally:
        runtime.close()


def test_each_code_kind_follows_its_own_maximum(tmp_path: Path) -> None:
    """The tab has six fields, so lowering one must not move the others."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _set_tab(
            runtime.app,
            admin.session_id,
            wbs_code=3,
            resource_id=4,
            role_id=4,
            cost_account_id=3,
        )[0] == 200

        refusals = [
            ("wbs", _wbs(runtime.app, admin.session_id, "WBS-LONG"), "WBS_CODE_TOO_LONG"),
            (
                "resource",
                _resource(runtime.app, admin.session_id, "RES-LONG"),
                "RESOURCE_ID_TOO_LONG",
            ),
            ("role", _role(runtime.app, admin.session_id, "ROLE-LONG"), "ROLE_ID_TOO_LONG"),
            (
                "cost_account",
                _cost_account(runtime.app, admin.session_id, "CA-LONG"),
                "COST_ACCOUNT_ID_TOO_LONG",
            ),
        ]
        for label, (status, body), expected in refusals:
            assert status == 400, (label, status, body[:300])
            assert _code(body) == expected, (label, body[:300])

        fits = [
            ("wbs", _wbs(runtime.app, admin.session_id, "WB1")),
            ("resource", _resource(runtime.app, admin.session_id, "RES1")),
            ("role", _role(runtime.app, admin.session_id, "ROL1")),
            ("cost_account", _cost_account(runtime.app, admin.session_id, "CA1")),
            # Activity ID was left at 40 by the same save.
            ("activity", _activity(runtime.app, admin.session_id, "A-MUCH-LONGER")),
        ]
        for label, (status, body) in fits:
            assert status in (200, 201), (label, status, body[:300])
    finally:
        runtime.close()


def test_the_project_id_field_is_stored_yet_scoped_to_its_project(
    tmp_path: Path,
) -> None:
    """The sixth field of the tab is stored and range-checked, and its scope is
    the open half of the row: the guide's dialog is database-wide, while CUBI
    keys Admin Preferences on (tenant, project), so a project that does not
    exist yet has no tab to read.  Recorded for the owner as a scoping decision
    rather than papered over with a guard that can only ever see 40.

    The field does bound a write now - the reflection create reads the source's
    tab and refuses a new project ID that is longer than it, in
    ``tests/test_admin_preferences_limit_pages_v26.py`` - and what stays open is
    the create from the register, which has no row to consult yet.

    The assertions below are what the shipped code does today: the value
    persists on the project it was set for, an out-of-range value is refused,
    and a new project starts from the widest tab.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _set_tab(runtime.app, admin.session_id, project_id=6)[0] == 200
        assert _tab(runtime.app, admin.session_id)["project_id"] == 6

        # 1-40 is the whole dialog ("Valid values are 1-40", p. 39).
        status, body = _set_tab(runtime.app, admin.session_id, project_id=41)
        assert status == 400, body[:300]
        assert _code(body) == "ADMIN_ID_LENGTH_OUT_OF_RANGE", body[:300]
        assert _tab(runtime.app, admin.session_id)["project_id"] == 6

        status, body = _post(
            "/api/projects",
            runtime.app,
            admin.session_id,
            {"project_id": "PRJ-LONGER", "name": "Past the stored maximum"},
        )
        assert status in (200, 201), body[:300]
        # POST /api/projects answers with the opened project context.
        new_project = _json(body)["context"]["project_id"]
        assert new_project == "PRJ-LONGER"
        # The new project carries the widest tab, not the one just stored: the
        # row is keyed per project.  This is the gap, written down as a test.
        status, body = _request(
            runtime.app,
            "GET",
            f"/api/projects/{new_project}/administration/preferences",
            cookie=admin.session_id,
        )
        assert status == 200, body[:300]
        assert _json(body)["id_lengths"]["project_id"] == 40, body[:300]
        assert _tab(runtime.app, admin.session_id)["project_id"] == 6
    finally:
        runtime.close()


def test_a_lowered_maximum_blocks_the_next_edit_of_an_existing_code(
    tmp_path: Path,
) -> None:
    """The Note: the change applies when existing codes are edited, not before."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _activity(runtime.app, admin.session_id, "A-LONG-ID")
        assert status in (200, 201), body[:300]
        stored = _json(body)["activity"]["activity_id"]
        revision = _json(body)["activity"]["record_revision"]

        assert _set_tab(runtime.app, admin.session_id, activity_id=3)[0] == 200

        # The stored code is untouched: the register still lists it in full.
        listed = _payload(*_request(runtime.app, "GET", f"{P6}/activities", cookie=admin.session_id))
        assert stored in {
            item["activity"]["activity_id"] for item in listed["activities"]
        }

        # An edit of any kind is refused while the code exceeds the tab.
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{P6}/activities/{stored}",
            body={
                "name": "Renamed under a tighter tab",
                "duration_value": "6",
                "duration_unit": "working-day",
                "expected_revision": revision,
            },
            cookie=admin.session_id,
        )
        assert status == 400, body[:300]
        assert _code(body) == "ACTIVITY_ID_TOO_LONG", body[:300]
        still = _payload(
            *_request(runtime.app, "GET", f"{P6}/activities/{stored}", cookie=admin.session_id)
        )["activity"]
        assert still["name"] != "Renamed under a tighter tab", still

        # Widening the tab again restores the edit; nothing had to be recreated.
        assert _set_tab(runtime.app, admin.session_id, activity_id=40)[0] == 200
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{P6}/activities/{stored}",
            body={
                "name": "Renamed once the tab fits",
                "duration_value": "6",
                "duration_unit": "working-day",
                "expected_revision": revision,
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:300]
        assert _json(body)["activity"]["name"] == "Renamed once the tab fits"
    finally:
        runtime.close()


# ------------------------------------------------- the owner is never restricted
def test_the_platform_owner_account_is_not_restricted_by_a_stored_maximum(
    tmp_path: Path,
) -> None:
    """Owner instruction 2026-12-06: no ceiling blocks that one account.

    p. 39's maximum is an application-wide parameter the administrator sets, and the
    owner's instruction keeps the owner's own account unrestricted by it. The
    exemption is the account and not a rank - an enterprise administrator and every
    ordinary role still follow the stored maximum - and it cannot be granted from a
    payload: ``owner_exempt`` is an actor view, so the tab keeps reporting the
    maximum that is actually in force for everybody else.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        enterprise = runtime.sessions.create(DEMO_USERS_BY_ROLE["enterprise"]).session_id
        owner = runtime.sessions.create(PLATFORM_OWNER).session_id
        assert _set_tab(runtime.app, admin, activity_id=4)[0] == 200

        # The project administrator wrote the maximum and is bound by it.
        status, body = _activity(runtime.app, admin, "A-TOO-LONG")
        assert status == 400, body[:300]
        assert _code(body) == "ACTIVITY_ID_TOO_LONG", body[:300]

        # The enterprise tier is a rank, not the account owner: same refusal.
        status, body = _activity(runtime.app, enterprise, "A-TOO-LONG")
        assert status == 400, body[:300]
        assert _code(body) == "ACTIVITY_ID_TOO_LONG", body[:300]

        # The owner account writes the same identifier under the same stored maximum.
        status, body = _activity(runtime.app, owner, "A-TOO-LONG")
        assert status in (200, 201), body[:300]

        # Nothing about the tab changed because of it, and nothing can be injected
        # into it: the exemption is not a thirteenth field of the dialog.
        assert _tab(runtime.app, owner)["activity_id"] == 4, _tab(runtime.app, owner)
        assert "owner_exempt" not in _tab(runtime.app, owner)
        status, body = _set_tab(runtime.app, admin, owner_exempt=True)
        assert status == 400, body[:300]
        assert _code(body) == "UNKNOWN_ADMIN_ID_LENGTH_FIELD", body[:300]
    finally:
        runtime.close()


# ------------------------------------------------------------------------ gate
def test_edit_admin_preferences_is_the_box_that_changes_the_tab(
    tmp_path: Path,
) -> None:
    """p. 36: all users may view the settings, only the box may edit them."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    owner = runtime.sessions.create(OWNER).session_id
    user_id = ""
    profile_ids: list[str] = []
    try:
        created = _payload(
            *_request(
                runtime.app,
                "POST",
                f"{ADMIN}/users",
                body={
                    "login_name": "idlengths-gate",
                    "personal_name": "ID Lengths Gate",
                    "password": PASSWORD,
                    "modules": ["engineering"],
                },
                cookie=owner,
            )
        )["user"]
        user_id = str(created["user_id"])
        assert created["global_profile_id"] == READ_ONLY_PROFILE, created
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
        # An account that may open the project but holds no global profile box:
        # p. 36 says "all users can view these settings, a user must have special
        # security privileges to edit them", so the read below has to stay open
        # and only the write is gated.
        member = runtime.sessions.create(
            DemoUser(user_id, "Gate", "کاربر آزمون", "planner", frozenset({"project_admin"}))
        ).session_id

        # Reading the tab stays open (p. 36).
        assert set(_tab(runtime.app, member).values()) == {40}

        status, body = _set_tab(runtime.app, member, activity_id=5)
        assert status == 403, body[:300]
        assert _code(body) == "ADMIN_PERMISSION_DENIED", body[:300]
        assert _tab(runtime.app, owner)["activity_id"] == 40

        profile_ids.append(
            str(
                _payload(
                    *_request(
                        runtime.app,
                        "POST",
                        f"{ADMIN}/security-profiles",
                        body={
                            "scope": "global",
                            "name": "IdLengths Editor",
                            "privileges": [PREFERENCES_PRIVILEGE],
                        },
                        cookie=owner,
                    )
                )["profile"]["profile_id"]
            )
        )
        assert (
            _request(
                runtime.app,
                "PUT",
                f"{ADMIN}/users/{user_id}/profiles",
                body={"scope": "global", "profile_id": profile_ids[0]},
                cookie=owner,
            )[0]
            == 200
        )
        status, body = _set_tab(runtime.app, member, activity_id=5)
        assert status == 200, body[:300]
        assert _tab(runtime.app, owner)["activity_id"] == 5

        assert (
            _request(
                runtime.app,
                "PUT",
                f"{ADMIN}/users/{user_id}/profiles",
                body={"scope": "global", "profile_id": profile_ids[0], "remove": True},
                cookie=owner,
            )[0]
            == 200
        )
        status, body = _set_tab(runtime.app, member, activity_id=9)
        assert status == 403, body[:300]
        assert _tab(runtime.app, owner)["activity_id"] == 5

        # The platform owner is never restricted by a profile box.
        assert _set_tab(runtime.app, owner, activity_id=40)[0] == 200
    finally:
        if user_id:
            status, body = _request(
                runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner
            )
            assert status == 200, (status, body[:300])
        for profile_id in profile_ids:
            status, body = _request(
                runtime.app,
                "DELETE",
                f"{ADMIN}/security-profiles/{profile_id}",
                cookie=owner,
            )
            assert status == 200, (status, body[:300])
        users = _payload(*_request(runtime.app, "GET", f"{ADMIN}/users", cookie=owner))["users"]
        assert "idlengths-gate" not in [user["login_name"] for user in users]
        profiles = _payload(
            *_request(runtime.app, "GET", f"{ADMIN}/security-profiles?scope=global", cookie=owner)
        )["profiles"]
        assert "IdLengths Editor" not in [profile["name"] for profile in profiles]
        runtime.close()
