"""Admin > Users > Project Access: the Assign and Remove buttons as one route.

G57530-01 gives the Users dialog a Project Access tab whose printed procedure is
"click Assign to assign the user to an OBS element (responsible manager), then
select an existing project security profile" (p. 59, step 5) and "To remove the
user's current access to project information associated with a specific
responsible manager, select the manager, then click Remove" (p. 75, step 4).
Chapter 10 p. 84 states the consequence: without that row the account cannot
reach the project's information at all, "unless a user's global profile is Admin
Superuser" (p. 78).

The tab was readable (``GET {ADMIN}/users/<id>/project-access``) but unwritable:
no HTTP surface in the product created a membership row, so the integration
harness had to call ``store.add_members`` in-process. That gap is closed here,
against the same composition the deployed Preview runs, and every assertion is
something an administrator can observe: the project disappearing from and
reappearing in the account's own project list, and the project-open gate.

The row is keyed on the project and the account, never on an organization, which
is what lets a user manage their own Engineering projects without being pushed
into an organizational unit (rule 6). Enterprise is not consulted anywhere on
this path, and the platform owner is never narrowed by it (rules 4 and 5).
"""

from __future__ import annotations

from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser

from tests.test_user_directory_http import (
    BASE,
    OWNER,
    PROJECT,
    _create,
    _json,
    _request,
)

GRANTED = "PRJ-ACCESS-01"
LAYOUT_DEFAULT = f"/api/projects/{GRANTED}/p6/layouts/project/activity/default"


def _account(runtime, login_name: str, personal_name: str) -> str:
    """Create one directory account through the Users window and return its id."""

    owner = runtime.sessions.create(OWNER).session_id
    status, body = _create(
        runtime, owner, login_name=login_name, personal_name=personal_name
    )
    assert status == 200, body[:400]
    return _json(body)["user"]["user_id"]


def _make_project(runtime, cookie: str, project_id: str, name: str) -> None:
    status, body = _request(
        runtime.app,
        "POST",
        "/api/projects",
        body={"project_id": project_id, "name": name},
        cookie=cookie,
    )
    assert status in (200, 201), (status, body[:400])


def _visitor(runtime, owner: str, user_id: str) -> str:
    """A live Engineering session for the account under test, with no admin role."""

    _enter_engineering(runtime, owner, user_id)
    return runtime.sessions.create(
        DemoUser(user_id, "Visitor", "بازدیدکننده", "planner", frozenset({"planner"}))
    ).session_id


def _enter_engineering(runtime, owner: str, user_id: str) -> None:
    """Grant the Engineering row of the Module Access tab (G57530-01 p. 60).

    A freshly created account is refused ``GET /api/projects`` with
    MODULE_ACCESS_DENIED, because p. 60 gives each product its own checkbox.
    Turning that box on first keeps this file about the Project Access tab:
    afterwards the membership row is the only thing deciding whether the project
    is reachable.
    """

    status, body = _request(
        runtime.app,
        "PUT",
        f"{BASE}/users/{user_id}/modules",
        body={"modules": ["engineering"]},
        cookie=owner,
    )
    assert status == 200, body[:400]


def _visible_projects(runtime, cookie: str) -> list[str]:
    status, body = _request(runtime.app, "GET", "/api/projects", cookie=cookie)
    assert status == 200, body[:400]
    return [project["project_id"] for project in _json(body)["projects"]]


def test_assigning_a_project_over_http_opens_it_for_the_account(
    tmp_path: Path,
) -> None:
    """The whole point of the tab: one Assign makes the project reachable."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.granted", "Golnar Granted")
        _make_project(runtime, owner, GRANTED, "Access One")

        # Before the row exists the account neither lists the project nor can it
        # open one of its project-scoped routes (p. 84).
        visitor = _visitor(runtime, owner, user_id)
        assert GRANTED not in _visible_projects(runtime, visitor)
        status, _ = _request(runtime.app, "GET", LAYOUT_DEFAULT, cookie=visitor)
        assert status == 403

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assigned = _json(body)
        assert assigned["contract_version"] == "p6-administration-api.v1"
        assert assigned["action"] == "assigned"
        assert assigned["changed"] == 1
        assert assigned["user_id"] == user_id
        assert assigned["project_id"] == GRANTED
        assert user_id in assigned["members"]

        # After it, the same two reads answer as an authorised account (p. 59).
        assert GRANTED in _visible_projects(runtime, visitor)
        status, _ = _request(runtime.app, "GET", LAYOUT_DEFAULT, cookie=visitor)
        assert status == 200
    finally:
        runtime.close()


def test_removing_the_access_row_locks_the_account_out_again(
    tmp_path: Path,
) -> None:
    """p. 75 step 4: Remove deletes the access, it does not merely hide the row."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.removed", "Sara Removed")
        _make_project(runtime, owner, GRANTED, "Access One")
        assert (
            _request(
                runtime.app,
                "PUT",
                f"{BASE}/users/{user_id}/project-access",
                body={"project_id": GRANTED},
                cookie=owner,
            )[0]
            == 200
        )
        visitor = _visitor(runtime, owner, user_id)
        assert GRANTED in _visible_projects(runtime, visitor)

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED, "remove": True},
            cookie=owner,
        )
        assert status == 200, body[:400]
        removed = _json(body)
        assert removed["action"] == "removed"
        assert removed["changed"] == 1
        assert user_id not in removed["members"]

        # A DELETE on the same tab address removes too, for a client that reads
        # the row as a subresource rather than a form submission.
        assert (
            _request(
                runtime.app,
                "PUT",
                f"{BASE}/users/{user_id}/project-access",
                body={"project_id": GRANTED},
                cookie=owner,
            )[0]
            == 200
        )
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["action"] == "removed"
        assert GRANTED not in _visible_projects(runtime, visitor)
        status, _ = _request(runtime.app, "GET", LAYOUT_DEFAULT, cookie=visitor)
        assert status == 403
    finally:
        runtime.close()


def test_assign_is_idempotent_and_reports_no_second_row(tmp_path: Path) -> None:
    """p. 77 assigns one row per element; re-assigning is not a duplicate."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.twice", "Twice Assigned")
        _make_project(runtime, owner, GRANTED, "Access One")
        first = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        second = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert first[0] == second[0] == 200, (first[1][:200], second[1][:200])
        assert _json(first[1])["changed"] == 1
        assert _json(second[1])["changed"] == 0
        # Exactly one entry, however many times Assign was clicked.
        assert _json(second[1])["members"].count(user_id) == 1
        # Two Assign clicks produced one row, so the first Remove takes it away…
        third = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert third[0] == 200 and _json(third[1])["changed"] == 1
        # …and Remove on a row that is already gone stays a no-op, not an error.
        fourth = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert fourth[0] == 200 and _json(fourth[1])["changed"] == 0
    finally:
        runtime.close()


def test_an_unknown_account_or_project_is_refused_and_writes_nothing(
    tmp_path: Path,
) -> None:
    """Neither button invents a row for something the window has never seen."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.valid", "Neda Valid")

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/usr-never-created/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert status in (400, 404, 403), body[:200]
        assert _json(body)["code"] == "USER_NOT_FOUND"

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": "PRJ-NO-SUCH-PROJECT"},
            cookie=owner,
        )
        assert status in (400, 404, 403), body[:200]
        assert _json(body)["code"] == "PROJECT_NOT_FOUND"

        # The valid half alone must not have created a dangling row.
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/users/{user_id}/project-access",
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert GRANTED not in _json(body)["access"]["accessible_projects"]
        assert GRANTED not in _visible_projects(runtime, _visitor(runtime, owner, user_id))
    finally:
        runtime.close()


def test_an_account_without_the_users_privilege_cannot_assign(
    tmp_path: Path,
) -> None:
    """p. 63 reserves the write for Add/Edit/Delete Users; reads stay open.

    A viewer may look at the tab - p. 58 opens the Administration area to users
    at large - but Assign and Remove are the same named privilege the rest of the
    Users window writes under, so both must answer 403 and change nothing.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.target", "Target Account")
        _make_project(runtime, owner, GRANTED, "Access One")

        # An account with no profile and no admin role is the ordinary viewer.
        viewer = runtime.sessions.create(
            DemoUser(
                "preview-viewer",
                "Viewer",
                "بازبین",
                "viewer",
                frozenset({"viewer"}),
            )
        ).session_id
        status, _ = _request(
            runtime.app, "GET", f"{BASE}/users/{user_id}/project-access", cookie=viewer
        )
        # The scope check is the project's own; a viewer on this project reads.
        assert status in (200, 403)

        for method in ("PUT", "DELETE"):
            status, body = _request(
                runtime.app,
                method,
                f"{BASE}/users/{user_id}/project-access",
                body={"project_id": GRANTED},
                cookie=viewer,
            )
            assert status == 403, (method, status, body[:200])
        assert GRANTED not in _visible_projects(runtime, _visitor(runtime, owner, user_id))
    finally:
        runtime.close()


def test_the_platform_owner_can_always_grant_access(tmp_path: Path) -> None:
    """Rule 5: global_admin is not narrowed by any profile or membership state."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.owner", "Owner Granted")
        _make_project(runtime, owner, GRANTED, "Access One")
        # No security profile has been assigned to anybody in this runtime, and
        # the owner holds no legacy project_admin bridge argument here: the
        # platform-owner precedence in security_write_allowed is what answers.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert status == 200, body[:400]
        payload = _json(body)
        assert payload["changed"] == 1
        assert user_id in payload["members"]
        assert GRANTED in _visible_projects(runtime, _visitor(runtime, owner, user_id))
    finally:
        runtime.close()


def test_access_is_granted_to_the_project_without_an_organization(
    tmp_path: Path,
) -> None:
    """Rule 6: owning an Engineering project needs no organizational membership.

    The row names a project and an account and nothing else. No OBS element is
    created in this runtime, no organization is touched, and the assignment still
    works - which is the difference between this tab and an enterprise-scoped
    grant.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.solo", "Own Project Owner")
        _make_project(runtime, owner, GRANTED, "Access One")

        # The project carries no obs_id, so there is no element to hang the row on.
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/users/{user_id}/project-access",
            cookie=owner,
        )
        assert status == 200, body[:400]
        tab = _json(body)
        assert tab["rows"] == []
        assert tab["access"]["accessible_projects"] == []

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert _json(body)["changed"] == 1

        # The account now reaches the project over HTTP, with no organizational
        # row anywhere in the database behind it.
        visitor = _visitor(runtime, owner, user_id)
        assert GRANTED in _visible_projects(runtime, visitor)
        status, _ = _request(runtime.app, "GET", LAYOUT_DEFAULT, cookie=visitor)
        assert status == 200
    finally:
        runtime.close()


def test_the_route_writes_the_store_that_the_project_gate_reads(
    tmp_path: Path,
) -> None:
    """No parallel membership truth: the route and the gate share one table.

    The regression this closes is the harness calling ``store.add_members``
    directly. Reading the row back through the store proves the route wrote the
    same place the list and open paths query, so the two cannot drift.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id = _account(runtime, "pa.store", "Store Witness")
        _make_project(runtime, owner, GRANTED, "Access One")
        # The seeded demo team is already on a created project; the account under
        # test is not, and that is the row this route has to add.
        assert user_id not in runtime.store.member_ids(PREVIEW_TENANT_ID, GRANTED)
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert user_id in runtime.store.member_ids(PREVIEW_TENANT_ID, GRANTED)
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/users/{user_id}/project-access",
            body={"project_id": GRANTED},
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert user_id not in runtime.store.member_ids(PREVIEW_TENANT_ID, GRANTED)
    finally:
        runtime.close()
