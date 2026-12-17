"""Resource security enforced on the resource dictionary (G57530-01 §9, pp. 79-83).

Guide basis, quoted verbatim.

PDF p. 58, "Access security overview":

    "Resource security allows the administrator to restrict a user's resource
     access. By default, new users do not have access to resources."

PDF p. 59, Global Access tab, step 4:

    "To enable access to all resources, mark the All Resource Access checkbox
     (Admin Superusers automatically get All Resource Access). To restrict
     resource access to specific resource nodes, select up to five resource
     nodes. To disable access to all resources, clear the All Resource Access
     checkbox (if necessary), and do not select a resource node."

PDF p. 67: "An Admin superuser always has access to all resources. If resource
security is enabled, resource access settings will be ignored."

PDF p. 79: "Once assigned to a resource node, the user has accessy [sic] to the
root node and all of its children."; "No Resources ... This is the default
resource access to new users. Also, if a resource is deleted from the resource
hierarchy, users that previously had been assigned to the deleted resource
automatically get no access to resources."; "If a user has no resources access,
all global resource-related privileges are ignored."

PDF p. 80: "Roy Li has no resource access. Roy cannot see any resources in the
Resource Administration page. Roy can see resources assigned to a project he has
open."

PDF p. 81: "Once assigned to those root nodes, the user has access only to those
resource nodes and all of their children."; "In the Resource Assignments View you
still have access to all current project resources even if they are not under
your root nodes."; "If you have no resource access, you cannot import new
resources ... If you have limited resource access, new resources are imported
under your root nodes and you can update existing resources only if you have
access to them."

PDF p. 83: "If the Resource Access column is empty and the All Resources Access
checkbox is unmarked, the user has no access to any resources."

The two fields were already stored (``user_directory_extras.resource_all_access``
and ``resource_nodes``, capped at five by ``RESOURCE_NODE_MAX``) and were already
shown in the Users window. Nothing read them on a resource path, so the sentence
on p. 58 described a checkbox rather than an access rule. These tests run the
stored fact through the resource HTTP surface and through ``P6ResourceAPI`` -
``p6_resource_master`` being the surface the Help calls the Resource
Administration page - and record where the Help's carve-out stops the filter.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarMasterRepository,
)
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_resource_master_api import P6ResourceAPI
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    SQLiteP6ResourceRepository,
)
from construction_pm.resource_security import (
    MODE_ALL,
    MODE_NONE,
    MODE_NODES,
    MODE_UNCONFIGURED,
    ResourceSecurityService,
    ResourceSecurityStore,
    resolve_resource_access,
    subtree_ids,
)
from construction_pm.security_profiles import (
    GLOBAL_SCOPE,
    SUPERUSER_GLOBAL_PROFILE_ID,
    SecurityProfileStore,
)
from construction_pm.user_directory import UserDirectoryStore

TENANT = "t1"
PROJECT = "p1"
REVISION = 2
OWNER_ID = "usr-platform-owner"

# A dictionary shaped like the Help's example: two roots, one of them with a
# child and a grandchild, so "the root node and all of its children" (p. 79) can
# be told apart from "the node itself" and from "everything".
TREE = (
    ("RES-ENG", None),
    ("RES-ENG-FIELD", "RES-ENG"),
    ("RES-ENG-FIELD-CREW", "RES-ENG-FIELD"),
    ("RES-PROC", None),
)


class World:
    """One connection holding the directory row, the profile row and the dictionary."""

    def __init__(self) -> None:
        connection = sqlite3.connect(":memory:")
        self.connection = connection
        self.directory = UserDirectoryStore(connection)
        self.directory.initialize()
        self.profiles = SecurityProfileStore(connection, dialect="sqlite")
        self.profiles.initialize(TENANT)
        calendars = SQLiteCalendarMasterRepository(connection)
        calendars.save(
            CalendarMaster(
                scope=BackendScope(TENANT, PROJECT, REVISION),
                calendar_id="CAL-1",
                calendar_version="v1",
                kind="working-day",
                name="Project calendar",
                calendar_type="project",
            )
        )
        self.security = ResourceSecurityService(ResourceSecurityStore(connection))
        self.resources = SQLiteP6ResourceRepository(connection)
        self.api = P6ResourceAPI(
            self.resources,
            default_project_policy(),
            calendars,
            resource_security=self.security,
        )
        for resource_id, parent in TREE:
            self.resources.save(
                P6Resource(
                    tenant_id=TENANT,
                    project_id=PROJECT,
                    project_revision=REVISION,
                    resource_id=resource_id,
                    name=resource_id.title(),
                    parent_resource_id=parent,
                )
            )

    def account(
        self,
        user_id: str,
        *,
        all_access: bool = False,
        nodes: tuple[str, ...] = (),
        admin_superuser: bool = False,
    ) -> str:
        """Store what the Users window stores for this account (p. 59 step 4)."""

        self.directory.upsert_extras(
            tenant_id=TENANT,
            user_id=user_id,
            office_phone="",
            calendar_resource_id="",
            resource_all_access=all_access,
            resource_nodes=nodes,
            actor_id=OWNER_ID,
            when=datetime(2026, 12, 6, tzinfo=timezone.utc),
        )
        if admin_superuser:
            self.profiles.assign_profile(
                tenant_id=TENANT,
                user_id=user_id,
                scope=GLOBAL_SCOPE,
                project_id="",
                profile_id=SUPERUSER_GLOBAL_PROFILE_ID,
                actor_id=OWNER_ID,
                when="2026-12-06T00:00:00+00:00",
            )
        self.connection.commit()
        return user_id

    def session(self, user_id: str, roles=("project_admin",)) -> AuthorizationContext:
        return AuthorizationContext(TENANT, PROJECT, user_id, frozenset(roles))

    def seen(self, user_id: str, roles=("project_admin",)) -> list[str]:
        return [
            str(dto["resource"]["resource_id"])
            for dto in self.api.list(
                TENANT, PROJECT, REVISION, auth_context=self.session(user_id, roles)
            )
        ]

    def grant(self, user_id: str, roles=("project_admin",)):
        return self.security.access_for(
            tenant_id=TENANT,
            user_id=user_id,
            roles=roles,
            pairs=tuple(
                (item.resource_id, item.parent_resource_id or "")
                for item in self.resources.list(TENANT, PROJECT, REVISION)
            ),
        )


@pytest.fixture()
def world() -> World:
    return World()


# ------------------------------------------------------- the default (p. 58)
def test_a_new_account_has_no_access_to_resources(world: World) -> None:
    """p. 58 "By default, new users do not have access to resources"; p. 83.

    The account is stored exactly as ``UserDirectoryService.create_user`` stores a
    new one - the checkbox clear and no node - and the dictionary answers empty.
    """

    planner = world.account("usr-planner")

    assert world.grant(planner).mode == MODE_NONE
    assert world.seen(planner) == []
    assert (
        world.api.get(
            TENANT, PROJECT, REVISION, "RES-ENG", auth_context=world.session(planner)
        )
        is None
    )


def test_the_same_account_sees_everything_once_the_box_is_marked(
    world: World,
) -> None:
    """p. 59: "To enable access to all resources, mark the All Resource Access checkbox"."""

    planner = world.account("usr-all", all_access=True)

    assert world.grant(planner).mode == MODE_ALL
    assert world.seen(planner) == [
        "RES-ENG",
        "RES-ENG-FIELD",
        "RES-ENG-FIELD-CREW",
        "RES-PROC",
    ]


# -------------------------------------------------- the node list (pp. 79/81)
def test_an_assigned_node_grants_its_whole_subtree(world: World) -> None:
    """p. 79: "the user has accessy to the root node and all of its children"."""

    node_user = world.account("usr-node", nodes=("RES-ENG",))

    assert world.seen(node_user) == [
        "RES-ENG",
        "RES-ENG-FIELD",
        "RES-ENG-FIELD-CREW",
    ]
    grant = world.grant(node_user)
    assert grant.mode == MODE_NODES
    assert grant.root_ids == ("RES-ENG",)


def test_two_assigned_nodes_are_the_union_of_their_subtrees(world: World) -> None:
    """p. 59/81: "select up to five resource nodes" - each one adds its own branch."""

    multi = world.account("usr-two-roots", nodes=("RES-ENG-FIELD", "RES-PROC"))

    assert world.seen(multi) == ["RES-ENG-FIELD", "RES-ENG-FIELD-CREW", "RES-PROC"]
    # The parent above an assigned node is not included: the grant names nodes, and
    # p. 81 says "access only to those resource nodes and all of their children".
    assert "RES-ENG" not in world.seen(multi)


def test_a_child_of_a_restricted_parent_is_still_hidden_when_unassigned(
    world: World,
) -> None:
    """The filter follows the hierarchy, not the project's membership of a branch."""

    deep = world.account("usr-leaf", nodes=("RES-ENG-FIELD-CREW",))

    assert world.seen(deep) == ["RES-ENG-FIELD-CREW"]


# ------------------------------------------------- Admin Superuser (p. 67)
def test_an_admin_superuser_ignores_the_stored_resource_settings(
    world: World,
) -> None:
    """p. 67: "resource access settings will be ignored"; p. 59, p. 79, p. 82."""

    super_user = world.account(
        "usr-super", all_access=False, nodes=(), admin_superuser=True
    )

    grant = world.grant(super_user)
    assert grant.mode == MODE_ALL
    assert grant.reason == "admin-superuser"
    assert len(world.seen(super_user)) == len(TREE)
    # Even a node list that names a real branch cannot narrow an Admin Superuser.
    narrowed = world.account("usr-super-narrow", nodes=("RES-PROC",), admin_superuser=True)
    assert len(world.seen(narrowed, roles=("viewer", "project_admin"))) == len(TREE)


# ----------------------------------------------- the owner exemption (D-44)
def test_the_platform_owner_is_never_restricted_by_resource_security(
    world: World,
) -> None:
    """D-44, read with p. 67: nothing stored in this window subtracts the owner's access."""

    world.account(OWNER_ID, all_access=False, nodes=("RES-PROC",))
    owner = world.session(OWNER_ID, roles=("global_admin", "project_admin"))

    assert world.grant(OWNER_ID, roles=("global_admin", "project_admin")).reason == (
        "platform-owner"
    )
    assert len(world.seen(OWNER_ID, roles=("global_admin", "project_admin"))) == len(TREE)
    assert (
        world.api.get(
            TENANT, PROJECT, REVISION, "RES-ENG", auth_context=owner
        )
        is not None
    )


# ------------------------------------------- the deleted node (p. 79) and gaps
def test_an_assigned_node_that_no_longer_exists_leaves_no_access(
    world: World,
) -> None:
    """p. 79: "users that previously had been assigned to the deleted resource
    automatically get no access to resources"."""

    stale = world.account("usr-stale", nodes=("RES-DELETED",))

    grant = world.grant(stale)
    assert grant.mode == MODE_NONE
    assert grant.reason == "assigned-nodes-deleted"
    assert world.seen(stale) == []


def test_an_account_the_window_has_never_written_is_left_to_the_privileges(
    world: World,
) -> None:
    """The one place CUBI differs in shape rather than in rule, recorded as D-51.

    p. 58 makes No Resources the default for a user the administrator has created;
    an account with no ``user_directory_extras`` row was never created by that
    window, so the resolver reports it as unconfigured and the existing privilege
    layer alone decides - the same legacy bridge the Administration module gate
    uses when it has no stored row.
    """

    legacy = "usr-before-the-window"

    assert world.security.store.settings(TENANT, legacy) is None
    grant = world.grant(legacy)
    assert grant.mode == MODE_UNCONFIGURED
    assert len(world.seen(legacy)) == len(TREE)


def test_a_database_without_the_directory_tables_raises_nothing() -> None:
    """The resolver is optional wiring: an un-migrated connection must not break reads."""

    bare = sqlite3.connect(":memory:")
    store = ResourceSecurityStore(bare)

    assert store.settings(TENANT, "usr-any") is None
    assert store.holds_admin_superuser(TENANT, "usr-any") is False
    assert resolve_resource_access(store.settings(TENANT, "usr-any")).mode == (
        MODE_UNCONFIGURED
    )


# ------------------------------------ the write half of the same rule (p. 81)
def test_a_resource_outside_the_grant_cannot_be_read_patched_or_deleted(
    world: World,
) -> None:
    """p. 81: "you can update existing resources only if you have access to them".

    The answer for an unreachable id is the answer for a missing one, so the
    dictionary cannot be probed for ids that exist but are not displayed.
    """

    restricted = world.account("usr-proc", nodes=("RES-PROC",))
    session = world.session(restricted)

    assert (
        world.api.get(
            TENANT, PROJECT, REVISION, "RES-ENG", auth_context=session
        )
        is None
    )
    with pytest.raises(ValueError) as patch:
        world.api.update(
            P6Resource(
                tenant_id=TENANT,
                project_id=PROJECT,
                project_revision=REVISION,
                resource_id="RES-ENG",
                name="Renamed Above The Line",
            ),
            expected_revision=1,
            auth_context=session,
        )
    assert str(patch.value) == "RESOURCE_NOT_FOUND"
    with pytest.raises(ValueError) as drop:
        world.api.delete(
            TENANT, PROJECT, REVISION, "RES-ENG", expected_revision=1, auth_context=session
        )
    assert str(drop.value) == "RESOURCE_NOT_FOUND"
    # The reachable row is untouched by any of that.
    assert world.api.get(
        TENANT, PROJECT, REVISION, "RES-PROC", auth_context=session
    ) is not None


def test_a_no_access_account_cannot_add_a_resource(world: World) -> None:
    """p. 79: "all global resource-related privileges are ignored", with p. 81:
    "If you have no resource access, you cannot import new resources"."""

    nothing = world.account("usr-none")

    with pytest.raises(AuthorizationError) as refused:
        world.api.create(
            P6Resource(
                tenant_id=TENANT,
                project_id=PROJECT,
                project_revision=REVISION,
                resource_id="RES-NEW",
                name="New Crew",
            ),
            auth_context=world.session(nothing),
        )
    assert str(refused.value) == "RESOURCE_SECURITY_NO_ACCESS"
    assert world.resources.get(TENANT, PROJECT, REVISION, "RES-NEW") is None

    # An account with a grant adds under its own branch (p. 81, "new resources are
    # imported under your root nodes") and then sees the new row.
    limited = world.account("usr-adder", nodes=("RES-PROC",))
    created = world.api.create(
        P6Resource(
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision=REVISION,
            resource_id="RES-PROC-CREW",
            name="Procurement Crew",
            parent_resource_id="RES-PROC",
        ),
        auth_context=world.session(limited),
    )
    assert created["resource"]["resource_id"] == "RES-PROC-CREW"
    assert "RES-PROC-CREW" in world.seen(limited)
    assert "RES-PROC-CREW" not in world.seen(nothing)


def test_unwired_api_keeps_the_shipped_behaviour(world: World) -> None:
    """The resolver is an added argument, so an API built without one filters nothing."""

    unwired = P6ResourceAPI(
        world.resources,
        default_project_policy(),
        SQLiteCalendarMasterRepository(world.connection),
    )
    planner = world.account("usr-unwired")

    assert len(unwired.list(TENANT, PROJECT, REVISION, auth_context=world.session(planner))) == len(TREE)
    # The same connection through the wired API still filters.
    assert world.seen(planner) == []


def test_subtree_ids_follows_parents_before_children_and_survives_a_cycle() -> None:
    """The helper p. 79 depends on, measured on its own."""

    pairs = (("a", ""), ("b", "a"), ("c", "b"), ("d", ""))
    assert sorted(subtree_ids(["a"], pairs)) == ["a", "b", "c"]
    assert sorted(subtree_ids(["a", "d"], pairs)) == ["a", "b", "c", "d"]
    assert subtree_ids([], pairs) == frozenset()
    assert subtree_ids(["missing"], pairs) == frozenset()
    assert sorted(subtree_ids(["x"], (("x", "y"), ("y", "x")))) == ["x", "y"]


# ------------------------------------------------------- over the HTTP surface
class Sessions:
    def __init__(self, session):
        self.session = session

    def get(self, session_id):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id, user_id):
        return (ProjectSummary(PROJECT, tenant_id, "Project One", REVISION),)

    def get_for_user(self, tenant_id, project_id, user_id):
        return (
            ProjectSummary(PROJECT, tenant_id, "Project One", REVISION)
            if project_id == PROJECT
            else None
        )


def http_world(user_id: str = "u1", roles=("project_admin",)) -> tuple:
    """The live route surface, with the resolver wired as the composition wires it."""

    world = World()
    world.account(user_id, nodes=("RES-PROC",))
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    session = AuthenticatedSession(
        "s1", user_id, TENANT, frozenset(roles), now + timedelta(hours=1)
    )
    service = __import__(
        "construction_pm.application.project_lifecycle",
        fromlist=["ProjectLifecycleService"],
    ).ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    router = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: now})(),
        p6_resource_api=world.api,
    )
    router.connection = world.connection
    return world, router


def call(router, method, path, body=None):
    status, _, raw = router.handle(
        method,
        path,
        cookies={"cp_session": "s1"},
        body=None if body is None else json.dumps(body).encode(),
    )
    return status, json.loads(raw) if raw else {}


def test_the_http_dictionary_only_returns_the_visible_branch() -> None:
    """p. 80: the page shows the user nothing outside the grant, in status codes."""

    _, router = http_world()

    status, payload = call(router, "GET", f"/api/projects/{PROJECT}/p6/resources")
    assert status == 200
    assert [dto["resource"]["resource_id"] for dto in payload["resources"]] == [
        "RES-PROC"
    ]

    # A direct read of a hidden row is the same 404 as a read of a missing one.
    assert call(router, "GET", f"/api/projects/{PROJECT}/p6/resources/RES-ENG")[0] == 404
    assert call(router, "GET", f"/api/projects/{PROJECT}/p6/resources/RES-PROC")[0] == 200

    # And the write half answers 404 too (p. 81), not 403 - the row is not there
    # for this account.
    assert (
        call(
            router,
            "PATCH",
            f"/api/projects/{PROJECT}/p6/resources/RES-ENG",
            {"name": "Hidden", "resource_type": "labor", "expected_revision": 1},
        )[0]
        == 404
    )
    assert (
        call(
            router,
            "DELETE",
            f"/api/projects/{PROJECT}/p6/resources/RES-ENG",
            {"expected_revision": 1},
        )[0]
        == 404
    )
    # The dictionary the account does hold is still writable.
    assert len(call(router, "GET", f"/api/projects/{PROJECT}/p6/resources")[1]["resources"]) == 1


def test_the_http_dictionary_refuses_an_add_for_a_no_access_account() -> None:
    """p. 79 with p. 81, as a 403 rather than as a silent no-op."""

    world = World()
    world.account("u1")
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    session = AuthenticatedSession(
        "s1", "u1", TENANT, frozenset({"project_admin"}), now + timedelta(hours=1)
    )
    service = __import__(
        "construction_pm.application.project_lifecycle",
        fromlist=["ProjectLifecycleService"],
    ).ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    router = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: now})(),
        p6_resource_api=world.api,
    )
    router.connection = world.connection

    status, payload = call(
        router,
        "POST",
        f"/api/projects/{PROJECT}/p6/resources",
        {"resource_id": "RES-NEW", "name": "New Crew", "resource_type": "labor"},
    )
    assert status == 403
    assert payload["code"] == "RESOURCE_SECURITY_NO_ACCESS"
    assert world.resources.get(TENANT, PROJECT, REVISION, "RES-NEW") is None
