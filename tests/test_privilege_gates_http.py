"""Runtime evidence that the privilege matrix is applied, not just editable.

Units A and B made Admin > Security Profiles and Admin > Users store the matrix;
this file drives the *workspace* commands those checkboxes describe, through the
same composition the deployed Preview runs (:func:`open_preview_runtime`), so a
green result means assigning a profile really takes a command away and granting
it gives that command — and only that command — back.

Every account here is created through the Admin > Users window itself (p. 76,
"Add"), given project membership, and deleted again before the test returns; the
last assertion of each cycle confirms the user list and the profile list are back
to what they were. The one exception is the reproduction of the owner row, which
is removed through the store because no Administration route may delete it —
that refusal is part of what the test asserts. Project membership has no
Administration route in CUBI yet, so that one step goes through the preview store
and is labelled where it happens.

Guide basis: Administration Guide G57530-01, Chapter 8, PDF pp. 58-78, committed
to this repository inside P6 Professional Help G57535-02, Chapter 12, PDF pp.
481-495. Each assertion cites the page the box is defined on.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.p6_baseline_capture_api import P6_BASELINE_CAPTURE_API_VERSION
from construction_pm.preview.identity_accounts import demo_accounts
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS, PREVIEW_TENANT_ID, DemoUser
from construction_pm.security_profiles import SUPERUSER_GLOBAL_PROFILE_ID

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
P6 = f"/api/projects/{PROJECT}/p6"
AUDIT = f"/api/projects/{PROJECT}/audit"

# The preview ships its demo identities as directory rows (``preview/identity_accounts.py``), so the
# list is never empty. Where a cycle below once asserted ``== []`` it now asserts this: the accounts
# the environment was built with are still exactly there, and nothing of the test's own is left.
SHIPPED_LOGINS = sorted(row.login_name for row in demo_accounts(DEMO_USERS))

# The product owner of the deployed Preview holds ``global_admin``; the preview
# composition has no such demo persona, so the owner identity is composed here.
# No password is involved: preview sessions are opaque server-held tokens.
OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)

DEFAULT_GLOBAL_PROFILE = "sp-global-read-only"
ROOT_WBS = "WBS-RPS-ROOT"

PASSWORD = "Gate-2026-Test!"  # a throwaway test password, never the owner's
RESOURCE = {"resource_id": "GATE-R1", "name": "Gate Crew"}
ROLE = {"role_id": "GATE-ROLE", "name": "Gate Role"}
RISK = {
    "risk_id": "GATE-RK1",
    "title": "Gate Risk",
    "description": "Gate probe",
    "category": "schedule",
    "owner": "Gate Owner",
    "response_strategy": "mitigate",
    "probability": 3,
    "impact": 3,
    "date_identified": "2026-12-05",
}


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
    headers: dict | None = None,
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
    for key, value in (headers or {}).items():
        environ[f"HTTP_{key.upper().replace('-', '_')}"] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _wbs_child(wbs_id: str, code: str) -> dict:
    """A child element of the seeded root; the root itself already exists (p. 71)."""

    return {
        "wbs_id": wbs_id,
        "parent_kind": "wbs",
        "parent_wbs_id": ROOT_WBS,
        "name": f"Gate {code}",
        "code": code,
        "sequence_number": 900 + int(code),
    }


# -- administration surface (Unit A/B), used here as the fixture --------------
def _owner_session(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _create_account(
    runtime, owner: str, login_name: str, *, modules: tuple[str, ...] = ("engineering",)
) -> str:
    """POST Admin > Users > Add (p. 76). Returns the directory user_id.

    The Module Access checkbox is ticked here (p. 60, committed p. 480) because
    the privilege matrix speaks about commands *inside* the application; entry
    itself is the subject of its own scenario below.
    """

    status, body = _request(
        runtime.app,
        "POST",
        f"{ADMIN}/users",
        body={
            "login_name": login_name,
            "personal_name": f"Gate {login_name}",
            "password": PASSWORD,
            "modules": list(modules),
        },
        cookie=owner,
    )
    assert status == 200, body[:400]
    created = _json(body)["user"]
    assert created["global_profile_id"] == DEFAULT_GLOBAL_PROFILE, created
    assert created["module_access"]["engineering"] is ("engineering" in modules), created
    return str(created["user_id"])


def _set_modules(runtime, owner: str, user_id: str, modules: list[str]) -> dict:
    """PUT Admin > Users > Module Access (p. 60, p. 495)."""

    status, body = _request(
        runtime.app,
        "PUT",
        f"{ADMIN}/users/{user_id}/modules",
        body={"modules": modules},
        cookie=owner,
    )
    assert status == 200, body[:400]
    return _json(body)


def _member_session(runtime, user_id: str, *, owner: bool = False) -> str:
    # CUBI has no Administration route for project membership yet, so the
    # membership row is written through the preview store; everything the test
    # then asserts travels over HTTP.
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    roles = frozenset({"global_admin", "project_admin", "planner"}) if owner else frozenset({"planner"})
    return runtime.sessions.create(
        DemoUser(user_id, "Gate User", "کاربر آزمون", "planner", roles)
    ).session_id


def _profile_only_session(runtime, user_id: str) -> str:
    """Sign an account in the way the Users window leaves it.

    ``Add`` stores the account with the ``viewer`` token and gives it its access
    through the assigned profile (G57530-01 pp. 59, 74), so a scenario that asks
    whether the *profile* decides has to carry nothing else. Project membership
    still goes through the preview store, as in :func:`_member_session`.
    """

    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    return runtime.sessions.create(
        DemoUser(user_id, "Gate User", "کاربر آزمون", "viewer", frozenset({"viewer"}))
    ).session_id


def _create_profile(runtime, owner: str, *, scope: str, name: str, privileges: list[str]) -> str:
    status, body = _request(
        runtime.app,
        "POST",
        f"{ADMIN}/security-profiles",
        body={"scope": scope, "name": name, "privileges": privileges},
        cookie=owner,
    )
    assert status == 200, body[:400]
    return _json(body)["profile"]["profile_id"]


def _assign(
    runtime, owner: str, user_id: str, *, scope: str, profile_id: str | None = None
) -> None:
    body: dict = {"scope": scope}
    if profile_id is None:
        body["remove"] = True
        if scope == "project":
            body["project_id"] = PROJECT
    else:
        body["profile_id"] = profile_id
        if scope == "project":
            body["project_id"] = PROJECT
    status, response = _request(
        runtime.app, "PUT", f"{ADMIN}/users/{user_id}/profiles", body=body, cookie=owner
    )
    assert status == 200, response[:400]


def _delete_profile(runtime, owner: str, profile_id: str) -> None:
    status, body = _request(
        runtime.app, "DELETE", f"{ADMIN}/security-profiles/{profile_id}", cookie=owner
    )
    assert status == 200, body[:400]


def _delete_account(runtime, owner: str, user_id: str) -> None:
    status, body = _request(runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner)
    assert status == 200, body[:400]


def _listed_logins(runtime, owner: str) -> list[str]:
    status, body = _request(runtime.app, "GET", f"{ADMIN}/users", cookie=owner)
    assert status == 200, body[:400]
    return sorted(user["login_name"] for user in _json(body)["users"])


def _profile_ids(runtime, owner: str, scope: str) -> list[str]:
    status, body = _request(
        runtime.app, "GET", f"{ADMIN}/security-profiles?scope={scope}", cookie=owner
    )
    assert status == 200, body[:400]
    return sorted(profile["profile_id"] for profile in _json(body)["profiles"])


def _denial(runtime, method: str, path: str, *, cookie: str, body: dict | None = None) -> dict:
    """Run a command that must be refused by the matrix and return its details."""

    status, raw = _request(runtime.app, method, path, body=body, cookie=cookie)
    assert status == 403, raw[:400]
    payload = _json(raw)
    assert payload["code"] == "PRIVILEGE_DENIED", payload
    assert payload["message_key"] == "error.privilege.denied", payload
    # A refused command is not worth retrying, and the dialog must say so.
    assert payload["retryable"] is False, payload
    details = payload["details"]
    assert details["reason"] == "profile-denied", details
    assert details["help_document"] == "G57530-01", details
    assert details["v26_help_document"] == "G57535-02", details
    return details


def _allowed(runtime, method: str, path: str, *, cookie: str, body: dict | None = None,
             headers: dict | None = None) -> tuple[int, dict]:
    status, raw = _request(
        runtime.app, method, path, body=body, cookie=cookie, headers=headers
    )
    payload = _json(raw) if raw else {}
    assert payload.get("code") != "PRIVILEGE_DENIED", (method, path, payload)
    return status, payload


def _audit_actions(runtime, owner: str, action: str = "privilege.denied") -> list[dict]:
    status, body = _request(runtime.app, "GET", AUDIT, cookie=owner)
    assert status == 200, body[:400]
    return [event for event in _json(body)["events"] if event["action"] == action]


# -- the scenarios ------------------------------------------------------------
def test_a_new_account_holds_only_the_default_profile_and_can_write_nothing(
    tmp_path: Path,
) -> None:
    """p. 74: a new user is assigned the default global profile, and p. 61-67 give
    the boxes. The default profile here is the seeded Read Only one, which holds no
    privilege, so every guarded command in the workspace is refused from the first
    request — while reads, which the guide never gated, keep working."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_users = _listed_logins(runtime, owner)
        baseline_profiles = _profile_ids(runtime, owner, "global")
        user_id = _create_account(runtime, owner, "gate.new")
        client = _member_session(runtime, user_id)

        details = _denial(runtime, "POST", f"{P6}/resources", cookie=client, body=RESOURCE)
        assert details["privilege"] == "global.add_resources", details
        assert details["privilege_label"] == "Add Resources", details
        assert details["scope"] == "global", details
        assert details["help_page"] == 62, details
        assert details["v26_page"] == 482, details

        # p. 63 keeps roles in a box of their own; the refusal names that box.
        roles = _denial(runtime, "POST", f"{P6}/roles", cookie=client, body=ROLE)
        assert roles["privilege"] == "global.add_edit_delete_roles", roles
        assert roles["help_page"] == 63, roles
        assert roles["v26_page"] == 483, roles

        # A read is no box of Chapter 8's catalogue, so the window still opens
        # (p. 59). The one read the guide does govern - chapter 10's activity-code
        # dictionary, p. 84 - is the subject of its own scenario below.
        status, _ = _allowed(runtime, "GET", f"{P6}/resources", cookie=client)
        status, _ = _allowed(runtime, "GET", f"{P6}/roles", cookie=client)
        assert status == 200, status

        denied = _audit_actions(runtime, owner)
        # The audit trail is newest-first, and one row per refused command.
        assert sorted(event["entity_id"] for event in denied) == [
            "global.add_edit_delete_roles",
            "global.add_resources",
        ], denied
        assert len(denied) == 2, denied
        resource_event = next(
            event for event in denied if event["entity_id"] == "global.add_resources"
        )
        assert resource_event["detail"]["privilege_label"] == "Add Resources", resource_event
        assert resource_event["detail"]["help_page"] == 62, resource_event
        assert str(resource_event["actor_user_id"]) == user_id, resource_event

        _delete_account(runtime, owner, user_id)
        assert _listed_logins(runtime, owner) == baseline_users
        assert _profile_ids(runtime, owner, "global") == baseline_profiles
    finally:
        runtime.connection.close()


def test_a_profile_grants_exactly_the_box_it_marks(tmp_path: Path) -> None:
    """The matrix is per-row. Giving "Add Resources" (p. 62) opens the resource
    command and leaves "Add/Edit/Delete Roles" (p. 63) refused, on the same account
    and in the same session.

    The resource half also carries the chapter 9 precondition: the command needs
    the privilege *and* a resource grant (p. 79 with p. 58), so the scenario marks
    the All Resource Access checkbox on the way to the grant and asserts the
    distinct refusal code on the way there. The roles half is unaffected, which is
    the point of the row-by-row claim.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_profiles = _profile_ids(runtime, owner, "global")
        user_id = _create_account(runtime, owner, "gate.row")
        client = _member_session(runtime, user_id)

        _denial(runtime, "POST", f"{P6}/resources", cookie=client, body=RESOURCE)

        profile_id = _create_profile(
            runtime, owner, scope="global", name="Gate Resource Adder",
            privileges=["global.add_resources"],
        )
        _assign(runtime, owner, user_id, scope="global", profile_id=profile_id)

        # Chapter 9 says the box is not the whole answer: p. 79, "If a user has no
        # resources access, all global resource-related privileges are ignored",
        # read with p. 58, "By default, new users do not have access to resources".
        # The account was created through Add, which stores the checkbox clear and
        # no resource node, so the command is now refused by resource security - a
        # different code from the matrix denial above, and not a privilege row.
        held = _request(
            runtime.app, "POST", f"{P6}/resources", body=RESOURCE, cookie=client
        )
        assert held[0] == 403, held[1][:400]
        assert _json(held[1])["code"] == "RESOURCE_SECURITY_NO_ACCESS", held[1][:400]

        # The fix is the Users window's own control, Global Access step 4 (p. 59):
        # "To enable access to all resources, mark the All Resource Access checkbox."
        opened = _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/users/{user_id}",
            body={"resource_all_access": True},
            cookie=owner,
        )
        assert opened[0] == 200, opened[1][:400]
        assert _json(opened[1])["user"]["resource_all_access"] is True, opened[1][:400]

        status, created = _allowed(
            runtime, "POST", f"{P6}/resources", cookie=client, body=RESOURCE
        )
        assert status == 200, (status, created)
        assert created["resource"]["resource_id"] == "GATE-R1", created

        still_locked = _denial(runtime, "POST", f"{P6}/roles", cookie=client, body=ROLE)
        assert still_locked["privilege"] == "global.add_edit_delete_roles", still_locked

        # Take the box away by unassigning (the Users dialog's Default row, p. 76)
        # and the command is refused again — the gate reads the store per request.
        _assign(runtime, owner, user_id, scope="global", profile_id=None)
        back_to_default = _denial(
            runtime, "POST", f"{P6}/resources", cookie=client,
            body={"resource_id": "GATE-R2", "name": "Gate Crew 2"},
        )
        assert back_to_default["privilege"] == "global.add_resources", back_to_default

        # Remove what the granted profile created, then the fixture itself.
        revision = int(created["resource"]["record_revision"])
        status, body = _request(
            runtime.app, "DELETE", f"{P6}/resources/GATE-R1",
            body={"expected_revision": revision}, cookie=owner,
        )
        assert status == 200, body[:400]
        _delete_profile(runtime, owner, profile_id)
        _delete_account(runtime, owner, user_id)
        assert _listed_logins(runtime, owner) == SHIPPED_LOGINS
        assert _profile_ids(runtime, owner, "global") == baseline_profiles
    finally:
        runtime.connection.close()


def test_a_project_box_needs_a_project_profile(tmp_path: Path) -> None:
    """p. 68 and p. 77: unless the global profile is Admin Superuser, an account
    cannot touch project data without a project profile. So a global grant alone
    leaves "Add/Edit/Delete WBS Except Costs/Financials" (p. 71) refused, and the
    project profile is what opens it."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_project_profiles = _profile_ids(runtime, owner, "project")
        user_id = _create_account(runtime, owner, "gate.project")
        client = _member_session(runtime, user_id)

        global_id = _create_profile(
            runtime, owner, scope="global", name="Gate Global WBS",
            privileges=["global.add_resources"],
        )
        _assign(runtime, owner, user_id, scope="global", profile_id=global_id)

        denied = _denial(
            runtime, "POST", f"{P6}/wbs", cookie=client, body=_wbs_child("GATE-W1", "91")
        )
        assert denied["privilege"] == "project.add_edit_delete_wbs_except_costs", denied
        assert denied["privilege_label"] == (
            "Add/Edit/Delete WBS Except Costs/Financials"
        ), denied
        assert denied["scope"] == "project", denied
        assert denied["help_page"] == 71, denied
        assert denied["v26_page"] == 491, denied

        wbs_profile_id = _create_profile(
            runtime, owner, scope="project", name="Gate WBS Editor",
            privileges=["project.add_edit_delete_wbs_except_costs"],
        )
        _assign(runtime, owner, user_id, scope="project", profile_id=wbs_profile_id)

        status, node = _allowed(
            runtime, "POST", f"{P6}/wbs", cookie=client, body=_wbs_child("GATE-W1", "91")
        )
        assert status == 201, (status, node)
        assert node["wbs"]["wbs_id"] == "GATE-W1", node

        # The node exists because the profile said so; the same account may delete
        # it again, which also cleans the fixture out of the project.
        status, removed = _allowed(
            runtime, "DELETE", f"{P6}/wbs/GATE-W1",
            cookie=client, body={"expected_revision": int(node["wbs"]["record_revision"])},
        )
        assert status == 200, (status, removed)

        _assign(runtime, owner, user_id, scope="project", profile_id=None)
        _assign(runtime, owner, user_id, scope="global", profile_id=None)
        _delete_profile(runtime, owner, global_id)
        _delete_profile(runtime, owner, wbs_profile_id)
        _delete_account(runtime, owner, user_id)
        assert _profile_ids(runtime, owner, "project") == baseline_project_profiles
    finally:
        runtime.connection.close()


def test_the_activity_journal_splits_edit_from_delete(tmp_path: Path) -> None:
    """p. 72 gives "Delete Activities" its own box even though the reference
    product reaches it from the same activity commands. CUBI's Cut/Copy/Paste and
    delete journal is one route, so the body's operation decides which box applies,
    and the enforcement has to follow it."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_project_profiles = _profile_ids(runtime, owner, "project")
        user_id = _create_account(runtime, owner, "gate.journal")
        client = _member_session(runtime, user_id)
        profile_id = _create_profile(
            runtime, owner, scope="project", name="Gate Editor No Deleter",
            privileges=["project.add_edit_activities_except_relationships"],
        )
        _assign(runtime, owner, user_id, scope="project", profile_id=profile_id)

        journal = f"{P6}/activity-operations"
        denied = _denial(
            runtime, "POST", journal,
            cookie=client, body={"operation": "delete", "activity_ids": ["A-999"]},
        )
        assert denied["privilege"] == "project.delete_activities", denied
        assert denied["privilege_label"] == "Delete Activities", denied
        assert denied["help_page"] == 72, denied
        assert denied["v26_page"] == 492, denied

        # The same account, the same route, the create/update half: the delete box
        # cannot reach it, so the request goes on to the journal's own validation.
        status, payload = _allowed(
            runtime, "POST", journal,
            cookie=client, body={"operation": "update", "activity_ids": ["A-999"]},
        )
        assert status == 400, (status, payload)
        assert payload["code"] == "P6_ACTIVITY_OPERATION_INVALID", payload

        _assign(runtime, owner, user_id, scope="project", profile_id=None)
        _delete_profile(runtime, owner, profile_id)
        _delete_account(runtime, owner, user_id)
        assert _profile_ids(runtime, owner, "project") == baseline_project_profiles
    finally:
        runtime.connection.close()


def test_the_platform_owner_outranks_every_profile(tmp_path: Path) -> None:
    """Product-owner invariant, proved on the command endpoints: a row that holds
    ``global_admin`` keeps every command even while a profile that grants nothing
    is assigned to it, and no Administration route can take that away.

    Two identities for one directory row, because that is how the deployed
    Preview's owner behaves: the session carries ``global_admin`` (what login
    reads out of ``identity_users.roles_json``) and the row is promoted to it the
    same way, so the Users window must also refuse to edit it."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_profiles = _profile_ids(runtime, owner, "global")
        user_id = _create_account(runtime, owner, "gate.owner")
        planner = _member_session(runtime, user_id)
        profile_id = _create_profile(
            runtime, owner, scope="global", name="Gate Nothing", privileges=[]
        )
        _assign(runtime, owner, user_id, scope="global", profile_id=profile_id)

        _denial(runtime, "POST", f"{P6}/resources", cookie=planner, body=RESOURCE)

        # The same account, holding the same empty profile, but signed in with the
        # owner role: the command runs.
        client = runtime.sessions.create(
            DemoUser(
                user_id, "Gate User", "کاربر آزمون", "planner",
                frozenset({"global_admin", "project_admin", "planner"}),
            )
        ).session_id
        status, created = _allowed(
            runtime, "POST", f"{P6}/resources", cookie=client, body=RESOURCE
        )
        assert status == 200, (status, created)
        assert created["resource"]["resource_id"] == "GATE-R1", created

        # Mirror the deployed owner row in the identity store, then show that the
        # Users window cannot restrict or remove it (p. 60, p. 76).
        runtime.connection.execute(
            "UPDATE identity_users SET roles_json = '[\"global_admin\"]',"
            " username = 'GLOBAL_ADMIN_PROBE' WHERE user_id = ?",
            (user_id,),
        )
        runtime.connection.commit()
        for method, path, body in (
            ("PUT", f"{ADMIN}/users/{user_id}", {"status": "inactive"}),
            ("PUT", f"{ADMIN}/users/{user_id}/profiles",
             {"scope": "global", "profile_id": profile_id}),
            ("PUT", f"{ADMIN}/users/{user_id}/modules", {"modules": []}),
            ("DELETE", f"{ADMIN}/users/{user_id}", None),
        ):
            status, raw = _request(runtime.app, method, path, body=body, cookie=owner)
            assert status == 403, (method, raw[:300])
            assert _json(raw)["code"] == "GLOBAL_ADMIN_PROTECTED", (method, raw[:300])

        # Nothing about that account changed, and the command still works.
        row = runtime.connection.execute(
            "SELECT active, roles_json FROM identity_users WHERE user_id = ?", (user_id,)
        ).fetchone()
        assert [str(value) for value in row] == ["1", '["global_admin"]'], row
        status, _ = _allowed(
            runtime, "POST", f"{P6}/resources", cookie=client,
            body={"resource_id": "GATE-R3", "name": "Gate Crew 3"},
        )
        assert status == 200, status

        # The routes may not delete the owner row, so the fixture removes it the
        # way the Unit B test does — through the store, which is the point.
        for resource_id in ("GATE-R1", "GATE-R3"):
            listing = _json(_request(runtime.app, "GET", f"{P6}/resources", cookie=owner)[1])
            record = next(
                (
                    item["resource"]
                    for item in listing["resources"]
                    if item["resource"]["resource_id"] == resource_id
                ),
                None,
            )
            if record is not None:
                status, _ = _request(
                    runtime.app, "DELETE", f"{P6}/resources/{resource_id}",
                    body={"expected_revision": int(record["record_revision"])}, cookie=owner,
                )
                assert status == 200, (resource_id, status)
        for table in (
            "user_security_profiles", "user_module_access", "user_directory_extras",
            "identity_users",
        ):
            runtime.connection.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
        runtime.connection.execute(
            "DELETE FROM preview_project_member WHERE tenant_id = ? AND project_id = ?"
            " AND user_id = ?",
            (PREVIEW_TENANT_ID, PROJECT, user_id),
        )
        runtime.connection.commit()
        _delete_profile(runtime, owner, profile_id)
        assert _listed_logins(runtime, owner) == SHIPPED_LOGINS
        assert _profile_ids(runtime, owner, "global") == baseline_profiles
    finally:
        runtime.connection.close()


def test_risk_document_threshold_and_financial_boxes_are_enforced(
    tmp_path: Path,
) -> None:
    """The four families beside the activity grid, each behind its own box.

    p. 68 defines "Add/Edit/Delete Risks" and folds thresholds into "…Issues and
    Issue Thresholds"; p. 69 defines "Add/Edit/Delete Work Products and
    Documents"; p. 67 defines the financial-period register (a global box reached
    from a project window, like resources and roles). A new account's default
    profile holds none of them, and the granted profile opens only what it marks.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_project_profiles = _profile_ids(runtime, owner, "project")
        user_id = _create_account(runtime, owner, "gate.families")
        client = _member_session(runtime, user_id)

        risk = _denial(runtime, "POST", f"/api/projects/{PROJECT}/risks",
                       cookie=client, body=RISK)
        assert risk["privilege"] == "project.add_edit_delete_risks", risk
        assert risk["help_page"] == 68, risk
        assert risk["v26_page"] == 489, risk

        documents = _denial(runtime, "POST", f"/api/projects/{PROJECT}/documents",
                            cookie=client, body={})
        assert documents["privilege"] == "project.add_edit_delete_documents", documents
        assert documents["help_page"] == 69, documents
        assert documents["v26_page"] == 489, documents

        thresholds = _denial(runtime, "POST", f"/api/projects/{PROJECT}/thresholds",
                             cookie=client, body={})
        assert thresholds["privilege"] == "project.add_edit_delete_issues", thresholds
        assert thresholds["help_page"] == 68, thresholds
        assert thresholds["v26_page"] == 488, thresholds

        periods = _denial(runtime, "POST", f"{P6}/financial-periods",
                          cookie=client, body={})
        assert periods["privilege"] == (
            "global.add_edit_delete_financial_period_calendars"
        ), periods
        assert periods["help_page"] == 67, periods
        assert periods["v26_page"] == 487, periods

        # Opening the risk box does not open the document box beside it.
        profile_id = _create_profile(
            runtime, owner, scope="project", name="Gate Risk Editor",
            privileges=["project.add_edit_delete_risks"],
        )
        _assign(runtime, owner, user_id, scope="project", profile_id=profile_id)
        status, created = _allowed(
            runtime, "POST", f"/api/projects/{PROJECT}/risks",
            cookie=client, body=RISK, headers={"Idempotency-Key": "gate-risk-1"},
        )
        assert status == 200, (status, created)
        assert created["risk_id"] == "GATE-RK1", created

        still_locked = _denial(runtime, "POST", f"/api/projects/{PROJECT}/documents",
                               cookie=client, body={})
        assert still_locked["privilege"] == "project.add_edit_delete_documents", still_locked

        # The same box that created the risk removes it again.
        status, removed = _allowed(
            runtime, "DELETE", f"/api/projects/{PROJECT}/risks/GATE-RK1",
            cookie=client, body={"expected_revision": int(created["revision"])},
        )
        assert status == 200, (status, removed)

        _assign(runtime, owner, user_id, scope="project", profile_id=None)
        _delete_profile(runtime, owner, profile_id)
        _delete_account(runtime, owner, user_id)
        assert _listed_logins(runtime, owner) == SHIPPED_LOGINS
        assert _profile_ids(runtime, owner, "project") == baseline_project_profiles
    finally:
        runtime.connection.close()


def test_an_unnamed_command_keeps_the_coarse_role_answer(tmp_path: Path) -> None:
    """The gate is bounded by what Chapter 8 names. Resource assignment has no box
    of its own among the 55 global and 44 project privileges, so a profile that
    grants nothing must leave that route exactly as it was — answered by the coarse
    policy and the request validator, never by PRIVILEGE_DENIED."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        user_id = _create_account(runtime, owner, "gate.unmapped")
        client = _member_session(runtime, user_id)
        profile_id = _create_profile(
            runtime, owner, scope="project", name="Gate Nothing Here", privileges=[]
        )
        _assign(runtime, owner, user_id, scope="project", profile_id=profile_id)

        status, payload = _allowed(
            runtime, "POST", f"{P6}/resource-assignments", cookie=client, body={}
        )
        assert status == 400, (status, payload)
        assert payload["code"] == "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID", payload

        # A guarded sibling on the same page is refused, so the pass-through above
        # is a scope decision, not a gate that never ran.
        denied = _denial(
            runtime, "POST", f"{P6}/wbs", cookie=client, body=_wbs_child("GATE-W7", "97")
        )
        assert denied["privilege"] == "project.add_edit_delete_wbs_except_costs", denied
        # The refusal happened before the handler: the node was not created.
        listing = _json(_request(runtime.app, "GET", f"{P6}/wbs", cookie=owner)[1])
        assert "GATE-W7" not in [node["wbs"]["wbs_id"] for node in listing["wbs_nodes"]]

        _assign(runtime, owner, user_id, scope="project", profile_id=None)
        _delete_profile(runtime, owner, profile_id)
        _delete_account(runtime, owner, user_id)
        assert _listed_logins(runtime, owner) == SHIPPED_LOGINS
    finally:
        runtime.connection.close()


def test_the_module_access_checkbox_decides_entry(tmp_path: Path) -> None:
    """p. 60, committed p. 480: "mark the checkbox … enables the user to access
    the application".

    The matrix gates commands; this gates the environment, so it speaks before
    any command does — reads included — and it says something different from
    ``PRIVILEGE_DENIED``. Ticking the box has to be enough to get back in
    without a new session, and clearing it again has to lock the door again.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_users = _listed_logins(runtime, owner)
        user_id = _create_account(runtime, owner, "gate.entry", modules=())
        client = _member_session(runtime, user_id)

        def module_denial(method: str, path: str) -> dict:
            status, raw = _request(runtime.app, method, path, body={}, cookie=client)
            assert status == 403, raw[:400]
            payload = _json(raw)
            assert payload["code"] == "MODULE_ACCESS_DENIED", payload
            assert payload["message_key"] == "error.module.denied", payload
            details = payload["details"]
            assert details["reason"] == "module-denied", details
            assert details["module"] == "engineering", details
            assert details["help_document"] == "G57530-01", details
            assert details["help_page"] == 60, details
            assert details["v26_help_document"] == "G57535-02", details
            assert details["v26_page"] == 480, details
            return details

        # A read and a write are refused for the same reason: the account may not
        # enter, which is a different claim from lacking a command.
        module_denial("GET", f"{P6}/wbs")
        module_denial("POST", f"{P6}/wbs")

        # Sign-in state stays reachable, or the refusal would strand the account.
        status, who = _allowed(runtime, "GET", "/api/session", cookie=client)
        assert status == 200, who
        assert who["user_id"] == user_id, who

        events = _audit_actions(runtime, owner, "module.denied")
        assert [event["entity_id"] for event in events][:1] == ["engineering"], events
        assert all(event["actor_user_id"] == user_id for event in events), events

        # The owner is unaffected by another account's refusal, and can tick the box.
        status, listing = _allowed(runtime, "GET", f"{P6}/wbs", cookie=owner)
        assert status == 200, listing
        _set_modules(runtime, owner, user_id, ["engineering"])

        # Same cookie, same session: entry is decided per request, not at sign-in.
        status, granted = _allowed(runtime, "GET", f"{P6}/wbs", cookie=client)
        assert status == 200, granted
        # And now the matrix is the one answering, not the module gate.
        details = _denial(runtime, "POST", f"{P6}/wbs", cookie=client,
                          body=_wbs_child("GATE-W9", "99"))
        assert details["privilege"] == "project.add_edit_delete_wbs_except_costs", details

        _set_modules(runtime, owner, user_id, [])
        module_denial("GET", f"{P6}/wbs")
        assert "GATE-W9" not in [
            node["wbs"]["wbs_id"]
            for node in _json(_request(runtime.app, "GET", f"{P6}/wbs", cookie=owner)[1])["wbs_nodes"]
        ]

        _delete_account(runtime, owner, user_id)
        assert _listed_logins(runtime, owner) == baseline_users
    finally:
        runtime.connection.close()


def test_the_activity_code_dictionary_follows_project_access(tmp_path: Path) -> None:
    """G57530-01 p. 84, chapter 10, over the composition the Preview runs.

    "The EPS-level activity codes that a user has access to is based on their project
    access", and step 3 of the same page: "Assign a project profile to the user. The
    project profile determines the privileges for all aspects of a project." The
    committed engineering help states the same paragraph at p. 503 and describes the
    dictionary as a read of the accessible levels at p. 523. So the code dictionary is
    project information, and p. 78's Note decides what a missing project profile means
    for it - while an account the Administration window has never assigned a profile to
    keeps the answer it had before this rule existed.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    owner = _owner_session(runtime)
    baseline_users = _listed_logins(runtime, owner)
    baseline_profiles = _profile_ids(runtime, owner, "project")

    def refused(method: str, path: str, *, cookie: str) -> dict:
        """A refusal of this kind: the matrix, but the project-access rule (p. 84)."""

        status, raw = _request(runtime.app, method, path, cookie=cookie)
        payload = _json(raw)
        assert status == 403, (status, payload)
        assert payload["code"] == "PRIVILEGE_DENIED", payload
        assert payload["retryable"] is False, payload
        details = payload["details"]
        assert details["reason"] == "no-assigned-row", details
        assert details["help_document"] == "G57530-01", details
        assert details["v26_help_document"] == "G57535-02", details
        return details

    try:
        account = _create_account(runtime, owner, "gate.codes")
        cookie = _member_session(runtime, account)

        # Created through Admin > Users, so a global profile row exists (p. 74) and the
        # matrix has spoken - but no project profile, which is exactly p. 78's case.
        details = refused("GET", f"{P6}/codes", cookie=cookie)
        assert details["privilege"] == "project.access"
        assert details["privilege_label"] == "Project access (project profile)"
        assert details["help_page"] == 84
        assert details["v26_page"] == 503
        assert details["route"] == (
            "GET /api/projects/<id>/p6/codes[/<code_id>] and /p6/code-assignments"
        )
        # The same rule owns the value assignments read, and a refusal is recorded.
        refused("GET", f"{P6}/code-assignments", cookie=cookie)
        denied = _audit_actions(runtime, owner, "project.access.denied")
        assert [event["project_id"] for event in denied] == [PROJECT, PROJECT], denied
        assert denied[0]["detail"]["privilege"] == "project.access", denied

        # A profile of its own for this project opens the dictionary: the row, not the
        # boxes inside it, is what chapter 10 asks about.
        profile = _create_profile(
            runtime,
            owner,
            scope="project",
            name="Gate Code Reader",
            privileges=["project.add_project_activity_codes"],
        )
        _assign(runtime, owner, account, scope="project", profile_id=profile)
        status, payload = _allowed(runtime, "GET", f"{P6}/codes", cookie=cookie)
        assert status == 200, payload
        assert payload["contract_version"]

        # The width comes from the element the project names (p. 60). Move the row onto
        # an element that governs nothing here and the dictionary closes again; give the
        # account an element that owns a project of its own and only that one opens.
        status, body = _request(
            runtime.app,
            "POST",
            f"{P6}/obs-nodes",
            body={"obs_id": "obs-gate-codes", "code": "GC", "name": "Gate Codes"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        _assign(runtime, owner, account, scope="project")  # remove the project row
        status, body = _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/users/{account}/profiles",
            body={
                "scope": "project",
                "obs_id": "obs-gate-codes",
                "profile_id": profile,
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        refused("GET", f"{P6}/codes", cookie=cookie)

        status, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            body={
                "project_id": "GATE-CODES-B",
                "name": "Gate Code Scope",
                "obs_id": "obs-gate-codes",
            },
            cookie=owner,
        )
        # Creating a project answers 201 here, the same as any other project child.
        assert status == 201, body[:400]
        # Membership has no Administration route yet (see the note on
        # ``_member_session``); the row is written through the preview store so the
        # request can reach the project at all. The project itself lives only in this
        # test's temporary database.
        runtime.store.add_members(PREVIEW_TENANT_ID, "GATE-CODES-B", [account])
        status, payload = _allowed(
            runtime,
            "GET",
            "/api/projects/GATE-CODES-B/p6/codes",
            cookie=cookie,
        )
        assert status == 200, payload
        assert payload["contract_version"]
        # The element row does not reach back to the project that names no element.
        refused("GET", f"{P6}/codes", cookie=cookie)

        # Admin Superuser needs no project profile at all (p. 78, p. 61).
        _assign(
            runtime,
            owner,
            account,
            scope="global",
            profile_id="sp-global-admin-superuser",
        )
        status, payload = _allowed(runtime, "GET", f"{P6}/codes", cookie=cookie)
        assert status == 200, payload

        # The owner is never restricted by a missing row (D-44).
        status, payload = _allowed(
            runtime, "GET", f"{P6}/codes", cookie=_owner_session(runtime)
        )
        assert status == 200, payload

        # And an account the window never assigned anything to keeps the answer this
        # route gave before chapter 10 was enforced: no matrix refusal, no new label.
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, ["gate.legacy"])
        legacy = runtime.sessions.create(
            DemoUser(
                "gate.legacy", "Legacy", "کاربر پیشین", "planner", frozenset({"planner"})
            )
        ).session_id
        status, payload = _allowed(runtime, "GET", f"{P6}/codes", cookie=legacy)
        assert status == 200, payload

        _assign(runtime, owner, account, scope="global")
        status, body = _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/users/{account}/profiles",
            body={"scope": "project", "obs_id": "obs-gate-codes", "remove": True},
            cookie=owner,
        )
        assert status == 200, body[:400]
        _delete_profile(runtime, owner, profile)
        _delete_account(runtime, owner, account)
        assert _listed_logins(runtime, owner) == baseline_users
        assert _profile_ids(runtime, owner, "project") == baseline_profiles
    finally:
        runtime.connection.close()


def test_the_admin_superuser_profile_opens_the_users_window_it_describes(
    tmp_path: Path,
) -> None:
    """p. 63 gives "Add/Edit/Delete Users" to the Global Privileges matrix and p. 67
    says a superuser profile holds every privilege of its scope. An account created
    in the Users window has no coarse Engineering role to say that with, so the
    profile has to be what opens the window.

    The refusal this scenario pins down was the coarse pre-check in front of the
    write, not the write's own gate: the account's ``GET .../security/effective``
    reported ``can_edit_users`` while ``POST .../users`` answered
    ``ADMIN_PERMISSION_DENIED`` on the same session.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_users = _listed_logins(runtime, owner)
        subject = _create_account(runtime, owner, "gate.super")
        client = _profile_only_session(runtime, subject)
        new_user = {
            "login_name": "gate.created",
            "personal_name": "Gate Created",
            "password": PASSWORD,
            "modules": ["engineering"],
        }

        # The default global profile is Read Only and holds no box (p. 74), so the
        # window stays closed. That refusal is the guide's, and it is unchanged.
        status, payload = _allowed(
            runtime, "POST", f"{ADMIN}/users", cookie=client, body=new_user
        )
        assert status == 403, payload
        assert payload["code"] == "ADMIN_PERMISSION_DENIED", payload

        _assign(
            runtime,
            owner,
            subject,
            scope="global",
            profile_id=SUPERUSER_GLOBAL_PROFILE_ID,
        )
        status, payload = _allowed(
            runtime, "POST", f"{ADMIN}/users", cookie=client, body=new_user
        )
        assert status == 200, payload
        created = payload["user"]
        assert created["login_name"] == "gate.created", created

        # The box belongs to the profile, not to whatever the new account becomes:
        # the account it just created holds only the default profile (p. 74).
        created_client = _profile_only_session(runtime, str(created["user_id"]))
        status, payload = _allowed(
            runtime,
            "POST",
            f"{ADMIN}/users",
            cookie=created_client,
            body={**new_user, "login_name": "gate.deeper"},
        )
        assert status == 403, payload
        assert payload["code"] == "ADMIN_PERMISSION_DENIED", payload

        # Reassigning the default profile takes the box back (p. 74).
        _assign(
            runtime, owner, subject, scope="global", profile_id=DEFAULT_GLOBAL_PROFILE
        )
        status, payload = _allowed(
            runtime,
            "POST",
            f"{ADMIN}/users",
            cookie=client,
            body={**new_user, "login_name": "gate.again"},
        )
        assert status == 403, payload

        _delete_account(runtime, owner, str(created["user_id"]))
        _delete_account(runtime, owner, subject)
        assert _listed_logins(runtime, owner) == baseline_users
    finally:
        runtime.connection.close()


def test_a_marked_project_box_opens_the_command_it_marks(tmp_path: Path) -> None:
    """Chapter 8 pairs every project box with a command (pp. 68-73, committed as
    "Add/Edit/Delete Project Baselines" on v26 p. 488). Marking only that box on a
    project profile opens baseline capture for an account that carries no coarse
    Engineering role, and leaves the boxes it did not mark refused.

    The capture route checks the coarse ``PROJECT_WRITE`` permission inside the
    application service after the matrix has already granted the command. Without
    the grant carried through, a Project Superuser's own privilege list says the box
    is held while the command answers 403 - the asymmetry this scenario closes.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_users = _listed_logins(runtime, owner)
        baseline_profiles = _profile_ids(runtime, owner, "project")
        subject = _create_account(runtime, owner, "gate.baseline")
        client = _profile_only_session(runtime, subject)
        capture = {
            "contract_version": P6_BASELINE_CAPTURE_API_VERSION,
            "expected_revision": 1,
            "baseline_id": "GATE-BL-1",
            "name": "Gate baseline",
            "baseline_type": "PRIMARY",
        }

        # Only the default global profile so far: p. 68 and p. 77 keep a user out of
        # project commands without a project profile, and the gate says so by name.
        details = _denial(
            runtime, "POST", f"{P6}/baselines/capture", cookie=client, body=capture
        )
        assert details["privilege"] == "project.add_edit_delete_project_baselines", details

        profile = _create_profile(
            runtime,
            owner,
            scope="project",
            name="Gate Baselines Only",
            privileges=["project.add_edit_delete_project_baselines"],
        )
        _assign(runtime, owner, subject, scope="project", profile_id=profile)

        status, payload = _allowed(
            runtime,
            "POST",
            f"{P6}/baselines/capture",
            cookie=client,
            body={**capture, "baseline_id": "GATE-BL-2"},
        )
        # Whatever the project itself answers - created, replayed, stale revision or
        # a schedule snapshot the demo project does not hold - it is no longer a
        # refusal of the account's role.
        assert status != 403, (status, payload)
        assert payload.get("code") not in {
            "AUTHORIZATION_PERMISSION_DENIED",
            "PRIVILEGE_DENIED",
        }, payload

        # One box opens one command: the unmarked WBS box stays refused (p. 71).
        refused = _denial(
            runtime, "POST", f"{P6}/wbs", cookie=client, body=_wbs_child("GATE-W2", "7")
        )
        assert refused["privilege"] == "project.add_edit_delete_wbs_except_costs", refused

        _assign(runtime, owner, subject, scope="project", profile_id=None)
        _delete_profile(runtime, owner, profile)
        _delete_account(runtime, owner, subject)
        assert _listed_logins(runtime, owner) == baseline_users
        assert _profile_ids(runtime, owner, "project") == baseline_profiles
    finally:
        runtime.connection.close()
