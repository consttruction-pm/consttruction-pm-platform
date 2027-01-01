from __future__ import annotations

import copy
from datetime import date, datetime
from types import SimpleNamespace

import pytest

from construction_pm.scheduling.activity import Activity, ActivityStatus, ActivityType
from construction_pm.scheduling.constraints import ActivityConstraint, ConstraintType
from construction_pm.scheduling.relationships import Relationship, RelationshipType
from construction_pm.scheduling.schedule_checks import (
    LONG_LAG_WORKING_DAYS,
    SCHEDULE_CHECK_RULES,
    ScheduleCheckRuleId,
    build_schedule_check_payload,
    evaluate_schedule_checks,
    schedule_check_analyses,
    schedule_check_rule_populations,
)


_RULE_INDEX = {rule.rule_id.value: index for index, rule in enumerate(SCHEDULE_CHECK_RULES)}


def _source(*activities, relationships=(), constraints=(), schedule_options=None):
    return SimpleNamespace(
        activities=tuple(activities),
        relationships=tuple(relationships),
        constraints=tuple(constraints),
        schedule_options=schedule_options,
    )


def test_open_start_and_finish_follow_helps_logic_exclusions():
    """Help p.124 names the Logic analysis's own population, not the derived-type shortcut.

    "Started activities and start milestones are not required by this analysis to have
    predecessors. Completed activities and WBS summary activities are not included in this
    analysis" (engineering-v26 pages.txt:34419-34423). Level of Effort is not one of the two
    kinds Help removes, so E is read here even though the float analyses drop it, and a start
    milestone or an activity already under way can still be reported for an open finish.
    """
    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        Activity("C", 1),
        Activity("D", 1, activity_type=ActivityType.WBS_SUMMARY),
        Activity("E", 1, activity_type=ActivityType.LEVEL_OF_EFFORT),
        Activity(
            "F",
            1,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 9, 20),
            actual_finish=date(2026, 10, 1),
        ),
        Activity("M", 0, activity_type=ActivityType.START_MILESTONE),
        Activity("P", 1, status=ActivityStatus.IN_PROGRESS, actual_start=date(2026, 10, 4)),
        relationships=(
            Relationship("A", "B"),
            Relationship("A", "C"),
            Relationship("C", "B"),
        ),
    )

    findings = evaluate_schedule_checks(source)
    by_rule: dict[str, list[str]] = {}
    for item in findings:
        if item.rule_id in (ScheduleCheckRuleId.OPEN_START, ScheduleCheckRuleId.OPEN_FINISH):
            by_rule.setdefault(item.rule_id.value, []).append(item.activity_id)

    assert by_rule == {
        "OPEN_START": ["A", "E"],
        "OPEN_FINISH": ["B", "E", "M", "P"],
    }
    assert [item for item in findings if item.activity_id in ("D", "F")] == []
    open_start = next(item for item in findings if item.rule_id is ScheduleCheckRuleId.OPEN_START)
    assert open_start.severity.value == "WARNING"
    assert open_start.details == {"predecessor_count": 0}
    open_finish = next(item for item in findings if item.rule_id is ScheduleCheckRuleId.OPEN_FINISH)
    assert open_finish.details == {"successor_count": 0}


def test_constraints_are_classified_and_mandatory_is_a_warning():
    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        relationships=(Relationship("A", "B"),),
        constraints=(
            ActivityConstraint("A", ConstraintType.MANDATORY_FINISH, date(2026, 10, 30)),
            ActivityConstraint("B", ConstraintType.START_NO_EARLIER_THAN, date(2026, 10, 20)),
        ),
    )

    findings = evaluate_schedule_checks(source)
    by_rule = {item.rule_id: item for item in findings}

    assert by_rule[ScheduleCheckRuleId.MANDATORY_CONSTRAINT].severity.value == "WARNING"
    assert by_rule[ScheduleCheckRuleId.MANDATORY_CONSTRAINT].activity_id == "A"
    assert by_rule[ScheduleCheckRuleId.MANDATORY_CONSTRAINT].details == {
        "constraint_dates": "2026-10-30",
        "constraint_types": "MANDATORY_FINISH",
        "constraint_count": 1,
        "mandatory": True,
    }
    assert by_rule[ScheduleCheckRuleId.ACTIVITY_CONSTRAINT].severity.value == "INFO"
    assert by_rule[ScheduleCheckRuleId.ACTIVITY_CONSTRAINT].activity_id == "B"
    assert by_rule[ScheduleCheckRuleId.ACTIVITY_CONSTRAINT].details["mandatory"] is False


def test_negative_lag_and_negative_float_are_reported_from_the_result():
    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        relationships=(Relationship("A", "B", lag=-2),),
    )
    date_result = SimpleNamespace(
        floats={
            "A": SimpleNamespace(total_float=-1),
            "B": SimpleNamespace(total_float=3),
        }
    )

    findings = evaluate_schedule_checks(source, date_result=date_result)

    lag = next(item for item in findings if item.rule_id is ScheduleCheckRuleId.NEGATIVE_LAG)
    assert lag.severity.value == "INFO"
    assert lag.relationship_id == "A->B:FS"
    assert lag.activity_id == "B"
    assert lag.details["lag"] == "-2"
    negative_float = next(
        item for item in findings if item.rule_id is ScheduleCheckRuleId.NEGATIVE_FLOAT
    )
    assert negative_float.activity_id == "A"
    assert negative_float.severity.value == "WARNING"
    assert negative_float.details == {"total_float": "-1"}


def test_time_aware_negative_float_is_reported():
    from decimal import Decimal

    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        relationships=(Relationship("A", "B"),),
    )
    time_result = SimpleNamespace(
        floats={
            "A": SimpleNamespace(total_float_value=Decimal("-0.5")),
            "B": SimpleNamespace(total_float_value=Decimal("2")),
        }
    )

    findings = evaluate_schedule_checks(source, time_result=time_result)

    assert [item.activity_id for item in findings if item.rule_id is ScheduleCheckRuleId.NEGATIVE_FLOAT] == ["A"]


def test_payload_lists_zero_count_rules_and_consistent_counts():
    source = _source(
        Activity("A", 1),
        relationships=(),
    )

    findings = evaluate_schedule_checks(source)
    payload = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 4},
        snapshot_id="S-1",
        snapshot_hash="a" * 64,
        calculation_run_identity="b" * 64,
    )

    assert payload["contract_version"] == "p6-schedule-check.v1"
    assert payload["kind"] == "schedule_check"
    assert payload["scope"] == {"tenant_id": "T", "project_id": "P", "project_revision": 4}
    assert payload["population"] == {"activities": 0, "relationships": 0}
    assert payload["counts"] == {"total": 2, "ERROR": 0, "WARNING": 2, "INFO": 0}
    assert [rule["rule_id"] for rule in payload["rules"]] == [
        rule.rule_id.value for rule in SCHEDULE_CHECK_RULES
    ]
    counts = {rule["rule_id"]: rule["count"] for rule in payload["rules"]}
    assert counts["OPEN_START"] == 1
    assert counts["OPEN_FINISH"] == 1
    assert counts["NEGATIVE_FLOAT"] == 0
    assert counts["NEGATIVE_LAG"] == 0
    assert sum(counts.values()) == payload["counts"]["total"]


def test_empty_input_is_stable():
    findings = evaluate_schedule_checks(_source())
    assert findings == ()
    payload = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 1},
        snapshot_id="S-0",
        snapshot_hash="c" * 64,
        calculation_run_identity="d" * 64,
    )
    assert payload["counts"]["total"] == 0
    assert all(rule["count"] == 0 for rule in payload["rules"])
    assert payload["findings"] == []


def test_payload_carries_the_input_populations():
    """Help p.34 targets are percentages, so the report needs the denominators."""
    source = _source(Activity("A", 1), Activity("B", 1), relationships=())
    findings = evaluate_schedule_checks(source)
    payload = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 2},
        snapshot_id="S-2",
        snapshot_hash="e" * 64,
        calculation_run_identity="f" * 64,
        population={"activities": 2, "relationships": 1},
    )
    assert payload["population"] == {"activities": 2, "relationships": 1}


def test_positive_long_and_non_finish_to_start_lags_are_reported_per_relationship():
    """Help p.124: positive lag, lag over the shipped threshold, and non-FS types."""
    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        Activity(
            "C", 1, status=ActivityStatus.COMPLETED, actual_start=date(2026, 9, 25), actual_finish=date(2026, 10, 1)
        ),
        Activity(
            "D", 1, status=ActivityStatus.COMPLETED, actual_start=date(2026, 9, 26), actual_finish=date(2026, 10, 2)
        ),
        relationships=(
            Relationship("A", "B", type=RelationshipType.SS, lag=int(LONG_LAG_WORKING_DAYS) + 6),
            Relationship("B", "C", type=RelationshipType.FS, lag=3),
            # Help takes "relationships between completed activities" out of this analysis.
            Relationship("C", "D", type=RelationshipType.FF, lag=9),
        ),
    )

    findings = evaluate_schedule_checks(source)
    by_rule = {}
    for item in findings:
        by_rule.setdefault(item.rule_id, []).append(item)

    positive = [item.relationship_id for item in by_rule[ScheduleCheckRuleId.POSITIVE_LAG]]
    assert positive == ["A->B:SS", "B->C:FS"]
    assert "C->D:FF" not in positive, "a completed-completed link was analyzed"
    long_lag = by_rule[ScheduleCheckRuleId.LONG_LAG]
    assert [item.relationship_id for item in long_lag] == ["A->B:SS"]
    assert long_lag[0].details["threshold_working_days"] == str(LONG_LAG_WORKING_DAYS)
    assert long_lag[0].severity.value == "WARNING"
    assert [item.relationship_id for item in by_rule[ScheduleCheckRuleId.NON_FINISH_TO_START]] == [
        "A->B:SS",
    ], "a Finish to Start link failed the majority test"


def test_out_of_sequence_reports_the_activity_once_however_many_predecessors():
    """Help p.124 counts activities, so two open predecessors are one finding."""
    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        Activity(
            "C",
            1,
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 10, 4),
        ),
        relationships=(Relationship("A", "C"), Relationship("B", "C")),
    )

    findings = [
        item
        for item in evaluate_schedule_checks(source)
        if item.rule_id is ScheduleCheckRuleId.OUT_OF_SEQUENCE
    ]

    assert len(findings) == 1
    assert findings[0].activity_id == "C"
    assert findings[0].details == {
        "predecessor_count": 2,
        "predecessor_ids": "A,B",
        "status": "In Progress",
    }


def test_dangling_start_and_finish_follow_helps_driving_relationship_types():
    """Only FS and SS drive a start; only FS and FF drive a finish (Help p.124)."""
    start_driven = _source(
        Activity("A", 1),
        Activity("B", 1),
        relationships=(Relationship("A", "B", type=RelationshipType.SS),),
    )
    finish_driven = _source(
        Activity("A", 1),
        Activity("C", 1),
        relationships=(Relationship("A", "C", type=RelationshipType.FF),),
    )

    def dangling(source):
        findings = evaluate_schedule_checks(source)
        return (
            sorted(
                item.activity_id
                for item in findings
                if item.rule_id is ScheduleCheckRuleId.DANGLING_START
            ),
            sorted(
                item.activity_id
                for item in findings
                if item.rule_id is ScheduleCheckRuleId.DANGLING_FINISH
            ),
        )

    # B starts with A, so nothing dangles at the start; A's finish drives no successor.
    assert dangling(start_driven) == ([], ["A"])
    # C's finish follows A's, so nothing dangles at the finish; no link drives C's start.
    assert dangling(finish_driven) == (["C"], [])


def test_invalid_progress_dates_are_the_three_help_cases_and_nothing_else():
    source = _source(
        # Not started, scheduled to have started before the data date.
        Activity("A", 1),
        # In progress with an actual start in the future.
        Activity(
            "B",
            1,
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 10, 20),
        ),
        # Completed after the data date.
        Activity(
            "C",
            1,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 10, 5),
            actual_finish=date(2026, 10, 25),
        ),
        # Completed before the data date: Help leaves this out of the analysis.
        Activity(
            "D",
            1,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 9, 20),
            actual_finish=date(2026, 10, 1),
        ),
        relationships=(Relationship("D", "A"),),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )
    date_result = SimpleNamespace(
        activities={
            "A": SimpleNamespace(early_start=date(2026, 10, 2)),
            "B": SimpleNamespace(early_start=date(2026, 10, 12)),
            "D": SimpleNamespace(early_start=date(2026, 9, 28)),
        }
    )

    findings = [
        item
        for item in evaluate_schedule_checks(source, date_result=date_result)
        if item.rule_id is ScheduleCheckRuleId.INVALID_PROGRESS_DATE
    ]

    assert [(item.activity_id, item.details["case"]) for item in findings] == [
        ("A", "SCHEDULED_START_BEFORE_DATA_DATE"),
        ("B", "ACTUAL_START_AFTER_DATA_DATE"),
        ("C", "ACTUAL_FINISH_AFTER_DATA_DATE"),
    ]
    assert {item.details["data_date"] for item in findings} == {"2026-10-10"}


def test_analyses_without_an_input_are_named_instead_of_counting_zero():
    """A rule that could not run is absent from ``rules`` and present in ``not_run``."""
    declared = [rule.rule_id.value for rule in SCHEDULE_CHECK_RULES]
    undated = _source(Activity("A", 1), relationships=())
    findings = evaluate_schedule_checks(undated)

    # A caller that passes no census still gets every rule listed, as before.
    plain = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 1},
        snapshot_id="S-7",
        snapshot_hash="a" * 64,
        calculation_run_identity="b" * 64,
        population={"activities": 1, "relationships": 0},
    )
    assert [rule["rule_id"] for rule in plain["rules"]] == declared
    assert plain["not_run"] == []
    assert plain["thresholds"] == {"LONG_LAG_WORKING_DAYS": str(LONG_LAG_WORKING_DAYS)}

    analyses = schedule_check_analyses(undated)
    assert analyses == (
        {
            "rule_id": "INVALID_PROGRESS_DATE",
            "reason": (
                "no data date is set, so Help's progress-date cases have no reference date"
            ),
        },
    )
    reported = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 1},
        snapshot_id="S-7",
        snapshot_hash="a" * 64,
        calculation_run_identity="b" * 64,
        population={"activities": 1, "relationships": 0},
        not_run=analyses,
    )
    listed = [rule["rule_id"] for rule in reported["rules"]]
    assert listed == [value for value in declared if value != "INVALID_PROGRESS_DATE"]
    assert [entry["rule_id"] for entry in reported["not_run"]] == ["INVALID_PROGRESS_DATE"]
    assert reported["counts"]["total"] == sum(rule["count"] for rule in reported["rules"])

    # With a data date and calculated dates the analysis runs, so it is listed again.
    dated = _source(
        Activity("A", 1),
        relationships=(),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )
    assert schedule_check_analyses(
        dated, date_result=SimpleNamespace(activities={"A": SimpleNamespace(early_start=date(2026, 10, 1))})
    ) == ()


def test_a_rule_cannot_be_reported_as_both_unanalyzed_and_failing():
    source = _source(Activity("A", 1), Activity("B", 1), relationships=())
    findings = evaluate_schedule_checks(source)
    with pytest.raises(ValueError):
        build_schedule_check_payload(
            findings,
            scope={"tenant_id": "T", "project_id": "P", "project_revision": 1},
            snapshot_id="S-8",
            snapshot_hash="c" * 64,
            calculation_run_identity="d" * 64,
            not_run=({"rule_id": "OPEN_START", "reason": "claimed unanalyzed"},),
        )


def test_findings_are_stable_and_leave_the_calculation_input_alone():
    """The check layer reads: same input twice, same report, and no field changed."""
    source = _source(
        Activity("A", 1),
        Activity("B", 1, status=ActivityStatus.IN_PROGRESS),
        relationships=(Relationship("A", "B", type=RelationshipType.FF, lag=5),),
        constraints=(ActivityConstraint("A", ConstraintType.MANDATORY_START, date(2026, 10, 30)),),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )
    before = copy.deepcopy(source.activities)
    first = evaluate_schedule_checks(source)
    second = evaluate_schedule_checks(source)

    assert first == second
    assert source.activities == before
    assert [item.rule_id.value for item in first] == sorted(
        [item.rule_id.value for item in first], key=lambda value: _RULE_INDEX[value]
    )


def test_constraint_analyses_count_activities_and_honour_helps_exclusions():
    """Help p.39: the Constraints tab is a percentage of activities, and it drops four things.

    "Completed activities, WBS Summary activities, Level of Effort activities, and start
    constraints applied to started activities are not included in this analysis"
    (engineering-v26 pages.txt:30045-30058). Counting one finding per constraint would weigh
    activity A three times against a population that counts it once, and a start constraint on
    work already under way would be reported as though Help asked for it.
    """
    source = _source(
        Activity("A", 1),
        Activity("C", 1, status=ActivityStatus.COMPLETED),
        Activity("W", 1, activity_type=ActivityType.WBS_SUMMARY),
        Activity("L", 1, activity_type=ActivityType.LEVEL_OF_EFFORT),
        Activity("P", 1, status=ActivityStatus.IN_PROGRESS, actual_start=date(2026, 1, 4)),
        constraints=(
            ActivityConstraint("A", ConstraintType.MANDATORY_START, date(2026, 2, 1)),
            ActivityConstraint("A", ConstraintType.MANDATORY_FINISH, date(2026, 4, 1)),
            ActivityConstraint("A", ConstraintType.FINISH_NO_LATER_THAN, date(2026, 5, 1)),
            ActivityConstraint("C", ConstraintType.MANDATORY_FINISH, date(2026, 1, 5)),
            ActivityConstraint("W", ConstraintType.MANDATORY_START, date(2026, 1, 5)),
            ActivityConstraint("L", ConstraintType.MANDATORY_START, date(2026, 1, 5)),
            ActivityConstraint("P", ConstraintType.START_NO_EARLIER_THAN, date(2026, 1, 6)),
            ActivityConstraint("P", ConstraintType.MANDATORY_FINISH, date(2026, 3, 6)),
        ),
    )

    findings = evaluate_schedule_checks(source)
    hard = [item for item in findings if item.rule_id is ScheduleCheckRuleId.MANDATORY_CONSTRAINT]
    soft = [item for item in findings if item.rule_id is ScheduleCheckRuleId.ACTIVITY_CONSTRAINT]

    assert [item.activity_id for item in hard] == ["A", "P"]
    assert [item.activity_id for item in soft] == ["A"]
    assert hard[0].details == {
        "constraint_types": "MANDATORY_FINISH,MANDATORY_START",
        "constraint_dates": "2026-02-01,2026-04-01",
        "constraint_count": 2,
        "mandatory": True,
    }
    assert hard[0].severity.value == "WARNING"
    assert soft[0].details == {
        "constraint_types": "FINISH_NO_LATER_THAN",
        "constraint_dates": "2026-05-01",
        "constraint_count": 1,
        "mandatory": False,
    }
    assert "START_NO_EARLIER_THAN" not in " ".join(item.message for item in findings)




def _exclusion_source():
    """One schedule that exercises every exclusion clause on Help's Check Schedule sheet."""
    return _source(
        Activity("A", 1),
        Activity("B", 1),
        Activity("C", 1, status=ActivityStatus.COMPLETED),
        Activity("D", 1, status=ActivityStatus.COMPLETED),
        Activity("W", 1, activity_type=ActivityType.WBS_SUMMARY),
        Activity("L", 1, activity_type=ActivityType.LEVEL_OF_EFFORT),
        Activity("M", 0, activity_type=ActivityType.START_MILESTONE),
        Activity("P", 1, status=ActivityStatus.IN_PROGRESS, actual_start=date(2026, 1, 4)),
        relationships=(
            Relationship("A", "B"),
            Relationship("C", "D", lag=-3),
            Relationship("D", "A", lag=400),
            Relationship("A", "P", type=RelationshipType.SS),
        ),
        constraints=(
            ActivityConstraint("A", ConstraintType.MANDATORY_START, date(2026, 2, 1)),
            ActivityConstraint("A", ConstraintType.MANDATORY_FINISH, date(2026, 4, 1)),
            ActivityConstraint("A", ConstraintType.FINISH_NO_LATER_THAN, date(2026, 5, 1)),
            ActivityConstraint("C", ConstraintType.MANDATORY_FINISH, date(2026, 1, 5)),
            ActivityConstraint("W", ConstraintType.MANDATORY_START, date(2026, 1, 5)),
            ActivityConstraint("P", ConstraintType.START_NO_EARLIER_THAN, date(2026, 1, 6)),
            ActivityConstraint("P", ConstraintType.MANDATORY_FINISH, date(2026, 3, 6)),
        ),
    )


def test_rule_populations_are_the_population_each_analysis_read():
    """A shrunken numerator must divide by the shrunken population, not the whole project."""
    source = _exclusion_source()
    date_result = SimpleNamespace(
        floats={
            "A": SimpleNamespace(total_float=-1),
            "C": SimpleNamespace(total_float=-2),
            "L": SimpleNamespace(total_float=-3),
            "Z": SimpleNamespace(total_float=-4),
        }
    )

    bases = schedule_check_rule_populations(source, date_result=date_result)

    assert bases == {
        # Logic keeps Level of Effort and drops Completed, WBS Summary, and the predecessor duty
        # for started work and start milestones.
        "OPEN_START": 3,
        "OPEN_FINISH": 5,
        # The four relationship analyses lose the finished pair C -> D, none of the others.
        "NEGATIVE_LAG": 3,
        "POSITIVE_LAG": 3,
        "LONG_LAG": 3,
        "NON_FINISH_TO_START": 3,
        # The two constraint analyses read the four activities Help leaves, per p. 39.
        "MANDATORY_CONSTRAINT": 4,
        "ACTIVITY_CONSTRAINT": 4,
        # The activity-centred rules drop WBS Summary and Level of Effort from their loops.
        "OUT_OF_SEQUENCE": 6,
        "DANGLING_START": 6,
        "DANGLING_FINISH": 6,
        "INVALID_PROGRESS_DATE": 6,
        # Completed and Level of Effort floats are out; an id the input never described stays in.
        "NEGATIVE_FLOAT": 2,
    }
    findings = evaluate_schedule_checks(source, date_result=date_result)
    counts = {rule_id.value: 0 for rule_id in ScheduleCheckRuleId}
    for item in findings:
        counts[item.rule_id.value] += 1
    assert counts["NEGATIVE_LAG"] == 0, "a finished pair was reported"
    assert counts["NEGATIVE_FLOAT"] == 2
    for rule_id, base in bases.items():
        assert counts[rule_id] <= base, f"{rule_id} reports {counts[rule_id]} over a base of {base}"


def test_payload_publishes_the_analysed_base_next_to_each_count():
    source = _exclusion_source()
    bases = schedule_check_rule_populations(source)
    findings = evaluate_schedule_checks(source)
    payload = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 9},
        snapshot_id="S-9",
        snapshot_hash="a" * 64,
        calculation_run_identity="b" * 64,
        population={"activities": 8, "relationships": 4},
        rule_populations=bases,
    )

    entries = {rule["rule_id"]: rule for rule in payload["rules"]}
    assert entries["NEGATIVE_LAG"]["analysed"] == 3
    assert entries["OPEN_START"]["analysed"] == 3
    assert entries["MANDATORY_CONSTRAINT"]["analysed"] == 4
    assert payload["population"] == {"activities": 8, "relationships": 4}
    # NEGATIVE_FLOAT has no float to be excluded from without a calculation, so it is the one
    # rule that keeps the whole-project denominator instead of a base of its own.
    assert "analysed" not in entries["NEGATIVE_FLOAT"]
    for entry in payload["rules"]:
        if "analysed" in entry:
            assert entry["count"] <= entry["analysed"], entry

    # A caller that passes no census keeps the old contract: no rule carries a base of its own.
    plain = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 9},
        snapshot_id="S-9",
        snapshot_hash="a" * 64,
        calculation_run_identity="b" * 64,
        population={"activities": 8, "relationships": 4},
    )
    assert all("analysed" not in rule for rule in plain["rules"])

    partial = build_schedule_check_payload(
        findings,
        scope={"tenant_id": "T", "project_id": "P", "project_revision": 9},
        snapshot_id="S-9",
        snapshot_hash="a" * 64,
        calculation_run_identity="b" * 64,
        population={"activities": 8, "relationships": 4},
        rule_populations={"NEGATIVE_LAG": 3},
    )
    listed = {rule["rule_id"]: rule for rule in partial["rules"]}
    assert listed["NEGATIVE_LAG"]["analysed"] == 3
    assert "analysed" not in listed["OPEN_START"]


def test_payload_refuses_a_base_that_cannot_hold_its_own_count():
    source = _exclusion_source()
    findings = evaluate_schedule_checks(source)
    with pytest.raises(ValueError, match="is not a declared rule"):
        build_schedule_check_payload(
            findings,
            scope={"tenant_id": "T", "project_id": "P", "project_revision": 9},
            snapshot_id="S-9",
            snapshot_hash="a" * 64,
            calculation_run_identity="b" * 64,
            rule_populations={"NOT_A_RULE": 4},
        )
    with pytest.raises(ValueError, match="reports 2 findings over an analysed base of 1"):
        build_schedule_check_payload(
            findings,
            scope={"tenant_id": "T", "project_id": "P", "project_revision": 9},
            snapshot_id="S-9",
            snapshot_hash="a" * 64,
            calculation_run_identity="b" * 64,
            rule_populations={"MANDATORY_CONSTRAINT": 1},
        )

