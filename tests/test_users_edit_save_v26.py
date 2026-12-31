"""Row 94: the Users directory's Edit half, witnessed one layer below the page.

``apps/web/e2e/users-edit-save-v26.mjs`` walks the served Users panel in Chromium: it mints an account, edits it,
and proves what the panel paints around each of the three writes the Save can make - the account object
(``updateUser``), ``…/users/<id>/modules`` (``setUserModules``) and ``…/users/<id>/profiles``
(``assignUserProfile``) - plus the ``…/password`` half behind the Password button and the ``DELETE`` half behind
Delete. What a browser seated on a preview persona cannot show is what the same routes do at the edges the panel
never sends: an empty payload, an unnamed revision, an unknown module key, a confirmation field the dialog hides.
Rows 90-92 booked that asymmetry (``docs/deploy/PRODUCTION_VERCEL.md``), so the legs here drive the same routes
and assert the answer each one gave when read off this composition.

Guide basis, quoted verbatim from Administration Guide G57530-01, Chapter 8:

    p. 59, "Setting up a new user": "Enter the user's login name and personal name." - the login name is entered
     when the account is made, and nothing on pp. 59-78 offers a way to change it afterwards. The Edit route
     carries no ``login_name`` field at all.

    p. 59, Global Access tab: "Enable or disable resource security for the user… To restrict resource access to
     specific resource nodes, select up to five resource nodes. To disable access to all resources, clear the All
     Resource Access checkbox (if necessary), and do not select a resource node."

    p. 60: "Only an Admin Superuser can add, edit, or delete Admin Superusers or change an Admin Superuser's
     password." and "Only an Admin Superuser can apply the Admin Superuser profile to a user."

    pp. 60, 76: the account, the module access and the profile are three objects the dialog keeps apart, which is
     why one Save can move one and leave two - and why one Save can report a half that did not apply.

    p. 73: the Add dialog types the credential twice ("Fill in the Login Name, Personal name, Enter new password,
     and Confirm new password fields"), restated by G57535-02 pp. 493 and 495. The served Edit dialog does the
     same in its own Password half, and the client refuses a mismatch before any request (``:8007``).

    p. 74: Count lists the users that hold access to each module - the strip the panel repaints after every write.

    p. 76, "Remove users": "Select the user you want to remove, then click Delete." The directory row and its
     extras go together; the count strip is where the panel sees that they did.

Four readings below are booked as findings rather than smoothed over, and each is named in the register row: a
Save that changes nothing still spends a revision; a writer that declines to name an ``expected_revision`` is
allowed to overwrite one that a second writer is refused for; the Admin Superuser refusal leaves the account
half applied, so the panel reports a code inside an otherwise-successful sentence; and a Save refused on its
revision has already written the identity half, so the row keeps the name that refusal rejected while its
phone, nodes and revision stay with the writer that won.

One baseline the assertions carry: a preview directory is not empty. ``preview/identity_accounts.py`` projects
the demo personas into ``identity_users`` so the window describes the environment it is showing, which is the
state a reviewer signs in to. Every row-reading assertion below therefore names the accounts this file minted
(``_created_*``) and measures the Count strip against the shipped baseline (``SEED_MODULE_TOTALS``) rather than
against zero - the protections are the same ones, and a stray seeded row in a "cleared" directory still fails.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.identity_accounts import demo_accounts
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS, DemoUser
from construction_pm.security_privileges import MODULE_KEYS  # the served catalogue the panel paints boxes from

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
SUPERUSER = "sp-global-admin-superuser"
GLOBAL_DEFAULT = "sp-global-read-only"
PORTFOLIO = "sp-portfolio-manager"
RESOURCE_MANAGER = "sp-resource-manager"
PERSONA = DemoUser(
    "preview-admin",
    "Project administrator",
    "مدیر پروژه",
    "admin",
    frozenset({"project_admin"}),
)
PASSWORD = "Row-94-Test!"  # a throwaway test password, never a real credential
SECOND_PASSWORD = "Row-94-Second!"
NODE_LIMIT = 5  # measured below against the served password_policy, not assumed from p. 59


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


def _persona(runtime) -> str:
    return runtime.sessions.create(PERSONA).session_id


def _add(runtime, cookie: str, login_name: str, **extra) -> tuple[int, dict]:
    """POST Admin > Users > Add (p. 73) with the fields that dialog always sends, answer included."""

    body = {
        "login_name": login_name,
        "personal_name": f"Row 94 {login_name}",
        "password": PASSWORD,
        "modules": ["engineering"],
    }
    body.update(extra)
    return _request(runtime.app, "POST", f"{ADMIN}/users", body=body, cookie=cookie)


def _account(runtime, cookie: str, login_name: str, **extra) -> str:
    status, answer = _add(runtime, cookie, login_name, **extra)
    assert status == 200, answer
    return str(answer["user"]["user_id"])


def _edit(runtime, cookie: str, user_id: str, **fields) -> tuple[int, dict]:
    return _request(runtime.app, "PUT", f"{ADMIN}/users/{user_id}", body=fields, cookie=cookie)


def _modules(runtime, cookie: str, user_id: str, modules: list[str]) -> tuple[int, dict]:
    return _request(
        runtime.app, "PUT", f"{ADMIN}/users/{user_id}/modules", body={"modules": modules}, cookie=cookie
    )


def _profile(runtime, cookie: str, user_id: str, **fields) -> tuple[int, dict]:
    payload = {"scope": "global", "profile_id": "", "project_id": "", "obs_id": "", "remove": False}
    payload.update(fields)
    return _request(runtime.app, "PUT", f"{ADMIN}/users/{user_id}/profiles", body=payload, cookie=cookie)


def _password(runtime, cookie: str, user_id: str, **fields) -> tuple[int, dict]:
    return _request(runtime.app, "PUT", f"{ADMIN}/users/{user_id}/password", body=fields, cookie=cookie)


def _directory(runtime, cookie: str, **query) -> tuple[int, dict]:
    tail = "&".join(f"{key}={value}" for key, value in query.items())
    path = f"{ADMIN}/users" + (f"?{tail}" if tail else "")
    return _request(runtime.app, "GET", path, cookie=cookie)


def _row(runtime, cookie: str, user_id: str) -> dict:
    status, body = _directory(runtime, cookie)
    assert status == 200, body
    row = next((item for item in body["users"] if item["user_id"] == user_id), None)
    assert row is not None, body["users"]
    return row


def _error(body: dict) -> dict:
    return {key: body.get(key) for key in ("code", "details", "message_key")}


SEED_ROWS = demo_accounts(DEMO_USERS)
SEED_IDS = frozenset(row.user_id for row in SEED_ROWS)
SEED_MODULE_TOTALS = {
    module_key: sum(1 for row in SEED_ROWS if module_key in row.modules)
    for module_key in ("engineering", "enterprise")
}


def _created_rows(body: dict) -> list[dict]:
    """The accounts this file minted, with the ones the preview ships left out."""

    return [item for item in body["users"] if item["user_id"] not in SEED_IDS]


def _created_logins(body: dict) -> list[str]:
    return [item["login_name"] for item in _created_rows(body)]


def _created_names(body: dict, module_key: str) -> list[str]:
    return [
        item["login_name"]
        for item in _created_rows(body)
        if (item["module_access"] or {}).get(module_key)
    ]


# --------------------------------------------------------------------------- #
# The account half (p. 59, pp. 60/76)
# --------------------------------------------------------------------------- #


def test_a_renamed_account_moves_its_revision_and_keeps_its_login_name(tmp_path: Path) -> None:
    """The Edit dialog's General tab is one PUT, and the identity field is not among its columns (p. 59).

    The browser half proves the field is rendered ``readonly``; the leg here proves the route has nothing to
    write even when a client asks, and that each accepted Save costs a directory revision - including the
    identical Save the panel sends when the operator presses Save with nothing changed.
    """

    runtime = open_preview_runtime(tmp_path / "rename-leg.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.rename")
        opening = _row(runtime, cookie, user_id)
        assert opening["revision"] == 1, opening
        assert opening["login_name"] == "row94.rename", opening

        status, renamed = _edit(
            runtime,
            cookie,
            user_id,
            personal_name="Row 94 renamed",
            office_phone="1234",
            expected_revision=opening["revision"],
        )
        assert status == 200, renamed
        assert renamed["user"]["personal_name"] == "Row 94 renamed", renamed["user"]
        assert renamed["user"]["office_phone"] == "1234", renamed["user"]
        assert renamed["user"]["login_name"] == "row94.rename", renamed["user"]
        assert renamed["user"]["revision"] == 2, renamed["user"]

        # The same object again, unchanged: the panel's untouched Save is a real write and a real revision.
        status, repeated = _edit(
            runtime,
            cookie,
            user_id,
            personal_name="Row 94 renamed",
            office_phone="1234",
            expected_revision=2,
        )
        assert status == 200, repeated
        assert repeated["user"]["revision"] == 3, repeated["user"]

        # A caller that tries to move the identity through this route: the field is not in the payload shape.
        status, sneaked = _edit(runtime, cookie, user_id, login_name="row94.other", expected_revision=3)
        assert status == 400, sneaked
        assert _error(sneaked)["code"] == "USER_NO_UPDATES", sneaked
        assert _row(runtime, cookie, user_id)["login_name"] == "row94.rename", "the identity moved"
    finally:
        runtime.close()


def test_an_edit_that_names_nothing_answers_the_rule_the_panel_can_never_reach(tmp_path: Path) -> None:
    """``USER_NO_UPDATES`` is the store's rule for an empty payload, unreachable from the served dialog.

    ``updateUser`` (:4279) always sends the whole account object, so the panel cannot produce this answer; the
    route can, and what it refuses is a body that names no column at all - not a body that names empty values.
    """

    runtime = open_preview_runtime(tmp_path / "no-updates.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.empty")
        before = _row(runtime, cookie, user_id)

        status, empty = _edit(runtime, cookie, user_id)
        assert status == 400, empty
        assert _error(empty) == {
            "code": "USER_NO_UPDATES", "details": None, "message_key": "error.request.invalid",
        }, empty

        # Empty strings are values, so the same route accepts them where they are legal.
        status, cleared = _edit(
            runtime, cookie, user_id, office_phone="", calendar_resource_id="", expected_revision=before["revision"]
        )
        assert status == 200, cleared
        assert cleared["user"]["office_phone"] == "", cleared["user"]
        assert cleared["user"]["calendar_resource_id"] == "", cleared["user"]
        assert cleared["user"]["status"] == before["status"], cleared["user"]
    finally:
        runtime.close()


def test_the_status_and_email_halves_refuse_naming_the_value_they_rejected(tmp_path: Path) -> None:
    """p. 59's status pair and the Contact tab's email rule each answer with the offending value.

    The panel offers only ``active``/``inactive`` and an ``type="email"`` field, so a served Save can only reach
    these refusals through a value the browser's own control allowed through.
    """

    runtime = open_preview_runtime(tmp_path / "status-email.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.fields")
        other = _account(runtime, cookie, "row94.other", email="row94.other@example.test")

        status, bad = _edit(runtime, cookie, user_id, status="retired")
        assert status == 400, bad
        assert _error(bad) == {
            "code": "USER_STATUS_INVALID", "details": {"status": "retired"}, "message_key": "error.request.invalid",
        }, bad

        status, malformed = _edit(runtime, cookie, user_id, email="nope")
        assert status == 400, malformed
        assert _error(malformed)["code"] == "USER_EMAIL_INVALID", malformed
        assert _error(malformed)["details"] == {"email": "nope"}, malformed

        # Measured, and booked as a finding: the same collision has a code on the Add half
        # (``user_directory.py:893``, mapped to 409 at :130) and none on the Edit half, where the identity
        # index answers first and ``administration_application.py:1473`` flattens anything the service did
        # not name into ``ADMIN_REQUEST_INVALID``. The refused edit moves the stored row either way, not at all.
        held = _row(runtime, cookie, user_id)["email"]
        status, taken = _edit(runtime, cookie, user_id, email="row94.other@example.test")
        assert status == 400, taken
        assert _error(taken) == {
            "code": "ADMIN_REQUEST_INVALID", "details": None, "message_key": "error.request.invalid",
        }, taken
        assert _row(runtime, cookie, user_id)["email"] == held, "the refused e-mail moved the contact half"
        status, clash = _add(runtime, cookie, "row94.clash", email="row94.other@example.test")
        assert status == 409, clash
        assert _error(clash)["code"] == "USER_EMAIL_TAKEN", clash
        assert _error(clash)["details"] == {"email": "row94.other@example.test"}, clash

        # And the half that does work: the status pair is written and read back through the directory.
        status, off = _edit(runtime, cookie, user_id, status="inactive")
        assert status == 200, off
        assert off["user"]["status"] == "inactive", off["user"]
        status, listed = _directory(runtime, cookie, status="inactive")
        assert status == 200, listed
        assert [item["login_name"] for item in listed["users"]] == ["row94.fields"], listed["users"]
        assert other, "the second account was never minted"
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The resource-node half (pp. 59, 79)
# --------------------------------------------------------------------------- #


def test_six_resource_nodes_are_refused_by_the_store_and_two_are_kept(tmp_path: Path) -> None:
    """p. 59's cap is a store rule, not only the panel's pre-check, and the refusal names both numbers."""

    runtime = open_preview_runtime(tmp_path / "node-cap.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        status, view = _directory(runtime, cookie)
        assert status == 200, view
        assert view["password_policy"]["resource_node_max"] == NODE_LIMIT, view["password_policy"]

        user_id = _account(runtime, cookie, "row94.nodes")
        six = [f"R{index}" for index in range(1, NODE_LIMIT + 2)]
        status, refused = _edit(runtime, cookie, user_id, resource_nodes=six, expected_revision=1)
        assert status == 400, refused
        assert _error(refused) == {
            "code": "USER_RESOURCE_NODES_LIMIT",
            "details": {"limit": NODE_LIMIT, "selected": NODE_LIMIT + 1},
            "message_key": "error.request.invalid",
        }, refused
        # The refused draft wrote nothing, not even the account fields that rode with it.
        row = _row(runtime, cookie, user_id)
        assert row["resource_nodes"] == [], row
        assert row["revision"] == 1, row

        status, kept = _edit(
            runtime,
            cookie,
            user_id,
            personal_name="Row 94 nodes",
            resource_nodes=["R1", "R2"],
            expected_revision=1,
        )
        assert status == 200, kept
        assert kept["user"]["resource_nodes"] == ["R1", "R2"], kept["user"]
        assert kept["user"]["personal_name"] == "Row 94 nodes", kept["user"]
        assert kept["user"]["resource_all_access"] is False, kept["user"]
    finally:
        runtime.close()


def test_all_resources_leaves_the_stored_node_list_alone(tmp_path: Path) -> None:
    """p. 59's asymmetry: clearing All Resources asks for no nodes, granting it says nothing about them.

    The client mirrors this in the radio handler (:8794) - ``none`` empties the draft, ``all`` does not - and the
    route is the place that decides whether the stored list survives the flag.
    """

    runtime = open_preview_runtime(tmp_path / "all-resources.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.allaccess")
        status, seeded = _edit(runtime, cookie, user_id, resource_nodes=["R1", "R2"], expected_revision=1)
        assert status == 200, seeded
        assert seeded["user"]["resource_nodes"] == ["R1", "R2"], seeded["user"]

        status, granted = _edit(runtime, cookie, user_id, resource_all_access=True, expected_revision=2)
        assert status == 200, granted
        assert granted["user"]["resource_all_access"] is True, granted["user"]
        assert granted["user"]["resource_nodes"] == ["R1", "R2"], granted["user"]

        status, cleared = _edit(
            runtime, cookie, user_id, resource_all_access=False, resource_nodes=[], expected_revision=3
        )
        assert status == 200, cleared
        assert cleared["user"]["resource_all_access"] is False, cleared["user"]
        assert cleared["user"]["resource_nodes"] == [], cleared["user"]
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The revision half (the panel's USER_REVISION_CONFLICT reload)
# --------------------------------------------------------------------------- #


def test_a_stale_revision_is_refused_naming_the_live_one_and_writes_nothing(tmp_path: Path) -> None:
    """The conflict the panel answers by reloading says which revision the row actually holds.

    ``workspace-administration.ts:9354`` drops the dialog back to browse and re-reads the list on this code, so
    the served sentence "Someone saved this account first; the list was reloaded." decides what the operator sees
    next - and what it re-reads is a row whose name the refused write had already given it.
    """

    runtime = open_preview_runtime(tmp_path / "stale-revision.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.stale")
        status, moved = _edit(runtime, cookie, user_id, personal_name="Row 94 first writer", expected_revision=1)
        assert status == 200, moved
        assert moved["user"]["revision"] == 2, moved["user"]

        status, refused = _edit(
            runtime,
            cookie,
            user_id,
            personal_name="Row 94 second writer",
            office_phone="9999",
            expected_revision=1,
        )
        assert status == 409, refused
        assert _error(refused) == {
            "code": "USER_REVISION_CONFLICT",
            "details": {"user_id": user_id, "revision": 2},
            "message_key": "error.admin.conflict",
        }, refused
        # Measured, and booked as a finding: ``update()`` issues the identity UPDATE at
        # ``user_directory.py:989`` and only then the guarded extras write at :990, so the refusal
        # protects the phone, the nodes and the revision - not the name the same payload carried.
        row = _row(runtime, cookie, user_id)
        assert row["personal_name"] == "Row 94 second writer", row
        assert row["office_phone"] == "", row
        assert row["revision"] == 2, row

        # With the revision the refusal named, the same write goes through.
        status, retried = _edit(runtime, cookie, user_id, personal_name="Row 94 second writer", expected_revision=2)
        assert status == 200, retried
        assert retried["user"]["revision"] == 3, retried["user"]
    finally:
        runtime.close()


def test_a_writer_that_declines_to_name_a_revision_overwrites_the_row(tmp_path: Path) -> None:
    """Measured, and booked as a limit: ``expected_revision`` is optional on this route.

    ``upsert_extras`` compares only when the caller names a revision (``user_directory.py:669``), so the panel's
    optimistic guard protects one writer from another only as far as every writer agrees to name one. The served
    dialog always does; the route does not require it.
    """

    runtime = open_preview_runtime(tmp_path / "unnamed-revision.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.unnamed")
        status, first = _edit(runtime, cookie, user_id, personal_name="Row 94 named", expected_revision=1)
        assert status == 200, first
        assert first["user"]["revision"] == 2, first["user"]

        status, blind = _edit(runtime, cookie, user_id, personal_name="Row 94 blind")
        assert status == 200, blind
        assert blind["user"]["personal_name"] == "Row 94 blind", blind["user"]
        assert blind["user"]["revision"] == 3, blind["user"]
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The module half (p. 60, p. 74, p. 76)
# --------------------------------------------------------------------------- #


def test_the_module_half_is_a_write_of_its_own_and_names_an_unknown_key(tmp_path: Path) -> None:
    """``…/users/<id>/modules`` answers with every module key, and refuses a key the catalogue has never had.

    The panel's diff sends this write only when its ticked set differs from the row's stored one, so the route is
    where a stray key would be caught. The answer is the whole map, which is what lets the Count strip repaint
    from it (p. 74).
    """

    runtime = open_preview_runtime(tmp_path / "module-half.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.modules")
        status, bad = _modules(runtime, cookie, user_id, ["engineering", "not-a-module"])
        assert status == 400, bad
        assert _error(bad) == {
            "code": "MODULE_UNKNOWN",
            "details": {"module_keys": ["not-a-module"]},
            "message_key": "error.request.invalid",
        }, bad
        assert _row(runtime, cookie, user_id)["module_access"]["engineering"] is True, "the refused write moved a grant"

        status, answer = _modules(runtime, cookie, user_id, [])
        assert status == 200, answer
        assert sorted(answer["module_access"]) == list(MODULE_KEYS), answer["module_access"]
        assert all(value is False for value in answer["module_access"].values()), answer["module_access"]

        status, granted = _modules(runtime, cookie, user_id, ["engineering"])
        assert status == 200, granted
        assert granted["module_access"]["engineering"] is True, granted["module_access"]
        assert sorted(granted["module_access"]) == list(MODULE_KEYS), granted["module_access"]

        # p. 74: the Count strip is the directory's own answer, and it follows the write.
        status, listed = _directory(runtime, cookie, module="engineering")
        assert status == 200, listed
        assert _created_logins(listed) == ["row94.modules"], listed["users"]
        assert _created_names(listed, "engineering") == ["row94.modules"], listed["users"]
        counts = {key: value["total"] for key, value in listed["counts"].items()}
        assert counts["engineering"] == SEED_MODULE_TOTALS["engineering"] + 1, listed["counts"]
        assert sum(counts.values()) == sum(SEED_MODULE_TOTALS.values()) + 1, counts
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The profile half, and the p. 60 guard that splits one Save in two
# --------------------------------------------------------------------------- #


def test_an_ordinary_global_profile_moves_the_effective_privileges(tmp_path: Path) -> None:
    """pp. 59/76: the Global Access tab's select is its own write, and the answer carries the grants it gives.

    Row 93 witnessed the Project Access half of this route (``obs_id``-keyed rows); this leg witnesses the
    ``scope: "global"`` half the Edit dialog sends, which is the one the panel's third diff can skip.
    """

    runtime = open_preview_runtime(tmp_path / "global-switch.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.profile")
        opening = _row(runtime, cookie, user_id)
        assert opening["global_profile_id"] == GLOBAL_DEFAULT, opening

        status, answer = _profile(runtime, cookie, user_id, profile_id=PORTFOLIO)
        assert status == 200, answer
        assert answer["user"]["global_profile_id"] == PORTFOLIO, answer["user"]
        assert answer["profile"]["profile_id"] == PORTFOLIO, answer["profile"]
        assert PORTFOLIO != RESOURCE_MANAGER
        granted = sorted(answer["effective_privileges"])
        assert granted, answer
        assert all(key.startswith("global.") for key in granted), granted

        status, switched = _profile(runtime, cookie, user_id, profile_id=RESOURCE_MANAGER)
        assert status == 200, switched
        assert switched["user"]["global_profile_id"] == RESOURCE_MANAGER, switched["user"]
        assert sorted(switched["effective_privileges"]) != granted, (
            "the two profiles answer the same effective set, so this leg measures nothing"
        )
        assert _row(runtime, cookie, user_id)["revision"] == opening["revision"], (
            "a profile write moved the directory revision, which the browser half books as the account's own"
        )
    finally:
        runtime.close()


def test_the_superuser_refusal_leaves_the_account_half_applied(tmp_path: Path) -> None:
    """p. 60's guard refuses the profile half alone, which is the shape of the panel's partial sentence.

    ``workspace-administration.ts:9411-9417`` reports this as ``Account saved, but <CODE> was not applied.``, so
    the claim worth witnessing is that the account write stayed while the profile write was refused - the
    operator's Save genuinely half-took.
    """

    runtime = open_preview_runtime(tmp_path / "partial-save.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.partial")
        status, account = _edit(runtime, cookie, user_id, personal_name="Row 94 half saved", expected_revision=1)
        assert status == 200, account
        assert account["user"]["global_profile_id"] == GLOBAL_DEFAULT, account["user"]

        status, refused = _profile(runtime, cookie, user_id, profile_id=SUPERUSER)
        assert status == 403, refused
        assert _error(refused) == {
            "code": "SUPERUSER_PROFILE_REQUIRES_OWNER",
            "details": {"profile_id": SUPERUSER, "name": "Admin Superuser"},
            "message_key": "error.authorization.denied",
        }, refused
        row = _row(runtime, cookie, user_id)
        assert row["personal_name"] == "Row 94 half saved", row
        assert row["global_profile_id"] == GLOBAL_DEFAULT, row
        assert row["revision"] == 2, row
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The Password half (p. 73, G57535-02 pp. 493/495)
# --------------------------------------------------------------------------- #


def test_the_password_half_accepts_the_shape_the_dialog_sends_and_refuses_a_wrong_confirm(
    tmp_path: Path,
) -> None:
    """The route takes a lone credential, because that is what ``setUserPassword`` (:4308) sends.

    G57535-02 pp. 493/495 make the second entry a dialog rule, and the store's own rule is conditional: a
    request that *names* a confirmation has to name the same value (``_assert_password_confirmed``). So the
    served Password button's write succeeds and a scripted request that carries a wrong confirmation is refused
    without either entry being repeated in the answer.
    """

    runtime = open_preview_runtime(tmp_path / "password-half.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.password")
        status, changed = _password(runtime, cookie, user_id, password=SECOND_PASSWORD)
        assert status == 200, changed
        assert changed["password_changed"] is True, changed
        assert SECOND_PASSWORD not in json.dumps(changed), "the answer echoed the credential"

        status, mismatched = _password(
            runtime, cookie, user_id, password="Row-94-Third!", password_confirm="Row-94-Other!"
        )
        assert status == 400, mismatched
        assert _error(mismatched)["code"] == "USER_PASSWORD_CONFIRM_MISMATCH", mismatched
        assert "Row-94-Third!" not in json.dumps(mismatched), "the refusal repeated an entry"
        assert "Row-94-Other!" not in json.dumps(mismatched), "the refusal repeated an entry"

        # The same request with a matching confirmation goes through, which is what the dialog sends.
        status, agreed = _password(
            runtime, cookie, user_id, password="Row-94-Fourth!", password_confirm="Row-94-Fourth!"
        )
        assert status == 200, agreed
        assert agreed["password_changed"] is True, agreed
    finally:
        runtime.close()


def test_a_weak_credential_is_refused_naming_the_half_of_the_rule_it_failed(tmp_path: Path) -> None:
    """p. 59's policy pair (8-20 with one alpha and one numeric) is a server rule, not the dialog's warning."""

    runtime = open_preview_runtime(tmp_path / "password-rule.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.weak")
        status, view = _directory(runtime, cookie)
        policy_enabled = bool(view["password_policy"]["enabled"])

        status, short = _password(runtime, cookie, user_id, password="abc")
        assert status == 400, short
        assert _error(short)["code"] == "USER_PASSWORD_REJECTED", short
        assert _error(short)["details"]["policy_enabled"] is policy_enabled, short
        assert "abc" not in json.dumps(short), "the refusal repeated the credential"

        status, no_digit = _password(runtime, cookie, user_id, password="lettersonlyletters")
        assert status == 400, no_digit
        assert _error(no_digit)["details"]["reason"] != _error(short)["details"]["reason"], (
            "two different rule halves answered the same reason, so this leg cannot tell them apart"
        )
    finally:
        runtime.close()


def test_a_password_change_moves_no_directory_byte_but_the_credential(tmp_path: Path) -> None:
    """The Password button is a fourth write, and the extras row it does not touch keeps its revision.

    The browser half books this because the panel's revision stamp stays put; here the same claim is read off the
    directory object field by field.
    """

    runtime = open_preview_runtime(tmp_path / "password-byte.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(
            runtime, cookie, "row94.byte", email="row94.byte@example.test", office_phone="9999"
        )
        status, seeded = _edit(
            runtime,
            cookie,
            user_id,
            personal_name="Row 94 before the password",
            resource_nodes=["R1"],
            expected_revision=1,
        )
        assert status == 200, seeded
        before = _row(runtime, cookie, user_id)

        status, changed = _password(runtime, cookie, user_id, password=SECOND_PASSWORD)
        assert status == 200, changed
        after = _row(runtime, cookie, user_id)
        assert after["revision"] == before["revision"], after
        for key in ("login_name", "personal_name", "email", "status", "office_phone", "calendar_resource_id",
                    "resource_all_access", "resource_nodes", "module_access", "global_profile_id"):
            assert after[key] == before[key], (key, before[key], after[key])
        assert after["last_login_at"] == before["last_login_at"], (
            before["last_login_at"], after["last_login_at"]
        )
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# The delete half, which is how this row cleans up after itself (p. 76)
# --------------------------------------------------------------------------- #


def test_deleting_an_edited_account_takes_its_extras_and_clears_the_count(tmp_path: Path) -> None:
    """p. 76's Remove is a single verb over both tables: the row, the extras, and the Count strip together.

    The strip is read back as the shipped baseline it started from, which is the honest form of "the count
    went down by one": an account the preview itself ships must not be swept away by this test's Delete.
    """

    runtime = open_preview_runtime(tmp_path / "delete-after-edit.sqlite3", reset=True)
    try:
        cookie = _persona(runtime)
        user_id = _account(runtime, cookie, "row94.delete")
        status, edited = _edit(
            runtime, cookie, user_id, personal_name="Row 94 edited once", resource_nodes=["R1", "R2"],
            expected_revision=1,
        )
        assert status == 200, edited
        assert _row(runtime, cookie, user_id)["resource_nodes"] == ["R1", "R2"], edited["user"]
        status, listed = _directory(runtime, cookie)
        assert status == 200, listed
        assert _created_names(listed, "engineering") == ["row94.delete"], listed["counts"]
        assert listed["counts"]["engineering"]["total"] == SEED_MODULE_TOTALS["engineering"] + 1, listed["counts"]

        status, deleted = _request(runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", body={}, cookie=cookie)
        assert status == 200, deleted
        assert deleted["deleted"] == {"user_id": user_id, "login_name": "row94.delete"}, deleted
        status, after = _directory(runtime, cookie)
        assert status == 200, after
        assert _created_logins(after) == [], after["users"]
        assert {key: value["total"] for key, value in after["counts"].items()} == SEED_MODULE_TOTALS, after["counts"]

        # A second DELETE on the same id is a not-found, not a silent success: the extras row went with it.
        status, again = _request(runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", body={}, cookie=cookie)
        assert status == 404, again
        assert _error(again)["code"] == "USER_NOT_FOUND", again
    finally:
        runtime.close()
