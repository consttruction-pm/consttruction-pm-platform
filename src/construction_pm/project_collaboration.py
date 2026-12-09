"""Project-scoped collaboration: the membership row is the whole grant.

The owner's architecture decision separates *who you are* (one of exactly three
account types, in :mod:`construction_pm.application.authorization`) from *what you
may do inside one project* (the Read / Write / Limited WBS Read level recorded on
this project's membership row). Nothing in this module stores or mints a role, so
the model cannot grow a parallel Permission Matrix: a grant is expanded into the
existing :class:`Permission` values by
:func:`construction_pm.application.authorization.permissions_for_access_level`.

One table already answers "is this account on this project" -
``project_lifecycle_memberships`` in PostgreSQL, ``preview_project_member`` in the
preview SQLite database. This module extends those rows additively instead of
creating a second membership truth, so every existing repository predicate keeps
working and an existing account never loses access because a new table was empty.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Callable, Iterable, Mapping, Protocol, Sequence

from .application.authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_GLOBAL_ADMIN,
    ACCOUNT_PRO_USER,
    ACCESS_LEVEL_LIMITED_WBS_READ,
    ACCESS_LEVEL_READ,
    ACCESS_LEVEL_WRITE,
    AuthorizationError,
    PROJECT_ACCESS_LEVELS,
    normalize_access_level,
)

# A membership row written before the decision - or by a surface that only grants
# project access, such as the Administration Users dialog - carries no level of its
# own. Such a row is *unclassified*: the account keeps the authority its role tokens
# already carried, so turning the account into a Pro User never silently deletes an
# existing access. The moment the project owner states a level through
# :meth:`ProjectAccessService.grant`, that statement governs on its own and the role
# tokens stop mattering inside the project.

# The project owner has every project permission, so the stored level is only a
# floor; it is written as ``write`` so a later owner-revocation of ownership
# leaves a real, editable grant behind.
_OWNER_LEVEL = ACCESS_LEVEL_WRITE

_GRANT_COLUMNS = (
    "access_level",
    "can_manage_members",
    "can_manage_settings",
    "wbs_scope_limited",
    "wbs_roots",
    "granted_by",
    "granted_at",
)


def normalize_wbs_roots(values: object) -> tuple[str, ...]:
    """Clean the branch list an owner selects for Limited WBS Read."""

    if values is None:
        return ()
    if isinstance(values, str):
        values = [part for part in values.replace(";", ",").split(",")]
    if not isinstance(values, (list, tuple, set, frozenset)):
        raise AuthorizationError("PROJECT_WBS_SCOPE_INVALID")
    cleaned: list[str] = []
    for value in values:
        if value is None:
            continue
        if not isinstance(value, str):
            raise AuthorizationError("PROJECT_WBS_SCOPE_INVALID")
        token = value.strip()
        if token and token not in cleaned:
            cleaned.append(token)
    return tuple(cleaned)


def visible_wbs_ids(
    roots: object,
    nodes: Iterable[tuple[object, object]],
) -> frozenset[str]:
    """Expand the branches an owner selected into every node id they cover.

    Limited WBS Read names a WBS *branch*, so a node is in scope when it is one
    of ``roots`` or when any of its ancestors is. Ancestors above a selected
    node are deliberately not included: they belong to a branch nobody was
    granted, and returning them would let a limited reader rebuild the hidden
    part of the tree from the ids that survive.

    ``nodes`` is an iterable of ``(wbs_id, parent_wbs_id)`` pairs rather than a
    repository type, so the canonical WBS API, the activity API and the
    control-room read all answer the question with this one rule.
    """

    wanted = set(normalize_wbs_roots(roots))
    if not wanted:
        return frozenset()
    children: dict[str, list[str]] = {}
    for node_id, parent_id in nodes:
        if isinstance(node_id, str) and isinstance(parent_id, str) and parent_id:
            children.setdefault(parent_id, []).append(node_id)
    visible: set[str] = set()
    frontier = list(wanted)
    while frontier:
        current = frontier.pop()
        if current in visible:
            continue
        visible.add(current)
        frontier.extend(children.get(current, ()))
    return frozenset(visible)


@dataclass(frozen=True)
class ProjectAccessGrant:
    """One account's standing inside one project."""

    tenant_id: str
    project_id: str
    user_id: str
    level: str = ACCESS_LEVEL_READ
    is_owner: bool = False
    can_manage_members: bool = False
    can_manage_settings: bool = False
    wbs_scope_limited: bool = False
    wbs_roots: tuple[str, ...] = ()
    granted_by: str = ""
    granted_at: str = ""
    # ``level`` is empty for a row written before this decision in a project that
    # has no recorded owner: the account keeps the authority its role tokens carry
    # there, so the change never deletes an existing access.
    legacy_unclassified: bool = False

    def validate(self) -> None:
        for name, value in (
            ("tenant_id", self.tenant_id),
            ("project_id", self.project_id),
            ("user_id", self.user_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise AuthorizationError(f"INVALID_GRANT_{name.upper()}")
        if self.level and self.level not in PROJECT_ACCESS_LEVELS:
            raise AuthorizationError("PROJECT_ACCESS_LEVEL_INVALID")
        if not isinstance(self.wbs_roots, tuple) or any(
            not isinstance(root, str) or not root.strip() for root in self.wbs_roots
        ):
            raise AuthorizationError("PROJECT_WBS_SCOPE_INVALID")

    @property
    def effective_wbs_scope_limited(self) -> bool:
        """Only Limited WBS Read narrows the structure.

        A stale ``wbs_scope_limited`` flag on a row that has since been raised to
        Read or Write must not keep hiding branches, and the reverse must never
        leak: the level is what the owner chose.
        """

        return self.level == ACCESS_LEVEL_LIMITED_WBS_READ

    def as_dict(self) -> dict[str, object]:
        return {
            "user_id": self.user_id,
            "level": self.level,
            "legacy_unclassified": self.legacy_unclassified,
            "is_owner": self.is_owner,
            "can_manage_members": self.can_manage_members,
            "can_manage_settings": self.can_manage_settings,
            "wbs_scope_limited": self.effective_wbs_scope_limited,
            "wbs_roots": list(self.wbs_roots),
            "granted_by": self.granted_by,
            "granted_at": self.granted_at,
        }


class AccountDirectory(Protocol):
    """Answers the one question an invitation must not guess: account type."""

    def account_type_of(self, tenant_id: str, user_id: str) -> str: ...


class IdentityAccountDirectory:
    """Account types read straight from the identity store.

    The invitation rule "another Pro User" needs the stored account type, not the
    role tokens of a session. ``account_type`` is consulted first and the legacy
    role tokens only decide accounts that predate the column.
    """

    def __init__(self, store: object) -> None:
        self._store = store

    def account_type_of(self, tenant_id: str, user_id: str) -> str:
        finder = getattr(self._store, "find_user_by_id", None)
        if not callable(finder):
            return ""
        user = finder(user_id)
        if user is None or str(getattr(user, "tenant_id", "")) != str(tenant_id):
            return ""
        # ``effective_account_type`` prefers the stored column and falls back to the
        # legacy role tokens of an account the migration has not rewritten yet.
        return str(getattr(user, "effective_account_type", "") or "")


def grant_from_row(
    row: object,
    *,
    tenant_id: str,
    project_id: str,
    owner_user_id: str,
) -> ProjectAccessGrant | None:
    """Build the grant a stored membership row describes (``None`` if absent)."""

    if row is None:
        return None
    get = row.get if isinstance(row, Mapping) else (
        lambda key: row[key] if _supports_key(row, key) else getattr(row, key, None)
    )
    user_id = str(get("user_id") or "").strip()
    if not user_id:
        return None
    raw_level = str(get("access_level") or "").strip()
    is_owner = bool(owner_user_id) and owner_user_id == user_id
    legacy_unclassified = False
    if raw_level:
        level = normalize_access_level(raw_level)
    elif is_owner:
        level = _OWNER_LEVEL
    else:
        # Unclassified: no level is invented. The policy reads
        # ``legacy_unclassified`` and keeps the role-token authority the account
        # already had, which is what "existing access is not deleted by this
        # change" means here.
        level = ""
        legacy_unclassified = True
    roots_raw = get("wbs_roots")
    roots = normalize_wbs_roots(
        [part for part in str(roots_raw or "").split(",") if part.strip()]
        if isinstance(roots_raw, str)
        else roots_raw
    )
    grant = ProjectAccessGrant(
        tenant_id=tenant_id,
        project_id=project_id,
        user_id=user_id,
        level=level,
        is_owner=is_owner,
        can_manage_members=is_owner or _as_bool(get("can_manage_members")),
        can_manage_settings=is_owner or _as_bool(get("can_manage_settings")),
        wbs_scope_limited=_as_bool(get("wbs_scope_limited")),
        wbs_roots=roots,
        granted_by=str(get("granted_by") or ""),
        granted_at=str(get("granted_at") or ""),
        legacy_unclassified=legacy_unclassified,
    )
    return grant


def _supports_key(row: object, key: str) -> bool:
    """Whether a database row can be read by column name."""

    try:
        row[key]  # type: ignore[index]
    except Exception:
        return False
    return True


def _is_duplicate_column(error: BaseException) -> bool:
    """Recognise "this column is already there" in both dialects."""

    return _error_says(error, _DUPLICATE_COLUMN_MARKS)


_UNMIGRATED_MARKS = ("no such column", "does not exist", "undefinedcolumn", "undefined_column")
_DUPLICATE_COLUMN_MARKS = ("duplicate column", "already exists")


def _error_says(error: BaseException, marks: tuple[str, ...]) -> bool:
    text = f"{type(error).__name__}: {error}".lower()
    return any(mark in text for mark in marks)


def _as_bool(value: object) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "t"}
    return bool(value)


class ProjectAccessStore(Protocol):
    """Dialect-specific persistence of the grant columns."""

    def project_owner_id(self, tenant_id: str, project_id: str) -> str: ...

    def set_project_owner_id(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> None: ...

    def grant_row(self, tenant_id: str, project_id: str, user_id: str) -> object | None: ...

    def grant_rows(self, tenant_id: str, project_id: str) -> Sequence[object]: ...

    def upsert_grant(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        level: str,
        can_manage_members: bool,
        can_manage_settings: bool,
        wbs_scope_limited: bool,
        wbs_roots: tuple[str, ...],
        granted_by: str,
        granted_at: str,
    ) -> None: ...

    def delete_grant(self, tenant_id: str, project_id: str, user_id: str) -> bool: ...


class SqlProjectAccessStore:
    """The grant columns over whichever membership table a runtime uses.

    The lifecycle PostgreSQL schema and the preview SQLite schema keep the same
    three-column key, so the statements differ only in placeholder style and in
    how a boolean literal is spelled. ``ensure_schema`` is additive and
    idempotent because both databases create their tables from the old DDL.
    """

    def __init__(
        self,
        connection: object,
        *,
        member_table: str,
        project_table: str,
        param: str = "?",
        boolean_type: str = "INTEGER",
        false_literal: str = "0",
        commit: Callable[[], None] | None = None,
    ) -> None:
        self.connection = connection
        self.member_table = member_table
        self.project_table = project_table
        self.param = param
        self.boolean_type = boolean_type
        self.false_literal = false_literal
        self._commit = commit

    @classmethod
    def for_preview(cls, connection: object, **kwargs: object) -> "SqlProjectAccessStore":
        return cls(
            connection,
            member_table="preview_project_member",
            project_table="preview_project",
            param="?",
            boolean_type="INTEGER",
            false_literal="0",
            **kwargs,  # type: ignore[arg-type]
        )

    @classmethod
    def for_postgres(cls, connection: object, **kwargs: object) -> "SqlProjectAccessStore":
        return cls(
            connection,
            member_table="project_lifecycle_memberships",
            project_table="project_lifecycle_projects",
            param="%s",
            boolean_type="BOOLEAN",
            false_literal="FALSE",
            **kwargs,  # type: ignore[arg-type]
        )

    # --- schema ------------------------------------------------------------
    def ensure_schema(self) -> None:
        """Add the grant columns in place; never rebuild a populated table.

        Neither dialect reports "the column is there" the same way, and SQLite has
        no ``ADD COLUMN IF NOT EXISTS``, so each statement is attempted and an
        already-present column is treated as success. The result is idempotent on
        every boot, which is what both the preview bootstrap and the production
        migration registry need.
        """

        for statement in self._schema_statements():
            try:
                self.connection.execute(statement)
            except Exception as error:  # duplicate column == already migrated
                if not _is_duplicate_column(error):
                    raise
        self._flush()

    def _schema_statements(self) -> tuple[str, ...]:
        bool_default = f"{self.boolean_type} NOT NULL DEFAULT {self.false_literal}"
        # SQLite has no ADD COLUMN IF NOT EXISTS; Postgres needs the guard because
        # the lifecycle schema block is replayed on every boot.
        guard = " IF NOT EXISTS" if self.param == "%s" else ""
        statements: list[str] = []
        for column in _GRANT_COLUMNS:
            kind = "TEXT NOT NULL DEFAULT ''" if column in {
                "access_level",
                "wbs_roots",
                "granted_by",
                "granted_at",
            } else bool_default
            statements.append(
                f"ALTER TABLE {self.member_table} ADD COLUMN{guard} "
                f"{column} {kind}"
            )
        statements.append(
            f"ALTER TABLE {self.project_table} ADD COLUMN{guard} "
            "owner_user_id TEXT NOT NULL DEFAULT ''"
        )
        return tuple(statements)

    def _flush(self) -> None:
        if self._commit is not None:
            self._commit()
        else:
            flush = getattr(self.connection, "commit", None)
            if callable(flush):
                flush()

    # --- reads -------------------------------------------------------------
    def project_owner_id(self, tenant_id: str, project_id: str) -> str:
        p = self.param
        try:
            row = self.connection.execute(
                f"SELECT owner_user_id FROM {self.project_table} "
                f"WHERE tenant_id={p} AND project_id={p}",
                (tenant_id, project_id),
            ).fetchone()
        except Exception as error:
            # A database that has not run the additive DDL yet simply has no
            # recorded owner; the service then treats every project as one whose
            # owner is unknown rather than failing the request.
            if _error_says(error, _UNMIGRATED_MARKS):
                return ""
            raise
        return str(row[0]) if row and row[0] is not None else ""

    def grant_row(self, tenant_id: str, project_id: str, user_id: str) -> dict | None:
        p = self.param
        columns = ", ".join(_GRANT_COLUMNS)
        try:
            row = self.connection.execute(
                f"SELECT user_id, {columns} FROM {self.member_table} "
                f"WHERE tenant_id={p} AND project_id={p} AND user_id={p}",
                (tenant_id, project_id, user_id),
            ).fetchone()
        except Exception as error:
            # A database that has not run the additive DDL yet reports no grant
            # rather than failing every project request: the account then keeps the
            # authority it had before the decision, and migration step 44 turns the
            # rows into levels.
            if _error_says(error, _UNMIGRATED_MARKS):
                return None
            raise
        return self._as_dict(row)

    def grant_rows(self, tenant_id: str, project_id: str) -> tuple[dict, ...]:
        p = self.param
        columns = ", ".join(_GRANT_COLUMNS)
        try:
            rows = self._grant_rows_statement(p, columns, tenant_id, project_id)
        except Exception as error:
            if _error_says(error, _UNMIGRATED_MARKS):
                return ()
            raise
        return tuple(
            mapping for mapping in (self._as_dict(row) for row in rows) if mapping
        )

    def _grant_rows_statement(self, p: str, columns: str, tenant_id: str, project_id: str):
        return self.connection.execute(
            f"SELECT user_id, {columns} FROM {self.member_table} "
            f"WHERE tenant_id={p} AND project_id={p} ORDER BY user_id",
            (tenant_id, project_id),
        ).fetchall()

    def _as_dict(self, row: object) -> dict | None:
        if row is None:
            return None
        names = ["user_id", *_GRANT_COLUMNS]
        if isinstance(row, Mapping):
            return {name: row.get(name) for name in names}
        try:
            return {name: row[name] for name in names}  # type: ignore[index]
        except (TypeError, IndexError, KeyError):
            pass
        try:
            values = tuple(row)
        except TypeError:
            return {name: getattr(row, name, None) for name in names}
        # A plain tuple row: the projection order above is the contract.
        return {
            name: values[index] if index < len(values) else None
            for index, name in enumerate(names)
        }

    # --- writes ------------------------------------------------------------
    def upsert_grant(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        level: str,
        can_manage_members: bool,
        can_manage_settings: bool,
        wbs_scope_limited: bool,
        wbs_roots: tuple[str, ...],
        granted_by: str,
        granted_at: str,
    ) -> None:
        p = self.param
        updates = ", ".join(f"{column}=excluded.{column}" for column in _GRANT_COLUMNS)
        self.connection.execute(
            f"INSERT INTO {self.member_table} "
            f"(tenant_id, project_id, user_id, {', '.join(_GRANT_COLUMNS)}) "
            f"VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p},{p}) "
            f"ON CONFLICT(tenant_id, project_id, user_id) DO UPDATE SET {updates}",
            (
                tenant_id,
                project_id,
                user_id,
                level,
                self._bool(can_manage_members),
                self._bool(can_manage_settings),
                self._bool(wbs_scope_limited),
                ",".join(wbs_roots),
                granted_by,
                granted_at,
            ),
        )
        self._flush()

    def record_membership(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        granted_by: str,
        granted_at: str,
    ) -> None:
        """Create a bare membership row for a store that has not been granted a
        level yet, so ``list_members`` and the repository predicates agree."""

        p = self.param
        self.connection.execute(
            f"INSERT INTO {self.member_table} (tenant_id, project_id, user_id) "
            f"VALUES ({p},{p},{p}) ON CONFLICT DO NOTHING",
            (tenant_id, project_id, user_id),
        )
        self._flush()

    def set_wbs_roots(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        roots: tuple[str, ...],
        *,
        granted_by: str,
        granted_at: str,
    ) -> None:
        p = self.param
        self.connection.execute(
            f"UPDATE {self.member_table} SET wbs_roots={p}, wbs_scope_limited={p} "
            f"WHERE tenant_id={p} AND project_id={p} AND user_id={p}",
            (
                ",".join(roots),
                self._bool(True),
                tenant_id,
                project_id,
                user_id,
            ),
        )
        self._flush()

    def delete_grant(self, tenant_id: str, project_id: str, user_id: str) -> bool:
        p = self.param
        cursor = self.connection.execute(
            f"DELETE FROM {self.member_table} "
            f"WHERE tenant_id={p} AND project_id={p} AND user_id={p}",
            (tenant_id, project_id, user_id),
        )
        self._flush()
        return max(0, int(getattr(cursor, "rowcount", 0) or 0)) > 0

    def set_project_owner_id(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> None:
        p = self.param
        self.connection.execute(
            f"UPDATE {self.project_table} SET owner_user_id={p} "
            f"WHERE tenant_id={p} AND project_id={p}",
            (user_id, tenant_id, project_id),
        )
        self._flush()

    def _bool(self, value: bool) -> object:
        if self.boolean_type == "BOOLEAN":
            return bool(value)
        return 1 if value else 0


class ProjectAccessService:
    """The single writer and reader of project collaboration grants.

    Every mutation is authorised here, before it reaches the store, so the HTTP
    layer cannot be the only thing that knows who may invite whom. The service
    never writes an account type and never mints a global role: inviting an
    account changes one membership row in one project.
    """

    def __init__(
        self,
        store: ProjectAccessStore,
        *,
        directory: AccountDirectory | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._store = store
        self._directory = directory
        self._now = now or (lambda: datetime.now())

    # --- reads -------------------------------------------------------------
    def grant_for(self, tenant_id: str, project_id: str, user_id: str) -> ProjectAccessGrant | None:
        """:class:`ProjectAccessResolver` - the row every project check reads."""

        if not tenant_id or not project_id or not user_id:
            return None
        row = self._store.grant_row(tenant_id, project_id, user_id)
        if row is None:
            return None
        return grant_from_row(
            row,
            tenant_id=tenant_id,
            project_id=project_id,
            owner_user_id=self._store.project_owner_id(tenant_id, project_id),
        )

    def owner(self, tenant_id: str, project_id: str) -> str:
        return self._store.project_owner_id(tenant_id, project_id)

    def list_members(self, tenant_id: str, project_id: str) -> tuple[ProjectAccessGrant, ...]:
        owner_user_id = self._store.project_owner_id(tenant_id, project_id)
        grants = [
            grant
            for row in self._store.grant_rows(tenant_id, project_id)
            if (
                grant := grant_from_row(
                    row,
                    tenant_id=tenant_id,
                    project_id=project_id,
                    owner_user_id=owner_user_id,
                )
            )
            is not None
        ]
        return tuple(grants)

    def wbs_scope(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> tuple[bool, tuple[str, ...]]:
        grant = self.grant_for(tenant_id, project_id, user_id)
        if grant is None:
            return (True, ())
        return (grant.effective_wbs_scope_limited, grant.wbs_roots)

    # --- ownership ---------------------------------------------------------
    def ensure_owner(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        granted_at: str | None = None,
    ) -> ProjectAccessGrant:
        """Record the creator of a project as its owner, idempotently.

        The creator must be able to invite, change and revoke members of the
        project they created, which needs a row that says so; without it every
        project would be ownerless and only the platform owner could manage it.
        """

        when = granted_at or self._stamp()
        current = self._store.project_owner_id(tenant_id, project_id)
        if not current:
            self._store.set_project_owner_id(tenant_id, project_id, user_id)
        self._store.upsert_grant(
            tenant_id,
            project_id,
            user_id,
            level=_OWNER_LEVEL,
            can_manage_members=True,
            can_manage_settings=True,
            wbs_scope_limited=False,
            wbs_roots=(),
            granted_by=user_id,
            granted_at=when,
        )
        return ProjectAccessGrant(
            tenant_id,
            project_id,
            user_id,
            level=_OWNER_LEVEL,
            is_owner=True,
            can_manage_members=True,
            can_manage_settings=True,
            granted_by=user_id,
            granted_at=when,
        )

    # --- invitations -------------------------------------------------------
    def grant(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        target_user_id: str,
        level: str,
        can_manage_members: bool = False,
        can_manage_settings: bool = False,
        wbs_roots: Iterable[str] = (),
    ) -> ProjectAccessGrant:
        """Invite or re-level a collaborator in this project only."""

        actor = self._require_manager(tenant_id, project_id, actor_user_id)
        target = str(target_user_id or "").strip()
        if not target:
            raise AuthorizationError("PROJECT_MEMBER_TARGET_REQUIRED")
        if target == self._store.project_owner_id(tenant_id, project_id):
            raise AuthorizationError("PROJECT_OWNER_ACCESS_IMMUTABLE")
        normalized_level = normalize_access_level(level)
        self._require_invitable(tenant_id, target)
        roots = normalize_wbs_roots(tuple(wbs_roots))
        limited = normalized_level == ACCESS_LEVEL_LIMITED_WBS_READ
        if limited and not roots:
            # An empty branch list is a valid state (the owner has not selected a
            # branch yet) but it must be an explicit choice, not a typo in the
            # request body; the route passes the list it read from the form.
            roots = ()
        # The two management permissions come from the owner alone. A member who was
        # given member-management may invite, re-level and revoke collaborators, but
        # handing the permission on would widen the owner's grant without the owner,
        # and settings-management is the owner's project configuration. Both flags are
        # also never a global role: they exist in this row and nowhere else.
        stored = self.grant_for(tenant_id, project_id, target)
        stored_members = bool(getattr(stored, "can_manage_members", False))
        stored_settings = bool(getattr(stored, "can_manage_settings", False))
        if actor.is_owner:
            can_members = bool(can_manage_members)
            can_settings = bool(can_manage_settings)
        elif (bool(can_manage_members), bool(can_manage_settings)) != (
            stored_members,
            stored_settings,
        ):
            # Refused rather than ignored: an edit that quietly loses a stored
            # permission would break the row the owner wrote, and one that quietly
            # adds it would be the escalation this rule exists to stop. The route
            # carries the stored values forward when the dialog does not touch the
            # checkboxes, so an ordinary level edit by a member manager is unaffected.
            raise AuthorizationError("PROJECT_MANAGEMENT_PERMISSION_OWNER_ONLY")
        else:
            can_members = stored_members
            can_settings = stored_settings
        when = self._stamp()
        self._store.upsert_grant(
            tenant_id,
            project_id,
            target,
            level=normalized_level,
            can_manage_members=can_members,
            can_manage_settings=can_settings,
            wbs_scope_limited=limited,
            wbs_roots=roots,
            granted_by=actor_user_id,
            granted_at=when,
        )
        return ProjectAccessGrant(
            tenant_id,
            project_id,
            target,
            level=normalized_level,
            is_owner=False,
            can_manage_members=can_members,
            can_manage_settings=can_settings,
            wbs_scope_limited=limited,
            wbs_roots=roots,
            granted_by=actor_user_id,
            granted_at=when,
        )

    def revoke(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        target_user_id: str,
    ) -> bool:
        """Remove the membership row, which cuts access on the next request."""

        self._require_manager(tenant_id, project_id, actor_user_id)
        owner = self._store.project_owner_id(tenant_id, project_id)
        if target_user_id and target_user_id == owner:
            raise AuthorizationError("PROJECT_OWNER_CANNOT_BE_REMOVED")
        return self._store.delete_grant(tenant_id, project_id, str(target_user_id))

    def set_wbs_scope(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        target_user_id: str,
        wbs_roots: Iterable[str],
    ) -> ProjectAccessGrant:
        """Name the branches a Limited WBS Read collaborator may see."""

        actor = self._require_manager(tenant_id, project_id, actor_user_id)
        grant = self.grant_for(tenant_id, project_id, target_user_id)
        if grant is None:
            raise AuthorizationError("PROJECT_MEMBER_NOT_FOUND")
        if grant.is_owner:
            raise AuthorizationError("PROJECT_OWNER_ACCESS_IMMUTABLE")
        roots = normalize_wbs_roots(tuple(wbs_roots))
        when = self._stamp()
        # Naming the branches *is* the Limited WBS Read choice, so the level moves with
        # them. A branch list kept on a read or write collaborator would be stored,
        # echoed back to the owner and enforced nowhere, because the restriction is
        # derived from the level. The two independent management flags carry over.
        self._store.upsert_grant(
            tenant_id,
            project_id,
            target_user_id,
            level=ACCESS_LEVEL_LIMITED_WBS_READ,
            can_manage_members=grant.can_manage_members,
            can_manage_settings=grant.can_manage_settings,
            wbs_scope_limited=True,
            wbs_roots=roots,
            granted_by=actor.user_id,
            granted_at=when,
        )
        return replace(
            grant,
            level=ACCESS_LEVEL_LIMITED_WBS_READ,
            wbs_scope_limited=True,
            wbs_roots=roots,
            granted_by=actor.user_id,
            granted_at=when,
        )

    # --- guards ------------------------------------------------------------
    def _require_manager(
        self, tenant_id: str, project_id: str, actor_user_id: str
    ) -> ProjectAccessGrant:
        actor = self.grant_for(tenant_id, project_id, actor_user_id)
        if actor is None:
            raise AuthorizationError("PROJECT_MEMBERS_MANAGE_DENIED")
        if not actor.is_owner and not actor.can_manage_members:
            if actor.legacy_unclassified:
                # An ownerless legacy project is administered through the pre-decision
                # authority; :meth:`RoleBasedAuthorizationPolicy` has already checked
                # it before the route reached here, so the row may still be written.
                return actor
            raise AuthorizationError("PROJECT_MEMBERS_MANAGE_DENIED")
        return actor

    def _require_invitable(self, tenant_id: str, target_user_id: str) -> None:
        """Only a Pro User can hold a project collaboration level.

        A Free User is bound to its form and an invitation must not silently turn
        it into a team member; the Global Admin account is the owner's exclusive
        exception and is never granted through a project invitation.
        """

        if self._directory is None:
            return
        account_type = str(
            self._directory.account_type_of(tenant_id, target_user_id) or ""
        )
        if account_type == ACCOUNT_GLOBAL_ADMIN:
            raise AuthorizationError("PROJECT_INVITE_GLOBAL_ADMIN_FORBIDDEN")
        if account_type == ACCOUNT_FREE_USER:
            raise AuthorizationError("PROJECT_INVITE_FREE_USER_FORBIDDEN")
        if account_type and account_type != ACCOUNT_PRO_USER:
            raise AuthorizationError("ACCOUNT_TYPE_INVALID")

    def _stamp(self) -> str:
        value = self._now()
        return value.isoformat(timespec="seconds") if isinstance(value, datetime) else str(value)


__all__ = [
    "AccountDirectory",
    "IdentityAccountDirectory",
    "ProjectAccessGrant",
    "ProjectAccessService",
    "ProjectAccessStore",
    "SqlProjectAccessStore",
    "grant_from_row",
    "normalize_wbs_roots",
    "visible_wbs_ids",
]
