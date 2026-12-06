from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Callable, Iterable, Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION

if TYPE_CHECKING:  # pragma: no cover - import cycle guard only
    from .p6_financial_period_batch import P6FinancialPeriodBatchRequest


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


class P6FinancialPeriodRepository(Protocol):
    def upsert(self, period: P6FinancialPeriod) -> P6FinancialPeriod: ...
    def get(self, scope: BackendScope, period_id: str) -> P6FinancialPeriod | None: ...
    def list(self, scope: BackendScope) -> tuple[P6FinancialPeriod, ...]: ...
    def delete(self, scope: BackendScope, period_id: str) -> bool: ...


# Help G57535-02 printed p.22 (and repeated on p.23) gives financial periods one
# range rule: "The start and end dates of a financial period cannot overlap
# existing financial period dates." Periods cover whole days ("All periods start
# at midnight and end at 11:59 PM"), so the intervals are closed and two periods
# may touch but never share a day: January ends 2026-01-31 and February starts
# 2026-02-01. Dates are stored as canonical ISO text, validated above, so a
# lexical comparison is also a chronological one. Both dialects ask the same
# question before the row is written; only the placeholder style differs.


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
            if tuple(row[2:]) != (period.start_date, period.end_date, period.status):
                raise P6FinancialPeriodPersistenceError("IMMUTABLE_FINANCIAL_PERIOD")
            if str(row[1]) != period.name:
                # p.22: "Click on a period in the Period Name column to edit the
                # name." The name is the one field the window is allowed to
                # change, so the row keeps its identity and gets the new label.
                self.connection.execute(
                    "UPDATE p6_financial_period SET name=? "
                    "WHERE tenant_id=? AND project_id=? AND period_id=?",
                    (
                        period.name,
                        period.scope.tenant_id,
                        period.scope.project_id,
                        period.period_id,
                    ),
                )
            return period
        clash = self.connection.execute(
            "SELECT period_id FROM p6_financial_period "
            "WHERE tenant_id=? AND project_id=? AND project_revision=? "
            "AND period_id<>? AND start_date<=? AND end_date>=? "
            "ORDER BY period_id LIMIT 1",
            (
                period.scope.tenant_id, period.scope.project_id,
                period.scope.project_revision, period.period_id,
                period.end_date, period.start_date,
            ),
        ).fetchone()
        if clash is not None:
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
        cursor = self.connection.execute(
            "DELETE FROM p6_financial_period "
            "WHERE tenant_id=? AND project_id=? AND period_id=?",
            (scope.tenant_id, scope.project_id, period_id),
        )
        return cursor.rowcount > 0




def _plan_batch(
    scope: BackendScope, request: "P6FinancialPeriodBatchRequest"
) -> tuple[P6FinancialPeriod, ...]:
    """Import the planner late: p6_financial_period_batch builds these rows."""

    from .p6_financial_period_batch import plan_financial_period_batch

    return plan_financial_period_batch(scope, request)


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

    def create_batch(
        self,
        scope: BackendScope,
        request: "P6FinancialPeriodBatchRequest",
    ) -> tuple[P6FinancialPeriod, ...]:
        """Admin, Financial Periods -> Batch Create (Help printed p.23).

        The batch is planned from the dialog fields first, then written inside a
        single transaction. A period that clashes with stored dates raises here
        and the whole batch is refused, the same all-or-nothing p.24 promises for
        a multi-period delete: a half-created fiscal calendar is not a state the
        window can reason about.
        """

        periods = _plan_batch(scope, request)
        with self.transaction_manager.transaction():
            for period in periods:
                self.repository.upsert(period)
            return periods

    def delete(
        self,
        scope: BackendScope,
        period_id: str,
        *,
        contains_actuals: Callable[[BackendScope, str], bool],
    ) -> bool:
        """Remove one period, unless past period actuals still live in it.

        Help G57535-02 printed p.24: "You cannot delete a financial period that
        contains past period actual data for at least one project." The check is
        a callback rather than a second repository so it runs inside this
        transaction; the caller cannot delete a period and then fail to notice
        that an actual was written in between.
        """

        with self.transaction_manager.transaction():
            if contains_actuals(scope, period_id):
                raise P6FinancialPeriodPersistenceError(
                    "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"
                )
            return self.repository.delete(scope, period_id)

    def delete_many(
        self,
        scope: BackendScope,
        period_ids: Iterable[str],
        *,
        contains_actuals: Callable[[BackendScope, str], bool],
    ) -> tuple[str, ...]:
        """Delete the selected periods, or none of them (Help printed p.24).

        "If you attempt to delete multiple financial periods at the same time, none
        of the financial periods will be deleted if any period contains past period
        actual data." A period that is not in the register at all refuses the set
        for the same reason: the transaction rolls back, so the window never has to
        work out which half of its selection survived.
        """

        wanted = tuple(period_ids)
        if not wanted:
            raise P6FinancialPeriodPersistenceError("FINANCIAL_PERIOD_DELETE_SELECTION_EMPTY")
        seen: set[str] = set()
        for period_id in wanted:
            if not isinstance(period_id, str) or not period_id.strip():
                raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ID")
            if period_id in seen:
                raise P6FinancialPeriodPersistenceError("DUPLICATE_PERIOD_ID")
            seen.add(period_id)
        deleted: list[str] = []
        with self.transaction_manager.transaction():
            for period_id in wanted:
                if contains_actuals(scope, period_id):
                    raise P6FinancialPeriodPersistenceError(
                        "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"
                    )
                if not self.repository.delete(scope, period_id):
                    raise P6FinancialPeriodPersistenceError("P6_FINANCIAL_PERIOD_NOT_FOUND")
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
        clash = self.connection.execute(
            "SELECT period_id FROM p6_financial_period "
            "WHERE tenant_id=%s AND project_id=%s AND project_revision=%s "
            "AND period_id<>%s AND start_date<=%s AND end_date>=%s "
            "ORDER BY period_id LIMIT 1",
            (
                period.scope.tenant_id, period.scope.project_id,
                period.scope.project_revision, period.period_id,
                period.end_date, period.start_date,
            ),
        ).fetchone()
        if clash is not None:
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
        if tuple(row[2:]) != (period.start_date, period.end_date, period.status):
            raise P6FinancialPeriodPersistenceError("IMMUTABLE_FINANCIAL_PERIOD")
        if str(row[1]) != period.name:
            # The same p.22 name edit as the SQLite store, on the same read-back row.
            self.connection.execute(
                "UPDATE p6_financial_period SET name=%s "
                "WHERE tenant_id=%s AND project_id=%s AND period_id=%s",
                (
                    period.name,
                    period.scope.tenant_id,
                    period.scope.project_id,
                    period.period_id,
                ),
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
        cursor = self.connection.execute(
            "DELETE FROM p6_financial_period "
            "WHERE tenant_id=%s AND project_id=%s AND period_id=%s",
            (scope.tenant_id, scope.project_id, period_id),
        )
        return cursor.rowcount > 0


__all__ = [
    "P6FinancialPeriod",
    "P6FinancialPeriodApplicationService",
    "P6FinancialPeriodPersistenceError",
    "PostgresP6FinancialPeriodRepository",
    "SQLiteP6FinancialPeriodRepository",
]
