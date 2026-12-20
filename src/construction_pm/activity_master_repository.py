from __future__ import annotations

"""Authoritative Activity Master persistence.

This repository owns the schedule Activity entity. P6 child repositories such as
activity steps and period actuals remain dependent records and are not replaced
by this master store.
"""

import math
import sqlite3
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION
from .wbs_master_repository import PostgresWBSMasterRepository, SQLiteWBSMasterRepository
from .scheduling.activity import (
    ActivityDurationType,
    ActivityLevelingPriority,
    ActivityStatus,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)
from .scheduling.time_duration import DurationUnit
from .scheduling.activity_suspend_resume import suspend_resume_violation


class ActivityPersistenceError(ValueError):
    """Raised when an Activity Master record is invalid or conflicts."""


@dataclass(frozen=True)
class ActivityMaster:
    scope: BackendScope
    activity_id: str
    duration_value: Decimal
    duration_unit: DurationUnit
    actual_start: date | datetime | None = None
    record_revision: int = 0
    expected_finish: date | datetime | None = None
    actual_finish: date | datetime | None = None
    remaining_duration: int | None = None
    remaining_start: date | datetime | None = None
    percent_complete: float | None = None
    percent_complete_type: PercentCompleteType = PercentCompleteType.DURATION
    planned_finish: date | datetime | None = None
    leveling_priority: ActivityLevelingPriority = ActivityLevelingPriority.NORMAL
    original_duration: int | None = None
    name: str = ""
    short_name: str | None = None
    activity_type: ActivityType = ActivityType.TASK_DEPENDENT
    status: ActivityStatus = ActivityStatus.NOT_STARTED
    status_code: ActivityStatusCode = ActivityStatusCode.PLANNED
    wbs_id: str | None = None
    duration_type: ActivityDurationType = ActivityDurationType.FIXED_DURATION_UNITS
    cost_account_id: str | None = None
    suspend_date: date | datetime | None = None
    resume_date: date | datetime | None = None
    # RES-006: Ch. 5 "Associate a primary resource with an activity", printed pages 25-26
    # of 68 (PDF 219-220) — steps 1-3, "Display Activity Details, then click the General
    # tab.", are on 25 and steps 4-5, "In the Primary Resource field, click" / "Choose a
    # resource, then click Select.", are on 26 — and Ch. 14 printed page 153 of 187
    # (PDF 674), "Select Primary Resource dialog box": "Resource ID: Lists the ID
    # of each resource in your organization." One activity-level reference that is not
    # an assignment, so it is stored on the activity rather than derived from the
    # assignment set. Like ``cost_account_id`` it is a string this record does not
    # resolve: the caller proves the id against the resource register before writing.
    primary_resource_id: str | None = None

    def validate(self) -> None:
        self.scope.validate()
        if not isinstance(self.activity_id, str) or not self.activity_id.strip():
            raise ActivityPersistenceError("INVALID_ACTIVITY_ID")
        if not isinstance(self.name, str):
            raise ActivityPersistenceError("INVALID_ACTIVITY_NAME")
        if self.short_name is not None and (
            not isinstance(self.short_name, str) or not self.short_name.strip()
        ):
            raise ActivityPersistenceError("INVALID_SHORT_NAME")
        if not isinstance(self.activity_type, ActivityType):
            raise ActivityPersistenceError("INVALID_ACTIVITY_TYPE")
        if not isinstance(self.status, ActivityStatus):
            raise ActivityPersistenceError("INVALID_ACTIVITY_STATUS")
        if not isinstance(self.status_code, ActivityStatusCode):
            raise ActivityPersistenceError("INVALID_ACTIVITY_STATUS_CODE")
        if not isinstance(self.duration_value, Decimal) or not self.duration_value.is_finite():
            raise ActivityPersistenceError("INVALID_DURATION_VALUE")
        if self.duration_value < 0:
            raise ActivityPersistenceError("INVALID_DURATION_VALUE")
        if not isinstance(self.duration_unit, DurationUnit):
            raise ActivityPersistenceError("INVALID_DURATION_UNIT")
        if not isinstance(self.duration_type, ActivityDurationType):
            raise ActivityPersistenceError("INVALID_DURATION_TYPE")
        if self.actual_start is not None and not isinstance(self.actual_start, (date, datetime)):
            raise ActivityPersistenceError("INVALID_ACTUAL_START")
        if self.expected_finish is not None and not isinstance(self.expected_finish, (date, datetime)):
            raise ActivityPersistenceError("INVALID_EXPECTED_FINISH")
        if self.planned_finish is not None and not isinstance(self.planned_finish, (date, datetime)):
            raise ActivityPersistenceError("INVALID_PLANNED_FINISH")
        if not isinstance(self.leveling_priority, ActivityLevelingPriority):
            raise ActivityPersistenceError("INVALID_LEVELING_PRIORITY")
        if self.original_duration is not None and (
            isinstance(self.original_duration, bool)
            or not isinstance(self.original_duration, int)
            or self.original_duration < 0
        ):
            raise ActivityPersistenceError("INVALID_ORIGINAL_DURATION")
        if self.actual_finish is not None and not isinstance(self.actual_finish, (date, datetime)):
            raise ActivityPersistenceError("INVALID_ACTUAL_FINISH")
        if self.remaining_duration is not None:
            if isinstance(self.remaining_duration, bool) or not isinstance(self.remaining_duration, int) or self.remaining_duration < 0:
                raise ActivityPersistenceError("INVALID_REMAINING_DURATION")
        if self.remaining_start is not None and not isinstance(self.remaining_start, (date, datetime)):
            raise ActivityPersistenceError("INVALID_REMAINING_START")
        if self.percent_complete is not None:
            if isinstance(self.percent_complete, bool) or not isinstance(self.percent_complete, (int, float)):
                raise ActivityPersistenceError("INVALID_PERCENT_COMPLETE")
            if not math.isfinite(float(self.percent_complete)) or not 0 <= float(self.percent_complete) <= 100:
                raise ActivityPersistenceError("INVALID_PERCENT_COMPLETE")
        if not isinstance(self.percent_complete_type, PercentCompleteType):
            raise ActivityPersistenceError("INVALID_PERCENT_COMPLETE_TYPE")
        if isinstance(self.record_revision, bool) or not isinstance(self.record_revision, int) or self.record_revision < 0:
            raise ActivityPersistenceError("INVALID_RECORD_REVISION")
        if self.record_revision > MAX_SAFE_REVISION:
            raise ActivityPersistenceError("INVALID_RECORD_REVISION")
        if self.wbs_id is not None and (
            not isinstance(self.wbs_id, str) or not self.wbs_id.strip()
        ):
            raise ActivityPersistenceError("INVALID_WBS_ID")
        if self.cost_account_id is not None and (
            not isinstance(self.cost_account_id, str)
            or not self.cost_account_id.strip()
            or len(self.cost_account_id) > 120
        ):
            raise ActivityPersistenceError("INVALID_COST_ACCOUNT_ID")
        if self.primary_resource_id is not None and (
            not isinstance(self.primary_resource_id, str)
            or not self.primary_resource_id.strip()
            or len(self.primary_resource_id) > 120
        ):
            raise ActivityPersistenceError("INVALID_PRIMARY_RESOURCE_ID")
        if self.suspend_date is not None and not isinstance(self.suspend_date, (date, datetime)):
            raise ActivityPersistenceError("INVALID_SUSPEND_DATE")
        if self.resume_date is not None and not isinstance(self.resume_date, (date, datetime)):
            raise ActivityPersistenceError("INVALID_RESUME_DATE")
        if self.suspend_date is not None or self.resume_date is not None:
            # One rule set for every writer. The codes below are the ones this repository already
            # served before the rule moved into ``scheduling.activity_suspend_resume``; the function
            # now returns them directly, so the HTTP route, the backup restore, the schedule composer
            # and this dataclass all refuse the same broken rule with the same string. The activity
            # type joins the check here because Help's dictionary states it of the stored pair, not of
            # one entry surface, and a writer that bypasses the route must not accept it.
            violation = suspend_resume_violation(
                actual_start=self.actual_start,
                actual_finish=self.actual_finish,
                suspend_date=self.suspend_date,
                resume_date=self.resume_date,
                activity_type=self.activity_type,
            )
            if violation is not None:
                raise ActivityPersistenceError(violation)

    def payload(self) -> tuple[object, ...]:
        return (
            self.activity_id,
            str(self.duration_value),
            self.duration_unit.value,
            None if self.actual_start is None else self.actual_start.isoformat(),
            None if self.expected_finish is None else self.expected_finish.isoformat(),
            None if self.actual_finish is None else self.actual_finish.isoformat(),
            self.remaining_duration,
            None if self.remaining_start is None else self.remaining_start.isoformat(),
            self.percent_complete,
            self.percent_complete_type.value,
            None if self.planned_finish is None else self.planned_finish.isoformat(),
            self.leveling_priority.value,
            self.original_duration,
            self.name,
            self.activity_type.value,
            self.status.value,
            self.status_code.value,
            self.wbs_id,
            self.short_name,
            self.duration_type.value,
            self.cost_account_id,
            None if self.suspend_date is None else self.suspend_date.isoformat(),
            None if self.resume_date is None else self.resume_date.isoformat(),
            self.primary_resource_id,
        )


_ACTIVITY_MASTER_SELECT_COLUMNS = (
    "activity_id,duration_value,duration_unit,actual_start,actual_finish,"
    "remaining_duration,remaining_start,percent_complete,percent_complete_type,"
    "record_revision,expected_finish,planned_finish,leveling_priority,"
    "original_duration,name,activity_type,status,status_code,"
    "(SELECT assignment.wbs_id FROM activity_wbs_assignment AS assignment "
    "WHERE assignment.tenant_id=activity_master.tenant_id "
    "AND assignment.project_id=activity_master.project_id "
    "AND assignment.activity_id=activity_master.activity_id) AS wbs_id,"
    "short_name,duration_type,cost_account_id,suspend_date,resume_date,"
    "primary_resource_id"
)

# The select list above is a fixed-width prefix: every reader takes those columns
# first and ``project_revision`` immediately after them. ``_from_row`` indexes the
# prefix positionally, so a new persisted field moves the boundary. It is named once
# here rather than repeated as a literal at each slice, which is how a field added in
# one place and forgotten in another would survive.
_ACTIVITY_MASTER_PREFIX_WIDTH = 25


class ActivityMasterRepository(Protocol):
    def save(self, activity: ActivityMaster, expected_revision: int | None = None) -> ActivityMaster: ...
    def get(self, scope: BackendScope, activity_id: str) -> ActivityMaster | None: ...
    def list(self, scope: BackendScope) -> tuple[ActivityMaster, ...]: ...
    # ``count`` is deliberately optional for implementors: SCH-006 needs the size of
    # the persisted population without materialising it, and a repository that cannot
    # answer must leave the stored side unreported rather than guessed. Callers use
    # ``persisted_activity_count`` below instead of assuming the method exists.
    def count(self, scope: BackendScope) -> int: ...
    def delete(
        self, scope: BackendScope, activity_id: str, *, expected_revision: int
    ) -> bool: ...


def _decode_actual_start(value: object) -> date | datetime | None:
    if value is None:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_ACTUAL_START") from exc


def _decode_actual_finish(value: object) -> date | datetime | None:
    if value is None:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_ACTUAL_FINISH") from exc


def _decode_suspend_date(value: object) -> date | datetime | None:
    if value is None:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_SUSPEND_DATE") from exc


def _decode_resume_date(value: object) -> date | datetime | None:
    if value is None:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_RESUME_DATE") from exc


def _decode_remaining_start(value: object) -> date | datetime | None:
    if value is None:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_REMAINING_START") from exc


def _decode_expected_finish(value: object) -> date | datetime | None:
    if value is None:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_EXPECTED_FINISH") from exc


def _decode_planned_finish(value: object) -> date | datetime | None:
    if value is None:
        return None
    text = str(value)
    try:
        return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_PLANNED_FINISH") from exc


def _decode_activity_leveling_priority(value: object) -> ActivityLevelingPriority:
    # P6 defaults an activity's leveling priority to Normal unless overridden.
    if value is None:
        return ActivityLevelingPriority.NORMAL
    try:
        return ActivityLevelingPriority.from_p6_value(str(value))
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_LEVELING_PRIORITY") from exc


def _decode_original_duration(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ActivityPersistenceError("INVALID_STORED_ORIGINAL_DURATION")
    return value


def _decode_activity_name(value: object) -> str:
    if not isinstance(value, str):
        raise ActivityPersistenceError("INVALID_STORED_ACTIVITY_NAME")
    return value


def _decode_short_name(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ActivityPersistenceError("INVALID_STORED_SHORT_NAME")
    return value


def _decode_activity_type(value: object) -> ActivityType:
    try:
        return ActivityType.from_p6_value(str(value))
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_ACTIVITY_TYPE") from exc


def _decode_activity_status(value: object) -> ActivityStatus:
    try:
        return ActivityStatus.from_p6_value(str(value))
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_ACTIVITY_STATUS") from exc


def _decode_activity_status_code(value: object) -> ActivityStatusCode:
    try:
        return ActivityStatusCode.from_p6_value(str(value))
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_ACTIVITY_STATUS_CODE") from exc


def _decode_activity_duration_type(value: object) -> ActivityDurationType:
    if value is None:
        return ActivityDurationType.FIXED_DURATION_UNITS
    try:
        return ActivityDurationType.from_p6_value(str(value))
    except ValueError as exc:
        raise ActivityPersistenceError("INVALID_STORED_ACTIVITY_DURATION_TYPE") from exc


def _from_row(scope: BackendScope, row: tuple[object, ...]) -> ActivityMaster:
    try:
        result = ActivityMaster(
            scope=scope,
            activity_id=str(row[0]),
            duration_value=Decimal(str(row[1])),
            duration_unit=DurationUnit(str(row[2])),
            actual_start=_decode_actual_start(row[3]),
            record_revision=int(row[9]),
            expected_finish=_decode_expected_finish(row[10]),
            actual_finish=_decode_actual_finish(row[4]),
            remaining_duration=None if row[5] is None else int(row[5]),
            remaining_start=_decode_remaining_start(row[6]),
            percent_complete=None if row[7] is None else float(row[7]),
            percent_complete_type=PercentCompleteType(str(row[8])),
            planned_finish=_decode_planned_finish(row[11]),
            leveling_priority=_decode_activity_leveling_priority(row[12]),
            original_duration=_decode_original_duration(row[13]),
            name=_decode_activity_name(row[14]),
            activity_type=_decode_activity_type(row[15]),
            status=_decode_activity_status(row[16]),
            status_code=_decode_activity_status_code(row[17]),
            wbs_id=None if row[18] is None else str(row[18]),
            short_name=None if row[19] is None else _decode_short_name(row[19]),
            duration_type=_decode_activity_duration_type(row[20]),
            cost_account_id=(
                None
                if row[21] is None or not str(row[21]).strip()
                else str(row[21])
            ),
            suspend_date=_decode_suspend_date(row[22]),
            resume_date=_decode_resume_date(row[23]),
            primary_resource_id=(
                None
                if row[24] is None or not str(row[24]).strip()
                else str(row[24])
            ),
        )
        result.validate()
        return result
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise ActivityPersistenceError("INVALID_STORED_ACTIVITY") from exc


class SQLiteActivityMasterRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        was_in_transaction = self.connection.in_transaction
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        SQLiteWBSMasterRepository(self.connection)
        self.connection.execute("""CREATE TABLE IF NOT EXISTS activity_master (
            tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision INTEGER NOT NULL,
            activity_id TEXT NOT NULL, duration_value TEXT NOT NULL, duration_unit TEXT NOT NULL,
            actual_start TEXT, actual_finish TEXT, remaining_duration INTEGER, remaining_start TEXT,
            percent_complete REAL, percent_complete_type TEXT NOT NULL DEFAULT 'DURATION',
            record_revision INTEGER NOT NULL, expected_finish TEXT, planned_finish TEXT,
            leveling_priority TEXT NOT NULL DEFAULT 'Normal', original_duration INTEGER,
            name TEXT NOT NULL DEFAULT '', activity_type TEXT NOT NULL DEFAULT 'Task Dependent',
            status TEXT NOT NULL DEFAULT 'Not Started', status_code TEXT NOT NULL DEFAULT 'Planned',
            duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units',
            short_name TEXT,
            cost_account_id TEXT,
            suspend_date TEXT, resume_date TEXT,
            primary_resource_id TEXT,
            PRIMARY KEY (tenant_id, project_id, activity_id))""")
        columns = {row[1] for row in self.connection.execute("PRAGMA table_info(activity_master)").fetchall()}
        if "expected_finish" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN expected_finish TEXT")
        if "planned_finish" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN planned_finish TEXT")
        if "leveling_priority" not in columns:
            self.connection.execute(
                "ALTER TABLE activity_master ADD COLUMN leveling_priority TEXT NOT NULL DEFAULT 'Normal'"
            )
        if "original_duration" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN original_duration INTEGER")
        for column, definition in (
            ("name", "TEXT NOT NULL DEFAULT ''"),
            ("activity_type", "TEXT NOT NULL DEFAULT 'Task Dependent'"),
            ("status", "TEXT NOT NULL DEFAULT 'Not Started'"),
            ("status_code", "TEXT NOT NULL DEFAULT 'Planned'"),
            ("short_name", "TEXT"),
            ("duration_type", "TEXT NOT NULL DEFAULT 'Fixed Duration & Units'"),
            ("cost_account_id", "TEXT"),
            ("suspend_date", "TEXT"),
            ("resume_date", "TEXT"),
            ("primary_resource_id", "TEXT"),
        ):
            if column not in columns:
                self.connection.execute(f"ALTER TABLE activity_master ADD COLUMN {column} {definition}")
        self.connection.execute(
            "UPDATE activity_master SET leveling_priority='Normal' WHERE leveling_priority IS NULL"
        )
        if "actual_finish" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN actual_finish TEXT")
        if "remaining_duration" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN remaining_duration INTEGER")
        if "remaining_start" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN remaining_start TEXT")
        if "percent_complete" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN percent_complete REAL")
        if "percent_complete_type" not in columns:
            self.connection.execute("ALTER TABLE activity_master ADD COLUMN percent_complete_type TEXT NOT NULL DEFAULT 'DURATION'")
        self.connection.execute("CREATE INDEX IF NOT EXISTS idx_activity_master_revision ON activity_master(tenant_id, project_id, project_revision, activity_id)")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS activity_wbs_assignment (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                wbs_id TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, activity_id),
                FOREIGN KEY (tenant_id, project_id, activity_id)
                    REFERENCES activity_master (tenant_id, project_id, activity_id) ON DELETE CASCADE,
                FOREIGN KEY (tenant_id, project_id, wbs_id)
                    REFERENCES wbs_master (tenant_id, project_id, wbs_id) ON DELETE RESTRICT
            )"""
        )
        self.connection.execute("CREATE INDEX IF NOT EXISTS idx_activity_wbs_assignment_wbs ON activity_wbs_assignment(tenant_id, project_id, wbs_id)")
        # Schema setup must not accidentally commit a transaction owned by the caller.
        if not was_in_transaction:
            self.connection.commit()

    def _validate_wbs_assignment(
        self, scope: BackendScope, wbs_id: str | None, *, require_assignment: bool = True
    ) -> None:
        if wbs_id is None:
            if not require_assignment:
                # Reads must still surface legacy rows that predate the
                # canonical WBS tree so the Workspace provider can fail closed
                # with an explicit contract error instead of hiding data.
                return
            # A project that has a canonical WBS tree must not gain an activity
            # without a hierarchy link. Projects with no WBS rows keep the
            # legacy unassigned behaviour so existing data remains writable.
            exists = self.connection.execute(
                "SELECT 1 FROM wbs_master WHERE tenant_id=? AND project_id=? LIMIT 1",
                (scope.tenant_id, scope.project_id),
            ).fetchone()
            if exists is not None:
                raise ActivityPersistenceError("WBS_REQUIRED")
            return
        row = self.connection.execute("SELECT project_revision FROM wbs_master WHERE tenant_id=? AND project_id=? AND wbs_id=?", (scope.tenant_id, scope.project_id, wbs_id)).fetchone()
        if row is None:
            raise ActivityPersistenceError("WBS_NOT_FOUND_OR_SCOPE_MISMATCH")
        if int(row[0]) != scope.project_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")

    def _sync_wbs_assignment(self, activity: ActivityMaster) -> None:
        if activity.wbs_id is None:
            self.connection.execute("DELETE FROM activity_wbs_assignment WHERE tenant_id=? AND project_id=? AND activity_id=?", (activity.scope.tenant_id, activity.scope.project_id, activity.activity_id))
            return
        self.connection.execute("INSERT INTO activity_wbs_assignment (tenant_id,project_id,activity_id,wbs_id) VALUES (?,?,?,?) ON CONFLICT(tenant_id,project_id,activity_id) DO UPDATE SET wbs_id=excluded.wbs_id", (activity.scope.tenant_id, activity.scope.project_id, activity.activity_id, activity.wbs_id))

    def save(self, activity: ActivityMaster, expected_revision: int | None = None) -> ActivityMaster:
        activity.validate()
        if expected_revision is not None and (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0
        ):
            raise ActivityPersistenceError("INVALID_EXPECTED_REVISION")

        # A standalone write owns its transaction and takes an immediate write lock
        # before the read/insert-or-update sequence. If the caller already owns a
        # transaction, all operations stay inside it and its commit/rollback policy.
        was_in_transaction = self.connection.in_transaction
        if not was_in_transaction:
            self.connection.execute("BEGIN IMMEDIATE")
        try:
            self._validate_wbs_assignment(activity.scope, activity.wbs_id)
            row = self.connection.execute(
                f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS},project_revision FROM activity_master "
                "WHERE tenant_id=? AND project_id=? AND activity_id=?",
                (activity.scope.tenant_id, activity.scope.project_id, activity.activity_id),
            ).fetchone()
            if row is None:
                if expected_revision not in (None, 0):
                    raise ActivityPersistenceError("REVISION_CONFLICT")
                stored = replace(activity, record_revision=1)
                self.connection.execute(
                    "INSERT INTO activity_master "
                    "(tenant_id,project_id,project_revision,activity_id,duration_value,duration_unit,"
                    "actual_start,actual_finish,remaining_duration,remaining_start,percent_complete,"
                    "percent_complete_type,record_revision,expected_finish,planned_finish,leveling_priority,"
                    "original_duration,name,activity_type,status,status_code,short_name,duration_type,cost_account_id,"
                    "suspend_date,resume_date,primary_resource_id) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        stored.scope.tenant_id, stored.scope.project_id,
                        stored.scope.project_revision, stored.activity_id,
                        str(stored.duration_value), stored.duration_unit.value,
                        None if stored.actual_start is None else stored.actual_start.isoformat(),
                        None if stored.actual_finish is None else stored.actual_finish.isoformat(),
                        stored.remaining_duration,
                        None if stored.remaining_start is None else stored.remaining_start.isoformat(),
                        stored.percent_complete, stored.percent_complete_type.value,
                        stored.record_revision,
                        None if stored.expected_finish is None else stored.expected_finish.isoformat(),
                        None if stored.planned_finish is None else stored.planned_finish.isoformat(),
                        stored.leveling_priority.value, stored.original_duration,
                        stored.name, stored.activity_type.value, stored.status.value,
                        stored.status_code.value, stored.short_name,
                        stored.duration_type.value, stored.cost_account_id,
                        None if stored.suspend_date is None else stored.suspend_date.isoformat(),
                        None if stored.resume_date is None else stored.resume_date.isoformat(),
                        stored.primary_resource_id,
                    ),
                )
            else:
                current = _from_row(activity.scope, row[:_ACTIVITY_MASTER_PREFIX_WIDTH])
                if int(row[_ACTIVITY_MASTER_PREFIX_WIDTH]) != activity.scope.project_revision:
                    raise ActivityPersistenceError("REVISION_CONFLICT")
                if expected_revision is None or expected_revision != current.record_revision:
                    raise ActivityPersistenceError("REVISION_CONFLICT")
                stored = replace(activity, record_revision=current.record_revision + 1)
                update_cursor = self.connection.execute(
                    "UPDATE activity_master SET project_revision=?,duration_value=?,duration_unit=?,"
                    "actual_start=?,actual_finish=?,remaining_duration=?,remaining_start=?,percent_complete=?,"
                    "percent_complete_type=?,record_revision=?,expected_finish=?,planned_finish=?,"
                    "leveling_priority=?,original_duration=?,name=?,activity_type=?,status=?,status_code=?,"
                    "short_name=?,duration_type=?,cost_account_id=?,suspend_date=?,resume_date=?,"
                    "primary_resource_id=? "
                    "WHERE tenant_id=? AND project_id=? AND activity_id=? AND record_revision=?",
                    (
                        stored.scope.project_revision, str(stored.duration_value), stored.duration_unit.value,
                        None if stored.actual_start is None else stored.actual_start.isoformat(),
                        None if stored.actual_finish is None else stored.actual_finish.isoformat(),
                        stored.remaining_duration, None if stored.remaining_start is None else stored.remaining_start.isoformat(),
                        stored.percent_complete, stored.percent_complete_type.value, stored.record_revision,
                        None if stored.expected_finish is None else stored.expected_finish.isoformat(),
                        None if stored.planned_finish is None else stored.planned_finish.isoformat(),
                        stored.leveling_priority.value, stored.original_duration, stored.name,
                        stored.activity_type.value, stored.status.value, stored.status_code.value,
                        stored.short_name, stored.duration_type.value, stored.cost_account_id,
                        None if stored.suspend_date is None else stored.suspend_date.isoformat(),
                        None if stored.resume_date is None else stored.resume_date.isoformat(),
                        stored.primary_resource_id,
                        stored.scope.tenant_id, stored.scope.project_id, stored.activity_id,
                        current.record_revision,
                    ),
                )
                if update_cursor.rowcount != 1:
                    raise ActivityPersistenceError("REVISION_CONFLICT")
            self._sync_wbs_assignment(stored)

            if not was_in_transaction:
                self.connection.commit()
            return stored
        except Exception:
            if not was_in_transaction and self.connection.in_transaction:
                self.connection.rollback()
            raise

    def get(self, scope: BackendScope, activity_id: str) -> ActivityMaster | None:
        scope.validate()
        if not isinstance(activity_id, str) or not activity_id.strip():
            raise ActivityPersistenceError("INVALID_ACTIVITY_ID")
        row = self.connection.execute(
            f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS},project_revision FROM activity_master WHERE tenant_id=? AND project_id=? AND activity_id=?",
            (scope.tenant_id, scope.project_id, activity_id)).fetchone()
        if row is None:
            return None
        if int(row[_ACTIVITY_MASTER_PREFIX_WIDTH]) != scope.project_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")
        result = _from_row(scope, row[:_ACTIVITY_MASTER_PREFIX_WIDTH])
        self._validate_wbs_assignment(scope, result.wbs_id, require_assignment=False)
        return result

    def list(self, scope: BackendScope) -> tuple[ActivityMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS} FROM activity_master WHERE tenant_id=? AND project_id=? AND project_revision=? ORDER BY activity_id",
            (scope.tenant_id, scope.project_id, scope.project_revision)).fetchall()
        result = tuple(_from_row(scope, row) for row in rows)
        for item in result:
            self._validate_wbs_assignment(scope, item.wbs_id, require_assignment=False)
        return result

    def count(self, scope: BackendScope) -> int:
        """Size of exactly the population ``list`` returns, without reading its rows.

        The WHERE clause is the one above, character for character in meaning: a
        count taken over a different predicate is not comparable to a snapshot, and
        the whole point of the number is that it can be subtracted from one. No
        constant caps it and nothing is materialised, so a project with thousands of
        activities costs one aggregate row here instead of one object each.
        """
        scope.validate()
        row = self.connection.execute(
            "SELECT COUNT(*) FROM activity_master WHERE tenant_id=? AND project_id=? AND project_revision=?",
            (scope.tenant_id, scope.project_id, scope.project_revision)).fetchone()
        return int(row[0])

    def delete(
        self,
        scope: BackendScope,
        activity_id: str,
        *,
        expected_revision: int,
    ) -> bool:
        """Delete one stored activity under its optimistic record revision.

        The scenario merge's ``Replace reflection`` refresh (DEC-021) rebuilds the
        reflection's schedule from the source, which needs the copied rows it holds
        today gone first. The row's WBS assignment is removed with it, and the caller's
        transaction owns the rollback.
        """
        scope.validate()
        if not isinstance(activity_id, str) or not activity_id.strip():
            raise ActivityPersistenceError("INVALID_ACTIVITY_ID")
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ActivityPersistenceError("EXPECTED_REVISION_REQUIRED")
        was_in_transaction = self.connection.in_transaction
        if not was_in_transaction:
            self.connection.execute("BEGIN IMMEDIATE")
        try:
            row = self.connection.execute(
                f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS},project_revision FROM activity_master "
                "WHERE tenant_id=? AND project_id=? AND activity_id=?",
                (scope.tenant_id, scope.project_id, activity_id),
            ).fetchone()
            if row is None:
                raise ActivityPersistenceError("ACTIVITY_NOT_FOUND")
            if int(row[_ACTIVITY_MASTER_PREFIX_WIDTH]) != scope.project_revision:
                raise ActivityPersistenceError("REVISION_CONFLICT")
            current = _from_row(scope, row[:_ACTIVITY_MASTER_PREFIX_WIDTH])
            if current.record_revision != expected_revision:
                raise ActivityPersistenceError("REVISION_CONFLICT")
            self.connection.execute(
                "DELETE FROM activity_wbs_assignment WHERE tenant_id=? AND project_id=? AND activity_id=?",
                (scope.tenant_id, scope.project_id, activity_id),
            )
            cursor = self.connection.execute(
                "DELETE FROM activity_master WHERE tenant_id=? AND project_id=? AND activity_id=? "
                "AND record_revision=?",
                (scope.tenant_id, scope.project_id, activity_id, expected_revision),
            )
            if cursor.rowcount != 1:
                raise ActivityPersistenceError("REVISION_CONFLICT")
            if not was_in_transaction:
                self.connection.commit()
            return True
        except Exception:
            if not was_in_transaction and self.connection.in_transaction:
                self.connection.rollback()
            raise


class PostgresActivityMasterRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        PostgresWBSMasterRepository(self.connection).initialize()
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS activity_master ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "activity_id TEXT NOT NULL, duration_value TEXT NOT NULL, duration_unit TEXT NOT NULL, "
            "actual_start TEXT, actual_finish TEXT, remaining_duration INTEGER, remaining_start TEXT, "
            "percent_complete DOUBLE PRECISION, percent_complete_type TEXT NOT NULL DEFAULT 'DURATION', "
            "record_revision BIGINT NOT NULL, expected_finish TEXT, planned_finish TEXT, "
            "leveling_priority TEXT NOT NULL DEFAULT 'Normal', original_duration INTEGER, "
            "name TEXT NOT NULL DEFAULT '', activity_type TEXT NOT NULL DEFAULT 'Task Dependent', "
            "status TEXT NOT NULL DEFAULT 'Not Started', status_code TEXT NOT NULL DEFAULT 'Planned', "
            "short_name TEXT, duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units', "
            "cost_account_id TEXT, suspend_date TEXT, resume_date TEXT, "
            "primary_resource_id TEXT, "
            "PRIMARY KEY (tenant_id, project_id, activity_id))")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS expected_finish TEXT")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS planned_finish TEXT")
        self.connection.execute(
            "ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS leveling_priority TEXT NOT NULL DEFAULT 'Normal'"
        )
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS original_duration INTEGER")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS name TEXT NOT NULL DEFAULT ''")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS activity_type TEXT NOT NULL DEFAULT 'Task Dependent'")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'Not Started'")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS status_code TEXT NOT NULL DEFAULT 'Planned'")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS short_name TEXT")
        self.connection.execute(
            "ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units'"
        )
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS cost_account_id TEXT")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS suspend_date TEXT")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS resume_date TEXT")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS primary_resource_id TEXT")
        self.connection.execute(
            "ALTER TABLE activity_master ALTER COLUMN leveling_priority SET DEFAULT 'Normal'"
        )
        self.connection.execute(
            "UPDATE activity_master SET leveling_priority='Normal' WHERE leveling_priority IS NULL"
        )
        self.connection.execute(
            "ALTER TABLE activity_master ALTER COLUMN leveling_priority SET NOT NULL"
        )
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS actual_finish TEXT")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS remaining_duration INTEGER")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS remaining_start TEXT")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS percent_complete DOUBLE PRECISION")
        self.connection.execute("ALTER TABLE activity_master ADD COLUMN IF NOT EXISTS percent_complete_type TEXT NOT NULL DEFAULT 'DURATION'")
        self.connection.execute("CREATE INDEX IF NOT EXISTS idx_activity_master_revision ON activity_master(tenant_id, project_id, project_revision, activity_id)")
        self.connection.execute("""CREATE TABLE IF NOT EXISTS activity_wbs_assignment (
            tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, activity_id TEXT NOT NULL,
            wbs_id TEXT NOT NULL, PRIMARY KEY (tenant_id, project_id, activity_id),
            FOREIGN KEY (tenant_id, project_id, activity_id) REFERENCES activity_master(tenant_id, project_id, activity_id) ON DELETE CASCADE,
            FOREIGN KEY (tenant_id, project_id, wbs_id) REFERENCES wbs_master(tenant_id, project_id, wbs_id) ON DELETE RESTRICT
        )""")
        self.connection.execute("CREATE INDEX IF NOT EXISTS idx_activity_wbs_assignment_wbs ON activity_wbs_assignment(tenant_id, project_id, wbs_id)")

    def _validate_wbs_assignment(
        self, scope: BackendScope, wbs_id: str | None, *, require_assignment: bool = True
    ) -> None:
        if wbs_id is None:
            if not require_assignment:
                return
            exists = self.connection.execute(
                "SELECT 1 FROM wbs_master WHERE tenant_id=%s AND project_id=%s LIMIT 1",
                (scope.tenant_id, scope.project_id),
            ).fetchone()
            if exists is not None:
                raise ActivityPersistenceError("WBS_REQUIRED")
            return
        row = self.connection.execute("SELECT project_revision FROM wbs_master WHERE tenant_id=%s AND project_id=%s AND wbs_id=%s", (scope.tenant_id, scope.project_id, wbs_id)).fetchone()
        if row is None:
            raise ActivityPersistenceError("WBS_NOT_FOUND_OR_SCOPE_MISMATCH")
        if int(row[0]) != scope.project_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")

    def _sync_wbs_assignment(self, activity: ActivityMaster) -> None:
        if activity.wbs_id is None:
            self.connection.execute("DELETE FROM activity_wbs_assignment WHERE tenant_id=%s AND project_id=%s AND activity_id=%s", (activity.scope.tenant_id, activity.scope.project_id, activity.activity_id))
            return
        self.connection.execute("INSERT INTO activity_wbs_assignment (tenant_id,project_id,activity_id,wbs_id) VALUES (%s,%s,%s,%s) ON CONFLICT (tenant_id,project_id,activity_id) DO UPDATE SET wbs_id=EXCLUDED.wbs_id", (activity.scope.tenant_id, activity.scope.project_id, activity.activity_id, activity.wbs_id))

    def save(self, activity: ActivityMaster, expected_revision: int | None = None) -> ActivityMaster:
        activity.validate()
        self._validate_wbs_assignment(activity.scope, activity.wbs_id)
        row = self.connection.execute(
            f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS},project_revision FROM activity_master WHERE tenant_id=%s AND project_id=%s AND activity_id=%s FOR UPDATE",
            (activity.scope.tenant_id, activity.scope.project_id, activity.activity_id)).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise ActivityPersistenceError("REVISION_CONFLICT")
            revision = 1
            self.connection.execute(
                "INSERT INTO activity_master (tenant_id,project_id,project_revision,activity_id,duration_value,duration_unit,actual_start,actual_finish,remaining_duration,remaining_start,percent_complete,percent_complete_type,record_revision,expected_finish,planned_finish,leveling_priority,original_duration,name,activity_type,status,status_code,short_name,duration_type,cost_account_id,suspend_date,resume_date,primary_resource_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (activity.scope.tenant_id, activity.scope.project_id, activity.scope.project_revision, activity.activity_id,
                 str(activity.duration_value), activity.duration_unit.value,
                 None if activity.actual_start is None else activity.actual_start.isoformat(),
                 None if activity.actual_finish is None else activity.actual_finish.isoformat(),
                 activity.remaining_duration,
                 None if activity.remaining_start is None else activity.remaining_start.isoformat(),
                 activity.percent_complete,
                 activity.percent_complete_type.value,
                 revision,
                 None if activity.expected_finish is None else activity.expected_finish.isoformat(),
                 None if activity.planned_finish is None else activity.planned_finish.isoformat(),
                 activity.leveling_priority.value,
                 activity.original_duration,
                 activity.name, activity.activity_type.value, activity.status.value, activity.status_code.value,
                 activity.short_name, activity.duration_type.value, activity.cost_account_id,
                 None if activity.suspend_date is None else activity.suspend_date.isoformat(),
                 None if activity.resume_date is None else activity.resume_date.isoformat(),
                 activity.primary_resource_id))
            stored = replace(activity, record_revision=revision)
            self._sync_wbs_assignment(stored)
            return stored
        current = _from_row(activity.scope, row[:_ACTIVITY_MASTER_PREFIX_WIDTH])
        if int(row[_ACTIVITY_MASTER_PREFIX_WIDTH]) != activity.scope.project_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")
        if expected_revision is None or expected_revision != current.record_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")
        revision = current.record_revision + 1
        stored = replace(activity, record_revision=revision)
        self.connection.execute(
            "UPDATE activity_master SET project_revision=%s,duration_value=%s,duration_unit=%s,actual_start=%s,actual_finish=%s,remaining_duration=%s,remaining_start=%s,percent_complete=%s,percent_complete_type=%s,record_revision=%s,expected_finish=%s,planned_finish=%s,leveling_priority=%s,original_duration=%s,name=%s,activity_type=%s,status=%s,status_code=%s,short_name=%s,duration_type=%s,cost_account_id=%s,suspend_date=%s,resume_date=%s,primary_resource_id=%s "
            "WHERE tenant_id=%s AND project_id=%s AND activity_id=%s AND record_revision=%s",
            (activity.scope.project_revision, str(activity.duration_value), activity.duration_unit.value,
             None if activity.actual_start is None else activity.actual_start.isoformat(),
             None if activity.actual_finish is None else activity.actual_finish.isoformat(),
             activity.remaining_duration,
             None if activity.remaining_start is None else activity.remaining_start.isoformat(),
             activity.percent_complete,
             activity.percent_complete_type.value,
             revision,
             None if activity.expected_finish is None else activity.expected_finish.isoformat(),
             None if activity.planned_finish is None else activity.planned_finish.isoformat(),
             activity.leveling_priority.value,
             activity.original_duration,
             activity.name, activity.activity_type.value, activity.status.value, activity.status_code.value,
             activity.short_name, activity.duration_type.value, activity.cost_account_id,
             None if activity.suspend_date is None else activity.suspend_date.isoformat(),
             None if activity.resume_date is None else activity.resume_date.isoformat(),
             activity.primary_resource_id,
             activity.scope.tenant_id, activity.scope.project_id, activity.activity_id, current.record_revision))
        self._sync_wbs_assignment(stored)
        return stored

    def get(self, scope: BackendScope, activity_id: str) -> ActivityMaster | None:
        scope.validate()
        row = self.connection.execute(
            f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS},project_revision FROM activity_master WHERE tenant_id=%s AND project_id=%s AND activity_id=%s",
            (scope.tenant_id, scope.project_id, activity_id)).fetchone()
        if row is None:
            return None
        if int(row[_ACTIVITY_MASTER_PREFIX_WIDTH]) != scope.project_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")
        result = _from_row(scope, row[:_ACTIVITY_MASTER_PREFIX_WIDTH])
        self._validate_wbs_assignment(scope, result.wbs_id, require_assignment=False)
        return result

    def list(self, scope: BackendScope) -> tuple[ActivityMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS} FROM activity_master WHERE tenant_id=%s AND project_id=%s AND project_revision=%s ORDER BY activity_id",
            (scope.tenant_id, scope.project_id, scope.project_revision)).fetchall()
        result = tuple(_from_row(scope, row) for row in rows)
        for item in result:
            self._validate_wbs_assignment(scope, item.wbs_id, require_assignment=False)
        return result

    def count(self, scope: BackendScope) -> int:
        """Same predicate as ``list``; see the SQLite implementation for why that parity is required."""
        scope.validate()
        row = self.connection.execute(
            "SELECT COUNT(*) FROM activity_master WHERE tenant_id=%s AND project_id=%s AND project_revision=%s",
            (scope.tenant_id, scope.project_id, scope.project_revision)).fetchone()
        return int(row[0])

    def delete(
        self,
        scope: BackendScope,
        activity_id: str,
        *,
        expected_revision: int,
    ) -> bool:
        """Delete one stored activity under its optimistic record revision; see SQLite."""
        scope.validate()
        if not isinstance(activity_id, str) or not activity_id.strip():
            raise ActivityPersistenceError("INVALID_ACTIVITY_ID")
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ActivityPersistenceError("EXPECTED_REVISION_REQUIRED")
        row = self.connection.execute(
            f"SELECT {_ACTIVITY_MASTER_SELECT_COLUMNS},project_revision FROM activity_master "
            "WHERE tenant_id=%s AND project_id=%s AND activity_id=%s FOR UPDATE",
            (scope.tenant_id, scope.project_id, activity_id),
        ).fetchone()
        if row is None:
            raise ActivityPersistenceError("ACTIVITY_NOT_FOUND")
        if int(row[_ACTIVITY_MASTER_PREFIX_WIDTH]) != scope.project_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")
        current = _from_row(scope, row[:_ACTIVITY_MASTER_PREFIX_WIDTH])
        if current.record_revision != expected_revision:
            raise ActivityPersistenceError("REVISION_CONFLICT")
        self.connection.execute(
            "DELETE FROM activity_wbs_assignment WHERE tenant_id=%s AND project_id=%s AND activity_id=%s",
            (scope.tenant_id, scope.project_id, activity_id),
        )
        cursor = self.connection.execute(
            "DELETE FROM activity_master WHERE tenant_id=%s AND project_id=%s AND activity_id=%s "
            "AND record_revision=%s",
            (scope.tenant_id, scope.project_id, activity_id, expected_revision),
        )
        if int(getattr(cursor, "rowcount", 0) or 0) != 1:
            raise ActivityPersistenceError("REVISION_CONFLICT")
        return True


def persisted_activity_count(
    repository: object, scope: BackendScope
) -> tuple[int | None, str]:
    """Read the stored population size from a repository that can report it.

    Returns ``(None, reason)`` when the repository exposes no count, so SCH-006's
    completeness document records the stored side as unreported instead of silently
    treating an unknown as zero. ``list`` is never used as a fallback: a caller that
    wanted the count by loading rows already has the population, and falling back
    would hide the difference between "counted" and "counted by materialising".
    """
    counter = getattr(repository, "count", None)
    if not callable(counter):
        return None, "repository_without_count"
    try:
        value = counter(scope)
    except TypeError:
        return None, "repository_count_signature_mismatch"
    if isinstance(value, bool) or not isinstance(value, int):
        return None, "repository_count_not_an_integer"
    if value < 0:
        return None, "repository_count_negative"
    return value, "activity_master_count"


def persisted_activity_ids(repository: object, scope: BackendScope) -> tuple[str, ...] | None:
    """The stored ids, for the case where naming which activities left matters more than cost.

    ``count`` proves a shortfall has a size; only ids prove which activities it has.
    Callers that must attribute the difference use this and accept the read cost.
    """
    lister = getattr(repository, "list", None)
    if not callable(lister):
        return None
    return tuple(str(item.activity_id) for item in lister(scope))
