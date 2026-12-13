from __future__ import annotations

import sqlite3
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION


class P6ResourceAssignmentPersistenceError(ValueError):
    """Raised when resource-assignment persistence data is invalid or conflicts."""


# The 'Edit Future Periods' box (Administration Guide G57530-01 as quoted by
# G57535-02 PDF p. 492) is worded "enter, modify, and delete future period
# assignment values in the Planned Units and Remaining (Early) Units fields of the
# Resource Usage Spreadsheet". Enter and modify need to know whether the stored
# bucket is the user's own, so a bucket records where it came from: a reference
# file or a schedule spread writes IMPORTED, the spreadsheet's planning write sets
# MANUAL, and only a MANUAL bucket keeps its identity through an edit.
ASSIGNMENT_PERIOD_ORIGINS = frozenset({"IMPORTED", "MANUAL"})

# Shared read list: every period SELECT returns these columns in this order, and
# ``_period_from_row`` indexes them accordingly.
_ASSIGNMENT_PERIOD_COLUMNS = (
    "project_revision,assignment_id,activity_id,resource_id,period_start,units,cost,"
    "remaining_units,remaining_cost,origin"
)


@dataclass(frozen=True)
class P6ResourceAssignment:
    scope: BackendScope
    assignment_id: str
    activity_id: str
    resource_id: str
    role_id: str | None = None
    units: Decimal | None = None
    actual_units: Decimal | None = None
    remaining_units: Decimal | None = None
    planned_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    remaining_cost: Decimal | None = None
    unit: str | None = None
    currency: str | None = None
    calendar_id: str | None = None
    note: str | None = None
    calendar_version: str | None = None
    # Legacy rows remain unresolved; never infer an assignment's driving role.
    is_driving: bool | None = None
    # Assignment Units/Time is distinct from resource Max Units/Time.
    units_per_time: Decimal | None = None
    units_per_time_period: str | None = None
    hours_per_units_time_period: Decimal | None = None

    def validate(self) -> None:
        self.scope.validate()
        if self.is_driving is not None and not isinstance(self.is_driving, bool):
            raise P6ResourceAssignmentPersistenceError("INVALID_IS_DRIVING")
        rate_fields = (
            self.units_per_time,
            self.units_per_time_period,
            self.hours_per_units_time_period,
        )
        if any(value is not None for value in rate_fields) and not all(
            value is not None for value in rate_fields
        ):
            raise P6ResourceAssignmentPersistenceError("INCOMPLETE_ASSIGNMENT_UNITS_PER_TIME")
        if self.units_per_time is not None:
            if (
                not isinstance(self.units_per_time, Decimal)
                or not self.units_per_time.is_finite()
                or self.units_per_time <= 0
            ):
                raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_UNITS_PER_TIME")
            if self.units_per_time_period not in {"hour", "day", "week", "month", "year"}:
                raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_UNITS_PER_TIME_PERIOD")
            if (
                not isinstance(self.hours_per_units_time_period, Decimal)
                or not self.hours_per_units_time_period.is_finite()
                or self.hours_per_units_time_period <= 0
            ):
                raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_UNITS_PER_TIME_CONVERSION")
        if not 0 <= self.scope.project_revision <= MAX_SAFE_REVISION:
            raise P6ResourceAssignmentPersistenceError("INVALID_PROJECT_REVISION")
        for value, code in (
            (self.assignment_id, "ASSIGNMENT_ID"),
            (self.activity_id, "ACTIVITY_ID"),
            (self.resource_id, "RESOURCE_ID"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise P6ResourceAssignmentPersistenceError(f"INVALID_{code}")
        for value, code in (
            (self.role_id, "ROLE_ID"),
            (self.unit, "UNIT"),
            (self.currency, "CURRENCY"),
            (self.calendar_id, "CALENDAR_ID"),
            (self.note, "NOTE"),
            (self.calendar_version, "CALENDAR_VERSION"),
        ):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise P6ResourceAssignmentPersistenceError(f"INVALID_{code}")
        if self.calendar_version is not None and self.calendar_id is None:
            raise P6ResourceAssignmentPersistenceError("CALENDAR_VERSION_REQUIRES_CALENDAR_ID")
        for value, code in (
            (self.units, "UNITS"),
            (self.actual_units, "ACTUAL_UNITS"),
            (self.remaining_units, "REMAINING_UNITS"),
            (self.planned_cost, "PLANNED_COST"),
            (self.actual_cost, "ACTUAL_COST"),
            (self.remaining_cost, "REMAINING_COST"),
        ):
            if value is not None and (not isinstance(value, Decimal) or not value.is_finite()):
                raise P6ResourceAssignmentPersistenceError(f"INVALID_{code}")


class P6ResourceAssignmentRepository(Protocol):
    def upsert(self, assignment: P6ResourceAssignment) -> P6ResourceAssignment: ...
    def record_progress_units(
        self,
        scope: BackendScope,
        assignment_id: str,
        *,
        actual_units: Decimal | None = None,
        remaining_units: Decimal | None = None,
    ) -> P6ResourceAssignment: ...
    def get(self, scope: BackendScope, assignment_id: str) -> P6ResourceAssignment | None: ...
    def list(
        self,
        scope: BackendScope,
        activity_id: str | None = None,
        resource_id: str | None = None,
    ) -> tuple[P6ResourceAssignment, ...]: ...


def _progress_units_update(
    current: P6ResourceAssignment,
    actual_units: Decimal | None,
    remaining_units: Decimal | None,
) -> P6ResourceAssignment:
    """Build the row a progress write is allowed to store, or refuse.

    Only the two progress numbers move. Planned units, cost, identity and calendar fields come
    from the stored row unchanged, so a caller cannot widen this into a general update, and the
    rebuilt row goes through the same ``validate`` every stored row must satisfy.
    """

    if actual_units is None and remaining_units is None:
        raise P6ResourceAssignmentPersistenceError("INVALID_PROGRESS_UNITS")
    for value, code in (
        (actual_units, "ACTUAL_UNITS"),
        (remaining_units, "REMAINING_UNITS"),
    ):
        if value is None:
            continue
        if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
            raise P6ResourceAssignmentPersistenceError(f"INVALID_{code}")
    rebuilt = replace(
        current,
        actual_units=current.actual_units if actual_units is None else actual_units,
        remaining_units=current.remaining_units if remaining_units is None else remaining_units,
    )
    rebuilt.validate()
    return rebuilt


def _payload(a: P6ResourceAssignment) -> tuple[object, ...]:
    return (
        a.activity_id, a.resource_id, a.role_id,
        None if a.units is None else str(a.units),
        None if a.actual_units is None else str(a.actual_units),
        None if a.remaining_units is None else str(a.remaining_units),
        None if a.planned_cost is None else str(a.planned_cost),
        None if a.actual_cost is None else str(a.actual_cost),
        None if a.remaining_cost is None else str(a.remaining_cost),
        a.unit, a.currency, a.calendar_id, a.note, a.calendar_version, a.is_driving,
        None if a.units_per_time is None else str(a.units_per_time),
        a.units_per_time_period,
        None if a.hours_per_units_time_period is None else str(a.hours_per_units_time_period),
    )


def _from_row(scope: BackendScope, row: tuple[object, ...]) -> P6ResourceAssignment:
    try:
        result = P6ResourceAssignment(
            scope, str(row[1]), str(row[2]), str(row[3]),
            None if row[4] is None else str(row[4]),
            None if row[5] is None else Decimal(str(row[5])),
            None if row[6] is None else Decimal(str(row[6])),
            None if row[7] is None else Decimal(str(row[7])),
            None if row[8] is None else Decimal(str(row[8])),
            None if row[9] is None else Decimal(str(row[9])),
            None if row[10] is None else Decimal(str(row[10])),
            None if row[11] is None else str(row[11]),
            None if row[12] is None else str(row[12]),
            None if row[13] is None else str(row[13]),
            None if row[14] is None else str(row[14]),
            None if row[15] is None else str(row[15]),
            None if row[16] is None else bool(row[16]),
            None if row[17] is None else Decimal(str(row[17])),
            None if row[18] is None else str(row[18]),
            None if row[19] is None else Decimal(str(row[19])),
        )
        result.validate()
        return result
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise P6ResourceAssignmentPersistenceError(
            "INVALID_STORED_RESOURCE_ASSIGNMENT"
        ) from exc


class SQLiteP6ResourceAssignmentRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS p6_resource_assignment (
              tenant_id TEXT NOT NULL,
              project_id TEXT NOT NULL,
              project_revision INTEGER NOT NULL,
              assignment_id TEXT NOT NULL,
              activity_id TEXT NOT NULL,
              resource_id TEXT NOT NULL,
              role_id TEXT,
              units TEXT,
              actual_units TEXT,
              remaining_units TEXT,
              planned_cost TEXT,
              actual_cost TEXT,
              remaining_cost TEXT,
              unit TEXT,
              currency TEXT,
              calendar_id TEXT,
              note TEXT,
              calendar_version TEXT,
              is_driving INTEGER CHECK (is_driving IS NULL OR is_driving IN (0,1)),
              units_per_time TEXT,
              units_per_time_period TEXT,
              hours_per_units_time_period TEXT,
              PRIMARY KEY (tenant_id, project_id, assignment_id)
            )"""
        )
        columns = {row[1] for row in self.connection.execute("PRAGMA table_info(p6_resource_assignment)").fetchall()}
        if "calendar_version" not in columns:
            self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN calendar_version TEXT")
        if "is_driving" not in columns:
            self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN is_driving INTEGER CHECK (is_driving IS NULL OR is_driving IN (0,1))")
        if "units_per_time" not in columns:
            self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN units_per_time TEXT")
        if "units_per_time_period" not in columns:
            self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN units_per_time_period TEXT")
        if "hours_per_units_time_period" not in columns:
            self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN hours_per_units_time_period TEXT")
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS idx_p6_resource_assignment_scope
            ON p6_resource_assignment
            (tenant_id, project_id, project_revision, activity_id, resource_id, assignment_id)"""
        )
        self.connection.commit()

    def upsert(self, assignment: P6ResourceAssignment) -> P6ResourceAssignment:
        assignment.validate()
        row = self.connection.execute(
            "SELECT project_revision,activity_id,resource_id,role_id,units,actual_units,"
            "remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period "
            "FROM p6_resource_assignment WHERE tenant_id=? AND project_id=? AND assignment_id=?",
            (assignment.scope.tenant_id, assignment.scope.project_id, assignment.assignment_id),
        ).fetchone()
        if row is not None:
            if int(row[0]) != assignment.scope.project_revision:
                raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
            if tuple(row[1:]) != _payload(assignment):
                raise P6ResourceAssignmentPersistenceError("IMMUTABLE_RESOURCE_ASSIGNMENT")
            return assignment
        self.connection.execute(
            "INSERT INTO p6_resource_assignment "
            "(tenant_id,project_id,project_revision,assignment_id,activity_id,resource_id,role_id,"
            "units,actual_units,remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                assignment.scope.tenant_id, assignment.scope.project_id,
                assignment.scope.project_revision, assignment.assignment_id,
                assignment.activity_id, assignment.resource_id, assignment.role_id,
                None if assignment.units is None else str(assignment.units),
                None if assignment.actual_units is None else str(assignment.actual_units),
                None if assignment.remaining_units is None else str(assignment.remaining_units),
                None if assignment.planned_cost is None else str(assignment.planned_cost),
                None if assignment.actual_cost is None else str(assignment.actual_cost),
                None if assignment.remaining_cost is None else str(assignment.remaining_cost),
                assignment.unit, assignment.currency, assignment.calendar_id, assignment.note, assignment.calendar_version,
                assignment.is_driving,
                None if assignment.units_per_time is None else str(assignment.units_per_time),
                assignment.units_per_time_period,
                None if assignment.hours_per_units_time_period is None else str(assignment.hours_per_units_time_period),
            ),
        )
        return assignment

    def record_progress_units(
        self,
        scope: BackendScope,
        assignment_id: str,
        *,
        actual_units: Decimal | None = None,
        remaining_units: Decimal | None = None,
    ) -> P6ResourceAssignment:
        """Move only Actual Units / Remaining Units onto a stored assignment.

        ``upsert`` above keeps an existing assignment byte-identical, which is right for the plan
        side of the row and wrong for progress: Tools > Update Progress has to move these two
        numbers. The caller owns the transaction, exactly as with ``upsert``.
        """

        current = self.get(scope, assignment_id)
        if current is None:
            raise P6ResourceAssignmentPersistenceError("RESOURCE_ASSIGNMENT_NOT_FOUND")
        rebuilt = _progress_units_update(current, actual_units, remaining_units)
        cursor = self.connection.execute(
            "UPDATE p6_resource_assignment SET actual_units=?, remaining_units=? "
            "WHERE tenant_id=? AND project_id=? AND assignment_id=?",
            (
                None if rebuilt.actual_units is None else str(rebuilt.actual_units),
                None if rebuilt.remaining_units is None else str(rebuilt.remaining_units),
                scope.tenant_id,
                scope.project_id,
                assignment_id,
            ),
        )
        if cursor.rowcount != 1:
            raise P6ResourceAssignmentPersistenceError("RESOURCE_ASSIGNMENT_UPDATE_FAILED")
        return rebuilt

    def get(self, scope: BackendScope, assignment_id: str) -> P6ResourceAssignment | None:
        scope.validate()
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
        row = self.connection.execute(
            "SELECT project_revision,assignment_id,activity_id,resource_id,role_id,units,actual_units,"
            "remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period "
            "FROM p6_resource_assignment WHERE tenant_id=? AND project_id=? AND assignment_id=?",
            (scope.tenant_id, scope.project_id, assignment_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        return _from_row(scope, row)

    def list(
        self, scope: BackendScope, activity_id: str | None = None,
        resource_id: str | None = None,
    ) -> tuple[P6ResourceAssignment, ...]:
        scope.validate()
        query = (
            "SELECT project_revision,assignment_id,activity_id,resource_id,role_id,units,actual_units,"
            "remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period "
            "FROM p6_resource_assignment WHERE tenant_id=? AND project_id=? AND project_revision=?"
        )
        params: tuple[object, ...] = (scope.tenant_id, scope.project_id, scope.project_revision)
        if activity_id is not None:
            if not isinstance(activity_id, str) or not activity_id.strip():
                raise P6ResourceAssignmentPersistenceError("INVALID_ACTIVITY_ID")
            query += " AND activity_id=?"
            params += (activity_id,)
        if resource_id is not None:
            if not isinstance(resource_id, str) or not resource_id.strip():
                raise P6ResourceAssignmentPersistenceError("INVALID_RESOURCE_ID")
            query += " AND resource_id=?"
            params += (resource_id,)
        rows = self.connection.execute(query + " ORDER BY assignment_id", params).fetchall()
        return tuple(_from_row(scope, row) for row in rows)


@dataclass(frozen=True)
class P6ResourceAssignmentApplicationService:
    repository: P6ResourceAssignmentRepository
    transaction_manager: object

    def save(self, assignment: P6ResourceAssignment) -> P6ResourceAssignment:
        assignment.validate()
        with self.transaction_manager.transaction():
            return self.repository.upsert(assignment)

    def read(self, scope: BackendScope, assignment_id: str) -> P6ResourceAssignment | None:
        with self.transaction_manager.transaction():
            return self.repository.get(scope, assignment_id)

    def list(
        self, scope: BackendScope, activity_id: str | None = None,
        resource_id: str | None = None,
    ) -> tuple[P6ResourceAssignment, ...]:
        with self.transaction_manager.transaction():
            return self.repository.list(scope, activity_id, resource_id)


class PostgresP6ResourceAssignmentRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS p6_resource_assignment (
              tenant_id TEXT NOT NULL,
              project_id TEXT NOT NULL,
              project_revision BIGINT NOT NULL,
              assignment_id TEXT NOT NULL,
              activity_id TEXT NOT NULL,
              resource_id TEXT NOT NULL,
              role_id TEXT,
              units TEXT,
              actual_units TEXT,
              remaining_units TEXT,
              planned_cost TEXT,
              actual_cost TEXT,
              remaining_cost TEXT,
              unit TEXT,
              currency TEXT,
              calendar_id TEXT,
              note TEXT,
              calendar_version TEXT,
              is_driving BOOLEAN,
              units_per_time TEXT,
              units_per_time_period TEXT,
              hours_per_units_time_period TEXT,
              PRIMARY KEY (tenant_id, project_id, assignment_id)
            )"""
        )
        self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN IF NOT EXISTS calendar_version TEXT")
        self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN IF NOT EXISTS is_driving BOOLEAN")
        self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN IF NOT EXISTS units_per_time TEXT")
        self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN IF NOT EXISTS units_per_time_period TEXT")
        self.connection.execute("ALTER TABLE p6_resource_assignment ADD COLUMN IF NOT EXISTS hours_per_units_time_period TEXT")
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS idx_p6_resource_assignment_scope
            ON p6_resource_assignment
            (tenant_id, project_id, project_revision, activity_id, resource_id, assignment_id)"""
        )

    def upsert(self, assignment: P6ResourceAssignment) -> P6ResourceAssignment:
        assignment.validate()
        row = self.connection.execute(
            "SELECT project_revision,activity_id,resource_id,role_id,units,actual_units,"
            "remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period "
            "FROM p6_resource_assignment WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s",
            (assignment.scope.tenant_id, assignment.scope.project_id, assignment.assignment_id),
        ).fetchone()
        if row is not None:
            if int(row[0]) != assignment.scope.project_revision:
                raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
            if tuple(row[1:]) != _payload(assignment):
                raise P6ResourceAssignmentPersistenceError("IMMUTABLE_RESOURCE_ASSIGNMENT")
            return assignment
        inserted = self.connection.execute(
            "INSERT INTO p6_resource_assignment "
            "(tenant_id,project_id,project_revision,assignment_id,activity_id,resource_id,role_id,"
            "units,actual_units,remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id,project_id,assignment_id) DO NOTHING "
            "RETURNING tenant_id",
            (
                assignment.scope.tenant_id, assignment.scope.project_id,
                assignment.scope.project_revision, assignment.assignment_id,
                assignment.activity_id, assignment.resource_id, assignment.role_id,
                None if assignment.units is None else str(assignment.units),
                None if assignment.actual_units is None else str(assignment.actual_units),
                None if assignment.remaining_units is None else str(assignment.remaining_units),
                None if assignment.planned_cost is None else str(assignment.planned_cost),
                None if assignment.actual_cost is None else str(assignment.actual_cost),
                None if assignment.remaining_cost is None else str(assignment.remaining_cost),
                assignment.unit, assignment.currency, assignment.calendar_id, assignment.note, assignment.calendar_version,
                assignment.is_driving,
                None if assignment.units_per_time is None else str(assignment.units_per_time),
                assignment.units_per_time_period,
                None if assignment.hours_per_units_time_period is None else str(assignment.hours_per_units_time_period),
            ),
        )
        if inserted.fetchone() is not None:
            return assignment
        row = self.connection.execute(
            "SELECT project_revision,activity_id,resource_id,role_id,units,actual_units,"
            "remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period "
            "FROM p6_resource_assignment "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s",
            (assignment.scope.tenant_id, assignment.scope.project_id, assignment.assignment_id),
        ).fetchone()
        if row is None:
            raise P6ResourceAssignmentPersistenceError("RESOURCE_ASSIGNMENT_INSERT_FAILED")
        if int(row[0]) != assignment.scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        if tuple(row[1:]) != _payload(assignment):
            raise P6ResourceAssignmentPersistenceError("IMMUTABLE_RESOURCE_ASSIGNMENT")
        return assignment

    def record_progress_units(
        self,
        scope: BackendScope,
        assignment_id: str,
        *,
        actual_units: Decimal | None = None,
        remaining_units: Decimal | None = None,
    ) -> P6ResourceAssignment:
        """The same narrow progress write as the SQLite side, placeholders aside."""

        current = self.get(scope, assignment_id)
        if current is None:
            raise P6ResourceAssignmentPersistenceError("RESOURCE_ASSIGNMENT_NOT_FOUND")
        rebuilt = _progress_units_update(current, actual_units, remaining_units)
        cursor = self.connection.execute(
            "UPDATE p6_resource_assignment SET actual_units=%s, remaining_units=%s "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s",
            (
                None if rebuilt.actual_units is None else str(rebuilt.actual_units),
                None if rebuilt.remaining_units is None else str(rebuilt.remaining_units),
                scope.tenant_id,
                scope.project_id,
                assignment_id,
            ),
        )
        if getattr(cursor, "rowcount", 1) != 1:
            raise P6ResourceAssignmentPersistenceError("RESOURCE_ASSIGNMENT_UPDATE_FAILED")
        return rebuilt

    def get(self, scope: BackendScope, assignment_id: str) -> P6ResourceAssignment | None:
        scope.validate()
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
        row = self.connection.execute(
            "SELECT project_revision,assignment_id,activity_id,resource_id,role_id,units,actual_units,"
            "remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period "
            "FROM p6_resource_assignment WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s",
            (scope.tenant_id, scope.project_id, assignment_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        return _from_row(scope, row)

    def list(
        self, scope: BackendScope, activity_id: str | None = None,
        resource_id: str | None = None,
    ) -> tuple[P6ResourceAssignment, ...]:
        scope.validate()
        query = (
            "SELECT project_revision,assignment_id,activity_id,resource_id,role_id,units,actual_units,"
            "remaining_units,planned_cost,actual_cost,remaining_cost,unit,currency,calendar_id,note,calendar_version,is_driving,units_per_time,units_per_time_period,hours_per_units_time_period "
            "FROM p6_resource_assignment WHERE tenant_id=%s AND project_id=%s AND project_revision=%s"
        )
        params: tuple[object, ...] = (scope.tenant_id, scope.project_id, scope.project_revision)
        if activity_id is not None:
            if not isinstance(activity_id, str) or not activity_id.strip():
                raise P6ResourceAssignmentPersistenceError("INVALID_ACTIVITY_ID")
            query += " AND activity_id=%s"
            params += (activity_id,)
        if resource_id is not None:
            if not isinstance(resource_id, str) or not resource_id.strip():
                raise P6ResourceAssignmentPersistenceError("INVALID_RESOURCE_ID")
            query += " AND resource_id=%s"
            params += (resource_id,)
        rows = self.connection.execute(query + " ORDER BY assignment_id", params).fetchall()
        return tuple(_from_row(scope, row) for row in rows)


@dataclass(frozen=True)
class P6ResourceAssignmentPeriodValue:
    """Immutable time-phased value owned by one resource assignment.

    ``units``/``cost`` are the bucket's Planned series, which is what the
    schedule composer and the reference importer have always written. The
    Remaining (Early) series of Help's Resource Usage Spreadsheet (G57535-02
    PDF p. 247, printed p. 53 of 68) is a second pair of columns: an absent
    value means the assignment carries no separately planned remaining for
    that bucket, which the read model reports as absent rather than as zero.

    ``origin`` separates a bucket that arrived from a reference file or a
    schedule spread from one a user typed in the spreadsheet. The typed bucket
    is editable and deletable (the 'Edit Future Periods' box, PDF p. 492, is
    worded "enter, modify, and delete"); a stored bucket the user never typed
    keeps the immutability rule that protected re-imports.
    """

    scope: BackendScope
    assignment_id: str
    activity_id: str
    resource_id: str
    period_start: str
    units: Decimal
    cost: Decimal
    remaining_units: Decimal | None = None
    remaining_cost: Decimal | None = None
    origin: str = "IMPORTED"

    def validate(self) -> None:
        self.scope.validate()
        if not 0 <= self.scope.project_revision <= MAX_SAFE_REVISION:
            raise P6ResourceAssignmentPersistenceError("INVALID_PROJECT_REVISION")
        for value, code in (
            (self.assignment_id, "ASSIGNMENT_ID"),
            (self.activity_id, "ACTIVITY_ID"),
            (self.resource_id, "RESOURCE_ID"),
            (self.period_start, "PERIOD_START"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise P6ResourceAssignmentPersistenceError(f"INVALID_{code}")
        for value, code in ((self.units, "UNITS"), (self.cost, "COST")):
            if not isinstance(value, Decimal) or not value.is_finite():
                raise P6ResourceAssignmentPersistenceError(f"INVALID_{code}")
        if self.origin not in ASSIGNMENT_PERIOD_ORIGINS:
            raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_PERIOD_ORIGIN")
        for value, code in (
            (self.remaining_units, "REMAINING_UNITS"),
            (self.remaining_cost, "REMAINING_COST"),
        ):
            if value is None:
                continue
            if not isinstance(value, Decimal) or not value.is_finite():
                raise P6ResourceAssignmentPersistenceError(f"INVALID_{code}")
        if self.remaining_cost is not None and self.remaining_units is None:
            raise P6ResourceAssignmentPersistenceError("INCOMPLETE_ASSIGNMENT_PERIOD_REMAINING")


class P6ResourceAssignmentPeriodRepository(Protocol):
    def upsert(self, value: P6ResourceAssignmentPeriodValue) -> P6ResourceAssignmentPeriodValue: ...
    def get(
        self, scope: BackendScope, assignment_id: str, period_start: str
    ) -> P6ResourceAssignmentPeriodValue | None: ...
    def list(
        self, scope: BackendScope, assignment_id: str | None = None
    ) -> tuple[P6ResourceAssignmentPeriodValue, ...]: ...
    def delete(self, scope: BackendScope, assignment_id: str, period_start: str) -> bool: ...


def _period_key(value: P6ResourceAssignmentPeriodValue) -> tuple[object, ...]:
    return (
        value.scope.tenant_id,
        value.scope.project_id,
        value.assignment_id,
        value.period_start,
    )


def _period_payload(value: P6ResourceAssignmentPeriodValue) -> tuple[object, ...]:
    return (
        value.activity_id,
        value.resource_id,
        str(value.units),
        str(value.cost),
        _optional_decimal_text(value.remaining_units),
        _optional_decimal_text(value.remaining_cost),
        value.origin,
    )


def _optional_decimal_text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _stored_decimal_or_none(value: object) -> Decimal | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return Decimal(str(value))


def _stored_period_payload(row: tuple[object, ...]) -> tuple[object, ...]:
    """The writable columns of a stored row, in ``_period_payload``'s order."""

    return (row[2], row[3], row[5], row[6], row[7], row[8], row[9])


def _resolve_period_update(
    stored_origin: object,
    stored_payload: tuple[object, ...],
    incoming: P6ResourceAssignmentPeriodValue,
) -> bool:
    """Decide what an existing bucket means for the value being written.

    ``True`` asks the caller to update the row: a typed bucket is editable and
    re-typing it is the whole point of the 'Edit Future Periods' box (PDF p.
    492), and the first edit of an untouched bucket adopts it so that the
    spreadsheet can show the user's own number over the spread it replaces.
    ``False`` means the stored row already says the same thing and nothing is
    written. Anything else - a re-import whose file disagrees with a typed
    bucket, or a second import that changes a stored spread - refuses loudly
    rather than silently rewriting the project.
    """

    incoming_payload = _period_payload(incoming)
    if stored_payload == incoming_payload:
        return False
    if incoming.origin == "MANUAL":
        return True
    if stored_origin == "MANUAL":
        # The file disagrees with a bucket the user typed. Rewriting the typed
        # number silently would undo work the spreadsheet recorded, so this
        # refuses on the same code the pre-existing rule used.
        raise P6ResourceAssignmentPersistenceError(
            "IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"
        )
    raise P6ResourceAssignmentPersistenceError(
        "IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"
    )


def _period_from_row(
    scope: BackendScope, row: tuple[object, ...]
) -> P6ResourceAssignmentPeriodValue:
    try:
        result = P6ResourceAssignmentPeriodValue(
            scope=scope,
            assignment_id=str(row[1]),
            activity_id=str(row[2]),
            resource_id=str(row[3]),
            period_start=str(row[4]),
            units=Decimal(str(row[5])),
            cost=Decimal(str(row[6])),
            remaining_units=_stored_decimal_or_none(row[7]),
            remaining_cost=_stored_decimal_or_none(row[8]),
            origin=str(row[9]) if len(row) > 9 and row[9] else "IMPORTED",
        )
        result.validate()
        return result
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise P6ResourceAssignmentPersistenceError(
            "INVALID_STORED_RESOURCE_ASSIGNMENT_PERIOD_VALUE"
        ) from exc


class SQLiteP6ResourceAssignmentPeriodRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS p6_resource_assignment_period_value (
              tenant_id TEXT NOT NULL,
              project_id TEXT NOT NULL,
              project_revision INTEGER NOT NULL,
              assignment_id TEXT NOT NULL,
              activity_id TEXT NOT NULL,
              resource_id TEXT NOT NULL,
              period_start TEXT NOT NULL,
              units TEXT NOT NULL,
              cost TEXT NOT NULL,
              remaining_units TEXT,
              remaining_cost TEXT,
              origin TEXT NOT NULL DEFAULT 'IMPORTED',
              PRIMARY KEY (tenant_id, project_id, assignment_id, period_start)
            )"""
        )
        columns = {
            str(row[1])
            for row in self.connection.execute(
                "PRAGMA table_info(p6_resource_assignment_period_value)"
            ).fetchall()
        }
        if "remaining_units" not in columns:
            self.connection.execute(
                "ALTER TABLE p6_resource_assignment_period_value ADD COLUMN remaining_units TEXT"
            )
        if "remaining_cost" not in columns:
            self.connection.execute(
                "ALTER TABLE p6_resource_assignment_period_value ADD COLUMN remaining_cost TEXT"
            )
        if "origin" not in columns:
            self.connection.execute(
                "ALTER TABLE p6_resource_assignment_period_value "
                "ADD COLUMN origin TEXT NOT NULL DEFAULT 'IMPORTED'"
            )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS idx_p6_resource_assignment_period_scope
            ON p6_resource_assignment_period_value
            (tenant_id, project_id, project_revision, activity_id, resource_id, period_start)"""
        )
        self.connection.commit()

    def upsert(self, value: P6ResourceAssignmentPeriodValue) -> P6ResourceAssignmentPeriodValue:
        value.validate()
        row = self.connection.execute(
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=? AND project_id=? AND assignment_id=? AND period_start=?",
            _period_key(value),
        ).fetchone()
        if row is not None:
            if int(row[0]) != value.scope.project_revision:
                raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
            if _resolve_period_update(row[9], _stored_period_payload(row), value):
                self.connection.execute(
                    "UPDATE p6_resource_assignment_period_value "
                    "SET activity_id=?,resource_id=?,units=?,cost=?,remaining_units=?,"
                    "remaining_cost=?,origin=? "
                    "WHERE tenant_id=? AND project_id=? AND assignment_id=? AND period_start=?",
                    (
                        value.activity_id,
                        value.resource_id,
                        str(value.units),
                        str(value.cost),
                        _optional_decimal_text(value.remaining_units),
                        _optional_decimal_text(value.remaining_cost),
                        value.origin,
                        *_period_key(value),
                    ),
                )
            return value
        self.connection.execute(
            "INSERT INTO p6_resource_assignment_period_value "
            "(tenant_id,project_id,project_revision,assignment_id,activity_id,resource_id,"
            "period_start,units,cost,remaining_units,remaining_cost,origin) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                value.scope.tenant_id,
                value.scope.project_id,
                value.scope.project_revision,
                value.assignment_id,
                value.activity_id,
                value.resource_id,
                value.period_start,
                str(value.units),
                str(value.cost),
                _optional_decimal_text(value.remaining_units),
                _optional_decimal_text(value.remaining_cost),
                value.origin,
            ),
        )
        return value

    def delete(
        self, scope: BackendScope, assignment_id: str, period_start: str
    ) -> bool:
        scope.validate()
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
        if not isinstance(period_start, str) or not period_start.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_PERIOD_START")
        row = self.connection.execute(
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=? AND project_id=? AND assignment_id=? AND period_start=?",
            (scope.tenant_id, scope.project_id, assignment_id, period_start),
        ).fetchone()
        if row is None:
            return False
        if int(row[0]) != scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        if str(row[9] or "IMPORTED") != "MANUAL":
            # Help's box lets the user delete the future values they entered; a
            # bucket that came from a file or a spread is not the user's to drop
            # from the spreadsheet, and deleting it silently would also delete
            # planned work the schedule still points at.
            raise P6ResourceAssignmentPersistenceError(
                "IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"
            )
        self.connection.execute(
            "DELETE FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=? AND project_id=? AND assignment_id=? AND period_start=?",
            (scope.tenant_id, scope.project_id, assignment_id, period_start),
        )
        return True

    def get(
        self, scope: BackendScope, assignment_id: str, period_start: str
    ) -> P6ResourceAssignmentPeriodValue | None:
        scope.validate()
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
        if not isinstance(period_start, str) or not period_start.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_PERIOD_START")
        row = self.connection.execute(
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=? AND project_id=? AND assignment_id=? AND period_start=?",
            (scope.tenant_id, scope.project_id, assignment_id, period_start),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        return _period_from_row(scope, row)

    def list(
        self, scope: BackendScope, assignment_id: str | None = None
    ) -> tuple[P6ResourceAssignmentPeriodValue, ...]:
        scope.validate()
        query = (
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=? AND project_id=? AND project_revision=?"
        )
        params: tuple[object, ...] = (
            scope.tenant_id,
            scope.project_id,
            scope.project_revision,
        )
        if assignment_id is not None:
            if not isinstance(assignment_id, str) or not assignment_id.strip():
                raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
            query += " AND assignment_id=?"
            params += (assignment_id,)
        rows = self.connection.execute(
            query + " ORDER BY assignment_id,period_start", params
        ).fetchall()
        return tuple(_period_from_row(scope, row) for row in rows)


class PostgresP6ResourceAssignmentPeriodRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS p6_resource_assignment_period_value (
              tenant_id TEXT NOT NULL,
              project_id TEXT NOT NULL,
              project_revision BIGINT NOT NULL,
              assignment_id TEXT NOT NULL,
              activity_id TEXT NOT NULL,
              resource_id TEXT NOT NULL,
              period_start TEXT NOT NULL,
              units TEXT NOT NULL,
              cost TEXT NOT NULL,
              remaining_units TEXT,
              remaining_cost TEXT,
              origin TEXT NOT NULL DEFAULT 'IMPORTED',
              PRIMARY KEY (tenant_id, project_id, assignment_id, period_start)
            )"""
        )
        # A database created before the spreadsheet could edit a bucket has the
        # table without the columns; ADD COLUMN IF NOT EXISTS leaves a fresh one
        # untouched. Existing rows are files and spreads, so they keep IMPORTED.
        for statement in (
            "ALTER TABLE p6_resource_assignment_period_value "
            "ADD COLUMN IF NOT EXISTS remaining_units TEXT",
            "ALTER TABLE p6_resource_assignment_period_value "
            "ADD COLUMN IF NOT EXISTS remaining_cost TEXT",
            "ALTER TABLE p6_resource_assignment_period_value "
            "ADD COLUMN IF NOT EXISTS origin TEXT NOT NULL DEFAULT 'IMPORTED'",
        ):
            self.connection.execute(statement)
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS idx_p6_resource_assignment_period_scope
            ON p6_resource_assignment_period_value
            (tenant_id, project_id, project_revision, activity_id, resource_id, period_start)"""
        )

    def upsert(self, value: P6ResourceAssignmentPeriodValue) -> P6ResourceAssignmentPeriodValue:
        value.validate()
        row = self.connection.execute(
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s AND period_start=%s",
            _period_key(value),
        ).fetchone()
        if row is not None:
            if int(row[0]) != value.scope.project_revision:
                raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
            if _resolve_period_update(row[9], _stored_period_payload(row), value):
                self._update_row(value)
            return value
        inserted = self.connection.execute(
            "INSERT INTO p6_resource_assignment_period_value "
            "(tenant_id,project_id,project_revision,assignment_id,activity_id,resource_id,"
            "period_start,units,cost,remaining_units,remaining_cost,origin) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id,project_id,assignment_id,period_start) DO NOTHING "
            "RETURNING tenant_id",
            (
                value.scope.tenant_id,
                value.scope.project_id,
                value.scope.project_revision,
                value.assignment_id,
                value.activity_id,
                value.resource_id,
                value.period_start,
                str(value.units),
                str(value.cost),
                _optional_decimal_text(value.remaining_units),
                _optional_decimal_text(value.remaining_cost),
                value.origin,
            ),
        )
        if inserted.fetchone() is not None:
            return value
        row = self.connection.execute(
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s AND period_start=%s",
            _period_key(value),
        ).fetchone()
        if row is None:
            raise P6ResourceAssignmentPersistenceError(
                "RESOURCE_ASSIGNMENT_PERIOD_VALUE_INSERT_FAILED"
            )
        if int(row[0]) != value.scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        if _resolve_period_update(row[9], _stored_period_payload(row), value):
            self._update_row(value)
        return value

    def _update_row(self, value: P6ResourceAssignmentPeriodValue) -> None:
        self.connection.execute(
            "UPDATE p6_resource_assignment_period_value "
            "SET activity_id=%s,resource_id=%s,units=%s,cost=%s,remaining_units=%s,"
            "remaining_cost=%s,origin=%s "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s AND period_start=%s",
            (
                value.activity_id,
                value.resource_id,
                str(value.units),
                str(value.cost),
                _optional_decimal_text(value.remaining_units),
                _optional_decimal_text(value.remaining_cost),
                value.origin,
                value.scope.tenant_id,
                value.scope.project_id,
                value.assignment_id,
                value.period_start,
            ),
        )

    def delete(
        self, scope: BackendScope, assignment_id: str, period_start: str
    ) -> bool:
        scope.validate()
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
        if not isinstance(period_start, str) or not period_start.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_PERIOD_START")
        row = self.connection.execute(
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s AND period_start=%s",
            (scope.tenant_id, scope.project_id, assignment_id, period_start),
        ).fetchone()
        if row is None:
            return False
        if int(row[0]) != scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        if str(row[9] or "IMPORTED") != "MANUAL":
            raise P6ResourceAssignmentPersistenceError(
                "IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"
            )
        self.connection.execute(
            "DELETE FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s AND period_start=%s",
            (scope.tenant_id, scope.project_id, assignment_id, period_start),
        )
        return True

    def get(
        self, scope: BackendScope, assignment_id: str, period_start: str
    ) -> P6ResourceAssignmentPeriodValue | None:
        scope.validate()
        if not isinstance(assignment_id, str) or not assignment_id.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
        if not isinstance(period_start, str) or not period_start.strip():
            raise P6ResourceAssignmentPersistenceError("INVALID_PERIOD_START")
        row = self.connection.execute(
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s AND period_start=%s",
            (scope.tenant_id, scope.project_id, assignment_id, period_start),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6ResourceAssignmentPersistenceError("REVISION_CONFLICT")
        return _period_from_row(scope, row)

    def list(
        self, scope: BackendScope, assignment_id: str | None = None
    ) -> tuple[P6ResourceAssignmentPeriodValue, ...]:
        scope.validate()
        query = (
            f"SELECT {_ASSIGNMENT_PERIOD_COLUMNS} "
            "FROM p6_resource_assignment_period_value "
            "WHERE tenant_id=%s AND project_id=%s AND project_revision=%s"
        )
        params: tuple[object, ...] = (
            scope.tenant_id,
            scope.project_id,
            scope.project_revision,
        )
        if assignment_id is not None:
            if not isinstance(assignment_id, str) or not assignment_id.strip():
                raise P6ResourceAssignmentPersistenceError("INVALID_ASSIGNMENT_ID")
            query += " AND assignment_id=%s"
            params += (assignment_id,)
        rows = self.connection.execute(
            query + " ORDER BY assignment_id,period_start", params
        ).fetchall()
        return tuple(_period_from_row(scope, row) for row in rows)


@dataclass(frozen=True)
class P6ResourceAssignmentPeriodApplicationService:
    repository: P6ResourceAssignmentPeriodRepository
    transaction_manager: object

    def save(self, value: P6ResourceAssignmentPeriodValue) -> P6ResourceAssignmentPeriodValue:
        value.validate()
        with self.transaction_manager.transaction():
            return self.repository.upsert(value)

    def read(
        self, scope: BackendScope, assignment_id: str, period_start: str
    ) -> P6ResourceAssignmentPeriodValue | None:
        with self.transaction_manager.transaction():
            return self.repository.get(scope, assignment_id, period_start)

    def list(
        self, scope: BackendScope, assignment_id: str | None = None
    ) -> tuple[P6ResourceAssignmentPeriodValue, ...]:
        with self.transaction_manager.transaction():
            return self.repository.list(scope, assignment_id)

    def remove(self, scope: BackendScope, assignment_id: str, period_start: str) -> bool:
        """Delete one bucket, honouring the origin rule the repository enforces."""

        scope.validate()
        with self.transaction_manager.transaction():
            return self.repository.delete(scope, assignment_id, period_start)


__all__ = [
    "P6ResourceAssignment",
    "P6ResourceAssignmentPeriodApplicationService",
    "P6ResourceAssignmentPeriodRepository",
    "P6ResourceAssignmentPeriodValue",
    "P6ResourceAssignmentApplicationService",
    "P6ResourceAssignmentPersistenceError",
    "P6ResourceAssignmentRepository",
    "PostgresP6ResourceAssignmentRepository",
    "PostgresP6ResourceAssignmentPeriodRepository",
    "SQLiteP6ResourceAssignmentRepository",
    "SQLiteP6ResourceAssignmentPeriodRepository",
]
