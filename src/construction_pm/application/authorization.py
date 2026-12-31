from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import FrozenSet, Iterable, Optional, Protocol


class AuthorizationError(PermissionError):
    """Raised when an application operation is not authorized."""


class ProjectAccessResolver(Protocol):
    """Reads the project-scoped collaboration grant one account holds.

    Declared here because the application layer must not import the SQL store;
    :class:`construction_pm.project_collaboration.ProjectAccessService` is the
    implementation the runtimes compose.
    """

    def grant_for(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> object | None: ...


class Permission(str, Enum):
    PROJECT_READ = "project.read"
    PROJECT_WRITE = "project.write"
    PROJECT_SCHEDULE = "project.schedule"
    PROJECT_ADMIN = "project.admin"
    # Owner-delegable project management capabilities. They are separate grants,
    # never a global role and never implied by ``project.write``: the project
    # owner decides, per collaborator, who may add or remove members and who may
    # change the project's own settings.
    PROJECT_MEMBERS_MANAGE = "project.members.manage"
    PROJECT_SETTINGS_MANAGE = "project.settings.manage"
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


# --------------------------------------------------------------------------
# The account model, per the owner's architecture decision.
#
# There are exactly three account types, and they are the only thing the
# identity store says about *who* an account is. Everything about *what an
# account may do inside one project* lives in the project's membership rows
# (``project_collaboration``), never in a role token. The legacy
# ``viewer``/``planner``/``project_admin`` tokens are not account types: they
# are the historical project-role spelling that the migration turns into
# per-project access levels, and the policy below still reads them only so an
# un-migrated session keeps the access it already had.
# --------------------------------------------------------------------------
ACCOUNT_PRO_USER = "pro_user"
ACCOUNT_GLOBAL_ADMIN = "global_admin"
ACCOUNT_FREE_USER = "free_user"
ACCOUNT_TYPES = (ACCOUNT_PRO_USER, ACCOUNT_GLOBAL_ADMIN, ACCOUNT_FREE_USER)

ACCOUNT_LABELS_EN = {
    ACCOUNT_PRO_USER: "Pro User",
    ACCOUNT_GLOBAL_ADMIN: "Global Admin",
    ACCOUNT_FREE_USER: "Free User",
}
ACCOUNT_LABELS_FA = {
    ACCOUNT_PRO_USER: "کاربر حرفه‌ای",
    ACCOUNT_GLOBAL_ADMIN: "مدیر کل سامانه",
    ACCOUNT_FREE_USER: "کاربر آزاد",
}

# Everything a Free User account may ever hold. The list is the whole
# restriction: it cannot read a project, open the Workbench, create anything or
# manage a member, because no other permission is reachable for this account
# type. Which form it may complete is answered by the form surface from the
# selection stored for the account, so this stays one rule and never grows into
# a second Permission Matrix.
FREE_USER_PERMISSIONS = frozenset(
    {Permission.FORM_READ, Permission.FORM_FILL, Permission.FORM_SUBMIT}
)

# Project-scoped collaboration levels the owner can hand out.
ACCESS_LEVEL_READ = "read"
ACCESS_LEVEL_WRITE = "write"
ACCESS_LEVEL_LIMITED_WBS_READ = "limited_wbs_read"
PROJECT_ACCESS_LEVELS = (
    ACCESS_LEVEL_READ,
    ACCESS_LEVEL_WRITE,
    ACCESS_LEVEL_LIMITED_WBS_READ,
)

# ``account_type`` for a session that predates the column. Every legacy
# Engineering/Enterprise project role was an account *inside* the product, so it
# describes a Pro User; only the owner token is a different account type.
LEGACY_ACCOUNT_ROLE_TOKENS = {
    "viewer": ACCOUNT_PRO_USER,
    "planner": ACCOUNT_PRO_USER,
    "project_admin": ACCOUNT_PRO_USER,
    "enterprise_viewer": ACCOUNT_PRO_USER,
    "enterprise_user": ACCOUNT_PRO_USER,
    "enterprise_admin": ACCOUNT_PRO_USER,
    "test_user": ACCOUNT_PRO_USER,
    ACCOUNT_GLOBAL_ADMIN: ACCOUNT_GLOBAL_ADMIN,
    ACCOUNT_PRO_USER: ACCOUNT_PRO_USER,
    ACCOUNT_FREE_USER: ACCOUNT_FREE_USER,
}


def account_type_for_roles(roles: Optional[Iterable[str]]) -> str:
    """Derive the account type of a session from its role tokens.

    ``global_admin`` and ``free_user`` win over everything else, because they
    describe the account rather than a project grant. A session that carries
    only project-role tokens is a Pro User: those tokens decide project access
    through membership, never through the account.
    """

    tokens = {role for role in (roles or ()) if isinstance(role, str) and role}
    if ACCOUNT_GLOBAL_ADMIN in tokens:
        return ACCOUNT_GLOBAL_ADMIN
    if ACCOUNT_FREE_USER in tokens:
        return ACCOUNT_FREE_USER
    for token in sorted(tokens):
        derived = LEGACY_ACCOUNT_ROLE_TOKENS.get(token)
        if derived:
            return derived
    return ACCOUNT_PRO_USER if tokens else ""


def normalize_account_type(value: object) -> str:
    """Accept the stored/transport spellings of an account type, reject others."""

    if not isinstance(value, str):
        raise AuthorizationError("ACCOUNT_TYPE_INVALID")
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "pro": ACCOUNT_PRO_USER,
        "prouser": ACCOUNT_PRO_USER,
        "globaladmin": ACCOUNT_GLOBAL_ADMIN,
        "owner": ACCOUNT_GLOBAL_ADMIN,
        "free": ACCOUNT_FREE_USER,
        "freeuser": ACCOUNT_FREE_USER,
    }
    account_type = aliases.get(cleaned.replace("_", ""), cleaned)
    if account_type not in ACCOUNT_TYPES:
        raise AuthorizationError("ACCOUNT_TYPE_INVALID")
    return account_type


def normalize_access_level(value: object) -> str:
    """Accept the owner-facing spellings of a project access level."""

    if not isinstance(value, str):
        raise AuthorizationError("PROJECT_ACCESS_LEVEL_INVALID")
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "read": ACCESS_LEVEL_READ,
        "readonly": ACCESS_LEVEL_READ,
        "read_only": ACCESS_LEVEL_READ,
        "write": ACCESS_LEVEL_WRITE,
        "readwrite": ACCESS_LEVEL_WRITE,
        "read_write": ACCESS_LEVEL_WRITE,
        "limited_wbs_read": ACCESS_LEVEL_LIMITED_WBS_READ,
        "limitedwbsread": ACCESS_LEVEL_LIMITED_WBS_READ,
        "wbs_limited_read": ACCESS_LEVEL_LIMITED_WBS_READ,
    }
    level = aliases.get(cleaned.replace("_", ""), cleaned)
    if level not in PROJECT_ACCESS_LEVELS:
        raise AuthorizationError("PROJECT_ACCESS_LEVEL_INVALID")
    return level


# What each collaboration level decides. The list is deliberately short: a level
# is a *bundle of the existing permissions*, not a new permission matrix, so the
# simplified model does not grow a parallel one.
_LEVEL_PERMISSIONS: dict[str, FrozenSet[Permission]] = {
    ACCESS_LEVEL_READ: frozenset(
        {
            Permission.PROJECT_READ,
            Permission.FORM_READ,
            Permission.KNOWLEDGE_READ,
        }
    ),
    ACCESS_LEVEL_WRITE: frozenset(
        {
            Permission.PROJECT_READ,
            Permission.PROJECT_WRITE,
            Permission.PROJECT_SCHEDULE,
            Permission.FORM_READ,
            Permission.FORM_CREATE,
            Permission.FORM_FILL,
            Permission.FORM_SUBMIT,
            Permission.FORM_EXPORT,
            Permission.KNOWLEDGE_READ,
            Permission.KNOWLEDGE_CONTRIBUTE,
            Permission.ASSISTANT_ACTION,
        }
    ),
    ACCESS_LEVEL_LIMITED_WBS_READ: frozenset(
        {
            Permission.PROJECT_READ,
            Permission.FORM_READ,
        }
    ),
}

# The owner of a project holds every project-scoped permission of that project
# and nothing beyond it: owning a project is never a global role.
_OWNER_PERMISSIONS: FrozenSet[Permission] = frozenset(Permission)


def permissions_for_access_level(
    level: str,
    *,
    is_project_owner: bool = False,
    can_manage_members: bool = False,
    can_manage_settings: bool = False,
) -> FrozenSet[Permission]:
    """Expand one membership row into the permissions it grants."""

    if is_project_owner:
        return _OWNER_PERMISSIONS
    if level not in _LEVEL_PERMISSIONS:
        return frozenset()
    grants = set(_LEVEL_PERMISSIONS[level])
    if can_manage_members:
        grants.add(Permission.PROJECT_MEMBERS_MANAGE)
    if can_manage_settings:
        grants.add(Permission.PROJECT_SETTINGS_MANAGE)
    return frozenset(grants)


@dataclass(frozen=True)
class AuthorizationContext:
    tenant_id: str
    project_id: str
    user_id: str
    roles: FrozenSet[str] = frozenset()
    shared_reference: bool = False
    # --- account identity -------------------------------------------------
    # ``pro_user`` / ``global_admin`` / ``free_user``. Empty means the session
    # predates the account-type column, in which case the type is derived from
    # the stored role tokens (see ``account_type_for_roles``).
    account_type: str = ""
    # --- project-scoped collaboration state -------------------------------
    # Filled by :class:`construction_pm.application.project_lifecycle.ProjectContext`
    # from the membership row the project owner granted. They are the reason a
    # Pro User can be a reader in one project and a writer in another: the
    # account's global identity never changes, only these rows do.
    project_level: str = ""
    is_project_owner: bool = False
    can_manage_members: bool = False
    can_manage_settings: bool = False
    # ``limited_wbs_read`` names the WBS branches the owner made visible. An
    # empty set with ``wbs_scope_limited`` means the collaborator sees nothing of
    # the structure until the owner selects a branch.
    wbs_scope_limited: bool = False
    wbs_roots: FrozenSet[str] = frozenset()
    # The membership row carries no level: it was written before this decision, or by
    # a surface that only grants project access. The account keeps the role-token
    # authority it already had there - the migration must not silently drop access -
    # until the project owner states a level. The flag is set from the grant, never
    # from the request.
    legacy_unclassified: bool = False
    # The caller's account registered itself against the personal tenant the sign-up
    # flow minted for it, which is the one case where an account has no organization
    # behind it and no administrator who assigned it a profile. It is read from the
    # identity row, never from the request, and it decides only the account-level
    # creation rule in :meth:`RoleBasedAuthorizationPolicy.can_create_project`.
    personal_space: bool = False

    def validate(self) -> None:
        for name, value in (("tenant_id", self.tenant_id), ("project_id", self.project_id), ("user_id", self.user_id)):
            if not isinstance(value, str) or not value.strip():
                raise AuthorizationError(f"INVALID_AUTHORIZATION_{name.upper()}")
        if not isinstance(self.roles, frozenset) or any(not isinstance(role, str) or not role.strip() for role in self.roles):
            raise AuthorizationError("INVALID_AUTHORIZATION_ROLES")
        if not isinstance(self.shared_reference, bool):
            raise AuthorizationError("INVALID_AUTHORIZATION_SHARED_REFERENCE")
        if self.project_level and self.project_level not in PROJECT_ACCESS_LEVELS:
            raise AuthorizationError("INVALID_AUTHORIZATION_PROJECT_LEVEL")
        for name in (
            "is_project_owner",
            "can_manage_members",
            "can_manage_settings",
            "wbs_scope_limited",
            "legacy_unclassified",
            "personal_space",
        ):
            if not isinstance(getattr(self, name), bool):
                raise AuthorizationError(f"INVALID_AUTHORIZATION_{name.upper()}")
        if not isinstance(self.wbs_roots, frozenset) or any(
            not isinstance(root, str) or not root.strip() for root in self.wbs_roots
        ):
            raise AuthorizationError("INVALID_AUTHORIZATION_WBS_ROOTS")
        if self.account_type and self.account_type not in ACCOUNT_TYPES:
            raise AuthorizationError("INVALID_AUTHORIZATION_ACCOUNT_TYPE")

    @property
    def effective_account_type(self) -> str:
        """The account type this context decides for, legacy roles included."""

        return self.account_type or account_type_for_roles(self.roles)

    def allows_wbs(self, wbs_id: str) -> bool:
        """Whether this context may read one WBS element at all.

        Only ``limited_wbs_read`` narrows the structure; every other level, the
        owner and the platform owner see the whole tree. The rule is applied in
        the backend read paths, so hiding a branch in the browser is never the
        control.
        """

        if not self.wbs_scope_limited:
            return True
        return isinstance(wbs_id, str) and wbs_id in self.wbs_roots

    def with_grant(self, grant: object | None) -> "AuthorizationContext":
        """Attach one project-membership row to this context.

        ``grant`` is duck-typed on purpose: the application layer must not import
        the collaboration store's dataclass. ``None`` (or any object without a
        ``level``) clears the project-scoped fields, which is how a revoked
        membership takes effect on the very next request.
        """

        return replace(
            self,
            project_level=str(getattr(grant, "level", "") or ""),
            is_project_owner=bool(getattr(grant, "is_owner", False)),
            can_manage_members=bool(getattr(grant, "can_manage_members", False)),
            can_manage_settings=bool(getattr(grant, "can_manage_settings", False)),
            wbs_scope_limited=bool(getattr(grant, "wbs_scope_limited", False)),
            wbs_roots=frozenset(getattr(grant, "wbs_roots", ()) or ()),
            legacy_unclassified=bool(
                getattr(grant, "legacy_unclassified", False)
            ),
        )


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


# --------------------------------------------------------------------------
# One role authority: Engineering roles decide every environment.
#
# CUBI-ARCH-ROLE-001 makes the Engineering model the only role and permission
# authority. Enterprise is a reporting/view-only consumer, so its surfaces must
# answer from these sets instead of a parallel vocabulary. The legacy
# ``enterprise_*`` tokens still exist on preview/demo sessions and in older
# stored sessions; they are translated here rather than honoured as a second
# role model, and the translation is the single place that knows them.
# --------------------------------------------------------------------------
ENGINEERING_READ_ROLES = frozenset({"viewer", "planner", "project_admin"})
ENGINEERING_WRITE_ROLES = frozenset({"planner", "project_admin"})
ENGINEERING_ADMIN_ROLES = frozenset({"project_admin"})

LEGACY_ENTERPRISE_ROLE_TOKENS = {
    "enterprise_viewer": "viewer",
    "enterprise_user": "planner",
    "enterprise_admin": "project_admin",
}


def unified_roles(roles: Optional[Iterable[str]]) -> FrozenSet[str]:
    """Return the session roles with the legacy Enterprise tokens translated.

    The result is used only for *authorization*; the original token list is what
    the UI displays. A role outside both vocabularies (for example the
    organization-access labels) passes through unchanged and therefore grants
    nothing here.
    """
    if not roles:
        return frozenset()
    unified = {role for role in roles if isinstance(role, str) and role}
    for legacy, engineering in LEGACY_ENTERPRISE_ROLE_TOKENS.items():
        if legacy in unified:
            unified.add(engineering)
    return frozenset(unified)



class RoleBasedAuthorizationPolicy:
    """Framework/provider-neutral account-and-membership policy.

    Three rules decide every answer, in this order:

    * ``global_admin`` is the product owner's exclusive account type. It is the
      one deliberate exception to the membership model and is never granted by a
      project invitation;
    * ``free_user`` is a form-only account. It reaches no project, no workbench
      and no Engineering data, whatever its rows say elsewhere;
    * every other account is a Pro User, whose project permissions come from the
      membership row of *that* project (``project_level``), not from a role.

    The role-token branch at the end is the compatibility path for the
    pre-decision sessions that still carry ``viewer``/``planner``/
    ``project_admin``; :func:`account_type_for_roles` keeps them working while the
    migration rewrites them into membership rows. Once an account row carries an
    ``account_type`` the column is authoritative: a migrated Pro User with no
    membership in the project is refused even if a stale legacy token is still on
    the session. A context with neither an account type nor a membership row
    therefore falls back to its role tokens, so no existing account loses access
    before it is migrated.
    """

    def __init__(self, role_permissions: dict[str, FrozenSet[Permission]]) -> None:
        self._role_permissions = {
            role: frozenset(permissions)
            for role, permissions in role_permissions.items()
        }

    def is_allowed(self, context: AuthorizationContext, permission: Permission) -> bool:
        context.validate()
        account_type = context.effective_account_type
        if account_type == ACCOUNT_FREE_USER:
            # A Free User reaches its selected form and nothing else: no shared
            # reference project, no Workbench, no project write. The form family
            # is the only surface this account type can reach at all, and the
            # form API narrows it further to the templates chosen for the
            # account, so an unselected form is refused there rather than here.
            return permission in FREE_USER_PERMISSIONS
        if context.shared_reference and permission is Permission.PROJECT_READ:
            return True
        if account_type == ACCOUNT_GLOBAL_ADMIN or is_platform_owner(context.roles):
            return True
        # ``legacy_role_permissions`` is the pre-decision authority. It decides an
        # unclassified membership row and nothing else.
        legacy_role_permissions = self._legacy_role_permissions(context)
        if context.project_level or context.is_project_owner:
            grants = permissions_for_access_level(
                context.project_level,
                is_project_owner=context.is_project_owner,
                can_manage_members=context.can_manage_members,
                can_manage_settings=context.can_manage_settings,
            )
            if context.legacy_unclassified:
                grants = grants | legacy_role_permissions
            return permission in grants
        if context.legacy_unclassified:
            return permission in legacy_role_permissions
        if context.account_type == ACCOUNT_PRO_USER:
            # The account column is authoritative: a Pro User with no membership row
            # in this project holds nothing in it, even while the session still
            # carries a legacy role token. Being on one project never leaks into
            # another.
            return False
        return permission in legacy_role_permissions

    def _legacy_role_permissions(
        self, context: AuthorizationContext
    ) -> FrozenSet[Permission]:
        """The permissions one session's role tokens carry, pre-decision."""

        grants: set = set()
        for role in effective_project_roles(context.roles):
            grants |= self._role_permissions.get(role, frozenset())
        return frozenset(grants)

    def require(self, context: AuthorizationContext, permission: Permission) -> None:
        if not self.is_allowed(context, permission):
            raise AuthorizationError(
                f"authorization denied for permission={permission.value}"
            )

    def can_create_project(self, context: AuthorizationContext) -> bool:
        """Whether this account may create its own Engineering project.

        Creation is an account-type rule, not a project grant: the project and
        its owner row do not exist yet, so there is nothing to be a member of.
        A Pro User owns the projects they create; a Free User creates none.

        A session that still carries a legacy role token is judged the way it was
        judged before the decision, so this rule never hands project creation to an
        account that could not create a project yesterday: ``viewer`` and
        ``planner`` stay out, ``project_admin`` stays in. An account whose whole
        authority is the stored ``pro_user`` column is a Pro User by the decision
        and creates its own project.

        The one exception is a personal space: an account that registered itself
        against the tenant the sign-up flow minted for it. That token is the
        least-privilege default the identity layer stamps on every new account
        (``identity_session.SQLiteIdentityStore.create_registered_user``), not a
        profile an administrator chose, and the recorded decision says such an
        account owns its personal space and creates its own projects with no
        organizational membership
        (``docs/audits/ACCOUNT_TYPES_PROJECT_COLLABORATION_2026-12-08.md`` and the
        first witness in ``tests/test_account_types_project_collaboration.py``).
        Answering that account with the legacy branch made the documented
        sign-up path impossible, because ``/api/signup`` hands out ``pro_user``
        together with ``viewer``. So a personal space is judged by its account
        type. The flag comes from the identity row, it is consulted nowhere else,
        and it grants nothing inside any project - the created project is scoped
        to the caller's own tenant with the caller recorded as its owner, exactly
        as it is for a ``project_admin``.
        """

        context.validate()
        account_type = context.effective_account_type
        if account_type == ACCOUNT_FREE_USER:
            return False
        if account_type == ACCOUNT_GLOBAL_ADMIN or is_platform_owner(context.roles):
            return True
        if context.personal_space:
            return account_type == ACCOUNT_PRO_USER
        legacy = self._legacy_role_permissions(context)
        if legacy:
            return Permission.PROJECT_ADMIN in legacy
        return account_type == ACCOUNT_PRO_USER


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
                Permission.PROJECT_MEMBERS_MANAGE,
                Permission.PROJECT_SETTINGS_MANAGE,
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
