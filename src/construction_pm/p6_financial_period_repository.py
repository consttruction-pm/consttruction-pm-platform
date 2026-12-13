from __future__ import annotations

import calendar
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION


class P6FinancialPeriodPersistenceError(ValueError):
    """Raised when financial-period metadata is invalid or conflicts."""


@dataclass(frozen=True)
class P6FinancialPeriod:
    scope: BackendScope
    period_id: str
    name: str
    start_date: str
    end_date: str
    status: str = "OPEN"

    def validate(self) -> None:
        self.scope.validate()
        if self.scope.project_revision < 0 or self.scope.project_revision > MAX_SAFE_REVISION:
            raise P6FinancialPeriodPersistenceError("INVALID_PROJECT_REVISION")
        for value, code in (
            (self.period_id, "PERIOD_ID"),
            (self.name, "NAME"),
            (self.start_date, "START_DATE"),
            (self.end_date, "END_DATE"),
            (self.status, "STATUS"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise P6FinancialPeriodPersistenceError(f"INVALID_{code}")
        if self.status not in {"OPEN", "CLOSED"}:
            raise P6FinancialPeriodPersistenceError("INVALID_STATUS")

        try:
            start_date = date.fromisoformat(self.start_date)
        except ValueError as exc:
            raise P6FinancialPeriodPersistenceError("INVALID_START_DATE") from exc
        if start_date.isoformat() != self.start_date:
            raise P6FinancialPeriodPersistenceError("INVALID_START_DATE")

        try:
            end_date = date.fromisoformat(self.end_date)
        except ValueError as exc:
            raise P6FinancialPeriodPersistenceError("INVALID_END_DATE") from exc
        if end_date.isoformat() != self.end_date:
            raise P6FinancialPeriodPersistenceError("INVALID_END_DATE")
        if end_date < start_date:
            raise P6FinancialPeriodPersistenceError("END_DATE_BEFORE_START_DATE")


def _require_same_field(
    row: tuple[object, ...], period: P6FinancialPeriod, field: str, index: int
) -> None:
    """G57530-01 pp. 56-57: "You cannot modify the start and end dates of a
    financial period after you create it. To modify the start and end dates of a
    period, you must delete the financial period, then create a new period with the
    new dates."

    The guide names the dates, and the only column it describes as editable on a
    stored period is the Period Name column (p. 57 Tip), so this guard covers the
    dates and the status.  Chapter 7 never describes changing a period's status, so
    a status change stays a refusal rather than an undocumented edit.
    """

    stored = {"start_date": period.start_date, "end_date": period.end_date, "status": period.status}[field]
    if str(row[index]) != stored:
        raise P6FinancialPeriodPersistenceError("IMMUTABLE_FINANCIAL_PERIOD")


def _ranges_overlap(a_start: str, a_end: str, b_start: str, b_end: str) -> bool:
    """G57530-01 pp. 56-57: "The start and end dates of a financial period cannot
    overlap existing financial period dates." ISO dates order lexicographically."""

    return a_start <= b_end and b_start <= a_end


# --------------------------------------------------------------------------- #
# Batch Create Financial Periods (G57530-01 p. 56)
# --------------------------------------------------------------------------- #

# The dialog offers exactly three durations, together with a Period Ends On picker
# whose contents depend on which one is selected.
BATCH_INTERVAL_WEEKS = "WEEKS"
BATCH_INTERVAL_MONTHS = "MONTHS"
BATCH_INTERVAL_YEARS = "YEARS"
BATCH_INTERVALS = (BATCH_INTERVAL_WEEKS, BATCH_INTERVAL_MONTHS, BATCH_INTERVAL_YEARS)

_WEEKDAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTH_NAMES = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)

# p. 56: "When creating a batch of financial periods, the financial periods must be
# at least one week in duration."
MIN_PERIOD_DAYS = 7


def _iso_batch_date(value: object, code: str) -> date:
    if not isinstance(value, str) or not value.strip():
        raise P6FinancialPeriodPersistenceError(code)
    try:
        parsed = date.fromisoformat(value.strip())
    except ValueError as exc:
        raise P6FinancialPeriodPersistenceError(code) from exc
    if parsed.isoformat() != value.strip():
        raise P6FinancialPeriodPersistenceError(code)
    return parsed


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _first_of_month_after(anchor: date, months: int) -> date:
    """The first day of the month that is ``months`` after ``anchor``'s month."""

    total = anchor.year * 12 + anchor.month - 1 + months
    return date(total // 12, total % 12 + 1, 1)


def _weekday_slot(name: str) -> int:
    try:
        return _WEEKDAY_NAMES.index(name.strip().lower())
    except ValueError as exc:
        raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ENDS_ON") from exc


def _month_slot(name: str) -> int:
    try:
        return _MONTH_NAMES.index(name.strip().lower())
    except ValueError as exc:
        raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ENDS_ON") from exc


@dataclass(frozen=True)
class P6FinancialPeriodBatch:
    """The Batch Create Financial Periods section of the dialog (p. 56).

    Batch Start Date, Batch End Date, one of Every n Weeks / Every n Months /
    Every Year, and Period Ends On, which the guide describes as a weekday for
    weeks, a month for years, and disabled for months.
    """

    scope: BackendScope
    batch_start: str
    batch_end: str
    interval: str
    every: int = 1
    ends_on: str = ""

    @property
    def normalized_interval(self) -> str:
        return (self.interval or "").strip().upper()

    def validate(self) -> None:
        self.scope.validate()
        start = _iso_batch_date(self.batch_start, "INVALID_BATCH_START_DATE")
        end = _iso_batch_date(self.batch_end, "INVALID_BATCH_END_DATE")
        interval = self.normalized_interval
        if interval not in BATCH_INTERVALS:
            raise P6FinancialPeriodPersistenceError("INVALID_BATCH_INTERVAL")
        if isinstance(self.every, bool) or not isinstance(self.every, int) or self.every < 1:
            raise P6FinancialPeriodPersistenceError("INVALID_BATCH_INTERVAL_COUNT")
        if interval == BATCH_INTERVAL_YEARS and self.every != 1:
            # Step 4 says "Select Every Year to make each financial period in the
            # batch one year long": that option carries no count (p. 56).
            raise P6FinancialPeriodPersistenceError("INVALID_BATCH_INTERVAL_COUNT")
        if end < start:
            raise P6FinancialPeriodPersistenceError("BATCH_END_BEFORE_BATCH_START")
        if (end - start).days + 1 < MIN_PERIOD_DAYS:
            raise P6FinancialPeriodPersistenceError("BATCH_RANGE_SHORTER_THAN_ONE_WEEK")
        picker = (self.ends_on or "").strip()
        if interval == BATCH_INTERVAL_MONTHS:
            # Period Ends On is disabled for months, so no value is expected and
            # none is required.
            return
        if not picker:
            raise P6FinancialPeriodPersistenceError("MISSING_PERIOD_ENDS_ON")
        if interval == BATCH_INTERVAL_WEEKS:
            _weekday_slot(picker)
        else:
            _month_slot(picker)

    def _month_cadence_end(self, start: date) -> date:
        first = _first_of_month_after(start, self.every - 1)
        return _month_end(first.year, first.month)

    def _period_end(self, start: date, interval: str) -> date:
        picker = (self.ends_on or "").strip()
        if interval == BATCH_INTERVAL_WEEKS:
            # Each period is n weeks long and ends on the chosen weekday; the first
            # one of the batch begins at Batch Start Date, so it absorbs whatever
            # stands between that date and the cadence.
            target = _weekday_slot(picker)
            end = start + timedelta(days=7 * self.every - 1)
            return end + timedelta(days=(target - end.weekday()) % 7)
        if interval == BATCH_INTERVAL_MONTHS:
            # "each financial period will end on the last day of the month".
            end = self._month_cadence_end(start)
            while (end - start).days + 1 < MIN_PERIOD_DAYS:
                end = self._month_cadence_end(end + timedelta(days=1))
            return end
        month = _month_slot(picker) + 1
        end = _month_end(start.year, month)
        while end < start or (end - start).days + 1 < MIN_PERIOD_DAYS:
            end = _month_end(end.year + 1, month)
        return end

    def expand(self) -> tuple[tuple[str, str], ...]:
        """Every period the Batch Create button would add, in date order.

        Periods run forward from Batch Start Date and stop at Batch End Date. Each
        one is exactly the chosen interval - n weeks, n calendar months, or one year
        - except the first, which carries the remainder before the cadence settles
        and is never shorter than the week the guide demands. A trailing fragment is
        dropped rather than created, because a period that breaks its own interval
        contradicts step 4.
        """

        self.validate()
        interval = self.normalized_interval
        cursor = _iso_batch_date(self.batch_start, "INVALID_BATCH_START_DATE")
        limit = _iso_batch_date(self.batch_end, "INVALID_BATCH_END_DATE")
        periods: list[tuple[date, date]] = []
        while True:
            end = self._period_end(cursor, interval)
            if end > limit:
                break
            periods.append((cursor, end))
            cursor = end + timedelta(days=1)
        if not periods:
            raise P6FinancialPeriodPersistenceError("BATCH_RANGE_TOO_SMALL_FOR_INTERVAL")
        return tuple((start.isoformat(), end.isoformat()) for start, end in periods)

    def periods(self) -> tuple[P6FinancialPeriod, ...]:
        """The register rows the batch creates, each keyed by its start date."""

        return tuple(
            P6FinancialPeriod(self.scope, start, f"{start} to {end}", start, end)
            for start, end in self.expand()
        )


class P6FinancialPeriodRepository(Protocol):
    def upsert(self, period: P6FinancialPeriod) -> P6FinancialPeriod: ...
    def get(self, scope: BackendScope, period_id: str) -> P6FinancialPeriod | None: ...
    def list(self, scope: BackendScope) -> tuple[P6FinancialPeriod, ...]: ...
    def delete(self, scope: BackendScope, period_id: str) -> bool: ...


class SQLiteP6FinancialPeriodRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS p6_financial_period (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                period_id TEXT NOT NULL,
                name TEXT NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                status TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, period_id)
            )
            """
        )
        self.connection.commit()

    def upsert(self, period: P6FinancialPeriod) -> P6FinancialPeriod:
        period.validate()
        row = self.connection.execute(
            "SELECT project_revision,name,start_date,end_date,status "
            "FROM p6_financial_period WHERE tenant_id=? AND project_id=? AND period_id=?",
            (period.scope.tenant_id, period.scope.project_id, period.period_id),
        ).fetchone()
        if row is not None:
            if int(row[0]) != period.scope.project_revision:
                raise P6FinancialPeriodPersistenceError("REVISION_CONFLICT")
            _require_same_field(row, period, "start_date", 2)
            _require_same_field(row, period, "end_date", 3)
            _require_same_field(row, period, "status", 4)
            if str(row[1]) != period.name:
                # p. 57 Tip: "Click on a period in the Period Name column to edit the
                # name."  Only the name is documented as editable, so only the name is
                # written back; the dates stay exactly as they were inserted.
                self.connection.execute(
                    "UPDATE p6_financial_period SET name=? "
                    "WHERE tenant_id=? AND project_id=? AND period_id=?",
                    (period.name, period.scope.tenant_id, period.scope.project_id, period.period_id),
                )
            return period
        for existing in self.list(period.scope):
            if existing.period_id == period.period_id:
                continue  # re-saving this id is an update, answered below
            if _ranges_overlap(
                period.start_date, period.end_date, existing.start_date, existing.end_date
            ):
                raise P6FinancialPeriodPersistenceError("OVERLAPPING_FINANCIAL_PERIOD")
        self.connection.execute(
            "INSERT INTO p6_financial_period "
            "(tenant_id,project_id,project_revision,period_id,name,start_date,end_date,status) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                period.scope.tenant_id, period.scope.project_id, period.scope.project_revision,
                period.period_id, period.name, period.start_date, period.end_date, period.status,
            ),
        )
        return period

    def get(self, scope: BackendScope, period_id: str) -> P6FinancialPeriod | None:
        scope.validate()
        if not isinstance(period_id, str) or not period_id.strip():
            raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ID")
        row = self.connection.execute(
            "SELECT project_revision,period_id,name,start_date,end_date,status "
            "FROM p6_financial_period WHERE tenant_id=? AND project_id=? AND period_id=?",
            (scope.tenant_id, scope.project_id, period_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6FinancialPeriodPersistenceError("REVISION_CONFLICT")
        return P6FinancialPeriod(
            scope, str(row[1]), str(row[2]), str(row[3]), str(row[4]), str(row[5])
        )

    def list(self, scope: BackendScope) -> tuple[P6FinancialPeriod, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT project_revision,period_id,name,start_date,end_date,status "
            "FROM p6_financial_period WHERE tenant_id=? AND project_id=? "
            "AND project_revision=? ORDER BY period_id",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(
            P6FinancialPeriod(scope, str(r[1]), str(r[2]), str(r[3]), str(r[4]), str(r[5]))
            for r in rows
        )

    def delete(self, scope: BackendScope, period_id: str) -> bool:
        scope.validate()
        if not isinstance(period_id, str) or not period_id.strip():
            raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ID")
        row = self.connection.execute(
            "SELECT project_revision FROM p6_financial_period "
            "WHERE tenant_id=? AND project_id=? AND period_id=?",
            (scope.tenant_id, scope.project_id, period_id),
        ).fetchone()
        if row is None:
            return False
        if int(row[0]) != scope.project_revision:
            raise P6FinancialPeriodPersistenceError("REVISION_CONFLICT")
        self.connection.execute(
            "DELETE FROM p6_financial_period "
            "WHERE tenant_id=? AND project_id=? AND period_id=?",
            (scope.tenant_id, scope.project_id, period_id),
        )
        return True




@dataclass(frozen=True)
class P6FinancialPeriodApplicationService:
    repository: P6FinancialPeriodRepository
    transaction_manager: object

    def save(self, period: P6FinancialPeriod) -> P6FinancialPeriod:
        period.validate()
        with self.transaction_manager.transaction():
            return self.repository.upsert(period)

    def read(self, scope: BackendScope, period_id: str) -> P6FinancialPeriod | None:
        with self.transaction_manager.transaction():
            return self.repository.get(scope, period_id)

    def list(self, scope: BackendScope) -> tuple[P6FinancialPeriod, ...]:
        with self.transaction_manager.transaction():
            return self.repository.list(scope)

    def delete(self, scope: BackendScope, period_id: str) -> bool:
        with self.transaction_manager.transaction():
            return self.repository.delete(scope, period_id)

    def save_many(self, periods: tuple[P6FinancialPeriod, ...]) -> tuple[P6FinancialPeriod, ...]:
        """G57530-01 p. 56: a batch whose periods would overlap the register creates
        nothing. Each upsert re-checks the no-overlap rule and the whole batch is one
        transaction, so a rejected period rolls the accepted ones back with it."""

        with self.transaction_manager.transaction():
            return tuple(self.repository.upsert(period) for period in periods)

    def delete_many(
        self, scope: BackendScope, period_ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        """G57530-01 p. 57: deleting several periods at once deletes none of them
        when any one is blocked, so the batch runs as a single transaction."""

        with self.transaction_manager.transaction():
            deleted: list[str] = []
            for period_id in period_ids:
                if not self.repository.delete(scope, period_id):
                    raise P6FinancialPeriodPersistenceError("FINANCIAL_PERIOD_NOT_FOUND")
                deleted.append(period_id)
            return tuple(deleted)


class PostgresP6FinancialPeriodRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_financial_period ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "period_id TEXT NOT NULL, name TEXT NOT NULL, start_date TEXT NOT NULL, "
            "end_date TEXT NOT NULL, status TEXT NOT NULL, "
            "PRIMARY KEY (tenant_id, project_id, period_id))"
        )

    def upsert(self, period: P6FinancialPeriod) -> P6FinancialPeriod:
        period.validate()
        for existing in self.list(period.scope):
            if existing.period_id == period.period_id:
                continue  # re-saving this id is an update, answered below
            if _ranges_overlap(
                period.start_date, period.end_date, existing.start_date, existing.end_date
            ):
                raise P6FinancialPeriodPersistenceError("OVERLAPPING_FINANCIAL_PERIOD")
        self.connection.execute(
            "INSERT INTO p6_financial_period "
            "(tenant_id,project_id,project_revision,period_id,name,start_date,end_date,status) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id,project_id,period_id) DO NOTHING",
            (period.scope.tenant_id, period.scope.project_id, period.scope.project_revision,
             period.period_id, period.name, period.start_date, period.end_date, period.status),
        )
        row = self.connection.execute(
            "SELECT project_revision,name,start_date,end_date,status FROM p6_financial_period "
            "WHERE tenant_id=%s AND project_id=%s AND period_id=%s",
            (period.scope.tenant_id, period.scope.project_id, period.period_id),
        ).fetchone()
        if row is None:
            raise P6FinancialPeriodPersistenceError("FINANCIAL_PERIOD_INSERT_FAILED")
        if int(row[0]) != period.scope.project_revision:
            raise P6FinancialPeriodPersistenceError("REVISION_CONFLICT")
        _require_same_field(row, period, "start_date", 2)
        _require_same_field(row, period, "end_date", 3)
        _require_same_field(row, period, "status", 4)
        if str(row[1]) != period.name:
            # p. 57 Tip: the Period Name column is the one editable field of a stored
            # period, so a rename is written back instead of refused as a change.
            self.connection.execute(
                "UPDATE p6_financial_period SET name=%s "
                "WHERE tenant_id=%s AND project_id=%s AND period_id=%s",
                (period.name, period.scope.tenant_id, period.scope.project_id, period.period_id),
            )
        return period

    def get(self, scope: BackendScope, period_id: str) -> P6FinancialPeriod | None:
        scope.validate()
        if not isinstance(period_id, str) or not period_id.strip():
            raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ID")
        row = self.connection.execute(
            "SELECT project_revision,period_id,name,start_date,end_date,status "
            "FROM p6_financial_period WHERE tenant_id=%s AND project_id=%s AND period_id=%s",
            (scope.tenant_id, scope.project_id, period_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6FinancialPeriodPersistenceError("REVISION_CONFLICT")
        return P6FinancialPeriod(scope, str(row[1]), str(row[2]), str(row[3]), str(row[4]), str(row[5]))

    def list(self, scope: BackendScope) -> tuple[P6FinancialPeriod, ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT project_revision,period_id,name,start_date,end_date,status "
            "FROM p6_financial_period WHERE tenant_id=%s AND project_id=%s AND project_revision=%s "
            "ORDER BY period_id",
            (scope.tenant_id, scope.project_id, scope.project_revision),
        ).fetchall()
        return tuple(P6FinancialPeriod(scope, str(r[1]), str(r[2]), str(r[3]), str(r[4]), str(r[5])) for r in rows)

    def delete(self, scope: BackendScope, period_id: str) -> bool:
        scope.validate()
        if not isinstance(period_id, str) or not period_id.strip():
            raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ID")
        row = self.connection.execute(
            "SELECT project_revision FROM p6_financial_period "
            "WHERE tenant_id=%s AND project_id=%s AND period_id=%s",
            (scope.tenant_id, scope.project_id, period_id),
        ).fetchone()
        if row is None:
            return False
        if int(row[0]) != scope.project_revision:
            raise P6FinancialPeriodPersistenceError("REVISION_CONFLICT")
        self.connection.execute(
            "DELETE FROM p6_financial_period "
            "WHERE tenant_id=%s AND project_id=%s AND period_id=%s",
            (scope.tenant_id, scope.project_id, period_id),
        )
        return True


__all__ = [
    "BATCH_INTERVALS",
    "BATCH_INTERVAL_MONTHS",
    "BATCH_INTERVAL_WEEKS",
    "BATCH_INTERVAL_YEARS",
    "P6FinancialPeriod",
    "P6FinancialPeriodBatch",
    "P6FinancialPeriodApplicationService",
    "P6FinancialPeriodPersistenceError",
    "PostgresP6FinancialPeriodRepository",
    "SQLiteP6FinancialPeriodRepository",
]
