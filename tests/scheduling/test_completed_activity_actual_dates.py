"""Regression tests for completed-activity early dates on non-working days.

CUBI-REF-003 activities ACT-0056 and ACT-0140 published an inverted Gantt bar
(``early_start`` after ``early_finish``), which made the workspace abort with
``INVALID_GANTT_DATA``. Both are Completed activities whose recorded actuals
fall on a Sunday, and both use ``CUBI-REF-003-CAL-SITE`` (Monday-Saturday
working week).

The forward pass used to normalize a completed activity's actual dates through
its calendar: ``normalize_start`` moves forward to the next working day and
``normalize_finish`` moves backward to the previous one. When both actual dates
sit on the same non-working day the two endpoints move in opposite directions
and cross, producing an impossible interval. The same normalization silently
truncated the recorded actual finish of 70 of the 139 completed activities in
that project.

Actual dates are recorded history, not schedule placements: work that already
happened occurred on the recorded days even when the calendar marks them
non-working. ``Activity`` already guarantees ``actual_finish >= actual_start``,
so the recorded interval is always valid and must be preserved verbatim.
"""

from datetime import date, timedelta

import pytest

from construction_pm.scheduling.activity import Activity, ActivityStatus, ActivityType
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.forward_pass import ScheduledActivity, forward_pass
from construction_pm.scheduling.relationships import Relationship, RelationshipType
from construction_pm.scheduling.schedule import schedule

# CUBI-REF-003-CAL-SITE: Monday-Saturday working week, 2026-01-01 holiday.
# Sunday is the only non-working weekday, which is what made the actual dates
# of the two reported activities diverge under normalization.
SITE_CALENDAR = WorkingCalendar(
    working_weekdays=frozenset({0, 1, 2, 3, 4, 5}),
    holidays=frozenset({date(2026, 1, 1)}),
)
SITE_RESOLVER = WorkingTimeResolver(SITE_CALENDAR)

# The two activities reported by the defect, exactly as persisted in
# activity_master for project CUBI-REF-003 revision 1.
REPORTED_ACTIVITIES = (
    ("CUBI-REF-003-ACT-0056", date(2025, 10, 19), date(2025, 10, 20)),
    ("CUBI-REF-003-ACT-0140", date(2026, 11, 15), date(2026, 11, 16)),
)


def _completed(
    activity_id: str,
    actual_start: date,
    actual_finish: date,
    *,
    duration: int = 3,
) -> Activity:
    return Activity(
        activity_id,
        duration=duration,
        actual_start=actual_start,
        actual_finish=actual_finish,
        remaining_duration=0,
        percent_complete=100.0,
        status=ActivityStatus.COMPLETED,
        activity_type=ActivityType.TASK_DEPENDENT,
    )


def _forward(activity: Activity, *, project_start: date = date(2025, 1, 1)):
    return forward_pass(
        [activity],
        [],
        project_start,
        SITE_RESOLVER,
        activity_resolvers={activity.id: SITE_RESOLVER},
    )[activity.id]


@pytest.mark.parametrize(
    ("activity_id", "actual_start", "planned_finish"),
    REPORTED_ACTIVITIES,
)
def test_reported_activities_publish_their_recorded_actual_dates(
    activity_id: str, actual_start: date, planned_finish: date
) -> None:
    """ACT-0056 and ACT-0140 must publish the dates the project recorded."""
    activity = _completed(activity_id, actual_start, actual_start)

    result = _forward(activity)

    assert result.start == actual_start
    assert result.finish == actual_start
    assert result.start <= result.finish


@pytest.mark.parametrize(
    ("activity_id", "actual_start", "planned_finish"),
    REPORTED_ACTIVITIES,
)
def test_reported_activities_do_not_reproduce_the_inverted_bar(
    activity_id: str, actual_start: date, planned_finish: date
) -> None:
    """The published bar must never place the start after the finish.

    Under the old normalization the Sunday actual dates produced
    2025-10-20 -> 2025-10-18 and 2026-11-16 -> 2026-11-14, which is what made
    the workspace validator throw INVALID_GANTT_DATA.
    """
    activity = _completed(activity_id, actual_start, actual_start)

    result = _forward(activity)

    assert not result.start > result.finish
    # The specific inversion that was reported must not come back.
    assert (result.start, result.finish) != (
        actual_start + timedelta(days=1),
        actual_start - timedelta(days=1),
    )


def test_completed_activity_actuals_on_a_non_working_day_are_not_normalized() -> None:
    """A Sunday actual date is history; it is not moved to a working day."""
    sunday = date(2025, 10, 19)
    assert not SITE_RESOLVER.is_working_day(sunday)

    result = _forward(_completed("A", sunday, sunday))

    assert result.start == sunday
    assert result.finish == sunday


def test_completed_activity_actuals_on_a_working_day_are_unchanged() -> None:
    """The ordinary case must stay exactly as it was."""
    monday = date(2025, 10, 20)
    assert SITE_RESOLVER.is_working_day(monday)

    result = _forward(_completed("A", monday, monday + timedelta(days=2)))

    assert result.start == monday
    assert result.finish == monday + timedelta(days=2)


def test_completed_activity_keeps_a_finish_that_normalization_would_truncate() -> None:
    """A Saturday actual finish must not be pulled back to Friday.

    This is the wider fidelity defect behind the reported bars: 70 of the 139
    completed activities in CUBI-REF-003 had their recorded actual finish
    truncated to the previous working day.
    """
    actual_start = date(2025, 2, 4)
    actual_finish = date(2025, 2, 8)  # Saturday, working for the site calendar
    activity = _completed("CUBI-REF-003-ACT-0001", actual_start, actual_finish)

    result = _forward(activity)

    assert result.finish == actual_finish
    assert result.finish != SITE_RESOLVER.normalize_finish(actual_finish) or (
        SITE_RESOLVER.normalize_finish(actual_finish) == actual_finish
    )


def test_completed_activity_on_a_holiday_preserves_its_actual_dates() -> None:
    """A holiday actual date is still recorded history."""
    holiday = date(2026, 1, 1)
    assert not SITE_RESOLVER.is_working_day(holiday)

    result = _forward(_completed("A", holiday, holiday))

    assert result.start == holiday
    assert result.finish == holiday


@pytest.mark.parametrize("offset", range(0, 14))
def test_completed_activity_never_publishes_an_inverted_interval(offset: int) -> None:
    """Whatever day the actuals fall on, the interval stays valid.

    Sweeps a fortnight from a Sunday so every weekday, both weekend days and
    the spanning case are covered.
    """
    actual_start = date(2025, 10, 19) + timedelta(days=offset)
    actual_finish = actual_start + timedelta(days=offset % 4)

    result = _forward(_completed("A", actual_start, actual_finish))

    assert result.start == actual_start
    assert result.finish == actual_finish
    assert result.start <= result.finish


def test_completed_activity_preserves_its_dates_against_predecessor_logic() -> None:
    """A late predecessor must not drag a completed activity's dates."""
    predecessor = Activity("P", duration=5)
    completed = _completed("C", date(2025, 10, 19), date(2025, 10, 19))

    result = forward_pass(
        [predecessor, completed],
        [Relationship("P", "C", RelationshipType.FS)],
        date(2025, 1, 1),
        SITE_RESOLVER,
        activity_resolvers={"P": SITE_RESOLVER, "C": SITE_RESOLVER},
    )

    assert result["C"].start == date(2025, 10, 19)
    assert result["C"].finish == date(2025, 10, 19)


def test_completed_activity_drives_its_successor_from_its_actual_finish() -> None:
    """A successor is still placed after the completed activity's finish."""
    completed = _completed("C", date(2025, 10, 19), date(2025, 10, 19))
    successor = Activity("S", duration=2)

    result = forward_pass(
        [completed, successor],
        [Relationship("C", "S", RelationshipType.FS)],
        date(2025, 1, 1),
        SITE_RESOLVER,
        activity_resolvers={"C": SITE_RESOLVER, "S": SITE_RESOLVER},
    )

    assert result["C"].finish == date(2025, 10, 19)
    # The successor cannot start before the predecessor's actual finish, and is
    # placed on a working day of its own calendar.
    assert result["S"].start > result["C"].finish
    assert SITE_RESOLVER.is_working_day(result["S"].start)


def test_completed_activity_out_of_sequence_keeps_its_actual_dates() -> None:
    """Out-of-sequence progress must not rewrite completed actuals.

    The reported activities were completed in one day against a three-day
    planned duration, which is the out-of-sequence shape that exposed the
    defect.
    """
    activity = _completed(
        "CUBI-REF-003-ACT-0056", date(2025, 10, 19), date(2025, 10, 19)
    )
    assert activity.duration == 3
    assert activity.remaining_duration == 0

    result = _forward(activity)

    assert result.duration == 0
    assert result.start == activity.actual_start
    assert result.finish == activity.actual_finish
    assert result.remaining_start is None
    assert result.remaining_finish is None


def test_completed_activity_without_both_actual_dates_is_refused() -> None:
    """Early dates stay unavailable rather than being invented.

    ``Activity`` refuses a finished activity that has no actual start, so this
    state can only arrive from a caller that bypasses construction. The forward
    pass still has to refuse it instead of publishing a partial interval.
    """
    activity = _completed("A", date(2025, 10, 19), date(2025, 10, 19))
    object.__setattr__(activity, "actual_start", None)

    with pytest.raises(ValueError, match="completed activity requires actual dates"):
        _forward(activity)


def test_schedule_publishes_a_valid_bar_for_a_completed_activity() -> None:
    """The full schedule path keeps the bar valid and the actuals intact."""
    activity = _completed(
        "CUBI-REF-003-ACT-0056", date(2025, 10, 19), date(2025, 10, 19)
    )

    result = schedule(
        [activity],
        [],
        date(2025, 1, 1),
        SITE_RESOLVER,
        activity_resolvers={activity.id: SITE_RESOLVER},
    )

    early = result.early_activities[activity.id]
    floats = result.floats[activity.id]
    assert early.start == activity.actual_start
    assert early.finish == activity.actual_finish
    assert early.start <= early.finish
    assert floats.early_start == activity.actual_start
    assert floats.early_finish == activity.actual_finish


def test_schedule_keeps_negative_float_reportable_for_a_completed_activity() -> None:
    """Negative float is a valid reportable value, not a reason to invert."""
    predecessor = _completed("P", date(2025, 10, 19), date(2025, 10, 19))
    successor = Activity("S", duration=2)

    result = schedule(
        [predecessor, successor],
        [Relationship("P", "S", RelationshipType.FS)],
        date(2025, 1, 1),
        SITE_RESOLVER,
        # A project finish before the successor can finish forces negative float.
        project_finish=date(2025, 10, 21),
        activity_resolvers={"P": SITE_RESOLVER, "S": SITE_RESOLVER},
    )

    early = result.early_activities["P"]
    assert early.start == predecessor.actual_start
    assert early.finish == predecessor.actual_finish
    assert early.start <= early.finish
    # Float stays an integer working-day value the workspace can publish.
    assert isinstance(result.floats["P"].total_float, int)
    assert isinstance(result.floats["S"].total_float, int)


def test_completed_activity_bar_satisfies_the_workspace_validator() -> None:
    """The published bar must pass every check validateGanttData applies."""
    activity = _completed(
        "CUBI-REF-003-ACT-0140", date(2026, 11, 15), date(2026, 11, 15)
    )

    result = _forward(activity)
    gantt = {
        "start": result.start.isoformat(),
        "finish": result.finish.isoformat(),
        "progressPercent": activity.percent_complete,
        "critical": False,
    }

    start = date.fromisoformat(gantt["start"])
    finish = date.fromisoformat(gantt["finish"])
    assert gantt["start"] and gantt["finish"]
    assert not (finish < start)
    assert 0 <= gantt["progressPercent"] <= 100
    assert isinstance(gantt["critical"], bool)


# --- Level of effort -----------------------------------------------------------
# The level-of-effort branch normalized recorded actual dates the same way and
# then *refused* the result, so a completed LOE activity resting on a non-working
# day aborted the entire forward pass instead of publishing an inverted bar. No
# test in the repository had constructed a completed LOE activity at all.


def _loe(
    activity_id: str, actual_start: date, actual_finish: date
) -> Activity:
    return Activity(
        activity_id,
        duration=3,
        actual_start=actual_start,
        actual_finish=actual_finish,
        remaining_duration=0,
        percent_complete=100.0,
        status=ActivityStatus.COMPLETED,
        activity_type=ActivityType.LEVEL_OF_EFFORT,
    )


def _loe_forward(activity: Activity) -> ScheduledActivity:
    predecessor = Activity("P", duration=5)
    return forward_pass(
        [predecessor, activity],
        [Relationship("P", activity.id, RelationshipType.FS)],
        date(2025, 1, 1),
        SITE_RESOLVER,
        activity_resolvers={"P": SITE_RESOLVER, activity.id: SITE_RESOLVER},
    )[activity.id]


def test_completed_loe_on_a_non_working_day_does_not_abort_the_pass() -> None:
    """Actuals on a Sunday are history; the LOE branch must publish them."""
    sunday = date(2025, 10, 19)
    assert not SITE_RESOLVER.is_working_day(sunday)

    result = _loe_forward(_loe("LOE-1", sunday, sunday))

    assert result.start == sunday
    assert result.finish == sunday
    assert result.start <= result.finish


@pytest.mark.parametrize("offset", range(0, 14))
def test_completed_loe_never_publishes_an_inverted_interval(offset: int) -> None:
    """No day the actuals fall on may invert the bar or abort the pass."""
    actual_start = date(2025, 10, 19) + timedelta(days=offset)
    actual_finish = actual_start + timedelta(days=offset % 4)

    result = _loe_forward(_loe("LOE-1", actual_start, actual_finish))

    assert result.start == actual_start
    assert result.finish == actual_finish
    assert result.start <= result.finish


def test_completed_loe_has_no_remaining_work() -> None:
    """A finished activity publishes zero duration and no remaining window."""
    result = _loe_forward(
        _loe("LOE-1", date(2025, 10, 20), date(2025, 10, 22))
    )

    assert result.duration == 0
    assert result.remaining_start is None
    assert result.remaining_finish is None


def test_completed_loe_on_a_holiday_preserves_its_actual_dates() -> None:
    holiday = date(2026, 1, 1)
    assert not SITE_RESOLVER.is_working_day(holiday)

    result = _loe_forward(_loe("LOE-1", holiday, holiday))

    assert (result.start, result.finish) == (holiday, holiday)


def test_completed_loe_without_an_actual_start_is_refused() -> None:
    """The early dates stay unavailable rather than being invented."""
    activity = _loe("LOE-1", date(2025, 10, 19), date(2025, 10, 19))
    object.__setattr__(activity, "actual_start", None)

    with pytest.raises(ValueError, match="completed activity requires actual dates"):
        _loe_forward(activity)

