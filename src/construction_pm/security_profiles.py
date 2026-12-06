"""Security profiles: the P6 v26 profile model, persisted and enforced.

Implements *Admin > Security Profiles* and the profile half of *Admin > Users*
as the reference guide defines them (G57530-01 Chapter 8):

* a **global profile** sets what a user may do to application-wide data, and
  every user must have one ("P6 Professional requires that all users have a
  global profile", p. 61);
* a **project profile** sets what a user may do inside a project, and a user
  without one cannot reach the project at all unless their global profile is
  Admin Superuser (p. 68, p. 77);
* **Admin Superuser** and **Project Superuser** are shipped, locked profiles
  that carry every privilege of their scope; the Admin Superuser profile
  "cannot be edited" (p. 61);
* new users land on the **default** profile of each scope (p. 74, and the
  Default checkbox on p. 76).

Privilege semantics come from :mod:`construction_pm.security_privileges`; this
module owns storage, mutation rules and the two invariants the product owner
fixed for this line.

Invariants
----------

1. **The platform owner cannot be reached through this surface.** An account
   holding ``global_admin`` (``authorization.PLATFORM_OWNER_ROLE``) may not be
   deactivated, locked, expired, re-profiled, module-restricted, password-reset
   or deleted by anyone, including another administrator. Only the account
   itself, re-authenticated, may change its own state. Concretely:

   * :data:`GLOBAL_ADMIN_PROTECTED` is raised for every such attempt;
   * :meth:`SecurityProfileService.effective_privileges` returns the complete
     catalogue for that account whatever its stored profile says, and
     :meth:`effective_module_access` returns every module, so a stale or
     hostile row can never subtract the owner's access.

2. **The shipped superuser profiles stay superusers.** ``Admin Superuser`` and
   ``Project Superuser`` cannot be renamed, edited, un-defaulted or deleted,
   and resolve to the full catalogue even if their stored grant rows are
   missing or were tampered with (:data:`PROFILE_IS_BUILTIN`,
   :meth:`SecurityProfileService.resolve_privileges`). Applying either profile
   to a user is an owner-only act, exactly as the guide states on pp. 60, 61,
   76 and 78.

Both are enforced in the service, not in the UI, so a direct HTTP call hits the
same wall as a greyed-out button.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from .application.authorization import PLATFORM_OWNER_ROLE
from .security_privileges import (
    GLOBAL_SCOPE,
    MODULE_KEYS,
    PRIVILEGE_BY_KEY,
    PROJECT_SCOPE,
    catalogue,
    expand,
    missing_prerequisites,
    rejected_privileges,
)

CONTRACT_VERSION = "cubi-security-profiles.v1"

SUPERUSER_GLOBAL_PROFILE_ID = "sp-global-admin-superuser"
SUPERUSER_PROJECT_PROFILE_ID = "sp-project-superuser"
SUPERUSER_GLOBAL_NAME = "Admin Superuser"
SUPERUSER_PROJECT_NAME = "Project Superuser"
BUILTIN_PROFILE_IDS = frozenset(
    {SUPERUSER_GLOBAL_PROFILE_ID, SUPERUSER_PROJECT_PROFILE_ID}
)

# Stable machine codes. The Administration window shows a localized sentence per
# code, so the reason an action was refused survives a copy change.
GLOBAL_ADMIN_PROTECTED = "GLOBAL_ADMIN_PROTECTED"
PROFILE_IS_BUILTIN = "PROFILE_IS_BUILTIN"
PROFILE_NOT_FOUND = "PROFILE_NOT_FOUND"
PROFILE_NAME_REQUIRED = "PROFILE_NAME_INVALID"
PROFILE_NAME_DUPLICATE = "PROFILE_NAME_DUPLICATE"
PROFILE_SCOPE_MISMATCH = "PROFILE_SCOPE_MISMATCH"
PROFILE_IN_USE = "PROFILE_IN_USE"
PROFILE_IS_DEFAULT = "PROFILE_IS_DEFAULT"
PROFILE_HAS_NO_GRANTS = "PROFILE_GRANTS_INVALID"
PRIVILEGE_NOT_IN_CATALOGUE = "PRIVILEGE_NOT_IN_CATALOGUE"
PRIVILEGE_PREREQUISITE_MISSING = "PRIVILEGE_PREREQUISITE_MISSING"
SUPERUSER_PROFILE_REQUIRES_OWNER = "SUPERUSER_PROFILE_REQUIRES_OWNER"
# G57530-01 §8 p. 60: a maintainer who is not an Admin Superuser cannot
# touch an Admin Superuser account.
ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED = "ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED"
MODULE_UNKNOWN = "MODULE_UNKNOWN"
# The Project Access tab picks an OBS element first (G57530-01 pp. 60, 77; # G57535-02 pp. 487-488), so an assignment can name an element that was deleted # or never existed. That is a missing referent, not a malformed request.
OBS_ELEMENT_NOT_FOUND = "OBS_ELEMENT_NOT_FOUND"
# A caller asked for a scope that is neither "global" nor "project". This is a
# malformed request rather than a clash with stored state, so it answers 400.
INVALID_SCOPE = "INVALID_PRIVILEGE_SCOPE"
REVISION_CONFLICT = "REVISION_CONFLICT"
NO_UPDATES = "NO_UPDATES"
USER_NOT_FOUND = "USER_NOT_FOUND"


ERROR_CATEGORY_BY_CODE: dict[str, str] = {
    PROFILE_NOT_FOUND: "not_found",
    USER_NOT_FOUND: "not_found",
    PROFILE_IS_BUILTIN: "conflict",
    PROFILE_NAME_DUPLICATE: "conflict",
    PROFILE_IN_USE: "conflict",
    PROFILE_IS_DEFAULT: "conflict",
    PROFILE_SCOPE_MISMATCH: "conflict",
    REVISION_CONFLICT: "conflict",
    GLOBAL_ADMIN_PROTECTED: "authorization",
    SUPERUSER_PROFILE_REQUIRES_OWNER: "authorization",
    ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED: "authorization",
    PROFILE_NAME_REQUIRED: "validation",
    PROFILE_HAS_NO_GRANTS: "validation",
    PRIVILEGE_NOT_IN_CATALOGUE: "validation",
    PRIVILEGE_PREREQUISITE_MISSING: "validation",
    MODULE_UNKNOWN: "validation",
    OBS_ELEMENT_NOT_FOUND: "not_found",
    INVALID_SCOPE: "validation",
    NO_UPDATES: "validation",
}


def register_error_categories(mapping: Mapping[str, str]) -> None:
    """Extend the code -> category table from a module that builds on this one.

    :mod:`construction_pm.user_directory` refuses with its own stable codes; without
    this hook it would have to import-edit this module (a cycle) or be answered with
    the default ``conflict`` status, which would call a malformed request a clash
    with stored state.
    """

    for code, category in mapping.items():
        if category not in ("validation", "conflict", "authorization", "not_found"):
            raise ValueError(f"UNSUPPORTED_ERROR_CATEGORY:{category}")
        ERROR_CATEGORY_BY_CODE[code] = category


class SecurityProfileError(ValueError):
    """A refused profile operation, with a stable machine code."""

    def __init__(self, code: str, detail: Mapping[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})

    def as_dict(self) -> dict[str, Any]:
        """Transport shape: a code, an HTTP-mappable category and the specifics.

        ``GLOBAL_ADMIN_PROTECTED`` answers 403 rather than 409 because it is a
        statement about who may touch an account, not about row state.
        """
        payload: dict[str, Any] = {
            "code": self.code,
            "category": ERROR_CATEGORY_BY_CODE.get(self.code, "conflict"),
        }
        if self.detail:
            payload["detail"] = self.detail
        return payload


def _now_iso(when: datetime | None) -> str:
    value = when or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class SecurityProfile:
    """One row of the Security Profiles dialog."""

    profile_id: str
    tenant_id: str
    scope: str
    name: str
    privileges: frozenset[str] = frozenset()
    is_builtin: bool = False
    is_default: bool = False
    revision: int = 1
    created_at: str = ""
    updated_at: str = ""
    updated_by: str = ""
    assigned_users: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_version": CONTRACT_VERSION,
            "profile_id": self.profile_id,
            "tenant_id": self.tenant_id,
            "scope": self.scope,
            "name": self.name,
            "privileges": sorted(self.privileges),
            "is_builtin": self.is_builtin,
            "is_default": self.is_default,
            "revision": self.revision,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
            "assigned_users": self.assigned_users,
            # The dialog must not offer what the guide forbids editing.
            "editable": not self.is_builtin,
        }


@dataclass(frozen=True)
class Actor:
    """Who is asking, as the server resolved it from the session."""

    user_id: str
    tenant_id: str
    roles: frozenset[str] = frozenset()

    @property
    def is_platform_owner(self) -> bool:
        return PLATFORM_OWNER_ROLE in self.roles


@dataclass(frozen=True)
class TargetUser:
    """The identity record a profile or module change is being applied to."""

    user_id: str
    tenant_id: str
    roles: frozenset[str] = frozenset()
    active: bool = True

    @property
    def is_platform_owner(self) -> bool:
        return PLATFORM_OWNER_ROLE in self.roles


# --------------------------------------------------------------------------
# The p. 60 maintenance rule.
#
# "Only an Admin Superuser can add, edit, or delete Admin Superusers or change an
# Admin Superuser's password" (G57530-01 §8 p. 60, the identical sentence in
# G57535-02 p. 480). The subject of that sentence is the profile rather than one
# account: p. 61 says "You can assign the Admin Superuser profile to as many
# users as you like" and p. 76 repeats it, so an
# organization holds several Admin Superusers and every one of them is protected
# from a maintainer who is not one. The rule lives in this module and both
# windows call it, so the Users tabs and the profile service cannot drift apart.
# --------------------------------------------------------------------------


def holds_admin_superuser_profile(profile_ids: Iterable[object]) -> bool:
    """Whether any id in this assignment set is the Admin Superuser profile."""

    return SUPERUSER_GLOBAL_PROFILE_ID in {str(value) for value in profile_ids}


def admin_superuser_maintenance_allowed(
    target_profile_ids: Iterable[object],
    actor_profile_ids: Iterable[object],
    *,
    actor_is_platform_owner: bool = False,
) -> bool:
    """Whether this actor may maintain the target under the p. 60 sentence.

    A target who is not an Admin Superuser needs no special maintainer, so the
    rule only ever adds a restriction. The platform owner is never restricted
    (the owner's 2026-12-06 invariant, recorded as D-44), and an actor assigned
    the Admin Superuser profile is an Admin Superuser for this purpose, which is
    what "Only an Admin Superuser can ..." says.
    """

    if not holds_admin_superuser_profile(target_profile_ids):
        return True
    if actor_is_platform_owner:
        return True
    return holds_admin_superuser_profile(actor_profile_ids)


# --------------------------------------------------------------------------
# Seeded profiles.
#
# The guide guarantees exactly two shipped profiles: Admin Superuser and
# Project Superuser. Everything below them is a CUBI starter set, editable from
# the dialog like an administrator-created profile, and named after the
# project-organisation roles the platform owner asked for. Each grant list is
# written against the catalogue keys and is intentionally narrower than the
# superuser pair.
# --------------------------------------------------------------------------
_SEED_GLOBAL: tuple[tuple[str, str, bool, tuple[str, ...]], ...] = (
    (
        "sp-portfolio-manager",
        "Portfolio Manager",
        False,
        (
            "global.add_edit_delete_global_portfolios",
            "global.add_edit_delete_funding_sources",
            "global.add_edit_delete_cost_accounts",
            "global.view_resource_role_costs",
            "global.add_edit_delete_global_reports",
            "global.administer_global_external_applications",
        ),
    ),
    (
        "sp-resource-manager",
        "Resource Manager",
        False,
        (
            "global.add_resources",
            "global.edit_resources",
            "global.add_edit_delete_roles",
            "global.add_edit_delete_resource_calendars",
            "global.add_edit_delete_resource_curves",
            "global.view_resource_role_proficiency",
            "global.edit_resource_codes",
            "global.edit_role_codes",
        ),
    ),
    (
        "sp-project-manager",
        "Project Manager",
        False,
        (
            "global.add_edit_delete_global_calendars",
            "global.edit_global_activity_codes",
            "global.add_edit_delete_user_defined_fields",
            "global.add_edit_delete_global_project_wbs_layouts",
            "global.add_edit_delete_global_layouts_filters",
        ),
    ),
    ("sp-global-read-only", "Read Only", True, ()),
)

_SEED_PROJECT: tuple[tuple[str, str, bool, tuple[str, ...]], ...] = (
    (
        "sp-project-manager-project",
        "Project Manager",
        False,
        (
            "project.add_edit_activities_except_relationships",
            "project.add_edit_delete_activity_relationships",
            "project.delete_activities",
            "project.edit_activity_id",
            "project.add_edit_delete_wbs_except_costs",
            "project.add_edit_delete_project_baselines",
            "project.maintain_project_baselines",
            "project.run_baseline_update",
            "project.schedule_projects",
            "project.apply_actuals",
            "project.store_period_performance",
            "project.edit_period_performance",
            "project.add_edit_delete_project_calendars",
            "project.add_edit_delete_documents",
            "project.add_edit_delete_template_documents",
            "project.add_edit_delete_issues",
            "project.add_edit_delete_risks",
            "project.add_edit_delete_expenses",
            "project.view_project_costs",
            "project.edit_project_details_except_costs",
            "project.add_edit_delete_project_level_layouts",
            "project.monitor_project_thresholds",
            "project.approve_timesheets_as_project_manager",
            "project.level_resources",
        ),
    ),
    (
        "sp-team-member-project",
        "Team Member",
        False,
        (
            "project.add_edit_activities_except_relationships",
            "project.apply_actuals",
            "project.add_edit_delete_documents",
            "project.add_edit_delete_project_level_layouts",
        ),
    ),
    (
        "sp-resource-manager-project",
        "Resource Manager",
        False,
        (
            "project.level_resources",
            "project.add_edit_delete_project_calendars",
            "project.view_project_costs",
        ),
    ),
    ("sp-project-read-only", "Read Only", True, ("project.view_project_costs",)),
)

# A starter profile must not reference a key the catalogue does not have.
_SEED_GLOBAL = tuple(
    (
        profile_id,
        name,
        is_default,
        tuple(
            key
            for key in keys
            if key in PRIVILEGE_BY_KEY and PRIVILEGE_BY_KEY[key].scope == GLOBAL_SCOPE
        ),
    )
    for profile_id, name, is_default, keys in _SEED_GLOBAL
)
_SEED_PROJECT = tuple(
    (
        profile_id,
        name,
        is_default,
        tuple(
            key
            for key in keys
            if key in PRIVILEGE_BY_KEY and PRIVILEGE_BY_KEY[key].scope == PROJECT_SCOPE
        ),
    )
    for profile_id, name, is_default, keys in _SEED_PROJECT
)


def _superuser_profile(tenant_id: str, scope: str) -> SecurityProfile:
    profile_id = (
        SUPERUSER_GLOBAL_PROFILE_ID
        if scope == GLOBAL_SCOPE
        else SUPERUSER_PROJECT_PROFILE_ID
    )
    name = SUPERUSER_GLOBAL_NAME if scope == GLOBAL_SCOPE else SUPERUSER_PROJECT_NAME
    return SecurityProfile(
        profile_id=profile_id,
        tenant_id=tenant_id,
        scope=scope,
        name=name,
        privileges=frozenset(definition.key for definition in catalogue(scope)),
        is_builtin=True,
        is_default=False,
        revision=1,
    )


# --------------------------------------------------------------------------
# Persistence
# --------------------------------------------------------------------------
_SCHEMA = """
CREATE TABLE IF NOT EXISTS security_profiles (
    tenant_id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    name TEXT NOT NULL,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    is_default INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    PRIMARY KEY (tenant_id, profile_id),
    UNIQUE (tenant_id, scope, name)
);
CREATE TABLE IF NOT EXISTS security_profile_privileges (
    tenant_id TEXT NOT NULL,
    profile_id TEXT NOT NULL,
    privilege_key TEXT NOT NULL,
    PRIMARY KEY (tenant_id, profile_id, privilege_key),
    FOREIGN KEY (tenant_id, profile_id)
        REFERENCES security_profiles (tenant_id, profile_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS user_module_access (
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    module_key TEXT NOT NULL,
    granted INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id, module_key)
);
CREATE TABLE IF NOT EXISTS user_security_profiles (
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    project_id TEXT NOT NULL DEFAULT '',
    obs_id TEXT NOT NULL DEFAULT '',
    profile_id TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id, scope, project_id, obs_id)
    -- No foreign key: deleting a profile that is still assigned is refused by
    -- the service (PROFILE_IN_USE) instead of silently dropping access rows.
);
CREATE INDEX IF NOT EXISTS user_security_profiles_obs
    ON user_security_profiles (tenant_id, user_id, scope, obs_id);
CREATE INDEX IF NOT EXISTS security_profiles_scope
    ON security_profiles (tenant_id, scope, name);
CREATE INDEX IF NOT EXISTS user_security_profiles_profile
    ON user_security_profiles (profile_id);
"""


class SecurityProfileStore:
    """Shared SQLite/PostgreSQL store for profiles, grants and assignments.

    The SQL is written once with ``?`` placeholders and rewritten for
    PostgreSQL, because every statement here is plain DDL/DML that both engines
    accept. Unlike the project administration stores this one is tenant-scoped:
    a security profile is application-wide data (G57530-01 p. 58), not a fact
    about one project.
    """

    def __init__(self, connection: Any, *, dialect: str = "sqlite") -> None:
        if dialect not in ("sqlite", "postgres"):
            raise ValueError(f"UNSUPPORTED_DIALECT:{dialect}")
        self.connection = connection
        self.dialect = dialect

    # -- helpers ---------------------------------------------------------
    def _sql(self, statement: str) -> str:
        if self.dialect == "sqlite":
            return statement
        return statement.replace("?", "%s").replace(
            "INTEGER NOT NULL DEFAULT 0", "SMALLINT NOT NULL DEFAULT 0"
        ).replace(
            "INTEGER NOT NULL DEFAULT 1", "SMALLINT NOT NULL DEFAULT 1"
        )

    def _execute(self, statement: str, params: Sequence[Any] = ()) -> Any:
        return self.connection.execute(self._sql(statement), tuple(params))

    def _fetchone(self, statement: str, params: Sequence[Any] = ()) -> Any:
        return self._execute(statement, params).fetchone()

    def _fetchall(self, statement: str, params: Sequence[Any] = ()) -> list[Any]:
        return self._execute(statement, params).fetchall()

    def commit(self) -> None:
        if self.dialect == "sqlite":
            self.connection.commit()

    def rollback(self) -> None:
        if self.dialect == "sqlite":
            self.connection.rollback()

    # -- lifecycle -------------------------------------------------------
    def initialize(self, tenant_id: str = "") -> None:
        """Create the tables, then seed the shipped and starter profiles.

        Production callers pass no tenant here and rely on :meth:`ensure_tenant`,
        because a security profile is application-wide data owned per tenant
        (G57530-01 p. 58) and the deployed database serves many of them.
        """
        self._upgrade_assignment_key()
        if self.dialect == "sqlite":
            self.connection.execute("PRAGMA foreign_keys = ON")
            self.connection.executescript(self._sql(_SCHEMA))
        else:
            for statement in filter(None, (part.strip() for part in _SCHEMA.split(";"))):
                self._execute(statement)
        if tenant_id:
            self.ensure_tenant(tenant_id)
        self.commit()

    def _upgrade_assignment_key(self) -> None:
        """Give a deployed assignment table the OBS element the Help keys it on.

        "When you assign a project profile to a user, you also associate the
        project profile with an OBS element/responsible manager" (G57530-01 §8
        p. 60 - the EPPM sentence above it says the same for a P6 EPPM database),
        and the procedure repeats it: "Double-click the OBS element/responsible
        manager whose project information you want to allow the user to access,
        then click Close. Double-click the Security Profile field, then select a
        profile" (p. 77, step 4-5). One user therefore holds one project profile
        **per OBS element**, which the shipped key
        ``(tenant_id, user_id, scope, project_id)`` cannot store: every OBS row
        shares the empty ``project_id`` and the second assignment would overwrite
        the first. Fresh databases get the five-column key from ``_SCHEMA``; this
        repairs the ones that predate it, and is idempotent.

        :meth:`initialize` runs it *before* the schema, because ``_SCHEMA``
        also creates the OBS index: against a table that still has four columns
        that ``CREATE INDEX`` would fail on the missing column instead of
        widening it first.
        """

        if self.dialect == "sqlite":
            columns = self.connection.execute(
                "PRAGMA table_info(user_security_profiles)"
            ).fetchall()
            if not columns:
                return
            names = [str(column[1]) for column in columns]
            if "obs_id" not in names:
                self.connection.execute(
                    "ALTER TABLE user_security_profiles ADD COLUMN obs_id TEXT"
                    " NOT NULL DEFAULT ''"
                )
            if any(str(column[1]) == "obs_id" and int(column[5] or 0) for column in columns):
                return
            # SQLite cannot widen a primary key, so the rows move through a
            # rebuild. The new key is a superset of the old one, so no stored
            # row can collide on the copy, and the swap runs in one transaction:
            # a failure part-way leaves the original table in place.
            statements = [
                """
                CREATE TABLE user_security_profiles_v26_obs (
                    tenant_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    project_id TEXT NOT NULL DEFAULT '',
                    obs_id TEXT NOT NULL DEFAULT '',
                    profile_id TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, user_id, scope, project_id, obs_id)
                )
                """,
                """
                INSERT INTO user_security_profiles_v26_obs (tenant_id, user_id, scope,
                    project_id, obs_id, profile_id, updated_at, updated_by)
                    SELECT tenant_id, user_id, scope, project_id, obs_id, profile_id,
                        updated_at, updated_by FROM user_security_profiles
                """,
                "DROP TABLE user_security_profiles",
                "ALTER TABLE user_security_profiles_v26_obs RENAME TO user_security_profiles",
                """
                CREATE INDEX IF NOT EXISTS user_security_profiles_obs
                    ON user_security_profiles (tenant_id, user_id, scope, obs_id)
                """,
            ]
            self.connection.execute("BEGIN IMMEDIATE")
            try:
                for statement in statements:
                    self.connection.execute(statement)
            except Exception:
                self.connection.rollback()
                raise
            self.connection.commit()
            return
        present = self._fetchone(
            "SELECT to_regclass('user_security_profiles') IS NOT NULL"
        )
        if not (present and bool(present[0])):
            return
        self._execute(
            "ALTER TABLE user_security_profiles ADD COLUMN IF NOT EXISTS obs_id"
            " TEXT NOT NULL DEFAULT ''"
        )
        keyed = self._fetchone(
            "SELECT COUNT(*) FROM pg_constraint c"
            " JOIN pg_attribute a ON a.attrelid = c.conrelid"
            " AND a.attnum = ANY (c.conkey)"
            " WHERE c.conrelid = 'user_security_profiles'::regclass"
            " AND c.contype = 'p' AND a.attname = 'obs_id'"
        )
        if keyed and int(keyed[0] or 0):
            return
        row = self._fetchone(
            "SELECT conname FROM pg_constraint"
            " WHERE conrelid = 'user_security_profiles'::regclass"
            " AND contype = 'p'"
        )
        if row:
            self._execute(
                f"ALTER TABLE user_security_profiles DROP CONSTRAINT {row[0]}"
            )
        self._execute(
            "ALTER TABLE user_security_profiles ADD PRIMARY KEY"
            " (tenant_id, user_id, scope, project_id, obs_id)"
        )

    def ensure_tenant(self, tenant_id: str) -> bool:
        """Seed one tenant's catalogue once. Returns True when it seeded."""
        if not tenant_id:
            return False
        row = self._fetchone(
            "SELECT profile_id FROM security_profiles WHERE tenant_id = ? AND profile_id = ?",
            (tenant_id, SUPERUSER_GLOBAL_PROFILE_ID),
        )
        if row is not None:
            return False
        self._seed(tenant_id)
        self.commit()
        return True

    def _seed(self, tenant_id: str) -> None:
        stamp = _now_iso(None)
        rows: list[tuple[str, str, str, bool, tuple[str, ...]]] = [
            # (scope, profile_id, name, is_default, granted keys)
            (GLOBAL_SCOPE, SUPERUSER_GLOBAL_PROFILE_ID, SUPERUSER_GLOBAL_NAME, False, ()),
            (PROJECT_SCOPE, SUPERUSER_PROJECT_PROFILE_ID, SUPERUSER_PROJECT_NAME, False, ()),
            *(
                (GLOBAL_SCOPE, profile_id, name, is_default, keys)
                for profile_id, name, is_default, keys in _SEED_GLOBAL
            ),
            *(
                (PROJECT_SCOPE, profile_id, name, is_default, keys)
                for profile_id, name, is_default, keys in _SEED_PROJECT
            ),
        ]
        for scope, profile_id, name, is_default, keys in rows:
            existing = self._fetchone(
                "SELECT profile_id FROM security_profiles WHERE tenant_id = ? "
                "AND profile_id = ?",
                (tenant_id, profile_id),
            )
            if existing is not None:
                continue
            self._execute(
                "INSERT INTO security_profiles (profile_id, tenant_id, scope, name, "
                "is_builtin, is_default, revision, created_at, updated_at, updated_by) "
                "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)",
                (
                    profile_id,
                    tenant_id,
                    scope,
                    name,
                    1 if profile_id in BUILTIN_PROFILE_IDS else 0,
                    1 if is_default else 0,
                    stamp,
                    stamp,
                    "system",
                ),
            )
            for key in expand(scope, keys):
                self._execute(
                    "INSERT INTO security_profile_privileges (tenant_id, profile_id, "
                    "privilege_key) VALUES (?, ?, ?)",
                    (tenant_id, profile_id, key),
                )
            if profile_id in BUILTIN_PROFILE_IDS:
                for definition in catalogue(scope):
                    self._execute(
                        "INSERT INTO security_profile_privileges (tenant_id, profile_id, "
                        "privilege_key) VALUES (?, ?, ?)",
                        (tenant_id, profile_id, definition.key),
                    )

    # -- reads -----------------------------------------------------------
    def list_profiles(self, tenant_id: str, scope: str) -> list[SecurityProfile]:
        rows = self._fetchall(
            "SELECT profile_id, scope, name, is_builtin, is_default, revision, "
            "created_at, updated_at, updated_by FROM security_profiles "
            "WHERE tenant_id = ? AND scope = ? ORDER BY is_builtin DESC, name",
            (tenant_id, scope),
        )
        profiles: list[SecurityProfile] = []
        for row in rows:
            grants = {
                granted[0]
                for granted in self._fetchall(
                    "SELECT privilege_key FROM security_profile_privileges "
                    "WHERE tenant_id = ? AND profile_id = ?",
                    (tenant_id, row[0]),
                )
            }
            assigned = int(
                self._fetchone(
                    "SELECT COUNT(*) FROM user_security_profiles WHERE tenant_id = ? "
                    "AND profile_id = ?",
                    (tenant_id, row[0]),
                )[0]
                or 0
            )
            profiles.append(
                SecurityProfile(
                    profile_id=str(row[0]),
                    tenant_id=tenant_id,
                    scope=str(row[1]),
                    name=str(row[2]),
                    privileges=frozenset(grants),
                    is_builtin=bool(row[3]),
                    is_default=bool(row[4]),
                    revision=int(row[5]),
                    created_at=str(row[6] or ""),
                    updated_at=str(row[7] or ""),
                    updated_by=str(row[8] or ""),
                    assigned_users=assigned,
                )
            )
        return profiles

    def get_profile(self, tenant_id: str, profile_id: str) -> SecurityProfile | None:
        row = self._fetchone(
            "SELECT scope, name, is_builtin, is_default, revision, created_at, "
            "updated_at, updated_by FROM security_profiles WHERE tenant_id = ? "
            "AND profile_id = ?",
            (tenant_id, profile_id),
        )
        if row is None:
            return None
        grants = {
            granted[0]
            for granted in self._fetchall(
                "SELECT privilege_key FROM security_profile_privileges "
                "WHERE tenant_id = ? AND profile_id = ?",
                (tenant_id, profile_id),
            )
        }
        assigned = int(
            self._fetchone(
                "SELECT COUNT(*) FROM user_security_profiles WHERE tenant_id = ? "
                "AND profile_id = ?",
                (tenant_id, profile_id),
            )[0]
            or 0
        )
        return SecurityProfile(
            profile_id=profile_id,
            tenant_id=tenant_id,
            scope=str(row[0]),
            name=str(row[1]),
            privileges=frozenset(grants),
            is_builtin=bool(row[2]),
            is_default=bool(row[3]),
            revision=int(row[4]),
            created_at=str(row[5] or ""),
            updated_at=str(row[6] or ""),
            updated_by=str(row[7] or ""),
            assigned_users=assigned,
        )

    def assignments(self, tenant_id: str, user_id: str) -> list[tuple[str, str, str]]:
        """(scope, project_id, profile_id) rows recorded for one user.

        Only the rows the surface held before the OBS key existed: an
        OBS-element assignment carries an empty ``project_id``, so it belongs to
        :meth:`obs_assignments` and must not answer a per-project lookup.
        """
        return [
            (str(row[0]), str(row[1] or ""), str(row[2]))
            for row in self._fetchall(
                "SELECT scope, project_id, profile_id FROM user_security_profiles "
                "WHERE tenant_id = ? AND user_id = ? AND obs_id = ''",
                (tenant_id, user_id),
            )
        ]

    def obs_assignments(self, tenant_id: str, user_id: str) -> list[tuple[str, str]]:
        """(obs_id, profile_id) rows of the Project Access tab (p. 60, p. 77)."""
        return [
            (str(row[0]), str(row[1]))
            for row in self._fetchall(
                "SELECT obs_id, profile_id FROM user_security_profiles "
                "WHERE tenant_id = ? AND user_id = ? AND scope = ? AND obs_id <> ''"
                " ORDER BY obs_id",
                (tenant_id, user_id, PROJECT_SCOPE),
            )
        ]

    def obs_profile(self, tenant_id: str, user_id: str, obs_id: str) -> str | None:
        row = self._fetchone(
            "SELECT profile_id FROM user_security_profiles WHERE tenant_id = ? "
            "AND user_id = ? AND scope = ? AND obs_id = ?",
            (tenant_id, user_id, PROJECT_SCOPE, obs_id),
        )
        return str(row[0]) if row else None

    def _optional_rows(self, statement: str, params: Sequence[Any] = ()) -> list[Any]:
        """Read a table this store does not own, and treat its absence as empty.

        ``p6_obs_node`` and the project table belong to the lifecycle stores; a
        database created before them - or a unit fixture that only initializes
        profiles - must still answer for the rows this table holds rather than
        raise inside a security decision.
        """

        try:
            return self._fetchall(statement, params)
        except Exception:  # pragma: no cover - engine-specific missing table
            self.rollback()
            return []

    def obs_table_present(self) -> bool:
        """Whether this database has an OBS structure to select an element from.

        Admin > Users can only offer the Project Access tab's element list when one
        exists (G57530-01 p. 77, step 4). A database whose OBS tables were never
        created still stores the assignment the caller asked for instead of
        answering every attempt with a missing-element refusal it cannot prove.
        """

        if self.dialect == "sqlite":
            return bool(
                self._fetchall(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table'"
                    " AND name = 'p6_obs_node'"
                )
            )
        return bool(
            self._fetchall("SELECT to_regclass('p6_obs_node') IS NOT NULL")
        )

    def obs_element_exists(self, tenant_id: str, obs_id: str) -> bool:
        return bool(
            self._optional_rows(
                "SELECT 1 FROM p6_obs_node WHERE tenant_id = ? AND obs_id = ?",
                (tenant_id, obs_id),
            )
        )

    def obs_element(self, tenant_id: str, obs_id: str) -> dict[str, str]:
        """The element's own name and manager, which is what the tab lists."""
        rows = self._optional_rows(
            "SELECT name, manager_user_id, code FROM p6_obs_node"
            " WHERE tenant_id = ? AND obs_id = ?",
            (tenant_id, obs_id),
        )
        if not rows:
            return {"obs_id": obs_id, "name": "", "manager_user_id": "", "code": ""}
        row = rows[0]
        return {
            "obs_id": obs_id,
            "name": str(row[0] or ""),
            "manager_user_id": str(row[1] or ""),
            "code": str(row[2] or ""),
        }

    def _project_table(self) -> str:
        return "preview_project" if self.dialect == "sqlite" else "project_lifecycle_projects"

    def obs_id_for_project(self, tenant_id: str, project_id: str) -> str:
        """The OBS element a project belongs to (p. 60: the element governs it)."""
        rows = self._optional_rows(
            f"SELECT obs_id FROM {self._project_table()} WHERE tenant_id = ?"
            " AND project_id = ?",
            (tenant_id, project_id),
        )
        if not rows:
            return ""
        return str(rows[0][0] or "")

    def projects_at_obs(self, tenant_id: str, obs_id: str) -> list[str]:
        """The projects whose element is exactly the one the assignment names.

        Two sentences fix the width of this set. "The user's access privileges, as
        defined in the project profile, will then apply only to those elements of
        the EPS that are **assigned to** the OBS element/responsible manager you
        selected" (G57530-01 §8 p. 60), and "If a user's project profile assignment
        **includes** a WBS element's responsible OBS, then the user can access all
        activities and issues related to that WBS element" (G57535-02 p. 487). Both
        speak of the element that carries the assignment, so a child element's
        project is not governed by its ancestor's row; the page's "based on the OBS
        hierarchy" describes how the assignments are organised and selected (p. 77,
        step 4 lists the elements), and no page states a downward grant. The
        narrower reading is the one the documents support.
        """

        return [
            str(row[0])
            for row in self._optional_rows(
                f"SELECT project_id FROM {self._project_table()} WHERE tenant_id = ?"
                " AND obs_id = ? ORDER BY project_id",
                (tenant_id, obs_id),
            )
        ]

    def project_records(self, tenant_id: str) -> list[tuple[str, str, str]]:
        """(project_id, name, obs_id) for the projects this tenant has.

        The Project Access tab prints project rows, not bare ids (p. 75, step 4), so
        the name travels with the id. The read is tolerant of a database with no
        project table, exactly like :meth:`projects_at_obs`.
        """

        return [
            (str(row[0]), str(row[1] or ""), str(row[2] or ""))
            for row in self._optional_rows(
                f"SELECT project_id, name, obs_id FROM {self._project_table()}"
                " WHERE tenant_id = ? ORDER BY project_id",
                (tenant_id,),
            )
        ]

    def obs_elements(self, tenant_id: str) -> list[tuple[str, str]]:
        """(obs_id, name) of every element - the list p. 77 step 4 opens.

        "Click Assign. Double-click the OBS element to which you want to grant
        access, then click Close": the dialog the guide describes is a pick from the
        element structure, so the structure is what this returns.
        """

        return [
            (str(row[0]), str(row[1] or ""))
            for row in self._optional_rows(
                "SELECT obs_id, name FROM p6_obs_node WHERE tenant_id = ?"
                " ORDER BY obs_id",
                (tenant_id,),
            )
        ]

    def account_names(self, tenant_id: str, user_ids: Sequence[str]) -> dict[str, str]:
        """Personal names for accounts this store does not own (p. 75's manager label).

        ``identity_users`` belongs to the session store; a database without it, or a
        manager id that was never an account, simply returns no name, and the caller
        keeps the id it is keyed on.
        """

        wanted = [str(user_id) for user_id in user_ids if str(user_id)]
        if not wanted:
            return {}
        marks = ", ".join("?" for _ in wanted)
        return {
            str(row[0]): str(row[1] or "")
            for row in self._optional_rows(
                "SELECT user_id, display_name FROM identity_users WHERE tenant_id = ?"
                f" AND user_id IN ({marks})",
                (tenant_id, *wanted),
            )
        }

    def module_access(self, tenant_id: str, user_id: str) -> dict[str, bool]:
        return {
            str(row[0]): bool(row[1])
            for row in self._fetchall(
                "SELECT module_key, granted FROM user_module_access "
                "WHERE tenant_id = ? AND user_id = ?",
                (tenant_id, user_id),
            )
        }

    # -- writes ----------------------------------------------------------
    def insert_profile(self, profile: SecurityProfile) -> None:
        self._execute(
            "INSERT INTO security_profiles (profile_id, tenant_id, scope, name, "
            "is_builtin, is_default, revision, created_at, updated_at, updated_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                profile.profile_id,
                profile.tenant_id,
                profile.scope,
                profile.name,
                1 if profile.is_builtin else 0,
                1 if profile.is_default else 0,
                profile.revision,
                profile.created_at or _now_iso(None),
                profile.updated_at or _now_iso(None),
                profile.updated_by,
            ),
        )
        self.replace_grants(profile.tenant_id, profile.profile_id, profile.privileges)

    def replace_grants(self, tenant_id: str, profile_id: str, privileges: Iterable[str]) -> None:
        self._execute(
            "DELETE FROM security_profile_privileges WHERE tenant_id = ? "
            "AND profile_id = ?",
            (tenant_id, profile_id),
        )
        for key in sorted(privileges):
            self._execute(
                "INSERT INTO security_profile_privileges (tenant_id, profile_id, "
                "privilege_key) VALUES (?, ?, ?)",
                (tenant_id, profile_id, key),
            )

    def update_profile(self, profile: SecurityProfile, *, expected_revision: int) -> None:
        result = self._execute(
            "UPDATE security_profiles SET name = ?, is_default = ?, revision = ?, "
            "updated_at = ?, updated_by = ? WHERE profile_id = ? AND tenant_id = ? "
            "AND revision = ?",
            (
                profile.name,
                1 if profile.is_default else 0,
                expected_revision + 1,
                profile.updated_at,
                profile.updated_by,
                profile.profile_id,
                profile.tenant_id,
                expected_revision,
            ),
        )
        rowcount = getattr(result, "rowcount", None)
        if rowcount is not None and int(rowcount) == 0:
            raise SecurityProfileError(
                REVISION_CONFLICT, {"expected_revision": expected_revision}
            )

    def set_default(self, tenant_id: str, scope: str, profile_id: str) -> None:
        self._execute(
            "UPDATE security_profiles SET is_default = 0 WHERE tenant_id = ? "
            "AND scope = ?",
            (tenant_id, scope),
        )
        self._execute(
            "UPDATE security_profiles SET is_default = 1 WHERE tenant_id = ? "
            "AND profile_id = ?",
            (tenant_id, profile_id),
        )

    def delete_profile(self, tenant_id: str, profile_id: str) -> None:
        self._execute(
            "DELETE FROM security_profile_privileges WHERE tenant_id = ? "
            "AND profile_id = ?",
            (tenant_id, profile_id),
        )
        self._execute(
            "DELETE FROM security_profiles WHERE tenant_id = ? AND profile_id = ?",
            (tenant_id, profile_id),
        )
    def assign_profile(
        self,
        *,
        tenant_id: str,
        user_id: str,
        scope: str,
        project_id: str,
        profile_id: str,
        actor_id: str,
        when: str,
        obs_id: str = "",
    ) -> None:
        self._execute(
            "DELETE FROM user_security_profiles WHERE tenant_id = ? AND user_id = ? "
            "AND scope = ? AND project_id = ? AND obs_id = ?",
            (tenant_id, user_id, scope, project_id, obs_id),
        )
        self._execute(
            "INSERT INTO user_security_profiles (tenant_id, user_id, scope, project_id, "
            "obs_id, profile_id, updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tenant_id, user_id, scope, project_id, obs_id, profile_id, when, actor_id),
        )

    def unassign_profile(
        self,
        *,
        tenant_id: str,
        user_id: str,
        scope: str,
        project_id: str,
        obs_id: str = "",
    ) -> None:
        self._execute(
            "DELETE FROM user_security_profiles WHERE tenant_id = ? AND user_id = ? "
            "AND scope = ? AND project_id = ? AND obs_id = ?",
            (tenant_id, user_id, scope, project_id, obs_id),
        )

    def set_module_access(
        self,
        *,
        tenant_id: str,
        user_id: str,
        module_key: str,
        granted: bool,
        actor_id: str,
        when: str,
    ) -> None:
        self._execute(
            "DELETE FROM user_module_access WHERE tenant_id = ? AND user_id = ? "
            "AND module_key = ?",
            (tenant_id, user_id, module_key),
        )
        self._execute(
            "INSERT INTO user_module_access (tenant_id, user_id, module_key, granted, "
            "updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?)",
            (tenant_id, user_id, module_key, 1 if granted else 0, when, actor_id),
        )

    def profile_users(self, tenant_id: str, profile_id: str) -> list[str]:
        return [
            str(row[0])
            for row in self._fetchall(
                "SELECT user_id FROM user_security_profiles WHERE tenant_id = ? "
                "AND profile_id = ?",
                (tenant_id, profile_id),
            )
        ]


# --------------------------------------------------------------------------
# Service
# --------------------------------------------------------------------------
@dataclass
class SecurityProfileService:
    """Profile and module-access rules, with the owner invariants applied."""

    store: SecurityProfileStore

    # -- catalogue -------------------------------------------------------
    def ensure_tenant(self, tenant_id: str) -> bool:
        """Seed the shipped and starter profiles for a tenant on first use.

        A migration cannot know which tenants exist, so a deployed database seeds
        a tenant the first time its administration surface is opened. Seeding is
        idempotent and never overwrites an edited profile.
        """

        return self.store.ensure_tenant(tenant_id)

    def profiles(self, tenant_id: str, scope: str) -> dict[str, Any]:
        if scope not in (GLOBAL_SCOPE, PROJECT_SCOPE):
            raise SecurityProfileError(INVALID_SCOPE, {"scope": scope})
        return {
            "contract_version": CONTRACT_VERSION,
            "scope": scope,
            "profiles": [profile.as_dict() for profile in self.store.list_profiles(tenant_id, scope)],
            "privileges": [definition.as_dict() for definition in catalogue(scope)],
        }

    def profile(self, tenant_id: str, profile_id: str) -> SecurityProfile:
        """Fetch one profile inside the caller's tenant.

        A cross-tenant identifier answers PROFILE_NOT_FOUND rather than leaking
        that the row exists somewhere else.
        """
        profile = self.store.get_profile(tenant_id, profile_id)
        if profile is None:
            raise SecurityProfileError(PROFILE_NOT_FOUND, {"profile_id": profile_id})
        return profile

    # -- validation ------------------------------------------------------
    def _validated_grants(
        self, scope: str, requested: Iterable[str]
    ) -> frozenset[str]:
        keys = [key for key in requested if key is not None]
        rejected = rejected_privileges(scope, keys)
        if rejected:
            raise SecurityProfileError(
                PRIVILEGE_NOT_IN_CATALOGUE, {"privileges": list(rejected), "scope": scope}
            )
        granted = expand(scope, keys)
        missing = missing_prerequisites(scope, granted)
        if missing:
            raise SecurityProfileError(
                PRIVILEGE_PREREQUISITE_MISSING,
                {
                    "privileges": [
                        {"privilege": key, "requires": list(deps)}
                        for key, deps in sorted(missing.items())
                    ]
                },
            )
        return granted

    # -- create ----------------------------------------------------------
    def create_profile(
        self,
        actor: Actor,
        *,
        scope: str,
        name: str,
        privileges: Iterable[str] = (),
        is_default: bool = False,
    ) -> dict[str, Any]:
        if scope not in (GLOBAL_SCOPE, PROJECT_SCOPE):
            raise SecurityProfileError(PROFILE_SCOPE_MISMATCH, {"scope": scope})
        clean = (name or "").strip()
        if not clean or len(clean) > 100:
            raise SecurityProfileError(PROFILE_NAME_REQUIRED, {"name": clean})
        granted = self._validated_grants(scope, privileges)
        existing = self.store.list_profiles(actor.tenant_id, scope)
        if any(profile.name.casefold() == clean.casefold() for profile in existing):
            raise SecurityProfileError(PROFILE_NAME_DUPLICATE, {"name": clean})
        stamp = _now_iso(None)
        profile = SecurityProfile(
            profile_id=f"sp-{secrets.token_hex(6)}",
            tenant_id=actor.tenant_id,
            scope=scope,
            name=clean,
            privileges=granted,
            is_builtin=False,
            # A first profile of a scope becomes its default; the dialog can
            # move the flag afterwards.
            is_default=bool(is_default) or not any(not p.is_builtin for p in existing),
            revision=1,
            created_at=stamp,
            updated_at=stamp,
            updated_by=actor.user_id,
        )
        self.store.insert_profile(profile)
        if profile.is_default:
            self.store.set_default(actor.tenant_id, scope, profile.profile_id)
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "profile": self.profile(actor.tenant_id, profile.profile_id).as_dict(),
        }

    # -- update ----------------------------------------------------------
    def update_profile(
        self,
        actor: Actor,
        profile_id: str,
        *,
        expected_revision: int,
        name: str | None = None,
        privileges: Sequence[str] | None = None,
        is_default: bool | None = None,
    ) -> dict[str, Any]:
        profile = self.profile(actor.tenant_id, profile_id)
        if profile.is_builtin:
            # p. 61: "You cannot edit the Admin Superuser security profile."
            # The superuser pair also cannot be un-defaulted or removed, so no
            # field of it is writable from this surface at all.
            raise SecurityProfileError(
                PROFILE_IS_BUILTIN,
                {"profile_id": profile_id, "name": profile.name},
            )
        fields: dict[str, Any] = {}
        if name is not None:
            clean = name.strip()
            if not clean or len(clean) > 100:
                raise SecurityProfileError(PROFILE_NAME_REQUIRED, {"name": clean})
            clash = any(
                other.name.casefold() == clean.casefold()
                and other.profile_id != profile_id
                for other in self.store.list_profiles(profile.tenant_id, profile.scope)
            )
            if clash:
                raise SecurityProfileError(PROFILE_NAME_DUPLICATE, {"name": clean})
            fields["name"] = clean
        next_grants: frozenset[str] | None = None
        if privileges is not None:
            next_grants = self._validated_grants(profile.scope, privileges)
            fields["privileges"] = next_grants
        if is_default is not None:
            fields["is_default"] = bool(is_default)
        if not fields:
            raise SecurityProfileError(NO_UPDATES)
        updated = replace(
            profile,
            name=str(fields.get("name", profile.name)),
            privileges=next_grants if next_grants is not None else profile.privileges,
            is_default=bool(fields.get("is_default", profile.is_default)),
            updated_at=_now_iso(None),
            updated_by=actor.user_id,
        )
        self.store.update_profile(updated, expected_revision=expected_revision)
        if next_grants is not None:
            self.store.replace_grants(profile.tenant_id, profile_id, next_grants)
        if fields.get("is_default"):
            self.store.set_default(profile.tenant_id, profile.scope, profile_id)
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "profile": self.profile(profile.tenant_id, profile_id).as_dict(),
        }

    # -- delete ----------------------------------------------------------
    def delete_profile(self, actor: Actor, profile_id: str) -> dict[str, Any]:
        profile = self.profile(actor.tenant_id, profile_id)
        if profile.is_builtin:
            raise SecurityProfileError(
                PROFILE_IS_BUILTIN,
                {"profile_id": profile_id, "name": profile.name},
            )
        if profile.is_default:
            raise SecurityProfileError(
                PROFILE_IS_DEFAULT, {"profile_id": profile_id, "name": profile.name}
            )
        if profile.assigned_users:
            raise SecurityProfileError(
                PROFILE_IN_USE,
                {
                    "profile_id": profile_id,
                    "name": profile.name,
                    "users": profile.assigned_users,
                },
            )
        self.store.delete_profile(profile.tenant_id, profile_id)
        self.store.commit()
        return {"contract_version": CONTRACT_VERSION, "deleted": profile_id}

    # -- application to a user ------------------------------------------
    def assign_global_profile(
        self, actor: Actor, target: TargetUser, profile_id: str
    ) -> dict[str, Any]:
        profile = self.profile(target.tenant_id, profile_id)
        if profile.scope != GLOBAL_SCOPE:
            raise SecurityProfileError(
                PROFILE_SCOPE_MISMATCH,
                {"profile_id": profile_id, "expected": GLOBAL_SCOPE, "actual": profile.scope},
            )
        # The owner-protection invariant is evaluated before anything else about
        # the request, so an attempt to reach the owner account reports that and
        # not a secondary rule the same request also broke.
        self._assert_target_writable(actor, target)
        self._assert_profile_assignable(actor, profile)
        self.store.assign_profile(
            tenant_id=target.tenant_id,
            user_id=target.user_id,
            scope=GLOBAL_SCOPE,
            project_id="",
            profile_id=profile_id,
            actor_id=actor.user_id,
            when=_now_iso(None),
        )
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": target.user_id,
            "scope": GLOBAL_SCOPE,
            "profile": profile.as_dict(),
            "effective_privileges": sorted(self.effective_privileges(target, GLOBAL_SCOPE, "")),
        }

    def assign_project_profile(
        self,
        actor: Actor,
        target: TargetUser,
        profile_id: str,
        *,
        project_id: str = "",
        obs_id: str = "",
    ) -> dict[str, Any]:
        """Give a user a project profile for one project or one OBS element.

        The Help's own key is the OBS element: "When you assign a project profile
        to a user, you also associate the project profile with an OBS
        element/responsible manager", and the privileges "will then apply only to
        those elements of the EPS that are assigned to the OBS element/responsible
        manager you selected" (G57530-01 §8 p. 60; the same on pp. 76-77 as the
        Project Access tab, and G57535-02 p. 487: "Project profiles are assigned to
        users based on the OBS hierarchy"). ``obs_id`` is that sentence; the
        ``project_id`` form is CUBI's narrower per-project grant, kept because rows
        assigned that way already decide access. Exactly one of the two is a row.
        """

        profile = self.profile(target.tenant_id, profile_id)
        if profile.scope != PROJECT_SCOPE:
            raise SecurityProfileError(
                PROFILE_SCOPE_MISMATCH,
                {"profile_id": profile_id, "expected": PROJECT_SCOPE, "actual": profile.scope},
            )
        clean_project = (project_id or "").strip()
        clean_obs = (obs_id or "").strip()
        if bool(clean_project) == bool(clean_obs):
            # Two keys name two rows, and neither names one.
            raise SecurityProfileError(
                PROFILE_SCOPE_MISMATCH,
                {"project_id": clean_project, "obs_id": clean_obs},
            )
        if clean_obs and self.store.obs_table_present():
            if not self.store.obs_element_exists(target.tenant_id, clean_obs):
                raise SecurityProfileError(
                    OBS_ELEMENT_NOT_FOUND,
                    {"obs_id": clean_obs, "tenant_id": target.tenant_id},
                )
        self._assert_target_writable(actor, target)
        self._assert_profile_assignable(actor, profile)
        self.store.assign_profile(
            tenant_id=target.tenant_id,
            user_id=target.user_id,
            scope=PROJECT_SCOPE,
            project_id=clean_project,
            profile_id=profile_id,
            actor_id=actor.user_id,
            when=_now_iso(None),
            obs_id=clean_obs,
        )
        self.store.commit()
        payload: dict[str, Any] = {
            "contract_version": CONTRACT_VERSION,
            "user_id": target.user_id,
            "scope": PROJECT_SCOPE,
            "project_id": clean_project,
            "profile": profile.as_dict(),
            "effective_privileges": sorted(
                self.effective_privileges(
                    target,
                    PROJECT_SCOPE,
                    clean_project,
                    obs_id=clean_obs or None,
                )
            ),
        }
        if clean_obs:
            payload["obs_id"] = clean_obs
            payload["obs_element"] = self.store.obs_element(target.tenant_id, clean_obs)
            payload["governs_projects"] = self.store.projects_at_obs(target.tenant_id, clean_obs)[:50]
        return payload

    def unassign_project_profile(
        self,
        actor: Actor,
        target: TargetUser,
        *,
        project_id: str = "",
        obs_id: str = "",
    ) -> dict[str, Any]:
        """Remove one Project Access row (p. 77: the tab lists them per element)."""

        self._assert_target_writable(actor, target)
        clean_project = (project_id or "").strip()
        clean_obs = (obs_id or "").strip()
        if bool(clean_project) == bool(clean_obs):
            raise SecurityProfileError(
                PROFILE_SCOPE_MISMATCH,
                {"project_id": clean_project, "obs_id": clean_obs},
            )
        self.store.unassign_profile(
            tenant_id=target.tenant_id,
            user_id=target.user_id,
            scope=PROJECT_SCOPE,
            project_id=clean_project,
            obs_id=clean_obs,
        )
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": target.user_id,
            "scope": PROJECT_SCOPE,
            "project_id": project_id,
            "unassigned": True,
        }

    def actor_is_admin_superuser(self, actor: Actor) -> bool:
        """The p. 60 subject, measured on the maintainer.

        Two ways in: the platform owner (invariant 1 - nothing stored in this
        area may restrict the owner) or an account whose assigned global profile
        is Admin Superuser. A user holding every individual privilege is not one,
        because the Help names the profile, not a privilege list.
        """

        if actor.is_platform_owner:
            return True
        return holds_admin_superuser_profile(
            self.assigned_profile_ids(
                TargetUser(actor.user_id, actor.tenant_id, actor.roles), GLOBAL_SCOPE
            )
        )

    def _assert_profile_assignable(self, actor: Actor, profile: SecurityProfile) -> None:
        """pp. 60/61/76/78: only an Admin Superuser may apply a superuser profile.

        The Admin Superuser half is G57530-01 p. 60 and p. 61 ("Only an Admin
        Superuser can apply the Admin Superuser profile to a user"). The Project
        Superuser half is the assign-procedure Tip on p. 78 and G57535-02 p. 497
        ("select Project Superuser as the user's profile. Only an Admin Superuser
        can apply the Project Superuser profile to a user"); G57530-01 p. 60 states
        the other half of the same pair - "Any user with the Add/Edit/Delete Users
        privilege can apply the Project Superuser profile to a user" - and G57535-02
        p. 488 shows why both sentences exist: the first belongs to a P6 Professional
        database, the second to a P6 EPPM database ("Only an Admin Superuser can
        apply the Admin Superuser or Project Superuser profile to a user"). CUBI's
        Administration area is the EPPM-shaped case, so the stricter sentence governs
        and the looser one is recorded rather than ignored (D-48).
        """

        if profile.profile_id in BUILTIN_PROFILE_IDS and not self.actor_is_admin_superuser(
            actor
        ):
            raise SecurityProfileError(
                SUPERUSER_PROFILE_REQUIRES_OWNER,
                {"profile_id": profile.profile_id, "name": profile.name},
            )

    def _assert_target_writable(self, actor: Actor, target: TargetUser) -> None:
        """Invariant 1: the platform owner is untouchable from this surface.

        No administrator — not even another account holding the owner role
        reached through this API — may add or subtract a profile or a module
        grant on an ``global_admin`` account. The owner's own security state is
        decided in Global Administration by the owner, and the effective view
        below ignores anything stored here for that account anyway.
        """
        if target.is_platform_owner:
            raise SecurityProfileError(
                GLOBAL_ADMIN_PROTECTED,
                {
                    "user_id": target.user_id,
                    "actor_user_id": actor.user_id,
                },
            )
        # The same page in the other direction: "Only an Admin Superuser can add,
        # edit, or delete Admin Superusers or change an Admin Superuser's password"
        # (G57530-01 §8 p. 60, G57535-02 p. 480). Every method below this helper is
        # one of those verbs: a profile assignment, a removal, or a module grant all
        # edit the target's row in the Users dialog.
        if not admin_superuser_maintenance_allowed(
            self.assigned_profile_ids(target, GLOBAL_SCOPE),
            self.assigned_profile_ids(
                TargetUser(actor.user_id, actor.tenant_id, actor.roles), GLOBAL_SCOPE
            ),
            actor_is_platform_owner=actor.is_platform_owner,
        ):
            raise SecurityProfileError(
                ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED,
                {
                    "user_id": target.user_id,
                    "actor_user_id": actor.user_id,
                    "profile_id": SUPERUSER_GLOBAL_PROFILE_ID,
                },
            )

    # -- module access ---------------------------------------------------
    def set_module_access(
        self,
        actor: Actor,
        target: TargetUser,
        *,
        module_key: str,
        granted: bool,
    ) -> dict[str, Any]:
        if module_key not in MODULE_KEYS:
            raise SecurityProfileError(MODULE_UNKNOWN, {"module_key": module_key})
        self._assert_target_writable(actor, target)
        self.store.set_module_access(
            tenant_id=target.tenant_id,
            user_id=target.user_id,
            module_key=module_key,
            granted=bool(granted),
            actor_id=actor.user_id,
            when=_now_iso(None),
        )
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": target.user_id,
            "module_access": dict(self.effective_module_access(target)),
        }

    # -- the applied view ------------------------------------------------
    def resolve_privileges(
        self, tenant_id: str, scope: str, profile_ids: Iterable[str]
    ) -> frozenset[str]:
        """Union of the catalogue-closed grants of the named profiles.

        A superuser profile short-circuits to the whole scope, so its answer
        cannot be weakened by a bad row (invariant 2).
        """
        collected: set[str] = set()
        for profile_id in profile_ids:
            profile = self.store.get_profile(tenant_id, profile_id)
            if profile is None or profile.scope != scope:
                continue
            if profile.profile_id in BUILTIN_PROFILE_IDS:
                return frozenset(definition.key for definition in catalogue(scope))
            collected |= set(expand(scope, profile.privileges))
        return frozenset(collected)

    def assigned_profile_ids(
        self,
        target: TargetUser,
        scope: str,
        project_id: str = "",
        *,
        obs_id: str | None = None,
    ) -> tuple[str, ...]:
        """The profiles that answer for this user on this project.

        A per-project row and an OBS-element row both count: "The user's access
        privileges, as defined in the project profile, will then apply only to
        those elements of the EPS that are assigned to the OBS
        element/responsible manager you selected" (G57530-01 §8 p. 60). The project's
        own element is read from the project row unless the caller names one, so an
        assignment follows a project that is later moved to another element.
        """

        rows = self.store.assignments(target.tenant_id, target.user_id)
        if scope != PROJECT_SCOPE:
            return tuple(row[2] for row in rows if row[0] == scope and row[1] == "")
        wanted = [
            row[2] for row in rows if row[0] == PROJECT_SCOPE and row[1] == project_id
        ]
        if project_id:
            element = (
                self.store.obs_id_for_project(target.tenant_id, project_id)
                if obs_id is None
                else (obs_id or "")
            )
        else:
            # No project named: only a caller that states an element gets an OBS
            # answer. A bare project lookup must keep meaning "no project
            # profile", which is rule 5 of :meth:`effective_privileges`.
            element = obs_id or ""
        if element:
            held = self.store.obs_profile(target.tenant_id, target.user_id, element)
            if held and held not in wanted:
                wanted.append(held)
        return tuple(wanted)

    def default_profile_id(self, tenant_id: str, scope: str) -> str | None:
        for profile in self.store.list_profiles(tenant_id, scope):
            if profile.is_default:
                return profile.profile_id
        return None

    def effective_privileges(
        self,
        target: TargetUser,
        scope: str,
        project_id: str = "",
        *,
        obs_id: str | None = None,
    ) -> frozenset[str]:
        """The privileges that actually apply to this user right now.

        Precedence, top wins:

        1. the platform owner holds every privilege of the scope, unconditionally
           (invariant 1 — nothing stored here can subtract it);
        2. an assigned **Admin Superuser** / **Project Superuser** profile holds
           every privilege of its scope (invariant 2, p. 67 and p. 73);
        3. otherwise the union of the assigned profiles, closed over ``implies``;
        4. with no global assignment at all, the scope's default profile, because
           "when you create new users, they are automatically assigned the
           default global profile" (p. 74);
        5. with no project assignment, **nothing** — "unless a user's global
           profile is Admin Superuser, a user cannot access a project without a
           project profile" (p. 68, p. 77). Rule 2 of the global profile is what
           lifts this.
        """
        if target.is_platform_owner:
            return frozenset(definition.key for definition in catalogue(scope))
        profile_ids = list(
            self.assigned_profile_ids(target, scope, project_id, obs_id=obs_id)
        )
        if scope == GLOBAL_SCOPE:
            if not profile_ids:
                default = self.default_profile_id(target.tenant_id, GLOBAL_SCOPE)
                if default:
                    profile_ids = [default]
        elif not profile_ids:
            if SUPERUSER_GLOBAL_PROFILE_ID in self.assigned_profile_ids(
                target, GLOBAL_SCOPE
            ):
                return frozenset(definition.key for definition in catalogue(scope))
            return frozenset()
        return self.resolve_privileges(target.tenant_id, scope, profile_ids)

    def can(
        self,
        target: TargetUser,
        privilege_key: str,
        project_id: str = "",
        *,
        obs_id: str | None = None,
    ) -> bool:
        """Whether the profile that governs this project carries the privilege.

        ``obs_id`` lets a caller that already knows the element skip the lookup;
        ``None`` reads it from the project row, which is what makes an OBS-keyed
        assignment follow the project's own element (p. 60).
        """

        definition = PRIVILEGE_BY_KEY.get(privilege_key)
        if definition is None:
            return False
        return privilege_key in self.effective_privileges(
            target,
            definition.scope,
            project_id if definition.scope == PROJECT_SCOPE else "",
            obs_id=obs_id,
        )

    def stored_module_access(self, target: TargetUser) -> Mapping[str, bool]:
        """The raw Module Access rows, so a gate can tell "cleared" from "never set".

        ``user_module_access`` only carries a row once the tab has been used for
        that account (Admin > Users > Module Access, G57530-01 p. 60; G57535-02
        p. 480). A missing row therefore means the surface never spoke about this
        account — which is what the legacy bridge of
        :func:`construction_pm.privilege_gates.evaluate_module_gate` needs — while
        a cleared checkbox is an explicit ``False`` row and means something.
        """

        return dict(self.store.module_access(target.tenant_id, target.user_id))

    def effective_module_access(self, target: TargetUser) -> Mapping[str, bool]:
        """Module access as enforced: the owner is never locked out (invariant 1)."""
        stored = dict(self.store.module_access(target.tenant_id, target.user_id))
        if target.is_platform_owner:
            return {key: True for key in MODULE_KEYS}
        return {key: bool(stored.get(key, False)) for key in MODULE_KEYS}

    def has_assigned_profiles(self, target: TargetUser) -> bool:
        """Whether the Administration window ever wrote a profile row for this account.

        All three row shapes count: a global row (p. 74, "when you create new
        users, they are automatically assigned the default global profile"), a
        per-project row, or an element row (p. 60). A gate needs this to tell
        "the matrix has spoken about this account" from "it has not", which is
        the same distinction :meth:`stored_module_access` draws for the Module
        Access tab.
        """

        if self.store.assignments(target.tenant_id, target.user_id):
            return True
        return bool(self.store.obs_assignments(target.tenant_id, target.user_id))

    def project_access_for(self, target: TargetUser, project_id: str) -> dict[str, Any]:
        """The project-access answer for one project, in the tab's own vocabulary.

        G57530-01 chapter 10 (p. 84) opens with the rule - "The EPS-level
        activity codes that a user has access to is based on their project
        access" - and its step 3 says where that access comes from: "Assign a
        project profile to the user. The project profile determines the
        privileges for all aspects of a project." The committed engineering
        help carries the identical paragraph at p. 503, and p. 523 makes it a
        read rule for the dictionary itself: "Activity Code: Lists EPS-level
        activity codes. The list includes the EPS levels the user has access to
        use." p. 78's Note bounds all of it: "unless a user's global profile is
        Admin Superuser, a user cannot access project information without a
        project profile."

        So the question a read asks has exactly the four answers the tab reports,
        and it is answered through :meth:`assigned_profile_ids` - the same call
        :meth:`can` makes - which is what keeps this window and the enforcement
        path from disagreeing: a per-project row, or an element row whose element
        is the one the project names (p. 60, with D-49's exact-element boundary),
        covers the project; nothing else does. The platform owner is exempt from
        every stored row (D-44), so no page is cited for that answer.
        """

        if target.is_platform_owner:
            return {
                "granted": True,
                "project_id": project_id,
                "mode": "all-projects",
                "reason": "platform-owner",
                "help_page": 0,
                "decision": "D-44",
                "profile_ids": [],
            }
        if holds_admin_superuser_profile(
            self.assigned_profile_ids(target, GLOBAL_SCOPE)
        ):
            return {
                "granted": True,
                "project_id": project_id,
                "mode": "all-projects",
                "reason": "admin-superuser",
                "help_page": 78,
                "decision": "",
                "profile_ids": [],
            }
        profile_ids = (
            self.assigned_profile_ids(target, PROJECT_SCOPE, project_id)
            if project_id
            else ()
        )
        if profile_ids:
            return {
                "granted": True,
                "project_id": project_id,
                "mode": "project-profiles",
                "reason": "assigned-rows",
                "help_page": 60,
                "decision": "",
                "profile_ids": list(profile_ids),
            }
        return {
            "granted": False,
            "project_id": project_id,
            "mode": "no-project-profile",
            "reason": "no-assigned-row",
            "help_page": 78,
            "decision": "",
            "profile_ids": [],
        }

    def project_access(self, target: TargetUser) -> dict[str, Any]:
        """The Project Access tab of the Users window, as the guide describes it.

        Two pages define the row set. p. 59, step 5: "On the Project Access tab,
        click Assign to assign the user to an OBS element (responsible manager),
        then select an existing project security profile." p. 75, step 4: "To remove
        the user's current access to project information associated with a specific
        responsible manager, select the manager, then click Remove. To grant the user
        access to project information associated with a specific responsible
        manager, click Assign. Double-click the OBS element to which you want to
        grant access, then click Close. To change the user's security profile for a
        project, double-click the security profile you want to change, then select a
        new project profile."

        So a row is ``(OBS element, project profile)``, labelled by that element's
        responsible manager, and its width is the projects that name the element
        (p. 60: the privileges "apply only to those elements of the EPS that are
        assigned to the OBS element/responsible manager you selected"; the exact-
        element boundary is D-49). p. 78's Note then bounds the whole tab: "A user is
        not required to have a profile for every OBS element. However, unless a
        user's global profile is Admin Superuser, a user cannot access project
        information without a project profile." That is why ``access`` states a mode
        and a reason instead of leaving a caller to infer both from the row count,
        and why an Admin Superuser is reported against every project (p. 61: the
        profile allows "complete access to all global information and all projects").
        The platform owner is exempt from any stored restriction (D-44).

        CUBI's narrower per-project grants are listed beside the element rows rather
        than merged into them: they are the same tab answer for a database where the
        assignment was made project by project, and :meth:`assigned_profile_ids`
        already unions the two key shapes.
        """

        element_rows = self.store.obs_assignments(target.tenant_id, target.user_id)
        held = {obs_id for obs_id, _profile in element_rows}
        projects = self.store.project_records(target.tenant_id)
        project_names = {project_id: name for project_id, name, _obs in projects}
        by_element: dict[str, list[dict[str, str]]] = {}
        for project_id, _name, obs_id in projects:
            by_element.setdefault(obs_id, []).append(
                {"project_id": project_id, "name": project_names[project_id]}
            )
        elements = {
            obs_id: self.store.obs_element(target.tenant_id, obs_id)
            for obs_id, _profile in element_rows
        }
        names = self.store.account_names(
            target.tenant_id,
            [element["manager_user_id"] for element in elements.values()],
        )
        has_elements = self.store.obs_table_present()
        rows: list[dict[str, Any]] = []
        for obs_id, profile_id in element_rows:
            element = elements[obs_id]
            manager_id = element["manager_user_id"]
            profile = self.store.get_profile(target.tenant_id, profile_id)
            rows.append(
                {
                    "obs_id": obs_id,
                    "element": element,
                    # A row outlives its element only in CUBI: the guide never says
                    # what the tab shows when the OBS element was deleted
                    # (pp. 59/75/77 are silent), so the row is reported as stored and
                    # flagged. It keeps the projects that name the id, because that is
                    # what :meth:`SecurityProfileStore.projects_at_obs` - and therefore
                    # :meth:`assigned_profile_ids` - actually grants; hiding them here
                    # would make the tab disagree with the gate.
                    "element_missing": bool(has_elements)
                    and not self.store.obs_element_exists(target.tenant_id, obs_id),
                    "responsible_manager": {
                        "user_id": manager_id,
                        "personal_name": names.get(manager_id, ""),
                    },
                    "profile": {
                        "profile_id": profile_id,
                        "name": profile.name if profile else "",
                        "is_builtin": bool(profile.is_builtin) if profile else False,
                        "is_project_superuser": profile_id == SUPERUSER_PROJECT_PROFILE_ID,
                    },
                    "governs_projects": list(by_element.get(obs_id, [])),
                    "page": 75,
                }
            )
        assignments = self.store.assignments(target.tenant_id, target.user_id)
        project_rows = [
            {
                "project_id": project_id,
                "name": project_names.get(project_id, ""),
                "profile_id": profile_id,
            }
            for scope, project_id, profile_id in assignments
            if scope == PROJECT_SCOPE and project_id
        ]
        governed = {
            item["project_id"]
            for row in rows
            for item in row["governs_projects"]
        } | {row["project_id"] for row in project_rows}
        all_projects = sorted(pid for pid, _name, _obs in projects)
        global_ids = self.assigned_profile_ids(target, GLOBAL_SCOPE)
        if target.is_platform_owner:
            # The owner exemption is CUBI's own invariant (D-44), not a clause of the
            # guide, so it carries the decision id instead of a page number.
            mode, reason, page, decision = "all-projects", "platform-owner", 0, "D-44"
        elif holds_admin_superuser_profile(global_ids):
            mode, reason, page, decision = "all-projects", "admin-superuser", 78, ""
        elif rows or project_rows:
            mode, reason, page, decision = "project-profiles", "assigned-rows", 60, ""
        else:
            mode, reason, page, decision = "no-project-profile", "no-assigned-row", 78, ""
        accessible = (
            all_projects if mode == "all-projects" else sorted(governed)
        )
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": target.user_id,
            "rows": rows,
            "project_rows": project_rows,
            "access": {
                "mode": mode,
                "reason": reason,
                "help_page": page,
                "decision": decision,
                "all_projects": mode == "all-projects",
                "accessible_projects": accessible,
                "project_count": len(accessible),
            },
            # p. 78: "A user is not required to have a profile for every OBS
            # element", so the tab's Assign list is the complement, not a demand
            # that every element be filled.
            "elements_without_a_row": [
                {"obs_id": obs_id, "name": name}
                for obs_id, name in self.store.obs_elements(target.tenant_id)
                if obs_id not in held
            ],
            "global_profile_id": (
                global_ids[0] if global_ids else self.default_profile_id(
                    target.tenant_id, GLOBAL_SCOPE
                )
            ),
        }

    def user_security_view(
        self, target: TargetUser, project_id: str = ""
    ) -> dict[str, Any]:
        """Everything the Users dialog shows for one user's security state."""
        global_ids = self.assigned_profile_ids(target, GLOBAL_SCOPE)
        project_ids = (
            self.assigned_profile_ids(target, PROJECT_SCOPE, project_id)
            if project_id
            else []
        )
        obs_rows = [
            {
                "obs_id": obs_id,
                "profile_id": profile_id,
                "obs_element": self.store.obs_element(target.tenant_id, obs_id),
                "governs_projects": self.store.projects_at_obs(target.tenant_id, obs_id)[:50],
            }
            for obs_id, profile_id in self.store.obs_assignments(
                target.tenant_id, target.user_id
            )
        ]
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": target.user_id,
            "obs_project_profiles": obs_rows,
            "global_profile_id": global_ids[0] if global_ids else self.default_profile_id(target.tenant_id, GLOBAL_SCOPE),
            "global_profile_assigned": bool(global_ids),
            "project_profile_id": project_ids[0] if project_ids else None,
            "module_access": dict(self.effective_module_access(target)),
            "effective_privileges": {
                GLOBAL_SCOPE: sorted(self.effective_privileges(target, GLOBAL_SCOPE)),
                PROJECT_SCOPE: sorted(
                    self.effective_privileges(target, PROJECT_SCOPE, project_id)
                )
                if project_id
                else [],
            },
            "protected": target.is_platform_owner,
        }


__all__ = [
    "ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED",
    "BUILTIN_PROFILE_IDS",
    "CONTRACT_VERSION",
    "ERROR_CATEGORY_BY_CODE",
    "GLOBAL_ADMIN_PROTECTED",
    "INVALID_SCOPE",
    "MODULE_UNKNOWN",
    "NO_UPDATES",
    "OBS_ELEMENT_NOT_FOUND",
    "PRIVILEGE_NOT_IN_CATALOGUE",
    "PRIVILEGE_PREREQUISITE_MISSING",
    "PROFILE_IN_USE",
    "PROFILE_IS_BUILTIN",
    "PROFILE_IS_DEFAULT",
    "PROFILE_NAME_DUPLICATE",
    "PROFILE_NAME_REQUIRED",
    "PROFILE_NOT_FOUND",
    "PROFILE_SCOPE_MISMATCH",
    "REVISION_CONFLICT",
    "SUPERUSER_GLOBAL_NAME",
    "SUPERUSER_GLOBAL_PROFILE_ID",
    "SUPERUSER_PROFILE_REQUIRES_OWNER",
    "SUPERUSER_PROJECT_NAME",
    "SUPERUSER_PROJECT_PROFILE_ID",
    "SecurityProfile",
    "SecurityProfileError",
    "SecurityProfileService",
    "SecurityProfileStore",
    "Actor",
    "TargetUser",
    "USER_NOT_FOUND",
    "admin_superuser_maintenance_allowed",
    "holds_admin_superuser_profile",
]
