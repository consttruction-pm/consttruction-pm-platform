"""
Admin, Financial Period Calendars (Help G57535-02 printed p.21).

"P6 Professional enables you to define your organization's global financial period
calendars in the Financial Period Calendars dialog box", and the printed procedure is
four steps long: choose Admin, Financial Period Calendars; click Add; type a name in
the Financial Period Calendar Name field; "If you want this calendar to be the default
financial period calendar to be assigned to new projects and projects imported without
a financial period calendar, mar the Default option".

Two things follow from that text and are enforced here rather than left to the window:

* the register belongs to the organization, not to one project, so the key is
  (tenant_id, calendar_id) and no project revision is involved;
* "the default financial period calendar" is singular, which the Ch.14 Assign
  Financial Period Calendars dialog box confirms with one Default column, so marking a
  second calendar default moves the flag instead of leaving two defaults.

Calendars are also what a period belongs to: p.24 makes the user click "the financial
period calendar containing the period you want to delete", and the Ch.14 Financial
Periods of Calendar dialog box stores period performance "for any predefined period
contained in the financial period calendar assigned to the project". The assignment
table below is that link; the periods themselves stay in p6_financial_period.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Callable, Protocol


class P6FinancialPeriodCalendarError(ValueError):
    """Raised when a financial period calendar, or its assignment, is invalid."""


@dataclass(frozen=True)
class P6FinancialPeriodCalendar:
    tenant_id: str
    calendar_id: str
    name: str
    is_default: bool = False

    def validate(self) -> None:
        for value, code in (
            (self.tenant_id, "TENANT_ID"),
            (self.calendar_id, "CALENDAR_ID"),
            (self.name, "NAME"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise P6FinancialPeriodCalendarError(f"INVALID_{code}")
        if not isinstance(self.is_default, bool):
            raise P6FinancialPeriodCalendarError("INVALID_DEFAULT_FLAG")


@dataclass(frozen=True)
class P6FinancialPeriodCalendarAssignment:
    """The calendar one project uses (Ch.14, Assign Financial Period Calendars)."""

    tenant_id: str
    project_id: str
    calendar_id: str

    def validate(self) -> None:
        for value, code in (
            (self.tenant_id, "TENANT_ID"),
            (self.project_id, "PROJECT_ID"),
            (self.calendar_id, "CALENDAR_ID"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise P6FinancialPeriodCalendarError(f"INVALID_{code}")


class P6FinancialPeriodCalendarRepository(Protocol):
    def upsert(self, calendar: P6FinancialPeriodCalendar) -> P6FinancialPeriodCalendar: ...
    def get(self, tenant_id: str, calendar_id: str) -> P6FinancialPeriodCalendar | None: ...
    def list(self, tenant_id: str) -> tuple[P6FinancialPeriodCalendar, ...]: ...
    def delete(self, tenant_id: str, calendar_id: str) -> bool: ...
    def assign(
        self, assignment: P6FinancialPeriodCalendarAssignment
    ) -> P6FinancialPeriodCalendarAssignment: ...
    def assignment(self, tenant_id: str, project_id: str) -> str | None: ...
    def unassign(self, tenant_id: str, project_id: str) -> bool: ...


class SQLiteP6FinancialPeriodCalendarRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.initialize()

    def initialize(self) -> None:
        """Create the register the Administration dialog reads, if this database has none.

        The Postgres twin exposes the same DDL, and migration step 35 calls it there,
        so a window that lists calendars never depends on a table only the preview
        happens to have.
        """

        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS p6_financial_period_calendar (
                tenant_id TEXT NOT NULL,
                calendar_id TEXT NOT NULL,
                name TEXT NOT NULL,
                is_default INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (tenant_id, calendar_id)
            )
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS p6_financial_period_calendar_assignment (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                calendar_id TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id)
            )
            """
        )
        self.connection.commit()

    def upsert(self, calendar: P6FinancialPeriodCalendar) -> P6FinancialPeriodCalendar:
        calendar.validate()
        row = self.connection.execute(
            "SELECT name,is_default FROM p6_financial_period_calendar "
            "WHERE tenant_id=? AND calendar_id=?",
            (calendar.tenant_id, calendar.calendar_id),
        ).fetchone()
        if row is None:
            self.connection.execute(
                "INSERT INTO p6_financial_period_calendar "
                "(tenant_id,calendar_id,name,is_default) VALUES (?,?,?,?)",
                (
                    calendar.tenant_id,
                    calendar.calendar_id,
                    calendar.name,
                    int(calendar.is_default),
                ),
            )
        elif str(row[0]) != calendar.name:
            # p.22 step 2 is a Modify on the selected calendar: the name is editable,
            # the identity of the row is not.
            self.connection.execute(
                "UPDATE p6_financial_period_calendar SET name=? "
                "WHERE tenant_id=? AND calendar_id=?",
                (calendar.name, calendar.tenant_id, calendar.calendar_id),
            )
        if calendar.is_default:
            self._clear_default(calendar.tenant_id, calendar.calendar_id)
            self.connection.execute(
                "UPDATE p6_financial_period_calendar SET is_default=1 "
                "WHERE tenant_id=? AND calendar_id=?",
                (calendar.tenant_id, calendar.calendar_id),
            )
        # A Modify (p.22 step 2) carries only the name, so an omitted Default box means
        # "leave the flag where it is", and the answer has to report the stored row.
        return self.get(calendar.tenant_id, calendar.calendar_id) or calendar

    def _clear_default(self, tenant_id: str, except_calendar_id: str) -> None:
        self.connection.execute(
            "UPDATE p6_financial_period_calendar SET is_default=0 "
            "WHERE tenant_id=? AND calendar_id<>? AND is_default=1",
            (tenant_id, except_calendar_id),
        )

    def get(self, tenant_id: str, calendar_id: str) -> P6FinancialPeriodCalendar | None:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_TENANT_ID")
        if not isinstance(calendar_id, str) or not calendar_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_CALENDAR_ID")
        row = self.connection.execute(
            "SELECT calendar_id,name,is_default FROM p6_financial_period_calendar "
            "WHERE tenant_id=? AND calendar_id=?",
            (tenant_id, calendar_id),
        ).fetchone()
        if row is None:
            return None
        return P6FinancialPeriodCalendar(
            tenant_id, str(row[0]), str(row[1]), bool(row[2])
        )

    def list(self, tenant_id: str) -> tuple[P6FinancialPeriodCalendar, ...]:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_TENANT_ID")
        rows = self.connection.execute(
            "SELECT calendar_id,name,is_default FROM p6_financial_period_calendar "
            "WHERE tenant_id=? ORDER BY calendar_id",
            (tenant_id,),
        ).fetchall()
        return tuple(
            P6FinancialPeriodCalendar(tenant_id, str(r[0]), str(r[1]), bool(r[2]))
            for r in rows
        )

    def delete(self, tenant_id: str, calendar_id: str) -> bool:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_TENANT_ID")
        if not isinstance(calendar_id, str) or not calendar_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_CALENDAR_ID")
        assigned = self.connection.execute(
            "SELECT project_id FROM p6_financial_period_calendar_assignment "
            "WHERE tenant_id=? AND calendar_id=? ORDER BY project_id LIMIT 1",
            (tenant_id, calendar_id),
        ).fetchone()
        if assigned is not None:
            # The calendar is what the project's periods hang from; dropping it would
            # leave that project without the calendar its register was built on.
            raise P6FinancialPeriodCalendarError("FINANCIAL_PERIOD_CALENDAR_IN_USE")
        cursor = self.connection.execute(
            "DELETE FROM p6_financial_period_calendar WHERE tenant_id=? AND calendar_id=?",
            (tenant_id, calendar_id),
        )
        return cursor.rowcount > 0

    def assign(
        self, assignment: P6FinancialPeriodCalendarAssignment
    ) -> P6FinancialPeriodCalendarAssignment:
        assignment.validate()
        existing = self.assignment(assignment.tenant_id, assignment.project_id)
        if existing == assignment.calendar_id:
            return assignment
        self.connection.execute(
            "INSERT INTO p6_financial_period_calendar_assignment "
            "(tenant_id,project_id,calendar_id) VALUES (?,?,?) "
            "ON CONFLICT(tenant_id,project_id) DO UPDATE SET calendar_id=excluded.calendar_id",
            (assignment.tenant_id, assignment.project_id, assignment.calendar_id),
        )
        return assignment

    def assignment(self, tenant_id: str, project_id: str) -> str | None:
        row = self.connection.execute(
            "SELECT calendar_id FROM p6_financial_period_calendar_assignment "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        return None if row is None else str(row[0])

    def unassign(self, tenant_id: str, project_id: str) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM p6_financial_period_calendar_assignment "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        )
        return cursor.rowcount > 0


@dataclass(frozen=True)
class P6FinancialPeriodCalendarApplicationService:
    """Owns the transaction boundary; the repository owns the rows.

    The calendar check that a period delete depends on (p.24: the user clicks the
    calendar "containing the period") is a callback, the same way the past-period-
    actuals guard is: it runs inside this transaction, so a period written between a
    read and the delete still refuses it.
    """

    repository: P6FinancialPeriodCalendarRepository
    transaction_manager: object

    def save(self, calendar: P6FinancialPeriodCalendar) -> P6FinancialPeriodCalendar:
        calendar.validate()
        with self.transaction_manager.transaction():
            return self.repository.upsert(calendar)

    def read(self, tenant_id: str, calendar_id: str) -> P6FinancialPeriodCalendar | None:
        with self.transaction_manager.transaction():
            return self.repository.get(tenant_id, calendar_id)

    def list(self, tenant_id: str) -> tuple[P6FinancialPeriodCalendar, ...]:
        with self.transaction_manager.transaction():
            return self.repository.list(tenant_id)

    def default_calendar(self, tenant_id: str) -> P6FinancialPeriodCalendar | None:
        """The one calendar new and imported projects get (p.21 step 4)."""

        return next(
            (calendar for calendar in self.list(tenant_id) if calendar.is_default), None
        )

    def delete(
        self,
        tenant_id: str,
        calendar_id: str,
        *,
        has_periods: Callable[[str, str], bool] = lambda *_args: False,
    ) -> bool:
        with self.transaction_manager.transaction():
            if has_periods(tenant_id, calendar_id):
                raise P6FinancialPeriodCalendarError(
                    "FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS"
                )
            return self.repository.delete(tenant_id, calendar_id)

    def assign(
        self, tenant_id: str, project_id: str, calendar_id: str
    ) -> P6FinancialPeriodCalendarAssignment:
        assignment = P6FinancialPeriodCalendarAssignment(tenant_id, project_id, calendar_id)
        assignment.validate()
        with self.transaction_manager.transaction():
            if self.repository.get(tenant_id, calendar_id) is None:
                raise P6FinancialPeriodCalendarError(
                    "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND"
                )
            return self.repository.assign(assignment)

    def assignment(self, tenant_id: str, project_id: str) -> str | None:
        with self.transaction_manager.transaction():
            return self.repository.assignment(tenant_id, project_id)

    def effective_calendar(
        self, tenant_id: str, project_id: str
    ) -> P6FinancialPeriodCalendar | None:
        """The assigned calendar, or the default one when the project has none.

        p.21 step 4 defines the default as "the default financial period calendar to
        be assigned to new projects and projects imported without a financial period
        calendar", so an unassigned project reads through the default rather than
        having no calendar at all.
        """

        assigned = self.assignment(tenant_id, project_id)
        if assigned is not None:
            return self.read(tenant_id, assigned)
        return self.default_calendar(tenant_id)

    def unassign(self, tenant_id: str, project_id: str) -> bool:
        with self.transaction_manager.transaction():
            return self.repository.unassign(tenant_id, project_id)


class PostgresP6FinancialPeriodCalendarRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_financial_period_calendar ("
            "tenant_id TEXT NOT NULL, calendar_id TEXT NOT NULL, name TEXT NOT NULL, "
            "is_default SMALLINT NOT NULL DEFAULT 0, "
            "PRIMARY KEY (tenant_id, calendar_id))"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_financial_period_calendar_assignment ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, calendar_id TEXT NOT NULL, "
            "PRIMARY KEY (tenant_id, project_id))"
        )

    def upsert(self, calendar: P6FinancialPeriodCalendar) -> P6FinancialPeriodCalendar:
        calendar.validate()
        self.connection.execute(
            "INSERT INTO p6_financial_period_calendar "
            "(tenant_id,calendar_id,name,is_default) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id,calendar_id) DO UPDATE SET name=excluded.name",
            (
                calendar.tenant_id,
                calendar.calendar_id,
                calendar.name,
                int(calendar.is_default),
            ),
        )
        if calendar.is_default:
            self.connection.execute(
                "UPDATE p6_financial_period_calendar SET is_default=0 "
                "WHERE tenant_id=%s AND calendar_id<>%s AND is_default=1",
                (calendar.tenant_id, calendar.calendar_id),
            )
            self.connection.execute(
                "UPDATE p6_financial_period_calendar SET is_default=1 "
                "WHERE tenant_id=%s AND calendar_id=%s",
                (calendar.tenant_id, calendar.calendar_id),
            )
        # Same stored-row answer as the SQLite twin: a Modify that names only a new
        # title must not report a default flag the row never lost.
        return self.get(calendar.tenant_id, calendar.calendar_id) or calendar

    def get(self, tenant_id: str, calendar_id: str) -> P6FinancialPeriodCalendar | None:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_TENANT_ID")
        if not isinstance(calendar_id, str) or not calendar_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_CALENDAR_ID")
        row = self.connection.execute(
            "SELECT calendar_id,name,is_default FROM p6_financial_period_calendar "
            "WHERE tenant_id=%s AND calendar_id=%s",
            (tenant_id, calendar_id),
        ).fetchone()
        if row is None:
            return None
        return P6FinancialPeriodCalendar(
            tenant_id, str(row[0]), str(row[1]), bool(row[2])
        )

    def list(self, tenant_id: str) -> tuple[P6FinancialPeriodCalendar, ...]:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_TENANT_ID")
        rows = self.connection.execute(
            "SELECT calendar_id,name,is_default FROM p6_financial_period_calendar "
            "WHERE tenant_id=%s ORDER BY calendar_id",
            (tenant_id,),
        ).fetchall()
        return tuple(
            P6FinancialPeriodCalendar(tenant_id, str(r[0]), str(r[1]), bool(r[2]))
            for r in rows
        )

    def delete(self, tenant_id: str, calendar_id: str) -> bool:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_TENANT_ID")
        if not isinstance(calendar_id, str) or not calendar_id.strip():
            raise P6FinancialPeriodCalendarError("INVALID_CALENDAR_ID")
        assigned = self.connection.execute(
            "SELECT project_id FROM p6_financial_period_calendar_assignment "
            "WHERE tenant_id=%s AND calendar_id=%s ORDER BY project_id LIMIT 1",
            (tenant_id, calendar_id),
        ).fetchone()
        if assigned is not None:
            raise P6FinancialPeriodCalendarError("FINANCIAL_PERIOD_CALENDAR_IN_USE")
        cursor = self.connection.execute(
            "DELETE FROM p6_financial_period_calendar "
            "WHERE tenant_id=%s AND calendar_id=%s",
            (tenant_id, calendar_id),
        )
        return cursor.rowcount > 0

    def assign(
        self, assignment: P6FinancialPeriodCalendarAssignment
    ) -> P6FinancialPeriodCalendarAssignment:
        assignment.validate()
        self.connection.execute(
            "INSERT INTO p6_financial_period_calendar_assignment "
            "(tenant_id,project_id,calendar_id) VALUES (%s,%s,%s) "
            "ON CONFLICT (tenant_id,project_id) "
            "DO UPDATE SET calendar_id=excluded.calendar_id",
            (assignment.tenant_id, assignment.project_id, assignment.calendar_id),
        )
        return assignment

    def assignment(self, tenant_id: str, project_id: str) -> str | None:
        row = self.connection.execute(
            "SELECT calendar_id FROM p6_financial_period_calendar_assignment "
            "WHERE tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        ).fetchone()
        return None if row is None else str(row[0])

    def unassign(self, tenant_id: str, project_id: str) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM p6_financial_period_calendar_assignment "
            "WHERE tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        )
        return cursor.rowcount > 0


__all__ = [
    "P6FinancialPeriodCalendar",
    "P6FinancialPeriodCalendarApplicationService",
    "P6FinancialPeriodCalendarAssignment",
    "P6FinancialPeriodCalendarError",
    "PostgresP6FinancialPeriodCalendarRepository",
    "SQLiteP6FinancialPeriodCalendarRepository",
]
