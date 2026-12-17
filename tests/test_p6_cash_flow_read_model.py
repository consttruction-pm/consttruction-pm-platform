from __future__ import annotations

from decimal import Decimal

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.cost_persistence import Expense, StoredExpense
from construction_pm.p6_cash_flow_read_model import (
    P6_CASH_FLOW_READ_MODEL_VERSION,
    CashFlowQuery,
    P6CashFlowReadModelError,
    P6CashFlowService,
)

SCOPE = BackendScope("T-1", "P-1", 3)


def stored(
    expense_id: str,
    *,
    expense_date: str | None,
    planned: str | None,
    actual: str | None,
    currency: str = "USD",
    wbs_id: str | None = None,
    activity_id: str | None = None,
    project_id: str = "P-1",
) -> StoredExpense:
    expense = Expense(
        tenant_id="T-1",
        project_id=project_id,
        expense_id=expense_id,
        name=f"Expense {expense_id}",
        category="material",
        currency=currency,
        activity_id=activity_id,
        wbs_id=wbs_id,
        expense_date=expense_date,
        planned_amount=None if planned is None else Decimal(planned),
        actual_amount=None if actual is None else Decimal(actual),
    )
    return StoredExpense(expense, 1)


class FakeSource:
    def __init__(self, items: list[StoredExpense]) -> None:
        self.items = items
        self.calls: list[tuple[str, str]] = []

    def list_expenses(self, tenant_id: str, project_id: str) -> tuple[StoredExpense, ...]:
        self.calls.append((tenant_id, project_id))
        return tuple(self.items)


def query(**overrides: object) -> CashFlowQuery:
    values: dict[str, object] = {
        "scope": SCOPE,
        "from_date": "2026-01-01",
        "to_date": "2026-03-31",
        "currency": "USD",
    }
    values.update(overrides)
    return CashFlowQuery(**values)  # type: ignore[arg-type]


def test_periods_are_calendar_months_clipped_to_the_range() -> None:
    assert query(from_date="2026-01-15", to_date="2026-03-10").periods() == (
        ("2026-01-15", "2026-01-31"),
        ("2026-02-01", "2026-02-28"),
        ("2026-03-01", "2026-03-10"),
    )


def test_service_buckets_planned_and_actual_by_month() -> None:
    source = FakeSource(
        [
            stored("E1", expense_date="2026-01-10", planned="100.00", actual="40.00"),
            stored("E2", expense_date="2026-01-20", planned="50.50", actual=None),
            stored("E3", expense_date="2026-03-02", planned="200.00", actual="200.00"),
        ]
    )
    result = P6CashFlowService(source).read(query())
    assert source.calls == [("T-1", "P-1")]
    assert result.planned_total == Decimal("350.50")
    assert result.actual_total == Decimal("240.00")
    assert result.to_payload()["contract_version"] == P6_CASH_FLOW_READ_MODEL_VERSION
    row = result.rows[0]
    assert row.group_key is None
    assert row.expense_count == 3
    assert [b.planned for b in row.buckets] == [
        Decimal("150.50"),
        Decimal("0.00"),
        Decimal("200.00"),
    ]
    assert [b.actual for b in row.buckets] == [
        Decimal("40.00"),
        Decimal("0.00"),
        Decimal("200.00"),
    ]
    payload = result.to_payload()
    assert payload["planned_total"] == "350.50"
    assert payload["rows"][0]["buckets"][0]["planned"] == "150.50"


def test_group_by_wbs_and_activity_keep_unattributed_separate() -> None:
    source = FakeSource(
        [
            stored("E1", expense_date="2026-02-10", planned="10.00", actual="1.00", wbs_id="WBS-A"),
            stored("E2", expense_date="2026-02-11", planned="20.00", actual="2.00", wbs_id=None),
        ]
    )
    by_wbs = P6CashFlowService(source).read(query(group_by="WBS"))
    keys = {row.group_key: row.planned_total for row in by_wbs.rows}
    assert keys == {"WBS-A": Decimal("10.00"), "__UNATTRIBUTED__": Decimal("20.00")}

    by_activity = P6CashFlowService(source).read(query(group_by="ACTIVITY"))
    assert all(row.group_key == "__UNATTRIBUTED__" for row in by_activity.rows)


def test_currency_range_and_undated_expenses_are_reported_not_invented() -> None:
    source = FakeSource(
        [
            stored("E1", expense_date="2026-02-10", planned="10.00", actual="1.00"),
            stored("E2", expense_date="2026-02-10", planned="99.00", actual="99.00", currency="EUR"),
            stored("E3", expense_date="2025-12-31", planned="5.00", actual="5.00"),
            stored("E4", expense_date=None, planned="7.00", actual="7.00"),
        ]
    )
    result = P6CashFlowService(source).read(query())
    assert result.planned_total == Decimal("10.00")
    assert result.other_currency_count == 1
    assert result.out_of_range_count == 1
    assert result.unattributed_count == 1
    payload = result.to_payload()
    assert payload["other_currency_expense_count"] == 1
    assert payload["out_of_range_expense_count"] == 1
    assert payload["unattributed_expense_count"] == 1
    assert result.unattributed_planned == Decimal("7.00")
    assert result.unattributed_actual == Decimal("7.00")
    assert payload["unattributed_planned"] == "7.00"
    assert payload["unattributed_actual"] == "7.00"


def test_clipped_range_maps_expenses_to_the_correct_month() -> None:
    source = FakeSource(
        [
            stored("E1", expense_date="2026-01-20", planned="10.00", actual="1.00"),
            stored("E2", expense_date="2026-01-10", planned="5.00", actual="5.00"),
            stored("E3", expense_date="2026-02-05", planned="20.00", actual="2.00"),
        ]
    )
    result = P6CashFlowService(source).read(
        query(from_date="2026-01-15", to_date="2026-02-10")
    )
    assert result.periods == (
        ("2026-01-15", "2026-01-31"),
        ("2026-02-01", "2026-02-10"),
    )
    assert result.out_of_range_count == 1
    assert [b.planned for b in result.rows[0].buckets] == [
        Decimal("10.00"),
        Decimal("20.00"),
    ]


def test_empty_project_returns_only_period_scaffold() -> None:
    result = P6CashFlowService(FakeSource([])).read(query())
    assert result.rows == ()
    assert result.planned_total == Decimal("0.00")
    assert len(result.periods) == 3


@pytest.mark.parametrize(
    "overrides, code",
    [
        ({"from_date": "2026-13-01"}, "CASH_FLOW_FROM_DATE_INVALID"),
        ({"to_date": "not-a-date"}, "CASH_FLOW_TO_DATE_INVALID"),
        ({"from_date": "2026-03-01", "to_date": "2026-01-01"}, "CASH_FLOW_RANGE_INVALID"),
        ({"currency": "usd"}, "CASH_FLOW_CURRENCY_INVALID"),
        ({"granularity": "WEEK"}, "CASH_FLOW_GRANULARITY_UNSUPPORTED"),
        ({"group_by": "PHASE"}, "CASH_FLOW_GROUP_BY_UNSUPPORTED"),
    ],
)
def test_invalid_queries_fail_closed(overrides: dict[str, object], code: str) -> None:
    with pytest.raises(P6CashFlowReadModelError, match=code):
        P6CashFlowService(FakeSource([])).read(query(**overrides))