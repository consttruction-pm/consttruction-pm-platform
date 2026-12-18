"""Apply Actuals (PRO-002): the rules behind Tools > Apply Actuals.

Help G57535-02 gives this tool four sentences that decide everything here.

* "Choose Tools, Apply Actuals. The Project(s) To Be Updated section lists all the
  projects you can update, along with the current data date and the project planned
  start for each project." (Ch.6 *Apply actuals*, printed "Page 16 of 61") — so the
  surface is a table of projects, not a form about one activity, and the two columns
  it names come from the schedule settings the project already has.
* "Specify whether to use the same data date for all projects or whether each project
  uses its own data date." / "In the New Data Date field, click … and select the new
  data date or click the arrows to select a new data date based on timesheet end
  dates." (same page) — the date is chosen per project or shared, and the picker
  steps over period ends rather than arbitrary days.
* "Specify whether to recalculate the remaining duration based on the activity duration
  type or to always recalculate. If you choose to always recalculate, all activities are
  treated as Fixed Units and Fixed Units/Time." (printed "Page 17 of 61", and the same
  rule restated for the job service at printed "Page 14 of 31") — one switch selects
  between duration-type arithmetic and units arithmetic for everything.
* "Apply: Applies actuals to the open projects and updates the current data date."
  (Ch.14 *Apply Actuals dialog box*, printed "Page 12 of 187") — applying is a write
  with two effects: the activity rows and the data date.

What CUBI already stores makes all of that computable without inventing data: the
period actuals of :mod:`construction_pm.p6_activity_period_actual_repository` (the
Store Period Performance rows), the dated financial periods of
:mod:`construction_pm.p6_financial_period_repository`, the resource assignments'
planned/actual/remaining units and Units/Time, and the activity master's
``actual_start``/``actual_finish``/``remaining_duration``/``duration_type``. This module
turns those into a plan, and the plan into the exact activity rows to save.

Deviations from the reference product, stated rather than hidden:

* CUBI has no timesheets, so the data-date arrows step over *financial period ends*
  (``period_candidates``). The Help wording ties the arrows to "timesheet end dates";
  the period end is the nearest stored anchor and the difference is reported by the
  catalogue, not papered over.
* "Auto Compute Actuals" is an Enterprise resource flag (printed "Page 16 of 61" tips
  and the field registry entry ``activity.auto_compute_actuals``). Enterprise roles are
  out of scope for this line, so the units ratio is used only when the assignment rows
  actually carry planned units; a resource-level switch is neither read nor faked.
* Percent complete is *not* recomputed here. The activity's own
  ``percent_complete_type`` decides whether a units ratio is even comparable to it, and
  silently rewriting a user-entered percentage is worse than leaving it and saying so
  (``PERCENT_COMPLETE_LEFT_AS_ENTERED``).
* The project option "Recalculate Actual Units and Cost when Duration % Complete
  Changes" (printed "Page 13 of 61") has no CUBI field: ``ScheduleOptions`` carries
  ``data_date``, ``recalculate_resource_costs`` and ``use_expected_finish_dates``, not
  that flag. The run records that the option was not consulted.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable, Protocol

from .activity_master_repository import ActivityMaster
from .backend_p0.models import MAX_SAFE_REVISION, BackendScope
from .p6_activity_period_actual_repository import P6ActivityPeriodActual
from .p6_financial_period_repository import P6FinancialPeriod
from .scheduling.activity import (
    ActivityDurationType,
    ActivityStatus,
    PercentCompleteType,
)

P6_APPLY_ACTUALS_CONTRACT = "p6-apply-actuals.v1"

# The dialog's one switch, named after the two Help sentences.
RECALCULATE_BY_DURATION_TYPE = "by_duration_type"
RECALCULATE_ALWAYS = "always"
RECALCULATE_MODES: tuple[str, ...] = (RECALCULATE_BY_DURATION_TYPE, RECALCULATE_ALWAYS)

# The dialog's other switch: each project's own new date, or one date for all.
DATA_DATE_PER_PROJECT = "per_project"
DATA_DATE_SHARED = "shared"
DATA_DATE_MODES: tuple[str, ...] = (DATA_DATE_PER_PROJECT, DATA_DATE_SHARED)

# Duration types whose remaining duration follows elapsed working days (the two
# "Fixed Duration…" members of ActivityDurationType), and those whose remaining
# duration follows remaining units over a rate (the two "Fixed Units…" members).
DURATION_DRIVEN_TYPES = frozenset(
    {
        ActivityDurationType.FIXED_DURATION_UNITS,
        ActivityDurationType.FIXED_DURATION_UNITS_TIME,
    }
)
UNITS_DRIVEN_TYPES = frozenset(
    {
        ActivityDurationType.FIXED_UNITS,
        ActivityDurationType.FIXED_UNITS_TIME,
    }
)

BASIS_ASSIGNMENT_UNITS = "BASIS_ASSIGNMENT_UNITS"
BASIS_PERCENT_COMPLETE = "BASIS_PERCENT_COMPLETE"
BASIS_ELAPSED_WORKING_DAYS = "BASIS_ELAPSED_WORKING_DAYS"
BASIS_NO_PROGRESS = "BASIS_NO_PROGRESS"
PROGRESS_BASES: tuple[str, ...] = (
    BASIS_ASSIGNMENT_UNITS,
    BASIS_PERCENT_COMPLETE,
    BASIS_ELAPSED_WORKING_DAYS,
    BASIS_NO_PROGRESS,
)

FORMULA_DURATION_ELAPSED = "remaining_is_duration_minus_actual_duration"
FORMULA_UNITS_OVER_RATE = "remaining_is_remaining_units_over_units_per_time"
FORMULA_RATIO_OF_DURATION = "remaining_is_duration_times_unfinished_ratio"
FORMULAS: tuple[str, ...] = (
    FORMULA_DURATION_ELAPSED,
    FORMULA_UNITS_OVER_RATE,
    FORMULA_RATIO_OF_DURATION,
)

LIMITATION_PROGRESS_BASIS_MISSING = "APPLY_ACTUALS_PROGRESS_BASIS_MISSING"
LIMITATION_UNITS_RATE_MISSING = "APPLY_ACTUALS_UNITS_PER_TIME_MISSING"
LIMITATION_CALENDAR_UNBOUND = "APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND"
LIMITATION_PERCENT_COMPLETE_LEFT = "PERCENT_COMPLETE_LEFT_AS_ENTERED"
LIMITATION_RECALCULATE_OPTION_ABSENT = (
    "PROJECT_OPTION_RECALCULATE_ACTUAL_UNITS_AND_COST_ABSENT"
)
LIMITATION_TIMESHEETS_ABSENT = "APPLY_ACTUALS_TIMESHEET_ANCHORS_ARE_PERIOD_ENDS"
LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN = (
    "APPLY_ACTUALS_ASSIGNMENT_BUCKETS_NOT_REWRITTEN"
)
LIMITATIONS: tuple[str, ...] = (
    LIMITATION_PROGRESS_BASIS_MISSING,
    LIMITATION_UNITS_RATE_MISSING,
    LIMITATION_CALENDAR_UNBOUND,
    LIMITATION_PERCENT_COMPLETE_LEFT,
    LIMITATION_RECALCULATE_OPTION_ABSENT,
    LIMITATION_TIMESHEETS_ABSENT,
    LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN,
)

HELP_CITATIONS: dict[str, str] = {
    "procedure": (
        "G57535-02 Ch.6 'Apply actuals' steps 1-5, printed 'Page 16 of 61' and "
        "'Page 17 of 61'"
    ),
    "dialog": "G57535-02 Ch.14 'Apply Actuals dialog box', printed 'Page 12 of 187'",
    "auto_compute": (
        "G57535-02 Ch.4 'Specify how resources report hours', printed 'Page 16 of 61'"
    ),
    "privilege": (
        "Admin > Project 'Apply Actuals option … enable users to apply actuals to "
        "activities in a project', committed inside G57535-02 Ch.12 at p.489"
    ),
    "data_date": (
        "G57535-02 job-service/dialog notes: 'Apply actuals: Each open project's data date "
        "is used. The Apply Actuals dialog box includes a … project's data date from this "
        "dialog box before applying actuals', printed 'Page 7 of 18'"
    ),
    "job_service": (
        "G57535-02 Ch.11 job services: 'For Apply Actuals jobs, the activity remaining "
        "duration is calculated based on the setting in the Apply Actuals dialog box', "
        "printed 'Page 14 of 31'"
    ),
}


class ApplyActualsError(ValueError):
    """Raised when an apply-actuals request cannot be answered honestly."""

    def __init__(self, code: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = dict(detail or {})


def _date_of(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise ApplyActualsError("APPLY_ACTUALS_DATE_REQUIRED", {"value": repr(value)})


def _iso(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def _clamp_ratio(value: Decimal) -> Decimal:
    if value < 0:
        return Decimal("0")
    if value > 1:
        return Decimal("1")
    return value


def _trimmed(value: Decimal | None) -> str | None:
    if value is None:
        return None
    normalised = value.normalize()
    if normalised == normalised.to_integral_value():
        normalised = normalised.quantize(Decimal("1"))
    return str(normalised)


class WorkingDayResolver(Protocol):
    """The calendar arithmetic the duration rules need.

    ``scheduling.calendar`` resolvers already provide this shape; a composition without
    a bound calendar passes ``None`` instead and every affected row carries
    ``APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND``.
    """

    def working_days_between(self, start: object, finish: object) -> int: ...


class CalendarDayCounter:
    """Adapter turning a resolver (or a bare day count) into a working-day counter."""

    def __init__(self, resolver: WorkingDayResolver | None = None) -> None:
        self._resolver = resolver

    @property
    def is_calendar_bound(self) -> bool:
        return self._resolver is not None

    def count(self, start: date | datetime, finish: date | datetime) -> int:
        """Working days from ``start`` to ``finish`` inclusive; 0 when ``start`` is later.

        The engine counts the same way (``scheduling/evm_source.py`` adds one to a
        ``working_days_between`` result to include the measuring day itself).
        """

        if self._resolver is None:
            delta = (_date_of(finish) - _date_of(start)).days
            return max(0, delta + 1)
        return max(0, int(self._resolver.working_days_between(start, finish)) + 1)


@dataclass(frozen=True)
class ActivityActualInputs:
    """Everything one activity contributes to the calculation, read from stores."""

    activity: ActivityMaster
    period_actuals: tuple[P6ActivityPeriodActual, ...] = ()
    """The window's own rows: what this run applies and what the receipt counts."""

    prior_units: Decimal = Decimal("0")
    """Work already applied by an earlier run, kept out of ``period_actuals``.

    Progress accumulates: a second Apply against a later window does not un-count the
    periods the first one applied. Only the window's rows are recorded as applied now.
    """

    planned_units: Decimal | None = None
    stored_actual_units: Decimal | None = None
    assignment_remaining_units: Decimal | None = None
    units_per_time: Decimal | None = None
    currency: str | None = None

    @property
    def window_units(self) -> Decimal:
        return sum(
            (
                (_decimal(row.actual_units) or Decimal("0"))
                for row in self.period_actuals
            ),
            Decimal("0"),
        )

    @property
    def window_cost(self) -> Decimal:
        return sum(
            ((_decimal(row.actual_cost) or Decimal("0")) for row in self.period_actuals),
            Decimal("0"),
        )

    @property
    def window_period_ids(self) -> tuple[str, ...]:
        return tuple(sorted({row.period_id for row in self.period_actuals}))


@dataclass(frozen=True)
class RemainingDurationResult:
    """The arithmetic answer for one activity, with the reason it is the answer."""

    remaining_duration: int
    formula: str
    progress_basis: str
    progress_ratio: Decimal | None
    actual_duration_days: int
    remaining_units: Decimal | None
    units_per_time: Decimal | None
    limitations: tuple[str, ...]

    def to_payload(self) -> dict[str, Any]:
        return {
            "remaining_duration": self.remaining_duration,
            "formula": self.formula,
            "progress_basis": self.progress_basis,
            "progress_ratio": _trimmed(self.progress_ratio),
            "actual_duration_days": self.actual_duration_days,
            "remaining_units": _trimmed(self.remaining_units),
            "units_per_time": _trimmed(self.units_per_time),
            "limitations": list(self.limitations),
        }


def _progress(
    *,
    inputs: ActivityActualInputs,
    total_actual_units: Decimal,
    duration_value: Decimal,
    actual_start: date | datetime | None,
    measured_on: date,
    day_counter: CalendarDayCounter,
) -> tuple[Decimal | None, int, str, list[str]]:
    """The unfinished ratio, the actual duration, which basis produced it, caveats."""

    limitations: list[str] = []
    actual_duration_days = 0
    counted_from: date | datetime | None = None
    if actual_start is not None:
        counted_from = actual_start
    elif total_actual_units > 0:
        # Work was recorded with no actual start: the run is about to set one to the
        # first period in the window, so the elapsed count starts at the same date and
        # the ratio cannot silently claim zero progress on a started activity.
        anchors = [_period_start(row) for row in inputs.period_actuals]
        first_period = min(
            (anchor for anchor in anchors if anchor is not None), default=None
        )
        if first_period is not None:
            counted_from = first_period

    if counted_from is not None:
        elapsed = day_counter.count(counted_from, measured_on)
        suspended = _suspended_nonwork_days(
            suspend_date=inputs.activity.suspend_date,
            resume_date=inputs.activity.resume_date,
            counted_from=counted_from,
            measured_on=measured_on,
            day_counter=day_counter,
        )
        actual_duration_days = max(0, elapsed - suspended)

    planned = _decimal(inputs.planned_units)
    if planned is not None and planned > 0:
        ratio = _clamp_ratio(total_actual_units / planned)
        return ratio, actual_duration_days, BASIS_ASSIGNMENT_UNITS, limitations

    percent = inputs.activity.percent_complete
    if percent is not None and inputs.activity.percent_complete_type in {
        PercentCompleteType.PHYSICAL,
        PercentCompleteType.UNITS,
        PercentCompleteType.SCOPE,
    }:
        ratio = _clamp_ratio(Decimal(str(percent)) / Decimal("100"))
        return ratio, actual_duration_days, BASIS_PERCENT_COMPLETE, limitations

    if (
        actual_start is not None
        and duration_value > 0
        and (day_counter.is_calendar_bound or actual_duration_days)
    ):
        ratio = _clamp_ratio(Decimal(actual_duration_days) / duration_value)
        return ratio, actual_duration_days, BASIS_ELAPSED_WORKING_DAYS, limitations

    limitations.append(LIMITATION_PROGRESS_BASIS_MISSING)
    return None, actual_duration_days, BASIS_NO_PROGRESS, limitations


def _suspended_nonwork_days(
    *,
    suspend_date: date | datetime | None,
    resume_date: date | datetime | None,
    counted_from: date | datetime,
    measured_on: date,
    day_counter: CalendarDayCounter,
) -> int:
    """Working days an activity lost to its suspension, inside the elapsed window.

    Help (G57535-02), Ch. 6 *Suspend or resume an activity's progress*, printed page 16
    of 61 (PDF page 278): "When you enter a suspend or resume date, the activity is
    suspended or resumed at the beginning of the specified day", and "The amount of time
    an activity's progress is suspended is considered nonworktime based on activity and
    resource calendar definitions." Both halves fix the interval: the suspend day is
    already nonwork and the resume day is work again, so the excluded span is
    ``[suspend, resume)``. With no resume date the suspension is still running and
    reaches the data date; a suspension dated after the data date has consumed no
    elapsed time yet and excludes nothing, which is why the result is clamped per side
    rather than counted whole.
    """

    if suspend_date is None:
        return 0
    first = max(_date_of(suspend_date), _date_of(counted_from))
    last = (
        measured_on
        if resume_date is None
        else min(measured_on, _date_of(resume_date) - timedelta(days=1))
    )
    if first > last:
        return 0
    return max(0, day_counter.count(first, last))


def _period_start(row: P6ActivityPeriodActual) -> date | None:
    """A period id of this family is ISO date text; anything else yields ``None``.

    The store keeps ``period_id`` as an opaque string, so the date anchor is read only
    when the id *is* a date, and a non-date id simply does not contribute one.
    """

    try:
        return date.fromisoformat(row.period_id)
    except (TypeError, ValueError):
        return None


def remaining_duration_after_actuals(
    *,
    inputs: ActivityActualInputs,
    mode: str,
    measured_on: date,
    day_counter: CalendarDayCounter | None = None,
) -> RemainingDurationResult:
    """Remaining duration for one activity once its period actuals are applied.

    ``mode`` is the dialog's switch. ``always`` makes every activity units-driven, which
    is Help's sentence ("all activities are treated as Fixed Units and Fixed Units/Time")
    turned into code. ``by_duration_type`` trusts the activity's own type.
    """

    if mode not in RECALCULATE_MODES:
        raise ApplyActualsError("APPLY_ACTUALS_MODE_INVALID", {"mode": mode})
    activity = inputs.activity
    activity.validate()
    counter = day_counter or CalendarDayCounter()
    limitations: list[str] = []
    if not counter.is_calendar_bound:
        limitations.append(LIMITATION_CALENDAR_UNBOUND)

    duration_value = _decimal(activity.duration_value) or Decimal("0")
    stored_actual_units = _decimal(inputs.stored_actual_units) or Decimal("0")
    total_actual_units = (
        stored_actual_units
        + inputs.window_units
        + (_decimal(inputs.prior_units) or Decimal("0"))
    )
    actual_start = activity.actual_start

    ratio, actual_duration_days, basis, progress_limits = _progress(
        inputs=inputs,
        total_actual_units=total_actual_units,
        duration_value=duration_value,
        actual_start=actual_start,
        measured_on=measured_on,
        day_counter=counter,
    )
    limitations.extend(progress_limits)

    units_driven = (
        mode == RECALCULATE_ALWAYS
        or activity.duration_type in UNITS_DRIVEN_TYPES
    )
    planned = _decimal(inputs.planned_units)
    remaining_units: Decimal | None = None
    if inputs.assignment_remaining_units is not None:
        remaining_units = _decimal(inputs.assignment_remaining_units)
    elif planned is not None and planned > 0:
        remaining_units = planned - total_actual_units
        if remaining_units < 0:
            remaining_units = Decimal("0")
    rate = _decimal(inputs.units_per_time)
    if rate is not None and rate <= 0:
        rate = None

    if units_driven:
        if remaining_units is not None and rate is not None:
            if remaining_units == 0:
                return RemainingDurationResult(
                    remaining_duration=0,
                    formula=FORMULA_UNITS_OVER_RATE,
                    progress_basis=basis,
                    progress_ratio=ratio,
                    actual_duration_days=actual_duration_days,
                    remaining_units=remaining_units,
                    units_per_time=rate,
                    limitations=tuple(dict.fromkeys(limitations)),
                )
            remaining = int(math.ceil(float(remaining_units / rate)))
            return RemainingDurationResult(
                remaining_duration=max(0, remaining),
                formula=FORMULA_UNITS_OVER_RATE,
                progress_basis=basis,
                progress_ratio=ratio,
                actual_duration_days=actual_duration_days,
                remaining_units=remaining_units,
                units_per_time=rate,
                limitations=tuple(dict.fromkeys(limitations)),
            )
        limitations.append(LIMITATION_UNITS_RATE_MISSING)
        if remaining_units is not None and ratio is not None and duration_value > 0:
            # No rate to divide by: the ratio is still the honest statement of what is
            # left, so remaining duration keeps the same proportion of the duration.
            remaining = int(math.ceil(float(duration_value * (Decimal("1") - ratio))))
            return RemainingDurationResult(
                remaining_duration=max(0, remaining),
                formula=FORMULA_RATIO_OF_DURATION,
                progress_basis=basis,
                progress_ratio=ratio,
                actual_duration_days=actual_duration_days,
                remaining_units=remaining_units,
                units_per_time=None,
                limitations=tuple(dict.fromkeys(limitations)),
            )
        # Nothing units-driven can be computed: the activity keeps its stored remaining
        # duration, and the payload says why rather than pretending a recalculation.
        stored = activity.remaining_duration
        if stored is None:
            stored = int(duration_value)
        return RemainingDurationResult(
            remaining_duration=max(0, stored),
            formula=FORMULA_RATIO_OF_DURATION,
            progress_basis=basis,
            progress_ratio=ratio,
            actual_duration_days=actual_duration_days,
            remaining_units=remaining_units,
            units_per_time=None,
            limitations=tuple(dict.fromkeys(limitations)),
        )

    # Duration-driven branch: remaining = duration - actual duration.
    if duration_value <= 0:
        return RemainingDurationResult(
            remaining_duration=0,
            formula=FORMULA_DURATION_ELAPSED,
            progress_basis=basis,
            progress_ratio=ratio,
            actual_duration_days=actual_duration_days,
            remaining_units=remaining_units,
            units_per_time=rate,
            limitations=tuple(dict.fromkeys(limitations)),
        )
    remaining = duration_value - Decimal(actual_duration_days)
    if remaining < 0:
        remaining = Decimal("0")
    return RemainingDurationResult(
        remaining_duration=int(math.ceil(float(remaining))),
        formula=FORMULA_DURATION_ELAPSED,
        progress_basis=basis,
        progress_ratio=ratio,
        actual_duration_days=actual_duration_days,
        remaining_units=remaining_units,
        units_per_time=rate,
        limitations=tuple(dict.fromkeys(limitations)),
    )


@dataclass(frozen=True)
class ActivityTarget:
    """The activity row the run would store, and the row it replaces."""

    activity_id: str
    name: str
    duration_type: str
    before: dict[str, Any]
    after: dict[str, Any]
    window_period_ids: tuple[str, ...]
    window_actual_units: Decimal
    window_actual_cost: Decimal
    result: RemainingDurationResult
    changed: bool
    finished: bool
    started: bool
    # Last and defaulted: a dataclass field with a default may not precede one without.
    prior_actual_units: Decimal = Decimal("0")

    def to_payload(self) -> dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "name": self.name,
            "duration_type": self.duration_type,
            "window_period_ids": list(self.window_period_ids),
            "window_actual_units": _trimmed(self.window_actual_units),
            "prior_actual_units": _trimmed(self.prior_actual_units),
            "window_actual_cost": _trimmed(self.window_actual_cost),
            "before": dict(self.before),
            "after": dict(self.after),
            "changed": self.changed,
            "started": self.started,
            "finished": self.finished,
            **self.result.to_payload(),
        }


def _snapshot(activity: ActivityMaster) -> dict[str, Any]:
    return {
        "actual_start": _iso(activity.actual_start),
        "actual_finish": _iso(activity.actual_finish),
        "remaining_duration": activity.remaining_duration,
        "remaining_start": _iso(activity.remaining_start),
        # Percent complete travels as text, the same rule the duration_value line below uses.
        # The dialog parses it with numericText and refuses a JSON number rather than
        # stringifying one quietly (apps/web/src/apply-actuals-api.ts:382-388), so a raw
        # float here made every plan for a project that has progress unrenderable - witness
        # run 50240939429. _decimal also drops a non-finite value to null instead of writing
        # NaN, which is not valid JSON either.
        "percent_complete": _trimmed(_decimal(activity.percent_complete)),
        "percent_complete_type": activity.percent_complete_type.value,
        "status": activity.status.value,
        "status_code": activity.status_code.value,
        "duration_type": activity.duration_type.value,
        "duration_value": _trimmed(_decimal(activity.duration_value)),
    }


def target_for_activity(
    *,
    inputs: ActivityActualInputs,
    mode: str,
    new_data_date: date,
    day_counter: CalendarDayCounter | None = None,
    project_start: date | datetime | None = None,
) -> ActivityTarget:
    """One row of the plan: what applying the window does to this activity."""

    activity = inputs.activity
    result = remaining_duration_after_actuals(
        inputs=inputs,
        mode=mode,
        measured_on=new_data_date,
        day_counter=day_counter,
    )
    limitations = list(result.limitations)
    limitations.append(LIMITATION_PERCENT_COMPLETE_LEFT)
    limitations.append(LIMITATION_RECALCULATE_OPTION_ABSENT)

    had_work = bool(inputs.period_actuals)
    started = False
    actual_start = activity.actual_start
    if actual_start is None and had_work:
        anchors = [
            anchor
            for anchor in (_period_start(row) for row in inputs.period_actuals)
            if anchor is not None
        ]
        if anchors:
            candidate = min(anchors)
            if project_start is not None and candidate < _date_of(project_start):
                candidate = _date_of(project_start)
            actual_start = candidate
            started = True

    finished = False
    actual_finish = activity.actual_finish
    if actual_finish is None and had_work and result.remaining_duration == 0:
        actual_finish = new_data_date
        finished = True

    remaining_start = activity.remaining_start
    if result.remaining_duration > 0 and actual_start is not None:
        # The activity still has work; its remaining start is the day after the data
        # date the run moves to, which is what the reschedule will honour.
        remaining_start = _date_of(new_data_date) + timedelta(days=1)

    status = activity.status
    if finished:
        status = ActivityStatus.COMPLETED
    elif started or (had_work and result.remaining_duration > 0):
        status = ActivityStatus.IN_PROGRESS

    after = {
        "actual_start": _iso(actual_start),
        "actual_finish": _iso(actual_finish),
        "remaining_duration": result.remaining_duration,
        "remaining_start": _iso(remaining_start),
        # Rendered exactly like _snapshot does, so the changed comparison underneath still
        # compares the same two things - it just compares them in the form the contract says.
        "percent_complete": _trimmed(_decimal(activity.percent_complete)),
        "percent_complete_type": activity.percent_complete_type.value,
        "status": status.value,
        "status_code": activity.status_code.value,
        "duration_type": activity.duration_type.value,
        "duration_value": _trimmed(_decimal(activity.duration_value)),
    }
    before = _snapshot(activity)
    changed = any(before[key] != after[key] for key in after)

    return ActivityTarget(
        activity_id=activity.activity_id,
        name=activity.name,
        duration_type=activity.duration_type.value,
        before=before,
        after=after,
        window_period_ids=inputs.window_period_ids,
        window_actual_units=inputs.window_units,
        window_actual_cost=inputs.window_cost,
        prior_actual_units=_decimal(inputs.prior_units) or Decimal("0"),
        result=replace(result, limitations=tuple(dict.fromkeys(limitations))),
        changed=changed,
        finished=finished,
        started=started,
    )


def activity_with_target(
    activity: ActivityMaster, target: ActivityTarget
) -> ActivityMaster:
    """The ``ActivityMaster`` instance the run saves for one target row.

    Kept separate from ``target_for_activity`` so a witness can prove the row it reads
    back is the row the plan promised, field by field.
    """

    after = target.after
    actual_start = after["actual_start"]
    actual_finish = after["actual_finish"]
    remaining_start = after["remaining_start"]
    rebuilt = replace(
        activity,
        actual_start=(
            date.fromisoformat(actual_start) if isinstance(actual_start, str) else None
        ),
        actual_finish=(
            date.fromisoformat(actual_finish) if isinstance(actual_finish, str) else None
        ),
        remaining_duration=int(after["remaining_duration"]),
        remaining_start=(
            date.fromisoformat(remaining_start)
            if isinstance(remaining_start, str)
            else None
        ),
        status=ActivityStatus(after["status"]),
    )
    rebuilt.validate()
    return rebuilt


@dataclass(frozen=True)
class ApplyActualsPlan:
    """The dialog's row plus the effect of pressing Apply on it."""

    scope: BackendScope
    project_id: str
    project_name: str
    current_data_date: date | None
    project_start: date | datetime | None
    new_data_date: date
    mode: str
    window_period_ids: tuple[str, ...]
    period_candidates: tuple[date, ...]
    targets: tuple[ActivityTarget, ...]
    limitations: tuple[str, ...]
    # Last, and defaulted: a dataclass field with a default may not precede one without.
    window_periods: tuple[dict[str, Any], ...] = ()
    # The dialog's other switch, echoed so the client shows what the server honoured.
    data_date_mode: str = DATA_DATE_PER_PROJECT
    """The window's period rows as the dialog shows them: id, name, range, status."""

    @property
    def changed_count(self) -> int:
        return sum(1 for target in self.targets if target.changed)

    def totals(self) -> dict[str, Any]:
        return {
            # Activities whose actuals land inside the window's periods. This is not the number of
            # rows the run rewrites: moving the data date recomputes remaining duration for
            # in-progress activities whose actuals predate the window, so `activities_changed` can
            # be larger. The dialog labels the two apart rather than implying one from the other.
            "activities_in_window": sum(
                1 for target in self.targets if target.window_period_ids
            ),
            "activities_changed": self.changed_count,
            "activities_started": sum(1 for target in self.targets if target.started),
            "activities_finished": sum(1 for target in self.targets if target.finished),
            "applied_actual_units": _trimmed(
                sum(
                    (target.window_actual_units for target in self.targets),
                    Decimal("0"),
                )
            ),
            "applied_actual_cost": _trimmed(
                sum(
                    (target.window_actual_cost for target in self.targets),
                    Decimal("0"),
                )
            ),
        }

    def to_payload(self) -> dict[str, Any]:
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_plan",
            "scope": {
                "tenant_id": self.scope.tenant_id,
                "project_id": self.scope.project_id,
                "project_revision": self.scope.project_revision,
            },
            "project": {
                "project_id": self.project_id,
                "project_name": self.project_name,
                "current_data_date": _iso(self.current_data_date),
                "planned_start": _iso(self.project_start),
            },
            "new_data_date": self.new_data_date.isoformat(),
            "recalculate_mode": self.mode,
            "data_date_mode": self.data_date_mode,
            "window": {
                "period_ids": list(self.window_period_ids),
                "periods": [dict(row) for row in self.window_periods],
                "period_ids_applied_to": sorted(
                    {
                        period_id
                        for target in self.targets
                        for period_id in target.window_period_ids
                    }
                ),
            },
            "period_candidates": [candidate.isoformat() for candidate in self.period_candidates],
            "totals": self.totals(),
            "limitations": list(self.limitations),
            "activities": [target.to_payload() for target in self.targets],
            "help": dict(HELP_CITATIONS),
        }


def select_window(
    *,
    periods: Iterable[P6FinancialPeriod],
    current_data_date: date | None,
    new_data_date: date,
    applied_period_ids: frozenset[str] = frozenset(),
) -> tuple[P6FinancialPeriod, ...]:
    """Periods whose work belongs to this run: inside the window, never applied.

    "up to which you want to apply the default project's actuals" (printed "Page 12 of
    187") bounds the window at the new data date; the lower bound is the day *after* the
    current data date, because a period already reflected in the current data date was
    applied by the run that set it. ``applied_period_ids`` is the register's memory of
    those runs, so a re-run against the same window cannot apply the same actuals twice.

    A period's ``status`` is deliberately not a filter. The dialog bounds the run by date
    -- "for the periods between the current data date and the new data date" (printed
    "Page 16 of 61") -- and closing a period is a different command (Admin > Financial
    Periods), so withholding an open period's progress would drop work the user already
    entered. The plan still reports each window row's status, so the dialog can say which
    period was open when its actuals were applied.
    """

    window: list[P6FinancialPeriod] = []
    for period in periods:
        period.validate()
        end = date.fromisoformat(period.end_date)
        start = date.fromisoformat(period.start_date)
        if end > new_data_date:
            continue
        if current_data_date is not None and end <= current_data_date:
            continue
        if start > new_data_date:
            continue
        if period.period_id in applied_period_ids:
            continue
        window.append(period)
    return tuple(sorted(window, key=lambda item: (item.start_date, item.period_id)))


def period_candidates(
    periods: Iterable[P6FinancialPeriod], *, current_data_date: date | None
) -> tuple[date, ...]:
    """The dates the dialog's arrows can land on: period ends at or after the data date."""

    values: list[date] = []
    for period in periods:
        try:
            end = date.fromisoformat(period.end_date)
        except (TypeError, ValueError):
            continue
        if current_data_date is not None and end <= current_data_date:
            continue
        values.append(end)
    return tuple(sorted(set(values)))


def validate_request(
    *,
    mode: object,
    data_date_mode: object,
    new_data_date: object,
    current_data_date: date | None,
) -> tuple[str, str, date]:
    """Normalise the dialog's three controls, refusing what they cannot mean."""

    if not isinstance(mode, str) or mode not in RECALCULATE_MODES:
        raise ApplyActualsError(
            "APPLY_ACTUALS_MODE_INVALID",
            {"mode": mode, "allowed": list(RECALCULATE_MODES)},
        )
    if not isinstance(data_date_mode, str) or data_date_mode not in DATA_DATE_MODES:
        raise ApplyActualsError(
            "APPLY_ACTUALS_DATA_DATE_MODE_INVALID",
            {"data_date_mode": data_date_mode, "allowed": list(DATA_DATE_MODES)},
        )
    if new_data_date is None:
        raise ApplyActualsError("APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED")
    if isinstance(new_data_date, str):
        # A dialog sends its date as JSON text, so ISO text is a first-class input here:
        # refused only when it is not a date at all.
        try:
            requested = date.fromisoformat(new_data_date.strip())
        except ValueError:
            raise ApplyActualsError(
                "APPLY_ACTUALS_NEW_DATA_DATE_INVALID", {"value": new_data_date}
            ) from None
    else:
        try:
            requested = _date_of(new_data_date)
        except ApplyActualsError:
            raise ApplyActualsError(
                "APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED", {"value": repr(new_data_date)}
            ) from None
    if current_data_date is not None and requested <= current_data_date:
        # Moving the date backwards would re-apply a window the stored data date already
        # reflects. The reference product exposes a separate data-date update for that,
        # which is out of this tool's wording, so the run refuses instead.
        raise ApplyActualsError(
            "APPLY_ACTUALS_DATA_DATE_NOT_FORWARD",
            {
                "current_data_date": current_data_date.isoformat(),
                "new_data_date": requested.isoformat(),
            },
        )
    return mode, data_date_mode, requested


def canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_sha256(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ApplyActualsRun:
    """What one Apply actually did, kept forever."""

    run_id: str
    scope: BackendScope
    actor_user_id: str
    requested_at: str
    plan: ApplyActualsPlan
    data_date_mode: str
    applied_period_ids: tuple[str, ...]
    updated_activity_ids: tuple[str, ...]
    previous_data_date: date | None
    new_data_date: date
    settings_revision: int
    content_sha256_value: str

    def to_payload(self) -> dict[str, Any]:
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_run",
            "run_id": self.run_id,
            "scope": {
                "tenant_id": self.scope.tenant_id,
                "project_id": self.scope.project_id,
                "project_revision": self.scope.project_revision,
            },
            "actor_user_id": self.actor_user_id,
            "requested_at": self.requested_at,
            "data_date_mode": self.data_date_mode,
            "recalculate_mode": self.plan.mode,
            "previous_data_date": _iso(self.previous_data_date),
            "new_data_date": self.new_data_date.isoformat(),
            "settings_revision": self.settings_revision,
            "applied_period_ids": list(self.applied_period_ids),
            "updated_activity_ids": list(self.updated_activity_ids),
            "totals": self.plan.totals(),
            "content_sha256": self.content_sha256_value,
            "plan": self.plan.to_payload(),
            "help": dict(HELP_CITATIONS),
        }

    def list_row(self) -> dict[str, Any]:
        totals = self.plan.totals()
        return {
            "run_id": self.run_id,
            "requested_at": self.requested_at,
            "actor_user_id": self.actor_user_id,
            "recalculate_mode": self.plan.mode,
            "data_date_mode": self.data_date_mode,
            "previous_data_date": _iso(self.previous_data_date),
            "new_data_date": self.new_data_date.isoformat(),
            "period_count": len(self.applied_period_ids),
            "activities_changed": totals["activities_changed"],
            "activities_started": totals["activities_started"],
            "activities_finished": totals["activities_finished"],
            "applied_actual_units": totals["applied_actual_units"],
            "applied_actual_cost": totals["applied_actual_cost"],
            "content_sha256": self.content_sha256_value,
        }


def build_run(
    *,
    run_id: str,
    plan: ApplyActualsPlan,
    actor_user_id: str,
    requested_at: str,
    data_date_mode: str,
    applied_period_ids: Iterable[str],
    updated_activity_ids: Iterable[str],
    settings_revision: int,
) -> ApplyActualsRun:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ApplyActualsError("APPLY_ACTUALS_RUN_ID_INVALID")
    if not isinstance(actor_user_id, str) or not actor_user_id.strip():
        raise ApplyActualsError("APPLY_ACTUALS_ACTOR_REQUIRED")
    if isinstance(settings_revision, bool) or not isinstance(settings_revision, int):
        raise ApplyActualsError("APPLY_ACTUALS_SETTINGS_REVISION_INVALID")
    if not 0 <= settings_revision <= MAX_SAFE_REVISION:
        raise ApplyActualsError("APPLY_ACTUALS_SETTINGS_REVISION_INVALID")
    periods = tuple(sorted(set(applied_period_ids)))
    activities = tuple(updated_activity_ids)
    receipt = ApplyActualsRun(
        run_id=run_id,
        scope=plan.scope,
        actor_user_id=actor_user_id,
        requested_at=requested_at,
        plan=plan,
        data_date_mode=data_date_mode,
        applied_period_ids=periods,
        updated_activity_ids=activities,
        previous_data_date=plan.current_data_date,
        new_data_date=plan.new_data_date,
        settings_revision=settings_revision,
        content_sha256_value="",
    )
    digest = content_sha256(
        {
            "run_id": receipt.run_id,
            "scope": {
                "tenant_id": receipt.scope.tenant_id,
                "project_id": receipt.scope.project_id,
                "project_revision": receipt.scope.project_revision,
            },
            "actor_user_id": receipt.actor_user_id,
            "requested_at": receipt.requested_at,
            "data_date_mode": receipt.data_date_mode,
            "recalculate_mode": receipt.plan.mode,
            "previous_data_date": _iso(receipt.previous_data_date),
            "new_data_date": receipt.new_data_date.isoformat(),
            "settings_revision": receipt.settings_revision,
            "applied_period_ids": list(receipt.applied_period_ids),
            "updated_activity_ids": list(receipt.updated_activity_ids),
            "totals": receipt.plan.totals(),
            "activities": [target.to_payload() for target in receipt.plan.targets],
        }
    )
    return replace(receipt, content_sha256_value=digest)


__all__ = [
    "APPLY_ACTUALS_CONTRACT",
    "BASIS_ASSIGNMENT_UNITS",
    "BASIS_ELAPSED_WORKING_DAYS",
    "BASIS_NO_PROGRESS",
    "BASIS_PERCENT_COMPLETE",
    "CalendarDayCounter",
    "DATA_DATE_MODES",
    "DATA_DATE_PER_PROJECT",
    "DATA_DATE_SHARED",
    "DURATION_DRIVEN_TYPES",
    "FORMULAS",
    "HELP_CITATIONS",
    "LIMITATIONS",
    "LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN",
    "LIMITATION_CALENDAR_UNBOUND",
    "LIMITATION_PERCENT_COMPLETE_LEFT",
    "LIMITATION_PROGRESS_BASIS_MISSING",
    "LIMITATION_RECALCULATE_OPTION_ABSENT",
    "LIMITATION_TIMESHEETS_ABSENT",
    "LIMITATION_UNITS_RATE_MISSING",
    "P6_APPLY_ACTUALS_CONTRACT",
    "PROGRESS_BASES",
    "RECALCULATE_ALWAYS",
    "RECALCULATE_BY_DURATION_TYPE",
    "RECALCULATE_MODES",
    "ActivityActualInputs",
    "ActivityTarget",
    "ApplyActualsError",
    "ApplyActualsPlan",
    "ApplyActualsRun",
    "RemainingDurationResult",
    "UNITS_DRIVEN_TYPES",
    "WorkingDayResolver",
    "activity_with_target",
    "build_run",
    "canonical_json",
    "content_sha256",
    "period_candidates",
    "remaining_duration_after_actuals",
    "select_window",
    "target_for_activity",
    "validate_request",
]

# A shorter alias the API and route layers use in messages.
APPLY_ACTUALS_CONTRACT = P6_APPLY_ACTUALS_CONTRACT
