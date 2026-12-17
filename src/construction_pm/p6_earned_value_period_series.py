from __future__ import annotations

"""Financial-period Earned Value series over persisted project facts.

P6 can display Actual and Earned Value using financial period data. CUBI stores
financial periods, per-period activity actual costs and one current EVM
measurement, but it does not store historical percent complete per period. This
read model therefore reports only values the stored facts support:

* ``planned_value`` is the EVM Planned Value time-phased at each period end.
* ``period_actual_cost`` is the stored period actual cost for that period.
* ``current_earned_value`` is the single EVM snapshot at the requested Data Date.

Per-period Earned Value is not derived from the current percent complete,
because that would fabricate history. The payload reports that limitation
explicitly instead of repeating one current value for every period.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

from .backend_p0.models import BackendScope
from .p6_activity_period_actual_repository import P6ActivityPeriodActual
from .p6_earned_value_read_model import (
    P6EarnedValueReadModel,
    P6EarnedValueReadModelError,
    P6EarnedValueReadModelService,
    P6EarnedValueSettings,
)
from .p6_financial_period_repository import P6FinancialPeriod
from .scheduling.earned_value import ETC_REMAINING_COST, EarnedValueResult

P6_EARNED_VALUE_PERIOD_SERIES_VERSION = "p6-earned-value-period-series.v1"

LIMITATION_EARNED_VALUE_CURRENT_SNAPSHOT = (
    "EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT"
)
LIMITATION_PERIOD_ACTUALS_EXCLUDE_EXPENSES = (
    "PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES"
)
LIMITATION_PERIOD_ACTUALS_EXCLUDE_UNASSIGNED = (
    "PERIOD_ACTUAL_COST_EXCLUDES_UNASSIGNED_PERIODS"
)
LIMITATION_PLANNED_VALUE_AT_PERIOD_END = (
    "PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END"
)


class P6EarnedValuePeriodSeriesError(ValueError):
    """Raised when stored financial periods cannot form one honest series."""


PeriodCosts = dict[str, Decimal]
PeriodActivities = dict[str, frozenset[str]]
UnassignedPeriodCosts = dict[str, tuple[Decimal, frozenset[str]]]


class FinancialPeriodSource(Protocol):
    def list(self, scope: BackendScope) -> tuple[P6FinancialPeriod, ...]: ...


class PeriodActualSource(Protocol):
    def list(
        self,
        scope: BackendScope,
        activity_id: str | None = None,
        period_id: str | None = None,
    ) -> tuple[P6ActivityPeriodActual, ...]: ...


@dataclass(frozen=True)
class P6EarnedValuePeriodFact:
    period_id: str
    name: str
    start_date: str
    end_date: str
    status: str
    planned_value: Decimal
    period_planned_value: Decimal
    period_actual_cost: Decimal
    cumulative_actual_cost: Decimal
    actual_activity_count: int
    pv_method: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "period_id": self.period_id,
            "name": self.name,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "status": self.status,
            "planned_value": str(self.planned_value),
            "period_planned_value": str(self.period_planned_value),
            "period_actual_cost": str(self.period_actual_cost),
            "cumulative_actual_cost": str(self.cumulative_actual_cost),
            "actual_activity_count": self.actual_activity_count,
            "pv_method": self.pv_method,
        }


@dataclass(frozen=True)
class P6EarnedValueUnassignedPeriodActual:
    period_id: str
    period_actual_cost: Decimal
    activity_count: int

    def to_payload(self) -> dict[str, Any]:
        return {
            "period_id": self.period_id,
            "period_actual_cost": str(self.period_actual_cost),
            "activity_count": self.activity_count,
        }


@dataclass(frozen=True)
class P6EarnedValuePeriodSeries:
    scope: BackendScope
    baseline_id: str
    currency: str
    data_date: date
    periods: tuple[P6EarnedValuePeriodFact, ...]
    unassigned_actuals: tuple[P6EarnedValueUnassignedPeriodActual, ...]
    earned_value: EarnedValueResult

    def to_payload(self) -> dict[str, Any]:
        assigned_cost = sum(
            (row.period_actual_cost for row in self.periods), Decimal("0")
        )
        unassigned_cost = sum(
            (row.period_actual_cost for row in self.unassigned_actuals),
            Decimal("0"),
        )
        limitations = [
            LIMITATION_EARNED_VALUE_CURRENT_SNAPSHOT,
            LIMITATION_PERIOD_ACTUALS_EXCLUDE_EXPENSES,
            LIMITATION_PLANNED_VALUE_AT_PERIOD_END,
        ]
        if self.unassigned_actuals:
            limitations.append(LIMITATION_PERIOD_ACTUALS_EXCLUDE_UNASSIGNED)
        return {
            "contract_version": P6_EARNED_VALUE_PERIOD_SERIES_VERSION,
            "kind": "p6_earned_value_period_series",
            "scope": {
                "tenant_id": self.scope.tenant_id,
                "project_id": self.scope.project_id,
                "project_revision": self.scope.project_revision,
            },
            "baseline_id": self.baseline_id,
            "currency": self.currency,
            "data_date": self.data_date.isoformat(),
            "period_earned_value_available": False,
            "periods": [row.to_payload() for row in self.periods],
            "unassigned_period_actuals": [
                row.to_payload() for row in self.unassigned_actuals
            ],
            "current_earned_value": self.earned_value.canonical_snapshot(),
            "totals": {
                "stored_period_actual_cost": str(assigned_cost),
                "unassigned_period_actual_cost": str(unassigned_cost),
                "planned_value": str(self.earned_value.planned_value),
                "earned_value": str(self.earned_value.earned_value),
                "actual_cost": str(self.earned_value.actual_cost),
                "budget_at_completion": (
                    None
                    if self.earned_value.budget_at_completion is None
                    else str(self.earned_value.budget_at_completion)
                ),
            },
            "limitations": limitations,
        }


@dataclass(frozen=True)
class P6EarnedValuePeriodSeriesService:
    """Compose financial periods, period actuals and the shared EVM core."""

    earned_value: P6EarnedValueReadModelService
    periods: FinancialPeriodSource
    actuals: PeriodActualSource

    def _currency(
        self,
        scope: BackendScope,
        baseline_id: str,
        currency: str | None,
    ) -> str:
        if currency is not None:
            if not isinstance(currency, str) or not currency.strip():
                raise P6EarnedValuePeriodSeriesError("EVM_CURRENCY_REQUIRED")
            return currency
        baseline = self.earned_value.baseline_activities.list(scope, baseline_id)
        currencies = {row.currency for row in baseline}
        if not currencies:
            raise P6EarnedValueReadModelError(
                f"EVM_BASELINE_ACTIVITIES_EMPTY:{baseline_id}"
            )
        if len(currencies) != 1:
            raise P6EarnedValuePeriodSeriesError("EVM_BASELINE_CURRENCY_MIXED")
        return next(iter(currencies))

    def _actual_cost_by_period(
        self,
        scope: BackendScope,
        period_ids: frozenset[str],
        *,
        currency: str,
    ) -> tuple[PeriodCosts, PeriodActivities, UnassignedPeriodCosts]:
        cost_by_period = {period_id: Decimal("0") for period_id in period_ids}
        activities_by_period: dict[str, set[str]] = {
            period_id: set() for period_id in period_ids
        }
        unassigned: dict[str, tuple[Decimal, set[str]]] = {}
        for row in self.actuals.list(scope):
            if row.currency is not None and row.currency != currency:
                raise P6EarnedValueReadModelError(
                    f"EVM_ACTUAL_CURRENCY_MISMATCH:{row.activity_id}"
                )
            if row.actual_cost is None:
                continue
            if row.period_id in period_ids:
                cost_by_period[row.period_id] += row.actual_cost
                activities_by_period[row.period_id].add(row.activity_id)
                continue
            current, activities = unassigned.get(
                row.period_id, (Decimal("0"), set())
            )
            unassigned[row.period_id] = (
                current + row.actual_cost,
                activities | {row.activity_id},
            )
        return (
            cost_by_period,
            {
                period_id: frozenset(activities)
                for period_id, activities in activities_by_period.items()
            },
            {
                period_id: (cost, frozenset(activities))
                for period_id, (cost, activities) in unassigned.items()
            },
        )

    def read(
        self,
        scope: BackendScope,
        baseline_id: str,
        *,
        currency: str | None = None,
        data_date: date | None = None,
        etc_method: str = ETC_REMAINING_COST,
        performance_factor: Decimal | None = None,
        settings: P6EarnedValueSettings | None = None,
    ) -> P6EarnedValuePeriodSeries:
        scope.validate()
        if data_date is not None and (
            not isinstance(data_date, date) or isinstance(data_date, datetime)
        ):
            raise P6EarnedValueReadModelError("EVM_DATA_DATE_INVALID")
        stored = self.periods.list(scope)
        if not stored:
            raise P6EarnedValuePeriodSeriesError("EVM_FINANCIAL_PERIODS_EMPTY")
        ordered = tuple(
            sorted(
                stored,
                key=lambda row: (row.end_date, row.start_date, row.period_id),
            )
        )
        resolved_currency = self._currency(scope, baseline_id, currency)
        cost_by_period, activities_by_period, unassigned = (
            self._actual_cost_by_period(
                scope,
                frozenset(row.period_id for row in ordered),
                currency=resolved_currency,
            )
        )

        measurements: dict[date, P6EarnedValueReadModel] = {}

        def measure(day: date) -> P6EarnedValueReadModel:
            existing = measurements.get(day)
            if existing is None:
                existing = self.earned_value.read(
                    scope,
                    baseline_id,
                    data_date=day,
                    currency=resolved_currency,
                    etc_method=etc_method,
                    performance_factor=performance_factor,
                    settings=settings,
                )
                measurements[day] = existing
            return existing

        facts: list[P6EarnedValuePeriodFact] = []
        previous_planned = Decimal("0")
        cumulative_actual = Decimal("0")
        for row in ordered:
            end_date = date.fromisoformat(row.end_date)
            measurement = measure(end_date)
            planned = measurement.result.earned_value.planned_value
            period_planned = planned - previous_planned
            if period_planned < 0:
                raise P6EarnedValuePeriodSeriesError(
                    "EVM_PERIOD_PLANNED_VALUE_DECREASED"
                )
            period_actual = cost_by_period[row.period_id]
            cumulative_actual += period_actual
            facts.append(
                P6EarnedValuePeriodFact(
                    period_id=row.period_id,
                    name=row.name,
                    start_date=row.start_date,
                    end_date=row.end_date,
                    status=row.status,
                    planned_value=planned,
                    period_planned_value=period_planned,
                    period_actual_cost=period_actual,
                    cumulative_actual_cost=cumulative_actual,
                    actual_activity_count=len(
                        activities_by_period[row.period_id]
                    ),
                    pv_method=measurement.result.pv_method,
                )
            )
            previous_planned = planned

        snapshot_date = (
            data_date
            if data_date is not None
            else date.fromisoformat(ordered[-1].end_date)
        )
        snapshot = measure(snapshot_date)
        unassigned_rows = tuple(
            P6EarnedValueUnassignedPeriodActual(
                period_id=period_id,
                period_actual_cost=cost,
                activity_count=len(activities),
            )
            for period_id, (cost, activities) in sorted(unassigned.items())
        )
        return P6EarnedValuePeriodSeries(
            scope=scope,
            baseline_id=baseline_id,
            currency=resolved_currency,
            data_date=snapshot_date,
            periods=tuple(facts),
            unassigned_actuals=unassigned_rows,
            earned_value=snapshot.result.earned_value,
        )


__all__ = [
    "LIMITATION_EARNED_VALUE_CURRENT_SNAPSHOT",
    "LIMITATION_PERIOD_ACTUALS_EXCLUDE_EXPENSES",
    "LIMITATION_PERIOD_ACTUALS_EXCLUDE_UNASSIGNED",
    "LIMITATION_PLANNED_VALUE_AT_PERIOD_END",
    "P6_EARNED_VALUE_PERIOD_SERIES_VERSION",
    "P6EarnedValuePeriodFact",
    "P6EarnedValuePeriodSeries",
    "P6EarnedValuePeriodSeriesError",
    "P6EarnedValuePeriodSeriesService",
    "P6EarnedValueUnassignedPeriodActual",
]
