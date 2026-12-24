"""G57530-01 §5 p. 43, at the route: who the served write path actually admits.

Row 96's browser witness (`apps/web/e2e/admin-privilege-v26.mjs`) walks the two
identities the served preview can sign in as - "Project administrator" and "Viewer" -
and records what the page paints and what the wire answers for them. That leaves the
decisive slot empty by construction: `/preview/login` accepts only the six demo tokens
(`construction_pm/preview/server.py:547-598`), so no browser can hold a coarse role the
administration scope refuses together with a global profile that carries the
Add/Edit/Delete Categories box. `tests/test_admin_categories_v26.py:691-818` proved the
opposite pairing - an administrator holding the coarse role, denied until the box is
ticked, allowed after it, denied again when it clears. Nothing has asked the third
question, which is what this file answers: does the box alone open §5?

It does not. Every measured answer below came out of a run of this file, and the two
asymmetries it pins are the row's finding rather than its decoration:

  - an account with the planner role, project membership, and a profile whose own
    ``effective_privileges`` lists both §5-relevant boxes, is refused 403
    ``ADMIN_PERMISSION_DENIED`` on create, rename, move, delete and the preferences
    write. Help p. 43 states the privilege as *the* requirement, so the guide is
    necessary-but-not-sufficient here: the administration scope check runs too, and the
    read that publishes the privilege list is the one place the page can look that says
    otherwise;
  - the refusal also sits *between* two validations rather than ahead of them. Naming a
    revision is required before the privilege is consulted (400), the revision's value is
    checked after it (403 for the Viewer where the same stale write answers 409 for the
    administrator), and the ``Idempotency-Key`` is checked after it too (403 for the
    Viewer's keyed create where a keyless administrator create answers 400). One
    consequence is booked rather than pursued: a malformed body refuses 403 for an
    identity that may not send it, so that identity never learns the payload was also
    invalid.

Every leg runs over ``open_preview_runtime``, on its own throwaway database, through
WSGI environments exactly as the browser sends them: no direct store access except the
one project-membership row the docstring of ``_gate_account`` in the sibling file
explains, no production write, and no platform-owner session beyond the composition
that file already uses to mint a test profile.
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
GRID = f"{BASE}/categories"
DICT = f"{BASE}/dictionaries"
PREFS = f"{BASE}/preferences"
USERS = f"{BASE}/users"
PROFILES = f"{BASE}/security-profiles"

CATEGORIES_PRIVILEGE = "global.add_edit_delete_categories"
PREFERENCES_PRIVILEGE = "global.edit_admin_preferences"
READ_ONLY_PROFILE = "sp-global-read-only"
PASSWORD = "Priv-2026-Test-1"  # a throwaway test password, never the owner's

# The deployed Preview owner holds ``global_admin``; the preview composition has no such
# demo persona, so it is composed the way tests/test_admin_categories_v26.py:598 does.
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
    headers: dict[str, str] | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    route_path, _, raw_query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route_path,
        "QUERY_STRING": raw_query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ[f"HTTP_{key.upper().replace('-', '_')}"] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(status: int, body: bytes):
    assert status == 200, body[:400]
    return json.loads(body)


def _answer(status: int, body: bytes) -> dict:
    payload = json.loads(body)
    assert payload["code"] == "ADMIN_PERMISSION_DENIED", payload
    # The refusal the browser can localise, and the two fields that tell it not to retry:
    # `error_dto`'s category chose the 403 and then disappeared, so this envelope is all
    # the dialog receives.
    assert payload["message_key"] == "error.authorization.denied", payload
    assert payload["retryable"] is False, payload
    assert payload["available_actions"] == [], payload
    return payload


def _invalid(status: int, body: bytes) -> dict:
    payload = json.loads(body)
    assert status == 400, (status, payload)
    assert payload["message_key"] == "error.request.invalid", payload
    return payload


def _seed(app, admin: str, entry_id: str, sequence: int) -> None:
    assert _request(
        app, "POST", DICT,
        body={
            "dictionary_code": "baseline_type", "entry_id": entry_id,
            "label": f"Row 96 {entry_id}", "sequence": sequence, "is_active": True,
            "idempotency_key": f"row96-seed-{entry_id}",
        },
        cookie=admin,
    )[0] == 200


def _grid(app, cookie: str) -> list[tuple[str, int, str]]:
    payload = _json(*_request(app, "GET", f"{GRID}/baseline_type", cookie=cookie))
    return [(row["entry_id"], row["revision"], row["updated_by"]) for row in payload["rows"]]


def test_anonymous_calls_reach_the_session_gate_before_any_privilege(tmp_path: Path) -> None:
    """p. 43's "all users" is a signed-in population: the routes hold no anonymous read."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        for label, (status, body) in (
            ("tabs", _request(runtime.app, "GET", GRID)),
            ("grid", _request(runtime.app, "GET", f"{GRID}/baseline_type")),
            ("preferences", _request(runtime.app, "GET", PREFS)),
            ("create", _request(runtime.app, "POST", DICT, body={
                "dictionary_code": "baseline_type", "entry_id": "ANON-1", "label": "anonymous",
                "sequence": 1, "is_active": True, "idempotency_key": "row96-anon"})),
            ("session", _request(runtime.app, "GET", "/api/session")),
        ):
            assert status == 401, (label, status, body[:200])
            payload = json.loads(body)
            assert payload["code"] == "SESSION_REQUIRED", (label, payload)
            assert payload["message_key"] == "error.session.required", (label, payload)
            # The identity gate is a different refusal from the privilege gate below, and the
            # browser cannot confuse them: no ADMIN_ code appears anywhere in this envelope.
            assert set(payload) == {"code", "retryable", "message_key", "available_actions"}, payload
        # And with no session at all, the store is the shipped one: nothing was readable, so
        # nothing was written.
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        assert _grid(runtime.app, admin) == [], "an anonymous call left a value behind"
    finally:
        runtime.close()


def test_the_viewer_denial_sits_between_two_validations(tmp_path: Path) -> None:
    """§5 p. 43 + §8 p. 61: the Viewer reads the tabs and cannot write any of them."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        _seed(runtime.app, admin, "R96-A", 1)
        _seed(runtime.app, admin, "R96-B", 2)
        before = _grid(runtime.app, admin)
        # A fresh value's revision is 1 whatever its sequence: the counter is per row and starts
        # with the row, so `sequence` below orders the grid and says nothing about revisions.
        assert before == [("R96-A", 1, "preview-admin"), ("R96-B", 1, "preview-admin")], before

        # The read half of the sentence, over values that exist.
        tabs = _json(*_request(runtime.app, "GET", GRID, cookie=viewer))
        assert [tab["code"] for tab in tabs["tabs"]][:3] == [
            "baseline_type", "expense_category", "wbs_category",
        ], tabs["tabs"]
        assert _grid(runtime.app, viewer) == before, "the Viewer's grid read answers something else"

        refusals = {
            # A create the Viewer sends *with* a key: 403 rather than the 400 the same
            # bodyless-key call draws for the administrator, so the key is not what refused it.
            "create": (
                "POST", DICT,
                {"dictionary_code": "baseline_type", "entry_id": "R96-V", "label": "viewer",
                 "sequence": 9, "is_active": True},
                {"Idempotency-Key": "row96-viewer-create"},
            ),
            "rename": (
                "PUT", f"{DICT}/baseline_type/R96-A",
                {"label": "renamed by the Viewer", "sequence": 1, "is_active": True,
                 "expected_revision": 1}, None,
            ),
            # The revision is wrong rather than missing, and 409 is what a writer hears here.
            "rename_stale": (
                "PUT", f"{DICT}/baseline_type/R96-A",
                {"label": "stale rename", "sequence": 1, "is_active": True,
                 "expected_revision": 9999}, None,
            ),
            # The route also accepts the revision in the query, and still refuses on identity.
            "rename_query_revision": (
                "PUT", f"{DICT}/baseline_type/R96-A?expected_revision=1",
                {"label": "query revision"}, None,
            ),
            "move": ("POST", f"{DICT}/baseline_type/R96-B/move", {"direction": "up"}, None),
            # A move body the service would reject outright still reads as a privilege answer.
            "move_junk": ("POST", f"{DICT}/baseline_type/R96-B/move", {"direction": "sideways"}, None),
            "delete": (
                "DELETE", f"{DICT}/baseline_type/R96-A", {"expected_revision": 1}, None),
            "delete_stale": (
                "DELETE", f"{DICT}/baseline_type/R96-A", {"expected_revision": 9999}, None),
            # p. 66's second box, in the shape the panel itself sends
            # (apps/web/src/workspace-administration.ts:3653).
            "preferences": ("PUT", PREFS, {"code_separator": "/", "expected_revision": 0}, None),
            "preferences_stale": (
                "PUT", PREFS, {"code_separator": "|", "expected_revision": 9999}, None),
        }
        codes = {}
        for label, (method, path, body, headers) in refusals.items():
            status, payload = _request(
                runtime.app, method, path, body=body, cookie=viewer, headers=headers)
            assert status == 403, (label, status, payload[:300])
            _answer(status, payload)
            codes[label] = 403

        # Ahead of the privilege: a verb that names no revision at all is unreadable, and the
        # route says so before it says who the caller is. Measured for all three writers.
        for label, call in (
            ("rename", ("PUT", f"{DICT}/baseline_type/R96-A", {"label": "no revision"})),
            ("delete", ("DELETE", f"{DICT}/baseline_type/R96-A", {})),
            ("preferences", ("PUT", PREFS, {"code_separator": "."})),
        ):
            method, path, body = call
            status, payload = _request(runtime.app, method, path, body=body, cookie=viewer)
            assert status == 400, (label, status, payload[:200])
            assert _invalid(status, payload)["code"] == "ADMIN_REQUEST_INVALID", (label, payload)

        # Behind the privilege: the same stale write the Viewer is refused for, the
        # administrator is *conflicted* on. Without this control the 403 above would only show
        # that revisions are checked after the privilege for one identity, not that the check
        # is reached at all.
        conflicted = _request(
            runtime.app, "DELETE", f"{DICT}/baseline_type/R96-A",
            body={"expected_revision": 9999}, cookie=admin)
        assert conflicted[0] == 409, conflicted[1][:300]
        assert json.loads(conflicted[1])["message_key"] == "error.admin.conflict", conflicted[1][:200]
        keyless = _request(runtime.app, "POST", DICT, body={
            "dictionary_code": "baseline_type", "entry_id": "R96-K", "label": "keyless",
            "sequence": 8, "is_active": True}, cookie=admin)
        assert keyless[0] == 400, keyless[1][:200]
        keyless_body = json.loads(keyless[1])
        assert keyless_body["code"] == "ADMIN_IDEMPOTENCY_KEY_REQUIRED", keyless_body

        # The consequence of refusing before validating values: an identity that may not write
        # cannot see that its payload was also wrong. `|` is no one's code separator.
        assert _request(runtime.app, "PUT", PREFS, body={
            "code_separator": "|", "expected_revision": 0}, cookie=viewer)[0] == 403
        hidden = _request(runtime.app, "PUT", PREFS, body={
            "code_separator": "|", "expected_revision": 0}, cookie=admin)
        assert hidden[0] == 400, hidden[1][:200]
        assert json.loads(hidden[1])["code"] == "INVALID_ADMIN_CURRENCY", hidden[1][:200]

        assert _grid(runtime.app, admin) == before, "a refusal changed the register"
        preferences = _json(*_request(runtime.app, "GET", PREFS, cookie=viewer))
        assert preferences["code_separator"] != "|", preferences
        history = _json(*_request(runtime.app, "GET", f"{BASE}/history", cookie=admin))
        mine = [event for event in history["events"] if "R96" in str(event["entity_id"])]
        assert {event["actor_id"] for event in mine} == {"preview-admin"}, mine
        assert {event["action"] for event in mine} == {"created"}, mine
    finally:
        runtime.close()


def test_the_categories_box_does_not_open_the_write_path_on_its_own(tmp_path: Path) -> None:
    """The slot no preview persona can occupy: a non-admin scope holding both boxes.

    `tests/test_admin_categories_v26.py:691-818` runs this pairing from the other side -
    the coarse role with no profile, denied until the box arrives. Read together, the two
    files are the served statement of p. 43: the privilege is required, and it is not
    enough, because the administration scope check is load-bearing beside it.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        profiles_before = sorted(
            profile["profile_id"]
            for profile in _json(
                *_request(runtime.app, "GET", f"{PROFILES}?scope=global", cookie=owner)
            )["profiles"]
        )
        _seed(runtime.app, admin, "BOX-A", 1)
        _seed(runtime.app, admin, "BOX-B", 2)

        status, body = _request(runtime.app, "POST", USERS, body={
            "login_name": "row96-planner", "personal_name": "Row 96 planner",
            "password": PASSWORD, "modules": ["engineering"]}, cookie=owner)
        assert status == 200, body[:300]
        created = json.loads(body)["user"]
        user_id = str(created["user_id"])
        # p. 76: a new account inherits the shipped read-only profile, which switches the
        # coarse-role bridge off for it. Everything below is that account's own HTTP.
        assert created["global_profile_id"] == READ_ONLY_PROFILE, created
        # Project membership has no Administration route in CUBI yet, so this one row is
        # written through the preview store, exactly as the sibling file does it.
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
        planner = runtime.sessions.create(
            DemoUser(user_id, "Row 96 planner", "برنامه‌ریز آزمون", "planner", frozenset({"planner"}))
        ).session_id

        status, body = _request(runtime.app, "POST", PROFILES, body={
            "scope": "global", "name": "Row 96 Both Boxes",
            "privileges": [CATEGORIES_PRIVILEGE, PREFERENCES_PRIVILEGE]}, cookie=owner)
        assert status == 200, body[:300]
        granted = str(json.loads(body)["profile"]["profile_id"])
        assert _request(runtime.app, "PUT", f"{USERS}/{user_id}/profiles", body={
            "scope": "global", "profile_id": granted}, cookie=owner)[0] == 200

        published = _json(
            *_request(runtime.app, "GET", f"{PROFILES}?scope=global", cookie=planner))
        assert sorted(published["effective_privileges"]) == sorted(
            [CATEGORIES_PRIVILEGE, PREFERENCES_PRIVILEGE]), published["effective_privileges"]
        assert granted in published["assigned_profile_ids"], published
        # The two flags §9's reads do publish agree with the coarse gate rather than with the
        # privilege list, which is why the client can only derive §5's read-only paint from the
        # role. There is no categories-write flag in any administration read at all.
        assert published["can_edit_users"] is False, published
        assert published["can_edit_security_profiles"] is False, published
        assert _json(*_request(runtime.app, "GET", USERS, cookie=planner))["can_edit_users"] is False

        # Reads open, as p. 43 says for every user; writes closed, which the box says should not be.
        assert _request(runtime.app, "GET", GRID, cookie=planner)[0] == 200
        assert _request(runtime.app, "GET", f"{GRID}/baseline_type", cookie=planner)[0] == 200
        for label, (method, path, payload) in (
            ("create", ("POST", DICT, {
                "dictionary_code": "baseline_type", "entry_id": "BOX-P", "label": "planner",
                "sequence": 9, "is_active": True})),
            ("rename", ("PUT", f"{DICT}/baseline_type/BOX-A", {
                "label": "planner rename", "sequence": 1, "is_active": True,
                "expected_revision": 1})),
            ("move", ("POST", f"{DICT}/baseline_type/BOX-B/move", {"direction": "up"})),
            ("delete", ("DELETE", f"{DICT}/baseline_type/BOX-A", {"expected_revision": 1})),
            ("preferences", ("PUT", PREFS, {"code_separator": "/", "expected_revision": 0})),
        ):
            status, body = _request(
                runtime.app, method, path, body=payload, cookie=planner,
                headers={"Idempotency-Key": f"row96-planner-{label}"} if label == "create" else None)
            assert status == 403, (label, status, body[:300])
            _answer(status, body)

        assert _grid(runtime.app, admin) == [
            ("BOX-A", 1, "preview-admin"), ("BOX-B", 1, "preview-admin"),
        ], "the granted profile's writes reached the store"

        assert _request(runtime.app, "DELETE", f"{USERS}/{user_id}", cookie=owner)[0] == 200
        assert _request(runtime.app, "DELETE", f"{PROFILES}/{granted}", cookie=owner)[0] == 200
        assert sorted(
            profile["profile_id"]
            for profile in _json(
                *_request(runtime.app, "GET", f"{PROFILES}?scope=global", cookie=owner)
            )["profiles"]
        ) == profiles_before
        assert "row96-planner" not in [
            user["login_name"]
            for user in _json(*_request(runtime.app, "GET", USERS, cookie=owner))["users"]
        ]
    finally:
        runtime.close()
