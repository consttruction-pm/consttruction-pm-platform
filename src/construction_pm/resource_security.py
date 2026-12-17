"""Resource security: the Users dialog decides who may see the resource dictionary.

Guide basis, quoted verbatim.

PDF p. 58, "Access security overview":

    "Resource security allows the administrator to restrict a user's resource
     access. By default, new users do not have access to resources."

PDF p. 59, Global Access tab, step 4:

    "Enable or disable resource security for the user. To enable access to all
     resources, mark the All Resource Access checkbox (Admin Superusers
     automatically get All Resource Access). To restrict resource access to
     specific resource nodes, select up to five resource nodes. To disable access
     to all resources, clear the All Resource Access checkbox (if necessary), and
     do not select a resource node."

PDF p. 67, Admin Preferences:

    "An Admin superuser always has access to all resources. If resource security
     is enabled, resource access settings will be ignored."

PDF p. 79, "Resource Security":

    "When resource security is disabled, the user has access to all resources.
     When resource security is enabled, the user has access to either none of the
     resources or selected parts of the resource hierarchy."

    "Once assigned to a resource node, the user has accessy [sic] to the root
     node and all of its children."

    "No Resources ... This is the default resource access to new users. Also, if
     a resource is deleted from the resource hierarchy, users that previously had
     been assigned to the deleted resource automatically get no access to
     resources."

PDF p. 81, "Resource Access Scenarios":

    "Once assigned to those root nodes, the user has access only to those resource
     nodes and all of their children."

    "In the Resource Assignments View you still have access to all current project
     resources even if they are not under your root nodes."

    "...you can update existing resources only if you have access to them."

PDF p. 83, "Verify resource security":

    "If the Resource Access column is empty and the All Resources Access checkbox
     is unmarked, the user has no access to any resources."

CUBI stored ``resource_all_access`` and ``resource_nodes`` on
``user_directory_extras`` and read them back into the Users window, but no
resource-reading path consulted them: every account saw the whole dictionary.
This module is that missing consumer. It resolves the two stored fields into one
of three modes named by the Help - All Resources, No Resources, or Selected
Resources - and expands the selected nodes over the live hierarchy, so the
default on p. 58 ("new users do not have access to resources") is a fact about
what a reader receives rather than a checkbox value.

Two shapes are recorded rather than implemented, both because CUBI's surfaces
differ from P6's:

* The carve-out on p. 81 - "In the Resource Assignments View you still have
  access to all current project resources" - means assignment, capacity, rate,
  spread, expense and period reads are deliberately *not* filtered here. This
  module filters the resource master only: the dictionary the Help calls the
  Resource Administration page (p. 80, "Roy cannot see any resources in the
  Resource Administration page. Roy can see resources assigned to a project he
  has open").
* The Help applies the settings at the next login (p. 81, "Resource security
  settings are honored the next time the user logs in"; p. 83, "The new settings
  apply when the user logs in"). CUBI has no server-side session cache to
  invalidate, so the resolver reads the stored row on each request and the
  change is immediate. The divergence is recorded as D-51.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Iterable, Sequence

from construction_pm.application.authorization import is_platform_owner
from construction_pm.security_profiles import holds_admin_superuser_profile

__all__ = [
    "MODE_ALL",
    "MODE_NONE",
    "MODE_NODES",
    "MODE_UNCONFIGURED",
    "ResourceAccess",
    "ResourceSecurityService",
    "ResourceSecurityStore",
    "ResourceSettings",
    "subtree_ids",
    "resolve_resource_access",
    "resource_security_from_connection",
]

# The three settings the Users window stores, plus the state CUBI calls
# "unconfigured" - an account with no directory row at all.
MODE_ALL = "all"
MODE_NONE = "none"
MODE_NODES = "nodes"
MODE_UNCONFIGURED = "unconfigured"


@dataclass(frozen=True)
class ResourceSettings:
    """What the Users window stored for one account (p. 59 step 4)."""

    all_access: bool
    nodes: tuple[str, ...]


@dataclass(frozen=True)
class ResourceAccess:
    """The resolved grant, and the ids it makes visible.

    ``unrestricted`` is the honest short answer for the callers that only need to
    skip work: All Resources, Admin Superuser (p. 67), the platform owner (D-44)
    and an account the directory has never written all mean "everything the
    privilege layer already allows". ``visible`` is meaningful only in
    :data:`MODE_NODES`.
    """

    mode: str
    visible: frozenset[str]
    root_ids: tuple[str, ...]
    reason: str
    unrestricted: bool

    def allows(self, resource_id: str) -> bool:
        if self.unrestricted:
            return True
        if self.mode != MODE_NODES:
            return False
        return resource_id in self.visible

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "reason": self.reason,
            "unrestricted": self.unrestricted,
            "root_ids": list(self.root_ids),
            "visible_count": None if self.unrestricted else len(self.visible),
        }


def subtree_ids(
    root_ids: Iterable[str], pairs: Iterable[tuple[str, str]]
) -> frozenset[str]:
    """Every id at or below one of ``root_ids`` in the given hierarchy (p. 79).

    ``pairs`` is ``(resource_id, parent_resource_id)`` for the resources a reader
    could reach. Parents are collected before children so a cycle cannot loop; a
    root that is absent from ``pairs`` contributes nothing, which is p. 79's
    deleted-resource sentence arriving as an empty set instead of a special case.
    """

    wanted = tuple(dict.fromkeys(str(root) for root in root_ids if str(root)))
    if not wanted:
        return frozenset()
    children: dict[str, list[str]] = {}
    present: set[str] = set()
    for resource_id, parent_id in pairs:
        present.add(str(resource_id))
        children.setdefault(str(parent_id), []).append(str(resource_id))
    seen: set[str] = set()
    frontier = [root for root in wanted if root in present]
    while frontier:
        current = frontier.pop()
        if current in seen:
            continue
        seen.add(current)
        frontier.extend(children.get(current, ()))
    return frozenset(seen)


def resolve_resource_access(
    settings: ResourceSettings | None,
    *,
    pairs: Sequence[tuple[str, str]] = (),
    holds_admin_superuser: bool = False,
    actor_is_platform_owner: bool = False,
) -> ResourceAccess:
    """Turn the stored rows into the grant one reader gets.

    Order follows the Help's own precedence. An Admin Superuser is never subject
    to the settings (p. 59 "Admin Superusers automatically get All Resource
    Access", p. 67, p. 79), and the platform owner is exempt from every stored
    restriction (the 2026-12-06 invariant, D-44). Below those two, the checkbox
    wins over the node list, and an empty list with an unchecked box is No
    Resources - the default a new user is created with (p. 58, p. 79, p. 83).
    """

    if actor_is_platform_owner:
        return ResourceAccess(
            MODE_ALL, frozenset(), (), "platform-owner", True
        )
    if holds_admin_superuser:
        return ResourceAccess(
            MODE_ALL, frozenset(), (), "admin-superuser", True
        )
    if settings is None:
        # No directory row: the window never wrote these two fields for this
        # account. Accounts created through the Users window always get a row
        # (``UserDirectoryService.create_user`` stores all_access=False and an
        # empty node list, which is p. 58's default), so an absent row is a
        # pre-directory account. Refusing it would lock out a database the
        # window has not been used against, so it reads as unconfigured and the
        # privilege layer alone decides - the same legacy bridge the module gate
        # uses when no stored row exists.
        return ResourceAccess(MODE_UNCONFIGURED, frozenset(), (), "unconfigured", True)
    if settings.all_access:
        return ResourceAccess(MODE_ALL, frozenset(), (), "all-resource-access", True)
    roots = tuple(dict.fromkeys(settings.nodes))
    if not roots:
        return ResourceAccess(MODE_NONE, frozenset(), (), "no-resource-access", False)
    visible = subtree_ids(roots, pairs)
    if not visible:
        # p. 79: a user assigned to a resource that has been deleted "automatically
        # get no access to resources".
        return ResourceAccess(MODE_NONE, frozenset(), roots, "assigned-nodes-deleted", False)
    return ResourceAccess(MODE_NODES, visible, roots, "resource-nodes", False)


class ResourceSecurityStore:
    """Reads the two stored fields and the Admin Superuser assignment.

    Both tables are optional here: this store is constructed against whatever
    connection the composition already holds, and an installation without the
    directory or the profile tables simply has no stored settings, which
    :func:`resolve_resource_access` reads as unconfigured rather than as an error.
    """

    def __init__(self, connection: Any, *, dialect: str = "sqlite") -> None:
        self.connection = connection
        self.dialect = dialect

    def _rows(self, sql: str, params: Sequence[Any]) -> list[Any]:
        try:
            return list(self.connection.execute(sql, tuple(params)))
        except Exception:
            return []

    def _placeholder(self) -> str:
        return "%s" if self.dialect == "postgres" else "?"

    def settings(self, tenant_id: str, user_id: str) -> ResourceSettings | None:
        mark = self._placeholder()
        rows = self._rows(
            "SELECT resource_all_access, resource_nodes FROM user_directory_extras"
            f" WHERE tenant_id = {mark} AND user_id = {mark}",
            (tenant_id, user_id),
        )
        if not rows:
            return None
        row = rows[0]
        return ResourceSettings(
            all_access=bool(row[0]),
            nodes=_node_tuple(row[1]),
        )

    def holds_admin_superuser(self, tenant_id: str, user_id: str) -> bool:
        mark = self._placeholder()
        rows = self._rows(
            "SELECT profile_id FROM user_security_profiles WHERE tenant_id = {0}"
            " AND user_id = {0} AND scope = 'global'".format(mark),
            (tenant_id, user_id),
        )
        return holds_admin_superuser_profile(str(row[0]) for row in rows)


def _node_tuple(value: Any) -> tuple[str, ...]:
    if isinstance(value, (list, tuple)):
        items = list(value)
    elif value in (None, ""):
        items = []
    else:
        try:
            decoded = json.loads(str(value))
        except (TypeError, ValueError):
            return ()
        items = list(decoded) if isinstance(decoded, (list, tuple)) else []
    out: list[str] = []
    for item in items:
        node = str(item).strip()
        if node and node not in out:
            out.append(node)
    return tuple(out)


class ResourceSecurityService:
    """The one place the resource-reading paths ask what a session may see."""

    def __init__(self, store: ResourceSecurityStore) -> None:
        self.store = store

    def access_for(
        self,
        *,
        tenant_id: str,
        user_id: str,
        roles: Iterable[str] = (),
        pairs: Sequence[tuple[str, str]] = (),
        settings: ResourceSettings | None = None,
        holds_admin_superuser: bool | None = None,
    ) -> ResourceAccess:
        role_set = frozenset(str(role) for role in roles)
        resolved_settings = (
            settings
            if settings is not None
            else self.store.settings(tenant_id, user_id)
        )
        superuser = (
            holds_admin_superuser
            if holds_admin_superuser is not None
            else self.store.holds_admin_superuser(tenant_id, user_id)
        )
        return resolve_resource_access(
            resolved_settings,
            pairs=pairs,
            holds_admin_superuser=bool(superuser),
            actor_is_platform_owner=is_platform_owner(role_set),
        )

    def summarize(
        self, *, tenant_id: str, user_id: str, roles: Iterable[str] = ()
    ) -> dict[str, Any]:
        """The grant without a resource list: what the window reports back."""

        return self.access_for(
            tenant_id=tenant_id, user_id=user_id, roles=roles, pairs=()
        ).as_dict()


def resource_security_from_connection(
    connection: Any, *, dialect: str = "sqlite"
) -> ResourceSecurityService:
    """Composition seam, named like the other ``*_from_store`` helpers.

    The Administration window and the resource master share one connection in both
    runtimes, so the resolver reads the row the user just saved rather than a copy
    taken at process start.
    """

    return ResourceSecurityService(ResourceSecurityStore(connection, dialect=dialect))
