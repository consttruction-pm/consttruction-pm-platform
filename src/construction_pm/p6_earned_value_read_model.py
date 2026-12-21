from __future__ import annotations

"""Authoritative project Earned Value read model.

The service binds three existing authoritative sources to the shared EVM core:
the immutable baseline activity values, the current activity progress, and the
persisted actual/expense cost rows. It never reads display dates or calculates
schedule dates in the client.
"""

from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Iterable, Protocol

from .activity_master_repository import ActivityMaster
from .backend_p0.models import BackendScope
from .p6_activity_period_actual_repository import P6ActivityPeriodActual
from .p6_baseline_activity_repository import P6BaselineActivity
from .p6_earned_value_defaults import (
    P6EarnedValueDefaultsPolicy,
    stored_defaults,
)
from .p6_expense_cost import resolve_expense_costs
from .p6_expense_repository import P6Expense
from .scheduling.calendar import WorkingTimeResolver
from .scheduling.earned_value import (
    ETC_PF_CPI,
    ETC_PF_CPI_SPI,
    ETC_PF_ONE,
    ETC_REMAINING_COST,
    ETC_USER_PF,
)
from .scheduling.evm_source import (
    EarnedValueAssignment,
    EarnedValueCurrentWindow,
    EarnedValueCostAdjustment,
    EarnedValuePVBucket,
    EarnedValuePVCurve,
    EarnedValueProgress,
    EarnedValueSourceError,
    EarnedValueSourceResult,
    EarnedValueTechniqueOverride,
    EarnedValueWBSMilestone,
    select_earned_value_sources,
)
from .wbs_master_repository import WBSParentKind, WBSPersistenceError

P6_EARNED_VALUE_READ_MODEL_VERSION = "p6-earned-value-read-model.v1"

# The Admin, Preferences Earned Value tab stores its ETC section in the same vocabulary
# the core uses; the names are mapped rather than passed through so the core's constants
# stay the single source of a method, and tests/test_p6_earned_value_defaults_v26.py
# pins that the two vocabularies hold the same five values.
ETC_METHOD_BY_TAB_TECHNIQUE = {
    "REMAINING_COST": ETC_REMAINING_COST,
    "PF_ONE": ETC_PF_ONE,
    "PF_CPI": ETC_PF_CPI,
    "PF_CPI_SPI": ETC_PF_CPI_SPI,
    "USER_PF": ETC_USER_PF,
}


class P6EarnedValueReadModelError(ValueError):
    """Raised when persisted facts cannot form one EVM measurement."""


class BaselineActivitySource(Protocol):
    def list(
        self, scope: BackendScope, baseline_id: str
    ) -> tuple[P6BaselineActivity, ...]: ...


class CurrentActivitySource(Protocol):
    def list(self, scope: BackendScope) -> tuple[ActivityMaster, ...]: ...


class ActivityActualSource(Protocol):
    def list(
        self,
        scope: BackendScope,
        activity_id: str | None = None,
        period_id: str | None = None,
    ) -> tuple[P6ActivityPeriodActual, ...]: ...


class ExpenseSource(Protocol):
    def list(
        self,
        scope: BackendScope,
        activity_id: str | None = None,
        wbs_id: str | None = None,
    ) -> tuple[P6Expense, ...]: ...


class WBSHierarchySource(Protocol):
    def list(self, scope: BackendScope) -> tuple[object, ...]: ...


class AssignmentCostSource(Protocol):
    def list(
        self, scope: BackendScope, activity_id: str | None = None
    ) -> tuple[object, ...]: ...


@dataclass(frozen=True)
class P6EarnedValueSettings:
    """Project-level WBS Earned Value settings for one measurement.

    These settings are not part of the immutable baseline activity values.
    Keeping them explicit lets the read model report exactly which override
    or milestone facts produced the result instead of reading hidden state.
    """

    technique_overrides: tuple[EarnedValueTechniqueOverride, ...] = ()
    wbs_milestones: tuple[EarnedValueWBSMilestone, ...] = ()
    pv_buckets: tuple[EarnedValuePVBucket, ...] = ()
    pv_curves: tuple[EarnedValuePVCurve, ...] = ()

    def validate(self) -> None:
        for values, expected, code in (
            (
                self.technique_overrides,
                EarnedValueTechniqueOverride,
                "EVM_TECHNIQUE_OVERRIDE_REQUIRED",
            ),
            (
                self.wbs_milestones,
                EarnedValueWBSMilestone,
                "EVM_WBS_MILESTONE_REQUIRED",
            ),
            (self.pv_buckets, EarnedValuePVBucket, "EVM_PV_BUCKET_REQUIRED"),
            (self.pv_curves, EarnedValuePVCurve, "EVM_PV_CURVE_REQUIRED"),
        ):
            if not isinstance(values, tuple):
                raise P6EarnedValueReadModelError(code)
            if any(not isinstance(value, expected) for value in values):
                raise P6EarnedValueReadModelError(code)


def _wbs_ancestry_map(
    records: Iterable[object],
    scope: BackendScope,
) -> dict[str, tuple[str, ...]]:
    """Return root-to-parent WBS ancestry for the persisted hierarchy."""
    nodes: dict[str, object] = {}
    for record in records:
        try:
            record.validate()  # type: ignore[attr-defined]
        except WBSPersistenceError as exc:
            raise P6EarnedValueReadModelError(str(exc)) from exc
        if record.scope != scope:  # type: ignore[attr-defined]
            raise P6EarnedValueReadModelError(
                f"EVM_WBS_SCOPE_MISMATCH:{record.wbs_id}"  # type: ignore[attr-defined]
            )
        if record.wbs_id in nodes:  # type: ignore[attr-defined]
            raise P6EarnedValueReadModelError(
                f"EVM_DUPLICATE_WBS_ID:{record.wbs_id}"  # type: ignore[attr-defined]
            )
        nodes[record.wbs_id] = record  # type: ignore[attr-defined]

    cache: dict[str, tuple[str, ...]] = {}

    def ancestry(wbs_id: str) -> tuple[str, ...]:
        cached = cache.get(wbs_id)
        if cached is not None:
            return cached
        path: list[str] = []
        seen: set[str] = set()
        current = wbs_id
        while True:
            if current in seen:
                raise P6EarnedValueReadModelError(f"EVM_WBS_ANCESTRY_CYCLE:{wbs_id}")
            seen.add(current)
            node = nodes.get(current)
            if node is None:
                raise P6EarnedValueReadModelError(
                    f"EVM_WBS_ANCESTRY_INCOMPLETE:{wbs_id}:{current}"
                )
            if node.parent_kind is WBSParentKind.PROJECT:  # type: ignore[attr-defined]
                break
            parent = node.parent_wbs_id  # type: ignore[attr-defined]
            if parent is None:
                raise P6EarnedValueReadModelError(
                    f"EVM_WBS_ANCESTRY_INCOMPLETE:{wbs_id}:{current}"
                )
            path.append(parent)
            current = parent
        value = tuple(reversed(path))
        cache[wbs_id] = value
        return value

    return {wbs_id: ancestry(wbs_id) for wbs_id in sorted(nodes)}


@dataclass(frozen=True)
class P6EarnedValueReadModel:
    scope: BackendScope
    baseline_id: str
    data_date: date
    currency: str
    result: EarnedValueSourceResult

    def to_payload(self) -> dict[str, Any]:
        return {
            "contract_version": P6_EARNED_VALUE_READ_MODEL_VERSION,
            "kind": "p6_earned_value_read_model",
            "scope": {
                "tenant_id": self.scope.tenant_id,
                "project_id": self.scope.project_id,
                "project_revision": self.scope.project_revision,
            },
            "baseline_id": self.baseline_id,
            "data_date": self.data_date.isoformat(),
            "currency": self.currency,
            **self.result.canonical_payload(),
        }


def _status_value(value: object) -> str:
    return str(getattr(value, "value", value))


def _current_percent(activity: ActivityMaster) -> Decimal:
    raw = activity.percent_complete
    if raw is None:
        return Decimal("0")
    try:
        value = Decimal(str(raw))
    except (ArithmeticError, TypeError, ValueError) as exc:
        raise P6EarnedValueReadModelError(
            f"EVM_ACTIVITY_PERCENT_COMPLETE_INVALID:{activity.activity_id}"
        ) from exc
    if not value.is_finite() or value < 0 or value > 100:
        raise P6EarnedValueReadModelError(
            f"EVM_ACTIVITY_PERCENT_COMPLETE_INVALID:{activity.activity_id}"
        )
    return value


def _effective_percent(activity: ActivityMaster) -> Decimal:
    """Help's completion percentage for an activity row, as this loop already reads it.

    Shared with the earned-value row below so an auto-computed expense actual
    (pages.txt:40242-40244) can never use a different percentage than the activity's
    own earned value does. The stored percentage is validated first, exactly as the
    activity branch always did.
    """

    percent = _current_percent(activity)
    status = _status_value(activity.status)
    if status == "COMPLETED" or activity.actual_finish is not None:
        return Decimal("100")
    if status == "IN_PROGRESS" or activity.actual_start is not None:
        return percent
    return Decimal("0")


def _progress_rows(
    baseline: Iterable[P6BaselineActivity],
    activities: Iterable[ActivityMaster],
    actuals: Iterable[P6ActivityPeriodActual],
    expenses: Iterable[P6Expense],
    *,
    currency: str,
) -> tuple[tuple[EarnedValueProgress, ...], tuple[EarnedValueCostAdjustment, ...]]:
    baseline_rows = tuple(baseline)
    baseline_ids = frozenset(row.activity_id for row in baseline_rows)
    activity_map: dict[str, ActivityMaster] = {}
    for activity in activities:
        if activity.activity_id in activity_map:
            raise P6EarnedValueReadModelError(
                f"EVM_DUPLICATE_CURRENT_ACTIVITY:{activity.activity_id}"
            )
        activity_map[activity.activity_id] = activity

    actual_cost: dict[str, Decimal] = {}
    for row in actuals:
        if row.currency is not None and row.currency != currency:
            raise P6EarnedValueReadModelError(
                f"EVM_ACTUAL_CURRENCY_MISMATCH:{row.activity_id}"
            )
        if row.activity_id not in baseline_ids:
            raise P6EarnedValueReadModelError(
                f"EVM_ACTUAL_ACTIVITY_NOT_IN_BASELINE:{row.activity_id}"
            )
        if row.actual_cost is None:
            continue
        actual_cost[row.activity_id] = (
            actual_cost.get(row.activity_id, Decimal("0")) + row.actual_cost
        )

    remaining_cost: dict[str, Decimal | None] = {}
    cost_adjustments: list[EarnedValueCostAdjustment] = []
    for row in expenses:
        if row.currency is not None and row.currency != currency:
            raise P6EarnedValueReadModelError(
                f"EVM_EXPENSE_CURRENCY_MISMATCH:{row.activity_id or row.wbs_id}"
            )
        if row.activity_id is None:
            # A WBS or project expense has no activity EVM row. Keep it as an
            # attributable cost adjustment instead of spreading it across
            # activities or silently dropping it.
            cost_adjustments.append(
                EarnedValueCostAdjustment(
                    wbs_id=row.wbs_id,
                    actual_cost=row.actual_cost or Decimal("0"),
                    remaining_cost=row.remaining_cost,
                )
            )
            continue
        if row.activity_id not in baseline_ids:
            raise P6EarnedValueReadModelError(
                f"EVM_EXPENSE_ACTIVITY_NOT_IN_BASELINE:{row.activity_id}"
            )
        if row.auto_compute_actuals and row.activity_id in activity_map:
            # Help computes this expense's actual from the activity's completion
            # percentage and lets remaining follow its own equation
            # (pages.txt:40234-40236, :40242-40244). Only a flagged row is re-derived:
            # an unflagged row keeps its stored pair, so the deliberate
            # "unknown remaining poisons the activity" rule is untouched.
            costs = resolve_expense_costs(
                planned_cost=row.planned_cost,
                actual_cost=row.actual_cost,
                remaining_cost=row.remaining_cost,
                auto_compute_actuals=True,
                percent_complete=_effective_percent(activity_map[row.activity_id]),
            )
            row = replace(
                row,
                actual_cost=costs.actual_cost,
                remaining_cost=costs.remaining_cost,
            )
        if row.actual_cost is not None:
            actual_cost[row.activity_id] = (
                actual_cost.get(row.activity_id, Decimal("0")) + row.actual_cost
            )
        current = remaining_cost.get(row.activity_id, Decimal("0"))
        if current is None or row.remaining_cost is None:
            remaining_cost[row.activity_id] = None
        else:
            remaining_cost[row.activity_id] = current + row.remaining_cost

    result: list[EarnedValueProgress] = []
    for row in baseline_rows:
        activity_id = row.activity_id
        current = activity_map.get(activity_id)
        if current is None:
            raise P6EarnedValueReadModelError(
                f"EVM_CURRENT_ACTIVITY_MISSING:{activity_id}"
            )
        if current.scope != row.scope:
            raise P6EarnedValueReadModelError(
                f"EVM_CURRENT_ACTIVITY_SCOPE_MISMATCH:{activity_id}"
            )
        status = _status_value(current.status)
        completed = status == "COMPLETED" or current.actual_finish is not None
        started = (
            completed
            or status == "IN_PROGRESS"
            or current.actual_start is not None
        )
        percent = _effective_percent(current)
        default_remaining = Decimal("0") if completed else None
        result.append(
            EarnedValueProgress(
                activity_id=activity_id,
                percent_complete=percent,
                started=started,
                completed=completed,
                actual_cost=actual_cost.get(activity_id, Decimal("0")),
                currency=currency,
                remaining_cost=remaining_cost.get(activity_id, default_remaining),
            )
        )
    return tuple(result), tuple(cost_adjustments)


def _as_date(value: object) -> date | None:
    """A stored datetime read as the calendar day it falls on."""

    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _current_windows(
    baseline: Iterable[P6BaselineActivity],
    activities: Iterable[ActivityMaster],
    tab: object,
) -> tuple[EarnedValueCurrentWindow, ...]:
    """The activities' own windows, but only when the stored mode asks for them.

    The shipped planned-planned mode reads nothing extra, so it cannot change a number or
    the cost of a read. A mode that names current dates uses the progressed dates CUBI
    already stores - actual start, then the remaining start a status run leaves, and the
    actual or expected finish. An activity whose window is not fully known, or whose dates
    run backwards, is left out and measured on its baseline window instead: the tab is a
    default, and dropping a row from a measurement is not what any printed page says.
    """

    if not bool(getattr(tab, "uses_current_dates", lambda: False)()):
        return ()
    by_id = {activity.activity_id: activity for activity in activities}
    rows: list[EarnedValueCurrentWindow] = []
    for row in baseline:
        activity = by_id.get(row.activity_id)
        if activity is None:
            continue
        start = _as_date(activity.actual_start) or _as_date(activity.remaining_start)
        finish = _as_date(activity.actual_finish) or _as_date(activity.expected_finish)
        if start is None or finish is None or finish < start:
            continue
        rows.append(
            EarnedValueCurrentWindow(
                activity_id=row.activity_id,
                start=start,
                finish=finish,
            )
        )
    return tuple(rows)


def _assignment_rows(
    assignments: Iterable[object],
    baseline_ids: frozenset[str],
    *,
    currency: str,
) -> tuple[EarnedValueAssignment, ...]:
    """Convert persisted assignment costs into explicit EVM decompositions.

    Assignments for activities outside the selected baseline are ignored, just
    as current activities outside the baseline are ignored by progress. Inside
    the baseline, a missing planned cost or currency is a traceability failure,
    never an implicit zero or project-currency assumption. Units Percent
    Complete is derived only when both budgeted and actual units exist.
    """
    rows: list[EarnedValueAssignment] = []
    for item in assignments:
        activity_id = str(getattr(item, "activity_id", ""))
        if activity_id not in baseline_ids:
            continue
        assignment_id = str(getattr(item, "assignment_id", ""))
        planned_cost = getattr(item, "planned_cost", None)
        if planned_cost is None:
            raise P6EarnedValueReadModelError(
                f"EVM_ASSIGNMENT_PLANNED_COST_MISSING:{assignment_id}"
            )
        assignment_currency = getattr(item, "currency", None)
        if assignment_currency is None:
            raise P6EarnedValueReadModelError(
                f"EVM_ASSIGNMENT_CURRENCY_REQUIRED:{assignment_id}"
            )
        if assignment_currency != currency:
            raise P6EarnedValueReadModelError(
                f"EVM_ASSIGNMENT_CURRENCY_MISMATCH:{assignment_id}"
            )
        units = getattr(item, "units", None)
        actual_units = getattr(item, "actual_units", None)
        units_percent: Decimal | None = None
        if units is not None and actual_units is not None:
            if (
                not isinstance(units, Decimal)
                or not units.is_finite()
                or units <= 0
                or not isinstance(actual_units, Decimal)
                or not actual_units.is_finite()
                or actual_units < 0
                or actual_units > units
            ):
                raise P6EarnedValueReadModelError(
                    f"EVM_ASSIGNMENT_UNITS_PERCENT_INVALID:{assignment_id}"
                )
            units_percent = actual_units / units * Decimal("100")
        rows.append(
            EarnedValueAssignment(
                activity_id=activity_id,
                assignment_id=assignment_id,
                planned_cost=planned_cost,
                currency=assignment_currency,
                units_percent_complete=units_percent,
            )
        )
    return tuple(rows)


@dataclass(frozen=True)
class P6EarnedValueReadModelService:
    baseline_activities: BaselineActivitySource
    activities: CurrentActivitySource
    actuals: ActivityActualSource
    expenses: ExpenseSource
    resolver: WorkingTimeResolver | None = None
    wbs_repository: WBSHierarchySource | None = None
    resource_assignments: AssignmentCostSource | None = None
    resolver_provider: Callable[[BackendScope], WorkingTimeResolver] | None = None
    # The Admin, Preferences Earned Value tab, read live so a saved default reaches the
    # next measurement without a restart. None keeps the shipped answers, which are the
    # same three values an unset tab stores.
    defaults_policy: P6EarnedValueDefaultsPolicy | None = None

    def _resolver_for(self, scope: BackendScope) -> WorkingTimeResolver:
        """Resolve the project working calendar at read time.

        A deployment can either bind one resolver or provide a scope-aware
        provider. The provider exists so the HTTP boundary reads the persisted
        project calendar instead of silently using a global default.
        """
        resolver = (
            self.resolver_provider(scope)
            if self.resolver_provider is not None
            else self.resolver
        )
        if not isinstance(resolver, WorkingTimeResolver):
            raise P6EarnedValueReadModelError("EVM_RESOLVER_REQUIRED")
        return resolver

    def _ancestry_map(
        self,
        scope: BackendScope,
        settings: P6EarnedValueSettings,
    ) -> dict[str, tuple[str, ...]]:
        needs_ancestry = bool(
            settings.technique_overrides or settings.wbs_milestones
        )
        if not needs_ancestry:
            return {}
        if self.wbs_repository is None:
            raise P6EarnedValueReadModelError("EVM_WBS_REPOSITORY_REQUIRED")
        try:
            records = self.wbs_repository.list(scope)
        except WBSPersistenceError as exc:
            raise P6EarnedValueReadModelError(str(exc)) from exc
        return _wbs_ancestry_map(records, scope)

    def read(
        self,
        scope: BackendScope,
        baseline_id: str,
        *,
        data_date: date,
        currency: str,
        etc_method: str | None = None,
        performance_factor: Decimal | None = None,
        settings: P6EarnedValueSettings | None = None,
    ) -> P6EarnedValueReadModel:
        scope.validate()
        if not isinstance(data_date, date) or isinstance(data_date, datetime):
            raise P6EarnedValueReadModelError("EVM_DATA_DATE_INVALID")
        if settings is None:
            settings = P6EarnedValueSettings()
        if not isinstance(settings, P6EarnedValueSettings):
            raise P6EarnedValueReadModelError("EVM_SETTINGS_REQUIRED")
        settings.validate()
        # Admin, Preferences, Earned Value tab (ch. 12 printed p. 7 of 49, ch. 14 printed
        # p. 57 of 187). Each section is a default under the answer a lower level gives, so
        # a caller that names a method keeps its answer and only a call that names none
        # takes the tab's - the same order the technique ladder below follows. A caller
        # that names a method but no factor is not handed the tab's PF either: that pairing
        # belongs to the tab, and the core refuses an unpaired one.
        tab = stored_defaults(
            self.defaults_policy, scope.tenant_id, scope.project_id
        )
        if etc_method is None:
            etc_method = ETC_METHOD_BY_TAB_TECHNIQUE[tab.etc_technique]
            if performance_factor is None:
                performance_factor = tab.performance_factor
        baseline = self.baseline_activities.list(scope, baseline_id)
        if not baseline:
            raise P6EarnedValueReadModelError(
                f"EVM_BASELINE_ACTIVITIES_EMPTY:{baseline_id}"
            )
        ancestry_by_wbs = self._ancestry_map(scope, settings)
        assignment_rows: tuple[EarnedValueAssignment, ...] = ()
        if self.resource_assignments is not None:
            assignment_rows = _assignment_rows(
                self.resource_assignments.list(scope),
                frozenset(item.activity_id for item in baseline),
                currency=currency,
            )
        try:
            current_rows = self.activities.list(scope)
            progress, cost_adjustments = _progress_rows(
                baseline,
                current_rows,
                self.actuals.list(scope),
                self.expenses.list(scope),
                currency=currency,
            )
            result = select_earned_value_sources(
                (
                    item.to_value(
                        wbs_ancestry=(
                            ancestry_by_wbs.get(item.wbs_id, ())
                            if item.wbs_id is not None
                            else ()
                        )
                    )
                    for item in baseline
                ),
                progress,
                baseline_id=baseline_id,
                data_date=data_date,
                currency=currency,
                resolver=self._resolver_for(scope),
                etc_method=etc_method,
                performance_factor=performance_factor,
                cost_adjustments=cost_adjustments,
                technique_overrides=settings.technique_overrides,
                wbs_milestones=settings.wbs_milestones,
                pv_buckets=settings.pv_buckets,
                pv_curves=settings.pv_curves,
                assignments=assignment_rows,
                calculation_mode=tab.calculation_mode,
                current_windows=_current_windows(baseline, current_rows, tab),
            )
        except EarnedValueSourceError as exc:
            raise P6EarnedValueReadModelError(str(exc)) from exc
        return P6EarnedValueReadModel(
            scope=scope,
            baseline_id=baseline_id,
            data_date=data_date,
            currency=currency,
            result=result,
        )


__all__ = [
    "P6_EARNED_VALUE_READ_MODEL_VERSION",
    "P6EarnedValueReadModel",
    "P6EarnedValueReadModelError",
    "P6EarnedValueReadModelService",
    "P6EarnedValueSettings",
]
