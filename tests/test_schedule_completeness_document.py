from __future__ import annotations

"""SCH-006: the fourth number (evaluator output) and every activity that left a population.

These tests cover the comparison the matrix's SCH-006 row asks for — stored count
against snapshot and output count — and the rule that a population may only shrink
when each missing activity id is named with a reason. The scale test uses a
population above the thresholds §5 forbids (180, 200) so a cap cannot hide inside
this module unnoticed.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from construction_pm.backend_p0.authoritative_schedule_query import _project_result
from construction_pm.control_intelligence.contracts import ControlScope, SourceReference
from construction_pm.control_intelligence.query import (
    ScheduleQueryKind,
    ScheduleQueryRequest,
)
from construction_pm.schedule_completeness import (
    COMPLETENESS_CONTRACT,
    REASON_ACTIVITY_OUTSIDE_INPUT,
    REASON_ACTIVITY_OUTSIDE_OUTPUT,
    REASON_OUTSIDE_REQUESTED_SELECTION,
    REASON_STATED_BY_INPUT,
    REASON_TYPE_OUT_OF_CPM_NETWORK,
    REASON_UNEXPLAINED_SHORTFALL,
    REFUSAL_UNEXPECTED_ACTIVITY,
    REFUSAL_UNEXPLAINED_SHORTFALL,
    STAGE_FACTS_OUTSIDE_OUTPUT,
    STAGE_OUTPUT_TO_FACTS,
    STAGE_OUTPUT_TO_REQUESTED,
    STAGE_OUTSIDE_INPUT,
    STAGE_SNAPSHOT_TO_OUTPUT,
    ScheduleCompletenessError,
    attach_returned_facts,
    build_completeness_document,
    require_explained,
)
from construction_pm.schedule_evaluator import evaluate_schedule_snapshot
from construction_pm.schedule_input_snapshot_repository import build_snapshot
from construction_pm.scheduling.activity import Activity, ActivityType
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
)
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.relationships import Relationship
from construction_pm.scheduling.schedule_options import ScheduleOptions


def doc(**kwargs):
    """A document with the same population on both sides unless a test says otherwise."""
    kwargs.setdefault("snapshot_ids", ("A", "B", "C"))
    kwargs.setdefault("output_ids", ("A", "B", "C"))
    return build_completeness_document(**kwargs)


@dataclass(frozen=True)
class TypedActivity:
    """Stand-in for a scheduling activity: this module only reads its type."""

    id: str
    activity_type: ActivityType


# --------------------------------------------------------------------------- #
# the fourth number, on its own
# --------------------------------------------------------------------------- #


def test_equal_populations_name_the_output_count_and_account_for_nothing():
    document = doc()

    assert document["contract"] == COMPLETENESS_CONTRACT
    assert document["counts"]["output"] == 3
    assert document["activity_count"] == document["counts"]["output"]
    assert document["equality"]["snapshot_equals_output"] is True
    assert document["excluded"] == []
    assert document["unexplained_activity_ids"] == []
    assert document["consistent"] is True
    # A count without the population it counted is not evidence.
    assert len(document["digest"]) == 64
    require_explained(document)


def test_a_lost_activity_without_an_explanation_is_unexplained_and_refused():
    document = doc(output_ids=("A", "C"))

    assert document["counts"]["output"] == 2
    assert document["equality"]["snapshot_equals_output"] is False
    assert document["excluded"] == [
        {
            "activity_id": "B",
            "stage": STAGE_SNAPSHOT_TO_OUTPUT,
            "reason_code": REASON_UNEXPLAINED_SHORTFALL,
            "reason_detail": (
                "present in the input population and absent from the calculated output"
            ),
        }
    ]
    assert document["consistent"] is False
    with pytest.raises(ScheduleCompletenessError) as refused:
        require_explained(document)
    assert str(refused.value).startswith(f"{REFUSAL_UNEXPLAINED_SHORTFALL}:1:B")


def test_a_type_the_cpm_network_leaves_out_explains_a_missing_output_row():
    document = doc(
        output_ids=("A", "C"),
        activities=[
            TypedActivity("A", ActivityType.TASK_DEPENDENT),
            TypedActivity("B", ActivityType.WBS_SUMMARY),
            TypedActivity("C", ActivityType.TASK_DEPENDENT),
        ],
    )

    (entry,) = document["excluded"]
    assert entry["activity_id"] == "B"
    assert entry["reason_code"] == REASON_TYPE_OUT_OF_CPM_NETWORK
    assert entry["reason_detail"] == (
        "activity_type=WBS Summary: outside the predecessor-driven network"
    )
    assert document["unexplained_activity_ids"] == []
    assert document["consistent"] is True
    require_explained(document)


def test_an_exclusion_stated_by_the_caller_is_kept_verbatim():
    document = doc(
        output_ids=("A", "C"),
        stated_exclusions={"B": "persisted row was deleted mid-calculation"},
    )

    (entry,) = document["excluded"]
    assert entry["reason_code"] == REASON_STATED_BY_INPUT
    assert entry["reason_detail"] == "persisted row was deleted mid-calculation"


def test_an_activity_the_input_never_carred_is_refused_as_unexpected():
    document = doc(output_ids=("A", "B", "C", "D"))

    (entry,) = [item for item in document["excluded"] if item["stage"] == STAGE_OUTSIDE_INPUT]
    assert entry["activity_id"] == "D"
    assert entry["reason_code"] == REASON_ACTIVITY_OUTSIDE_INPUT
    assert document["consistent"] is False
    with pytest.raises(ScheduleCompletenessError) as refused:
        require_explained(document)
    assert str(refused.value).startswith(f"{REFUSAL_UNEXPECTED_ACTIVITY}:1:D")


# --------------------------------------------------------------------------- #
# a selection is a narrower question, not a lost activity
# --------------------------------------------------------------------------- #


def test_a_requested_selection_is_reported_apart_from_a_completeness_failure():
    document = doc(requested_ids=("A", "C", "ZZ"))

    assert document["counts"]["requested"] == 3
    assert document["counts"]["output"] == 3
    assert document["counts"]["returned_facts"] == 3
    assert document["equality"]["snapshot_equals_output"] is True
    assert document["consistent"] is True
    assert document["unexplained_activity_ids"] == []
    selection = [
        item for item in document["excluded"] if item["stage"] == STAGE_OUTPUT_TO_REQUESTED
    ]
    assert [item["activity_id"] for item in selection] == ["B"]
    assert selection[0]["reason_code"] == REASON_OUTSIDE_REQUESTED_SELECTION
    require_explained(document)


def test_returned_facts_shorter_than_the_output_is_its_own_stage():
    document = doc(facts_ids=("A", "B"))

    assert document["counts"]["returned_facts"] == 2
    assert document["equality"]["output_equals_facts"] is False
    (entry,) = document["excluded"]
    assert entry["stage"] == "output_to_facts"
    assert entry["activity_id"] == "C"


# --------------------------------------------------------------------------- #
# the stored side, which is the half nothing could express today
# --------------------------------------------------------------------------- #


def test_a_stored_count_above_the_snapshot_is_a_named_shortfall_not_silence():
    document = doc(stored_count=1200, stored_count_source="repository_count")

    assert document["counts"]["stored"] == 1200
    assert document["equality"]["stored_equals_snapshot"] is False
    assert document["unnamed_stored_shortfall"] == 1197
    assert document["consistent"] is False
    with pytest.raises(ScheduleCompletenessError) as refused:
        require_explained(document)
    assert str(refused.value) == f"{REFUSAL_UNEXPLAINED_SHORTFALL}:unnamed:1197"


def test_stored_ids_that_match_the_snapshot_close_the_chain_and_record_their_source():
    document = doc(stored_ids=("A", "B", "C"), stored_count_source="repository_count")

    assert document["counts"] == {
        "stored": 3,
        "snapshot": 3,
        "output": 3,
        "returned_facts": 3,
        "requested": None,
        "cpm_network": 3,
        "cpm_network_excluded": 0,
    }
    assert document["equality"] == {
        "stored_equals_snapshot": True,
        "snapshot_equals_output": True,
        "output_equals_facts": True,
    }
    assert document["stored_count_source"] == "repository_count"
    assert document["consistent"] is True


def test_a_stored_row_missing_from_the_snapshot_names_its_id():
    document = doc(stored_ids=("A", "B", "C", "D"))

    (entry,) = document["excluded"]
    assert entry["stage"] == "stored_to_snapshot"
    assert entry["activity_id"] == "D"
    assert entry["reason_code"] == REASON_UNEXPLAINED_SHORTFALL


def test_a_population_larger_than_any_render_threshold_survives_intact():
    """§5: no constant such as 180 or 200 may truncate the compared populations."""
    snapshot = tuple(f"A{index:04d}" for index in range(1200))
    summaries = tuple(snapshot[index] for index in range(0, 1200, 6))
    activities = [
        TypedActivity(
            activity_id,
            ActivityType.WBS_SUMMARY if activity_id in set(summaries) else ActivityType.TASK_DEPENDENT,
        )
        for activity_id in snapshot
    ]

    document = doc(
        snapshot_ids=snapshot,
        output_ids=snapshot,
        stored_ids=snapshot,
        activities=activities,
    )

    assert document["counts"]["stored"] == 1200
    assert document["counts"]["snapshot"] == 1200
    assert document["counts"]["output"] == 1200
    assert document["counts"]["returned_facts"] == 1200
    # Summary rows are counted in the calculation but named out of the CPM network.
    assert document["counts"]["cpm_network_excluded"] == len(summaries)
    assert document["cpm_network_excluded_activity_ids"][:1] == [summaries[0]]
    assert document["excluded"] == []
    assert document["consistent"] is True


def test_the_digest_follows_the_numbers_and_nothing_else():
    first = doc(identity={"snapshot_id": "S-1"})
    same = doc(identity={"snapshot_id": "S-1"})
    moved = doc(output_ids=("A", "B"), identity={"snapshot_id": "S-1"})

    assert first["digest"] == same["digest"]
    assert moved["digest"] != first["digest"]


# --------------------------------------------------------------------------- #
# the evaluator's own output, through the real scheduling core
# --------------------------------------------------------------------------- #


CHECKOUT_ROOT = Path(__file__).resolve().parents[1]


def test_the_completeness_module_under_test_is_this_checkouts_copy():
    """The editable install points at a sibling clone; a rehearsal must not test that code."""
    import construction_pm.schedule_completeness as module
    import construction_pm.schedule_evaluator as evaluator
    import construction_pm.backend_p0.authoritative_schedule_query as query

    # The guard is about which checkout the interpreter loaded, not what the
    # directory is called, so it holds on a CI runner as tightly as on a
    # developer machine: `pip install -e .` resolves every module under this
    # checkout's src/, and a sibling clone resolves outside it.
    src = CHECKOUT_ROOT / "src"
    for loaded in (module.__file__, evaluator.__file__, query.__file__):
        resolved = Path(loaded).resolve()
        assert resolved.is_relative_to(src), loaded
        assert resolved.name in {"schedule_completeness.py", "schedule_evaluator.py", "authoritative_schedule_query.py"}


def make_snapshot_and_context():
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-COMPLETENESS",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=11,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(
            Activity("A", 2, wbs_id="W-1"),
            Activity("B", 1, wbs_id="W-1"),
            Activity("S", 0, activity_type=ActivityType.WBS_SUMMARY, wbs_id="W-1"),
            Activity(
                "M", 0, activity_type=ActivityType.START_MILESTONE, wbs_id="W-1"
            ),
        ),
        relationships=(Relationship("A", "B"),),
        activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=11,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-COMPLETENESS",
        tenant_id="T-1",
    )
    return (
        build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)),
        context,
    )


def registry():
    return CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )


def test_the_evaluator_publishes_its_own_output_population():
    snapshot, context = make_snapshot_and_context()

    result = evaluate_schedule_snapshot(snapshot, context, registry())

    assert result.evaluated_activity_ids == ("A", "B", "M", "S")
    assert result.evaluated_activity_count == 4
    document = result.schedule_completeness
    assert document["counts"]["snapshot"] == 4
    assert document["counts"]["output"] == result.evaluated_activity_count
    # The snapshot denominator the Check Schedule report already used is unchanged.
    assert document["counts"]["snapshot"] == result.schedule_check_population["activities"]
    assert document["consistent"] is True
    assert document["excluded"] == []
    # Summary rows are outside the predecessor-driven network but inside the answer.
    assert document["cpm_network_excluded_activity_ids"] == ["S"]
    assert document["counts"]["cpm_network"] == 3
    assert document["identity"] == {
        "snapshot_id": snapshot.snapshot_id,
        "snapshot_hash": snapshot.snapshot_hash,
        "calculation_run_identity": result.calculation_run_identity,
        "project_id": "P-1",
        "project_revision": 11,
        "mode": AuthoritativeScheduleMode.DATE_BASED.value,
    }
    require_explained(document)


def test_two_evaluations_of_one_snapshot_agree_on_the_number_and_its_digest():
    snapshot, context = make_snapshot_and_context()

    first = evaluate_schedule_snapshot(snapshot, context, registry())
    second = evaluate_schedule_snapshot(snapshot, context, registry())

    assert first.schedule_completeness["digest"] == second.schedule_completeness["digest"]
    assert (
        first.schedule_completeness["identity"]["calculation_run_identity"]
        == second.schedule_completeness["identity"]["calculation_run_identity"]
    )


def source_reference() -> SourceReference:
    return SourceReference(
        source_id="S-COMPLETENESS",
        source_type="schedule-calculation",
        locator="/schedule/evaluations/x",
        revision=11,
        content_hash="0" * 64,
    )


# --------------------------------------------------------------------------- #
# line 1's activity-scale bundle: cited and extended, never rebuilt
# --------------------------------------------------------------------------- #

BUNDLE_PATH = (
    CHECKOUT_ROOT
    / "docs"
    / "workspace"
    / "evidence"
    / "activity-scale-v26-2026-11-12"
    / "activity-scale-v26.json"
)


def line_one_bundle() -> dict:
    """Line 1's own witness, read from this repository — never re-run and never rewritten."""
    assert BUNDLE_PATH.is_relative_to(CHECKOUT_ROOT), BUNDLE_PATH
    assert BUNDLE_PATH.is_file(), BUNDLE_PATH
    return json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))


def persisted_population() -> int:
    """The single row count line 1 measured across all eight display scenarios."""
    values = {
        value
        for scenario in line_one_bundle()["scenarios"]
        for key, value in scenario.items()
        if key in {"total", "snapshotCount"}
    }
    assert len(values) == 1, values
    return values.pop()


def test_line_1_measured_the_populations_and_never_the_output_count():
    """Read the other line's bundle instead of re-running it; name the quantity it lacks."""
    bundle = line_one_bundle()
    assert bundle["contract"] == "cubi-activity-scale-v26.v1"
    assert len(bundle["scenarios"]) == 8
    assert all(item["status"] == "pass" for item in bundle["scenarios"])
    assert (bundle["exceptions"], bundle["consoleErrors"], bundle["apiFailures"]) == ([], [], [])

    assert persisted_population() == 254
    seeded = [
        (scenario["baseline"], scenario["seeded"])
        for scenario in bundle["scenarios"]
        if "seeded" in scenario
    ]
    assert seeded == [(14, 240)]
    assert 14 + 240 == 254
    # What line 1 never compared, and what this unit exists to compare: no scenario
    # in that bundle records the evaluator's own output count.
    assert not any(
        "activity_count" in scenario or "outputCount" in scenario
        for scenario in bundle["scenarios"]
    )


def test_nothing_is_lost_at_the_population_line_one_measured():
    """254 rows survive every display state; the calculation must keep the same 254."""
    total = persisted_population()

    activity_ids = [f"A{index:03d}" for index in range(1, total + 1)]
    activities = [
        Activity(
            activity_id,
            0 if index % 10 == 0 else 2,
            wbs_id="W-1",
            activity_type=(
                ActivityType.WBS_SUMMARY
                if index % 50 == 0
                else ActivityType.START_MILESTONE
                if index % 10 == 0
                else ActivityType.TASK_DEPENDENT
            ),
        )
        for index, activity_id in enumerate(activity_ids, start=1)
    ]
    driving = [
        activity_id
        for index, activity_id in enumerate(activity_ids, start=1)
        if index % 50 != 0
    ]
    source = AuthoritativeScheduleInput(
        snapshot_id="S-SCALE-254",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=26,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=tuple(activities),
        relationships=tuple(
            Relationship(driving[index - 1], driving[index]) for index in range(1, len(driving))
        ),
        activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=26,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-SCALE-254",
        tenant_id="T-1",
    )
    snapshot = build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc))

    result = evaluate_schedule_snapshot(snapshot, context, registry())

    document = result.schedule_completeness
    assert result.evaluated_activity_count == total
    assert document["counts"]["snapshot"] == total
    assert document["counts"]["output"] == total
    assert document["counts"]["stored"] is None
    assert document["equality"]["snapshot_equals_output"] is True
    # The 254 rows the browser drew are the same 254 the core dated; the summary rows
    # are inside the answer and named out of the predecessor-driven network.
    assert document["excluded"] == []
    assert document["consistent"] is True
    assert document["counts"]["cpm_network_excluded"] == len(
        document["cpm_network_excluded_activity_ids"]
    )
    assert document["cpm_network_excluded_activity_ids"] == [
        activity_id
        for index, activity_id in enumerate(activity_ids, start=1)
        if index % 50 == 0
    ]
    require_explained(document)

    # The stored number only has to be handed in for the chain to close, and line 1's
    # bundle is where that number came from: 240 seeded + 14 baseline = 254 persisted.
    closed = build_completeness_document(
        snapshot_ids=result.evaluated_activity_ids,
        output_ids=result.evaluated_activity_ids,
        stored_count=total,
        stored_count_source="line1-activity-scale-v26-bundle/total",
        activities=activities,
        identity=dict(document["identity"]),
    )
    assert closed["counts"]["stored"] == total
    assert closed["equality"]["stored_equals_snapshot"] is True
    assert closed["unnamed_stored_shortfall"] == 0
    require_explained(closed)


def test_the_served_fact_count_is_the_same_number_the_completeness_block_counts():
    snapshot, context = make_snapshot_and_context()
    result = evaluate_schedule_snapshot(snapshot, context, registry())
    request = ScheduleQueryRequest(
        "Q-COMPLETENESS", ControlScope("T-1", "P-1", 11), "user-1", "show schedule"
    )

    data = _project_result(request, result, source_reference())

    assert data["activity_count"] == 4
    assert data["schedule_completeness"]["activity_count"] == data["activity_count"]
    assert data["schedule_completeness"]["consistent"] is True
    assert len(data["activities"]) == data["schedule_completeness"]["counts"]["output"]


def test_a_filtered_answer_names_its_selection_instead_of_a_loss():
    snapshot, context = make_snapshot_and_context()
    result = evaluate_schedule_snapshot(snapshot, context, registry())
    request = ScheduleQueryRequest(
        "Q-FILTER",
        ControlScope("T-1", "P-1", 11),
        "user-1",
        "just A",
        kind=ScheduleQueryKind.FILTER,
        constraints={"activity_ids": ["A", "NOT-PERSISTED"]},
    )

    data = _project_result(request, result, source_reference())

    document = data["schedule_completeness"]
    assert data["count"] == 1
    # The full calculation is intact; only the answer is narrower.
    assert document["counts"]["output"] == 4
    assert document["counts"]["requested"] == 1
    assert document["consistent"] is True
    assert document["unexplained_activity_ids"] == []
    assert document["excluded"] == [
        {
            "activity_id": "B",
            "stage": STAGE_OUTPUT_TO_REQUESTED,
            "reason_code": REASON_OUTSIDE_REQUESTED_SELECTION,
            "reason_detail": (
                "the request named a smaller selection than the calculation produced"
            ),
        },
        {
            "activity_id": "M",
            "stage": STAGE_OUTPUT_TO_REQUESTED,
            "reason_code": REASON_OUTSIDE_REQUESTED_SELECTION,
            "reason_detail": (
                "the request named a smaller selection than the calculation produced"
            ),
        },
        {
            "activity_id": "S",
            "stage": STAGE_OUTPUT_TO_REQUESTED,
            "reason_code": REASON_OUTSIDE_REQUESTED_SELECTION,
            "reason_detail": (
                "the request named a smaller selection than the calculation produced"
            ),
        },
    ]
    # A name the calculation does not have is reported rather than dropped quietly.
    assert document["requested_not_calculated"] == ["NOT-PERSISTED"]


# --------------------------------------------------------------------------- #
# the returned-facts side measured against what a projection handed back
# --------------------------------------------------------------------------- #


def test_measured_facts_that_match_the_output_only_add_provenance():
    document = doc()
    assert document["counts"]["returned_facts"] == 3
    assert "returned_facts_measured" not in document

    measured = attach_returned_facts(
        document, output_ids=("A", "B", "C"), facts_ids=("A", "B", "C")
    )
    assert measured["returned_facts_measured"] is True
    assert measured["returned_facts_scope"] == "calculated_output"
    assert measured["counts"]["returned_facts"] == 3
    assert measured["equality"]["output_equals_facts"] is True
    assert measured["excluded"] == []
    assert measured["consistent"] is True
    require_explained(measured)


def test_a_projection_that_returns_fewer_rows_is_a_shortfall_by_id():
    """Before this fold ``returned_facts`` repeated the output count, so a truncated
    projection was invisible; now the dropped ids are named at their own stage."""
    measured = attach_returned_facts(
        doc(), output_ids=("A", "B", "C"), facts_ids=("A", "C")
    )

    assert measured["counts"]["returned_facts"] == 2
    assert measured["equality"]["output_equals_facts"] is False
    assert [item["stage"] for item in measured["excluded"]] == [STAGE_OUTPUT_TO_FACTS]
    assert measured["excluded"][0]["reason_code"] == REASON_UNEXPLAINED_SHORTFALL
    assert measured["unexplained_activity_ids"] == ["B"]
    assert measured["consistent"] is False
    with pytest.raises(ScheduleCompletenessError) as refused:
        require_explained(measured)
    assert REFUSAL_UNEXPLAINED_SHORTFALL in str(refused.value)
    assert "B" in str(refused.value)


def test_a_row_the_projection_invented_is_refused_as_unexpected():
    measured = attach_returned_facts(
        doc(), output_ids=("A", "B", "C"), facts_ids=("A", "B", "C", "PHANTOM")
    )

    assert [item["stage"] for item in measured["excluded"]] == [STAGE_FACTS_OUTSIDE_OUTPUT]
    assert [item["reason_code"] for item in measured["excluded"]] == [
        REASON_ACTIVITY_OUTSIDE_OUTPUT
    ]
    assert measured["consistent"] is False
    with pytest.raises(ScheduleCompletenessError) as refused:
        require_explained(measured)
    assert REFUSAL_UNEXPECTED_ACTIVITY in str(refused.value)
    assert "returned" in str(refused.value)


def test_a_selection_is_measured_without_reading_a_narrower_answer_as_a_loss():
    measured = attach_returned_facts(
        doc(), output_ids=("A", "B", "C"), facts_ids=("A",), selection=True
    )

    assert measured["counts"]["returned_facts"] == 1
    assert measured["returned_facts_scope"] == "requested_selection"
    # A FILTER answer that names one activity is not a calculation that lost two.
    assert measured["excluded"] == []
    assert measured["unexplained_activity_ids"] == []
    assert measured["consistent"] is True
    require_explained(measured)


def test_folding_measured_facts_moves_the_digest():
    document = doc()
    intact = attach_returned_facts(document, output_ids=("A", "B", "C"), facts_ids=("A", "B", "C"))
    short = attach_returned_facts(document, output_ids=("A", "B", "C"), facts_ids=("A", "B"))

    assert intact["digest"] != document["digest"]
    assert short["digest"] != intact["digest"]
    # An id can only be lost once, whoever measures it.
    assert attach_returned_facts(
        short, output_ids=("A", "B", "C"), facts_ids=("A",)
    )["excluded"][0]["activity_id"] == "C"
