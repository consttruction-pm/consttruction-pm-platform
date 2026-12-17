"""The Permission Matrix is the single Engineering role authority.

CUBI-ARCH-ROLE-001 (docs/architecture/
CUBI_ARCH_ROLE_UNIFIED_ENGINEERING_ENTERPRISE_REPORTING.md) makes the
Engineering role/permission model authoritative and Enterprise a reporting-only
consumer of it. The Administration window's Permission Matrix tab is the surface
where that claim is visible, so it has to be a *witness* of the model rather than
a second description of it:

* its columns are exactly the roles of :func:`default_role_permissions`, the same
  mapping :class:`RoleBasedAuthorizationPolicy` enforces every API call with;
* every cell equals the answer that policy gives the same role and permission;
* no Enterprise role is a column, because Enterprise defines no role authority;
* ``global_admin`` is not a column either - the owner's authority is the
  effective Engineering roles the policy already grants (D-44), so the matrix can
  neither widen nor weaken it.

The last scenario reads the shipped HTTP endpoint so the unit is not only a
property of a helper function.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.administration_api import AdministrationAPI
from construction_pm.application.authorization import (
    PLATFORM_OWNER_ROLE,
    AuthorizationContext,
    Permission,
    default_project_policy,
    default_role_permissions,
    effective_project_roles,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"

# The Enterprise role vocabulary the workbench and organization-access modules
# carry. None of it may appear as a matrix column (CUBI-ARCH-ROLE-001 section 3).
ENTERPRISE_ROLE_NAMES = frozenset(
    {"enterprise_viewer", "enterprise_user", "enterprise_admin"}
)


def _matrix() -> dict:
    # ``permission_matrix`` reads only the authorization policy, so the
    # administration service is not consulted and may stay empty here.
    return AdministrationAPI(
        service=None, security_profiles=None, user_directory=None
    ).permission_matrix()


def _request(app, method: str, path: str, *, cookie: str | None = None):
    raw = b""
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(raw),
    }
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def test_the_matrix_columns_are_exactly_the_engineering_policy_roles() -> None:
    matrix = _matrix()
    grants = default_role_permissions()

    roles = [entry["role"] for entry in matrix["roles"]]
    assert roles == sorted(grants) == ["planner", "project_admin", "viewer"]

    # One role system (CUBI-ARCH-ROLE-001 section 1): no Enterprise role is a
    # column, and the owner is not a column because its authority is the
    # effective Engineering roles, not an extra grant row.
    assert not set(roles) & ENTERPRISE_ROLE_NAMES
    assert PLATFORM_OWNER_ROLE not in roles
    assert matrix["permissions"] == sorted(
        permission.value for permission in Permission
    )


def test_every_cell_is_the_policy_grant() -> None:
    matrix = _matrix()
    grants = default_role_permissions()

    for entry in matrix["roles"]:
        marked = set(entry["permissions"])
        assert marked == {permission.value for permission in grants[entry["role"]]}
        for value in matrix["permissions"]:
            assert (value in marked) == (
                Permission(value) in grants[entry["role"]]
            ), f"{entry['role']} / {value} disagrees with the policy mapping"


def test_every_cell_is_the_answer_enforcement_gives() -> None:
    matrix = _matrix()
    policy = default_project_policy()

    for entry in matrix["roles"]:
        context = AuthorizationContext(
            tenant_id="tenant-a",
            project_id="project-a",
            user_id=f"user-of-{entry['role']}",
            roles=frozenset({entry["role"]}),
        )
        for value in matrix["permissions"]:
            assert (value in entry["permissions"]) == policy.is_allowed(
                context, Permission(value)
            ), f"matrix and enforcement disagree on {entry['role']} / {value}"


def test_the_owner_authority_is_the_engineering_roles_not_a_matrix_column() -> None:
    owner = frozenset({PLATFORM_OWNER_ROLE})
    assert effective_project_roles(owner) == frozenset(
        {PLATFORM_OWNER_ROLE, "planner", "project_admin"}
    )

    policy = default_project_policy()
    context = AuthorizationContext(
        tenant_id="tenant-a",
        project_id="project-a",
        user_id="jalal",
        roles=owner,
    )
    for permission in Permission:
        assert policy.is_allowed(context, permission)

    # The owner branch is the role union above, not a widened matrix mapping.
    assert PLATFORM_OWNER_ROLE not in default_role_permissions()


def test_the_shipped_endpoint_serves_that_matrix(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, body = _request(
            runtime.app,
            "GET",
            f"{BASE}/permission-matrix",
            cookie=viewer.session_id,
        )
        assert status == 200, body[:400]
        assert json.loads(body) == _matrix()
    finally:
        runtime.close()
