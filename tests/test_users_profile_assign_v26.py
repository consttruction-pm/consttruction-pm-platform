"""Row 93: the Users directory's assignment and maintenance routes, witnessed one layer below the page.

``apps/web/e2e/users-profile-assign-v26.mjs`` walks the served Users panel in Chromium - the Add control, the
list, the Global Access and Project Access halves, the Assign panel and its Remove button - and proves what the
page paints around each write. This file witnesses what a browser seated on a preview persona cannot: rows 90-92
booked that asymmetry (``docs/deploy/PRODUCTION_VERCEL.md``), because a persona has no directory row of its own,
so no served click can show a profile *applied* to the signed-in session. A minted account has one. So the legs
here drive the same routes the panel drives - ``POST/PUT/DELETE /administration/users``, ``…/users/<id>/profiles``,
``…/users/<id>/project-access``, ``…/password`` and ``…/modules`` - and assert the answer each one gave when read
off this composition.

Guide basis, quoted verbatim from Administration Guide G57530-01, Chapter 8:

    p. 59, "Setting up user security": "On the Project Access tab, click Assign to assign the user to an OBS
     element (responsible manager), then select an existing project security profile."

    p. 60, Security profiles: "When you assign a project profile to a user, you also associate the project
     profile with an OBS element/responsible manager." and "The user's access privileges, as defined in the
     project profile, will then apply only to those elements of the EPS that are assigned to the OBS
     element/responsible manager you selected."

    p. 61, Global profiles: "P6 Professional requires that all users have a global profile." and "You can assign
     the Admin Superuser profile to as many users as you like." and "Only an Admin Superuser can apply the Admin
     Superuser profile to a user."

    p. 60 and p. 68, the two sentences this row had to choose between: "Only an Admin Superuser can apply the
     Admin Superuser profile to a user. Any user with the Add/Edit/Delete Users privilege can apply the Project
     Superuser profile to a user." (p. 60, and p. 68's P6-Professional-connected paragraph: "You can apply the
     Project Superuser profile to as many users and for as many projects as you like.") against the stricter
     pair, each printed on its own page: p. 68's EPPM-connected paragraph, "Only an Admin Superuser can apply
     the Admin Superuser or Project Superuser profile to a user.", and p. 78's Tip, "Only an Admin Superuser can
     apply the Project Superuser profile to a user." The code follows the stricter pair, decision D-48, and leg
     :func:`test_the_project_superuser_row_meets_the_stricter_sentence_of_the_guide` witnesses that choice
     rather than arguing with it.

    p. 60: "Only an Admin Superuser can add, edit, or delete Admin Superusers or change an Admin Superuser's
     password." - the same sentence P6 Professional Help G57535-02 prints at PDF p. 480, which is the basis for
     every refusal in :func:`test_no_maintenance_verb_reaches_an_account_holding_the_admin_superuser_profile`.

    p. 78, "Change project profiles": "A user is not required to have a profile for every OBS element. However,
     unless a user's global profile is Admin Superuser, a user cannot access project information without a
     project profile."

Two of the readings below surprised the probe that produced them, and they are called out in comments rather
than smoothed over: the Add route that refuses a superuser grant still leaves its directory row behind holding no
global profile at all, and the Remove on the Global Access half does not clear the field but re-applies the
default.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DemoUser

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
SUPERUSER = "sp-global-admin-superuser"
PROJECT_SUPERUSER = "sp-project-superuser"
PORTFOLIO = "sp-portfolio-manager"
PROJECT_READ_ONLY = "sp-project-read-only"
GLOBAL_DEFAULT = "sp-global-read-only"
ENG = "CUBI-REF-001-OBS-ENG"
CONST = "CUBI-REF-001-OBS-CONST"
ELEMENT_NAME = "Engineering Manager"
OBS_ELEMENT_COUNT = 24  # measured: the seeded p6_obs_node table, and every elements_without_a_row list starts here

OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)
PERSONA = DemoUser(
    "preview-admin",
    "Project administrator",
    "مدیر پروژه",
    "admin",
    frozenset({"project_admin"}),
)
VIEWER = DemoUser("preview-viewer", "Viewer", "بیننده", "viewer", frozenset({"viewer"}))

PASSWORD = "Row-93-Test!"  # a throwaway test password, never a real credential


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
) -> tuple[int, dict]:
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
    status = int(str(captured["status"]).split(" ", 1)[0])
    try:
        return status, json.loads(chunks) if chunks else {}
    except json.JSONDecodeError:
        return status, {"_raw": chunks[:300].decode("utf-8", "replace")}


def _owner(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _persona(runtime) -> str:
    return runtime.sessions.create(PERSONA).session_id


def _mint(runtime, cookie: str, login_name: str, **extra) -> tuple[int, dict]:
    """POST Admin > Users > Add (p. 76) with the fields that dialog always sends.

    Row 92's probe learned that omitting ``password`` answers ``USER_PASSWORD_REJECTED`` /
    ``details.reason = PASSWORD_REQUIRED``; the dialog never makes that mistake and neither does this file.
    """

    body = {
        "login_name": login_name,
        "personal_name": f"Row 93 {login_name}",
        "password": PASSWORD,
        "modules": ["engineering"],
    }
    body.update(extra)
    return _request(runtime.app, "POST", f"{ADMIN}/users", body=body, cookie=cookie)


def _account(runtime, cookie: str, login_name: str, **extra) -> str:
    status, body = _mint(runtime, cookie, login_name, **extra)
    assert status == 200, body
    return str(body["user"]["user_id"])


def _assign(runtime, cookie: str, user_id: str, **fields):
    payload = {"scope": "project", "profile_id": PROJECT_READ_ONLY, "project_id": "", "obs_id": ""}
    payload.update(fields)
    return _request(
        runtime.app, "PUT", f"{ADMIN}/users/{user_id}/profiles", body=payload, cookie=cookie
    )


def _tab(runtime, cookie: str, user_id: str) -> tuple[int, dict]:
    return _request(runtime.app, "GET", f"{ADMIN}/users/{user_id}/project-access", cookie=cookie)


def _directory(runtime, cookie: str) -> tuple[int, dict]:
    return _request(runtime.app, "GET", f"{ADMIN}/users", cookie=cookie)


def _row_by_element(tab: dict, obs_id: str) -> dict | None:
    return next((row for row in tab.get("rows", []) if row["obs_id"] == obs_id), None)


def _error(body: dict) -> dict:
    return {key: body.get(key) for key in ("code", "details", "message_key")}


# --------------------------------------------------------------------------- #
# The Project Access half, written and read back (p. 59 step 5, pp. 60/75/77)
# --------------------------------------------------------------------------- #


def test_an_element_keyed_row_is_written_and_the_tab_reads_it_back(tmp_path: Path) -> None:
    """pp. 59/60/75/77: an assignment travels on the element, and the tab is the read model for it.

    The client's own comment on ``assignUserProfile`` says the route "accepts exactly one of ``project_id`` and
    ``obs_id``, so an element-keyed row travels in its own field", which is the shape measured here: an empty
    ``project_id`` with a real ``obs_id`` is the served Assign, and the answer is the row the tab then lists.
    """

    runtime = open_preview_runtime(tmp_path / "element-keyed-row.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.element")

        status, opening = _tab(runtime, persona, user_id)
        assert status == 200, opening
        assert opening["rows"] == [] and opening["project_rows"] == [], opening
        assert len(opening["elements_without_a_row"]) == OBS_ELEMENT_COUNT, len(opening["elements_without_a_row"])
        assert opening["access"] == {
            "mode": "no-project-profile", "reason": "no-assigned-row", "help_page": 78, "decision": "",
            "all_projects": False, "accessible_projects": [], "project_count": 0,
        }, opening["access"]

        status, answer = _assign(runtime, persona, user_id, obs_id=ENG)
        assert status == 200, answer
        assert answer["obs_id"] == ENG, answer
        assert answer["obs_element"]["name"] == ELEMENT_NAME, answer["obs_element"]
        assert answer["profile"]["profile_id"] == PROJECT_READ_ONLY, answer["profile"]
        assert answer["user"]["obs_project_profiles"] == [
            {"obs_id": ENG, "profile_id": PROJECT_READ_ONLY}
        ], answer["user"]
        assert answer["governs_projects"] == [], answer["governs_projects"]

        status, after = _tab(runtime, persona, user_id)
        assert status == 200, after
        row = _row_by_element(after, ENG)
        assert row is not None, after["rows"]
        assert row["element"]["name"] == ELEMENT_NAME, row
        assert row["element_missing"] is False, row
        assert row["profile"] == {
            "profile_id": PROJECT_READ_ONLY, "name": "Read Only", "is_builtin": False,
            "is_project_superuser": False,
        }, row["profile"]
        assert row["governs_projects"] == [], row
        # p. 75 is the tab's own printed citation, carried as server data and painted as "p. 75".
        assert row["page"] == 75, row
        assert len(after["elements_without_a_row"]) == OBS_ELEMENT_COUNT - 1, after["elements_without_a_row"]
        assert [e["obs_id"] for e in after["elements_without_a_row"]] == [
            e["obs_id"] for e in opening["elements_without_a_row"] if e["obs_id"] != ENG
        ], after["elements_without_a_row"]
        # p. 78's sentence read the other way: with a row the account does have project access.
        assert after["access"]["mode"] == "project-profiles", after["access"]
        assert after["access"]["reason"] == "assigned-rows", after["access"]
        assert after["access"]["help_page"] == 60, after["access"]

        # The served Remove on that row (p. 75 step 4: "select the manager, then click Remove").
        status, removed = _assign(
            runtime, persona, user_id, obs_id=ENG, profile_id="", remove=True
        )
        assert status == 200, removed
        assert removed["unassigned"] is True, removed
        status, final = _tab(runtime, persona, user_id)
        assert status == 200, final
        assert final["rows"] == [], final["rows"]
        assert len(final["elements_without_a_row"]) == OBS_ELEMENT_COUNT, final["elements_without_a_row"]
        assert final["access"]["mode"] == "no-project-profile", final["access"]
        assert final["access"]["help_page"] == 78, final["access"]
    finally:
        runtime.close()


def test_the_element_row_grants_what_the_seed_can_grant_and_no_more(tmp_path: Path) -> None:
    """The row's own reach is empty in this composition, and that is a booked limit rather than a passing claim.

    ``governs_projects`` is built from ``project_records``, whose third column is the project's own OBS element,
    and the probe read the seeded value for every one of the five projects: an empty string. The same walk read
    ``manager_user_id`` empty on all 24 ``p6_obs_node`` rows, which is why ``responsible_manager`` is the blank
    the served row paints ("—") instead of a name. So this row witnesses the *shape* of the grant and the tab's
    agreement with it, and cannot witness an EPS subtree actually being reached through an element.
    """

    runtime = open_preview_runtime(tmp_path / "element-reach.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.reach")
        status, answer = _assign(runtime, persona, user_id, obs_id=ENG)
        assert status == 200, answer
        assert answer["governs_projects"] == [], answer["governs_projects"]

        status, tab = _tab(runtime, persona, user_id)
        row = _row_by_element(tab, ENG)
        assert row["responsible_manager"] == {"user_id": "", "personal_name": ""}, row
        assert row["governs_projects"] == [], row
        assert tab["project_rows"] == [], tab["project_rows"]
        # The tab's summary agrees with the rows it lists: one row, and no project reached through it by name.
        assert tab["access"]["mode"] == "project-profiles", tab["access"]
        assert tab["access"]["accessible_projects"] == [], tab["access"]
        assert tab["access"]["project_count"] == 0, tab["access"]
        assert tab["access"]["all_projects"] is False, tab["access"]
    finally:
        runtime.close()


def test_two_elements_are_two_rows_and_removing_one_leaves_the_other(tmp_path: Path) -> None:
    """p. 78: "A user is not required to have a profile for every OBS element."

    Per-element profiles are the point of the tab, so the second Assign must not overwrite the first, and the
    first Remove must leave the second row - and the grant - standing.
    """

    runtime = open_preview_runtime(tmp_path / "two-elements.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.two")
        for obs_id, profile in ((ENG, PROJECT_READ_ONLY), (CONST, PROJECT_READ_ONLY)):
            status, answer = _assign(runtime, persona, user_id, obs_id=obs_id, profile_id=profile)
            assert status == 200, answer
        status, tab = _tab(runtime, persona, user_id)
        # The store sorts element rows by ``obs_id`` (security_profiles.py:839 ``ORDER BY obs_id``), which is why
        # the served list puts Construction Manager (OBS code "4") above Engineering Manager (code "2"): the tab's
        # row order is alphabetical by element id, neither the assignment order nor the OBS tree order the
        # Assign panel walks. The domain legs of this surface happened to use ids that sorted the same way.
        assert [r["obs_id"] for r in tab["rows"]] == [CONST, ENG], tab["rows"]
        assert len(tab["elements_without_a_row"]) == OBS_ELEMENT_COUNT - 2, tab["elements_without_a_row"]

        status, removed = _assign(runtime, persona, user_id, obs_id=ENG, profile_id="", remove=True)
        assert status == 200, removed
        status, tab = _tab(runtime, persona, user_id)
        assert [r["obs_id"] for r in tab["rows"]] == [CONST], tab["rows"]
        assert len(tab["elements_without_a_row"]) == OBS_ELEMENT_COUNT - 1, tab["elements_without_a_row"]
        assert tab["access"]["mode"] == "project-profiles", tab["access"]
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The refusals the Assign panel can produce (pp. 60/78, plus the code's own shapes)
# --------------------------------------------------------------------------- #


def test_the_exactly_one_rule_answers_the_scope_code_naming_its_two_keys(tmp_path: Path) -> None:
    """Both keys, or neither: the route refuses with ``PROFILE_SCOPE_MISMATCH`` and names the keys, not the scope.

    The guide's basis is p. 60's "you also associate the project profile with an OBS element/responsible
    manager" - one key per row - but the code reuses the scope-mismatch code for the *cardinality* rule, so the
    ``details`` payload for these two refusals carries ``project_id``/``obs_id`` where the sibling leg's payload
    carries ``profile_id``/``expected``/``actual``. Booked as a code-shape divergence: a client that wanted to
    tell the operator which rule broke would have to read the details keys to find out.
    """

    runtime = open_preview_runtime(tmp_path / "exactly-one.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.one")

        status, both = _assign(runtime, persona, user_id, project_id=PROJECT, obs_id=ENG)
        assert status == 409, both
        assert _error(both) == {
            "code": "PROFILE_SCOPE_MISMATCH",
            "details": {"project_id": PROJECT, "obs_id": ENG},
            "message_key": "error.admin.conflict",
        }, _error(both)

        status, neither = _assign(runtime, persona, user_id)
        assert status == 409, neither
        assert _error(neither) == {
            "code": "PROFILE_SCOPE_MISMATCH",
            "details": {"project_id": "", "obs_id": ""},
            "message_key": "error.admin.conflict",
        }, _error(neither)

        # Neither refusal wrote anything, which is the half the status code alone does not prove.
        status, tab = _tab(runtime, persona, user_id)
        assert status == 200 and tab["rows"] == [], tab["rows"]
    finally:
        runtime.close()


def test_an_unknown_element_is_refused_before_any_row_is_written(tmp_path: Path) -> None:
    """p. 59 step 5 has the operator double-click an existing element, so an invented id is a 404, not a row."""

    runtime = open_preview_runtime(tmp_path / "unknown-element.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.unknown")
        status, body = _assign(runtime, persona, user_id, obs_id="obs-nope")
        assert status == 404, body
        assert body["code"] == "OBS_ELEMENT_NOT_FOUND", body
        assert body["message_key"] == "error.admin.not_found", body
        assert sorted(body["details"]) == ["obs_id", "tenant_id"], body["details"]
        assert body["retryable"] is False, body
        status, tab = _tab(runtime, persona, user_id)
        assert status == 200 and tab["rows"] == [], tab["rows"]
        assert len(tab["elements_without_a_row"]) == OBS_ELEMENT_COUNT, tab["elements_without_a_row"]

        # An unknown *subject* is the same shape one step earlier, naming only the account.
        status, body = _assign(runtime, persona, "usr-nope", obs_id=ENG)
        assert status == 404, body
        assert _error(body) == {
            "code": "USER_NOT_FOUND", "details": {"user_id": "usr-nope"},
            "message_key": "error.admin.not_found",
        }, _error(body)
    finally:
        runtime.close()


def test_a_profile_of_the_other_scope_is_refused_naming_the_scope_it_wanted(tmp_path: Path) -> None:
    """Both directions of the scope rule, and the refusal does say which scope the field wanted.

    Unlike the cardinality pair above, these payloads carry ``expected``/``actual``, so the client can name the
    mistake. p. 76 is the Global Access half ("select a global security profile") and pp. 77/78 the project half.
    """

    runtime = open_preview_runtime(tmp_path / "scope-mismatch.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.scope")

        status, body = _assign(
            runtime, persona, user_id, scope="global", profile_id=PROJECT_READ_ONLY
        )
        assert status == 409, body
        assert _error(body) == {
            "code": "PROFILE_SCOPE_MISMATCH",
            "details": {"profile_id": PROJECT_READ_ONLY, "expected": "global", "actual": "project"},
            "message_key": "error.admin.conflict",
        }, _error(body)

        status, body = _assign(runtime, persona, user_id, obs_id=ENG, profile_id=PORTFOLIO)
        assert status == 409, body
        assert _error(body) == {
            "code": "PROFILE_SCOPE_MISMATCH",
            "details": {"profile_id": PORTFOLIO, "expected": "project", "actual": "global"},
            "message_key": "error.admin.conflict",
        }, _error(body)

        status, tab = _tab(runtime, persona, user_id)
        assert status == 200 and tab["rows"] == [], tab["rows"]
    finally:
        runtime.close()


def test_removing_an_unassigned_element_row_is_answered_as_done(tmp_path: Path) -> None:
    """The Remove half is idempotent: 200 and ``unassigned``, on an element that never held a row.

    Measured rather than assumed, because the client paints Remove for whatever row is selected and a second
    click on a stale list is a real shape - the same click has to leave the tab where it already was.
    """

    runtime = open_preview_runtime(tmp_path / "remove-idempotent.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.idempotent")
        status, body = _assign(runtime, persona, user_id, obs_id=ENG, profile_id="", remove=True)
        assert status == 200, body
        assert body["unassigned"] is True, body
        status, tab = _tab(runtime, persona, user_id)
        assert status == 200 and tab["rows"] == [], tab["rows"]
        assert len(tab["elements_without_a_row"]) == OBS_ELEMENT_COUNT, tab["elements_without_a_row"]
    finally:
        runtime.close()


def test_removing_a_global_profile_falls_back_to_the_default_instead_of_clearing(tmp_path: Path) -> None:
    """p. 61: "P6 Professional requires that all users have a global profile."

    So the Global Access half's Remove is not a clear. ``user_directory.unassign_profile`` re-reads the tenant's
    default global profile and assigns *that*, and the answer says ``unassigned: true`` while the directory now
    reads ``sp-global-read-only``. That pair is the divergence worth booking: the field is never empty, and the
    sentence the response carries ("unassigned") describes the requested profile, not the resulting state.
    """

    runtime = open_preview_runtime(tmp_path / "global-fallback.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.global")
        status, opening = _directory(runtime, persona)
        assert status == 200, opening
        listed = next(u for u in opening["users"] if u["user_id"] == user_id)
        assert listed["global_profile_id"] == GLOBAL_DEFAULT, listed
        assert listed["protected"] is False and listed["status"] == "active", listed

        status, assigned = _assign(
            runtime, persona, user_id, scope="global", profile_id=PORTFOLIO
        )
        assert status == 200, assigned
        assert assigned["user"]["global_profile_id"] == PORTFOLIO, assigned["user"]

        status, removed = _assign(
            runtime, persona, user_id, scope="global", profile_id="", remove=True
        )
        assert status == 200, removed
        assert removed["unassigned"] is True, removed
        assert removed["profile"]["profile_id"] == GLOBAL_DEFAULT, removed["profile"]
        assert removed["user"]["global_profile_id"] == GLOBAL_DEFAULT, removed["user"]

        status, after = _directory(runtime, persona)
        assert status == 200, after
        row = next(u for u in after["users"] if u["user_id"] == user_id)
        assert row["global_profile_id"] == GLOBAL_DEFAULT, row
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The Admin Superuser pair (p. 60/p. 61 and G57535-02 p. 480)
# --------------------------------------------------------------------------- #


def test_an_add_refused_for_the_superuser_profile_still_leaves_an_active_row(tmp_path: Path) -> None:
    """The row 93 headline: the guard fires after the account exists, so p. 61's rule is broken by the refusal.

    p. 61 says a user can hold the Admin Superuser profile only when an Admin Superuser grants it, and the Add
    route enforces exactly that - 403 ``SUPERUSER_PROFILE_REQUIRES_OWNER``. What the probe found is that the
    directory row survives the refusal, ``status: active``, with ``global_profile_id`` at ``null``: an account
    with no global profile at all, which p. 61 says P6 requires not to exist. The served tab disagrees with the
    directory about that account too: its own ``global_profile_id`` field reads the tenant default while the
    ``users`` list reads ``null``. The row is reachable (a project assignment lands on it) and the served DELETE
    cleans it.
    """

    runtime = open_preview_runtime(tmp_path / "refused-add-leftover.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        before = _directory(runtime, persona)[1]["users"]
        status, refused = _mint(runtime, persona, "row93.leftover", global_profile_id=SUPERUSER)
        assert status == 403, refused
        assert _error(refused) == {
            "code": "SUPERUSER_PROFILE_REQUIRES_OWNER",
            "details": {"profile_id": SUPERUSER, "name": "Admin Superuser"},
            "message_key": "error.authorization.denied",
        }, _error(refused)

        status, after = _directory(runtime, persona)
        assert status == 200, after
        leftovers = [u for u in after["users"] if u["login_name"] == "row93.leftover"]
        assert len(leftovers) == 1, [u["login_name"] for u in after["users"]]
        row = leftovers[0]
        assert row["global_profile_id"] is None, row
        assert row["status"] == "active" and row["protected"] is False, row
        assert row["roles"] == ["viewer"], row
        assert row["revision"] == 1, row
        assert len(after["users"]) == len(before) + 1, (len(before), len(after["users"]))

        status, tab = _tab(runtime, persona, row["user_id"])
        assert status == 200, tab
        # The tab's own summary field reports a profile the directory row does not hold: the answer carries the
        # tenant default, while ``users`` above carries ``null``. Its nested ``user`` object is only the three
        # identification fields, so nothing on this answer repeats the null to disagree with the default.
        assert tab["global_profile_id"] == GLOBAL_DEFAULT, tab["global_profile_id"]
        assert sorted(tab["user"]) == ["login_name", "personal_name", "user_id"], tab["user"]

        # The leftover is a live subject, not a broken half-row: the served Assign lands on it.
        status, answer = _assign(runtime, persona, row["user_id"], obs_id=ENG)
        assert status == 200, answer
        assert answer["user"]["obs_project_profiles"] == [
            {"obs_id": ENG, "profile_id": PROJECT_READ_ONLY}
        ], answer["user"]

        status, deleted = _request(
            runtime.app, "DELETE", f"{ADMIN}/users/{row['user_id']}", cookie=persona
        )
        assert status == 200, deleted
        assert deleted["deleted"]["login_name"] == "row93.leftover", deleted
        status, cleaned = _directory(runtime, persona)
        assert status == 200, cleaned
        assert [u for u in cleaned["users"] if u["login_name"] == "row93.leftover"] == [], cleaned["users"]
    finally:
        runtime.close()


def test_no_maintenance_verb_reaches_an_account_holding_the_admin_superuser_profile(tmp_path: Path) -> None:
    """p. 60 and G57535-02 p. 480: "Only an Admin Superuser can add, edit, or delete Admin Superusers or change an
    Admin Superuser's password." Every verb the Users panel offers answers the same refusal.

    The account is minted by the owner-shaped session because a ``project_admin`` cannot grant the profile at all
    (the leg above witnesses that half). What the probe settled is that the restriction is not one button: rename,
    status, module access, password, resource nodes, both profile directions and delete are all refused behind the
    same code and the same three-key payload, so a page that hides only some of those controls still cannot
    produce the write.
    """

    runtime = open_preview_runtime(tmp_path / "superuser-maintenance.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        subject = _account(runtime, owner, "row93.holder", global_profile_id=SUPERUSER)
        status, view = _directory(runtime, persona)
        holder = next(u for u in view["users"] if u["user_id"] == subject)
        assert holder["global_profile_id"] == SUPERUSER and holder["protected"] is False, holder

        expected = {
            "code": "ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED",
            "details": {"user_id": subject, "actor_user_id": "preview-admin", "profile_id": SUPERUSER},
            "message_key": "error.authorization.denied",
        }
        verbs = [
            ("rename", "PUT", f"{ADMIN}/users/{subject}", {"personal_name": "Row 93 renamed"}),
            ("status", "PUT", f"{ADMIN}/users/{subject}", {"status": "inactive"}),
            ("modules", "PUT", f"{ADMIN}/users/{subject}/modules", {"modules": ["enterprise"]}),
            ("password", "PUT", f"{ADMIN}/users/{subject}/password",
             {"password": "Row-93-Other!", "password_confirm": "Row-93-Other!"}),
            ("resource nodes", "PUT", f"{ADMIN}/users/{subject}",
             {"resource_nodes": ["R1"], "resource_all_access": False}),
            ("assign global", "PUT", f"{ADMIN}/users/{subject}/profiles",
             {"scope": "global", "profile_id": PORTFOLIO, "project_id": "", "obs_id": ""}),
            ("remove global", "PUT", f"{ADMIN}/users/{subject}/profiles",
             {"scope": "global", "profile_id": "", "project_id": "", "obs_id": "", "remove": True}),
            ("delete", "DELETE", f"{ADMIN}/users/{subject}", None),
        ]
        for tag, method, path, body in verbs:
            status, answer = _request(runtime.app, method, path, body=body, cookie=persona)
            assert status == 403, (tag, status, _error(answer))
            assert _error(answer) == expected, (tag, _error(answer))

        # Nothing moved: the refusals are guards, not deferred writes.
        status, view = _directory(runtime, persona)
        still = next(u for u in view["users"] if u["user_id"] == subject)
        assert still["personal_name"] == "Row 93 row93.holder", still
        assert still["status"] == "active" and still["global_profile_id"] == SUPERUSER, still
        assert still["module_access"] == {"engineering": True, "enterprise": False}, still
        assert still["resource_nodes"] == [], still
    finally:
        runtime.close()


def test_the_project_superuser_row_meets_the_stricter_sentence_of_the_guide(tmp_path: Path) -> None:
    """D-48 witnessed, not argued: p. 60 permits this write and pp. 68/78 forbid it, and the code forbids it.

    p. 60 prints the pair side by side - "Only an Admin Superuser can apply the Admin Superuser profile to a user.
    Any user with the Add/Edit/Delete Users privilege can apply the Project Superuser profile to a user." - and
    p. 68's P6-Professional-connected paragraph repeats the permission ("You can apply the Project Superuser
    profile to as many users and for as many projects as you like"). p. 68's EPPM-connected paragraph then
    forbids it outright - "Only an Admin Superuser can apply the Admin Superuser or Project Superuser profile
    to a user." - and p. 78's Tip repeats the ban for the project half alone: "Only an Admin Superuser can
    apply the Project Superuser profile to a user." CUBI follows the stricter pair, so both key shapes of the
    assignment are refused to a ``project_admin`` actor with the *same* code the Admin Superuser grant draws.
    The consequence an operator
    would feel: a self-described "Add/Edit/Delete Users" holder cannot produce a complete-access project row
    through the served panel at all, and the refusal names the profile rather than the missing box.
    """

    runtime = open_preview_runtime(tmp_path / "project-superuser.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.projsuper")

        status, by_project = _assign(runtime, persona, user_id, profile_id=PROJECT_SUPERUSER, project_id=PROJECT)
        assert status == 403, by_project
        assert _error(by_project) == {
            "code": "SUPERUSER_PROFILE_REQUIRES_OWNER",
            "details": {"profile_id": PROJECT_SUPERUSER, "name": "Project Superuser"},
            "message_key": "error.authorization.denied",
        }, _error(by_project)

        status, by_element = _assign(runtime, persona, user_id, profile_id=PROJECT_SUPERUSER, obs_id=ENG)
        assert status == 403, by_element
        assert _error(by_element) == _error(by_project), _error(by_element)

        # The same account, the same route, a non-shipped project profile: the refusal is about the row, not the write.
        status, allowed = _assign(runtime, persona, user_id, obs_id=ENG)
        assert status == 200, allowed
        assert allowed["profile"]["profile_id"] == PROJECT_READ_ONLY, allowed["profile"]
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The remaining route-level rules, and the two halves this line cannot reach
# --------------------------------------------------------------------------- #


def test_the_resource_node_cap_is_enforced_on_the_general_half(tmp_path: Path) -> None:
    """p. 59: select up to five resource nodes. The served ``password_policy`` says the same number.

    Six is answered 400 ``USER_RESOURCE_NODES_LIMIT`` naming both the limit and the selection, and the account
    keeps what it had; five is accepted, which is what stops the limit being an off-by-one reading of the field.
    """

    runtime = open_preview_runtime(tmp_path / "node-cap.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        user_id = _account(runtime, owner, "row93.nodes")
        status, view = _directory(runtime, persona)
        assert status == 200, view
        assert view["password_policy"]["resource_node_max"] == 5, view["password_policy"]
        row = next(u for u in view["users"] if u["user_id"] == user_id)
        assert row["resource_nodes"] == [] and row["resource_all_access"] is False, row

        status, body = _request(
            runtime.app, "PUT", f"{ADMIN}/users/{user_id}",
            body={"resource_nodes": ["R1", "R2", "R3", "R4", "R5", "R6"], "resource_all_access": False},
            cookie=persona,
        )
        assert status == 400, body
        assert body["code"] == "USER_RESOURCE_NODES_LIMIT", body
        assert body["details"] == {"limit": 5, "selected": 6}, body["details"]

        status, body = _request(
            runtime.app, "PUT", f"{ADMIN}/users/{user_id}",
            body={"resource_nodes": ["R1", "R2", "R3", "R4", "R5"], "resource_all_access": False},
            cookie=persona,
        )
        assert status == 200, body
        assert body["user"]["resource_nodes"] == ["R1", "R2", "R3", "R4", "R5"], body["user"]
        assert body["user"]["resource_all_access"] is False, body["user"]
    finally:
        runtime.close()


def test_the_privilege_refusal_names_the_permission_and_not_the_box(tmp_path: Path) -> None:
    """pp. 66/73 state the prerequisite; the served answer for a viewer says only that it is denied.

    p. 73: "You must have the Add/Edit/Delete Users privilege …". ``USER_WRITE_PRIVILEGE`` is
    ``global.add_edit_delete_users``, and row 92's project-privilege refusals named their box and its page in
    ``details``. This gate does not: ``ADMIN_PERMISSION_DENIED`` arrives with ``details: null`` and
    ``message_key: error.authorization.denied``, so the panel can only say the write was refused, not which
    option the operator's profile is missing. Booked as a divergence beside the register's Limits.
    """

    runtime = open_preview_runtime(tmp_path / "viewer-refusal.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        viewer = runtime.sessions.create(VIEWER).session_id
        user_id = _account(runtime, owner, "row93.subject")

        status, body = _assign(runtime, viewer, user_id, obs_id=ENG)
        assert status == 403, body
        assert _error(body) == {
            "code": "ADMIN_PERMISSION_DENIED", "details": None,
            "message_key": "error.authorization.denied",
        }, _error(body)

        status, body = _mint(runtime, viewer, "row93.never")
        assert status == 403, body
        assert body["code"] == "ADMIN_PERMISSION_DENIED", body
        status, view = _directory(runtime, viewer)
        assert status == 200, view
        assert [u for u in view["users"] if u["login_name"] == "row93.never"] == [], view["users"]
        assert view["can_edit_users"] is False, view
    finally:
        runtime.close()


def test_the_owner_case_of_the_same_guard_is_unreachable_from_the_served_directory(tmp_path: Path) -> None:
    """``GLOBAL_ADMIN_PROTECTED`` is booked as a limit, and this leg is the measurement that makes it one.

    ``_assert_target_writable`` raises it before any scope logic when the target ``is_platform_owner``. As
    authored, the served directory listed no row at all - neither for the signed-in persona nor for an
    owner-shaped account - so the route answered 404 ``USER_NOT_FOUND`` for ``preview-admin`` and no served
    click could reach the refusal. ``preview/identity_accounts.py`` closed that gap: the demo identities are
    directory rows now, which is what the Users tab exists to show, so the 404 half of this booking is gone
    and the verbs are re-measured against the row. The guard is still unreachable, and for the honest reason
    the seed was written to keep: no shipped account holds the owner token, so every account the window can
    aim at is an ordinary one (``protected: false``, ``roles: ["project_admin"]``), and the refusal itself is
    witnessed against a minted holder in the leg above.
    """

    runtime = open_preview_runtime(tmp_path / "owner-unreachable.sqlite3", reset=True)
    try:
        owner, persona = _owner(runtime), _persona(runtime)
        status, view = _directory(runtime, persona)
        assert status == 200, view
        assert view["current_user_id"] == "preview-admin", view
        assert "preview-admin" in [u["login_name"] for u in view["users"]], view["users"]
        assert "preview-viewer" in [u["login_name"] for u in view["users"]], view["users"]
        # Nothing the window lists is the platform owner, which is the whole of the unreachability.
        assert [u["protected"] for u in view["users"]] == [False] * len(view["users"]), view["users"]
        subject = next(u for u in view["users"] if u["login_name"] == "preview-admin")
        assert sorted(subject["roles"]) == ["project_admin"], subject
        assert subject["global_profile_id"] in (None, ""), subject
        assert subject["revision"] == 1, subject

        # The Global Access half reaches the account now, and the tab has a subject to open for it.
        status, answer = _request(
            runtime.app, "PUT", f"{ADMIN}/users/preview-admin/profiles",
            body={"scope": "global", "profile_id": PORTFOLIO}, cookie=owner,
        )
        assert status == 200, answer
        listed = next(
            u for u in _directory(runtime, persona)[1]["users"] if u["login_name"] == "preview-admin"
        )
        assert listed["global_profile_id"] == PORTFOLIO, listed
        status, tab = _tab(runtime, persona, "preview-admin")
        assert status == 200, _error(tab)
        status, tab_owner = _tab(runtime, owner, "preview-admin")
        assert status == 200, _error(tab_owner)

        # The account half answers the way an ordinary account does: a payload that names no account
        # field is refused for having nothing to write, not for the target being untouchable.
        status, body = _request(
            runtime.app, "PUT", f"{ADMIN}/users/preview-admin",
            body={"scope": "global", "profile_id": PORTFOLIO}, cookie=owner,
        )
        assert status == 400, body
        assert body["code"] == "USER_NO_UPDATES", body

        # And a project administrator without the administration privilege is refused on all three, so the
        # shipped rows did not hand the persona a write it never had.
        for path in (
            f"{ADMIN}/users/preview-admin/profiles",
            f"{ADMIN}/users/preview-admin/project-access",
            f"{ADMIN}/users/preview-admin",
        ):
            status, denied = _request(
                runtime.app, "PUT", path, body={"scope": "global", "profile_id": PORTFOLIO}, cookie=persona
            )
            assert status == 403, (path, _error(denied))
            assert denied["code"] == "ADMIN_PERMISSION_DENIED", (path, _error(denied))

        # Delete is refused too, but by the self-delete guard rather than the owner one: the owner-shaped
        # session and the persona share the ``preview-admin`` identity, and no shipped row is protected.
        status, deleted = _request(runtime.app, "DELETE", f"{ADMIN}/users/preview-admin", cookie=owner)
        assert status == 409, deleted
        assert deleted["code"] == "USER_DELETE_SELF", deleted
        assert deleted["details"] == {"user_id": "preview-admin"}, deleted
        assert _tab(runtime, owner, "preview-admin")[0] == 200, "the refused delete took the row anyway"
    finally:
        runtime.close()
