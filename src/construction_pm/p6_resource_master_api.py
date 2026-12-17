from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_id_lengths import P6IdLengthPolicy, limits_or_defaults
from .p6_data_limits import (
    P6DataLimitPolicy,
    limits_or_defaults as data_limits_for,
)
from .calendar_master_repository import CalendarMasterRepository
from .p6_resource_master_repository import (
    P6Resource,
    P6ResourceRepository,
    resource_tree_order,
)
from .resource_security import MODE_NONE, ResourceAccess

P6_RESOURCE_API_VERSION = "p6-resource-api.v1"


def _require_scope(
    tenant_id: str, project_id: str, auth: AuthorizationContext
) -> None:
    auth.validate()
    if tenant_id != auth.tenant_id or project_id != auth.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _permission(
    policy: AuthorizationPolicy, auth: AuthorizationContext, permission: Permission
) -> None:
    if not policy.is_allowed(auth, permission):
        raise AuthorizationError(
            f"authorization denied for permission={permission.value}"
        )


def _dto(resource: P6Resource) -> dict[str, Any]:
    return {
        "contract_version": P6_RESOURCE_API_VERSION,
        "kind": "p6_resource",
        "scope": {
            "tenant_id": resource.tenant_id,
            "project_id": resource.project_id,
            "project_revision": resource.project_revision,
        },
        "resource": {
            "resource_id": resource.resource_id,
            "name": resource.name,
            "resource_type": resource.resource_type,
            "parent_resource_id": resource.parent_resource_id,
            "calendar_id": resource.calendar_id,
            "default_units_per_time": resource.default_units_per_time,
            "unit_of_measure": resource.unit_of_measure,
            "email": resource.email,
            "is_active": resource.is_active,
            "record_revision": resource.record_revision,
        },
    }


@dataclass(frozen=True)
class P6ResourceAPI:
    """Read/write boundary over the authoritative resource master.

    Resource calendar assignment is enforced here, not only in the editor: a
    stored ``calendar_id`` must name a calendar that exists in the same
    tenant/project/revision scope. The resource master stores only the calendar
    identity; version binding stays with the persisted calendar and assignment
    facts that already carry it.

    This is also where resource security (G57530-01 chapter 9) is applied, and it
    is applied to the dictionary only. p. 80 draws the line for a user with no
    resource access: "Roy cannot see any resources in the Resource Administration
    page. Roy can see resources assigned to a project he has open", and p. 81
    repeats it as a rule - "In the Resource Assignments View you still have access
    to all current project resources even if they are not under your root nodes."
    So ``list``/``get``/``update``/``delete`` here consult
    :attr:`resource_security`, while the assignment, capacity, rate, spread,
    expense and period surfaces keep answering from their own privilege checks.
    ``create`` stays a privilege question with one exception: p. 79, "If a user
    has no resources access, all global resource-related privileges are ignored",
    read with p. 81, "If you have no resource access, you cannot import new
    resources", so a No Resources account is refused; a Selected Resources
    account may add, and p. 81's placement sentence ("new resources are imported
    under your root nodes") has no CUBI importer to apply it to.
    """

    repository: P6ResourceRepository
    authorization_policy: AuthorizationPolicy
    calendar_repository: CalendarMasterRepository
    # G57530-01 §4 p. 39: Resource ID maximum characters.
    id_lengths: P6IdLengthPolicy | None = None
    # G57530-01 §4 p. 38: Resources tree maximum levels (G57535-02 p. 566, 1-25).
    data_limits: P6DataLimitPolicy | None = None
    # G57530-01 §9 pp. 58/79: the Users dialog's resource grant. Absent means the
    # composition has no resolver, in which case the stored rows keep being
    # unread - the gap :mod:`construction_pm.resource_security` closes.
    resource_security: Any | None = None

    def _access(
        self,
        auth_context: AuthorizationContext,
        *,
        tenant_id: str,
        project_id: str,
        project_revision: int,
        items: Any = None,
    ) -> ResourceAccess | None:
        """The p. 79 grant for this session, or ``None`` when unwired.

        The subtree walk needs the whole dictionary, so the read that produced
        ``items`` is reused where one exists and a scope read is taken otherwise.
        """

        if self.resource_security is None:
            return None
        if items is None:
            items = self.repository.list(tenant_id, project_id, project_revision)
        return self.resource_security.access_for(
            tenant_id=tenant_id,
            user_id=auth_context.user_id,
            roles=auth_context.roles,
            pairs=tuple(
                (item.resource_id, item.parent_resource_id or "") for item in items
            ),
        )

    def _validate_calendar(self, resource: P6Resource) -> None:
        if resource.calendar_id is None:
            # No explicit calendar: the project calendar resolves capacity at
            # scheduling time. This is a defined default, not a silent bypass.
            return
        scope = BackendScope(
            resource.tenant_id, resource.project_id, resource.project_revision
        )
        calendars = self.calendar_repository.list(scope)
        if not any(
            calendar.calendar_id == resource.calendar_id for calendar in calendars
        ):
            raise ValueError("RESOURCE_CALENDAR_NOT_FOUND")

    def _validate_parent(
        self, resource: P6Resource, actor_roles: frozenset = frozenset()
    ) -> None:
        if resource.parent_resource_id is None:
            return
        items = self.repository.list(
            resource.tenant_id, resource.project_id, resource.project_revision
        )
        by_id = {item.resource_id: item for item in items}
        if resource.parent_resource_id not in by_id:
            raise ValueError("RESOURCE_PARENT_NOT_FOUND")
        seen = {resource.resource_id}
        cursor = resource.parent_resource_id
        depth = 1
        while cursor is not None:
            if cursor in seen:
                raise ValueError("RESOURCE_HIERARCHY_CYCLE")
            seen.add(cursor)
            cursor = by_id[cursor].parent_resource_id if cursor in by_id else None
            depth += 1
        # The walk already counted the ancestors to prove the link is acyclic, so
        # the ceiling is measured on the same pass instead of a second traversal.
        data_limits_for(
            self.data_limits,
            resource.tenant_id,
            resource.project_id,
            actor_roles=actor_roles,
        ).check_depth("resource_levels", depth)

    def create(self, resource: P6Resource, *, auth_context: AuthorizationContext) -> dict[str, Any]:
        _require_scope(resource.tenant_id, resource.project_id, auth_context)
        _permission(
            self.authorization_policy, auth_context, Permission.PROJECT_WRITE
        )
        access = self._access(
            auth_context,
            tenant_id=resource.tenant_id,
            project_id=resource.project_id,
            project_revision=resource.project_revision,
        )
        if access is not None and access.mode == MODE_NONE:
            raise AuthorizationError("RESOURCE_SECURITY_NO_ACCESS")
        resource.validate()
        existing = self.repository.get(
            resource.tenant_id,
            resource.project_id,
            resource.project_revision,
            resource.resource_id,
        )
        if existing is not None:
            # Create must never silently overwrite a stored master. The editor
            # uses PATCH with the expected revision for every change.
            raise ValueError("RESOURCE_ALREADY_EXISTS")
        self._validate_calendar(resource)
        self._validate_parent(resource, auth_context.roles)
        limits_or_defaults(
            self.id_lengths,
            resource.tenant_id,
            resource.project_id,
            actor_roles=auth_context.roles,
        ).check("resource_id", resource.resource_id)
        return _dto(self.repository.save(resource))

    def update(
        self,
        resource: P6Resource,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(resource.tenant_id, resource.project_id, auth_context)
        _permission(
            self.authorization_policy, auth_context, Permission.PROJECT_WRITE
        )
        access = self._access(
            auth_context,
            tenant_id=resource.tenant_id,
            project_id=resource.project_id,
            project_revision=resource.project_revision,
        )
        if access is not None and not access.allows(resource.resource_id):
            # p. 81: "you can update existing resources only if you have access to
            # them." An unreachable id answers exactly as a missing one does, so a
            # PATCH cannot be used to probe the dictionary for ids.
            raise ValueError("RESOURCE_NOT_FOUND")
        if expected_revision < 1:
            raise ValueError("RESOURCE_REVISION_REQUIRED")
        resource.validate()
        self._validate_calendar(resource)
        self._validate_parent(resource, auth_context.roles)
        limits_or_defaults(
            self.id_lengths,
            resource.tenant_id,
            resource.project_id,
            actor_roles=auth_context.roles,
        ).check("resource_id", resource.resource_id)
        return _dto(
            self.repository.save(resource, expected_revision=expected_revision)
        )

    def delete(
        self,
        tenant_id: str,
        project_id: str,
        project_revision: int,
        resource_id: str,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Delete a resource master only when nothing else references it.

        Assignments, assignment period rows, role-resource links and child
        resources block the delete with ``RESOURCE_IN_USE`` and a per-reference
        count, so no dependent row is left orphaned. Rate, capacity and spread
        facts describe the resource itself and are removed in the same
        transaction; their counts are reported in ``removed_rows``.
        """

        _require_scope(tenant_id, project_id, auth_context)
        _permission(
            self.authorization_policy, auth_context, Permission.PROJECT_WRITE
        )
        access = self._access(
            auth_context,
            tenant_id=tenant_id,
            project_id=project_id,
            project_revision=project_revision,
        )
        if access is not None and not access.allows(resource_id):
            raise ValueError("RESOURCE_NOT_FOUND")
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ValueError("RESOURCE_REVISION_REQUIRED")
        removed_rows = self.repository.delete(
            tenant_id,
            project_id,
            project_revision,
            resource_id,
            expected_revision=expected_revision,
        )
        return {
            "contract_version": P6_RESOURCE_API_VERSION,
            "kind": "p6_resource_deleted",
            "scope": {
                "tenant_id": tenant_id,
                "project_id": project_id,
                "project_revision": project_revision,
            },
            "resource_id": resource_id,
            "deleted": True,
            "removed_rows": removed_rows,
        }

    def get(
        self,
        tenant_id: str,
        project_id: str,
        project_revision: int,
        resource_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(tenant_id, project_id, auth_context)
        _permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        if item := self.repository.get(
            tenant_id, project_id, project_revision, resource_id
        ):
            access = self._access(
                auth_context,
                tenant_id=tenant_id,
                project_id=project_id,
                project_revision=project_revision,
            )
            if access is not None and not access.allows(resource_id):
                # p. 80: the rows outside a user's root nodes are not displayed,
                # and a direct read of one is indistinguishable from a read of a
                # resource that does not exist.
                return None
            return _dto(item)
        return None

    def list(
        self,
        tenant_id: str,
        project_id: str,
        project_revision: int,
        *,
        auth_context: AuthorizationContext,
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(tenant_id, project_id, auth_context)
        _permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        items = self.repository.list(tenant_id, project_id, project_revision)
        access = self._access(
            auth_context,
            tenant_id=tenant_id,
            project_id=project_id,
            project_revision=project_revision,
            items=items,
        )
        if access is not None:
            items = tuple(item for item in items if access.allows(item.resource_id))
        return tuple(_dto(item) for item in resource_tree_order(items))


__all__ = ["P6_RESOURCE_API_VERSION", "P6ResourceAPI"]
