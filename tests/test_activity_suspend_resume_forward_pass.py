"""PRO-004: the scheduling consequence Help attaches to a recorded interruption.

Help anchors (docs/reference/help/engineering-v26/pages.txt):
* Activity field dictionary, printed p.4 of 68 — "The amount of time an activity's progress is
  suspended is considered nonworktime based on activity and resource calendar definitions." and
  "When you enter a suspend date, the activity is suspended at the beginning of the specified day."
* *Manually Planning Future Period Assignments* FAQ, printed p.45 of 68 — "any work that is planned to
  occur during the suspend time is pushed out to the resume date".

The forward pass therefore treats the working days in ``[suspend_date, resume_date)`` as unavailable to
that activity's remaining work. Everything here is asserted on a plain Monday-to-Friday calendar.
"""

from datetime import date

from construction_pm.scheduling.activity import Activity
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.forward_pass import forward_pass
from construction_pm.scheduling.relationships import Relationship

MON = date(2026, 11, 2)
TUE = date(2026, 11, 3)
THU = date(2026, 11, 5)
FRI = date(2026, 11, 6)
NEXT_MON = date(2026, 11, 9)
NEXT_TUE = date(2026, 11, 10)

RESOLVER = WorkingTimeResolver(WorkingCalendar())


def _schedule(activity: Activity, *, data_date: date = TUE):
    return forward_pass(
        [activity],
        [],
        project_start=MON,
        resolver=RESOLVER,
        data_date=data_date,
    )


def test_activity_without_an_interruption_keeps_its_unsplit_placement() -> None:
    plain = Activity("A", duration=5, actual_start=MON, remaining_duration=5)
    result = _schedule(plain)
    assert result["A"].remaining_start == TUE
    assert result["A"].finish == NEXT_MON


def test_work_fitting_before_the_stop_is_not_moved() -> None:
    # Three remaining working days from Tue are Tue/Wed/Thu, which end on the day before the stop.
    activity = Activity(
        "A",
        duration=5,
        actual_start=MON,
        remaining_duration=3,
        suspend_date=FRI,
        resume_date=NEXT_MON,
    )
    result = _schedule(activity)
    assert result["A"].remaining_start == TUE
    assert result["A"].finish == THU


def test_remaining_work_spanning_the_stop_continues_from_the_resume_day() -> None:
    # Tue/Wed/Thu are available (three working days); the last two of the five move out to Mon/Tue.
    activity = Activity(
        "A",
        duration=5,
        actual_start=MON,
        remaining_duration=5,
        suspend_date=FRI,
        resume_date=NEXT_MON,
    )
    result = _schedule(activity)
    assert result["A"].remaining_start == TUE
    assert result["A"].finish == NEXT_TUE
    # Tue 3 + 5 working days without the interruption would land on Mon 9: exactly the one
    # suspended working day (Fri 6) is lost, which is Help's nonworktime statement.
    uninterrupted = _schedule(
        Activity("A", duration=5, actual_start=MON, remaining_duration=5)
    )
    assert RESOLVER.working_days_between(
        uninterrupted["A"].finish, result["A"].finish
    ) == 1


def test_remaining_work_already_inside_the_window_moves_whole_to_the_resume_day() -> None:
    # A data date past the suspend day puts remaining work inside the interruption.
    activity = Activity(
        "A",
        duration=5,
        actual_start=MON,
        remaining_duration=3,
        suspend_date=THU,
        resume_date=NEXT_MON,
    )
    result = _schedule(activity, data_date=FRI)
    assert result["A"].remaining_start == NEXT_MON
    assert result["A"].finish == date(2026, 11, 11)


def test_a_window_ended_before_the_data_date_changes_nothing() -> None:
    activity = Activity(
        "A",
        duration=3,
        actual_start=MON,
        remaining_duration=3,
        suspend_date=TUE,
        resume_date=THU,
    )
    result = _schedule(activity, data_date=NEXT_MON)
    assert result["A"].remaining_start == NEXT_MON
    assert result["A"].finish == date(2026, 11, 11)


def test_the_push_out_propagates_through_network_logic() -> None:
    suspended = Activity(
        "A",
        duration=5,
        actual_start=MON,
        remaining_duration=5,
        suspend_date=FRI,
        resume_date=NEXT_MON,
    )
    successor = Activity("B", duration=1)
    moved = forward_pass(
        [suspended, successor],
        [Relationship("A", "B")],
        project_start=MON,
        resolver=RESOLVER,
        data_date=TUE,
    )
    plain = forward_pass(
        [Activity("A", duration=5, actual_start=MON, remaining_duration=5), successor],
        [Relationship("A", "B")],
        project_start=MON,
        resolver=RESOLVER,
        data_date=TUE,
    )
    assert moved["A"].finish == NEXT_TUE
    assert plain["A"].finish == NEXT_MON
    assert moved["B"].start == date(2026, 11, 11)
    assert plain["B"].start == NEXT_TUE


def test_an_unbounded_interruption_is_not_invented_into_a_finish_date() -> None:
    # Help's consequence is stated against "the resume date". With no resume date the window has no
    # end, so no push-out target exists; the recorded suspend alone must not move the finish. That
    # gap is carried as a named divergence rather than a guessed rule.
    activity = Activity(
        "A", duration=5, actual_start=MON, remaining_duration=5, suspend_date=FRI
    )
    result = _schedule(activity)
    assert result["A"].finish == NEXT_MON
