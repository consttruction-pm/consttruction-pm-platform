"""Account types and project collaboration, witnessed through the live backend.

The owner's decision separates *who you are* (exactly three account types) from
*what you may do in one project* (Read, Write, Limited WBS Read, plus the two
independent management permissions). Nothing here is a Frontend assertion: every
check is an HTTP request answered by the WSGI application running on SQLite, and
every refusal is a backend status code with a backend error code.

The witnesses, in the order the decision lists them:

* a Pro User registers, owns a personal space, creates a first project with no
  organizational membership, and manages its collaborators;
* a project grant is per project and per level, and revoking it cuts access on the
  next request;
* Limited WBS Read really removes the other branches from the WBS read, the activity
  read and the control-room read, so out-of-scope data is not retrievable via API;
* a Free User reaches the form it was selected for and nothing else;
* Global Admin stays the system owner's exception and is never reachable from a
  project invitation or the Users window;
* accounts, projects and grants survive reopening the database, which is what the
  additive migration promises.
"""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any

import pytest

from construction_pm.application.authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_GLOBAL_ADMIN,
    ACCOUNT_PRO_USER,
)
from construction_pm.free_user_forms import SqlFreeUserFormStore
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DemoUser

TENANT = "cubi-preview-tenant"
ORG_FORM = "change-request-form"


def _persona(
    user_id: str,
    *,
    roles: frozenset[str] = frozenset(),
    account_type: str = ACCOUNT_PRO_USER,
) -> DemoUser:
    return DemoUser(user_id, user_id, user_id, user_id, roles, account_type)


OWNER = _persona("acct-owner")
PEER = _persona("acct-peer")
SECOND = _persona("acct-second")
THIRD = _persona("acct-third")
FREE = _persona("acct-free", account_type=ACCOUNT_FREE_USER)
UNSELECTED_FREE = _persona("acct-free-none", account_type=ACCOUNT_FREE_USER)
SYSTEM_OWNER = _persona("acct-system-owner", roles=frozenset({"global_admin"}))


def _request(
    app,
    method: str,
    path: str,
    *,
    cookie: str | None = None,
    body: Any = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """One real request through the preview WSGI application."""

    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    route, marker, query = path.partition("?")
    environ = {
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
    if cookie:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ[f"HTTP_{key.upper().replace('-', '_')}"] = value
    seen: dict[str, str] = {}

    def start_response(status, response_headers, exc_info=None):
        seen.setdefault("status", str(status))

    payload = b"".join(app(environ, start_response))
    try:
        document = json.loads(payload.decode("utf-8"))
    except ValueError:
        document = {}
    return int(seen["status"].split(" ", 1)[0]), document


class World:
    """The preview runtime plus the calls every acceptance test repeats."""

    def __init__(self, runtime) -> None:
        self.runtime = runtime
        self.cookies: dict[str, str] = {}

    def session(self, persona: DemoUser) -> str:
        if persona.user_id not in self.cookies:
            self.cookies[persona.user_id] = self.runtime.sessions.create(persona).session_id
        return self.cookies[persona.user_id]

    def get(self, path, who, **kwargs):
        return _request(self.runtime.app, "GET", path, cookie=self.session(who), **kwargs)

    def post(self, path, who, body=None, **kwargs):
        return _request(
            self.runtime.app, "POST", path, cookie=self.session(who), body=body, **kwargs
        )

    def put(self, path, who, body=None, **kwargs):
        return _request(
            self.runtime.app, "PUT", path, cookie=self.session(who), body=body, **kwargs
        )

    def patch(self, path, who, body=None, **kwargs):
        return _request(
            self.runtime.app, "PATCH", path, cookie=self.session(who), body=body, **kwargs
        )

    def delete(self, path, who, **kwargs):
        return _request(
            self.runtime.app, "DELETE", path, cookie=self.session(who), **kwargs
        )

    def create_project(self, who, project_id: str, name: str = "Project") -> dict[str, Any]:
        status, document = self.post(
            "/api/projects", who, {"project_id": project_id, "name": name}
        )
        assert status == 201, document
        return document["context"]

    def add_wbs(self, who, project_id: str, wbs_id: str, parent: str | None, *, name: str = ""):
        return self.post(
            f"/api/projects/{project_id}/p6/wbs",
            who,
            {
                "wbs_id": wbs_id,
                "parent_kind": "project" if parent is None else "wbs",
                "parent_wbs_id": parent,
                "code": wbs_id,
                "name": name or wbs_id,
                "sequence_number": len(wbs_id) * 10,
            },
        )

    def wbs_ids(self, who, project_id: str) -> list[str]:
        status, document = self.get(f"/api/projects/{project_id}/p6/wbs", who)
        assert status == 200, document
        return [node["wbs"]["wbs_id"] for node in document.get("wbs_nodes", [])]

    def invite(self, who, project_id: str, target: str, level: str, **fields):
        return self.post(
            f"/api/projects/{project_id}/collaboration/members",
            who,
            {"target_user_id": target, "level": level, **fields},
        )

    def member(self, who, project_id: str, target: str) -> dict[str, Any]:
        status, document = self.get(f"/api/projects/{project_id}/collaboration/members", who)
        assert status == 200, document
        rows = [row for row in document.get("members", []) if row.get("user_id") == target]
        assert rows, document
        return rows[0]

    def create_project_form(self, who, project_id: str, template_id: str) -> None:
        """Publish a project form cloned from the organization library."""

        status, document = self.get(f"/api/forms/organization/templates/{ORG_FORM}", who)
        assert status == 200, document
        payload = dict(document.get("payload") or {})
        assert payload, document
        payload["template_id"] = template_id
        status, created = self.post(
            f"/api/projects/{project_id}/forms/templates",
            who,
            {"template": payload, "publish": True, "change_reason": "acceptance"},
        )
        assert status == 200, created
        assert created.get("status") == "published", created


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    database = tmp_path_factory.mktemp("account-types") / "accounts.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    try:
        yield World(runtime)
    finally:
        runtime.connection.close()


# --- Pro User ---------------------------------------------------------------


def test_a_pro_user_creates_a_first_project_without_any_organizational_membership(world):
    """No role, no organization, no approval: the account owns its own space."""

    assert OWNER.account_type == ACCOUNT_PRO_USER
    status, document = world.get("/api/projects", OWNER)
    assert status == 200, document
    assert document.get("projects") == []

    context = world.create_project(OWNER, "acct-first", "First")
    assert context["account_type"] == ACCOUNT_PRO_USER
    assert context["user_id"] == OWNER.user_id
    # The creator owns this project and holds both independent management permissions
    # in it - and nothing outside it.
    assert context["is_project_owner"] is True
    assert context["can_manage_members"] is True
    assert context["can_manage_settings"] is True
    assert context["project_level"] == "write"
    assert context["legacy_unclassified"] is False
    # wbs_roots is a JSON list in the contract, not a Python repr.
    assert context["wbs_roots"] == []

    status, document = world.get("/api/projects/acct-first", OWNER)
    assert status == 200, document
    assert document["project"]["project_id"] == "acct-first"

    status, document = world.get("/api/projects", OWNER)
    assert status == 200, document
    assert "acct-first" in {row["project_id"] for row in document.get("projects", [])}


def test_another_pro_user_sees_nothing_of_that_project(world):
    """One account's project is not reachable by an account with no row in it."""

    assert "WBS-acct-first" in world.wbs_ids(OWNER, "acct-first")
    for path in (
        "/api/projects/acct-first",
        "/api/projects/acct-first/p6/wbs",
        "/api/projects/acct-first/collaboration/members",
    ):
        status, document = world.get(path, PEER)
        assert status == 403, (path, document)
        assert document["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", (path, document)
    status, document = world.get("/api/projects", PEER)
    assert status == 200, document
    assert "acct-first" not in {row["project_id"] for row in document.get("projects", [])}


# --- project levels ---------------------------------------------------------


def test_the_creator_invites_levels_and_revoking_cuts_access_immediately(world):
    status, grant = world.invite(OWNER, "acct-first", PEER.user_id, "read")
    assert status == 201, grant
    body = grant["grant"]
    assert body["level"] == "read"
    assert body["is_owner"] is False
    assert body["can_manage_members"] is False
    assert body["can_manage_settings"] is False
    assert body["legacy_unclassified"] is False
    assert body["granted_by"] == OWNER.user_id

    status, document = world.get("/api/projects/acct-first", PEER)
    assert status == 200, document
    status, document = world.post(
        "/api/projects/acct-first/p6/wbs",
        PEER,
        {
            "wbs_id": "SHOULD-NOT-EXIST",
            "parent_kind": "wbs",
            "parent_wbs_id": "WBS-acct-first",
            "code": "x",
            "name": "x",
            "sequence_number": 1,
        },
    )
    assert status == 403, document
    assert document["code"] == "AUTHORIZATION_PERMISSION_DENIED"
    # A reader has no member management either.
    status, document = world.patch(
        "/api/projects/acct-first/collaboration/members/acct-owner", PEER, {"level": "write"}
    )
    assert status == 403, document

    status, document = world.patch(
        "/api/projects/acct-first/collaboration/members/acct-peer", OWNER, {"level": "write"}
    )
    assert status == 200, document
    assert document["grant"]["level"] == "write"
    status, document = world.post(
        "/api/projects/acct-first/p6/wbs",
        PEER,
        {
            "wbs_id": "PEER-WRITE",
            "parent_kind": "wbs",
            "parent_wbs_id": "WBS-acct-first",
            "code": "pw",
            "name": "Peer write",
            "sequence_number": 2,
        },
    )
    assert status == 201, document
    assert "PEER-WRITE" in world.wbs_ids(OWNER, "acct-first")

    status, document = world.delete(
        "/api/projects/acct-first/collaboration/members/acct-peer", OWNER
    )
    assert status == 200, document
    assert document["revocation"]["revoked"] is True
    # The very next request is refused: there is no cached grant to wait out.
    status, document = world.get("/api/projects/acct-first/p6/wbs", PEER)
    assert status == 403, document
    status, document = world.get("/api/projects/acct-first", PEER)
    assert status == 403, document
    # The owner may invite the same person again.
    assert world.invite(OWNER, "acct-first", PEER.user_id, "read")[0] == 201


def test_read_and_write_are_independent_grants_in_each_project(world):
    """One account holds different levels in different projects at the same time."""

    world.create_project(SECOND, "acct-alpha", "Alpha")
    world.create_project(THIRD, "acct-beta", "Beta")
    # A project of Alpha's owner that PEER is never invited to.
    world.create_project(SECOND, "acct-locked", "Locked")
    assert world.invite(SECOND, "acct-alpha", PEER.user_id, "read")[0] == 201
    assert world.invite(THIRD, "acct-beta", PEER.user_id, "write")[0] == 201

    def write(project_id: str):
        return world.post(
            f"/api/projects/{project_id}/p6/wbs",
            PEER,
            {
                "wbs_id": f"TRY-{project_id}",
                "parent_kind": "wbs",
                "parent_wbs_id": f"WBS-{project_id}",
                "code": "t",
                "name": "Try",
                "sequence_number": 3,
            },
        )

    status, document = write("acct-alpha")
    assert status == 403, document
    status, document = write("acct-beta")
    assert status == 201, document
    status, document = write("acct-locked")
    assert status == 403, document

    assert world.member(SECOND, "acct-alpha", PEER.user_id)["level"] == "read"
    assert world.member(THIRD, "acct-beta", PEER.user_id)["level"] == "write"
    status, document = world.get("/api/projects", PEER)
    listed = {row["project_id"] for row in document.get("projects", [])}
    assert {"acct-alpha", "acct-beta"} <= listed, listed
    # Membership of one project grants no reach into another one of the same owner.
    assert "acct-locked" not in listed, listed
    status, document = world.get("/api/projects/acct-locked", PEER)
    assert status == 403, document
    assert document["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", document


def test_member_management_is_independent_of_read_and_cannot_be_passed_on(world):
    """A member manager may invite, but only the owner grants the management rows."""

    world.create_project(SECOND, "acct-gamma", "Gamma")
    status, grant = world.invite(
        SECOND, "acct-gamma", PEER.user_id, "read", can_manage_members=True
    )
    assert status == 201, grant
    assert grant["grant"]["can_manage_members"] is True
    # Read plus member management: still no write.
    status, document = world.post(
        "/api/projects/acct-gamma/p6/wbs",
        PEER,
        {
            "wbs_id": "GAMMA-WRITE",
            "parent_kind": "wbs",
            "parent_wbs_id": "WBS-acct-gamma",
            "code": "g",
            "name": "G",
            "sequence_number": 1,
        },
    )
    assert status == 403, document
    # The delegated member manager can invite, and cannot hand a management
    # permission on: the request is refused rather than silently narrowed.
    status, document = world.invite(
        PEER, "acct-gamma", THIRD.user_id, "read", can_manage_members=True
    )
    assert status == 403, document
    assert document["code"] == "PROJECT_MANAGEMENT_PERMISSION_OWNER_ONLY", document
    status, document = world.invite(PEER, "acct-gamma", THIRD.user_id, "read")
    assert status == 201, document
    assert document["grant"]["can_manage_members"] is False
    assert document["grant"]["can_manage_settings"] is False
    # Settings management is the other independent permission, owner-granted only.
    status, document = world.patch(
        "/api/projects/acct-gamma/collaboration/members/acct-peer",
        SECOND,
        {"can_manage_settings": True},
    )
    assert status == 200, document
    assert document["grant"]["can_manage_settings"] is True
    assert document["grant"]["can_manage_members"] is True
    assert document["grant"]["level"] == "read"
    # A member manager may not hand a management permission to anyone - not to a
    # colleague, and not to itself. The attempt is refused, and both rows stay exactly
    # as the owner wrote them.
    status, document = world.patch(
        "/api/projects/acct-gamma/collaboration/members/acct-third",
        PEER,
        {"level": "read", "can_manage_members": True},
    )
    assert status == 403, document
    assert document["code"] == "PROJECT_MANAGEMENT_PERMISSION_OWNER_ONLY", document
    status, document = world.patch(
        "/api/projects/acct-gamma/collaboration/members/acct-peer",
        PEER,
        {"level": "read", "can_manage_settings": True, "can_manage_members": False},
    )
    assert status == 403, document
    assert document["code"] == "PROJECT_MANAGEMENT_PERMISSION_OWNER_ONLY", document
    assert world.member(SECOND, "acct-gamma", THIRD.user_id)["can_manage_members"] is False
    row = world.member(SECOND, "acct-gamma", PEER.user_id)
    assert row["can_manage_members"] is True, row
    assert row["can_manage_settings"] is True, row
    assert row["level"] == "read", row


# --- Limited WBS Read -------------------------------------------------------


def test_limited_wbs_read_hides_other_branches_in_the_backend_and_the_api(world):
    context = world.create_project(OWNER, "acct-scope", "Scope")
    assert context["project_id"] == "acct-scope"
    root = "WBS-acct-scope"
    for branch in ("SCOPE-A", "SCOPE-B"):
        assert world.add_wbs(OWNER, "acct-scope", branch, root)[0] == 201
    assert world.add_wbs(OWNER, "acct-scope", "SCOPE-A-1", "SCOPE-A")[0] == 201
    assert world.add_wbs(OWNER, "acct-scope", "SCOPE-B-1", "SCOPE-B")[0] == 201
    assert set(world.wbs_ids(OWNER, "acct-scope")) == {
        root,
        "SCOPE-A",
        "SCOPE-A-1",
        "SCOPE-B",
        "SCOPE-B-1",
    }

    status, grant = world.invite(
        OWNER, "acct-scope", PEER.user_id, "limited_wbs_read", wbs_roots=["SCOPE-A"]
    )
    assert status == 201, grant
    assert grant["grant"]["wbs_scope_limited"] is True
    assert grant["grant"]["wbs_roots"] == ["SCOPE-A"]

    visible = world.wbs_ids(PEER, "acct-scope")
    assert set(visible) == {"SCOPE-A", "SCOPE-A-1"}
    for hidden in (root, "SCOPE-B", "SCOPE-B-1"):
        assert hidden not in visible
        status, document = world.get(f"/api/projects/acct-scope/p6/wbs/{hidden}", PEER)
        assert status == 404, (hidden, document)
        assert document["code"] == "P6_WBS_MASTER_NOT_FOUND", (hidden, document)

    # The owner still sees the whole tree; the restriction lives in the member's row.
    assert "SCOPE-B" in world.wbs_ids(OWNER, "acct-scope")

    # A second backend surface that reads the same tree narrows the same way, so the
    # hidden branch is not retrievable by asking a different API.
    status, document = world.get(
        "/api/v2/workspace/control-room/read",
        PEER,
        headers={
            "X-Tenant-Id": TENANT,
            "X-Project-Id": "acct-scope",
            "X-Project-Revision": "0",
        },
    )
    assert status == 200, document
    scoped = {node.get("id") or node.get("wbs_id") for node in document["workspace"]["wbs_nodes"]}
    assert scoped == {"SCOPE-A", "SCOPE-A-1"}, scoped
    status, document = world.get(
        "/api/v2/workspace/control-room/read",
        OWNER,
        headers={
            "X-Tenant-Id": TENANT,
            "X-Project-Id": "acct-scope",
            "X-Project-Revision": "0",
        },
    )
    assert status == 200, document
    whole = {node.get("id") or node.get("wbs_id") for node in document["workspace"]["wbs_nodes"]}
    assert {"SCOPE-B", "SCOPE-B-1"} <= whole, whole

    status, document = world.put(
        "/api/projects/acct-scope/collaboration/members/acct-peer/wbs-scope",
        OWNER,
        {"wbs_roots": ["SCOPE-B"]},
    )
    assert status == 200, document
    # Naming branches *is* the Limited WBS Read choice, so the level follows the list
    # instead of storing a scope that no level would enforce.
    assert document["grant"]["level"] == "limited_wbs_read"
    assert document["grant"]["wbs_scope_limited"] is True
    assert set(world.wbs_ids(PEER, "acct-scope")) == {"SCOPE-B", "SCOPE-B-1"}
    assert "SCOPE-A" not in world.wbs_ids(PEER, "acct-scope")

    status, document = world.delete(
        "/api/projects/acct-scope/collaboration/members/acct-peer", OWNER
    )
    assert status == 200, document
    assert world.get("/api/projects/acct-scope/p6/wbs", PEER)[0] == 403


# --- Free User --------------------------------------------------------------


def test_the_free_user_sees_and_submits_only_its_selected_form(world):
    world.create_project(SYSTEM_OWNER, "acct-forms", "Forms")
    world.create_project_form(SYSTEM_OWNER, "acct-forms", "free-form-a")
    world.create_project_form(SYSTEM_OWNER, "acct-forms", "free-form-b")
    status, document = world.get("/api/projects/acct-forms/forms/templates", SYSTEM_OWNER)
    assert status == 200, document
    assert {row["template_id"] for row in document.get("templates", [])} == {
        "free-form-a",
        "free-form-b",
    }

    # The same store the Admin > Users window writes through, so the selection under
    # test is the selection the backend reads.
    store = SqlFreeUserFormStore.for_preview(world.runtime.connection)
    store.set_forms(
        TENANT, FREE.user_id, "acct-forms", ["free-form-a"], granted_by=SYSTEM_OWNER.user_id
    )

    status, document = world.get("/api/projects/acct-forms/forms/templates", FREE)
    assert status == 200, document
    assert [row["template_id"] for row in document.get("templates", [])] == ["free-form-a"]

    status, document = world.get("/api/projects/acct-forms/forms/templates/free-form-a", FREE)
    assert status == 200, document
    status, document = world.get("/api/projects/acct-forms/forms/templates/free-form-b", FREE)
    assert status == 403, document
    assert document["code"] == "FORM_NOT_AUTHORIZED_FOR_ACCOUNT"

    status, submission = world.post(
        "/api/projects/acct-forms/forms/submissions",
        FREE,
        {"template_id": "free-form-a", "values": {}},
    )
    assert status == 200, submission
    submission_id = submission["submission_id"]
    assert submission["author"] == FREE.user_id

    status, document = world.post(
        "/api/projects/acct-forms/forms/submissions",
        FREE,
        {"template_id": "free-form-b", "values": {}},
    )
    assert status == 403, document
    assert document["code"] == "FORM_NOT_AUTHORIZED_FOR_ACCOUNT"

    status, document = world.get(
        f"/api/projects/acct-forms/forms/submissions/{submission_id}", FREE
    )
    assert status == 200, document
    # The list holds this account's own report of the selected form, and nothing else.
    status, document = world.get("/api/projects/acct-forms/forms/submissions", FREE)
    assert status == 200, document
    rows = document.get("submissions", [])
    assert [row["submission_id"] for row in rows] == [submission_id], rows
    assert {row["author"] for row in rows} == {FREE.user_id}, rows

    # The design surface, the overview and the version history are not part of this
    # account at all, whatever form was selected for it.
    for path in (
        "/api/projects/acct-forms/forms",
        "/api/projects/acct-forms/forms/templates/free-form-a/versions",
        "/api/projects/acct-forms/forms/templates/free-form-a/diff",
    ):
        status, document = world.get(path, FREE)
        assert status == 403, (path, document)
        assert document["code"].startswith("FREE_USER_"), (path, document)
    status, document = world.post(
        "/api/projects/acct-forms/forms/templates",
        FREE,
        {"template": {"template_id": "free-form-c"}, "publish": False},
    )
    assert status == 403, document
    assert document["code"].startswith("FREE_USER_"), document

    # A Free User with no selection is refused everything, including the form the other
    # account may open: an absent row means no access, never full access.
    status, document = world.get("/api/projects/acct-forms/forms/templates", UNSELECTED_FREE)
    assert status == 200, document
    assert document.get("templates") == []
    status, document = world.get("/api/projects/acct-forms/forms/templates/free-form-a", UNSELECTED_FREE)
    assert status == 403, document
    status, document = world.post(
        "/api/projects/acct-forms/forms/submissions",
        UNSELECTED_FREE,
        {"template_id": "free-form-a", "values": {}},
    )
    assert status == 403, document


def test_the_free_user_has_no_engineering_entry_no_project_and_no_workbench(world):
    for path in (
        "/api/projects/acct-forms",
        "/api/projects/acct-forms/p6/wbs",
        "/api/projects/acct-forms/p6/activities",
        "/api/projects/acct-forms/administration/users",
    ):
        status, document = world.get(path, FREE)
        assert status == 403, (path, document)
        assert document["code"] == "MODULE_ACCESS_DENIED", (path, document)
        assert document["details"]["reason"] == "account_type_free_user", (path, document)

    status, document = world.post(
        "/api/projects", FREE, {"project_id": "acct-free-project", "name": "No"}
    )
    assert status == 403, document
    assert document["code"] == "MODULE_ACCESS_DENIED"
    status, document = world.get("/api/projects", FREE)
    assert status == 403 or document.get("projects") == [], document


# --- Global Admin and the Users window -------------------------------------


def test_the_owner_selects_the_free_forms_from_admin_users(world):
    admin = "/api/projects/acct-forms/administration"

    status, document = world.post(
        f"{admin}/users",
        SYSTEM_OWNER,
        {
            "login_name": "acceptance.free",
            "personal_name": "Acceptance Free",
            "password": "Acceptance-2026",
            "account_type": ACCOUNT_FREE_USER,
        },
    )
    assert status == 200, document
    account = document["user"]
    assert account["account_type"] == ACCOUNT_FREE_USER, account
    assert account["roles"] == [], account
    user_id = account["user_id"]

    status, document = world.put(
        f"{admin}/users/{user_id}/free-forms",
        SYSTEM_OWNER,
        {"project_id": "acct-forms", "template_ids": ["free-form-a", "free-form-b"]},
    )
    assert status == 200, document
    assert document["account_type"] == ACCOUNT_FREE_USER
    assert document["forms"] == ["free-form-a", "free-form-b"]

    status, document = world.get(f"{admin}/users/{user_id}/free-forms", SYSTEM_OWNER)
    assert status == 200, document
    assert document["forms_by_project"] == {"acct-forms": ["free-form-a", "free-form-b"]}

    # Selecting forms never makes the account a member of the project it fills:
    # the collaborator list holds no row for it.
    status, document = world.get("/api/projects/acct-forms/collaboration/members", SYSTEM_OWNER)
    assert status == 200, document
    assert user_id not in {row["user_id"] for row in document.get("members", [])}, document

    # Replacing the selection is the whole dialog: an empty list revokes both forms.
    status, document = world.put(
        f"{admin}/users/{user_id}/free-forms",
        SYSTEM_OWNER,
        {"project_id": "acct-forms", "template_ids": []},
    )
    assert status == 200, document
    assert document["forms"] == []

    # A Pro User account has no form selection to write.
    status, document = world.post(
        f"{admin}/users",
        SYSTEM_OWNER,
        {
            "login_name": "acceptance.pro",
            "personal_name": "Acceptance Pro",
            "password": "Acceptance-2026",
        },
    )
    assert status == 200, document
    assert document["user"]["account_type"] == ACCOUNT_PRO_USER, document["user"]
    pro_id = document["user"]["user_id"]
    status, document = world.put(
        f"{admin}/users/{pro_id}/free-forms",
        SYSTEM_OWNER,
        {"project_id": "acct-forms", "template_ids": ["free-form-a"]},
    )
    assert status >= 400, document
    assert document["code"] == "ACCOUNT_TYPE_NOT_FREE_USER", document


def test_no_invitation_and_no_users_window_creates_a_global_admin(world):
    """Global Admin is the owner's exception, not a project level or a grantable role."""

    for level in ("global_admin", "project_admin", "owner", "admin", "planner", "viewer"):
        status, document = world.invite(OWNER, "acct-first", THIRD.user_id, level)
        assert status == 400, (level, document)
        assert document["code"] == "PROJECT_ACCESS_LEVEL_INVALID", (level, document)

    status, document = world.post(
        "/api/projects/acct-forms/administration/users",
        SYSTEM_OWNER,
        {
            "login_name": "acceptance.owner",
            "personal_name": "Acceptance Owner",
            "password": "Acceptance-2026",
            "account_type": ACCOUNT_GLOBAL_ADMIN,
        },
    )
    assert status == 409, document
    assert document["code"] == "ACCOUNT_TYPE_NOT_ASSIGNABLE", document

    # An invitation changes a project row and nothing about the account: the invited
    # Pro User is still a Pro User, with no administrative reach anywhere else.
    assert world.invite(OWNER, "acct-scope", PEER.user_id, "read")[0] == 201
    status, document = world.get("/api/projects/acct-scope", PEER)
    assert status == 200, document
    assert world.member(OWNER, "acct-scope", PEER.user_id)["level"] == "read"
    # The Free User selection is an owner power, not something a reader can rewrite:
    # the window that lists accounts may be open, the write behind it is not.
    status, document = world.get(
        "/api/projects/acct-scope/administration/users/whatever/free-forms", PEER
    )
    assert status == 403, document

    # A collaborator without the management permission cannot manage members, and a
    # writer cannot reach the administration writes of the project it works in.
    world.create_project(SECOND, "acct-delta", "Delta")
    assert world.invite(SECOND, "acct-delta", PEER.user_id, "write")[0] == 201
    status, document = world.invite(PEER, "acct-delta", THIRD.user_id, "read")
    assert status == 403, document
    status, document = world.post(
        "/api/projects/acct-delta/administration/users",
        PEER,
        {
            "login_name": "no.power",
            "personal_name": "No Power",
            "password": "Acceptance-2026",
        },
    )
    assert status == 403, document


# --- migration preservation -------------------------------------------------


def test_reopening_the_database_keeps_accounts_projects_and_grants(world):
    """The additive migration must not drop what already exists."""

    database = world.runtime.database
    reopened = open_preview_runtime(database, reset=False)
    try:
        second = World(reopened)
        status, document = second.get("/api/projects", OWNER)
        assert status == 200, document
        listed = {row["project_id"] for row in document.get("projects", [])}
        assert {"acct-first", "acct-scope"} <= listed, listed

        status, document = second.get("/api/projects/acct-scope/p6/wbs", OWNER)
        assert status == 200, document
        ids = {node["wbs"]["wbs_id"] for node in document.get("wbs_nodes", [])}
        assert {"SCOPE-A", "SCOPE-A-1", "SCOPE-B", "SCOPE-B-1"} <= ids, ids

        # PEER's surviving grant is the writer row on Delta: no re-invitation needed
        # after the reopen, and the row still says the same thing.
        status, document = second.get("/api/projects/acct-delta/p6/wbs", PEER)
        assert status == 200, document
        assert second.member(SECOND, "acct-delta", PEER.user_id)["level"] == "write"
        assert second.member(SECOND, "acct-gamma", PEER.user_id)["can_manage_members"] is True

        # The Free User selection and both account types survive the reopen too.
        status, document = second.get("/api/projects/acct-forms/forms/templates", FREE)
        assert status == 200, document
        assert [row["template_id"] for row in document.get("templates", [])] == ["free-form-a"]

        status, document = second.get(
            "/api/projects/acct-forms/administration/users?q=acceptance", SYSTEM_OWNER
        )
        assert status == 200, document
        rows = {row["login_name"]: row for row in document.get("users", [])}
        assert rows.get("acceptance.free", {}).get("account_type") == ACCOUNT_FREE_USER, rows
        assert rows.get("acceptance.pro", {}).get("account_type") == ACCOUNT_PRO_USER, rows
    finally:
        reopened.connection.close()
