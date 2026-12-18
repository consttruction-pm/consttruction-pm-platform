"""PRO-002: what Tools > Apply Actuals computes, from the Help v26 wording.

Each test names the sentence it answers. The numbers are the reference product's own
arithmetic, not a CUBI invention: remaining units over the rate for Fixed Units and Fixed
Units/Time, duration minus elapsed working days for the duration-driven types, and the
dialog's one switch forcing the first branch on every activity.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from construction_pm.apply_actuals import (
    BASIS_ASSIGNMENT_UNITS,
    BASIS_ELAPSED_WORKING_DAYS,
    BASIS_NO_PROGRESS,
    DATA_DATE_PER_PROJECT,
    DATA_DATE_SHARED,
    FORMULA_DURATION_ELAPSED,
    FORMULA_RATIO_OF_DURATION,
    FORMULA_UNITS_OVER_RATE,
    LIMITATION_CALENDAR_UNBOUND,
    LIMITATION_PERCENT_COMPLETE_LEFT,
    LIMITATION_PROGRESS_BASIS_MISSING,
    LIMITATION_UNITS_RATE_MISSING,
    P6_APPLY_ACTUALS_CONTRACT,
    RECALCULATE_ALWAYS,
    RECALCULATE_BY_DURATION_TYPE,
    ActivityActualInputs,
    ApplyActualsError,
    CalendarDayCounter,
    activity_with_target,
    build_run,
    canonical_json,
    content_sha256,
    period_candidates,
    remaining_duration_after_actuals,
    select_window,
    target_for_activity,
    validate_request,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_activity_period_actual_repository import P6ActivityPeriodActual
from construction_pm.p6_financial_period_repository import P6FinancialPeriod
from construction_pm.activity_master_repository import ActivityMaster
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatus,
    ActivityStatusCode,
)
from construction_pm.scheduling.time_duration import DurationUnit

SCOPE = BackendScope("tenant-1", "project-1", 7)
DATA_DATE = date(2026, 1, 31)


def activity(
    *,
    activity_id: str = "A100",
    duration_type: ActivityDurationType = ActivityDurationType.FIXED_UNITS,
    duration_value: str = "10",
    remaining_duration: int | None = 10,
    actual_start: date | None = None,
    actual_finish: date | None = None,
    percent_complete: float | None = None,
    status: ActivityStatus = ActivityStatus.NOT_STARTED,
    suspend_date: date | None = None,
    resume_date: date | None = None,
) -> ActivityMaster:
    return ActivityMaster(
        scope=SCOPE,
        activity_id=activity_id,
        name=f"activity {activity_id}",
        duration_value=Decimal(duration_value),
        duration_unit=DurationUnit.WORKING_DAY,
        duration_type=duration_type,
        remaining_duration=remaining_duration,
        actual_start=actual_start,
        actual_finish=actual_finish,
        percent_complete=percent_complete,
        status=status,
        status_code=ActivityStatusCode.PLANNED,
        suspend_date=suspend_date,
        resume_date=resume_date,
    )


def period(
    period_id: str, start: str, end: str, *, status: str = "CLOSED"
) -> P6FinancialPeriod:
    return P6FinancialPeriod(
        scope=SCOPE,
        period_id=period_id,
        name=period_id,
        start_date=start,
        end_date=end,
        status=status,
    )


def actual(
    *,
    activity_id: str,
    period_id: str,
    units: str,
    cost: str = "0",
    actual_id: str | None = None,
) -> P6ActivityPeriodActual:
    return P6ActivityPeriodActual(
        scope=SCOPE,
        actual_id=actual_id or f"{activity_id}-{period_id}",
        activity_id=activity_id,
        period_id=period_id,
        actual_units=Decimal(units),
        actual_cost=Decimal(cost),
    )


class WeekdayCounter:
    """A bound calendar: five working days in a seven-day stretch."""

    def __init__(self) -> None:
        self.calls: list[tuple[object, object]] = []

    def working_days_between(self, start: object, finish: object) -> int:
        self.calls.append((start, finish))
        assert isinstance(start, date) and isinstance(finish, date)
        return max(0, ((finish - start).days // 7) * 5)


# --------------------------------------------------------------- the dialog switch


def test_fixed_units_activity_is_recalculated_from_remaining_units_over_rate() -> None:
    """Printed "Page 17 of 61": remaining units divided by the activity's Units/Time."""

    row = activity(activity_id="A100", duration_type=ActivityDurationType.FIXED_UNITS)
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(
            actual(activity_id="A100", period_id="2026-01-15", units="25"),
            actual(activity_id="A100", period_id="2026-01-31", units="15"),
        ),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )

    result = remaining_duration_after_actuals(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        measured_on=DATA_DATE,
    )

    assert result.remaining_duration == 6  # ceil((100 - 40) / 10)
    assert result.formula == FORMULA_UNITS_OVER_RATE
    assert result.progress_basis == BASIS_ASSIGNMENT_UNITS
    assert result.progress_ratio == Decimal("0.4")
    assert result.remaining_units == Decimal("60")
    # The units rule drives remaining days, but the row is still measured as elapsed work:
    # with no calendar bound the counter falls back to inclusive calendar days (Jan 15-31)
    # and says so, rather than reporting zero progress.
    assert result.actual_duration_days == 17
    assert "APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND" in result.limitations


def test_a_partial_day_rounds_up_because_p6_reports_whole_days() -> None:
    row = activity(activity_id="A101", duration_type=ActivityDurationType.FIXED_UNITS)
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A101", period_id="2026-01-31", units="10"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("3"),
    )

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.remaining_duration == 30  # ceil(90 / 3), and ceil(91/3) would be 31
    inputs_over = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A101", period_id="2026-01-31", units="9"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("3"),
    )
    assert (
        remaining_duration_after_actuals(
            inputs=inputs_over,
            mode=RECALCULATE_BY_DURATION_TYPE,
            measured_on=DATA_DATE,
        ).remaining_duration
        == 31
    )


def test_fixed_duration_units_activity_is_recalculated_from_elapsed_days() -> None:
    """Printed "Page 17 of 61": only Fixed Units and Fixed Units/Time use the units rule."""

    row = activity(
        activity_id="A102",
        duration_type=ActivityDurationType.FIXED_DURATION_UNITS,
        duration_value="10",
        actual_start=date(2026, 1, 1),
    )
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A102", period_id="2026-01-05", units="4"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=date(2026, 1, 5)
    )

    assert result.remaining_duration == 5  # 10 days minus the 5 counted inclusively
    assert result.formula == FORMULA_DURATION_ELAPSED
    assert result.actual_duration_days == 5
    # Remaining days come from the elapsed rule, but the progress ratio follows the units
    # whenever the activity has planned units: assignment units outrank elapsed days.
    assert result.progress_basis == BASIS_ASSIGNMENT_UNITS
    assert result.progress_ratio == Decimal("0.04")  # 4 of 100 planned units

    without_units = remaining_duration_after_actuals(
        inputs=replace(inputs, planned_units=Decimal("0")),
        mode=RECALCULATE_BY_DURATION_TYPE,
        measured_on=date(2026, 1, 5),
    )
    assert without_units.progress_basis == BASIS_ELAPSED_WORKING_DAYS
    assert without_units.progress_ratio == Decimal("0.5")  # 5 of 10 elapsed days


def test_always_recalculate_sends_a_duration_type_through_the_units_branch() -> None:
    """Printed "Page 17 of 61": "all activities are treated as Fixed Units..."."""

    row = activity(
        activity_id="A103",
        duration_type=ActivityDurationType.FIXED_DURATION_UNITS,
        actual_start=date(2026, 1, 1),
    )
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A103", period_id="2026-01-31", units="40"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )

    by_type = remaining_duration_after_actuals(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        measured_on=DATA_DATE,
        day_counter=CalendarDayCounter(),
    )
    always = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_ALWAYS, measured_on=DATA_DATE
    )

    assert by_type.formula == FORMULA_DURATION_ELAPSED
    assert always.formula == FORMULA_UNITS_OVER_RATE
    assert always.remaining_duration == 6


def test_an_unknown_mode_is_refused_rather_than_defaulted() -> None:
    inputs = ActivityActualInputs(activity=activity())

    with pytest.raises(ApplyActualsError) as raised:
        remaining_duration_after_actuals(
            inputs=inputs, mode="sometimes", measured_on=DATA_DATE
        )

    assert raised.value.code == "APPLY_ACTUALS_MODE_INVALID"


# ------------------------------------------------------------------ the day counter


def test_a_bound_calendar_replaces_the_raw_day_count() -> None:
    resolver = WeekdayCounter()
    counter = CalendarDayCounter(resolver)
    row = activity(
        activity_id="A104",
        duration_type=ActivityDurationType.FIXED_DURATION_UNITS,
        duration_value="21",
        actual_start=date(2026, 1, 1),
    )
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A104", period_id="2026-01-29", units="1"),),
    )

    result = remaining_duration_after_actuals(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        measured_on=date(2026, 1, 29),
        day_counter=counter,
    )

    assert resolver.calls == [(date(2026, 1, 1), date(2026, 1, 29))]
    assert result.actual_duration_days == 21  # 4 whole weeks of five working days
    assert result.remaining_duration == 0
    assert LIMITATION_CALENDAR_UNBOUND not in result.limitations


def test_without_a_calendar_the_count_is_stated_as_a_limitation() -> None:
    counter = CalendarDayCounter()
    assert counter.is_calendar_bound is False
    assert counter.count(date(2026, 1, 1), date(2026, 1, 5)) == 5
    assert counter.count(date(2026, 1, 5), date(2026, 1, 1)) == 0

    inputs = ActivityActualInputs(
        activity=activity(
            activity_id="A105",
            duration_type=ActivityDurationType.FIXED_DURATION_UNITS,
            actual_start=date(2026, 1, 1),
        ),
        period_actuals=(actual(activity_id="A105", period_id="2026-01-05", units="1"),),
    )
    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=date(2026, 1, 5)
    )
    assert LIMITATION_CALENDAR_UNBOUND in result.limitations


# --------------------------------------------------------------- the progress basis


def test_work_without_an_actual_start_anchors_on_the_earliest_period() -> None:
    """A started row cannot report zero elapsed days just because the field is empty."""

    row = activity(
        activity_id="A106",
        duration_type=ActivityDurationType.FIXED_DURATION_UNITS,
        duration_value="10",
        actual_start=None,
    )
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(
            actual(activity_id="A106", period_id="2026-01-20", units="3"),
            actual(activity_id="A106", period_id="2026-01-06", units="2"),
        ),
    )

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.actual_duration_days == 26  # 2026-01-06 .. 2026-01-31
    assert result.remaining_duration == 0
    # The stored actual start is still empty, so no ratio is claimed: the elapsed count
    # drives the duration rule, and the payload says the progress basis is missing rather
    # than inventing a percent for a row the user never started.
    assert result.progress_basis == BASIS_NO_PROGRESS
    assert result.progress_ratio is None
    assert LIMITATION_PROGRESS_BASIS_MISSING in result.limitations


def test_a_started_row_with_no_planned_units_measures_progress_in_elapsed_days() -> None:
    """Basis = elapsed working days: the row has an actual start and no unit plan."""

    row = activity(
        activity_id="A106b",
        duration_type=ActivityDurationType.FIXED_DURATION_UNITS,
        duration_value="10",
        actual_start=date(2026, 1, 20),
    )
    inputs = ActivityActualInputs(activity=row)

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.actual_duration_days == 12  # 2026-01-20 .. 2026-01-31
    assert result.progress_basis == BASIS_ELAPSED_WORKING_DAYS
    assert result.progress_ratio == Decimal("1")  # clamped: the window is past the plan
    assert result.remaining_duration == 0


# ------------------------------------------------------- PRO-004: the suspended interval

SUSPEND_START = date(2026, 1, 1)


def _elapsed_row(**overrides) -> ActivityActualInputs:
    """A duration-driven row started on 2026-01-01, measured at 2026-01-31.

    The unbounded counter makes 31 raw days elapse, so each assertion below can state
    exactly how many of them Help's nonworktime sentence takes back.
    """

    return ActivityActualInputs(
        activity=activity(
            activity_id=overrides.pop("activity_id", "A120"),
            duration_type=ActivityDurationType.FIXED_DURATION_UNITS,
            duration_value=overrides.pop("duration_value", "40"),
            actual_start=SUSPEND_START,
            **overrides,
        )
    )


def test_a_closed_suspension_is_counted_as_nonworktime_in_the_actual_duration() -> None:
    """Help Ch. 6, printed page 16 of 61: "The amount of time an activity's progress is
    suspended is considered nonworktime", and both dates bite "at the beginning of the
    specified day" -- so 2026-01-04..2026-01-06 are lost and 2026-01-07 is work again."""

    inputs = _elapsed_row(
        suspend_date=date(2026, 1, 4), resume_date=date(2026, 1, 7)
    )

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.actual_duration_days == 28  # 31 elapsed - (01-04..01-06)
    assert result.progress_basis == BASIS_ELAPSED_WORKING_DAYS
    assert result.progress_ratio == Decimal(28) / Decimal(40)


def test_an_open_suspension_reaches_the_data_date() -> None:
    """No resume date means the activity is still suspended, so every day from the
    suspend date to the data date is nonworktime rather than worked time."""

    inputs = _elapsed_row(suspend_date=date(2026, 1, 25))

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.actual_duration_days == 24  # 31 elapsed - (01-25..01-31)
    assert result.progress_ratio == Decimal(24) / Decimal(40)


def test_a_suspension_dated_after_the_data_date_excludes_nothing() -> None:
    """A planned future interruption has consumed no elapsed time yet; counting it would
    understate progress on a row that is still being worked."""

    inputs = _elapsed_row(
        suspend_date=date(2026, 2, 5), resume_date=date(2026, 2, 9)
    )

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.actual_duration_days == 31
    assert result.progress_ratio == Decimal(31) / Decimal(40)


def test_a_bound_calendar_counts_the_suspended_working_days_not_raw_days() -> None:
    """The exclusion runs through the same resolver as the elapsed count, so a project
    calendar decides how many working days the suspension costs."""

    resolver = WeekdayCounter()
    inputs = _elapsed_row(
        suspend_date=date(2026, 1, 8), resume_date=date(2026, 1, 22)
    )

    result = remaining_duration_after_actuals(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        measured_on=date(2026, 1, 29),
        day_counter=CalendarDayCounter(resolver),
    )

    # count(01-01..01-29) = 21 working days, count(01-08..01-21) = 6 of them suspended.
    assert result.actual_duration_days == 15
    assert resolver.calls == [
        (date(2026, 1, 1), date(2026, 1, 29)),
        (date(2026, 1, 8), date(2026, 1, 21)),
    ]


def test_an_activity_with_no_suspension_reports_the_same_actual_duration_as_before() -> None:
    """The clause only ever subtracts; a row without suspend dates is untouched, which is
    what keeps PRO-002's certified arithmetic standing."""

    inputs = _elapsed_row()

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.actual_duration_days == 31


def test_no_planned_units_and_no_percent_complete_says_so() -> None:
    inputs = ActivityActualInputs(activity=activity(activity_id="A107"))

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.progress_basis == BASIS_NO_PROGRESS
    assert result.progress_ratio is None
    assert LIMITATION_PROGRESS_BASIS_MISSING in result.limitations


def test_missing_rate_keeps_the_ratio_of_duration_and_reports_the_gap() -> None:
    inputs = ActivityActualInputs(
        activity=activity(activity_id="A108", duration_type=ActivityDurationType.FIXED_UNITS),
        period_actuals=(actual(activity_id="A108", period_id="2026-01-31", units="50"),),
        planned_units=Decimal("100"),
        units_per_time=None,
    )

    result = remaining_duration_after_actuals(
        inputs=inputs, mode=RECALCULATE_BY_DURATION_TYPE, measured_on=DATA_DATE
    )

    assert result.formula == FORMULA_RATIO_OF_DURATION
    assert result.remaining_duration == 5  # half of 10 days at 50 % complete
    assert LIMITATION_UNITS_RATE_MISSING in result.limitations


# --------------------------------------------------------- accumulated progress


def test_a_later_window_does_not_un_count_work_an_earlier_run_applied() -> None:
    """Progress is cumulative: the second Apply inherits the first one's periods.

    The window decides what a run *records*; it does not decide what the activity has
    *achieved*. Without the earlier run's units the same Fixed Units row would jump back
    from 4 remaining days to 10, which is the regression the register exists to prevent.
    """

    row = activity(
        activity_id="A-CUM",
        duration_type=ActivityDurationType.FIXED_UNITS,
        duration_value="10",
        remaining_duration=4,
        actual_start=date(2026, 11, 1),
        status=ActivityStatus.IN_PROGRESS,
    )
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(),
        prior_units=Decimal("24"),
        planned_units=Decimal("40"),
        units_per_time=Decimal("4"),
    )

    carried = remaining_duration_after_actuals(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        measured_on=date(2026, 11, 30),
    )
    assert carried.remaining_duration == 4
    assert carried.remaining_units == Decimal("16")
    assert carried.progress_ratio == Decimal("0.6")
    assert carried.formula == FORMULA_UNITS_OVER_RATE

    without_history = remaining_duration_after_actuals(
        inputs=replace(inputs, prior_units=Decimal("0")),
        mode=RECALCULATE_BY_DURATION_TYPE,
        measured_on=date(2026, 11, 30),
    )
    assert without_history.remaining_duration == 10
    assert without_history.progress_ratio == Decimal("0")


def test_a_run_with_only_prior_work_repeats_the_row_it_left_behind() -> None:
    """No new actuals and no prior work in this window: the row keeps its remaining days."""

    row = activity(
        activity_id="A-HOLD",
        duration_type=ActivityDurationType.FIXED_UNITS,
        duration_value="10",
        remaining_duration=4,
        actual_start=date(2026, 11, 1),
        status=ActivityStatus.IN_PROGRESS,
    )
    target = target_for_activity(
        inputs=ActivityActualInputs(
            activity=row,
            period_actuals=(),
            prior_units=Decimal("24"),
            planned_units=Decimal("40"),
            units_per_time=Decimal("4"),
        ),
        mode=RECALCULATE_BY_DURATION_TYPE,
        new_data_date=date(2026, 12, 31),
    )

    assert target.after["remaining_duration"] == 4
    assert target.window_actual_units == Decimal("0")
    # Nothing new was applied, yet the row is not left as it was: a started activity with
    # remaining work has its remaining start pushed to the day after the new data date.
    assert target.after["remaining_start"] == "2027-01-01"
    assert target.before["remaining_start"] is None
    assert target.changed is True
    assert target.to_payload()["prior_actual_units"] == "24"


# ------------------------------------------------------------------------ the window


def test_the_window_is_the_periods_closed_after_the_data_date_and_not_yet_applied() -> None:
    periods = (
        period("2026-01-15", "2026-01-01", "2026-01-15"),
        period("2026-01-31", "2026-01-16", "2026-01-31"),
        period("2026-02-15", "2026-02-01", "2026-02-15"),
    )

    window = select_window(
        periods=periods,
        current_data_date=date(2026, 1, 15),
        new_data_date=date(2026, 1, 31),
    )
    assert [row.period_id for row in window] == ["2026-01-31"]

    re_applied = select_window(
        periods=periods,
        current_data_date=date(2026, 1, 15),
        new_data_date=date(2026, 1, 31),
        applied_period_ids=frozenset({"2026-01-31"}),
    )
    assert re_applied == ()


def test_an_open_period_inside_the_window_still_contributes_its_actuals() -> None:
    """Closing a period is another command; the dialog's bound is the date.

    Help bounds the run "for the periods between the current data date and the new data
    date" (printed "Page 16 of 61") and never conditions it on the period being closed.
    Refusing an open period would drop work the user already entered, so the rule here is
    the date rule, and the plan reports which period was open.
    """

    periods = (
        period("2026-01-31", "2026-01-16", "2026-01-31"),
        period("2026-02-15", "2026-02-01", "2026-02-15", status="OPEN"),
        period("2026-02-28", "2026-02-16", "2026-02-28", status="OPEN"),
    )

    window = select_window(
        periods=periods,
        current_data_date=date(2026, 1, 31),
        new_data_date=date(2026, 2, 15),
    )

    assert [row.period_id for row in window] == ["2026-02-15"]
    assert window[0].status == "OPEN"
    # The period beyond the new data date is out of the window whatever its status.
    assert "2026-02-28" not in [row.period_id for row in window]


def test_the_arrows_only_land_on_period_ends_after_the_current_data_date() -> None:
    periods = (
        period("2026-01-15", "2026-01-01", "2026-01-15"),
        period("2026-01-31", "2026-01-16", "2026-01-31"),
        period("2026-02-28", "2026-02-01", "2026-02-28"),
    )

    candidates = period_candidates(periods, current_data_date=date(2026, 1, 15))

    assert candidates == (date(2026, 1, 31), date(2026, 2, 28))
    assert period_candidates(periods, current_data_date=None) == (
        date(2026, 1, 15),
        date(2026, 1, 31),
        date(2026, 2, 28),
    )


# ------------------------------------------------------------------- the request body


def test_the_data_date_must_move_forward() -> None:
    mode, dd_mode, requested = validate_request(
        mode=RECALCULATE_ALWAYS,
        data_date_mode=DATA_DATE_SHARED,
        new_data_date="2026-01-31",
        current_data_date=date(2026, 1, 15),
    )
    assert (mode, dd_mode, requested) == (
        RECALCULATE_ALWAYS,
        DATA_DATE_SHARED,
        date(2026, 1, 31),
    )

    with pytest.raises(ApplyActualsError) as backwards:
        validate_request(
            mode=RECALCULATE_BY_DURATION_TYPE,
            data_date_mode=DATA_DATE_PER_PROJECT,
            new_data_date=date(2026, 1, 15),
            current_data_date=date(2026, 1, 15),
        )
    assert backwards.value.code == "APPLY_ACTUALS_DATA_DATE_NOT_FORWARD"

    with pytest.raises(ApplyActualsError) as missing:
        validate_request(
            mode=RECALCULATE_BY_DURATION_TYPE,
            data_date_mode=DATA_DATE_PER_PROJECT,
            new_data_date=None,
            current_data_date=date(2026, 1, 15),
        )
    assert missing.value.code == "APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED"

    with pytest.raises(ApplyActualsError) as malformed:
        validate_request(
            mode=RECALCULATE_BY_DURATION_TYPE,
            data_date_mode=DATA_DATE_PER_PROJECT,
            new_data_date="31-01-2026",
            current_data_date=date(2026, 1, 15),
        )
    assert malformed.value.code == "APPLY_ACTUALS_NEW_DATA_DATE_INVALID"
    assert malformed.value.detail == {"value": "31-01-2026"}

    # A dialog posts its date as JSON text, so surrounding whitespace is tolerated and a
    # quoted ISO date is accepted, not refused as "missing".
    padded = validate_request(
        mode=RECALCULATE_ALWAYS,
        data_date_mode=DATA_DATE_PER_PROJECT,
        new_data_date="  2026-02-28  ",
        current_data_date=date(2026, 1, 15),
    )
    assert padded[2] == date(2026, 2, 28)

    with pytest.raises(ApplyActualsError) as not_a_date:
        validate_request(
            mode=RECALCULATE_BY_DURATION_TYPE,
            data_date_mode=DATA_DATE_PER_PROJECT,
            new_data_date="next friday",
            current_data_date=date(2026, 1, 15),
        )
    assert not_a_date.value.code == "APPLY_ACTUALS_NEW_DATA_DATE_INVALID"

    with pytest.raises(ApplyActualsError) as wrong_mode:
        validate_request(
            mode=RECALCULATE_BY_DURATION_TYPE,
            data_date_mode="first_project_only",
            new_data_date=date(2026, 2, 28),
            current_data_date=date(2026, 1, 15),
        )
    assert wrong_mode.value.code == "APPLY_ACTUALS_DATA_DATE_MODE_INVALID"


# --------------------------------------------------------------------- the plan rows


def test_a_finished_activity_gets_an_actual_finish_at_the_new_data_date() -> None:
    row = activity(activity_id="A109", duration_type=ActivityDurationType.FIXED_UNITS)
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A109", period_id="2026-01-31", units="100"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )

    target = target_for_activity(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        new_data_date=DATA_DATE,
        project_start=date(2026, 1, 1),
    )

    assert target.finished is True
    assert target.started is True
    assert target.after["actual_start"] == "2026-01-31"
    assert target.after["actual_finish"] == "2026-01-31"
    assert target.after["status"] == ActivityStatus.COMPLETED.value
    assert target.after["remaining_duration"] == 0
    assert target.changed is True
    assert target.window_period_ids == ("2026-01-31",)
    assert target.window_actual_units == Decimal("100")


def test_an_unstarted_activity_is_clamped_to_the_project_start() -> None:
    row = activity(activity_id="A110", duration_type=ActivityDurationType.FIXED_UNITS)
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A110", period_id="2025-12-15", units="10"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )

    target = target_for_activity(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        new_data_date=DATA_DATE,
        project_start=date(2026, 1, 1),
    )

    assert target.after["actual_start"] == "2026-01-01"
    assert target.after["status"] == ActivityStatus.IN_PROGRESS.value
    assert target.after["remaining_start"] == "2026-02-01"
    assert target.after["remaining_duration"] == 9


def test_percent_complete_is_left_as_entered_and_said_aloud() -> None:
    """Deviation note: CUBI recomputes no progress type here; the tool only applies."""

    row = activity(
        activity_id="A111",
        duration_type=ActivityDurationType.FIXED_UNITS,
        percent_complete=10.0,
    )
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A111", period_id="2026-01-31", units="40"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )

    target = target_for_activity(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        new_data_date=DATA_DATE,
    )

    # Left as entered, and as text: the plan payload carries every decimal in this contract as
    # a string, and the dialog refuses a number, so "10" is the same value the row holds.
    assert target.after["percent_complete"] == "10"
    assert target.before["percent_complete"] == "10"
    assert LIMITATION_PERCENT_COMPLETE_LEFT in target.result.limitations


def test_a_row_with_no_actuals_in_the_window_is_not_claimed_as_changed() -> None:
    row = activity(activity_id="A112", duration_type=ActivityDurationType.FIXED_UNITS)
    inputs = ActivityActualInputs(activity=row, planned_units=Decimal("100"))

    target = target_for_activity(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        new_data_date=DATA_DATE,
    )

    assert target.changed is False
    assert target.window_period_ids == ()
    assert target.after["remaining_duration"] == 10


def test_the_row_the_plan_promises_is_the_row_the_run_stores() -> None:
    row = activity(activity_id="A113", duration_type=ActivityDurationType.FIXED_UNITS)
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A113", period_id="2026-01-31", units="40"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )
    target = target_for_activity(
        inputs=inputs,
        mode=RECALCULATE_BY_DURATION_TYPE,
        new_data_date=DATA_DATE,
        project_start=date(2026, 1, 1),
    )

    rebuilt = activity_with_target(row, target)

    rebuilt.validate()
    assert rebuilt.actual_start == date(2026, 1, 31)
    assert rebuilt.remaining_duration == 6
    assert rebuilt.remaining_start == date(2026, 2, 1)
    assert rebuilt.status is ActivityStatus.IN_PROGRESS
    assert rebuilt.record_revision == row.record_revision
    assert rebuilt.scope == SCOPE


# ------------------------------------------------------------------------- the receipt


def _plan_like_new_data_date():
    from construction_pm.apply_actuals import ApplyActualsPlan

    row = activity(activity_id="A114", duration_type=ActivityDurationType.FIXED_UNITS)
    inputs = ActivityActualInputs(
        activity=row,
        period_actuals=(actual(activity_id="A114", period_id="2026-01-31", units="40"),),
        planned_units=Decimal("100"),
        units_per_time=Decimal("10"),
    )
    return ApplyActualsPlan(
        scope=SCOPE,
        project_id=SCOPE.project_id,
        project_name="Project One",
        current_data_date=date(2026, 1, 15),
        project_start=date(2026, 1, 1),
        new_data_date=DATA_DATE,
        mode=RECALCULATE_BY_DURATION_TYPE,
        window_period_ids=("2026-01-31",),
        window_periods=(
            {
                "period_id": "2026-01-31",
                "name": "January close",
                "start_date": "2026-01-16",
                "end_date": "2026-01-31",
                "status": "OPEN",
            },
        ),
        period_candidates=(DATA_DATE,),
        targets=(
            target_for_activity(
                inputs=inputs,
                mode=RECALCULATE_BY_DURATION_TYPE,
                new_data_date=DATA_DATE,
                project_start=date(2026, 1, 1),
            ),
        ),
        limitations=(LIMITATION_PERCENT_COMPLETE_LEFT,),
    )


def test_the_receipt_hash_covers_the_facts_a_replay_would_dispute() -> None:
    plan = _plan_like_new_data_date()
    receipt = build_run(
        run_id="aa-run-1",
        plan=plan,
        actor_user_id="user-1",
        requested_at="2026-01-31T09:00:00+00:00",
        data_date_mode=DATA_DATE_PER_PROJECT,
        applied_period_ids=plan.window_period_ids,
        updated_activity_ids=("A114",),
        settings_revision=4,
    )

    assert receipt.content_sha256_value == content_sha256(
        {
            "run_id": receipt.run_id,
            "scope": {
                "tenant_id": SCOPE.tenant_id,
                "project_id": SCOPE.project_id,
                "project_revision": SCOPE.project_revision,
            },
            "actor_user_id": "user-1",
            "requested_at": "2026-01-31T09:00:00+00:00",
            "data_date_mode": DATA_DATE_PER_PROJECT,
            "recalculate_mode": plan.mode,
            "previous_data_date": "2026-01-15",
            "new_data_date": "2026-01-31",
            "settings_revision": 4,
            "applied_period_ids": ["2026-01-31"],
            "updated_activity_ids": ["A114"],
            "totals": plan.totals(),
            "activities": [target.to_payload() for target in plan.targets],
        }
    )
    assert receipt.to_payload()["content_sha256"] == receipt.content_sha256_value
    assert receipt.list_row()["activities_changed"] == 1
    assert receipt.to_payload()["kind"] == "p6_apply_actuals_run"


def test_a_receipt_refuses_an_empty_identity() -> None:
    plan = _plan_like_new_data_date()

    with pytest.raises(ApplyActualsError) as raised:
        build_run(
            run_id="   ",
            plan=plan,
            actor_user_id="user-1",
            requested_at="2026-01-31T09:00:00+00:00",
            data_date_mode=DATA_DATE_PER_PROJECT,
            applied_period_ids=(),
            updated_activity_ids=(),
            settings_revision=4,
        )
    assert raised.value.code == "APPLY_ACTUALS_RUN_ID_INVALID"


def test_canonical_json_is_key_order_independent() -> None:
    assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1})
    assert content_sha256({"a": 1}) == content_sha256({"a": 1})


def test_the_contract_version_is_stated_on_every_payload() -> None:
    plan = _plan_like_new_data_date()

    assert plan.to_payload()["contract_version"] == P6_APPLY_ACTUALS_CONTRACT
    assert plan.to_payload()["totals"]["activities_changed"] == 1
    assert plan.to_payload()["window"]["period_ids"] == ["2026-01-31"]
    # The window row the dialog shows carries the period's own range and status.
    assert plan.to_payload()["window"]["periods"] == [
        {
            "period_id": "2026-01-31",
            "name": "January close",
            "start_date": "2026-01-16",
            "end_date": "2026-01-31",
            "status": "OPEN",
        }
    ]
    assert plan.to_payload()["new_data_date"] == "2026-01-31"
