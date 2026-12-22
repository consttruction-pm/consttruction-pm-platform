"""Row 92: what the Security Profiles dialog's own routes decide, witnessed one layer below the page.

``apps/web/e2e/security-profile-write-v26.mjs`` walks the dialog in Chromium - Add, the name field, the box,
the submit button, the delete button - and proves what the served page paints after each write. This file
witnesses the consequence the browser cannot reach: a preview persona has no directory row, so no browser
leg can ever show a profile *applied* to the signed-in session (``docs/deploy/PRODUCTION_VERCEL.md`` books
that as row 90's limit and row 91's asymmetry). A minted account can. So the legs here drive the same two
routes the dialog drives - ``POST/PUT/DELETE /administration/security-profiles`` and
``PUT /administration/users/<user_id>/profiles`` - and then ask the served matrix what it says for a session
belonging to that account.

Guide basis: Administration Guide G57530-01, Chapter 8, PDF pp. 58-78 - the profile list and its Add/Edit/Delete
buttons (pp. 61-63, 69, 76), the shipped superuser row that is not editable (p. 61), the prerequisite guard
(p. 69), a profile in use being un-deletable (p. 78) - committed to this repository inside P6 Professional
Help G57535-02, Chapter 12, PDF pp. 481-495.

Every status and code asserted here was read off this composition before it was written down; the ones that
surprised the reading are called out in comments rather than smoothed over.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
BOX = "project.delete_projects"
IMPLIER = "project.add_project_activity_codes"
IMPLIED = "project.edit_project_activity_codes"
DEPENDENT = "project.add_edit_delete_template_documents"
PREREQUISITE = "project.add_edit_delete_documents"
BUILTIN = "sp-project-superuser"
DEFAULT = "sp-project-read-only"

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

PASSWORD = "Row-92-Test!"  # a throwaway test password, never a real credential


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


def _account(runtime, owner: str, login_name: str) -> str:
    """POST Admin > Users > Add (p. 76), with the fields that dialog always sends.

    A probe that omitted ``password`` was answered ``USER_PASSWORD_REJECTED`` with
    ``details.reason = PASSWORD_REQUIRED``; the dialog never makes that mistake, and neither does this file.
    """

    status, body = _request(
        runtime.app,
        "POST",
        f"{ADMIN}/users",
        body={
            "login_name": login_name,
            "personal_name": f"Row 92 {login_name}",
            "password": PASSWORD,
            "modules": ["engineering"],
        },
        cookie=owner,
    )
    assert status == 200, body
    return str(body["user"]["user_id"])


def _session(runtime, user_id: str, project_id: str) -> str:
    """Sign the minted account in holding the coarse ``project_admin`` token.

    Membership has no Administration route in CUBI yet, so exactly that row is written through the preview
    store; every profile write and every delete in these tests travels over HTTP.
    """

    runtime.store.add_members(PREVIEW_TENANT_ID, project_id, [user_id])
    return runtime.sessions.create(
        DemoUser(user_id, "Row 92 Account", "حساب ردیف ۹۲", "planner", frozenset({"project_admin"}))
    ).session_id


def _create(runtime, cookie: str, *, name: str, privileges: list[str], scope: str = "project"):
    return _request(
        runtime.app,
        "POST",
        f"{ADMIN}/security-profiles",
        body={"scope": scope, "name": name, "privileges": privileges},
        cookie=cookie,
    )


def _assign(
    runtime, cookie: str, user_id: str, profile_id: str, *, project_id: str = PROJECT, remove: bool = False
):
    return _request(
        runtime.app,
        "PUT",
        f"{ADMIN}/users/{user_id}/profiles",
        body={"scope": "project", "profile_id": "" if remove else profile_id,
              "project_id": project_id, "remove": remove},
        cookie=cookie,
    )


def _view(runtime, cookie: str) -> dict:
    status, body = _request(runtime.app, "GET", f"{ADMIN}/security-profiles?scope=project", cookie=cookie)
    assert status == 200, body
    return body


def _profile_row(view: dict, profile_id: str) -> dict | None:
    return next((row for row in view["profiles"] if row["profile_id"] == profile_id), None)


def test_a_profile_written_through_the_dialogs_own_route_reaches_the_session(tmp_path: Path) -> None:
    """The write surface is not decorative: the box written by POST governs a real delete.

    This is the sentence row 91 could only book as a limit. Its browser scenario read
    ``Applied to your session: 0 privilege(s)`` because the preview persona has no directory row to assign to,
    and its Python legs reached the refusal through an owner-created profile. Here the profile is created and
    assigned through the two routes the served dialogs call, by a ``project_admin`` session rather than the
    owner, and the reads that follow are the served view.

    The assignment is keyed on a project, which the probes measured rather than assumed: the box written on
    ``preview-rps-01`` reaches that project's view and refuses a second project's row with
    ``reason: profile-denied``; assigning the same profile on that second row hands the identical verb back.
    """

    runtime = open_preview_runtime(tmp_path / "write-reaches-session.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        persona = runtime.sessions.create(PERSONA).session_id
        status, body = _create(runtime, persona, name="Row92 Applied", privileges=[BOX])
        assert status == 200, body
        pid = str(body["profile"]["profile_id"])
        assert body["profile"]["editable"] is True and body["profile"]["is_builtin"] is False
        assert body["profile"]["revision"] == 1, body["profile"]

        user_id = _account(runtime, owner, "row92.applied")
        status, body = _assign(runtime, persona, user_id, pid)
        assert status == 200, body
        assert body["user"]["project_profiles"] == [{"project_id": PROJECT, "profile_id": pid}], body["user"]

        listed = _profile_row(_view(runtime, persona), pid)
        assert listed is not None and listed["assigned_users"] == 1, listed

        session = _session(runtime, user_id, PROJECT)
        mine = _view(runtime, session)
        assert mine["assigned_profile_ids"] == [pid], mine["assigned_profile_ids"]
        assert sorted(mine["effective_privileges"]) == [BOX], mine["effective_privileges"]

        # A second project, a member row, and the same session: the box written above does not travel here.
        status, body = _request(runtime.app, "POST", "/api/projects",
                                body={"project_id": "ROW92-A1", "name": "ROW92-A1"}, cookie=owner)
        assert status == 201, body
        runtime.store.add_members(PREVIEW_TENANT_ID, "ROW92-A1", [user_id])
        status, body = _request(runtime.app, "DELETE", "/api/projects/ROW92-A1", cookie=session)
        assert status == 403, body
        assert body["code"] == "PRIVILEGE_DENIED", body
        assert body["details"] == {"privilege": BOX, "privilege_label": "Delete Projects", "scope": "project",
                                   "route": "DELETE /api/projects/<id>", "reason": "profile-denied",
                                   "help_document": "G57530-01", "help_page": 68,
                                   "v26_help_document": "G57535-02", "v26_page": 488}, body

        # The dialog's own assignment route, now aimed at the row the verb is asked about.
        status, body = _assign(runtime, persona, user_id, pid, project_id="ROW92-A1")
        assert status == 200, body
        assert {"project_id": PROJECT, "profile_id": pid} in body["user"]["project_profiles"], body["user"]
        assert {"project_id": "ROW92-A1", "profile_id": pid} in body["user"]["project_profiles"], body["user"]
        status, body = _request(runtime.app, "DELETE", "/api/projects/ROW92-A1", cookie=session)
        assert status == 200, body
        assert body["deleted"] is True, body
    finally:
        runtime.close()


def test_a_box_less_profile_written_through_the_same_route_refuses_the_delete(tmp_path: Path) -> None:
    """The same two dialogs, one box fewer: the matrix answers with the refusal and writes the audit event.

    p. 68's box is the only thing between this account and a deleted project, so the refusal must name the
    box rather than the role - which is what ``reason: profile-denied`` and the ``privilege.denied`` row say.
    """

    runtime = open_preview_runtime(tmp_path / "boxless-refusal.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        persona = runtime.sessions.create(PERSONA).session_id
        status, body = _create(runtime, persona, name="Row92 Boxless", privileges=[PREREQUISITE])
        assert status == 200, body
        pid = str(body["profile"]["profile_id"])
        assert body["profile"]["privileges"] == [PREREQUISITE], body["profile"]

        user_id = _account(runtime, owner, "row92.boxless")
        assert _assign(runtime, persona, user_id, pid)[0] == 200
        session = _session(runtime, user_id, PROJECT)
        mine = _view(runtime, session)
        assert mine["assigned_profile_ids"] == [pid], mine["assigned_profile_ids"]
        assert BOX not in mine["effective_privileges"], mine["effective_privileges"]

        assert _request(runtime.app, "POST", "/api/projects",
                        body={"project_id": "ROW92-A2", "name": "ROW92-A2"}, cookie=owner)[0] == 201
        # Scope first, then the matrix: without a membership row the answer is the scope wall's, which is the
        # fifth leg row 91 booked, not the refusal this leg is about.
        runtime.store.add_members(PREVIEW_TENANT_ID, "ROW92-A2", [user_id])
        status, body = _request(runtime.app, "DELETE", "/api/projects/ROW92-A2", cookie=session)
        assert status == 403, body
        assert body["code"] == "PRIVILEGE_DENIED", body
        assert body["details"]["reason"] == "profile-denied", body["details"]
        assert body["details"]["privilege"] == BOX, body["details"]

        status, audit = _request(runtime.app, "GET", "/api/projects/ROW92-A2/audit?limit=50", cookie=owner)
        assert status == 200, audit
        assert "privilege.denied" in [event["action"] for event in audit["events"]], audit["events"]
        assert _request(runtime.app, "GET", "/api/projects/ROW92-A2", cookie=owner)[0] == 200
    finally:
        runtime.close()


def test_the_write_surface_refuses_its_own_invalid_writes(tmp_path: Path) -> None:
    """Four refusals the served dialog can be driven into, each naming its own rule.

    The blank name is p. 76's rule enforced server-side as well as on the button; the duplicate is the same
    page's; the foreign key is the catalogue boundary the scope switch draws; and the dependent box is p. 69,
    which the client warns about in ``[data-admin-privilege-blocked]`` *and* the server refuses - the
    prerequisite edge is not closed for you, unlike ``implies``.
    """

    runtime = open_preview_runtime(tmp_path / "invalid-writes.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        status, body = _create(runtime, owner, name="   ", privileges=[BOX])
        assert (status, body["code"]) == (400, "PROFILE_NAME_INVALID"), body
        assert body["details"]["name"] == "", body["details"]

        assert _create(runtime, owner, name="Row92 Dup", privileges=[BOX])[0] == 200
        status, body = _create(runtime, owner, name="Row92 Dup", privileges=[BOX])
        assert (status, body["code"]) == (409, "PROFILE_NAME_DUPLICATE"), body

        status, body = _create(runtime, owner, name="Row92 Foreign", privileges=["global.manage_tenants"])
        assert (status, body["code"]) == (400, "PRIVILEGE_NOT_IN_CATALOGUE"), body
        assert body["details"]["privileges"] == ["global.manage_tenants"], body["details"]

        status, body = _create(runtime, owner, name="Row92 Dependent", privileges=[DEPENDENT])
        assert (status, body["code"]) == (400, "PRIVILEGE_PREREQUISITE_MISSING"), body
        assert body["details"]["privileges"][0]["requires"] == [PREREQUISITE], body["details"]
        view = _view(runtime, owner)
        assert _profile_row(view, "Row92 Dependent") is None, "the refused write created a profile anyway"
        assert [r["name"] for r in view["profiles"] if r["name"].startswith("Row92 ")] == ["Row92 Dup"], view["profiles"]
    finally:
        runtime.close()


def test_the_name_fields_cap_is_a_browser_attribute_and_not_a_server_rule(tmp_path: Path) -> None:
    """The one write the dialog constrains in the DOM but not on the wire.

    p. 76 gives the naming rule (a profile needs a name, and a name is unique), and the served field carries
    ``maxlength="80"``. Measured on this composition, none of that is enforced above the browser: 80, 81 and 95
    characters are each stored verbatim, and so is a tab inside a name. Booked as a divergence rather than
    fixed here - the fix belongs to the route, and this row's job is to record what the route actually does.
    """

    runtime = open_preview_runtime(tmp_path / "name-length.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        for length in (80, 81, 95):
            name = "Row92 " + "x" * (length - 6)
            status, body = _create(runtime, owner, name=name, privileges=[BOX])
            assert status == 200, body
            assert body["profile"]["name"] == name, body["profile"]["name"]
            assert len(body["profile"]["name"]) == length, len(body["profile"]["name"])
        status, body = _create(runtime, owner, name="Row92\tspaced", privileges=[BOX])
        assert status == 200, body
        assert body["profile"]["name"] == "Row92\tspaced", body["profile"]["name"]
        stored = [row["name"] for row in _view(runtime, owner)["profiles"]]
        assert any(len(n) == 95 for n in stored), [len(n) for n in stored]
    finally:
        runtime.close()


def test_shipped_and_default_rows_are_refused_behind_the_buttons_that_hide_the_verb(tmp_path: Path) -> None:
    """The dialog disables Delete for the shipped row; the server is the one that refuses the default row.

    ``security_profiles.py:207`` publishes ``editable = not is_builtin``, which is why scenario 07 of the
    browser harness finds the built-in row's Delete disabled without a request. The seeded Read Only row *is*
    editable - so its button is live, and only the store's default flag stops the delete, with the wording the
    dialog maps back to p. 76.
    """

    runtime = open_preview_runtime(tmp_path / "protected-rows.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        status, body = _request(
            runtime.app, "PUT", f"{ADMIN}/security-profiles/{BUILTIN}",
            body={"expected_revision": 1, "privileges": []}, cookie=owner,
        )
        assert (status, body["code"]) == (409, "PROFILE_IS_BUILTIN"), body
        status, body = _request(runtime.app, "DELETE", f"{ADMIN}/security-profiles/{BUILTIN}", cookie=owner)
        assert (status, body["code"]) == (409, "PROFILE_IS_BUILTIN"), body

        status, body = _request(runtime.app, "DELETE", f"{ADMIN}/security-profiles/{DEFAULT}", cookie=owner)
        assert (status, body["code"]) == (409, "PROFILE_IS_DEFAULT"), body
        assert _profile_row(_view(runtime, owner), DEFAULT) is not None, "the refused delete removed the row"

        view = _view(runtime, owner)
        assert _profile_row(view, BUILTIN)["editable"] is False, view["profiles"]
        assert _profile_row(view, DEFAULT)["editable"] is True, "the default row is not editable, so the button story changes"
        assert _profile_row(view, DEFAULT)["is_default"] is True, view["profiles"]
    finally:
        runtime.close()


def test_an_assigned_profile_is_un_deletable_until_the_assignment_is_removed(tmp_path: Path) -> None:
    """p. 78's ordering, witnessed as a code rather than a sentence.

    Round 2 of this row's recon ran the un-assign before the delete and therefore measured a clean 200; the
    refusal only appears with the assignment left in place, which is what this leg does.
    """

    runtime = open_preview_runtime(tmp_path / "profile-in-use.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        status, body = _create(runtime, owner, name="Row92 InUse", privileges=[BOX])
        pid = str(body["profile"]["profile_id"])
        user_id = _account(runtime, owner, "row92.inuse")
        assert _assign(runtime, owner, user_id, pid)[0] == 200
        assert _profile_row(_view(runtime, owner), pid)["assigned_users"] == 1

        status, body = _request(runtime.app, "DELETE", f"{ADMIN}/security-profiles/{pid}", cookie=owner)
        assert (status, body["code"]) == (409, "PROFILE_IN_USE"), body
        assert body["details"]["users"] == 1, body["details"]

        assert _request(
            runtime.app, "PUT", f"{ADMIN}/security-profiles/{pid}",
            body={"expected_revision": 1, "privileges": [BOX, IMPLIER]}, cookie=owner,
        )[0] == 200, "an in-use profile is editable, only its deletion is guarded"
        assert _assign(runtime, owner, user_id, pid, remove=True)[0] == 200
        assert _profile_row(_view(runtime, owner), pid)["assigned_users"] == 0
        status, body = _request(runtime.app, "DELETE", f"{ADMIN}/security-profiles/{pid}", cookie=owner)
        assert status == 200 and body["deleted"] == pid, body
    finally:
        runtime.close()


def test_a_raced_save_answers_revision_conflict_and_an_implies_edge_closes_on_write(tmp_path: Path) -> None:
    """Two halves of the same button: the optimistic lock, and the closure the browser draws for you.

    The dialog sends ``expected_revision`` from the row it rendered (p. 63's edit path), so a second writer
    wins once and the loser is told the list was reloaded. And because ``implies`` is closed by the service,
    ticking *Add Project Activity Codes* stores its edit twin as well - which is the same rule
    ``autoSelectedPrivileges`` applies client-side, so the checkbox and the store agree.
    """

    runtime = open_preview_runtime(tmp_path / "revision-race.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        status, body = _create(runtime, owner, name="Row92 Race", privileges=[IMPLIER])
        assert status == 200, body
        pid = str(body["profile"]["profile_id"])
        assert body["profile"]["privileges"] == sorted([IMPLIER, IMPLIED]), body["profile"]["privileges"]

        status, body = _request(
            runtime.app, "PUT", f"{ADMIN}/security-profiles/{pid}",
            body={"expected_revision": 1, "privileges": [BOX, IMPLIER]}, cookie=owner,
        )
        assert status == 200, body
        assert body["profile"]["revision"] == 2, body["profile"]
        assert body["profile"]["privileges"] == sorted([BOX, IMPLIER, IMPLIED]), body["profile"]

        status, body = _request(
            runtime.app, "PUT", f"{ADMIN}/security-profiles/{pid}",
            body={"expected_revision": 1, "privileges": [BOX]}, cookie=owner,
        )
        assert (status, body["code"]) == (409, "REVISION_CONFLICT"), body
        assert body["details"]["expected_revision"] == 1, body["details"]
        assert _profile_row(_view(runtime, owner), pid)["revision"] == 2, "the refused write moved the row anyway"
    finally:
        runtime.close()


def test_a_viewer_is_refused_the_write_and_a_full_grant_profile_is_mintable(tmp_path: Path) -> None:
    """The wall in front of the same button, and one property of the surface that Help leaves open.

    First half: a viewer sees the dialog as read-only and the route answers
    ``403 ADMIN_PERMISSION_DENIED``, which ``securityFailure`` renders as p. 63's sentence. Second half,
    measured rather than assumed: a project administrator may write one custom profile carrying *every*
    project privilege in the catalogue - ``SUPERUSER_PROFILE_REQUIRES_OWNER`` guards applying the shipped
    superuser row (p. 61), not building an equivalent one - and a session assigned to it holds all 44 boxes.
    p. 61's sentence is about who may *apply* a profile, so this row records the behaviour and leaves the
    question to the administration line rather than deciding it here.
    """

    runtime = open_preview_runtime(tmp_path / "viewer-and-full-grant.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        viewer = runtime.sessions.create(VIEWER).session_id
        status, body = _create(runtime, viewer, name="Row92 Viewer", privileges=[BOX])
        assert (status, body["code"]) == (403, "ADMIN_PERMISSION_DENIED"), body
        assert "details" not in body, body  # the role wall answers without naming a privilege box

        view = _view(runtime, owner)
        keys = [row["key"] for row in view["privileges"]]
        assert len(keys) == 44, len(keys)
        persona = runtime.sessions.create(PERSONA).session_id
        status, body = _create(runtime, persona, name="Row92 Every", privileges=keys)
        assert status == 200, body
        pid = str(body["profile"]["profile_id"])
        assert sorted(body["profile"]["privileges"]) == sorted(keys), len(body["profile"]["privileges"])

        user_id = _account(runtime, owner, "row92.every")
        assert _assign(runtime, persona, user_id, pid)[0] == 200
        session = _session(runtime, user_id, PROJECT)
        mine = _view(runtime, session)
        assert mine["assigned_profile_ids"] == [pid], mine["assigned_profile_ids"]
        assert sorted(mine["effective_privileges"]) == sorted(keys), len(mine["effective_privileges"])
        assert _request(runtime.app, "DELETE", f"{ADMIN}/security-profiles/{pid}", cookie=owner)[0] == 409
    finally:
        runtime.close()
