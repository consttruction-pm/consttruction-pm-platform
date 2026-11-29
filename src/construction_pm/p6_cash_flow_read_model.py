from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from .backend_p0.models import BackendScope
from .cost_persistence import StoredExpense

P6_CASH_FLOW_READ_MODEL_VERSION = "p6-cash-flow-read-model.v1"

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
GRANULARITIES = ("MONTH",)
GROUP_BYS = ("NONE", "WBS", "ACTIVITY")
_UNATTRIBUTED = "__UNATTRIBUTED__"
_CENTS = Decimal("0.01")


class P6CashFlowReadModelError(ValueError):
    """Raised when stored cost facts cannot form one cash-flow projection."""


class ExpenseCashFlowSource(Protocol):
    """Reads the stored, editable expenses for one project (CostAPI authority)."""

    def list_expenses(
        self, tenant_id: str, project_id: str
    ) -> tuple[StoredExpense, ...]: ...


def _iso_date(value: object, code: str) -> date:
    if not isinstance(value, str) or not value.strip():
        raise P6CashFlowReadModelError(code)
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise P6CashFlowReadModelError(code) from exc


def _money(value: Decimal | None) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return value.quantize(_CENTS)


def _money_text(value: Decimal | None) -> str:
    return f"{_money(value):.2f}"


@dataclass(frozen=True)
class CashFlowQuery:
    scope: BackendScope
    from_date: str
    to_date: str
    currency: str
    granularity: str = "MONTH"
    group_by: str = "NONE"

    def validate(self) -> CashFlowQuery:
        self.scope.validate()
        start = _iso_date(self.from_date, "CASH_FLOW_FROM_DATE_INVALID")
        end = _iso_date(self.to_date, "CASH_FLOW_TO_DATE_INVALID")
        if end < start:
            raise P6CashFlowReadModelError("CASH_FLOW_RANGE_INVALID")
        if not isinstance(self.currency, str) or not _CURRENCY_RE.match(self.currency):
            raise P6CashFlowReadModelError("CASH_FLOW_CURRENCY_INVALID")
        if self.granularity not in GRANULARITIES:
            raise P6CashFlowReadModelError("CASH_FLOW_GRANULARITY_UNSUPPORTED")
        if self.group_by not in GROUP_BYS:
            raise P6CashFlowReadModelError("CASH_FLOW_GROUP_BY_UNSUPPORTED")
        return self

    def start(self) -> date:
        return _iso_date(self.from_date, "CASH_FLOW_FROM_DATE_INVALID")

    def end(self) -> date:
        return _iso_date(self.to_date, "CASH_FLOW_TO_DATE_INVALID")

    def periods(self) -> tuple[tuple[str, str], ...]:
        start, end = self.start(), self.end()
        buckets: list[tuple[str, str]] = []
        cursor = date(start.year, start.month, 1)
        while cursor <= end:
            last_day = monthrange(cursor.year, cursor.month)[1]
            month_end = date(cursor.year, cursor.month, last_day)
            bucket_start = max(cursor, start)
            bucket_end = min(month_end, end)
            buckets.append((bucket_start.isoformat(), bucket_end.isoformat()))
            cursor = date(cursor.year + (cursor.month == 12), (cursor.month % 12) + 1, 1)
        return tuple(buckets)


@dataclass(frozen=True)
class CashFlowBucket:
    period_start: str
    period_end: str
    planned: Decimal
    actual: Decimal

    def to_payload(self) -> dict[str, object]:
        return {
            "period_start": self.period_start,
            "period_end": self.period_end,
            "planned": _money_text(self.planned),
            "actual": _money_text(self.actual),
        }


@dataclass(frozen=True)
class CashFlowRow:
    group_key: str | None
    currency: str
    buckets: tuple[CashFlowBucket, ...]
    expense_count: int
    planned_total: Decimal
    actual_total: Decimal

    def to_payload(self) -> dict[str, object]:
        return {
            "group_key": self.group_key,
            "currency": self.currency,
            "expense_count": self.expense_count,
            "planned_total": _money_text(self.planned_total),
            "actual_total": _money_text(self.actual_total),
            "buckets": [bucket.to_payload() for bucket in self.buckets],
        }


@dataclass(frozen=True)
class CashFlowResult:
    query: CashFlowQuery
    periods: tuple[tuple[str, str], ...]
    rows: tuple[CashFlowRow, ...]
    planned_total: Decimal
    actual_total: Decimal
    unattributed_count: int
    out_of_range_count: int
    other_currency_count: int
    unattributed_planned: Decimal = Decimal("0.00")
    unattributed_actual: Decimal = Decimal("0.00")

    def to_payload(self) -> dict[str, object]:
        return {
            "contract_version": P6_CASH_FLOW_READ_MODEL_VERSION,
            "kind": "p6_cash_flow_read_model",
            "scope": {
                "tenant_id": self.query.scope.tenant_id,
                "project_id": self.query.scope.project_id,
                "project_revision": self.query.scope.project_revision,
            },
            "query": {
                "from_date": self.query.from_date,
                "to_date": self.query.to_date,
                "currency": self.query.currency,
                "granularity": self.query.granularity,
                "group_by": self.query.group_by,
            },
            "periods": [
                {"period_start": start, "period_end": end}
                for start, end in self.periods
            ],
            "rows": [row.to_payload() for row in self.rows],
            "planned_total": _money_text(self.planned_total),
            "actual_total": _money_text(self.actual_total),
            "expense_count": sum(row.expense_count for row in self.rows),
            "unattributed_expense_count": self.unattributed_count,
            "unattributed_planned": _money_text(self.unattributed_planned),
            "unattributed_actual": _money_text(self.unattributed_actual),
            "out_of_range_expense_count": self.out_of_range_count,
            "other_currency_expense_count": self.other_currency_count,
        }


def _group_key(query: CashFlowQuery, expense) -> str | None:
    if query.group_by == "WBS":
        return expense.wbs_id or _UNATTRIBUTED
    if query.group_by == "ACTIVITY":
        return expense.activity_id or _UNATTRIBUTED
    return None


@dataclass(frozen=True)
class P6CashFlowService:
    """Projects stored expense facts onto monthly cash-flow buckets.

    This is a read-model projection over already-stored planned/actual amounts:
    it buckets and sums persisted facts, and performs no scheduling, spreading
    or forecasting of its own, so it never becomes a parallel cost engine.
    """

    source: ExpenseCashFlowSource

    def read(self, query: CashFlowQuery) -> CashFlowResult:
        query.validate()
        periods = query.periods()
        period_index: dict[tuple[int, int], int] = {}
        for index, (start, _end) in enumerate(periods):
            bucket_start = date.fromisoformat(start)
            period_index[(bucket_start.year, bucket_start.month)] = index
        start, end = query.start(), query.end()

        # group_key -> per-period [planned, actual] and count
        buckets: dict[str | None, list[list[Decimal]]] = {}
        counts: dict[str | None, int] = {}
        unattributed = out_of_range = other_currency = 0
        unattributed_planned = Decimal("0.00")
        unattributed_actual = Decimal("0.00")
        planned_total = Decimal("0.00")
        actual_total = Decimal("0.00")

        for stored in self.source.list_expenses(
            query.scope.tenant_id, query.scope.project_id
        ):
            expense = stored.expense
            if expense.currency != query.currency:
                other_currency += 1
                continue
            if expense.expense_date is None:
                unattributed += 1
                unattributed_planned += _money(expense.planned_amount)
                unattributed_actual += _money(expense.actual_amount)
                continue
            try:
                expense_day = date.fromisoformat(expense.expense_date)
            except ValueError as exc:
                raise P6CashFlowReadModelError("CASH_FLOW_EXPENSE_DATE_INVALID") from exc
            if expense_day < start or expense_day > end:
                out_of_range += 1
                continue
            index = period_index[(expense_day.year, expense_day.month)]
            key = _group_key(query, expense)
            row = buckets.setdefault(
                key, [[Decimal("0.00"), Decimal("0.00")] for _ in periods]
            )
            planned = _money(expense.planned_amount)
            actual = _money(expense.actual_amount)
            row[index][0] += planned
            row[index][1] += actual
            counts[key] = counts.get(key, 0) + 1
            planned_total += planned
            actual_total += actual

        rows = []
        for key in sorted(buckets, key=lambda value: (value is None, value or "")):
            row = buckets[key]
            rows.append(
                CashFlowRow(
                    group_key=key,
                    currency=query.currency,
                    buckets=tuple(
                        CashFlowBucket(
                            period_start=periods[i][0],
                            period_end=periods[i][1],
                            planned=row[i][0],
                            actual=row[i][1],
                        )
                        for i in range(len(periods))
                    ),
                    expense_count=counts[key],
                    planned_total=sum((cell[0] for cell in row), Decimal("0.00")),
                    actual_total=sum((cell[1] for cell in row), Decimal("0.00")),
                )
            )
        return CashFlowResult(
            query=query,
            periods=periods,
            rows=tuple(rows),
            planned_total=planned_total,
            actual_total=actual_total,
            unattributed_count=unattributed,
            out_of_range_count=out_of_range,
            other_currency_count=other_currency,
            unattributed_planned=unattributed_planned,
            unattributed_actual=unattributed_actual,
        )


__all__ = [
    "P6_CASH_FLOW_READ_MODEL_VERSION",
    "CashFlowBucket",
    "CashFlowQuery",
    "CashFlowResult",
    "CashFlowRow",
    "ExpenseCashFlowSource",
    "P6CashFlowReadModelError",
    "P6CashFlowService",
]