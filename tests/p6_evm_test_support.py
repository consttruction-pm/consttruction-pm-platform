from __future__ import annotations

"""Shared SQLite harness for financial-period Earned Value tests."""

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_activity_period_actual_repository import (
    P6ActivityPeriodActual,
    SQLiteP6ActivityPeriodActualRepository,
)
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_repository import (
    P6Baseline,
    SQLiteP6BaselineRepository,
)
from construction_pm.p6_earned_value_period_series import (
    P6EarnedValuePeriodSeriesService,
)
from construction_pm.p6_earned_value_period_series_api import (
    P6EarnedValuePeriodSeriesAPI,
)
from construction_pm.p6_earned_value_read_model import (
    P6EarnedValueReadModelService,
)
from construction_pm.p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from construction_pm.p6_expense_repository import P6Expense, SQLiteP6ExpenseRepository
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    SQLiteP6FinancialPeriodRepository,
)
from construction_pm.scheduling.activity import ActivityStatus
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

NOW = datetime(2026, 11, 3, tzinfo=timezone.utc)
PROJECT = "p1"
REVISION = 2
SCOPE = BackendScope("t1", PROJECT, REVISION)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def __init__(self) -> None:
        self.item = ProjectSummary(PROJECT, "t1", "EVM Project", REVISION)

    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary(PROJECT, tenant_id, self.item.name, REVISION),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, self.item.name, REVISION)


def resolver() -> WorkingTimeResolver:
    return WorkingTimeResolver(
        WorkingCalendar(
            working_weekdays=frozenset({0, 1, 2, 3, 4}),
            holidays=frozenset(),
        )
    )


class Harness:
    def __init__(self, roles=frozenset({"project_admin"})) -> None:
        session = AuthenticatedSession(
            "s1", "u1", "t1", roles, NOW + timedelta(hours=1)
        )
        service = ProjectLifecycleService(
            Sessions(session), Projects(), default_project_policy()
        )
        self.lifecycle = ProjectLifecycleAPI(service)
        self.connection = sqlite3.connect(":memory:")
        self.baselines = SQLiteP6BaselineRepository(self.connection)
        self.baseline_activities = SQLiteP6BaselineActivityRepository(self.connection)
        self.activities = SQLiteActivityMasterRepository(self.connection)
        self.actuals = SQLiteP6ActivityPeriodActualRepository(self.connection)
        self.expenses = SQLiteP6ExpenseRepository(self.connection)
        self.wbs = SQLiteWBSMasterRepository(self.connection)
        self.periods = SQLiteP6FinancialPeriodRepository(self.connection)
        policy = default_project_policy()
        earned_value_service = P6EarnedValueReadModelService(
            baseline_activities=self.baseline_activities,
            activities=self.activities,
            actuals=self.actuals,
            expenses=self.expenses,
            resolver_provider=self._resolver_for,
            wbs_repository=self.wbs,
        )
        self.earned_value_service = earned_value_service
        self.period_series_service = P6EarnedValuePeriodSeriesService(
            earned_value=earned_value_service,
            periods=self.periods,
            actuals=self.actuals,
        )
        self.routes = ProjectLifecycleHttpRoutes(
            self.lifecycle,
            clock=type("Clock", (), {"now": lambda self: NOW})(),
            p6_earned_value_read_api=P6EarnedValueReadModelAPI(
                earned_value_service, policy
            ),
            p6_earned_value_period_api=P6EarnedValuePeriodSeriesAPI(
                self.period_series_service, policy
            ),
        )

    def _resolver_for(self, scope: BackendScope) -> WorkingTimeResolver:
        return resolver()

    def seed(self) -> None:
        self.baselines.upsert(
            P6Baseline(
                SCOPE, "B-1", "Approved Baseline", "PRIMARY", REVISION,
                "2026-11-01T10:00:00Z", None,
            )
        )
        self.baseline_activities.save_many(
            (
                P6BaselineActivity(
                    SCOPE, "B-1", "A", date(2026, 11, 2), date(2026, 11, 6),
                    Decimal("1000"), "USD", "W-1",
                    "ACTIVITY_PERCENT_COMPLETE",
                ),
                P6BaselineActivity(
                    SCOPE, "B-1", "B", date(2026, 11, 9), date(2026, 11, 13),
                    Decimal("500"), "USD", "W-2",
                    "ZERO_HUNDRED",
                ),
            )
        )
        self.wbs.save(
            WBSMaster(
                SCOPE, "W-ROOT", WBSParentKind.PROJECT, None, "1", "Root", 0
            )
        )
        for wbs_id, code, name in (("W-1", "1.1", "Civil"), ("W-2", "1.2", "Process")):
            self.wbs.save(
                WBSMaster(
                    SCOPE, wbs_id, WBSParentKind.WBS, "W-ROOT", code, name, 0
                )
            )
        self.activities.save(
            ActivityMaster(
                scope=SCOPE,
                activity_id="A",
                duration_value=Decimal("5"),
                duration_unit=DurationUnit.WORKING_DAY,
                actual_start=date(2026, 11, 2),
                percent_complete=50.0,
                status=ActivityStatus.IN_PROGRESS,
                wbs_id="W-1",
            )
        )
        self.activities.save(
            ActivityMaster(
                scope=SCOPE,
                activity_id="B",
                duration_value=Decimal("5"),
                duration_unit=DurationUnit.WORKING_DAY,
                actual_start=date(2026, 11, 9),
                actual_finish=date(2026, 11, 13),
                percent_complete=100.0,
                status=ActivityStatus.COMPLETED,
                wbs_id="W-2",
            )
        )
        self.expenses.upsert(
            P6Expense(
                SCOPE, "E-A", "Activity expense", "cost", activity_id="A",
                actual_cost=Decimal("50"), remaining_cost=Decimal("400"),
                currency="USD",
            )
        )

    def add_period(
        self,
        period_id: str,
        start_date: str,
        end_date: str,
        *,
        name: str | None = None,
        status: str = "OPEN",
    ) -> None:
        self.periods.upsert(
            P6FinancialPeriod(
                SCOPE,
                period_id,
                name or f"Period {period_id}",
                start_date,
                end_date,
                status,
            )
        )

    def seed_periods(self) -> None:
        self.add_period("P1", "2026-11-01", "2026-11-04", name="November 1-4")
        self.add_period("P2", "2026-11-05", "2026-11-13", name="November 5-13")
        self.add_period("P3", "2026-11-14", "2026-11-30", name="November 14-30")

    def seed_period_actuals(self) -> None:
        for actual_id, activity_id, period_id, cost in (
            ("PA-P1", "A", "P1", "300"),
            ("PB-P2", "B", "P2", "500"),
            ("PA-P3", "A", "P3", "100"),
        ):
            self.actuals.upsert(
                P6ActivityPeriodActual(
                    SCOPE,
                    actual_id,
                    activity_id,
                    period_id,
                    actual_cost=Decimal(cost),
                    currency="USD",
                )
            )

    def request(self, payload: dict, project_id: str = PROJECT):
        return self.routes.handle(
            "POST",
            f"/api/projects/{project_id}/p6/earned-value",
            cookies={"cp_session": "s1"},
            body=json.dumps(payload).encode(),
        )

    def request_periods(self, payload: dict, project_id: str = PROJECT):
        return self.routes.handle(
            "POST",
            f"/api/projects/{project_id}/p6/earned-value/periods",
            cookies={"cp_session": "s1"},
            body=json.dumps(payload).encode(),
        )
