from __future__ import annotations

"""Capture the current calculated schedule into a new immutable baseline (BAS-003).

A baseline is only meaningful for EVM when its activity rows come from the
authoritative schedule. This module therefore evaluates the newest published
immutable schedule snapshot through the Shared Core (never browser state or a
request body), rolls up the persisted assignment and activity-expense budgets,
and writes baseline metadata plus activity rows in one transaction.

Facts this boundary deliberately does not invent:

* activity dates and durations come from the calculated snapshot facts;
* budgeted cost is the sum of persisted ``planned_cost`` on that activity's
  resource assignments and activity-linked expenses;
* currency is taken from those cost rows. Mixed or missing cost currency is
  rejected instead of being coerced;
* one-day calculated windows (milestones) cannot be measured by the current
  EVM baseline contract, so they are reported as excluded rather than stored
  with a fabricated duration;
* WBS- or project-level expenses cannot be attributed to one activity, so they
  are reported as unattributed instead of being spread arbitrarily.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Mapping, Protocol

from .backend_p0.models import BackendScope
from .p6_baseline_activity_repository import (
    P6BaselineActivity,
    P6BaselineActivityRepository,
)
from .p6_baseline_repository import P6Baseline, P6BaselineRepository
from .p6_earned_value_defaults import (
    P6EarnedValueDefaultsPolicy,
    stored_defaults,
)
from .scheduling.evm_source import (
    EVM_TECHNIQUES,
    EVM_TECHNIQUE_ACTIVITY_PERCENT_COMPLETE,
)

BASELINE_CAPTURE_BASELINE_TYPES = frozenset(
    {"PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"}
)

# The identity BAS-02 gives the project's current state when it is read as a
# row set. It matches CURRENT_ACTIVITY_VALUE_ID in the current-value store so
# both readings of "current" name the same pseudo-baseline.
CURRENT_BASELINE_ROW_ID = "CURRENT"


class P6BaselineCaptureError(ValueError):
    """Raised when the current schedule cannot be captured as a baseline."""


def _identifier(value: object, code: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
    ):
        raise P6BaselineCaptureError(code)
    return value


def _calendar_date(value: object, code: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value[:10])
        except ValueError as exc:
            raise P6BaselineCaptureError(code) from exc
    raise P6BaselineCaptureError(code)


def _non_negative_decimal(value: object, code: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise P6BaselineCaptureError(code)
    try:
        result = Decimal(str(value))
    except (ArithmeticError, TypeError, ValueError) as exc:
        raise P6BaselineCaptureError(code) from exc
    if not result.is_finite() or result < 0:
        raise P6BaselineCaptureError(code)
    return result


@dataclass(frozen=True)
class P6BaselineCapturedActivity:
    """One calculated schedule fact that can become a baseline row."""

    activity_id: str
    planned_start: date
    planned_finish: date
    duration: Decimal


@dataclass(frozen=True)
class P6BaselineScheduleSnapshot:
    """The calculated facts of the newest immutable schedule snapshot."""

    snapshot_id: str
    calculation_run_identity: str
    project_finish: date
    activities: tuple[P6BaselineCapturedActivity, ...]

    def validate(self) -> None:
        _identifier(self.snapshot_id, "BASELINE_CAPTURE_SNAPSHOT_ID_INVALID")
        _identifier(
            self.calculation_run_identity,
            "BASELINE_CAPTURE_CALCULATION_IDENTITY_INVALID",
        )
        if not isinstance(self.activities, tuple) or not self.activities:
            raise P6BaselineCaptureError("BASELINE_CAPTURE_SCHEDULE_EMPTY")
        seen: set[str] = set()
        for row in self.activities:
            if not isinstance(row, P6BaselineCapturedActivity):
                raise P6BaselineCaptureError(
                    "BASELINE_CAPTURE_SCHEDULE_ROW_INVALID"
                )
            _identifier(
                row.activity_id, "BASELINE_CAPTURE_ACTIVITY_ID_INVALID"
            )
            if row.activity_id in seen:
                raise P6BaselineCaptureError(
                    f"BASELINE_CAPTURE_DUPLICATE_ACTIVITY:{row.activity_id}"
                )
            seen.add(row.activity_id)
            if row.planned_finish < row.planned_start:
                raise P6BaselineCaptureError(
                    f"BASELINE_CAPTURE_PLANNED_WINDOW_INVALID:{row.activity_id}"
                )


class BaselineCaptureScheduleSource(Protocol):
    """Reads calculated facts for the newest published schedule snapshot.

    The source is persistence-backed and evaluates the Shared Core schedule;
    it never accepts calculated facts from the caller.
    """

    def latest_schedule(
        self, scope: BackendScope, *, auth_context: object | None = None
    ) -> P6BaselineScheduleSnapshot | None: ...


class PublishedScheduleCaptureSource:
    """Adapter from the published-schedule facts provider to capture facts."""

    def __init__(self, facts_provider: Any) -> None:
        self.facts_provider = facts_provider

    def latest_schedule(
        self, scope: BackendScope, *, auth_context: object | None = None
    ) -> P6BaselineScheduleSnapshot | None:
        snapshot_id = self.facts_provider.latest_snapshot_id(scope)
        if snapshot_id is None:
            return None
        data = self.facts_provider(scope, auth_context)
        if not isinstance(data, Mapping):
            raise P6BaselineCaptureError(
                "BASELINE_CAPTURE_SCHEDULE_FACTS_INVALID"
            )
        raw_activities = data.get("activities")
        if not isinstance(raw_activities, Mapping) or not raw_activities:
            raise P6BaselineCaptureError(
                "BASELINE_CAPTURE_SCHEDULE_ACTIVITIES_MISSING"
            )
        identity = data.get("calculation_run_identity")
        if not isinstance(identity, str) or not identity.strip():
            raise P6BaselineCaptureError(
                "BASELINE_CAPTURE_CALCULATION_IDENTITY_MISSING"
            )
        activities: list[P6BaselineCapturedActivity] = []
        for activity_id in sorted(raw_activities):
            fact = raw_activities[activity_id]
            if not isinstance(fact, Mapping):
                raise P6BaselineCaptureError(
                    f"BASELINE_CAPTURE_SCHEDULE_FACT_INVALID:{activity_id}"
                )
            start = _calendar_date(
                fact.get("start"),
                f"BASELINE_CAPTURE_SCHEDULE_START_INVALID:{activity_id}",
            )
            finish = _calendar_date(
                fact.get("finish"),
                f"BASELINE_CAPTURE_SCHEDULE_FINISH_INVALID:{activity_id}",
            )
            duration = _non_negative_decimal(
                fact.get("duration"),
                f"BASELINE_CAPTURE_SCHEDULE_DURATION_INVALID:{activity_id}",
            )
            activities.append(
                P6BaselineCapturedActivity(
                    activity_id=str(activity_id),
                    planned_start=start,
                    planned_finish=finish,
                    duration=duration,
                )
            )
        project_finish = _calendar_date(
            data.get("project_finish"),
            "BASELINE_CAPTURE_PROJECT_FINISH_INVALID",
        )
        result = P6BaselineScheduleSnapshot(
            snapshot_id=snapshot_id,
            calculation_run_identity=identity,
            project_finish=project_finish,
            activities=tuple(activities),
        )
        result.validate()
        return result


@dataclass(frozen=True)
class P6BaselineCaptureRequest:
    """The user-selected identity of the baseline being captured."""

    baseline_id: str
    name: str
    baseline_type: str = "USER_SELECTED"
    notes: str | None = None
    currency: str | None = None
    # None means nobody answered, which is the case the Admin, Preferences Earned Value
    # tab exists for: the stored technique is stamped (ch. 12 printed p. 7, ch. 14 printed
    # p. 57). Naming one here is the lower-level answer the tab sits under.
    earned_value_technique: str | None = None

    def validate(self) -> None:
        _identifier(self.baseline_id, "BASELINE_CAPTURE_ID_INVALID")
        _identifier(self.name, "BASELINE_CAPTURE_NAME_INVALID")
        if self.baseline_type not in BASELINE_CAPTURE_BASELINE_TYPES:
            raise P6BaselineCaptureError("BASELINE_CAPTURE_TYPE_INVALID")
        if self.notes is not None and not isinstance(self.notes, str):
            raise P6BaselineCaptureError("BASELINE_CAPTURE_NOTES_INVALID")
        if self.currency is not None:
            _identifier(self.currency, "BASELINE_CAPTURE_CURRENCY_INVALID")
        if (
            self.earned_value_technique is not None
            and self.earned_value_technique not in EVM_TECHNIQUES
        ):
            raise P6BaselineCaptureError(
                "BASELINE_CAPTURE_EARNED_VALUE_TECHNIQUE_INVALID"
            )


@dataclass(frozen=True)
class P6BaselineCaptureResult:
    """The immutable baseline, its rows and the provenance of the capture."""

    baseline: P6Baseline
    rows: tuple[P6BaselineActivity, ...]
    schedule: P6BaselineScheduleSnapshot
    currency: str
    excluded_activity_ids: tuple[str, ...]
    unattributed_expense_ids: tuple[str, ...]
    replayed: bool = False

    def budgeted_cost_total(self) -> Decimal:
        return sum(
            (row.budgeted_cost for row in self.rows), Decimal("0")
        )


def _cost_currency(value: object, activity_id: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise P6BaselineCaptureError(
            f"BASELINE_CAPTURE_COST_CURRENCY_INVALID:{activity_id}"
        )
    return value


@dataclass(frozen=True)
class _BudgetRollup:
    budget_by_activity: dict[str, Decimal]
    currencies: tuple[str, ...]
    unattributed_expense_ids: tuple[str, ...]


def _rollup_budget(
    assignments: tuple[Any, ...],
    expenses: tuple[Any, ...],
) -> _BudgetRollup:
    budget: dict[str, Decimal] = {}
    currencies: set[str] = set()
    unattributed: list[str] = []
    for assignment in assignments:
        planned = getattr(assignment, "planned_cost", None)
        if planned is None:
            continue
        activity_id = getattr(assignment, "activity_id", "")
        currency = _cost_currency(
            getattr(assignment, "currency", None), str(activity_id)
        )
        if currency is not None:
            currencies.add(currency)
        budget[str(activity_id)] = budget.get(
            str(activity_id), Decimal("0")
        ) + planned
    for expense in expenses:
        planned = getattr(expense, "planned_cost", None)
        if planned is None:
            continue
        activity_id = getattr(expense, "activity_id", None)
        if activity_id is None:
            expense_id = str(getattr(expense, "expense_id", ""))
            if expense_id:
                unattributed.append(expense_id)
            continue
        currency = _cost_currency(
            getattr(expense, "currency", None), str(activity_id)
        )
        if currency is not None:
            currencies.add(currency)
        budget[str(activity_id)] = budget.get(
            str(activity_id), Decimal("0")
        ) + planned
    return _BudgetRollup(
        budget_by_activity=budget,
        currencies=tuple(sorted(currencies)),
        unattributed_expense_ids=tuple(sorted(unattributed)),
    )


@dataclass(frozen=True)
class P6BaselineCaptureService:
    """Capture the newest calculated schedule as one immutable baseline."""

    baseline_repository: P6BaselineRepository
    baseline_activity_repository: P6BaselineActivityRepository
    activity_repository: Any
    assignment_repository: Any
    expense_repository: Any
    schedule_source: BaselineCaptureScheduleSource
    transaction_manager: object
    clock: Callable[[], str] | None = None
    # The Admin, Preferences Earned Value tab, read live over the same preferences row the
    # Administration window writes. None keeps the technique CUBI stamped before the tab
    # existed, which is also what an unset tab stores.
    defaults_policy: P6EarnedValueDefaultsPolicy | None = None

    def _now(self) -> str:
        if self.clock is not None:
            return self.clock()
        return datetime.now().astimezone().isoformat()

    def _tab_technique(self, scope: BackendScope) -> str:
        """The technique the captured rows earn when the caller named none.

        Ch. 14 printed p. 57: "The Earned Value tab enables you to specify default settings
        for calculating earned value." The tab offers five answers and CUBI's core knows a
        sixth (the resource-curve earning, reachable only from a WBS setting or an explicit
        caller), so the stored value is checked against the core's vocabulary before it is
        stamped; one the core cannot measure falls back to Activity Percent Complete, the
        value the shipped capture used.
        """

        stored = stored_defaults(
            self.defaults_policy, scope.tenant_id, scope.project_id
        )
        if stored.performance_technique in EVM_TECHNIQUES:
            return stored.performance_technique
        return EVM_TECHNIQUE_ACTIVITY_PERCENT_COMPLETE

    def _resolve_currency(
        self, requested: str | None, detected: tuple[str, ...]
    ) -> str:
        if requested is not None:
            if detected and detected != (requested,):
                raise P6BaselineCaptureError(
                    "BASELINE_CAPTURE_CURRENCY_MISMATCH:"
                    + ",".join(detected)
                )
            return requested
        if len(detected) == 1:
            return detected[0]
        if not detected:
            raise P6BaselineCaptureError(
                "BASELINE_CAPTURE_CURRENCY_REQUIRED"
            )
        raise P6BaselineCaptureError(
            "BASELINE_CAPTURE_CURRENCY_AMBIGUOUS:" + ",".join(detected)
        )

    def _assemble_rows(
        self,
        scope: BackendScope,
        schedule: P6BaselineScheduleSnapshot,
        *,
        baseline_id: str,
        requested_currency: str | None,
        earned_value_technique: str,
    ) -> tuple[
        tuple[P6BaselineActivity, ...], str, tuple[str, ...], "_BudgetRollup"
    ]:
        """Build the baseline rows the project's current state yields.

        Read-only: nothing is stored here. ``capture`` calls this inside its
        write transaction and stores the result; the baseline-update current
        source calls it to compare a stored baseline against the same facts, so
        both paths read one assembly instead of agreeing on two.
        """

        masters = {
            activity.activity_id: activity
            for activity in self.activity_repository.list(scope)
        }
        rollup = _rollup_budget(
            tuple(self.assignment_repository.list(scope)),
            tuple(self.expense_repository.list(scope)),
        )
        currency = self._resolve_currency(requested_currency, rollup.currencies)
        rows: list[P6BaselineActivity] = []
        excluded: list[str] = []
        for fact in schedule.activities:
            master = masters.get(fact.activity_id)
            if master is None:
                raise P6BaselineCaptureError(
                    "BASELINE_CAPTURE_ACTIVITY_NOT_FOUND:" + fact.activity_id
                )
            if fact.planned_finish <= fact.planned_start:
                # A one-day calculated window is a milestone for the EVM
                # baseline contract; report it instead of storing a zero
                # planned duration. Completed multi-day work still has a
                # positive planned window and is captured normally.
                excluded.append(fact.activity_id)
                continue
            row = P6BaselineActivity(
                scope=scope,
                baseline_id=baseline_id,
                activity_id=fact.activity_id,
                planned_start=fact.planned_start,
                planned_finish=fact.planned_finish,
                budgeted_cost=rollup.budget_by_activity.get(
                    fact.activity_id, Decimal("0")
                ),
                currency=currency,
                wbs_id=master.wbs_id,
                earned_value_technique=earned_value_technique,
            )
            row.validate()
            rows.append(row)
        if not rows:
            raise P6BaselineCaptureError(
                "BASELINE_CAPTURE_NO_MEASURABLE_ACTIVITIES"
            )
        return (
            tuple(sorted(rows, key=lambda item: item.activity_id)),
            currency,
            tuple(excluded),
            rollup,
        )

    def current_baseline_rows(
        self,
        scope: BackendScope,
        *,
        baseline_id: str,
        auth_context: object | None = None,
    ) -> tuple[P6BaselineActivity, ...]:
        """The current persisted project state expressed as baseline rows.

        This is what Help means by "new project information" in the Run
        Baseline Update privilege (G57535-02 p.490): the same durable facts a
        capture would store - the newest published schedule window, the stored
        WBS placement and the activity-linked budget rollup - read without
        writing anything. A project with no published snapshot, no measurable
        activity or no determinable currency yields no rows, which the update
        and conversion services already report as
        BASELINE_UPDATE_CURRENT_EMPTY / BASELINE_CONVERSION_SOURCE_EMPTY.
        """

        schedule = self.schedule_source.latest_schedule(
            scope, auth_context=auth_context
        )
        if schedule is None:
            return ()
        schedule.validate()
        try:
            rows, _currency, _excluded, _rollup = self._assemble_rows(
                scope,
                schedule,
                baseline_id=baseline_id,
                requested_currency=None,
                earned_value_technique=self._tab_technique(scope),
            )
        except P6BaselineCaptureError as exc:
            if not str(exc).startswith("BASELINE_CAPTURE_CURRENCY_"):
                return ()
            # The cost rollup may carry no currency at all (a project with
            # dates but no priced assignments) or several of them. Help's Update
            # Baselines copies the schedule window, not a re-pricing, so the
            # currency the project's own stored baselines already carry is the
            # one honest value; without it there is no current state to copy.
            stored = self._stored_currency(scope)
            if stored is None:
                return ()
            try:
                rows, _currency, _excluded, _rollup = self._assemble_rows(
                    scope,
                    schedule,
                    baseline_id=baseline_id,
                    requested_currency=stored,
                    earned_value_technique=self._tab_technique(scope),
                )
            except P6BaselineCaptureError:
                return ()
        return rows

    def _stored_currency(self, scope: BackendScope) -> str | None:
        """The currency the project's own stored baselines already carry."""

        for baseline in self.baseline_repository.list(scope):
            for row in self.baseline_activity_repository.list(
                scope, baseline.baseline_id
            ):
                if row.currency:
                    return row.currency
        return None

    def capture(
        self,
        scope: BackendScope,
        request: P6BaselineCaptureRequest,
        *,
        auth_context: object | None = None,
    ) -> P6BaselineCaptureResult:
        scope.validate()
        request.validate()
        # The schedule facts come from read-only evaluation of an immutable
        # snapshot. Evaluating it outside the write transaction matters because
        # calendar/snapshot adapters may commit their own schema setup; the
        # atomic write below must still cover every metadata and row insert.
        schedule = self.schedule_source.latest_schedule(
            scope, auth_context=auth_context
        )
        if schedule is None:
            raise P6BaselineCaptureError(
                "BASELINE_CAPTURE_SCHEDULE_SNAPSHOT_MISSING"
            )
        schedule.validate()
        technique = request.earned_value_technique
        if technique is None:
            # Read outside the transaction: it is a preferences read, not one of the rows
            # the capture has to write atomically.
            technique = self._tab_technique(scope)
        with self.transaction_manager.transaction():
            stored_rows, currency, excluded, rollup = self._assemble_rows(
                scope,
                schedule,
                baseline_id=request.baseline_id,
                requested_currency=request.currency,
                earned_value_technique=technique,
            )

            metadata = P6Baseline(
                scope=scope,
                baseline_id=request.baseline_id,
                name=request.name,
                baseline_type=request.baseline_type,
                source_revision=scope.project_revision,
                created_at=self._now(),
                notes=request.notes,
            )
            metadata.validate()

            existing = self.baseline_repository.get(
                scope, request.baseline_id
            )
            if existing is not None:
                same_metadata = (
                    existing.name == metadata.name
                    and existing.baseline_type == metadata.baseline_type
                    and existing.source_revision == metadata.source_revision
                    and existing.notes == metadata.notes
                )
                existing_rows = self.baseline_activity_repository.list(
                    scope, request.baseline_id
                )
                if not same_metadata or existing_rows != stored_rows:
                    raise P6BaselineCaptureError(
                        "BASELINE_CAPTURE_TARGET_EXISTS"
                    )
                return P6BaselineCaptureResult(
                    baseline=existing,
                    rows=existing_rows,
                    schedule=schedule,
                    currency=currency,
                    excluded_activity_ids=tuple(excluded),
                    unattributed_expense_ids=rollup.unattributed_expense_ids,
                    replayed=True,
                )

            self.baseline_repository.upsert(metadata)
            stored = self.baseline_activity_repository.save_many(stored_rows)
            if stored != stored_rows:
                raise P6BaselineCaptureError(
                    "BASELINE_CAPTURE_WRITE_MISMATCH"
                )
            return P6BaselineCaptureResult(
                baseline=metadata,
                rows=stored,
                schedule=schedule,
                currency=currency,
                excluded_activity_ids=tuple(excluded),
                unattributed_expense_ids=rollup.unattributed_expense_ids,
            )


class CapturedStateBaselineCurrentSource:
    """The capture service as BAS-02's authoritative current-value source.

    ``BaselineCurrentActivitySource`` demands persistence-backed current values
    that no request body can supply. In the deployed composition the durable
    current state *is* what a capture would store: the newest published schedule
    window, the stored WBS placement and the activity-linked budget rollup.
    Wiring the capture service here keeps one authority for that reading, so
    Update Baselines and Convert compare against the same facts the Add button
    would store.
    """

    def __init__(self, capture_service: P6BaselineCaptureService) -> None:
        self.capture_service = capture_service

    def list_as_baseline(
        self,
        scope: BackendScope,
        *,
        baseline_id: str = CURRENT_BASELINE_ROW_ID,
    ) -> tuple[P6BaselineActivity, ...]:
        return self.capture_service.current_baseline_rows(
            scope, baseline_id=baseline_id
        )


__all__ = [
    "BASELINE_CAPTURE_BASELINE_TYPES",
    "CURRENT_BASELINE_ROW_ID",
    "BaselineCaptureScheduleSource",
    "CapturedStateBaselineCurrentSource",
    "P6BaselineCaptureError",
    "P6BaselineCaptureRequest",
    "P6BaselineCaptureResult",
    "P6BaselineCaptureService",
    "P6BaselineCapturedActivity",
    "P6BaselineScheduleSnapshot",
    "PublishedScheduleCaptureSource",
]
