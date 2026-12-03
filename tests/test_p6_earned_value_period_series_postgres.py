from __future__ import annotations

import os
import uuid
from datetime import date
from decimal import Decimal

import pytest

psycopg = pytest.importorskip("psycopg")

from construction_pm.activity_master_repository import (
    ActivityMaster,
    PostgresActivityMasterRepository,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_activity_period_actual_repository import (
    P6ActivityPeriodActual,
    PostgresP6ActivityPeriodActualRepository,
)
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    PostgresP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_repository import (
    P6Baseline,
    PostgresP6BaselineRepository,
)
from construction_pm.p6_earned_value_period_series import (
    P6EarnedValuePeriodSeriesService,
)
from construction_pm.p6_earned_value_read_model import (
    P6EarnedValueReadModelService,
)
from construction_pm.p6_expense_repository import (
    P6Expense,
    PostgresP6ExpenseRepository,
)
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    PostgresP6FinancialPeriodRepository,
)
from construction_pm.scheduling.activity import ActivityStatus
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.time_duration import DurationUnit


@pytest.fixture(scope="module")
def postgres_dsn() -> str:
    dsn = os.getenv("P6_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("P6_TEST_POSTGRES_DSN is not configured")
    return dsn


@pytest.fixture()
def connection(postgres_dsn):
    conn = psycopg.connect(postgres_dsn)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


def _scope(revision: int = 7) -> BackendScope:
    suffix = uuid.uuid4().hex
    return BackendScope(f"tenant-{suffix}", f"project-{suffix}", revision)


def test_postgres_period_series_matches_the_sqlite_read_model(connection):
    scope = _scope()
    baselines = PostgresP6BaselineRepository(connection)
    baseline_activities = PostgresP6BaselineActivityRepository(connection)
    activities = PostgresActivityMasterRepository(connection)
    actuals = PostgresP6ActivityPeriodActualRepository(connection)
    expenses = PostgresP6ExpenseRepository(connection)
    periods = PostgresP6FinancialPeriodRepository(connection)
    for repository in (
        baselines,
        baseline_activities,
        activities,
        actuals,
        expenses,
        periods,
    ):
        repository.initialize()

    baselines.upsert(
        P6Baseline(
            scope, "B-1", "Approved Baseline", "PRIMARY", scope.project_revision,
            "2026-11-01T10:00:00Z", None,
        )
    )
    baseline_activities.save_many(
        (
            P6BaselineActivity(
                scope, "B-1", "A", date(2026, 11, 2), date(2026, 11, 6),
                Decimal("1000"), "USD", None, "ACTIVITY_PERCENT_COMPLETE",
            ),
            P6BaselineActivity(
                scope, "B-1", "B", date(2026, 11, 9), date(2026, 11, 13),
                Decimal("500"), "USD", None, "ZERO_HUNDRED",
            ),
        )
    )
    activities.save(
        ActivityMaster(
            scope=scope,
            activity_id="A",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            actual_start=date(2026, 11, 2),
            percent_complete=50.0,
            status=ActivityStatus.IN_PROGRESS,
        )
    )
    activities.save(
        ActivityMaster(
            scope=scope,
            activity_id="B",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            actual_start=date(2026, 11, 9),
            actual_finish=date(2026, 11, 13),
            percent_complete=100.0,
            status=ActivityStatus.COMPLETED,
        )
    )
    periods.upsert(P6FinancialPeriod(scope, "P1", "First", "2026-11-01", "2026-11-04"))
    periods.upsert(P6FinancialPeriod(scope, "P2", "Second", "2026-11-05", "2026-11-13"))
    actuals.upsert(
        P6ActivityPeriodActual(
            scope, "PA-P1", "A", "P1", actual_cost=Decimal("300"), currency="USD"
        )
    )
    actuals.upsert(
        P6ActivityPeriodActual(
            scope, "PB-P2", "B", "P2", actual_cost=Decimal("500"), currency="USD"
        )
    )
    # The default ETC method needs the in-progress activity's remaining cost.
    expenses.upsert(
        P6Expense(
            scope,
            "E-A",
            "Activity expense",
            "cost",
            activity_id="A",
            remaining_cost=Decimal("400"),
            currency="USD",
        )
    )

    resolver = WorkingTimeResolver(
        WorkingCalendar(
            working_weekdays=frozenset({0, 1, 2, 3, 4}),
            holidays=frozenset(),
        )
    )
    service = P6EarnedValuePeriodSeriesService(
        earned_value=P6EarnedValueReadModelService(
            baseline_activities=baseline_activities,
            activities=activities,
            actuals=actuals,
            expenses=expenses,
            resolver=resolver,
        ),
        periods=periods,
        actuals=actuals,
    )
    payload = service.read(
        scope, "B-1", currency="USD", data_date=date(2026, 11, 13)
    ).to_payload()

    assert [row["period_id"] for row in payload["periods"]] == ["P1", "P2"]
    assert [Decimal(row["planned_value"]) for row in payload["periods"]] == [
        Decimal("600"),
        Decimal("1500"),
    ]
    assert [Decimal(row["cumulative_actual_cost"]) for row in payload["periods"]] == [
        Decimal("300"),
        Decimal("800"),
    ]
    assert Decimal(payload["current_earned_value"]["earned_value"]) == Decimal(
        "1000"
    )
    assert Decimal(payload["current_earned_value"]["actual_cost"]) == Decimal("800")
