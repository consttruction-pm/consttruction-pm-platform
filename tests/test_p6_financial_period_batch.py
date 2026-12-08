"""Batch Create Financial Periods (Help G57535-02 printed p.23).

The window's Batch Create section takes a Batch Start Date, a Batch End Date, an
"Every n Weeks / Every n Months / Every Year" duration, and a Period Ends On
weekday or month, and it may not produce a period shorter than one week. The
planner is the piece that was missing: the product could only add one period at a
time, so a fiscal calendar had to be typed period by period.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_financial_period_api import (
    P6_FINANCIAL_PERIOD_API_VERSION,
    P6FinancialPeriodAPI,
)
from construction_pm.p6_financial_period_batch import (
    MAX_BATCH_PERIODS,
    MIN_BATCH_PERIOD_DAYS,
    P6FinancialPeriodBatchRequest,
    plan_financial_period_batch,
)
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodApplicationService,
    P6FinancialPeriodPersistenceError,
    SQLiteP6FinancialPeriodRepository,
)


class Transactions:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def transaction(self):
        try:
            yield
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise


def scope(revision: int = 7) -> BackendScope:
    return BackendScope("t1", "p1", revision)


def auth(role: str) -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id="t1", project_id="p1", user_id="u1", roles=frozenset({role})
    )


def service() -> tuple[SQLiteP6FinancialPeriodRepository, P6FinancialPeriodApplicationService]:
    connection = sqlite3.connect(":memory:")
    repository = SQLiteP6FinancialPeriodRepository(connection)
    return repository, P6FinancialPeriodApplicationService(repository, Transactions(connection))


def request(**overrides) -> P6FinancialPeriodBatchRequest:
    payload = {
        "start_date": "2026-01-05",
        "end_date": "2026-02-01",
        "unit": "WEEK",
        "interval": 1,
        "ends_on": "Friday",
    }
    payload.update(overrides)
    return P6FinancialPeriodBatchRequest(**payload)


def spans(periods) -> list[tuple[str, str]]:
    return [(item.start_date, item.end_date) for item in periods]


def test_weekly_batch_ends_on_the_chosen_weekday_and_uses_the_default_label():
    """2026-01-05 is a Monday, so a one-week period first closes on Friday 2026-01-16."""

    periods = plan_financial_period_batch(scope(), request())

    assert spans(periods) == [
        ("2026-01-10", "2026-01-16"),
        ("2026-01-17", "2026-01-23"),
        ("2026-01-24", "2026-01-30"),
    ]
    # p.22: "the default name is YYYY-MM-DD", so the list stays in date order.
    assert [item.name for item in periods] == ["2026-01-10", "2026-01-17", "2026-01-24"]
    assert [item.period_id for item in periods] == [item.name for item in periods]
    for item in periods:
        length = (date.fromisoformat(item.end_date) - date.fromisoformat(item.start_date)).days + 1
        assert length == MIN_BATCH_PERIOD_DAYS
        assert date.fromisoformat(item.end_date).weekday() == 4  # Friday
        assert item.status == "OPEN"
        assert item.scope == scope()


def test_weekday_may_be_numbered_and_two_week_periods_stack_by_fourteen_days():
    periods = plan_financial_period_batch(
        scope(), request(interval=2, ends_on=4, end_date="2026-03-01")
    )

    assert spans(periods) == [
        ("2026-01-10", "2026-01-23"),
        ("2026-01-24", "2026-02-06"),
        ("2026-02-07", "2026-02-20"),
    ]
    assert all(
        (date.fromisoformat(item.end_date) - date.fromisoformat(item.start_date)).days + 1 == 14
        for item in periods
    )


def test_monthly_batch_ends_on_the_last_day_of_the_month_and_needs_no_weekday():
    """Every n Months disables Period Ends On; the whole period still fits the window."""

    quarters = plan_financial_period_batch(
        scope(),
        request(start_date="2026-01-01", end_date="2026-12-31", unit="MONTH", interval=3, ends_on=None),
    )

    assert spans(quarters) == [
        ("2026-01-01", "2026-03-31"),
        ("2026-04-01", "2026-06-30"),
        ("2026-07-01", "2026-09-30"),
        ("2026-10-01", "2026-12-31"),
    ]

    partial = plan_financial_period_batch(
        scope(),
        request(start_date="2026-01-15", end_date="2026-12-31", unit="MONTH", interval=3, ends_on=None),
    )

    # January begins mid-month, so the first whole quarter is February to April.
    assert spans(partial) == [
        ("2026-02-01", "2026-04-30"),
        ("2026-05-01", "2026-07-31"),
        ("2026-08-01", "2026-10-31"),
    ]


def test_yearly_batch_is_one_year_long_and_ends_on_the_chosen_month():
    periods = plan_financial_period_batch(
        scope(),
        request(start_date="2026-07-01", end_date="2028-06-30", unit="YEAR", ends_on="June"),
    )

    assert spans(periods) == [
        ("2026-07-01", "2027-06-30"),
        ("2027-07-01", "2028-06-30"),
    ]


def test_batch_periods_never_overlap_and_stay_inside_the_window():
    periods = plan_financial_period_batch(
        scope(), request(end_date="2026-04-01", interval=2, ends_on="Monday")
    )

    assert periods
    ordered = sorted(periods, key=lambda item: item.start_date)
    for earlier, later in zip(ordered, ordered[1:]):
        assert earlier.end_date < later.start_date
    assert ordered[0].start_date >= "2026-01-05"
    assert ordered[-1].end_date <= "2026-04-01"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"start_date": "2026-01-05", "end_date": "2026-01-09"}, "BATCH_WINDOW_SHORTER_THAN_WEEK"),
        ({"end_date": "2026-01-04"}, "BATCH_END_BEFORE_START"),
        ({"start_date": "2026-02-30"}, "INVALID_BATCH_START_DATE"),
        ({"end_date": "20260201"}, "INVALID_BATCH_END_DATE"),
        ({"unit": "DAY"}, "INVALID_BATCH_UNIT"),
        ({"unit": ""}, "INVALID_BATCH_UNIT"),
        ({"interval": 0}, "INVALID_BATCH_INTERVAL"),
        ({"interval": "2"}, "INVALID_BATCH_INTERVAL"),
        ({"unit": "MONTH", "ends_on": "Friday"}, "INVALID_PERIOD_ENDS_ON"),
        ({"start_date": "2026-01-01", "end_date": "2026-12-31", "unit": "MONTH", "ends_on": None}, None),
        ({"ends_on": None}, "INVALID_PERIOD_ENDS_ON"),
        ({"ends_on": "31st"}, "INVALID_PERIOD_ENDS_ON"),
        ({"ends_on": 9}, "INVALID_PERIOD_ENDS_ON"),
        ({"unit": "YEAR", "interval": 2, "ends_on": "June"}, "INVALID_BATCH_INTERVAL"),
        ({"unit": "YEAR", "ends_on": None}, "INVALID_PERIOD_ENDS_ON"),
        ({"start_date": "2026-01-05", "end_date": "2026-01-11"}, "BATCH_PERIODS_EMPTY"),
    ],
)
def test_the_batch_fields_fail_closed_before_any_period_is_planned(overrides, code):
    prepared = request(**overrides)
    if code is None:
        # A monthly batch is the one case where Period Ends On must stay unset.
        assert plan_financial_period_batch(scope(), prepared)
        return
    with pytest.raises(P6FinancialPeriodPersistenceError, match=code):
        plan_financial_period_batch(scope(), prepared)


def test_a_batch_wider_than_the_stored_limit_is_refused_rather_than_truncated():
    assert MAX_BATCH_PERIODS == 500
    with pytest.raises(P6FinancialPeriodPersistenceError, match="BATCH_PERIOD_COUNT_LIMIT"):
        plan_financial_period_batch(
            scope(), request(start_date="2026-01-05", end_date="2036-01-01", ends_on="Friday")
        )


def test_a_clashing_stored_period_refuses_the_whole_batch():
    """p.23 keeps the p.22 range rule, and a half-written fiscal calendar is worse
    than a refused one, so the batch is planned then written in one transaction."""

    repository, application = service()
    blocker = P6FinancialPeriod(
        scope(), "blocker", "Mid-January", "2026-01-12", "2026-01-20", "OPEN"
    )
    application.save(blocker)

    with pytest.raises(P6FinancialPeriodPersistenceError, match="OVERLAPPING_FINANCIAL_PERIOD"):
        application.create_batch(scope(), request())

    assert repository.list(scope()) == (blocker,)


def test_a_clean_batch_stores_every_period_and_replays_idempotently():
    repository, application = service()

    planned = plan_financial_period_batch(scope(), request())
    stored = application.create_batch(scope(), request())
    assert stored == planned
    assert repository.list(scope()) == planned
    # The same batch again matches the stored rows instead of duplicating them.
    assert application.create_batch(scope(), request()) == planned
    assert repository.list(scope()) == planned


def test_batch_create_is_write_authorized_and_reports_the_contract_batch_shape():
    schema_path = Path(__file__).parents[1] / "shared/contracts/p6-financial-period-api.v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    batch_branch = next(
        branch
        for branch in schema["oneOf"]
        if branch["properties"]["kind"]["const"] == "p6_financial_period_batch"
    )

    connection = sqlite3.connect(":memory:")
    repository = SQLiteP6FinancialPeriodRepository(connection)
    application = P6FinancialPeriodApplicationService(repository, Transactions(connection))
    instance = P6FinancialPeriodAPI(application, default_project_policy())

    with pytest.raises(AuthorizationError, match="authorization denied"):
        instance.batch_create(scope(), request(), auth_context=auth("viewer"))
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        instance.batch_create(
            scope(),
            request(),
            auth_context=AuthorizationContext(
                tenant_id="other", project_id="p1", user_id="u1", roles=frozenset({"planner"})
            ),
        )
    assert repository.list(scope()) == ()

    result = instance.batch_create(scope(), request(), auth_context=auth("planner"))
    assert result["contract_version"] == P6_FINANCIAL_PERIOD_API_VERSION
    assert result["kind"] == "p6_financial_period_batch"
    assert sorted(result) == sorted([*schema["required"], *batch_branch["required"]])
    assert result["created"] == len(result["financial_periods"]) == 3
    assert result["batch"] == {
        "start_date": "2026-01-05",
        "end_date": "2026-02-01",
        "unit": "WEEK",
        "interval": 1,
        "periods_end_on": "Friday",
    }
    assert [item["financial_period"]["period_id"] for item in result["financial_periods"]] == [
        "2026-01-10",
        "2026-01-17",
        "2026-01-24",
    ]
    assert repository.list(scope()) == tuple(
        P6FinancialPeriod(scope(), start, start, start, end, "OPEN")
        for start, end in (
            ("2026-01-10", "2026-01-16"),
            ("2026-01-17", "2026-01-23"),
            ("2026-01-24", "2026-01-30"),
        )
    )
