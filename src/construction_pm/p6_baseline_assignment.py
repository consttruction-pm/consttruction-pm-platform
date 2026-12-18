from __future__ import annotations

"""Baseline roles assigned to the live project summary fields (BAS-001).

A baseline snapshot identity is immutable and lives in ``p6_baseline``. The
role that the project summary uses for comparison is a *separate* assignment:
the same baseline can be created once and later promoted to the primary or
secondary comparison role without rewriting its snapshot. This module owns
that separation, its revision guard, and an append-only audit history.

Roles are the P6 summary slots: ``PROJECT`` (the project summary baseline)
plus ``PRIMARY``, ``SECONDARY`` and ``TERTIARY`` comparison roles. A role slot
holds at most one baseline. Replacing a slot requires the caller to opt in
explicitly so an accidental overwrite fails closed.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterable, Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION
from .p6_baseline_activity_repository import P6BaselineActivityRepository
from .p6_baseline_repository import (
    P6Baseline,
    P6BaselinePersistenceError,
    P6BaselineRepository,
)

BASELINE_ROLE_PROJECT = "PROJECT"
BASELINE_ROLE_PRIMARY = "PRIMARY"
BASELINE_ROLE_SECONDARY = "SECONDARY"
BASELINE_ROLE_TERTIARY = "TERTIARY"
BASELINE_ROLES = (
    BASELINE_ROLE_PROJECT,
    BASELINE_ROLE_PRIMARY,
    BASELINE_ROLE_SECONDARY,
    BASELINE_ROLE_TERTIARY,
)

BASELINE_ASSIGNMENT_ACTION_ASSIGN = "ASSIGN"
BASELINE_ASSIGNMENT_ACTION_REASSIGN = "REASSIGN"

# Help, "Select a baseline for summarization" (ch. 11 register p. 434, printed p. 11 of 31;
# ``docs/reference/help/engineering-v26/pages.txt:23527-23532``) offers the Project Baseline field
# two kinds of value: a stored baseline, or the live project — "If you want to use the current
# project to summarize baseline project data, select the current project." The second kind is
# what the slot stores when the operator picks it; the run then rolls current data instead of a
# snapshot. The other three slots are named after stored baselines only, so the choice is
# restricted to the PROJECT slot rather than opened to every role.
BASELINE_SOURCE_BASELINE = "BASELINE"
BASELINE_SOURCE_CURRENT_PROJECT = "CURRENT_PROJECT"
BASELINE_SOURCES = (BASELINE_SOURCE_BASELINE, BASELINE_SOURCE_CURRENT_PROJECT)
BASELINE_CURRENT_SOURCE_ROLES = (BASELINE_ROLE_PROJECT,)


class P6BaselineAssignmentError(ValueError):
    """Raised when a baseline summary-role assignment is invalid or conflicts."""


def require_baseline_role(role: object) -> str:
    if not isinstance(role, str) or role not in BASELINE_ROLES:
        raise P6BaselineAssignmentError("INVALID_BASELINE_ROLE")
    return role


def require_baseline_source(source_kind: object) -> str:
    if not isinstance(source_kind, str) or source_kind not in BASELINE_SOURCES:
        raise P6BaselineAssignmentError("INVALID_BASELINE_SOURCE")
    return source_kind


def _identifier(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise P6BaselineAssignmentError(code)
    return value


@dataclass(frozen=True)
class P6BaselineRoleAssignment:
    """One live summary slot pointing at one immutable baseline identity, or at the live project.

    ``source_kind`` is the kind of value the slot holds: ``BASELINE`` points at an immutable
    snapshot in ``p6_baseline`` and requires ``baseline_id``; ``CURRENT_PROJECT`` is Help's "select
    the current project" choice for the Project Baseline field and forbids one, because there is no
    snapshot behind it — the summarization run rolls the live data instead.
    """

    scope: BackendScope
    role: str
    baseline_id: str | None
    assigned_at: str
    assigned_by: str
    previous_baseline_id: str | None = None
    source_kind: str = BASELINE_SOURCE_BASELINE
    previous_source_kind: str | None = None

    def validate(self) -> None:
        self.scope.validate()
        if not 0 <= self.scope.project_revision <= MAX_SAFE_REVISION:
            raise P6BaselineAssignmentError("INVALID_PROJECT_REVISION")
        require_baseline_role(self.role)
        require_baseline_source(self.source_kind)
        if self.source_kind == BASELINE_SOURCE_CURRENT_PROJECT:
            if self.role not in BASELINE_CURRENT_SOURCE_ROLES:
                raise P6BaselineAssignmentError("BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED")
            if self.baseline_id is not None:
                raise P6BaselineAssignmentError("BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN")
        else:
            _identifier(self.baseline_id, "INVALID_BASELINE_ID")
        _identifier(self.assigned_at, "INVALID_ASSIGNED_AT")
        _identifier(self.assigned_by, "INVALID_ASSIGNED_BY")
        if self.previous_baseline_id is not None:
            _identifier(self.previous_baseline_id, "INVALID_PREVIOUS_BASELINE_ID")
        if self.previous_source_kind is not None:
            require_baseline_source(self.previous_source_kind)

    def same_source(self, other: "P6BaselineRoleAssignment") -> bool:
        """Whether both rows describe the same choice, which is what makes an assign a no-op.

        Two slots agree when both name the same snapshot, or both name the live project. Comparing
        ``baseline_id`` alone would read a CURRENT_PROJECT re-assign as a change to ``None``.
        """
        return (
            self.source_kind == other.source_kind
            and self.baseline_id == other.baseline_id
        )

    def to_payload(self) -> dict[str, object]:
        return {
            "role": self.role,
            "source_kind": self.source_kind,
            "baseline_id": self.baseline_id,
            "assigned_at": self.assigned_at,
            "assigned_by": self.assigned_by,
            "previous_baseline_id": self.previous_baseline_id,
            "previous_source_kind": self.previous_source_kind,
        }


class P6BaselineRoleAssignmentRepository(Protocol):
    def assign(
        self,
        assignment: P6BaselineRoleAssignment,
        *,
        replace: bool,
    ) -> tuple[P6BaselineRoleAssignment, bool]: ...

    def get(
        self, scope: BackendScope, role: str
    ) -> P6BaselineRoleAssignment | None: ...

    def list(
        self, scope: BackendScope
    ) -> tuple[P6BaselineRoleAssignment, ...]: ...

    def history(
        self, scope: BackendScope, role: str
    ) -> tuple[P6BaselineRoleAssignment, ...]: ...


def _from_row(
    scope: BackendScope,
    row: tuple[object, ...],
    *,
    revision_column: int,
) -> P6BaselineRoleAssignment:
    try:
        if int(row[revision_column]) != scope.project_revision:
            raise P6BaselineAssignmentError("REVISION_CONFLICT")
        # A row read from a register that predates the source columns has no index 6/7; the
        # absence is exactly what the shipped default means — a slot pointing at a snapshot.
        source_kind = row[6] if len(row) > 6 else None
        previous_source_kind = row[7] if len(row) > 7 else None
        result = P6BaselineRoleAssignment(
            scope=scope,
            role=str(row[0]),
            baseline_id=None if row[1] is None else str(row[1]),
            assigned_at=str(row[2]),
            assigned_by=str(row[3]),
            previous_baseline_id=None if row[4] is None else str(row[4]),
            source_kind=BASELINE_SOURCE_BASELINE
            if source_kind is None
            else str(source_kind),
            previous_source_kind=None
            if previous_source_kind is None
            else str(previous_source_kind),
        )
        result.validate()
        return result
    except (ArithmeticError, TypeError, ValueError) as exc:
        if isinstance(exc, P6BaselineAssignmentError):
            raise
        raise P6BaselineAssignmentError("INVALID_STORED_BASELINE_ASSIGNMENT") from exc


def _ordered(rows: Iterable[P6BaselineRoleAssignment]) -> tuple[P6BaselineRoleAssignment, ...]:
    positions = {role: index for index, role in enumerate(BASELINE_ROLES)}
    return tuple(sorted(rows, key=lambda item: positions[item.role]))


class SQLiteP6BaselineRoleAssignmentRepository:
    """The live shape keeps ``baseline_id`` nullable: a CURRENT_PROJECT slot has no snapshot to
    name, while the foreign key still binds every BASELINE slot to a real ``p6_baseline`` row, so
    an assignment that breaks it fails closed with BASELINE_ROLE_BASELINE_REQUIRED below."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self._upgrade_role_sources()
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS p6_baseline_role_assignment (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                role TEXT NOT NULL,
                baseline_id TEXT,
                assigned_at TEXT NOT NULL,
                assigned_by TEXT NOT NULL,
                previous_baseline_id TEXT,
                source_kind TEXT NOT NULL DEFAULT 'BASELINE',
                previous_source_kind TEXT,
                PRIMARY KEY (tenant_id, project_id, role),
                FOREIGN KEY (tenant_id, project_id, baseline_id)
                    REFERENCES p6_baseline (tenant_id, project_id, baseline_id)
            )
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS p6_baseline_role_assignment_history (
                history_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                role TEXT NOT NULL,
                baseline_id TEXT,
                previous_baseline_id TEXT,
                assigned_at TEXT NOT NULL,
                assigned_by TEXT NOT NULL,
                action TEXT NOT NULL,
                source_kind TEXT NOT NULL DEFAULT 'BASELINE',
                previous_source_kind TEXT
            )
            """
        )
        self.connection.commit()

    def _column_names(self, table: str) -> tuple[str, ...]:
        return tuple(str(row[1]) for row in self.connection.execute(f"PRAGMA table_info({table})"))

    def _upgrade_role_sources(self) -> None:
        """Reshape a register written before the Project Baseline could name the current project.

        SQLite cannot drop a NOT NULL constraint in place, so an old table is rebuilt: the new
        shape is created beside it, every existing row is copied with ``source_kind='BASELINE'``
        (which is what every row written before this choice existed means), the old table is
        dropped, and the copy takes its name. History keeps its ``history_sequence`` values so the
        audit trail an operator already read stays addressable.
        """
        if not self._column_names("p6_baseline_role_assignment"):
            return  # nothing to upgrade; the CREATE below writes the new shape
        if "source_kind" in self._column_names("p6_baseline_role_assignment"):
            return
        with self.connection:
            self.connection.execute(
                """
                CREATE TABLE p6_baseline_role_assignment_source_upgrade (
                    tenant_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    project_revision INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    baseline_id TEXT,
                    assigned_at TEXT NOT NULL,
                    assigned_by TEXT NOT NULL,
                    previous_baseline_id TEXT,
                    source_kind TEXT NOT NULL DEFAULT 'BASELINE',
                    previous_source_kind TEXT,
                    PRIMARY KEY (tenant_id, project_id, role),
                    FOREIGN KEY (tenant_id, project_id, baseline_id)
                        REFERENCES p6_baseline (tenant_id, project_id, baseline_id)
                )
                """
            )
            self.connection.execute(
                "INSERT INTO p6_baseline_role_assignment_source_upgrade "
                "(tenant_id,project_id,project_revision,role,baseline_id,assigned_at,"
                "assigned_by,previous_baseline_id,source_kind,previous_source_kind) "
                "SELECT tenant_id,project_id,project_revision,role,baseline_id,assigned_at,"
                "assigned_by,previous_baseline_id,'BASELINE',NULL "
                "FROM p6_baseline_role_assignment"
            )
            self.connection.execute("DROP TABLE p6_baseline_role_assignment")
            self.connection.execute(
                "ALTER TABLE p6_baseline_role_assignment_source_upgrade "
                "RENAME TO p6_baseline_role_assignment"
            )
            if self._column_names("p6_baseline_role_assignment_history") and (
                "source_kind" not in self._column_names("p6_baseline_role_assignment_history")
            ):
                self.connection.execute(
                    """
                    CREATE TABLE p6_baseline_role_assignment_history_source_upgrade (
                        history_sequence INTEGER PRIMARY KEY,
                        tenant_id TEXT NOT NULL,
                        project_id TEXT NOT NULL,
                        project_revision INTEGER NOT NULL,
                        role TEXT NOT NULL,
                        baseline_id TEXT,
                        previous_baseline_id TEXT,
                        assigned_at TEXT NOT NULL,
                        assigned_by TEXT NOT NULL,
                        action TEXT NOT NULL,
                        source_kind TEXT NOT NULL DEFAULT 'BASELINE',
                        previous_source_kind TEXT
                    )
                    """
                )
                self.connection.execute(
                    "INSERT INTO p6_baseline_role_assignment_history_source_upgrade "
                    "(history_sequence,tenant_id,project_id,project_revision,role,baseline_id,"
                    "previous_baseline_id,assigned_at,assigned_by,action,source_kind,"
                    "previous_source_kind) "
                    "SELECT history_sequence,tenant_id,project_id,project_revision,role,"
                    "baseline_id,previous_baseline_id,assigned_at,assigned_by,action,'BASELINE',NULL "
                    "FROM p6_baseline_role_assignment_history"
                )
                self.connection.execute("DROP TABLE p6_baseline_role_assignment_history")
                self.connection.execute(
                    "ALTER TABLE p6_baseline_role_assignment_history_source_upgrade "
                    "RENAME TO p6_baseline_role_assignment_history"
                )

    def _history_append(
        self,
        assignment: P6BaselineRoleAssignment,
        *,
        action: str,
    ) -> None:
        self.connection.execute(
            "INSERT INTO p6_baseline_role_assignment_history "
            "(tenant_id,project_id,project_revision,role,baseline_id,"
            "previous_baseline_id,assigned_at,assigned_by,action,source_kind,"
            "previous_source_kind) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                assignment.scope.tenant_id,
                assignment.scope.project_id,
                assignment.scope.project_revision,
                assignment.role,
                assignment.baseline_id,
                assignment.previous_baseline_id,
                assignment.assigned_at,
                assignment.assigned_by,
                action,
                assignment.source_kind,
                assignment.previous_source_kind,
            ),
        )

    def assign(
        self,
        assignment: P6BaselineRoleAssignment,
        *,
        replace: bool,
    ) -> tuple[P6BaselineRoleAssignment, bool]:
        assignment.validate()
        if not isinstance(replace, bool):
            raise P6BaselineAssignmentError("INVALID_REPLACE_FLAG")
        scope = assignment.scope
        was_in_transaction = self.connection.in_transaction
        try:
            existing = self.get(scope, assignment.role)
            if existing is not None and existing.same_source(assignment):
                return existing, False
            if existing is not None and not replace:
                raise P6BaselineAssignmentError(
                    f"BASELINE_ROLE_ALREADY_ASSIGNED:{assignment.role}"
                )
            if existing is None:
                self.connection.execute(
                    "INSERT INTO p6_baseline_role_assignment "
                    "(tenant_id,project_id,project_revision,role,baseline_id,"
                    "assigned_at,assigned_by,previous_baseline_id,source_kind,"
                    "previous_source_kind) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        scope.tenant_id,
                        scope.project_id,
                        scope.project_revision,
                        assignment.role,
                        assignment.baseline_id,
                        assignment.assigned_at,
                        assignment.assigned_by,
                        assignment.previous_baseline_id,
                        assignment.source_kind,
                        assignment.previous_source_kind,
                    ),
                )
                action = BASELINE_ASSIGNMENT_ACTION_ASSIGN
                stored = assignment
            else:
                self.connection.execute(
                    "UPDATE p6_baseline_role_assignment SET "
                    "project_revision=?, baseline_id=?, assigned_at=?, "
                    "assigned_by=?, previous_baseline_id=?, source_kind=?, "
                    "previous_source_kind=? "
                    "WHERE tenant_id=? AND project_id=? AND role=?",
                    (
                        scope.project_revision,
                        assignment.baseline_id,
                        assignment.assigned_at,
                        assignment.assigned_by,
                        existing.baseline_id,
                        assignment.source_kind,
                        existing.source_kind,
                        scope.tenant_id,
                        scope.project_id,
                        assignment.role,
                    ),
                )
                action = BASELINE_ASSIGNMENT_ACTION_REASSIGN
                stored = P6BaselineRoleAssignment(
                    scope=scope,
                    role=assignment.role,
                    baseline_id=assignment.baseline_id,
                    assigned_at=assignment.assigned_at,
                    assigned_by=assignment.assigned_by,
                    previous_baseline_id=existing.baseline_id,
                    source_kind=assignment.source_kind,
                    previous_source_kind=existing.source_kind,
                )
            self._history_append(stored, action=action)
        except sqlite3.IntegrityError as exc:
            if not was_in_transaction:
                self.connection.rollback()
            raise P6BaselineAssignmentError(
                "BASELINE_ROLE_BASELINE_REQUIRED"
            ) from exc
        if not was_in_transaction:
            self.connection.commit()
        return stored, existing is not None

    def get(
        self, scope: BackendScope, role: str
    ) -> P6BaselineRoleAssignment | None:
        scope.validate()
        role = require_baseline_role(role)
        row = self.connection.execute(
            "SELECT role,baseline_id,assigned_at,assigned_by,"
            "previous_baseline_id,project_revision,source_kind,previous_source_kind "
            "FROM p6_baseline_role_assignment "
            "WHERE tenant_id=? AND project_id=? AND role=?",
            (scope.tenant_id, scope.project_id, role),
        ).fetchone()
        if row is None:
            return None
        return _from_row(scope, row, revision_column=5)

    def list(
        self, scope: BackendScope
    ) -> tuple[P6BaselineRoleAssignment, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT role,baseline_id,assigned_at,assigned_by,"
            "previous_baseline_id,project_revision,source_kind,previous_source_kind "
            "FROM p6_baseline_role_assignment "
            "WHERE tenant_id=? AND project_id=?",
            (scope.tenant_id, scope.project_id),
        ).fetchall()
        return _ordered(
            _from_row(scope, row, revision_column=5) for row in rows
        )

    def history(
        self, scope: BackendScope, role: str
    ) -> tuple[P6BaselineRoleAssignment, ...]:
        scope.validate()
        role = require_baseline_role(role)
        rows = self.connection.execute(
            "SELECT role,baseline_id,assigned_at,assigned_by,"
            "previous_baseline_id,project_revision,source_kind,previous_source_kind "
            "FROM p6_baseline_role_assignment_history "
            "WHERE tenant_id=? AND project_id=? AND role=? "
            "ORDER BY history_sequence",
            (scope.tenant_id, scope.project_id, role),
        ).fetchall()
        return tuple(
            _from_row(scope, row, revision_column=5) for row in rows
        )


class PostgresP6BaselineRoleAssignmentRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_baseline_role_assignment ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, "
            "project_revision BIGINT NOT NULL, role TEXT NOT NULL, "
            "baseline_id TEXT, assigned_at TEXT NOT NULL, "
            "assigned_by TEXT NOT NULL, previous_baseline_id TEXT, "
            "source_kind TEXT NOT NULL DEFAULT 'BASELINE', previous_source_kind TEXT, "
            "PRIMARY KEY (tenant_id, project_id, role), "
            "FOREIGN KEY (tenant_id, project_id, baseline_id) "
            "REFERENCES p6_baseline (tenant_id, project_id, baseline_id))"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_baseline_role_assignment_history ("
            "history_sequence BIGSERIAL PRIMARY KEY, tenant_id TEXT NOT NULL, "
            "project_id TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "role TEXT NOT NULL, baseline_id TEXT, "
            "previous_baseline_id TEXT, assigned_at TEXT NOT NULL, "
            "assigned_by TEXT NOT NULL, action TEXT NOT NULL, "
            "source_kind TEXT NOT NULL DEFAULT 'BASELINE', previous_source_kind TEXT)"
        )

    def widen_current_project_source(self) -> None:
        """Give a register built by migration step 46 the headroom Help's second choice needs.

        Step 46 declared ``baseline_id TEXT NOT NULL`` and no source column, so a slot pointing at
        the live project could not be stored at all. Each statement is idempotent, so a deployment
        that is only now creating the register through ``initialize()`` above is unaffected, and
        every carried row keeps the meaning it had — a slot pointing at a stored snapshot, because
        ``source_kind`` defaults to ``'BASELINE'``.
        """
        for table in ("p6_baseline_role_assignment", "p6_baseline_role_assignment_history"):
            self.connection.execute(
                f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS "
                "source_kind TEXT NOT NULL DEFAULT 'BASELINE'"
            )
            self.connection.execute(
                f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS previous_source_kind TEXT"
            )
            self.connection.execute(
                f"ALTER TABLE {table} ALTER COLUMN baseline_id DROP NOT NULL"
            )

    def assign(
        self,
        assignment: P6BaselineRoleAssignment,
        *,
        replace: bool,
    ) -> tuple[P6BaselineRoleAssignment, bool]:
        assignment.validate()
        if not isinstance(replace, bool):
            raise P6BaselineAssignmentError("INVALID_REPLACE_FLAG")
        scope = assignment.scope
        existing = self.get(scope, assignment.role)
        if existing is not None and existing.same_source(assignment):
            return existing, False
        if existing is not None and not replace:
            raise P6BaselineAssignmentError(
                f"BASELINE_ROLE_ALREADY_ASSIGNED:{assignment.role}"
            )
        try:
            if existing is None:
                self.connection.execute(
                    "INSERT INTO p6_baseline_role_assignment "
                    "(tenant_id,project_id,project_revision,role,baseline_id,"
                    "assigned_at,assigned_by,previous_baseline_id,source_kind,"
                    "previous_source_kind) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        scope.tenant_id,
                        scope.project_id,
                        scope.project_revision,
                        assignment.role,
                        assignment.baseline_id,
                        assignment.assigned_at,
                        assignment.assigned_by,
                        assignment.previous_baseline_id,
                        assignment.source_kind,
                        assignment.previous_source_kind,
                    ),
                )
                action = BASELINE_ASSIGNMENT_ACTION_ASSIGN
                stored = assignment
            else:
                self.connection.execute(
                    "UPDATE p6_baseline_role_assignment SET "
                    "project_revision=%s, baseline_id=%s, assigned_at=%s, "
                    "assigned_by=%s, previous_baseline_id=%s, source_kind=%s, "
                    "previous_source_kind=%s "
                    "WHERE tenant_id=%s AND project_id=%s AND role=%s",
                    (
                        scope.project_revision,
                        assignment.baseline_id,
                        assignment.assigned_at,
                        assignment.assigned_by,
                        existing.baseline_id,
                        assignment.source_kind,
                        existing.source_kind,
                        scope.tenant_id,
                        scope.project_id,
                        assignment.role,
                    ),
                )
                action = BASELINE_ASSIGNMENT_ACTION_REASSIGN
                stored = P6BaselineRoleAssignment(
                    scope=scope,
                    role=assignment.role,
                    baseline_id=assignment.baseline_id,
                    assigned_at=assignment.assigned_at,
                    assigned_by=assignment.assigned_by,
                    previous_baseline_id=existing.baseline_id,
                    source_kind=assignment.source_kind,
                    previous_source_kind=existing.source_kind,
                )
            self.connection.execute(
                "INSERT INTO p6_baseline_role_assignment_history "
                "(tenant_id,project_id,project_revision,role,baseline_id,"
                "previous_baseline_id,assigned_at,assigned_by,action,source_kind,"
                "previous_source_kind) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    scope.tenant_id,
                    scope.project_id,
                    scope.project_revision,
                    stored.role,
                    stored.baseline_id,
                    stored.previous_baseline_id,
                    stored.assigned_at,
                    stored.assigned_by,
                    action,
                    stored.source_kind,
                    stored.previous_source_kind,
                ),
            )
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "23503":
                raise P6BaselineAssignmentError(
                    "BASELINE_ROLE_BASELINE_REQUIRED"
                ) from exc
            raise
        return stored, existing is not None

    def get(
        self, scope: BackendScope, role: str
    ) -> P6BaselineRoleAssignment | None:
        scope.validate()
        role = require_baseline_role(role)
        row = self.connection.execute(
            "SELECT role,baseline_id,assigned_at,assigned_by,"
            "previous_baseline_id,project_revision,source_kind,previous_source_kind "
            "FROM p6_baseline_role_assignment "
            "WHERE tenant_id=%s AND project_id=%s AND role=%s",
            (scope.tenant_id, scope.project_id, role),
        ).fetchone()
        if row is None:
            return None
        return _from_row(scope, row, revision_column=5)

    def list(
        self, scope: BackendScope
    ) -> tuple[P6BaselineRoleAssignment, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT role,baseline_id,assigned_at,assigned_by,"
            "previous_baseline_id,project_revision,source_kind,previous_source_kind "
            "FROM p6_baseline_role_assignment "
            "WHERE tenant_id=%s AND project_id=%s",
            (scope.tenant_id, scope.project_id),
        ).fetchall()
        return _ordered(
            _from_row(scope, row, revision_column=5) for row in rows
        )

    def history(
        self, scope: BackendScope, role: str
    ) -> tuple[P6BaselineRoleAssignment, ...]:
        scope.validate()
        role = require_baseline_role(role)
        rows = self.connection.execute(
            "SELECT role,baseline_id,assigned_at,assigned_by,"
            "previous_baseline_id,project_revision,source_kind,previous_source_kind "
            "FROM p6_baseline_role_assignment_history "
            "WHERE tenant_id=%s AND project_id=%s AND role=%s "
            "ORDER BY history_sequence",
            (scope.tenant_id, scope.project_id, role),
        ).fetchall()
        return tuple(
            _from_row(scope, row, revision_column=5) for row in rows
        )


@dataclass(frozen=True)
class P6BaselineRoleSummaryEntry:
    """One filled slot, resolved to what it points at.

    A CURRENT_PROJECT slot has no snapshot behind it, so ``baseline`` and ``activity_count`` are
    ``None``: the dialog names the live project instead of inventing a baseline row to show.
    """

    role: str
    assignment: P6BaselineRoleAssignment
    baseline: P6Baseline | None
    activity_count: int | None
    source_kind: str = BASELINE_SOURCE_BASELINE

    def to_payload(self) -> dict[str, object]:
        current = self.source_kind == BASELINE_SOURCE_CURRENT_PROJECT
        baseline = self.baseline
        return {
            "role": self.role,
            "source_kind": self.source_kind,
            "baseline_id": None if current or baseline is None else baseline.baseline_id,
            "name": None if current or baseline is None else baseline.name,
            "baseline_type": None if current or baseline is None else baseline.baseline_type,
            "source_revision": None if current or baseline is None else baseline.source_revision,
            "created_at": None if current or baseline is None else baseline.created_at,
            "activity_count": None if current else self.activity_count,
            "assigned_at": self.assignment.assigned_at,
            "assigned_by": self.assignment.assigned_by,
        }


@dataclass(frozen=True)
class P6BaselineRoleSummary:
    """The live project-summary baseline fields resolved from assignments."""

    scope: BackendScope
    entries: tuple[P6BaselineRoleSummaryEntry, ...]

    def by_role(self) -> dict[str, P6BaselineRoleSummaryEntry]:
        return {entry.role: entry for entry in self.entries}

    def to_payload(self) -> dict[str, object]:
        by_role = self.by_role()
        return {
            "scope": {
                "tenant_id": self.scope.tenant_id,
                "project_id": self.scope.project_id,
                "project_revision": self.scope.project_revision,
            },
            "roles": {
                role: (
                    None
                    if role not in by_role
                    else by_role[role].to_payload()
                )
                for role in BASELINE_ROLES
            },
            "assigned_roles": [
                role for role in BASELINE_ROLES if role in by_role
            ],
            "unassigned_roles": [
                role for role in BASELINE_ROLES if role not in by_role
            ],
        }


@dataclass(frozen=True)
class P6BaselineAssignmentService:
    """Assign immutable baseline identities to live summary roles."""

    repository: P6BaselineRoleAssignmentRepository
    baseline_repository: P6BaselineRepository
    baseline_activity_repository: P6BaselineActivityRepository
    transaction_manager: object
    clock: Callable[[], str] | None = None

    def _now(self) -> str:
        if self.clock is not None:
            return self.clock()
        return datetime.now().astimezone().isoformat()

    def assign(
        self,
        scope: BackendScope,
        role: str,
        baseline_id: str | None,
        *,
        assigned_by: str,
        replace: bool = False,
        source_kind: str = BASELINE_SOURCE_BASELINE,
    ) -> tuple[P6BaselineRoleAssignment, bool]:
        """Fill one summary slot, either with a stored snapshot or with the live project.

        Help's Project Baseline field is the only slot that offers "select the current project"
        (ch. 11 printed p. 11 of 31), so ``CURRENT_PROJECT`` is refused for the comparison roles by
        ``P6BaselineRoleAssignment.validate``. A ``BASELINE`` slot is checked against the snapshot
        register before it is stored, which is also where a stale project revision surfaces as
        ``REVISION_CONFLICT``; a ``CURRENT_PROJECT`` slot has no snapshot to check, and its
        revision guard is the repository's own row comparison.
        """
        scope.validate()
        role = require_baseline_role(role)
        source_kind = require_baseline_source(source_kind)
        _identifier(assigned_by, "INVALID_ASSIGNED_BY")
        with self.transaction_manager.transaction():
            if source_kind == BASELINE_SOURCE_BASELINE:
                _identifier(baseline_id, "INVALID_BASELINE_ID")
                try:
                    baseline = self.baseline_repository.get(scope, baseline_id)
                except P6BaselinePersistenceError as exc:
                    if str(exc) == "REVISION_CONFLICT":
                        raise P6BaselineAssignmentError("REVISION_CONFLICT") from exc
                    raise
                if baseline is None:
                    raise P6BaselineAssignmentError("BASELINE_NOT_FOUND")
            else:
                baseline_id = None
            assignment = P6BaselineRoleAssignment(
                scope=scope,
                role=role,
                baseline_id=baseline_id,
                assigned_at=self._now(),
                assigned_by=assigned_by,
                source_kind=source_kind,
            )
            return self.repository.assign(assignment, replace=replace)

    def read(
        self, scope: BackendScope, role: str
    ) -> P6BaselineRoleAssignment | None:
        scope.validate()
        role = require_baseline_role(role)
        with self.transaction_manager.transaction():
            return self.repository.get(scope, role)

    def history(
        self, scope: BackendScope, role: str
    ) -> tuple[P6BaselineRoleAssignment, ...]:
        scope.validate()
        role = require_baseline_role(role)
        with self.transaction_manager.transaction():
            return self.repository.history(scope, role)

    def summary(self, scope: BackendScope) -> P6BaselineRoleSummary:
        scope.validate()
        with self.transaction_manager.transaction():
            entries: list[P6BaselineRoleSummaryEntry] = []
            for assignment in self.repository.list(scope):
                if assignment.source_kind == BASELINE_SOURCE_CURRENT_PROJECT:
                    entries.append(
                        P6BaselineRoleSummaryEntry(
                            role=assignment.role,
                            assignment=assignment,
                            baseline=None,
                            activity_count=None,
                            source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
                        )
                    )
                    continue
                baseline = self.baseline_repository.get(
                    scope, assignment.baseline_id
                )
                if baseline is None:
                    raise P6BaselineAssignmentError(
                        "BASELINE_SUMMARY_BASELINE_MISSING:"
                        + assignment.role
                    )
                activities = self.baseline_activity_repository.list(
                    scope, assignment.baseline_id
                )
                entries.append(
                    P6BaselineRoleSummaryEntry(
                        role=assignment.role,
                        assignment=assignment,
                        baseline=baseline,
                        activity_count=len(activities),
                    )
                )
            return P6BaselineRoleSummary(scope=scope, entries=tuple(entries))

    def project_baseline_source(self, scope: BackendScope) -> dict[str, Any] | None:
        """The Project Baseline field's value, in the shape a summarization run consumes.

        Help's "Select a baseline for summarization" ends with the run honouring that field, and
        Tools > Summarize is the only command that rolls baseline data, so the rollup asks this
        service rather than reading the slot table directly. ``None`` means nothing is assigned:
        the run then writes no baseline rows and says so, instead of rolling an arbitrary snapshot
        or the current data under a baseline label.
        """
        assignment = self.read(scope, BASELINE_ROLE_PROJECT)
        if assignment is None:
            return None
        return {
            "kind": assignment.source_kind,
            "baseline_id": assignment.baseline_id,
            "assigned_at": assignment.assigned_at,
            "assigned_by": assignment.assigned_by,
        }


__all__ = [
    "BASELINE_ASSIGNMENT_ACTION_ASSIGN",
    "BASELINE_ASSIGNMENT_ACTION_REASSIGN",
    "BASELINE_CURRENT_SOURCE_ROLES",
    "BASELINE_ROLES",
    "BASELINE_ROLE_PRIMARY",
    "BASELINE_ROLE_PROJECT",
    "BASELINE_ROLE_SECONDARY",
    "BASELINE_ROLE_TERTIARY",
    "BASELINE_SOURCES",
    "BASELINE_SOURCE_BASELINE",
    "BASELINE_SOURCE_CURRENT_PROJECT",
    "P6BaselineAssignmentError",
    "P6BaselineAssignmentService",
    "P6BaselineRoleAssignment",
    "P6BaselineRoleAssignmentRepository",
    "P6BaselineRoleSummary",
    "P6BaselineRoleSummaryEntry",
    "PostgresP6BaselineRoleAssignmentRepository",
    "SQLiteP6BaselineRoleAssignmentRepository",
    "require_baseline_role",
    "require_baseline_source",
]
