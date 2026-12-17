"""PRO-001: what Tools > Update Progress computes, from the Help v26 wording.

Each test names the sentence it answers. Help G57535-02 gives the effects of Apply in Ch.14
"Update Progress dialog box" (printed "Page 181 of 187" and "Page 182 of 187") and the promise
behind the scope in Ch.6 (printed "Page 13 of 61" and "Page 18 of 61"), and the numbers here are
those sentences read literally, not a CUBI invention.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import ActivityMaster
from construction_pm.apply_actuals import (
    RECALCULATE_ALWAYS,
    RECALCULATE_BY_DURATION_TYPE,
    CalendarDayCounter,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_resource_assignment_repository import P6ResourceAssignment
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatus,
    ActivityStatusCode,
    PercentCompleteType,
)
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.update_progress import (
    FORMULA_ACTUAL_DURATION_FROM_ORIGINAL,
    FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH,
    FORMULA_ACTUAL_START_FROM_PLANNED_START,
    FORMULA_ACTUAL_UNITS_FROM_AT_COMPLETE,
    FORMULA_REMAINING_FROM_EARLY_FINISH,
    FORMULA_REMAINING_UNITS_FOR_NEW_DATA_DATE,
    FORMULAS,
    LIMIT_ACTIVITY_FINISHED,
    LIMIT_AT_COMPLETE_UNITS_MISSING,
    LIMIT_CALENDAR_UNBOUND,
    LIMIT_NEW_DATE_NOT_FORWARD,
    LIMIT_SCHEDULE_FACTS_MISSING,
    LIMIT_SCOPE_EMPTY,
    LIMIT_ACTUAL_DURATION_NOT_STORED,
    P6_UPDATE_PROGRESS_CONTRACT,
    RATIO_FROM_DURATION_PERCENT,
    RATIO_FROM_UNITS_PERCENT,
    RATIO_FROM_UNITS_RATIO,
    SCOPE_ALL_HIGHLIGHTED,
    SCOPE_SELECTED,
    UpdateProgressError,
    ActivityScheduleFacts,
    activity_with_target,
    assignment_targets,
    build_plan,
    ratio_for_activity,
    select_scope,
    target_for_activity,
    validate_request,
)

SCOPE = BackendScope("tenant-1", "project-1", 7)
NEW_DATA_DATE = date(2026, 1, 31)
CURRENT_DATA_DATE = date(2026, 1, 15)


def activity(
    *,
    activity_id: str = "A100",
    duration_type: ActivityDurationType = ActivityDurationType.FIXED_UNITS,
    remaining_duration: int | None = 10,
    original_duration: int | None = 20,
    actual_start: date | None = None,
    actual_finish: date | None = None,
    planned_finish: date | None = None,
    percent_complete: float | None = None,
    percent_complete_type: PercentCompleteType = PercentCompleteType.DURATION,
    status: ActivityStatus = ActivityStatus.NOT_STARTED,
) -> ActivityMaster:
    return ActivityMaster(
        scope=SCOPE,
        activity_id=activity_id,
        name=f"activity {activity_id}",
        duration_value=Decimal(original_duration or 10),
        duration_unit=DurationUnit.WORKING_DAY,
        duration_type=duration_type,
        remaining_duration=remaining_duration,
        original_duration=original_duration,
        actual_start=actual_start,
        actual_finish=actual_finish,
        planned_finish=planned_finish,
        percent_complete=percent_complete,
        percent_complete_type=percent_complete_type,
        status=status,
        status_code=ActivityStatusCode.PLANNED,
    )


def facts(
    *,
    planned_start: date | None = date(2026, 1, 5),
    early_finish: date | None = date(2026, 2, 5),
    planned_finish: date | None = None,
    source: str = "schedule-query",
) -> ActivityScheduleFacts:
    return ActivityScheduleFacts(
        planned_start=planned_start,
        early_finish=early_finish,
        planned_finish=planned_finish,
        source=source,
    )


def assignment(
    assignment_id: str,
    *,
    activity_id: str = "A100",
    actual_units: str | None = None,
    remaining_units: str | None = None,
    units: str | None = None,
) -> P6ResourceAssignment:
    return P6ResourceAssignment(
        scope=SCOPE,
        assignment_id=assignment_id,
        activity_id=activity_id,
        resource_id=assignment_id.lower(),
        actual_units=None if actual_units is None else Decimal(actual_units),
        remaining_units=None if remaining_units is None else Decimal(remaining_units),
        units=None if units is None else Decimal(units),
    )


class WeekdayCounter:
    """A bound calendar: five working days in a seven-day stretch."""

    def __init__(self) -> None:
        self.calls: list[tuple[object, object]] = []

    def working_days_between(self, start: object, finish: object) -> int:
        self.calls.append((start, finish))
        assert isinstance(start, date) and isinstance(finish, date)
        return max(0, ((finish - start).days // 7) * 5)


# ------------------------------------------------------- Ch.14 bullet: Actual Start


def test_bullet_one_applies_planned_start_when_it_precedes_the_new_data_date() -> None:
    """Ch.14: "If Planned Start is earlier than the New Data Date, P6 Professional applies the
    Planned Start date to the Actual Start field." verbatim."""

    row = target_for_activity(
        activity(),
        facts=facts(planned_start=date(2026, 1, 5)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["actual_start"] == "2026-01-05"
    assert FORMULA_ACTUAL_START_FROM_PLANNED_START in row.formulas


def test_bullet_one_does_not_overwrite_an_actual_start_already_in_place() -> None:
    """The sentence is conditional on the field being empty in practice; a real start wins."""

    row = target_for_activity(
        activity(actual_start=date(2026, 1, 2)),
        facts=facts(planned_start=date(2026, 1, 5)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["actual_start"] == "2026-01-02"
    assert FORMULA_ACTUAL_START_FROM_PLANNED_START not in row.formulas


def test_bullet_one_leaves_a_planned_start_after_the_new_date_alone() -> None:
    row = target_for_activity(
        activity(),
        facts=facts(planned_start=date(2026, 2, 10), early_finish=date(2026, 2, 20)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["actual_start"] is None
    assert FORMULA_ACTUAL_START_FROM_PLANNED_START not in row.formulas


# ------------------------------------------- Ch.14 bullets: Remaining / Actual Duration


def test_bullet_two_measures_remaining_duration_from_early_finish_minus_the_new_date() -> None:
    """Ch.14: "Remaining Duration … Early Finish - New Data Date"."""

    row = target_for_activity(
        activity(),
        facts=facts(early_finish=date(2026, 2, 5)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["remaining_duration"] == 5
    assert row.day_basis == "calendar_days"
    assert FORMULA_REMAINING_FROM_EARLY_FINISH in row.formulas
    assert LIMIT_CALENDAR_UNBOUND in row.limitations


def test_bullet_two_counts_working_days_when_a_calendar_is_bound() -> None:
    counter = WeekdayCounter()
    row = target_for_activity(
        activity(),
        facts=facts(early_finish=date(2026, 2, 5)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
        counter=CalendarDayCounter(counter),
    )
    assert row.day_basis == "working_days"
    assert row.after["remaining_duration"] == 1
    assert LIMIT_CALENDAR_UNBOUND not in row.limitations
    assert counter.calls == [(NEW_DATA_DATE, date(2026, 2, 5))]


def test_bullet_two_reports_actual_duration_as_original_minus_remaining() -> None:
    """Ch.14: "Actual Duration = Original Duration - Remaining Duration"."""

    row = target_for_activity(
        activity(original_duration=20),
        facts=facts(early_finish=date(2026, 2, 5)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["actual_duration"] == 15
    assert FORMULA_ACTUAL_DURATION_FROM_ORIGINAL in row.formulas
    assert LIMIT_ACTUAL_DURATION_NOT_STORED in row.limitations


def test_an_early_finish_before_the_new_date_leaves_no_remaining_duration() -> None:
    row = target_for_activity(
        activity(remaining_duration=4),
        facts=facts(early_finish=date(2026, 1, 20)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["remaining_duration"] == 0
    assert row.after["actual_duration"] == 20


# --------------------------------------------------------- Ch.14 bullet: Actual Units


def test_bullet_three_multiplies_the_percent_by_at_complete_units() -> None:
    """Ch.14: "Actual Units … Units Percent Complete x At Complete Units", and the Units tab:
    "At Complete Units(or Cost) = Actual Units(or Cost) + Remaining Units(or Cost)"."""

    row = target_for_activity(
        activity(percent_complete=40, percent_complete_type=PercentCompleteType.UNITS),
        facts=facts(),
        assignments=[assignment("RA1", actual_units="6", remaining_units="14")],
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.ratio_basis == RATIO_FROM_UNITS_PERCENT
    assert row.at_complete_units == Decimal("20")
    assert row.assignments[0].target_actual_units == Decimal("8.0")
    assert FORMULA_ACTUAL_UNITS_FROM_AT_COMPLETE in tuple(
        formula for a in row.assignments for formula in a.formulas
    )


def test_remaining_units_follow_the_new_data_date() -> None:
    """Ch.6, printed "Page 18 of 61": "… and update the remaining units according to the new
    data date." At Complete Units is a closed total, so what is not actual is remaining."""

    row = target_for_activity(
        activity(percent_complete=40, percent_complete_type=PercentCompleteType.UNITS),
        facts=facts(),
        assignments=[assignment("RA1", actual_units="6", remaining_units="14")],
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.assignments[0].target_remaining_units == Decimal("12.0")
    assert FORMULA_REMAINING_UNITS_FOR_NEW_DATA_DATE in row.assignments[0].formulas
    assert assignment_targets(row) == [
        {
            "assignment_id": "RA1",
            "actual_units": "8",
            "remaining_units": "12",
        }
    ]


def test_a_duration_percent_is_named_as_a_duration_percent() -> None:
    """Help names "Units Percent Complete"; CUBI stores one percent whose type decides its
    meaning, so the basis is reported instead of the label being moved."""

    row = target_for_activity(
        activity(percent_complete=50, percent_complete_type=PercentCompleteType.DURATION),
        facts=facts(),
        assignments=[assignment("RA1", actual_units="0", remaining_units="10")],
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.ratio_basis == RATIO_FROM_DURATION_PERCENT
    assert row.assignments[0].target_actual_units == Decimal("5.0")


def test_with_no_percent_the_stored_units_ratio_is_the_operand() -> None:
    basis, ratio = ratio_for_activity(
        activity(percent_complete=None),
        at_complete=Decimal("20"),
        actual_units=Decimal("5"),
    )
    assert basis == RATIO_FROM_UNITS_RATIO
    assert ratio == Decimal("0.25")


def test_an_activity_without_assignments_says_the_operand_is_missing() -> None:
    row = target_for_activity(
        activity(percent_complete=40),
        facts=facts(),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert LIMIT_AT_COMPLETE_UNITS_MISSING in row.limitations
    assert assignment_targets(row) == []


# --------------------------------------------------------- Ch.14 bullet: Actual Finish


def test_bullet_four_applies_planned_finish_when_it_precedes_the_new_data_date() -> None:
    """Ch.14: "If Planned Finish is earlier than the New Data Date, P6 Professional applies the
    Planned Finish date to the Actual Finish field." verbatim."""

    row = target_for_activity(
        activity(planned_finish=date(2026, 1, 20)),
        facts=facts(planned_finish=date(2026, 1, 20), early_finish=date(2026, 1, 25)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["actual_finish"] == "2026-01-20"
    assert FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH in row.formulas


def test_bullet_four_does_not_finish_a_row_planned_past_the_new_date() -> None:
    row = target_for_activity(
        activity(planned_finish=date(2026, 2, 20)),
        facts=facts(planned_finish=date(2026, 2, 20), early_finish=date(2026, 2, 20)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.after["actual_finish"] is None
    assert FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH not in row.formulas


def test_a_completed_activity_keeps_its_remaining_duration_and_says_why() -> None:
    row = target_for_activity(
        activity(status=ActivityStatus.COMPLETED, remaining_duration=3),
        facts=facts(early_finish=date(2026, 2, 5)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert LIMIT_ACTIVITY_FINISHED in row.limitations
    assert row.after["remaining_duration"] == 3
    assert FORMULA_REMAINING_FROM_EARLY_FINISH not in row.formulas


# ------------------------------------------------ the dialog's recalculate switch


def test_always_recalculate_treats_every_activity_as_fixed_units() -> None:
    """Ch.14: "If you choose to always recalculate, all activities are treated as Fixed Units and
    Fixed Units/Time." The switch therefore has to be visible per row, not only per request."""

    duration_driven = activity(
        duration_type=ActivityDurationType.FIXED_DURATION_UNITS
    )
    by_type = target_for_activity(
        duration_driven,
        facts=facts(),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    always = target_for_activity(
        duration_driven,
        facts=facts(),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_ALWAYS,
    )
    assert by_type.treated_as_units is False
    assert always.treated_as_units is True


# ------------------------------------------------- Ch.6: the spotlighted candidate set


def test_the_spotlight_window_selects_rows_reaching_across_the_gap() -> None:
    """Ch.6: Progress Spotlight highlights "the activities that fall between the last data date
    and the new data date"."""

    inside = activity(activity_id="A100")
    later = activity(activity_id="A200")
    past = activity(activity_id="A300")
    taken, refused = select_scope(
        [inside, later, past],
        {
            "A100": facts(planned_start=date(2026, 1, 10), early_finish=date(2026, 2, 1)),
            "A200": facts(planned_start=date(2026, 2, 10), early_finish=date(2026, 2, 20)),
            "A300": facts(planned_start=date(2025, 12, 1), early_finish=date(2026, 1, 2)),
        },
        current_data_date=CURRENT_DATA_DATE,
        new_data_date=NEW_DATA_DATE,
        scope_mode=SCOPE_ALL_HIGHLIGHTED,
        selected_ids=None,
    )
    assert [item[0].activity_id for item in taken] == ["A100"]
    assert dict(refused) == {
        "A200": "UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE",
        "A300": "UPDATE_PROGRESS_FINISHED_BEFORE_DATA_DATE",
    }


def test_a_row_without_schedule_facts_is_refused_rather_than_guessed() -> None:
    """ActivityMaster has no planned_start and no early_finish column, so a row the schedule
    query cannot speak for is reported, not filled in from the master."""

    taken, refused = select_scope(
        [activity(activity_id="A900")],
        {},
        current_data_date=CURRENT_DATA_DATE,
        new_data_date=NEW_DATA_DATE,
        scope_mode=SCOPE_ALL_HIGHLIGHTED,
        selected_ids=None,
    )
    assert taken == []
    assert refused == [("A900", LIMIT_SCHEDULE_FACTS_MISSING)]


def test_selected_scope_keeps_the_clients_order_and_names_an_unknown_id() -> None:
    first = activity(activity_id="A200")
    second = activity(activity_id="A100")
    taken, refused = select_scope(
        [second, first],
        {},
        current_data_date=CURRENT_DATA_DATE,
        new_data_date=NEW_DATA_DATE,
        scope_mode=SCOPE_SELECTED,
        selected_ids=["A200", "A100", "A777"],
    )
    assert [item[0].activity_id for item in taken] == ["A200", "A100"]
    assert refused == [("A777", "UPDATE_PROGRESS_ACTIVITY_NOT_FOUND")]


def test_an_empty_scope_is_refused_not_reported_as_success() -> None:
    with pytest.raises(UpdateProgressError) as exc:
        select_scope(
            [],
            {},
            current_data_date=CURRENT_DATA_DATE,
            new_data_date=NEW_DATA_DATE,
            scope_mode=SCOPE_SELECTED,
            selected_ids=[],
        )
    assert exc.value.code == LIMIT_SCOPE_EMPTY


# ---------------------------------------------------------- the dialog's own preconditions


def test_the_data_date_must_move_forward() -> None:
    with pytest.raises(UpdateProgressError) as exc:
        validate_request(
            current_data_date=CURRENT_DATA_DATE,
            new_data_date=date(2026, 1, 15),
            recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
            scope_mode=SCOPE_ALL_HIGHLIGHTED,
        )
    assert exc.value.code == LIMIT_NEW_DATE_NOT_FORWARD


def test_an_unknown_recalculate_mode_is_refused_rather_than_defaulted() -> None:
    with pytest.raises(UpdateProgressError) as exc:
        validate_request(
            current_data_date=CURRENT_DATA_DATE,
            new_data_date=NEW_DATA_DATE,
            recalculate_mode="sometimes",
            scope_mode=SCOPE_ALL_HIGHLIGHTED,
        )
    assert exc.value.code == "UPDATE_PROGRESS_RECALCULATE_MODE_INVALID"


# ------------------------------------------------------------------ plan and write shape


def test_the_row_the_plan_promises_is_the_row_the_progress_api_would_save() -> None:
    """Every bulk change still goes through ``P6ActivityProgressAPI.update`` one activity at a
    time, so the DTO the plan produces has to carry exactly the promised stored fields."""

    plan = build_plan(
        activities=[
            activity(
                planned_finish=date(2026, 1, 20),
                percent_complete=40,
                percent_complete_type=PercentCompleteType.UNITS,
            )
        ],
        facts_by_id={"A100": facts(planned_finish=date(2026, 1, 20))},
        assignments_by_activity={
            "A100": [assignment("RA1", actual_units="0", remaining_units="20")]
        },
        current_data_date=CURRENT_DATA_DATE,
        new_data_date=NEW_DATA_DATE,
    )
    row = plan.rows[0]
    saved = activity_with_target(row, activity(planned_finish=date(2026, 1, 20)))
    assert saved.actual_start == date(2026, 1, 5)
    assert saved.actual_finish == date(2026, 1, 20)
    assert saved.remaining_duration == 5
    assert plan.rows[0].assignments[0].target_actual_units == Decimal("8.0")


def test_an_unchanged_row_yields_the_row_it_read() -> None:
    original = activity(
        actual_start=date(2026, 1, 5),
        actual_finish=date(2026, 1, 20),
        remaining_duration=5,
        planned_finish=date(2026, 1, 20),
    )
    row = target_for_activity(
        original,
        facts=facts(planned_finish=date(2026, 1, 20), early_finish=date(2026, 2, 5)),
        new_data_date=NEW_DATA_DATE,
        recalculate_mode=RECALCULATE_BY_DURATION_TYPE,
    )
    assert row.changed is False
    assert activity_with_target(row, original) is original


def test_the_plan_hash_covers_the_promised_rows() -> None:
    kwargs = dict(
        activities=[activity()],
        facts_by_id={"A100": facts()},
        current_data_date=CURRENT_DATA_DATE,
        new_data_date=NEW_DATA_DATE,
    )
    first = build_plan(**kwargs).content_sha256()  # type: ignore[arg-type]
    second = build_plan(**kwargs).content_sha256()  # type: ignore[arg-type]
    moved = build_plan(  # type: ignore[arg-type]
        **{**kwargs, "facts_by_id": {"A100": facts(early_finish=date(2026, 2, 12))}}
    )
    assert first == second
    assert moved.content_sha256() != first


def test_the_plan_names_every_formula_and_reports_its_counts() -> None:
    plan = build_plan(
        activities=[activity(percent_complete=40, percent_complete_type=PercentCompleteType.UNITS)],
        facts_by_id={"A100": facts(planned_finish=date(2026, 1, 20))},
        assignments_by_activity={"A100": [assignment("RA1", actual_units="0", remaining_units="20")]},
        current_data_date=CURRENT_DATA_DATE,
        new_data_date=NEW_DATA_DATE,
    )
    payload = plan.to_payload()
    assert payload["kind"] == "p6_update_progress_plan"
    assert payload["contract"] == P6_UPDATE_PROGRESS_CONTRACT
    assert payload["formula_names"] == list(FORMULAS)
    assert payload["counts"] == {"considered": 1, "in_scope": 1, "changed": 1, "refused": 0}
    assert payload["totals"]["days_moved"] == 16
    assert payload["totals"]["actual_starts_written"] == 1
    assert payload["totals"]["actual_finishes_written"] == 1
    assert payload["totals"]["units_recomputed"] == 1
    assert set(payload["rows"][0]["formulas"]) <= set(FORMULAS)
