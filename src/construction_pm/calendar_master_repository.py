from __future__ import annotations

"""Authoritative scheduling calendar/version and assignment persistence."""

import sqlite3
from dataclasses import dataclass
from typing import Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION
from .scheduling.calendar_context import RelationshipLagCalendar


class CalendarPersistenceError(ValueError):
    """Raised for invalid calendar data or optimistic-concurrency conflicts."""


@dataclass(frozen=True)
class CalendarMaster:
    scope: BackendScope
    calendar_id: str
    calendar_version: str
    kind: str = "working-day"
    name: str = ""
    record_revision: int = 0
    base_calendar_id: str | None = None
    base_calendar_version: str | None = None
    calendar_type: str = "project"
    # Help p.551 (Calendars dialog box): "Default: If your current display is
    # Global, indicates the default global calendar for work breakdown structure
    # elements, projects, and resources. Mark the appropriate Default checkbox to
    # change the default global calendar." p.667 narrows the flag: "Default:
    # Identifies the default global calendar. Applies only to global calendars."
    is_default_global: bool = False
    # Help p.551 exposes resource calendars in two modes ("Filter By options
    # exist to display only shared resource calendars or only personal resource
    # calendars") and p.170 converts between them with To Personal / To Shared.
    resource_sharing: str | None = None

    def validate(self) -> None:
        self.scope.validate()
        if not self.calendar_id.strip() or not self.calendar_version.strip():
            raise CalendarPersistenceError("INVALID_CALENDAR_REFERENCE")
        if (self.base_calendar_id is None) != (self.base_calendar_version is None):
            raise CalendarPersistenceError("INCOMPLETE_BASE_CALENDAR_REFERENCE")
        if self.base_calendar_id is not None and not self.base_calendar_id.strip():
            raise CalendarPersistenceError("INVALID_BASE_CALENDAR_REFERENCE")
        if self.base_calendar_version is not None and not self.base_calendar_version.strip():
            raise CalendarPersistenceError("INVALID_BASE_CALENDAR_REFERENCE")
        if self.base_calendar_id == self.calendar_id and self.base_calendar_version == self.calendar_version:
            raise CalendarPersistenceError("CALENDAR_CANNOT_INHERIT_ITSELF")
        if self.kind not in {"working-day", "working-time"}:
            raise CalendarPersistenceError("INVALID_CALENDAR_KIND")
        if self.calendar_type not in {"global", "resource", "project"}:
            raise CalendarPersistenceError("INVALID_CALENDAR_TYPE")
        if isinstance(self.record_revision, bool) or not isinstance(self.record_revision, int) or self.record_revision < 0:
            raise CalendarPersistenceError("INVALID_RECORD_REVISION")
        if self.record_revision > MAX_SAFE_REVISION:
            raise CalendarPersistenceError("INVALID_RECORD_REVISION")
        if not isinstance(self.is_default_global, bool):
            raise CalendarPersistenceError("INVALID_DEFAULT_GLOBAL_FLAG")
        if self.is_default_global and self.calendar_type != "global":
            # p.667: the Default checkbox "Applies only to global calendars".
            raise CalendarPersistenceError("DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR")
        if self.resource_sharing is not None:
            if self.calendar_type != "resource":
                # p.551: the shared/personal display exists on the Resource scope.
                raise CalendarPersistenceError("SHARING_REQUIRES_RESOURCE_CALENDAR")
            if self.resource_sharing not in {"shared", "personal"}:
                raise CalendarPersistenceError("INVALID_RESOURCE_SHARING")


@dataclass(frozen=True)
class ActivityCalendarAssignmentMaster:
    scope: BackendScope
    activity_id: str
    calendar_id: str
    calendar_version: str
    record_revision: int = 0

    def validate(self) -> None:
        self.scope.validate()
        if not self.activity_id.strip() or not self.calendar_id.strip() or not self.calendar_version.strip():
            raise CalendarPersistenceError("INVALID_ACTIVITY_CALENDAR_ASSIGNMENT")
        if isinstance(self.record_revision, bool) or not isinstance(self.record_revision, int) or self.record_revision < 0:
            raise CalendarPersistenceError("INVALID_RECORD_REVISION")


@dataclass(frozen=True)
class RelationshipLagCalendarAssignmentMaster:
    scope: BackendScope
    relationship_id: str
    option: RelationshipLagCalendar = RelationshipLagCalendar.SUCCESSOR
    calendar_id: str | None = None
    calendar_version: str | None = None
    record_revision: int = 0

    def validate(self) -> None:
        self.scope.validate()
        if not self.relationship_id.strip():
            raise CalendarPersistenceError("INVALID_RELATIONSHIP_LAG_ASSIGNMENT")
        if self.option is RelationshipLagCalendar.TWENTY_FOUR_HOUR:
            if self.calendar_id is not None or self.calendar_version is not None:
                raise CalendarPersistenceError("24_HOUR_CALENDAR_CANNOT_HAVE_REFERENCE")
        elif self.option is RelationshipLagCalendar.PROJECT_DEFAULT:
            if self.calendar_id is not None or self.calendar_version is not None:
                raise CalendarPersistenceError("PROJECT_DEFAULT_CANNOT_HAVE_REFERENCE")
        elif (self.calendar_id is None) != (self.calendar_version is None):
            raise CalendarPersistenceError("INCOMPLETE_CALENDAR_REFERENCE")
        if self.calendar_id is not None and not self.calendar_id.strip():
            raise CalendarPersistenceError("INVALID_CALENDAR_REFERENCE")
        if self.calendar_version is not None and not self.calendar_version.strip():
            raise CalendarPersistenceError("INVALID_CALENDAR_REFERENCE")
        if isinstance(self.record_revision, bool) or not isinstance(self.record_revision, int) or self.record_revision < 0:
            raise CalendarPersistenceError("INVALID_RECORD_REVISION")


class CalendarMasterRepository(Protocol):
    def save(self, calendar: CalendarMaster, expected_revision: int | None = None) -> CalendarMaster: ...
    def get(self, scope: BackendScope, calendar_id: str, calendar_version: str) -> CalendarMaster | None: ...
    def list(self, scope: BackendScope) -> tuple[CalendarMaster, ...]: ...
    def delete(self, scope: BackendScope, calendar_id: str, calendar_version: str, *, expected_revision: int) -> bool: ...


class SQLiteCalendarMasterRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS calendar_master (
                tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision INTEGER NOT NULL,
                calendar_id TEXT NOT NULL, calendar_version TEXT NOT NULL, kind TEXT NOT NULL,
                name TEXT NOT NULL, record_revision INTEGER NOT NULL,
                base_calendar_id TEXT, base_calendar_version TEXT,
                calendar_type TEXT NOT NULL DEFAULT 'project',
                PRIMARY KEY (tenant_id, project_id, calendar_id, calendar_version)
            )"""
        )
        for column in ("base_calendar_id", "base_calendar_version", "calendar_type"):
            try:
                if column in {"base_calendar_id", "base_calendar_version"}:
                    self.connection.execute(
                        f"ALTER TABLE calendar_master ADD COLUMN {column} TEXT DEFAULT NULL"
                    )
                else:
                    self.connection.execute(
                        "ALTER TABLE calendar_master ADD COLUMN calendar_type TEXT NOT NULL DEFAULT 'project'"
                    )
            except sqlite3.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        # The p.551 Default checkbox and the p.170 shared/personal conversion are
        # stored facts, not display state: p.552 makes the default global calendar
        # the target of a delete, and p.170 makes the sharing mode the subject of
        # a conversion, so both must survive a reload.
        try:
            self.connection.execute(
                "ALTER TABLE calendar_master ADD COLUMN is_default_global INTEGER NOT NULL DEFAULT 0"
            )
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc).lower():
                raise
        try:
            self.connection.execute(
                "ALTER TABLE calendar_master ADD COLUMN resource_sharing TEXT DEFAULT NULL"
            )
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc).lower():
                raise
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS activity_calendar_assignment (
                tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision INTEGER NOT NULL,
                activity_id TEXT NOT NULL, calendar_id TEXT NOT NULL, calendar_version TEXT NOT NULL,
                record_revision INTEGER NOT NULL,
                PRIMARY KEY (tenant_id, project_id, activity_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS relationship_lag_calendar_assignment (
                tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision INTEGER NOT NULL,
                relationship_id TEXT NOT NULL, option TEXT NOT NULL, calendar_id TEXT,
                calendar_version TEXT, record_revision INTEGER NOT NULL,
                PRIMARY KEY (tenant_id, project_id, relationship_id)
            )"""
        )
        self.connection.commit()

    def save(self, calendar: CalendarMaster, expected_revision: int | None = None) -> CalendarMaster:
        was_in_transaction = self.connection.in_transaction
        calendar.validate()
        row = self.connection.execute(
            "SELECT kind,name,record_revision,project_revision,base_calendar_id,base_calendar_version,calendar_type,"
            "is_default_global,resource_sharing FROM calendar_master "
            "WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
            (calendar.scope.tenant_id, calendar.scope.project_id, calendar.calendar_id, calendar.calendar_version),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise CalendarPersistenceError("REVISION_CONFLICT")
            stored = CalendarMaster(calendar.scope, calendar.calendar_id, calendar.calendar_version, calendar.kind, calendar.name, 1, calendar.base_calendar_id, calendar.base_calendar_version, calendar.calendar_type, calendar.is_default_global, calendar.resource_sharing)
            self.connection.execute(
                "INSERT INTO calendar_master (tenant_id,project_id,project_revision,calendar_id,calendar_version,kind,name,record_revision,base_calendar_id,base_calendar_version,calendar_type,is_default_global,resource_sharing) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (stored.scope.tenant_id, stored.scope.project_id, stored.scope.project_revision,
                 stored.calendar_id, stored.calendar_version, stored.kind, stored.name, 1,
                 stored.base_calendar_id, stored.base_calendar_version, stored.calendar_type,
                 int(stored.is_default_global), stored.resource_sharing),
            )
            if not was_in_transaction:
                self.connection.commit()
            return stored
        if int(row[3]) != calendar.scope.project_revision or expected_revision != int(row[2]):
            raise CalendarPersistenceError("REVISION_CONFLICT")
        stored = CalendarMaster(calendar.scope, calendar.calendar_id, calendar.calendar_version, calendar.kind, calendar.name, int(row[2]) + 1, calendar.base_calendar_id, calendar.base_calendar_version, calendar.calendar_type, calendar.is_default_global, calendar.resource_sharing)
        cursor = self.connection.execute(
            "UPDATE calendar_master SET project_revision=?,kind=?,name=?,record_revision=?,base_calendar_id=?,base_calendar_version=?,calendar_type=?,is_default_global=?,resource_sharing=? "
            "WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=? AND record_revision=?",
            (stored.scope.project_revision, stored.kind, stored.name, stored.record_revision,
             stored.base_calendar_id, stored.base_calendar_version, stored.calendar_type,
             int(stored.is_default_global), stored.resource_sharing,
             stored.scope.tenant_id, stored.scope.project_id, stored.calendar_id, stored.calendar_version, int(row[2])),
        )
        if cursor.rowcount != 1:
            if not was_in_transaction:
                self.connection.rollback()
            raise CalendarPersistenceError("REVISION_CONFLICT")
        if not was_in_transaction:
                self.connection.commit()
        return stored

    def delete(
        self,
        scope: BackendScope,
        calendar_id: str,
        calendar_version: str,
        *,
        expected_revision: int,
        reassign_to: tuple[str, str] | None = None,
    ) -> bool:
        was_in_transaction = self.connection.in_transaction
        scope.validate()
        if isinstance(expected_revision, bool) or expected_revision < 1:
            raise CalendarPersistenceError("INVALID_EXPECTED_REVISION")
        row = self.connection.execute(
            "SELECT record_revision,project_revision FROM calendar_master WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
            (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        ).fetchone()
        if row is None:
            return False
        if int(row[1]) != scope.project_revision or int(row[0]) != expected_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        self.connection.execute("DELETE FROM calendar_exception WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?", (scope.tenant_id, scope.project_id, calendar_id, calendar_version))
        self.connection.execute("DELETE FROM calendar_master_snapshot WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?", (scope.tenant_id, scope.project_id, calendar_id, calendar_version))
        if reassign_to is None:
            # Nothing pointed at this calendar (the caller checked), so the
            # reference rows go with it.
            self.connection.execute("DELETE FROM activity_calendar_assignment WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?", (scope.tenant_id, scope.project_id, calendar_id, calendar_version))
            self.connection.execute("DELETE FROM relationship_lag_calendar_assignment WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?", (scope.tenant_id, scope.project_id, calendar_id, calendar_version))
        else:
            # p.552: the assignments are moved to the calendar the user chose, not
            # dropped, so the delete never silently unassigns an activity.
            self.reassign_assignments(
                scope,
                calendar_id,
                calendar_version,
                target_calendar_id=reassign_to[0],
                target_calendar_version=reassign_to[1],
            )
        self.connection.execute("DELETE FROM calendar_work_hour_rule WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?", (scope.tenant_id, scope.project_id, calendar_id, calendar_version))
        self.connection.execute("DELETE FROM calendar_master WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=? AND record_revision=?", (scope.tenant_id, scope.project_id, calendar_id, calendar_version, expected_revision))
        if not was_in_transaction:
                self.connection.commit()
        return True

    def get(self, scope: BackendScope, calendar_id: str, calendar_version: str) -> CalendarMaster | None:
        scope.validate()
        row = self.connection.execute(
            "SELECT kind,name,record_revision,project_revision,base_calendar_id,base_calendar_version,calendar_type,"
            "is_default_global,resource_sharing FROM calendar_master "
            "WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
            (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        ).fetchone()
        if row is None:
            return None
        if int(row[3]) != scope.project_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        return CalendarMaster(scope, calendar_id, calendar_version, str(row[0]), str(row[1]), int(row[2]), row[4], row[5], str(row[6]), bool(row[7]), row[8])

    def list(self, scope: BackendScope) -> tuple[CalendarMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT calendar_id,calendar_version,kind,name,record_revision,base_calendar_id,base_calendar_version,calendar_type,"
            "is_default_global,resource_sharing FROM calendar_master "
            "WHERE tenant_id=? AND project_id=? AND project_revision=? ORDER BY calendar_id,calendar_version",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(CalendarMaster(scope, str(r[0]), str(r[1]), str(r[2]), str(r[3]), int(r[4]), r[5], r[6], str(r[7]), bool(r[8]), r[9]) for r in rows)

    def _table_exists(self, name: str) -> bool:
        return self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone() is not None

    def count_assignments(
        self, scope: BackendScope, calendar_id: str, calendar_version: str
    ) -> dict[str, int]:
        """How many rows point at this calendar, by owning table.

        Help p.169 step 4 keys the whole delete branch on this count ("If the
        calendar has resource assignments, the Calendars in Use dialog box
        appears"), and p.170 keys the shared-to-personal conversion on it ("You
        cannot convert a shared resource calendar to a personal resource calendar
        when multiple resources are assigned to calendar").
        """
        scope.validate()
        counts = {
            "activities": int(
                self.connection.execute(
                    "SELECT COUNT(*) FROM activity_calendar_assignment WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
                    (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
                ).fetchone()[0]
            ),
            "relationship_lags": int(
                self.connection.execute(
                    "SELECT COUNT(*) FROM relationship_lag_calendar_assignment WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
                    (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
                ).fetchone()[0]
            ),
            "resources": 0,
        }
        if self._table_exists("p6_resource_master"):
            counts["resources"] = int(
                self.connection.execute(
                    "SELECT COUNT(*) FROM p6_resource_master WHERE tenant_id=? AND project_id=? AND calendar_id=?",
                    (scope.tenant_id, scope.project_id, calendar_id),
                ).fetchone()[0]
            )
        return counts

    def reassign_assignments(
        self,
        scope: BackendScope,
        calendar_id: str,
        calendar_version: str,
        *,
        target_calendar_id: str,
        target_calendar_version: str,
    ) -> dict[str, int]:
        """Move every assignment off ``calendar_id`` onto the target (p.552).

        The rows are updated, never deleted: "Select Replacement Calendar: Choose
        to reassign the selected calendar's assignments to a calendar that you
        specify" (p.552). Record revisions move with the row so a concurrent
        reader of the assignment cannot miss the change.
        """
        scope.validate()
        if (target_calendar_id, target_calendar_version) == (calendar_id, calendar_version):
            raise CalendarPersistenceError("CALENDAR_CANNOT_REASSIGN_TO_ITSELF")
        if self.get(scope, target_calendar_id, target_calendar_version) is None:
            raise CalendarPersistenceError("REPLACEMENT_CALENDAR_NOT_FOUND")
        moved = {
            "activities": self.connection.execute(
                "UPDATE activity_calendar_assignment SET calendar_id=?,calendar_version=?,record_revision=record_revision+1 "
                "WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
                (target_calendar_id, target_calendar_version,
                 scope.tenant_id, scope.project_id, calendar_id, calendar_version),
            ).rowcount,
            "relationship_lags": self.connection.execute(
                "UPDATE relationship_lag_calendar_assignment SET calendar_id=?,calendar_version=?,record_revision=record_revision+1 "
                "WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
                (target_calendar_id, target_calendar_version,
                 scope.tenant_id, scope.project_id, calendar_id, calendar_version),
            ).rowcount,
            "resources": 0,
        }
        if self._table_exists("p6_resource_master"):
            moved["resources"] = self.connection.execute(
                "UPDATE p6_resource_master SET calendar_id=?,record_revision=record_revision+1 "
                "WHERE tenant_id=? AND project_id=? AND calendar_id=?",
                (target_calendar_id, scope.tenant_id, scope.project_id, calendar_id),
            ).rowcount
        return moved

    def find_default_global(self, scope: BackendScope) -> CalendarMaster | None:
        """The one calendar the Default checkbox marks (p.551/p.667)."""
        scope.validate()
        rows = self.list(scope)
        for calendar in rows:
            if calendar.calendar_type == "global" and calendar.is_default_global:
                return calendar
        return None

    def set_default_global(
        self, scope: BackendScope, calendar_id: str, calendar_version: str
    ) -> CalendarMaster:
        """Mark one global calendar as the default, clearing any other (p.551).

        "Mark the appropriate Default checkbox to change the default global
        calendar" describes a single marker: checking a new one moves the flag, it
        does not add a second default.
        """
        was_in_transaction = self.connection.in_transaction
        target = self.get(scope, calendar_id, calendar_version)
        if target is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        if target.calendar_type != "global":
            raise CalendarPersistenceError("DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR")
        self.connection.execute(
            "UPDATE calendar_master SET is_default_global=0 WHERE tenant_id=? AND project_id=? AND calendar_type='global' AND is_default_global=1",
            (scope.tenant_id, scope.project_id),
        )
        self.connection.execute(
            "UPDATE calendar_master SET is_default_global=1,record_revision=record_revision+1 "
            "WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
            (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        )
        if not was_in_transaction:
            self.connection.commit()
        stored = self.get(scope, calendar_id, calendar_version)
        if stored is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        return stored

    def set_resource_sharing(
        self,
        scope: BackendScope,
        calendar_id: str,
        calendar_version: str,
        *,
        sharing: str,
        assigned_resource_id: str | None = None,
    ) -> CalendarMaster:
        """Convert a resource calendar between shared and personal (p.551/p.170).

        ``assigned_resource_id`` covers the p.170 sub-case: "If no resources are
        assigned to the calendar, the Select Resource dialog box appears. Select a
        resource to assign to the calendar." The calendar is deliberately not
        renamed: "The calendar is not renamed when it is converted from a shared
        resource calendar to a personal resource calendar."
        """
        was_in_transaction = self.connection.in_transaction
        calendar = self.get(scope, calendar_id, calendar_version)
        if calendar is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        if calendar.calendar_type != "resource":
            raise CalendarPersistenceError("SHARING_REQUIRES_RESOURCE_CALENDAR")
        if sharing not in {"shared", "personal"}:
            raise CalendarPersistenceError("INVALID_RESOURCE_SHARING")
        self.connection.execute(
            "UPDATE calendar_master SET resource_sharing=?,record_revision=record_revision+1 "
            "WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
            (sharing, scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        )
        if assigned_resource_id is not None:
            if not self._table_exists("p6_resource_master"):
                raise CalendarPersistenceError("RESOURCE_NOT_FOUND")
            updated = self.connection.execute(
                "UPDATE p6_resource_master SET calendar_id=?,record_revision=record_revision+1 "
                "WHERE tenant_id=? AND project_id=? AND resource_id=?",
                (calendar_id, scope.tenant_id, scope.project_id, assigned_resource_id),
            ).rowcount
            if updated != 1:
                raise CalendarPersistenceError("RESOURCE_NOT_FOUND")
        if not was_in_transaction:
            self.connection.commit()
        stored = self.get(scope, calendar_id, calendar_version)
        if stored is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        return stored


class SQLiteCalendarAssignmentRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save_activity(self, assignment: ActivityCalendarAssignmentMaster, expected_revision: int | None = None) -> ActivityCalendarAssignmentMaster:
        was_in_transaction = self.connection.in_transaction
        assignment.validate()
        row = self.connection.execute(
            "SELECT calendar_id,calendar_version,record_revision,project_revision FROM activity_calendar_assignment "
            "WHERE tenant_id=? AND project_id=? AND activity_id=?",
            (assignment.scope.tenant_id, assignment.scope.project_id, assignment.activity_id),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise CalendarPersistenceError("REVISION_CONFLICT")
            stored = ActivityCalendarAssignmentMaster(assignment.scope, assignment.activity_id, assignment.calendar_id, assignment.calendar_version, 1)
            self.connection.execute(
                "INSERT INTO activity_calendar_assignment VALUES (?,?,?,?,?,?,?)",
                (stored.scope.tenant_id, stored.scope.project_id, stored.scope.project_revision,
                 stored.activity_id, stored.calendar_id, stored.calendar_version, 1),
            )
            if not was_in_transaction:
                self.connection.commit()
            return stored
        if int(row[3]) != assignment.scope.project_revision or expected_revision != int(row[2]):
            raise CalendarPersistenceError("REVISION_CONFLICT")
        stored = ActivityCalendarAssignmentMaster(assignment.scope, assignment.activity_id, assignment.calendar_id, assignment.calendar_version, int(row[2]) + 1)
        cursor = self.connection.execute(
            "UPDATE activity_calendar_assignment SET project_revision=?,calendar_id=?,calendar_version=?,record_revision=? "
            "WHERE tenant_id=? AND project_id=? AND activity_id=? AND record_revision=?",
            (stored.scope.project_revision, stored.calendar_id, stored.calendar_version, stored.record_revision,
             stored.scope.tenant_id, stored.scope.project_id, stored.activity_id, int(row[2])),
        )
        if cursor.rowcount != 1:
            if not was_in_transaction:
                self.connection.rollback()
            raise CalendarPersistenceError("REVISION_CONFLICT")
        if not was_in_transaction:
                self.connection.commit()
        return stored

    def save_relationship_lag(self, assignment: RelationshipLagCalendarAssignmentMaster, expected_revision: int | None = None) -> RelationshipLagCalendarAssignmentMaster:
        was_in_transaction = self.connection.in_transaction
        assignment.validate()
        row = self.connection.execute(
            "SELECT option,calendar_id,calendar_version,record_revision,project_revision FROM relationship_lag_calendar_assignment "
            "WHERE tenant_id=? AND project_id=? AND relationship_id=?",
            (assignment.scope.tenant_id, assignment.scope.project_id, assignment.relationship_id),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise CalendarPersistenceError("REVISION_CONFLICT")
            stored = RelationshipLagCalendarAssignmentMaster(
                assignment.scope, assignment.relationship_id, assignment.option,
                assignment.calendar_id, assignment.calendar_version, 1,
            )
            self.connection.execute(
                "INSERT INTO relationship_lag_calendar_assignment VALUES (?,?,?,?,?,?,?,?)",
                (stored.scope.tenant_id, stored.scope.project_id, stored.scope.project_revision,
                 stored.relationship_id, stored.option.value, stored.calendar_id,
                 stored.calendar_version, 1),
            )
            if not was_in_transaction:
                self.connection.commit()
            return stored
        if int(row[4]) != assignment.scope.project_revision or expected_revision != int(row[3]):
            raise CalendarPersistenceError("REVISION_CONFLICT")
        stored = RelationshipLagCalendarAssignmentMaster(
            assignment.scope, assignment.relationship_id, assignment.option,
            assignment.calendar_id, assignment.calendar_version, int(row[3]) + 1,
        )
        cursor = self.connection.execute(
            "UPDATE relationship_lag_calendar_assignment SET project_revision=?,option=?,calendar_id=?,calendar_version=?,record_revision=? "
            "WHERE tenant_id=? AND project_id=? AND relationship_id=? AND record_revision=?",
            (stored.scope.project_revision, stored.option.value, stored.calendar_id, stored.calendar_version,
             stored.record_revision, stored.scope.tenant_id, stored.scope.project_id,
             stored.relationship_id, int(row[3])),
        )
        if cursor.rowcount != 1:
            if not was_in_transaction:
                self.connection.rollback()
            raise CalendarPersistenceError("REVISION_CONFLICT")
        if not was_in_transaction:
                self.connection.commit()
        return stored

    def get_activity(self, scope: BackendScope, activity_id: str) -> ActivityCalendarAssignmentMaster | None:
        scope.validate()
        row = self.connection.execute(
            "SELECT activity_id,calendar_id,calendar_version,record_revision,project_revision "
            "FROM activity_calendar_assignment WHERE tenant_id=? AND project_id=? AND activity_id=?",
            (scope.tenant_id, scope.project_id, activity_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[4]) != scope.project_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        return ActivityCalendarAssignmentMaster(scope, str(row[0]), str(row[1]), str(row[2]), int(row[3]))

    def list_activities(self, scope: BackendScope) -> tuple[ActivityCalendarAssignmentMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT activity_id,calendar_id,calendar_version,record_revision "
            "FROM activity_calendar_assignment WHERE tenant_id=? AND project_id=? AND project_revision=? "
            "ORDER BY activity_id",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(ActivityCalendarAssignmentMaster(scope, str(r[0]), str(r[1]), str(r[2]), int(r[3])) for r in rows)

    def get_relationship_lag(self, scope: BackendScope, relationship_id: str) -> RelationshipLagCalendarAssignmentMaster | None:
        scope.validate()
        row = self.connection.execute(
            "SELECT relationship_id,option,calendar_id,calendar_version,record_revision,project_revision "
            "FROM relationship_lag_calendar_assignment WHERE tenant_id=? AND project_id=? AND relationship_id=?",
            (scope.tenant_id, scope.project_id, relationship_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[5]) != scope.project_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        return RelationshipLagCalendarAssignmentMaster(
            scope, str(row[0]), RelationshipLagCalendar(str(row[1])),
            row[2], row[3], int(row[4])
        )

    def list_relationship_lag(self, scope: BackendScope) -> tuple[RelationshipLagCalendarAssignmentMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT relationship_id,option,calendar_id,calendar_version,record_revision "
            "FROM relationship_lag_calendar_assignment WHERE tenant_id=? AND project_id=? AND project_revision=? "
            "ORDER BY relationship_id",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(
            RelationshipLagCalendarAssignmentMaster(
                scope, str(r[0]), RelationshipLagCalendar(str(r[1])),
                r[2], r[3], int(r[4])
            )
            for r in rows
        )


class PostgresCalendarAssignmentRepositoryReadMixin:
    def get_activity(self, scope: BackendScope, activity_id: str) -> ActivityCalendarAssignmentMaster | None:
        scope.validate()
        row = self.connection.execute(
            "SELECT activity_id,calendar_id,calendar_version,record_revision,project_revision "
            "FROM activity_calendar_assignment WHERE tenant_id=%s AND project_id=%s AND activity_id=%s",
            (scope.tenant_id, scope.project_id, activity_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[4]) != scope.project_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        return ActivityCalendarAssignmentMaster(scope, str(row[0]), str(row[1]), str(row[2]), int(row[3]))

    def list_activities(self, scope: BackendScope) -> tuple[ActivityCalendarAssignmentMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT activity_id,calendar_id,calendar_version,record_revision "
            "FROM activity_calendar_assignment WHERE tenant_id=%s AND project_id=%s AND project_revision=%s "
            "ORDER BY activity_id",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(ActivityCalendarAssignmentMaster(scope, str(r[0]), str(r[1]), str(r[2]), int(r[3])) for r in rows)

    def get_relationship_lag(self, scope: BackendScope, relationship_id: str) -> RelationshipLagCalendarAssignmentMaster | None:
        scope.validate()
        row = self.connection.execute(
            "SELECT relationship_id,option,calendar_id,calendar_version,record_revision,project_revision "
            "FROM relationship_lag_calendar_assignment WHERE tenant_id=%s AND project_id=%s AND relationship_id=%s",
            (scope.tenant_id, scope.project_id, relationship_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[5]) != scope.project_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        return RelationshipLagCalendarAssignmentMaster(
            scope, str(row[0]), RelationshipLagCalendar(str(row[1])),
            row[2], row[3], int(row[4])
        )

    def list_relationship_lag(self, scope: BackendScope) -> tuple[RelationshipLagCalendarAssignmentMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT relationship_id,option,calendar_id,calendar_version,record_revision "
            "FROM relationship_lag_calendar_assignment WHERE tenant_id=%s AND project_id=%s AND project_revision=%s "
            "ORDER BY relationship_id",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(
            RelationshipLagCalendarAssignmentMaster(
                scope, str(r[0]), RelationshipLagCalendar(str(r[1])),
                r[2], r[3], int(r[4])
            )
            for r in rows
        )


class PostgresCalendarMasterRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS calendar_master ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "calendar_id TEXT NOT NULL, calendar_version TEXT NOT NULL, kind TEXT NOT NULL, "
            "name TEXT NOT NULL, record_revision BIGINT NOT NULL, "
            "base_calendar_id TEXT, base_calendar_version TEXT, calendar_type TEXT NOT NULL DEFAULT 'project', "
            "PRIMARY KEY (tenant_id, project_id, calendar_id, calendar_version))"
        )
        self.connection.execute("ALTER TABLE calendar_master ADD COLUMN IF NOT EXISTS base_calendar_id TEXT")
        self.connection.execute("ALTER TABLE calendar_master ADD COLUMN IF NOT EXISTS base_calendar_version TEXT")
        self.connection.execute("ALTER TABLE calendar_master ADD COLUMN IF NOT EXISTS calendar_type TEXT NOT NULL DEFAULT 'project'")
        self.connection.execute("ALTER TABLE calendar_master ADD COLUMN IF NOT EXISTS is_default_global BOOLEAN NOT NULL DEFAULT FALSE")
        self.connection.execute("ALTER TABLE calendar_master ADD COLUMN IF NOT EXISTS resource_sharing TEXT")
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS activity_calendar_assignment ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "activity_id TEXT NOT NULL, calendar_id TEXT NOT NULL, calendar_version TEXT NOT NULL, "
            "record_revision BIGINT NOT NULL, PRIMARY KEY (tenant_id, project_id, activity_id))"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS relationship_lag_calendar_assignment ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "relationship_id TEXT NOT NULL, option TEXT NOT NULL, calendar_id TEXT, "
            "calendar_version TEXT, record_revision BIGINT NOT NULL, "
            "PRIMARY KEY (tenant_id, project_id, relationship_id))"
        )

    def save(self, calendar: CalendarMaster, expected_revision: int | None = None) -> CalendarMaster:
        calendar.validate()
        row = self.connection.execute(
            "SELECT kind,name,record_revision,project_revision,base_calendar_id,base_calendar_version,calendar_type,"
            "is_default_global,resource_sharing FROM calendar_master "
            "WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s FOR UPDATE",
            (calendar.scope.tenant_id, calendar.scope.project_id, calendar.calendar_id, calendar.calendar_version),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise CalendarPersistenceError("REVISION_CONFLICT")
            self.connection.execute(
                "INSERT INTO calendar_master (tenant_id,project_id,project_revision,calendar_id,calendar_version,kind,name,record_revision,base_calendar_id,base_calendar_version,calendar_type,is_default_global,resource_sharing) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (calendar.scope.tenant_id, calendar.scope.project_id, calendar.scope.project_revision,
                 calendar.calendar_id, calendar.calendar_version, calendar.kind, calendar.name, 1,
                 calendar.base_calendar_id, calendar.base_calendar_version, calendar.calendar_type,
                 calendar.is_default_global, calendar.resource_sharing),
            )
            return CalendarMaster(calendar.scope, calendar.calendar_id, calendar.calendar_version, calendar.kind, calendar.name, 1, calendar.base_calendar_id, calendar.base_calendar_version, calendar.calendar_type, calendar.is_default_global, calendar.resource_sharing)
        if int(row[3]) != calendar.scope.project_revision or expected_revision != int(row[2]):
            raise CalendarPersistenceError("REVISION_CONFLICT")
        revision = int(row[2]) + 1
        self.connection.execute(
            "UPDATE calendar_master SET project_revision=%s,kind=%s,name=%s,record_revision=%s,base_calendar_id=%s,base_calendar_version=%s,calendar_type=%s,is_default_global=%s,resource_sharing=%s "
            "WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s AND record_revision=%s",
            (calendar.scope.project_revision, calendar.kind, calendar.name, revision,
             calendar.base_calendar_id, calendar.base_calendar_version, calendar.calendar_type,
             calendar.is_default_global, calendar.resource_sharing,
             calendar.scope.tenant_id, calendar.scope.project_id, calendar.calendar_id,
             calendar.calendar_version, int(row[2])),
        )
        return CalendarMaster(calendar.scope, calendar.calendar_id, calendar.calendar_version, calendar.kind, calendar.name, revision, calendar.base_calendar_id, calendar.base_calendar_version, calendar.calendar_type, calendar.is_default_global, calendar.resource_sharing)

    def delete(self, scope: BackendScope, calendar_id: str, calendar_version: str, *, expected_revision: int, reassign_to: tuple[str, str] | None = None) -> bool:
        scope.validate()
        if isinstance(expected_revision, bool) or expected_revision < 1:
            raise CalendarPersistenceError("INVALID_EXPECTED_REVISION")
        row = self.connection.execute(
            "SELECT record_revision,project_revision FROM calendar_master WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s FOR UPDATE",
            (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        ).fetchone()
        if row is None:
            return False
        if int(row[1]) != scope.project_revision or int(row[0]) != expected_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        for table in ("calendar_exception", "calendar_master_snapshot", "calendar_work_hour_rule"):
            self.connection.execute(f"DELETE FROM {table} WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s", (scope.tenant_id, scope.project_id, calendar_id, calendar_version))
        if reassign_to is None:
            for table in ("activity_calendar_assignment", "relationship_lag_calendar_assignment"):
                self.connection.execute(f"DELETE FROM {table} WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s", (scope.tenant_id, scope.project_id, calendar_id, calendar_version))
        else:
            # Same p.552 contract as the SQLite repository: assignments move, they
            # are not dropped, so a delete cannot unassign an activity silently.
            self.reassign_assignments(
                scope,
                calendar_id,
                calendar_version,
                target_calendar_id=reassign_to[0],
                target_calendar_version=reassign_to[1],
            )
        self.connection.execute("DELETE FROM calendar_master WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s AND record_revision=%s", (scope.tenant_id, scope.project_id, calendar_id, calendar_version, expected_revision))
        return True

    def count_assignments(self, scope: BackendScope, calendar_id: str, calendar_version: str) -> dict[str, int]:
        """Assignment census for the p.169 step-4 branch (see the SQLite twin)."""
        scope.validate()
        counts = {}
        for key, table in (("activities", "activity_calendar_assignment"), ("relationship_lags", "relationship_lag_calendar_assignment")):
            row = self.connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s",
                (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
            ).fetchone()
            counts[key] = int(row[0])
        row = self.connection.execute(
            "SELECT COUNT(*) FROM p6_resource_master WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s",
            (scope.tenant_id, scope.project_id, calendar_id),
        ).fetchone()
        counts["resources"] = int(row[0])
        return counts

    def reassign_assignments(
        self,
        scope: BackendScope,
        calendar_id: str,
        calendar_version: str,
        *,
        target_calendar_id: str,
        target_calendar_version: str,
    ) -> dict[str, int]:
        scope.validate()
        if (target_calendar_id, target_calendar_version) == (calendar_id, calendar_version):
            raise CalendarPersistenceError("CALENDAR_CANNOT_REASSIGN_TO_ITSELF")
        if self.get(scope, target_calendar_id, target_calendar_version) is None:
            raise CalendarPersistenceError("REPLACEMENT_CALENDAR_NOT_FOUND")
        moved = {}
        for key, table in (("activities", "activity_calendar_assignment"), ("relationship_lags", "relationship_lag_calendar_assignment")):
            moved[key] = self.connection.execute(
                f"UPDATE {table} SET calendar_id=%s,calendar_version=%s,record_revision=record_revision+1 "
                "WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s",
                (target_calendar_id, target_calendar_version,
                 scope.tenant_id, scope.project_id, calendar_id, calendar_version),
            ).rowcount
        moved["resources"] = self.connection.execute(
            "UPDATE p6_resource_master SET calendar_id=%s,record_revision=record_revision+1 "
            "WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s",
            (target_calendar_id, scope.tenant_id, scope.project_id, calendar_id),
        ).rowcount
        return moved

    def find_default_global(self, scope: BackendScope) -> CalendarMaster | None:
        scope.validate()
        for calendar in self.list(scope):
            if calendar.calendar_type == "global" and calendar.is_default_global:
                return calendar
        return None

    def set_default_global(
        self, scope: BackendScope, calendar_id: str, calendar_version: str
    ) -> CalendarMaster:
        target = self.get(scope, calendar_id, calendar_version)
        if target is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        if target.calendar_type != "global":
            raise CalendarPersistenceError("DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR")
        self.connection.execute(
            "UPDATE calendar_master SET is_default_global=FALSE WHERE tenant_id=%s AND project_id=%s AND calendar_type='global' AND is_default_global=TRUE",
            (scope.tenant_id, scope.project_id),
        )
        self.connection.execute(
            "UPDATE calendar_master SET is_default_global=TRUE,record_revision=record_revision+1 "
            "WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s",
            (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        )
        stored = self.get(scope, calendar_id, calendar_version)
        if stored is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        return stored

    def set_resource_sharing(
        self,
        scope: BackendScope,
        calendar_id: str,
        calendar_version: str,
        *,
        sharing: str,
        assigned_resource_id: str | None = None,
    ) -> CalendarMaster:
        calendar = self.get(scope, calendar_id, calendar_version)
        if calendar is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        if calendar.calendar_type != "resource":
            raise CalendarPersistenceError("SHARING_REQUIRES_RESOURCE_CALENDAR")
        if sharing not in {"shared", "personal"}:
            raise CalendarPersistenceError("INVALID_RESOURCE_SHARING")
        self.connection.execute(
            "UPDATE calendar_master SET resource_sharing=%s,record_revision=record_revision+1 "
            "WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s",
            (sharing, scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        )
        if assigned_resource_id is not None:
            updated = self.connection.execute(
                "UPDATE p6_resource_master SET calendar_id=%s,record_revision=record_revision+1 "
                "WHERE tenant_id=%s AND project_id=%s AND resource_id=%s",
                (calendar_id, scope.tenant_id, scope.project_id, assigned_resource_id),
            ).rowcount
            if updated != 1:
                raise CalendarPersistenceError("RESOURCE_NOT_FOUND")
        stored = self.get(scope, calendar_id, calendar_version)
        if stored is None:
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND")
        return stored

    def get(self, scope: BackendScope, calendar_id: str, calendar_version: str) -> CalendarMaster | None:
        scope.validate()
        row = self.connection.execute(
            "SELECT kind,name,record_revision,project_revision,base_calendar_id,base_calendar_version,calendar_type,"
            "is_default_global,resource_sharing FROM calendar_master "
            "WHERE tenant_id=%s AND project_id=%s AND calendar_id=%s AND calendar_version=%s",
            (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        ).fetchone()
        if row is None:
            return None
        if int(row[3]) != scope.project_revision:
            raise CalendarPersistenceError("REVISION_CONFLICT")
        return CalendarMaster(scope, calendar_id, calendar_version, str(row[0]), str(row[1]), int(row[2]), row[4], row[5], str(row[6]), bool(row[7]), row[8])

    def list(self, scope: BackendScope) -> tuple[CalendarMaster, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT calendar_id,calendar_version,kind,name,record_revision,base_calendar_id,base_calendar_version,calendar_type,"
            "is_default_global,resource_sharing FROM calendar_master "
            "WHERE tenant_id=%s AND project_id=%s AND project_revision=%s ORDER BY calendar_id,calendar_version",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(CalendarMaster(scope, str(r[0]), str(r[1]), str(r[2]), str(r[3]), int(r[4]), r[5], r[6], str(r[7]), bool(r[8]), r[9]) for r in rows)


class PostgresCalendarAssignmentRepository(PostgresCalendarAssignmentRepositoryReadMixin):
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def save_activity(self, assignment: ActivityCalendarAssignmentMaster, expected_revision: int | None = None) -> ActivityCalendarAssignmentMaster:
        assignment.validate()
        row = self.connection.execute(
            "SELECT calendar_id,calendar_version,record_revision,project_revision "
            "FROM activity_calendar_assignment WHERE tenant_id=%s AND project_id=%s AND activity_id=%s FOR UPDATE",
            (assignment.scope.tenant_id, assignment.scope.project_id, assignment.activity_id),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise CalendarPersistenceError("REVISION_CONFLICT")
            self.connection.execute(
                "INSERT INTO activity_calendar_assignment VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (assignment.scope.tenant_id, assignment.scope.project_id, assignment.scope.project_revision,
                 assignment.activity_id, assignment.calendar_id, assignment.calendar_version, 1),
            )
            return ActivityCalendarAssignmentMaster(assignment.scope, assignment.activity_id, assignment.calendar_id, assignment.calendar_version, 1)
        if int(row[3]) != assignment.scope.project_revision or expected_revision != int(row[2]):
            raise CalendarPersistenceError("REVISION_CONFLICT")
        revision = int(row[2]) + 1
        self.connection.execute(
            "UPDATE activity_calendar_assignment SET project_revision=%s,calendar_id=%s,calendar_version=%s,record_revision=%s "
            "WHERE tenant_id=%s AND project_id=%s AND activity_id=%s AND record_revision=%s",
            (assignment.scope.project_revision, assignment.calendar_id, assignment.calendar_version, revision,
             assignment.scope.tenant_id, assignment.scope.project_id, assignment.activity_id, int(row[2])),
        )
        return ActivityCalendarAssignmentMaster(assignment.scope, assignment.activity_id, assignment.calendar_id, assignment.calendar_version, revision)

    def save_relationship_lag(self, assignment: RelationshipLagCalendarAssignmentMaster, expected_revision: int | None = None) -> RelationshipLagCalendarAssignmentMaster:
        assignment.validate()
        row = self.connection.execute(
            "SELECT option,calendar_id,calendar_version,record_revision,project_revision "
            "FROM relationship_lag_calendar_assignment WHERE tenant_id=%s AND project_id=%s AND relationship_id=%s FOR UPDATE",
            (assignment.scope.tenant_id, assignment.scope.project_id, assignment.relationship_id),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise CalendarPersistenceError("REVISION_CONFLICT")
            self.connection.execute(
                "INSERT INTO relationship_lag_calendar_assignment VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (assignment.scope.tenant_id, assignment.scope.project_id, assignment.scope.project_revision,
                 assignment.relationship_id, assignment.option.value, assignment.calendar_id,
                 assignment.calendar_version, 1),
            )
            return RelationshipLagCalendarAssignmentMaster(
                assignment.scope, assignment.relationship_id, assignment.option,
                assignment.calendar_id, assignment.calendar_version, 1
            )
        if int(row[4]) != assignment.scope.project_revision or expected_revision != int(row[3]):
            raise CalendarPersistenceError("REVISION_CONFLICT")
        revision = int(row[3]) + 1
        self.connection.execute(
            "UPDATE relationship_lag_calendar_assignment SET project_revision=%s,option=%s,calendar_id=%s,calendar_version=%s,record_revision=%s "
            "WHERE tenant_id=%s AND project_id=%s AND relationship_id=%s AND record_revision=%s",
            (assignment.scope.project_revision, assignment.option.value, assignment.calendar_id,
             assignment.calendar_version, revision, assignment.scope.tenant_id,
             assignment.scope.project_id, assignment.relationship_id, int(row[3])),
        )
        return RelationshipLagCalendarAssignmentMaster(
            assignment.scope, assignment.relationship_id, assignment.option,
            assignment.calendar_id, assignment.calendar_version, revision
        )
