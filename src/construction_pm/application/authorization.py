from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import FrozenSet, Protocol


class AuthorizationError(PermissionError):
    """Raised when an application operation is not authorized."""


class Permission(str, Enum):
    PROJECT_READ = "project.read"
    PROJECT_WRITE = "project.write"
    PROJECT_SCHEDULE = "project.schedule"
    PROJECT_ADMIN = "project.admin"
    # Form Builder capabilities are separate grants, not aliases of project write.
    FORM_READ = "form.read"
    FORM_CREATE = "form.create"
    FORM_DESIGN = "form.design"
    FORM_FILL = "form.fill"
    FORM_SUBMIT = "form.submit"
    FORM_REVIEW = "form.review"
    FORM_APPROVE = "form.approve"
    FORM_PUBLISH = "form.publish"
    FORM_EXPORT = "form.export"
    FORM_LIBRARY_ADMIN = "form.library.admin"
    # Knowledge base and assistant capabilities are separate grants. Reading
    # approved knowledge is not permission to contribute, review or publish it,
    # and assistant action approval is never implied by project write access.
    KNOWLEDGE_READ = "knowledge.read"
    KNOWLEDGE_CONTRIBUTE = "knowledge.contribute"
    KNOWLEDGE_REVIEW = "knowledge.review"
    KNOWLEDGE_PUBLISH = "knowledge.publish"
    ASSISTANT_ACTION = "assistant.action"


@dataclass(frozen=True)
class AuthorizationContext:
    tenant_id: str
    project_id: str
    user_id: str
    roles: FrozenSet[str] = frozenset()
    shared_reference: bool = False
    # True only when the repository resolves this account as owner of this
    # personal project. It is never inferred from an account or org role.
    personal_owner: bool = False

    def validate(self) -> None:
        for name, value in (("tenant_id", self.tenant_id), ("project_id", self.project_id), ("user_id", self.user_id)):
            if not isinstance(value, str) or not value.strip():
                raise AuthorizationError(f"INVALID_AUTHORIZATION_{name.upper()}")
        if not isinstance(self.roles, frozenset) or any(not isinstance(role, str) or not role.strip() for role in self.roles):
            raise AuthorizationError("INVALID_AUTHORIZATION_ROLES")
        if not isinstance(self.shared_reference, bool):
            raise AuthorizationError("INVALID_AUTHORIZATION_SHARED_REFERENCE")
        if not isinstance(self.personal_owner, bool):
            raise AuthorizationError("INVALID_AUTHORIZATION_PERSONAL_OWNER")


class AuthorizationPolicy(Protocol):
    def is_allowed(self, context: AuthorizationContext, permission: Permission) -> bool: ...


PLATFORM_OWNER_ROLE = "global_admin"

# The project roles an account owner holds in every project of its tenant.
# ``project_admin`` already carries every project permission, so the owner
# never depends on an extra allow-list branch in the policy.
PLATFORM_OWNER_PROJECT_ROLES = frozenset({"planner", "project_admin"})


def is_platform_owner(roles: FrozenSet[str]) -> bool:
    return PLATFORM_OWNER_ROLE in roles


def effective_project_roles(roles: FrozenSet[str]) -> FrozenSet[str]:
    """Return the roles a session holds in a project.

    The platform owner is not a project membership; its effective project role
    is the administrator/planner pair, granted in every project of the tenant.
    Ordinary sessions keep exactly the roles the session service issued.
    """
    if is_platform_owner(roles):
        return frozenset(roles) | PLATFORM_OWNER_PROJECT_ROLES
    return frozenset(roles)


class RoleBasedAuthorizationPolicy:
    """Framework/provider-neutral role-to-permission policy.

    ``global_admin`` is the tenant's platform owner and is deliberately absent
    from the P6 administration matrix, which documents only the project roles.
    The policy evaluates the owner's effective project roles instead of adding
    a separate all-permissions branch, so the matrix and enforcement agree.
    """

    def __init__(self, role_permissions: dict[str, FrozenSet[Permission]]) -> None:
        self._role_permissions = {
            role: frozenset(permissions)
            for role, permissions in role_permissions.items()
        }

    def is_allowed(self, context: AuthorizationContext, permission: Permission) -> bool:
        context.validate()
        # The reserved site owner precedes ordinary project/reference limits.
        if is_platform_owner(context.roles):
            return True
        if context.shared_reference and permission is Permission.PROJECT_READ:
            return True
        if context.personal_owner:
            return True
        roles = effective_project_roles(context.roles)
        return any(
            permission in self._role_permissions.get(role, frozenset())
            for role in roles
        )

    def require(self, context: AuthorizationContext, permission: Permission) -> None:
        if not self.is_allowed(context, permission):
            raise AuthorizationError(
                f"authorization denied for permission={permission.value}"
            )


def default_role_permissions() -> dict[str, FrozenSet[Permission]]:
    """Return the authoritative role-to-permission grants of the default policy."""
    return {
        "viewer": frozenset(
            {
                Permission.PROJECT_READ,
                Permission.FORM_READ,
                Permission.KNOWLEDGE_READ,
            }
        ),
        "planner": frozenset(
            {
                Permission.PROJECT_READ,
                Permission.PROJECT_WRITE,
                Permission.PROJECT_SCHEDULE,
                Permission.FORM_READ,
                Permission.FORM_CREATE,
                Permission.FORM_DESIGN,
                Permission.FORM_FILL,
                Permission.FORM_SUBMIT,
                Permission.FORM_REVIEW,
                Permission.FORM_EXPORT,
                Permission.KNOWLEDGE_READ,
                Permission.KNOWLEDGE_CONTRIBUTE,
                Permission.ASSISTANT_ACTION,
            }
        ),
        "project_admin": frozenset(
            {
                Permission.PROJECT_READ,
                Permission.PROJECT_WRITE,
                Permission.PROJECT_SCHEDULE,
                Permission.PROJECT_ADMIN,
                Permission.FORM_READ,
                Permission.FORM_CREATE,
                Permission.FORM_DESIGN,
                Permission.FORM_FILL,
                Permission.FORM_SUBMIT,
                Permission.FORM_REVIEW,
                Permission.FORM_APPROVE,
                Permission.FORM_PUBLISH,
                Permission.FORM_EXPORT,
                Permission.FORM_LIBRARY_ADMIN,
                Permission.KNOWLEDGE_READ,
                Permission.KNOWLEDGE_CONTRIBUTE,
                Permission.KNOWLEDGE_REVIEW,
                Permission.KNOWLEDGE_PUBLISH,
                Permission.ASSISTANT_ACTION,
            }
        ),
    }


def default_project_policy() -> RoleBasedAuthorizationPolicy:
    return RoleBasedAuthorizationPolicy(default_role_permissions())
