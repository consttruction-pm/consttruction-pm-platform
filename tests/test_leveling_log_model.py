"""The leveling-log document contract (SCH-005).

Every assertion here is about a claim the reference product makes for the Level
Resources log file, read out of the committed G57535-02 text:

* the run's options and the conflicts it was given are recorded (Ch.6 index 301,
  printed "Page 39 of 61": "Mark the **Log to File** checkbox to record your leveling
  results in a log file"),
* an assignment that failed leveling is noted even when others succeeded (index 302,
  printed "Page 40 of 61"),
* the record describes movement and float, because leveling is bounded by total float
  and by "Preserve Minimum Float When Leveling" (index 301) and the priority list
  (index 300).

The module's central promise, which these tests exist to keep: a log can only be
*derived* from objects the leveling engine produces. Anything that looks like a
hand-authored verdict is refused.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from construction_pm.leveling_log import (
    DEFERRED_REASONS,
    FEASIBILITY_VERDICTS,
    LEVELING_LOG_CONTRACT,
    CapacityRecord,
    DeferredRecord,
    FeasibilityRecord,
    LevelingLog,
    LevelingLogError,
    LevelingOptionRecord,
    LevelingRunFacts,
    MoveRecord,
    PriorityRule,
    RunIdentity,
    conflicts_before_leveling,
    leveling_log_from_run,
    log_from_payload,
    residual_conflicts_after_leveling,
)
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.resource_leveling import (
    BackwardLevelingActivity,
    BackwardLevelingShift,
    LevelingActivity,
    LevelingPriority,
    LevelingShift,
    OverAllocation,
    ResourceCapacity,
    ResourceDemand,
    ResourceLevelingOptions,
    SortOrder,
)

SNAPSHOT_HASH = "a" * 64
RUN = "1" * 64


def run_identity(**overrides) -> RunIdentity:
    payload = {
        "snapshot_id": "S-LEVEL-1",
        "snapshot_hash": SNAPSHOT_HASH,
        "calculation_identity": "calc-identity-1",
        "calculation_run_identity": RUN,
        "project_revision": 7,
        "mode": "DATE_BASED",
    }
    payload.update(overrides)
    return RunIdentity(**payload)


def activities(*specs) -> tuple[LevelingActivity, ...]:
    return tuple(
        LevelingActivity(
            activity_id=activity_id,
            start=start,
            finish=finish,
            total_float=total_float,
            resource_demands=tuple(
                ResourceDemand(resource_id, period, Decimal(units))
                for resource_id, period, units in demands
            ),
        )
        for activity_id, start, finish, total_float, demands in specs
    )


def backward(rows):
    return tuple(
        BackwardLevelingActivity(
            activity_id=row.activity_id,
            early_start=row.start,
            early_finish=row.finish,
            late_start=row.start,
            late_finish=row.finish,
            resource_demands=row.resource_demands,
            total_float=row.total_float,
        )
        for row in rows
    )


def leveling_input(
    rows=None,
    *,
    capacities=None,
    options: ResourceLevelingOptions | None = None,
):
    rows = rows or activities(
        ("A", date(2026, 10, 19), date(2026, 10, 19), 4, (("R-1", date(2026, 10, 19), "8"),)),
        ("B", date(2026, 10, 19), date(2026, 10, 19), 0, (("R-1", date(2026, 10, 19), "8"),)),
    )
    capacities = capacities if capacities is not None else (
        ResourceCapacity("R-1", date(2026, 10, 19), Decimal("8"), "RC-1", "v1", "b" * 64),
        ResourceCapacity("R-1", date(2026, 10, 20), Decimal("8"), "RC-1", "v1", "b" * 64),
    )
    return SchedulerLevelingInput(
        forward_activities=rows,
        backward_activities=backward(rows),
        capacities=tuple(capacities),
        options=options or ResourceLevelingOptions(level_all_resources=True),
    )


def conflict(resource_id="R-1", period=date(2026, 10, 19), *, demand="16", capacity="8"):
    excess = Decimal(demand) - Decimal(capacity)
    return OverAllocation(
        resource_id, period, Decimal(demand), Decimal(capacity), Decimal(capacity), excess
    )


def build_log(**overrides):
    kwargs = {
        "log_id": "ll-" + "c" * 16,
        "run": run_identity(),
        "leveling_input": leveling_input(),
        "forward_shifts": (
            LevelingShift("B", 1, date(2026, 10, 20), date(2026, 10, 20), 1, 0),
        ),
        "conflicts_before": (conflict(),),
    }
    kwargs.update(overrides)
    return leveling_log_from_run(**kwargs)


# ------------------------------------------------------------- run identity


def test_a_run_identity_is_the_snapshot_the_log_belongs_to():
    run = run_identity()
    assert run.as_dict()["calculation_run_identity"] == RUN
    assert run.as_dict()["evaluated_at"] is None
    for field in ("snapshot_id", "snapshot_hash", "calculation_identity", "calculation_run_identity"):
        with pytest.raises(LevelingLogError) as refused:
            run_identity(**{field: "  "})
        assert refused.value.code == "LEVELING_LOG_RUN_IDENTITY", field
    with pytest.raises(LevelingLogError) as refused:
        run_identity(mode="WEEKLY")
    assert refused.value.code == "LEVELING_LOG_MODE"
    with pytest.raises(LevelingLogError) as refused:
        run_identity(project_revision=-1)
    assert refused.value.code == "LEVELING_LOG_PROJECT_REVISION"


# --------------------------------------------------------------- derivation


def test_the_log_is_derived_from_the_engine_objects_not_written_by_hand():
    log = build_log()
    assert log.run.calculation_run_identity == RUN
    assert log.options.level_all_resources is True
    assert [(item.resource_id, item.period, item.excess) for item in log.conflicts] == [
        ("R-1", "2026-10-19", "8")
    ]
    assert [(item.activity_id, item.direction, item.shift_working_days) for item in log.moves] == [
        ("B", "forward", 1)
    ]
    assert log.feasibility.verdict == "feasible"
    assert log.feasibility.conflict_count == 1
    assert log.feasibility.moved_activity_count == 1
    # The recorded excess is the engine's arithmetic, not a restatement of it.
    assert Decimal(log.conflicts[0].excess) == conflict().excess == Decimal("8")


def test_options_are_recorded_in_the_engine_terms_the_dialog_offers():
    options = ResourceLevelingOptions(
        level_all_resources=False,
        level_within_float=True,
        min_float_to_preserve=Decimal("2"),
        over_allocation_percentage=Decimal("10"),
        resource_ids=("R-1", "R-2"),
        priorities=(LevelingPriority("Total Float", SortOrder.ASCENDING),),
        preserve_scheduled_early_and_late_dates=False,
    )
    log = build_log(leveling_input=leveling_input(options=options))
    recorded = log.options.as_dict()
    assert recorded["level_all_resources"] is False
    assert recorded["level_within_float"] is True
    assert recorded["min_float_to_preserve"] == "2"
    assert recorded["over_allocation_percentage"] == "10"
    assert recorded["resource_ids"] == ["R-1", "R-2"]
    assert recorded["priorities"] == [{"field_name": "Total Float", "sort_order": "ASCENDING"}]
    assert recorded["preserve_scheduled_early_and_late_dates"] is False


def test_the_cross_project_threshold_never_records_a_source_it_cannot_name():
    with pytest.raises(LevelingLogError) as refused:
        LevelingOptionRecord(external_project_priority_limit=50)
    assert refused.value.code == "LEVELING_LOG_SOURCE_PROJECT_REQUIRED"
    record = LevelingOptionRecord(
        external_project_priority_limit=50, source_project_id="P-OTHER"
    )
    assert record.as_dict()["source_project_id"] == "P-OTHER"
    for bad in (-1, 101, True):
        with pytest.raises(LevelingLogError) as refused:
            LevelingOptionRecord(
                external_project_priority_limit=bad, source_project_id="P-OTHER"
            )
        assert refused.value.code == "LEVELING_LOG_EXTERNAL_PRIORITY_LIMIT", bad


def test_a_backward_pass_is_recorded_with_its_negative_offset_and_advance():
    log = build_log(
        forward_shifts=(),
        backward_shifts=(
            BackwardLevelingShift("A", -1, date(2026, 10, 18), date(2026, 10, 18), 1),
        ),
    )
    assert [(item.direction, item.shift_working_days, item.advanced_days) for item in log.moves] == [
        ("backward", -1, 1)
    ]
    assert log.feasibility.moved_activity_count == 1
    # A1 was the only activity left holding the resource, so it is the one noted.
    assert [item.activity_id for item in log.deferred] == []


def test_moves_are_recorded_both_ways_and_stay_ordered_by_direction():
    log = build_log(
        forward_shifts=(
            LevelingShift("B", 1, date(2026, 10, 20), date(2026, 10, 20), 1, 0),
        ),
        backward_shifts=(
            BackwardLevelingShift("A", -1, date(2026, 10, 18), date(2026, 10, 18), 1),
        ),
    )
    assert [item.direction for item in log.moves] == ["backward", "forward"]
    assert log.feasibility.moved_activity_count == 2


def test_a_forward_move_without_its_float_is_not_a_move_anyone_can_read():
    with pytest.raises(LevelingLogError) as refused:
        MoveRecord(
            activity_id="B",
            direction="forward",
            shift_working_days=1,
            new_start="2026-10-20",
            new_finish="2026-10-20",
        )
    assert refused.value.code == "LEVELING_LOG_MOVE_FLOAT_REQUIRED"
    with pytest.raises(LevelingLogError) as refused:
        MoveRecord(
            activity_id="B",
            direction="backward",
            shift_working_days=-1,
            new_start="2026-10-18",
            new_finish="2026-10-18",
            advanced_days=None,
        )
    assert refused.value.code == "LEVELING_LOG_MOVE_ADVANCE_REQUIRED"
    with pytest.raises(LevelingLogError) as refused:
        MoveRecord(
            activity_id="B",
            direction="sideways",
            shift_working_days=1,
            new_start="2026-10-20",
            new_finish="2026-10-20",
        )
    assert refused.value.code == "LEVELING_LOG_MOVE_DIRECTION"
    # The engine's own sign rule survives into the contract.
    with pytest.raises(LevelingLogError) as refused:
        MoveRecord(
            activity_id="B",
            direction="backward",
            shift_working_days=1,
            new_start="2026-10-18",
            new_finish="2026-10-18",
            advanced_days=1,
        )
    assert refused.value.code == "LEVELING_LOG_MOVE_DAYS"


def test_a_recorded_conflict_has_to_be_a_conflict():
    with pytest.raises(LevelingLogError) as refused:
        CapacityRecord(
            resource_id="R-1",
            period="2026-10-19",
            demand="8",
            base_capacity="8",
            effective_capacity="8",
            excess="0",
        )
    assert refused.value.code == "LEVELING_LOG_CAPACITY_NOT_OVER_ALLOCATED"
    with pytest.raises(LevelingLogError) as refused:
        CapacityRecord(
            resource_id="R-1",
            period="19 Oct 2026",
            demand="16",
            base_capacity="8",
            effective_capacity="8",
            excess="8",
        )
    assert refused.value.code == "LEVELING_LOG_CAPACITY_PERIOD"


# ---------------------------------------------------------------- deferrals


def test_a_conflict_the_run_cannot_resolve_is_noted_with_the_bound_that_caught_it():
    # B is the activity holding the overloaded day and it took no accepted shift.
    log = build_log(forward_shifts=())
    assert [(item.activity_id, item.reason, item.excess) for item in log.deferred] == [
        ("A", "no-accepted-shift", "8")
    ]
    assert log.feasibility.deferred_activity_count == 1
    assert log.feasibility.verdict == "feasible"

    within_float = build_log(
        forward_shifts=(),
        leveling_input=leveling_input(
            options=ResourceLevelingOptions(
                level_all_resources=True, level_within_float=True
            )
        ),
    )
    assert [item.reason for item in within_float.deferred] == ["float-limit"]

    preserved = build_log(
        forward_shifts=(),
        leveling_input=leveling_input(
            options=ResourceLevelingOptions(
                level_all_resources=True, min_float_to_preserve=Decimal("1")
            )
        ),
    )
    assert [item.reason for item in preserved.deferred] == ["float-limit"]


def test_a_resource_the_run_was_never_given_is_deferred_as_a_selection():
    rows = activities(
        ("A", date(2026, 10, 19), date(2026, 10, 19), 4, (("R-2", date(2026, 10, 19), "8"),)),
    )
    selected = leveling_input(
        rows,
        capacities=(
            ResourceCapacity("R-2", date(2026, 10, 19), Decimal("8"), "RC-1", "v1", "b" * 64),
        ),
        options=ResourceLevelingOptions(level_all_resources=False, resource_ids=("R-1",)),
    )
    log = leveling_log_from_run(
        log_id="ll-" + "d" * 16,
        run=run_identity(),
        leveling_input=selected,
        conflicts_before=(conflict("R-2"),),
    )
    assert [(item.resource_id, item.reason) for item in log.deferred] == [("R-2", "resource-selection")]
    assert log.feasibility.deferred_activity_count == 1
    with pytest.raises(LevelingLogError) as refused:
        DeferredRecord(
            activity_id="A",
            resource_id="R-2",
            period="2026-10-19",
            reason="gave-up",
            excess="8",
        )
    assert refused.value.code == "LEVELING_LOG_DEFERRED_REASON"
    assert set(DEFERRED_REASONS) == {"float-limit", "resource-selection", "no-accepted-shift"}


# ------------------------------------------------------------------ verdict


def test_residual_conflicts_decide_the_verdict_and_the_verdict_cannot_lie():
    log = build_log(residual_over_allocations=(conflict(),))
    assert log.feasibility.verdict == "over-allocated"
    assert [(item.period, item.resource_id) for item in log.feasibility.residual_over_allocations] == [
        ("2026-10-19", "R-1")
    ]
    # The failed assignment is noted by name as well as counted: index 302 promises
    # the assignment "is noted in the leveling report".
    assert [
        (item.activity_id, item.reason, item.still_over_allocated) for item in log.deferred
    ] == [("A", "no-accepted-shift", True)]
    assert log.feasibility.deferred_activity_count == 1
    with pytest.raises(LevelingLogError) as refused:
        DeferredRecord(
            activity_id="A",
            resource_id="R-1",
            period="2026-10-19",
            reason="no-accepted-shift",
            excess="8",
            still_over_allocated="yes",
        )
    assert refused.value.code == "LEVELING_LOG_DEFERRED_RESIDUAL"
    with pytest.raises(LevelingLogError) as refused:
        FeasibilityRecord(verdict="feasible", residual_over_allocations=(
            CapacityRecord("R-1", "2026-10-19", "16", "8", "8", "8"),))
    assert refused.value.code == "LEVELING_LOG_VERDICT_INCONSISTENT"
    with pytest.raises(LevelingLogError) as refused:
        FeasibilityRecord(verdict="over-allocated")
    assert refused.value.code == "LEVELING_LOG_VERDICT_INCONSISTENT"
    with pytest.raises(LevelingLogError) as refused:
        FeasibilityRecord(verdict="balanced")
    assert refused.value.code == "LEVELING_LOG_VERDICT"
    assert list(FEASIBILITY_VERDICTS) == ["feasible", "over-allocated", "no-capacity-data"]


def test_a_run_with_no_capacity_data_says_so_instead_of_claiming_feasibility():
    log = build_log(leveling_input=leveling_input(capacities=()), conflicts_before=())
    assert log.feasibility.verdict == "no-capacity-data"
    assert log.feasibility.feasible is False
    assert log.feasibility.resources_considered == 0


# ------------------------------------------------------------- determinism


def test_the_same_run_records_the_same_document_twice():
    first = build_log()
    second = build_log()
    assert first.canonical() == second.canonical()
    assert first.content_hash() == second.content_hash()
    assert first.log_id == second.log_id
    # A different run of the same options is a different document.
    moved = build_log(forward_shifts=())
    assert moved.content_hash() != first.content_hash()


def test_rows_are_stored_sorted_because_a_log_has_to_be_reproducible():
    unsorted_conflicts = (
        CapacityRecord("R-2", "2026-10-20", "16", "8", "8", "8"),
        CapacityRecord("R-1", "2026-10-19", "16", "8", "8", "8"),
    )
    with pytest.raises(LevelingLogError) as refused:
        LevelingLog(
            log_id="ll-" + "e" * 16,
            run=run_identity(),
            options=LevelingOptionRecord(level_all_resources=True),
            conflicts=unsorted_conflicts,
            feasibility=FeasibilityRecord(
                verdict="over-allocated", residual_over_allocations=unsorted_conflicts,
                conflict_count=2,
            ),
        )
    assert refused.value.code == "LEVELING_LOG_NOT_ORDERED"


def test_counts_have_to_agree_with_the_rows_they_summarise():
    log = build_log()
    base = log.feasibility.as_dict()
    fields = {
        "verdict": base["verdict"],
        "conflict_count": int(base["conflict_count"]),
        "moved_activity_count": int(base["moved_activity_count"]),
        "deferred_activity_count": int(base["deferred_activity_count"]),
        "resources_considered": int(base["resources_considered"]),
        "residual_over_allocations": tuple(
            CapacityRecord(
                item["resource_id"],
                item["period"],
                item["demand"],
                item["base_capacity"],
                item["effective_capacity"],
                item["excess"],
            )
            for item in base["residual_over_allocations"]
        ),
    }
    for field, value in (
        ("conflict_count", fields["conflict_count"] + 6),
        ("moved_activity_count", fields["moved_activity_count"] + 2),
        ("deferred_activity_count", fields["deferred_activity_count"] + 1),
    ):
        with pytest.raises(LevelingLogError) as refused:
            LevelingLog(
                log_id=log.log_id,
                run=log.run,
                options=log.options,
                conflicts=log.conflicts,
                moves=log.moves,
                deferred=log.deferred,
                feasibility=FeasibilityRecord(**{**fields, field: value}),
            )
        assert refused.value.code == "LEVELING_LOG_COUNT_MISMATCH", field
    with pytest.raises(LevelingLogError) as refused:
        LevelingLog(
            log_id=log.log_id,
            run=log.run,
            options=log.options,
            conflicts=log.conflicts,
        )
    assert refused.value.code == "LEVELING_LOG_FEASIBILITY_REQUIRED"


def test_a_log_id_is_a_derived_identifier_not_a_label():
    for bad in ("leveling-1", "ll-zzzzzzzzzzzz", "ll-short", ""):
        with pytest.raises(LevelingLogError) as refused:
            LevelingLog(
                log_id=bad,
                run=run_identity(),
                options=LevelingOptionRecord(),
                feasibility=FeasibilityRecord(verdict="feasible"),
            )
        assert refused.value.code == "LEVELING_LOG_ID", bad


# ------------------------------------------------------------- round-trip


def test_a_stored_document_rebuilds_the_same_log_and_rejects_anything_else():
    log = build_log()
    document = log.as_document()
    assert document["schema_version"] == LEVELING_LOG_CONTRACT
    assert log.canonical() == log_from_payload(document, log_id=log.log_id).canonical()

    tampered = dict(document)
    tampered["signed_by"] = "someone"
    with pytest.raises(LevelingLogError) as refused:
        log_from_payload(tampered, log_id=log.log_id)
    assert refused.value.code == "LEVELING_LOG_UNKNOWN_FIELD"

    wrong_version = dict(document, schema_version="p6-leveling-log.v0")
    with pytest.raises(LevelingLogError) as refused:
        log_from_payload(wrong_version, log_id=log.log_id)
    assert refused.value.code == "LEVELING_LOG_CONTRACT"

    # The scope columns are the register's, never the document's.
    for scope_field in ("tenant_id", "project_id", "logged_by"):
        assert scope_field not in document


def test_the_list_entry_is_a_verdict_not_the_whole_run():
    entry = build_log().as_entry()
    assert entry["verdict"] == "feasible"
    assert entry["conflict_count"] == 1
    assert entry["calculation_run_identity"] == RUN
    assert "moves" not in entry and "conflicts" not in entry


# ---------------------------------------------------- engine-mirroring scope


def test_conflicts_are_counted_with_the_engine_scope_not_a_second_opinion():
    rows = activities(
        (
            "A",
            date(2026, 10, 19),
            date(2026, 10, 19),
            4,
            (("R-1", date(2026, 10, 19), "8"), ("R-2", date(2026, 10, 19), "6")),
        ),
        (
            "B",
            date(2026, 10, 19),
            date(2026, 10, 19),
            0,
            (("R-1", date(2026, 10, 19), "8"), ("R-2", date(2026, 10, 19), "6")),
        ),
    )
    capacities = tuple(
        ResourceCapacity(resource_id, date(2026, 10, 19), Decimal(units), "RC-1", "v1", "b" * 64)
        for resource_id, units in (("R-1", "8"), ("R-2", "4"))
    )
    both = leveling_input(rows, capacities=capacities)
    assert [(item.resource_id, str(item.excess)) for item in conflicts_before_leveling(both)] == [
        ("R-1", "8"),
        ("R-2", "8"),
    ]
    # Cleared "Level All Resources" with R-1 chosen: R-2 stays the operator's problem,
    # and the log has to say the same thing the run was asked to fix.
    selected = leveling_input(
        rows,
        capacities=capacities,
        options=ResourceLevelingOptions(level_all_resources=False, resource_ids=("R-1",)),
    )
    assert [(item.resource_id, str(item.excess)) for item in conflicts_before_leveling(selected)] == [
        ("R-1", "8")
    ]
    # A selection naming a resource the ledger does not have is the engine's error to
    # raise, and the run still raises it; counting conflicts must not add a second one.
    unknown = leveling_input(
        rows,
        capacities=capacities,
        options=ResourceLevelingOptions(level_all_resources=False, resource_ids=("R-9",)),
    )
    assert conflicts_before_leveling(unknown) == ()


def test_residual_conflicts_are_measured_on_the_final_dates():
    from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver

    resolver = WorkingTimeResolver(WorkingCalendar())
    leveling = leveling_input()
    final = {
        "A": _Final(date(2026, 10, 19), date(2026, 10, 19)),
        # B moved one working day out, so the day it freed is no longer a conflict.
        "B": _Final(date(2026, 10, 20), date(2026, 10, 20)),
    }
    assert residual_conflicts_after_leveling(
        leveling, final_activities=final, resolver=resolver
    ) == ()
    still = {
        "A": _Final(date(2026, 10, 19), date(2026, 10, 19)),
        "B": _Final(date(2026, 10, 19), date(2026, 10, 19)),
    }
    residual = residual_conflicts_after_leveling(
        leveling, final_activities=still, resolver=resolver
    )
    assert [(item.resource_id, str(item.excess)) for item in residual] == [("R-1", "8")]


class _Final:
    """The two fields of a scheduled activity the demand rebasing reads."""

    def __init__(self, start: date, finish: date) -> None:
        self.start = start
        self.finish = finish


# ---------------------------------------------------------------- facts


def test_a_refused_run_has_to_say_why_it_was_refused():
    with pytest.raises(LevelingLogError) as refused:
        LevelingRunFacts(
            outcome="failed",
            snapshot_id="S-1",
            snapshot_hash=SNAPSHOT_HASH,
            calculation_identity="c-1",
            calculation_run_identity=RUN,
            project_id="P-1",
            project_revision=7,
            mode="DATE_BASED",
            leveling_input=leveling_input(),
        )
    assert refused.value.code == "LEVELING_LOG_ERROR_REQUIRED"
    facts = LevelingRunFacts(
        outcome="recorded",
        snapshot_id="S-1",
        snapshot_hash=SNAPSHOT_HASH,
        calculation_identity="c-1",
        calculation_run_identity=RUN,
        project_id="P-1",
        project_revision=7,
        mode="DATE_BASED",
        leveling_input=leveling_input(),
        forward_shifts=(),
    )
    assert facts.conflicts_before == ()
    with pytest.raises(LevelingLogError) as refused:
        LevelingRunFacts(
            outcome="recorded",
            snapshot_id="S-1",
            snapshot_hash=SNAPSHOT_HASH,
            calculation_identity="c-1",
            calculation_run_identity=RUN,
            project_id="P-1",
            project_revision=7,
            mode="DATE_BASED",
            leveling_input=leveling_input(),
            error="ResourceLevelingError",
        )
    assert refused.value.code == "LEVELING_LOG_ERROR_UNEXPECTED"
    with pytest.raises(LevelingLogError) as refused:
        LevelingRunFacts(
            outcome="pending",
            snapshot_id="S-1",
            snapshot_hash=SNAPSHOT_HASH,
            calculation_identity="c-1",
            calculation_run_identity=RUN,
            project_id="P-1",
            project_revision=7,
            mode="DATE_BASED",
            leveling_input=leveling_input(),
        )
    assert refused.value.code == "LEVELING_LOG_OUTCOME"
    with pytest.raises(LevelingLogError) as refused:
        LevelingRunFacts(
            outcome="recorded",
            snapshot_id="S-1",
            snapshot_hash=SNAPSHOT_HASH,
            calculation_identity="c-1",
            calculation_run_identity=RUN,
            project_id="P-1",
            project_revision=7,
            mode="DATE_BASED",
            leveling_input=leveling_input(),
            forward_shifts=[LevelingShift("B", 1, date(2026, 10, 20), date(2026, 10, 20), 1, 0)],
        )
    assert refused.value.code == "LEVELING_LOG_FACTS_SHAPE"


def test_a_priority_row_is_a_field_and_a_direction():
    assert PriorityRule("Total Float", "ASCENDING").as_dict() == {
        "field_name": "Total Float",
        "sort_order": "ASCENDING",
    }
    with pytest.raises(LevelingLogError) as refused:
        PriorityRule("Total Float", "HIGH FIRST")
    assert refused.value.code == "LEVELING_LOG_PRIORITY_SORT_ORDER"
    with pytest.raises(LevelingLogError) as refused:
        PriorityRule("  ", "ASCENDING")
    assert refused.value.code == "LEVELING_LOG_PRIORITY_FIELD"
