from __future__ import annotations

import copy
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from construction_pm.scheduling.activity import Activity, ActivityStatus, ActivityType
from construction_pm.scheduling.constraints import ActivityConstraint, ConstraintType
from construction_pm.scheduling.forward_pass import ScheduledActivity
from construction_pm.scheduling.relationships import Relationship, RelationshipType
from construction_pm.scheduling.schedule import ScheduleResult
from construction_pm.scheduling.schedule_checks import (
    LONG_LAG_WORKING_DAYS,
    SCHEDULE_CHECK_RULES,
    ScheduleCheckRuleId,
    build_schedule_check_payload,
    evaluate_schedule_checks,
    resolve_schedule_check_assignments,
    resolve_schedule_check_baseline,
    schedule_check_analyses,
    schedule_check_rule_indices,
    schedule_check_rule_populations,
)
from construction_pm.scheduling.time_duration import DurationUnit, TimeQuantity
from construction_pm.scheduling.time_forward_pass import TimeScheduledActivity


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


def _starts_result(**starts):
    """A date-based calculation in the shape ``schedule.py`` really returns, from (start, remaining start) per id.

    Built from ``ScheduledActivity`` rather than a stand-in on purpose: the progress-date rule reads the
    two start fields the real row publishes - ``start`` (forward_pass.py:32) and ``remaining_start``
    (:39) - and ``early_start``, the attribute this module's earlier stand-in invented, is neither of
    them. That is how the rule came to grade a clean zero over a base it had never read.
    """
    rows = {}
    for activity_id, (start, remaining) in starts.items():
        rows[activity_id] = ScheduledActivity(
            activity_id=activity_id,
            start=start,
            finish=remaining or start,
            duration=1,
            remaining_start=remaining,
            remaining_finish=remaining,
        )
    return ScheduleResult(
        activities=rows,
        floats={},
        project_finish=max(row.finish for row in rows.values()),
        early_activities=rows,
    )


def test_invalid_progress_dates_are_the_three_help_cases_and_nothing_else():
    source = _source(
        # Not started, and the scheduler placed its start before the data date.
        Activity("A", 1),
        # In progress: the remaining work starts before the data date, which is the date Help's second
        # sentence names, whatever the reported start says.
        Activity(
            "B",
            1,
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 9, 20),
        ),
        # In progress with an actual start in the future.
        Activity(
            "C",
            1,
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 10, 20),
        ),
        # In progress with a reported start in the past and remaining work that starts after the data
        # date. Help tests the remaining early start here, so this activity is clean - one map for both
        # clauses used to report it as a finding.
        Activity(
            "D",
            1,
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 9, 25),
        ),
        # Completed after the data date.
        Activity(
            "E",
            1,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 10, 5),
            actual_finish=date(2026, 10, 25),
        ),
        # Completed before the data date: judged, and clean.
        Activity(
            "F",
            1,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 9, 20),
            actual_finish=date(2026, 10, 1),
        ),
        relationships=(),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )
    date_result = _starts_result(
        A=(date(2026, 10, 2), None),
        B=(date(2026, 9, 20), date(2026, 10, 5)),
        C=(date(2026, 10, 20), date(2026, 10, 20)),
        D=(date(2026, 9, 25), date(2026, 10, 12)),
        E=(date(2026, 10, 5), None),
        F=(date(2026, 9, 20), None),
    )

    findings = [
        item
        for item in evaluate_schedule_checks(source, date_result=date_result)
        if item.rule_id is ScheduleCheckRuleId.INVALID_PROGRESS_DATE
    ]

    assert [(item.activity_id, item.details["case"]) for item in findings] == [
        ("A", "SCHEDULED_START_BEFORE_DATA_DATE"),
        ("B", "REMAINING_EARLY_START_BEFORE_DATA_DATE"),
        ("C", "ACTUAL_START_AFTER_DATA_DATE"),
        ("E", "ACTUAL_FINISH_AFTER_DATA_DATE"),
    ]
    assert {item.details["data_date"] for item in findings} == {"2026-10-10"}
    # Help's in-progress sentence is about the remaining early start, so D's old reported start is not
    # a finding even though it sits on the wrong side of the data date.
    assert findings[1].details["date"] == "2026-10-05"
    # All six rows were judged - the two completed ones from their own actual finish, the in-progress
    # ones from a remaining early start the date pass states, and A from the start it placed - so the
    # percentage divides by six rather than by a base the rule never read.
    assert schedule_check_rule_populations(source, date_result=date_result)[
        "INVALID_PROGRESS_DATE"
    ] == 6


def test_progress_date_base_leaves_out_what_the_calculation_cannot_state():
    """An activity with no date to compare is unknown, not clean, on both result shapes.

    The date pass may simply not have placed a start, and the time pass publishes no remaining early
    start at all (``TimeScheduledActivity``, time_forward_pass.py:65-69), so an in-progress activity
    there leaves the base while the completed and not started rows stay judgeable.
    """
    source = _source(
        Activity("A", 1),
        Activity("B", 1, status=ActivityStatus.IN_PROGRESS, actual_start=date(2026, 9, 20)),
        Activity(
            "C",
            1,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 9, 20),
            actual_finish=date(2026, 10, 1),
        ),
        relationships=(),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )

    def bases(src=source, **kwargs):
        return schedule_check_rule_populations(src, **kwargs)["INVALID_PROGRESS_DATE"]

    # The date pass states both starts for every row it placed, so all three are judged.
    dated = _starts_result(
        A=(date(2026, 10, 2), None),
        B=(date(2026, 9, 20), date(2026, 10, 5)),
        C=(date(2026, 9, 20), None),
    )
    assert bases(date_result=dated) == 3

    # An activity the calculation never placed leaves the base instead of passing quietly.
    partial = ScheduleResult(
        activities={key: value for key, value in dated.early_activities.items() if key != "A"},
        floats={},
        project_finish=date(2026, 10, 5),
    )
    assert bases(date_result=partial) == 2
    assert not [
        item.activity_id
        for item in evaluate_schedule_checks(source, date_result=partial)
        if item.rule_id is ScheduleCheckRuleId.INVALID_PROGRESS_DATE
        and item.activity_id == "A"
    ]

    # The time-aware shape states a start but no remaining early start, so only the rows whose case
    # needs no remaining date are judged.
    time_rows = {
        "A": TimeScheduledActivity(
            activity_id="A",
            start=datetime(2026, 10, 2, 8, 0),
            finish=datetime(2026, 10, 2, 16, 0),
            duration=TimeQuantity.working_days(1),
        ),
        "B": TimeScheduledActivity(
            activity_id="B",
            start=datetime(2026, 9, 20, 8, 0),
            finish=datetime(2026, 10, 5, 16, 0),
            duration=TimeQuantity.working_days(1),
        ),
        "C": TimeScheduledActivity(
            activity_id="C",
            start=datetime(2026, 9, 20, 8, 0),
            finish=datetime(2026, 10, 1, 16, 0),
            duration=TimeQuantity.working_days(1),
        ),
    }
    assert bases(time_result=SimpleNamespace(early_activities=time_rows)) == 2
    # ... and the in-progress activity's own actual start is not reported as a clean reading of the
    # remaining-early-start case, which is the half this shape cannot judge.
    assert [
        item.details["case"]
        for item in evaluate_schedule_checks(source, time_result=SimpleNamespace(early_activities=time_rows))
        if item.rule_id is ScheduleCheckRuleId.INVALID_PROGRESS_DATE
    ] == ["SCHEDULED_START_BEFORE_DATA_DATE"]

    # A calculation that states nothing any case can compare is named as unanalyzed, not zeroed. The
    # completed row above is judged from its own actual finish even so, so this needs a schedule whose
    # every activity depends on the calculation for its reference date.
    open_only = _source(
        Activity("A", 1),
        Activity("B", 1, status=ActivityStatus.IN_PROGRESS, actual_start=date(2026, 9, 20)),
        relationships=(),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )
    empty = ScheduleResult(activities={}, floats={}, project_finish=date(2026, 10, 2))
    assert bases(open_only, date_result=empty) == 0
    gap = {
        entry["rule_id"]: entry["reason"]
        for entry in schedule_check_analyses(open_only, date_result=empty)
    }
    assert "no activity in this calculation states a date this analysis can judge" in gap[
        "INVALID_PROGRESS_DATE"
    ]


def test_progress_dates_read_the_early_pass_not_the_late_one():
    """``early_activities`` decides what "start earlier than the data date" means, as it does for Late Activities.

    An As-Late-As-Possible run keeps its late dates in ``activities`` (schedule.py:1134 selects them),
    so reading that map would compare the data date with a date Help's sentence does not name.
    """
    source = _source(
        Activity("A", 1),
        relationships=(),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )
    early = {"A": ScheduledActivity("A", date(2026, 10, 12), date(2026, 10, 12), 1, date(2026, 10, 12), date(2026, 10, 12))}
    late = {"A": ScheduledActivity("A", date(2026, 10, 2), date(2026, 10, 2), 1, date(2026, 10, 2), date(2026, 10, 2))}
    result = ScheduleResult(
        activities=late,
        floats={},
        project_finish=date(2026, 10, 12),
        early_activities=early,
        late_activities=late,
    )

    def cases(**kwargs):
        return [
            item.details["case"]
            for item in evaluate_schedule_checks(source, **kwargs)
            if item.rule_id is ScheduleCheckRuleId.INVALID_PROGRESS_DATE
        ]

    assert cases(date_result=result) == []
    # A result that carries no early-pass map at all still answers, from the rows it does have.
    assert cases(date_result=ScheduleResult(activities=late, floats={}, project_finish=date(2026, 10, 2))) == [
        "SCHEDULED_START_BEFORE_DATA_DATE"
    ]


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
        # Long Lags ships Help's 352-hour figure; the other two have no printed default, so with no
        # settings they are named as unanalyzed instead of counted as zero.
        {
            "rule_id": "LARGE_FLOAT",
            "reason": "no Large Float threshold is set, and Help prints no default value for this analysis",
        },
        {
            "rule_id": "LARGE_DURATION",
            "reason": "no Large Duration threshold is set, and Help prints no default value for this analysis",
        },
        # The Resource / Cost analysis needs a fact no schedule input carries, so a caller that reads
        # none is named too rather than answering "every activity is unassigned".
        {
            "rule_id": "RESOURCE_COST",
            "reason": (
                "this calculation was given no resource, role, or expense assignment facts, so no "
                "activity could be tested against the pass rule"
            ),
        },
        # Late Activities reads a fourth fact outside the snapshot - the project baseline's own finish
        # dates - so a caller that reads none is named for its own reason rather than scored against
        # an empty baseline.
        {
            "rule_id": "LATE_ACTIVITIES",
            "reason": (
                "this calculation was given no project baseline facts, so no activity could be "
                "compared with a baseline finish date"
            ),
        },
        # The two baseline analyses the same missing seam blocks are named for their own questions:
        # one asks which activities the assigned baseline holds no row for, the other is the index.
        {
            "rule_id": "MISSING_BASELINE",
            "reason": (
                "this calculation was given no project baseline facts, so nothing could be tested "
                "for a row in the assigned baseline"
            ),
        },
        {
            "rule_id": "BASELINE_EXECUTION_INDEX",
            "reason": (
                "this calculation was given no project baseline facts, so no baseline activity could "
                "be counted against the data date"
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
    unanalyzed = [entry["rule_id"] for entry in analyses]
    assert listed == [value for value in declared if value not in unanalyzed]
    assert [entry["rule_id"] for entry in reported["not_run"]] == sorted(unanalyzed)
    assert reported["counts"]["total"] == sum(rule["count"] for rule in reported["rules"])

    # With a data date and calculated dates the analysis runs, so it is listed again. Large Durations
    # answers from the input once the operator gives it a value; Large Float still has nothing to
    # read, because this result carries no float records at all, and Resource / Cost is unrun for the
    # same kind of reason: this caller passes no assignment facts.
    dated = _source(
        Activity("A", 1),
        relationships=(),
        schedule_options=SimpleNamespace(data_date=date(2026, 10, 10)),
    )
    dated_result = _starts_result(A=(date(2026, 10, 1), None))
    assert [entry["rule_id"] for entry in schedule_check_analyses(dated, date_result=dated_result)] == [
        "LARGE_FLOAT",
        "LARGE_DURATION",
        "RESOURCE_COST",
        "LATE_ACTIVITIES",
        "MISSING_BASELINE",
        "BASELINE_EXECUTION_INDEX",
    ]
    assert [
        entry["rule_id"]
        for entry in schedule_check_analyses(
            dated,
            date_result=dated_result,
            thresholds={"LARGE_FLOAT_WORKING_DAYS": 10, "LARGE_DURATION_WORKING_DAYS": 10},
        )
    ] == ["LARGE_FLOAT", "RESOURCE_COST", "LATE_ACTIVITIES", "MISSING_BASELINE", "BASELINE_EXECUTION_INDEX"]
    assert (
        "no activity in this calculation states a total float in working days"
        in schedule_check_analyses(
            dated,
            date_result=dated_result,
            thresholds={"LARGE_FLOAT_WORKING_DAYS": 10, "LARGE_DURATION_WORKING_DAYS": 10},
        )[0]["reason"]
    )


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
    placed = _starts_result(
        A=(date(2026, 2, 1), None),
        B=(date(2026, 2, 2), None),
        C=(date(2026, 1, 5), None),
        D=(date(2026, 1, 6), None),
        M=(date(2026, 2, 1), None),
        P=(date(2026, 1, 4), date(2026, 2, 3)),
    )
    date_result = ScheduleResult(
        activities=placed.activities,
        floats={
            "A": SimpleNamespace(total_float=-1),
            "C": SimpleNamespace(total_float=-2),
            "L": SimpleNamespace(total_float=-3),
            "Z": SimpleNamespace(total_float=-4),
        },
        project_finish=placed.project_finish,
        early_activities=placed.early_activities,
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
        # Large Float reads the same floats, and a date-path float is always in working days.
        "LARGE_FLOAT": 2,
        # Large Durations keeps A, B, M and P: the two finished activities, W and L are out per p. 52.
        "LARGE_DURATION": 4,
        # Resource / Cost judges only what the caller's facts describe, and this caller supplied none,
        # so the analysis has an empty base. The payload does not publish a zero-percentage row for it;
        # ``not_run`` names it instead, which is what the next assertion pair shows.
        "RESOURCE_COST": 0,
        # Late Activities needs a baseline read as well as a calculated finish, and this caller gave it
        # neither, so it has an empty base for the same reason and is likewise named in ``not_run``.
        "LATE_ACTIVITIES": 0,
        # The index is the one base that is not a set of activities this input describes: it is the
        # baseline rows the data date says were due. With no baseline read it is empty, and the
        # activities-missing-baseline analysis needs no base of its own because it judges every
        # activity Help leaves unmentioned - the whole population, which the payload already states.
        "BASELINE_EXECUTION_INDEX": 0,
    }
    findings = evaluate_schedule_checks(source, date_result=date_result)
    counts = {rule_id.value: 0 for rule_id in ScheduleCheckRuleId}
    for item in findings:
        counts[item.rule_id.value] += 1
    assert counts["NEGATIVE_LAG"] == 0, "a finished pair was reported"
    assert counts["NEGATIVE_FLOAT"] == 2
    for rule_id, base in bases.items():
        assert counts[rule_id] <= base, f"{rule_id} reports {counts[rule_id]} over a base of {base}"

    # Give the same schedule facts and the base grows on Help's own two clauses only: the finished
    # pair C and D stays in, because p. 124 excludes "Milestones, WBS Summary activities, and Level of
    # Effort activities" and nothing else, and an activity the facts name nothing about stays out.
    named = dict.fromkeys(("A", "B", "C", "D", "W", "L", "M", "P"), {"resource_count": 1, "role_count": 0, "expense_count": 0})
    with_facts = schedule_check_rule_populations(source, date_result=date_result, assignments=named)
    assert with_facts["RESOURCE_COST"] == 5
    assert {key: value for key, value in with_facts.items() if key != "RESOURCE_COST"} == {
        key: value for key, value in bases.items() if key != "RESOURCE_COST"
    }


def test_resource_cost_credits_any_assignment_and_reports_only_judged_activities():
    """Help p. 124's pass rule is one assignment of any of three kinds, over its own population."""
    source = _exclusion_source()
    facts = {
        # A resource alone passes; a role alone passes; an expense alone passes.
        "A": {"resource_count": 1, "role_count": 0, "expense_count": 0},
        "B": {"resource_count": 0, "role_count": 2, "expense_count": 0},
        "C": {"resource_count": 0, "role_count": 0, "expense_count": 3},
        # D names nothing of any kind, which is the finding the analysis exists to print.
        "D": {"resource_count": 0, "role_count": 0, "expense_count": 0},
        # The three excluded kinds carry a resource each, and must not appear either way.
        "W": {"resource_count": 1, "role_count": 0, "expense_count": 0},
        "L": {"resource_count": 0, "role_count": 0, "expense_count": 0},
        "M": {"resource_count": 0, "role_count": 0, "expense_count": 0},
        # P is stated too, because an activity these facts say nothing about at all is unknown rather
        # than unassigned and leaves the analysis entirely.
        "P": {"resource_count": 0, "role_count": 0, "expense_count": 0},
    }

    findings = [
        item
        for item in evaluate_schedule_checks(source, assignments=facts)
        if item.rule_id is ScheduleCheckRuleId.RESOURCE_COST
    ]
    assert [item.activity_id for item in findings] == ["D", "P"]
    assert findings[0].message == "activity D has no resource, role, or expense assigned"
    # A completed activity is judged (its cost still needs an owner) and an in-progress one too, while
    # the milestone, WBS Summary and Level of Effort rows are absent even though two of them are bare.
    assert {item.details["status"] for item in findings} == {"Completed", "In Progress"}
    assert schedule_check_rule_populations(source, assignments=facts)["RESOURCE_COST"] == 5
    analyses = schedule_check_analyses(source, assignments=facts)
    assert [entry["rule_id"] for entry in analyses if entry["rule_id"] == "RESOURCE_COST"] == []


def test_resource_cost_reports_an_analysis_that_could_not_run_three_ways():
    """No facts, facts that name nothing here, and facts about excluded kinds only, are three causes."""
    source = _exclusion_source()
    bare = {"resource_count": 0, "role_count": 0, "expense_count": 0}

    not_supplied = schedule_check_analyses(source)
    assert [entry for entry in not_supplied if entry["rule_id"] == "RESOURCE_COST"] == [
        {
            "rule_id": "RESOURCE_COST",
            "reason": (
                "this calculation was given no resource, role, or expense assignment facts, so no "
                "activity could be tested against the pass rule"
            ),
        }
    ]

    not_matched = schedule_check_analyses(source, assignments={"ZZ": bare})
    assert [entry for entry in not_matched if entry["rule_id"] == "RESOURCE_COST"] == [
        {"rule_id": "RESOURCE_COST", "reason": "the assignment facts this calculation was given name no activity in this input"}
    ]

    all_excluded = schedule_check_analyses(
        source, assignments={"M": bare, "W": bare, "L": bare}
    )
    assert [entry for entry in all_excluded if entry["rule_id"] == "RESOURCE_COST"] == [
        {
            "rule_id": "RESOURCE_COST",
            "reason": (
                "every activity these assignment facts name is one this analysis excludes as a "
                "milestone, WBS Summary or Level of Effort activity"
            ),
        }
    ]
    # An empty facts mapping is a caller that read the tables and found nothing assigned anywhere,
    # which is a real answer about this project and so is not the "not supplied" case.
    assert [entry for entry in schedule_check_analyses(source, assignments={}) if entry["rule_id"] == "RESOURCE_COST"] == [
        {"rule_id": "RESOURCE_COST", "reason": "the assignment facts this calculation was given name no activity in this input"}
    ]


def test_assignment_facts_are_validated_before_any_activity_is_judged():
    """A half-stated fact is refused rather than read as an assignment of a kind nobody counted."""
    source = _source(Activity("A", 1), relationships=())
    with pytest.raises(ValueError):
        resolve_schedule_check_assignments({"A": {"resource_count": 1}})
    with pytest.raises(ValueError):
        resolve_schedule_check_assignments({"A": {"resource_count": 1, "role_count": 0, "expense_count": 0, "cost": 5}})
    for bad in (-1, 1.5, True, None, "two"):
        with pytest.raises(ValueError):
            resolve_schedule_check_assignments(
                {"A": {"resource_count": bad, "role_count": 0, "expense_count": 0}}
            )
    with pytest.raises(ValueError):
        resolve_schedule_check_assignments(["A"])
    assert resolve_schedule_check_assignments(None) == {}
    # The mapping is copied: a caller that mutates its own facts afterwards cannot move a report that
    # was already built, the same way the threshold resolution copies its values.
    mutable = {"A": {"resource_count": 1, "role_count": 0, "expense_count": 0}}
    resolved = resolve_schedule_check_assignments(mutable)
    mutable["A"]["resource_count"] = 9
    assert resolved["A"]["resource_count"] == 1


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


def _threshold_payload_kwargs(**extra):
    """The identity every :func:`build_schedule_check_payload` call needs, so a threshold test
    reads as a test about thresholds."""
    kwargs = {
        "scope": {"tenant_id": "T", "project_id": "P", "project_revision": 9},
        "snapshot_id": "S-9",
        "snapshot_hash": "a" * 64,
        "calculation_run_identity": "b" * 64,
    }
    kwargs.update(extra)
    return kwargs


def test_threshold_analyses_wait_for_the_operators_value():
    """Help prints a default for Long Lags only, so Large Float and Large Durations read as unread.

    Ch.6's Check Schedule Thresholds paragraph (engineering-v26 pages.txt:16284-16286, printed
    p. 36 of 61) lets the operator set all three, and the dialog pages (printed p. 52 of 187) leave
    both of these open-ended ("greater than"). A run with no value therefore has to say it did not
    analyze - a zero count would tell the reader the schedule is clean.
    """
    source = _source(Activity("A", 30), relationships=())
    date_result = SimpleNamespace(floats={"A": SimpleNamespace(total_float=12)})
    # Assignment facts are a third independent input. Given here so the last half of this test can
    # show that a threshold value alone is what switches the threshold analyses on.
    facts = {"A": {"resource_count": 1, "role_count": 0, "expense_count": 0}}

    analyses = schedule_check_analyses(source, date_result=date_result)
    assert [entry["rule_id"] for entry in analyses] == [
        "INVALID_PROGRESS_DATE",
        "LARGE_FLOAT",
        "LARGE_DURATION",
        "RESOURCE_COST",
        "LATE_ACTIVITIES",
        "MISSING_BASELINE",
        "BASELINE_EXECUTION_INDEX",
    ]
    assert "no Large Float threshold is set" in analyses[1]["reason"]
    assert "no Large Duration threshold is set" in analyses[2]["reason"]

    findings = evaluate_schedule_checks(source, date_result=date_result)
    assert [item.rule_id.value for item in findings].count("LARGE_FLOAT") == 0
    assert [item.rule_id.value for item in findings].count("LARGE_DURATION") == 0

    # Supplied values switch both analyses on. The data-date gap and the unread baseline are left.
    thresholds = {"LARGE_FLOAT_WORKING_DAYS": 10, "LARGE_DURATION_WORKING_DAYS": 20}
    assert [entry["rule_id"] for entry in schedule_check_analyses(
        source, date_result=date_result, thresholds=thresholds, assignments=facts
    )] == [
        "INVALID_PROGRESS_DATE",
        "LATE_ACTIVITIES",
        "MISSING_BASELINE",
        "BASELINE_EXECUTION_INDEX",
    ]
    switched = evaluate_schedule_checks(source, date_result=date_result, thresholds=thresholds)
    assert {item.rule_id.value for item in switched} == {
        "OPEN_START",
        "OPEN_FINISH",
        "LARGE_FLOAT",
        "LARGE_DURATION",
    }
    payload = build_schedule_check_payload(
        switched,
        not_run=schedule_check_analyses(
            source, date_result=date_result, thresholds=thresholds, assignments=facts
        ),
        rule_populations=schedule_check_rule_populations(
            source, date_result=date_result, assignments=facts
        ),
        thresholds=thresholds,
        **_threshold_payload_kwargs(population={"activities": 1, "relationships": 0}),
    )
    assert payload["thresholds"] == {
        "LONG_LAG_WORKING_DAYS": str(LONG_LAG_WORKING_DAYS),
        "LARGE_FLOAT_WORKING_DAYS": "10",
        "LARGE_DURATION_WORKING_DAYS": "20",
    }
    listed = {rule["rule_id"]: rule for rule in payload["rules"]}
    assert listed["LARGE_FLOAT"]["count"] == 1
    assert listed["LARGE_FLOAT"]["analysed"] == 1
    assert listed["LARGE_DURATION"]["count"] == 1
    assert [entry["rule_id"] for entry in payload["not_run"]] == [
        "BASELINE_EXECUTION_INDEX",
        "INVALID_PROGRESS_DATE",
        "LATE_ACTIVITIES",
        "MISSING_BASELINE",
    ]


def test_large_float_counts_an_activity_once_over_the_value():
    """Help p. 52 counts "greater than the value you specify" and drops its three named kinds."""
    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        Activity(
            "C",
            1,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 1, 2),
            actual_finish=date(2026, 1, 6),
        ),
        Activity("W", 1, activity_type=ActivityType.WBS_SUMMARY),
        Activity("L", 1, activity_type=ActivityType.LEVEL_OF_EFFORT),
    )
    date_result = SimpleNamespace(
        floats={
            "A": SimpleNamespace(total_float=11),
            # Exactly on the value is not "greater than", so B stays a clean activity.
            "B": SimpleNamespace(total_float=10),
            "C": SimpleNamespace(total_float=90),
            "W": SimpleNamespace(total_float=90),
            "L": SimpleNamespace(total_float=90),
        }
    )

    thresholds = {"LARGE_FLOAT_WORKING_DAYS": 10}
    findings = evaluate_schedule_checks(source, date_result=date_result, thresholds=thresholds)
    large = [item for item in findings if item.rule_id is ScheduleCheckRuleId.LARGE_FLOAT]
    assert [item.activity_id for item in large] == ["A"]
    assert large[0].message == (
        "activity A has total float of 11 working days, over the 10 working-day threshold"
    )
    assert large[0].details["threshold_working_days"] == "10"
    assert large[0].details["total_float"] == "11"

    bases = schedule_check_rule_populations(source, date_result=date_result)
    # The three kinds Help removes leave the base too, so the percentage divides by four activities
    # rather than by five and reads cleaner than the schedule is.
    assert bases["LARGE_FLOAT"] == 2
    assert bases["NEGATIVE_FLOAT"] == 2


def test_large_duration_measures_remaining_work_not_the_budget():
    """Help p. 52's "remaining duration" is the work left, the same reading the CPM pass uses."""
    source = _source(
        # 40 budgeted days, 6 of them left: the analysis has to see 6.
        Activity(
            "P",
            40,
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 1, 4),
            remaining_duration=6,
        ),
        Activity("N", 40),
        Activity("Z", 4),
        Activity(
            "D",
            40,
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 1, 2),
            actual_finish=date(2026, 2, 20),
        ),
        Activity("L", 40, activity_type=ActivityType.LEVEL_OF_EFFORT),
    )

    thresholds = {"LARGE_DURATION_WORKING_DAYS": 10}
    findings = evaluate_schedule_checks(source, thresholds=thresholds)
    large = [item for item in findings if item.rule_id is ScheduleCheckRuleId.LARGE_DURATION]
    assert [item.activity_id for item in large] == ["N"]
    assert large[0].message == (
        "activity N has a remaining duration of 40 working days, over the 10 working-day threshold"
    )
    assert large[0].details["remaining_duration"] == "40"

    bases = schedule_check_rule_populations(source)
    # Completed, WBS Summary and Level of Effort are out per Help; the started and not-started
    # activities stay, whether or not their duration clears the value.
    assert bases["LARGE_DURATION"] == 3
    # No calculation is needed: a remaining duration is a stored fact. Large Float still waits,
    # because this run was given no value for it. Assignment facts are passed so this pin reads as
    # the threshold question it is; test_resource_cost_* covers what happens when they are not.
    facts = {
        key: {"resource_count": 1, "role_count": 0, "expense_count": 0}
        for key in ("P", "N", "Z", "D", "L")
    }
    assert [(entry["rule_id"], entry["reason"][:20]) for entry in schedule_check_analyses(
        source, thresholds=thresholds, assignments=facts
    )] == [
        ("INVALID_PROGRESS_DATE", "no data date is set,"),
        ("LARGE_FLOAT", "no Large Float thres"),
        ("LATE_ACTIVITIES", "this calculation was"),
        ("MISSING_BASELINE", "this calculation was"),
        ("BASELINE_EXECUTION_INDEX", "this calculation was"),
    ]
    # The activity Help excludes but nothing is assigned to is still not a finding, and the one it
    # keeps and that carries no assignment is.
    bare = {"resource_count": 0, "role_count": 0, "expense_count": 0}
    unassigned = evaluate_schedule_checks(
        source, assignments={"P": bare, "N": bare, "Z": bare, "L": bare, "D": bare}
    )
    assert [
        item.activity_id
        for item in unassigned
        if item.rule_id is ScheduleCheckRuleId.RESOURCE_COST
    ] == ["D", "N", "P", "Z"]


def test_long_lag_reads_the_operators_value_and_the_payload_echoes_it():
    """Long Lags ships Help's 352-hour figure but the same option edits it (pages.txt:16284)."""
    source = _source(
        Activity("A", 1),
        Activity("B", 1),
        relationships=(Relationship("A", "B", lag=20),),
    )

    # A 20-day lag is positive but not long at Help's shipped 352 hours, so no LONG_LAG row appears.
    assert [
        item.rule_id.value for item in evaluate_schedule_checks(source)
    ] == ["OPEN_START", "OPEN_FINISH", "POSITIVE_LAG"]
    findings = evaluate_schedule_checks(source, thresholds={"LONG_LAG_WORKING_DAYS": 10})
    long_lag = [item for item in findings if item.rule_id is ScheduleCheckRuleId.LONG_LAG]
    assert len(long_lag) == 1
    assert long_lag[0].details["threshold_working_days"] == "10"
    assert "over the 10 working-day threshold" in long_lag[0].message
    payload = build_schedule_check_payload(
        findings,
        **_threshold_payload_kwargs(
            population={"activities": 2, "relationships": 1},
            thresholds={"LONG_LAG_WORKING_DAYS": 10},
        ),
    )
    assert payload["thresholds"] == {"LONG_LAG_WORKING_DAYS": "10"}


@pytest.mark.parametrize(
    "key, value",
    [
        ("MIN_FLOAT_WORKING_DAYS", 5),
        ("LARGE_FLOAT_WORKING_DAYS", -1),
        ("LARGE_FLOAT_WORKING_DAYS", "twelve"),
        ("LARGE_FLOAT_WORKING_DAYS", None),
        ("LARGE_FLOAT_WORKING_DAYS", True),
        ("LARGE_DURATION_WORKING_DAYS", Decimal("NaN")),
        ("LARGE_DURATION_WORKING_DAYS", Decimal("Infinity")),
    ],
)
def test_unusable_threshold_values_are_refused_before_any_count(key, value):
    """A threshold that cannot be read has to fail the run, not silently widen or empty it."""
    with pytest.raises(ValueError, match="schedule check threshold"):
        evaluate_schedule_checks(_source(Activity("A", 1)), thresholds={key: value})
    with pytest.raises(ValueError, match="schedule check threshold"):
        build_schedule_check_payload(
            (), thresholds={key: value}, **_threshold_payload_kwargs()
        )


def test_hour_stated_floats_stay_out_of_the_large_float_analysis():
    """A float the calculation states in hours cannot be compared with a value in days.

    The time-aware path stamps each float with its own unit (time_schedule.py:36-47), and turning
    hours into days needs the calendar's Hours per Time Period, which the check layer is not given.
    Rather than assume an eight-hour day, the activity leaves both sides of the fraction: it is not a
    finding and it is not in the base, and if that empties the analysis the report says it did not
    run.
    """
    source = _source(Activity("A", 1), Activity("B", 1))
    hour_floats = {
        "A": SimpleNamespace(total_float_value=Decimal("12"), float_unit="working-day"),
        "B": SimpleNamespace(
            total_float_value=Decimal("96"),
            float_unit=DurationUnit.WORKING_HOUR,
            total_float_hours=Decimal("96"),
        ),
    }
    thresholds = {"LARGE_FLOAT_WORKING_DAYS": 10, "LARGE_DURATION_WORKING_DAYS": 10}

    findings = evaluate_schedule_checks(
        source, time_result=SimpleNamespace(floats=hour_floats), thresholds=thresholds
    )
    large = [item for item in findings if item.rule_id is ScheduleCheckRuleId.LARGE_FLOAT]
    assert [item.activity_id for item in large] == ["A"]
    assert schedule_check_rule_populations(
        source, time_result=SimpleNamespace(floats=hour_floats)
    )["LARGE_FLOAT"] == 1

    only_hours = SimpleNamespace(floats={"B": hour_floats["B"]})
    analyses = schedule_check_analyses(
        source, time_result=only_hours, thresholds=thresholds
    )
    gap = {entry["rule_id"]: entry["reason"] for entry in analyses}
    assert "states a total float in working days" in gap["LARGE_FLOAT"]
    assert "LARGE_DURATION" not in gap


def _early_result(**finishes):
    """A calculation answer in the shape ``schedule.py`` really returns.

    Built from the dataclasses rather than a ``SimpleNamespace`` on purpose: the Late Activities rule
    reads ``early_activities[id].finish``, the same field ``p6_activity_scheduler_outputs.py:50`` maps
    onto P6's ``remaining_early_finish_date``, and a stand-in that only carries the attribute the test
    invented is how the progress-date rule drifted from the real result.
    """
    rows = {
        activity_id: ScheduledActivity(
            activity_id=activity_id, start=finish, finish=finish, duration=1
        )
        for activity_id, finish in finishes.items()
    }
    return ScheduleResult(
        activities=rows,
        floats={},
        project_finish=max(rows.values(), key=lambda row: row.finish).finish,
        early_activities=rows,
    )


def test_late_activities_judges_both_of_helps_clauses():
    """Help p. 52 compares each activity with its baseline row, and with its plan when it has none.

    "the percentage of activities that are scheduled to finish later than the corresponding activity
    in the project baseline … it is considered to fail this test if its remaining early finish date is
    later than its planned finish date" (engineering-v26 pages.txt:30742-30749). The second clause is a
    failure of this analysis, not a separate one, so it has to appear in the same list.
    """
    source = _source(
        Activity("A", 1, planned_finish=date(2026, 3, 1)),
        Activity("B", 1, planned_finish=date(2026, 3, 1)),
        Activity("C", 1, planned_finish=date(2026, 2, 10)),
        Activity("D", 1),
        Activity("M", 0, activity_type=ActivityType.START_MILESTONE, planned_finish=date(2026, 1, 1)),
        Activity("W", 1, activity_type=ActivityType.WBS_SUMMARY, planned_finish=date(2026, 1, 1)),
        Activity("L", 1, activity_type=ActivityType.LEVEL_OF_EFFORT, planned_finish=date(2026, 1, 1)),
        relationships=(),
    )
    date_result = _early_result(
        A=date(2026, 2, 25),
        B=date(2026, 2, 25),
        C=date(2026, 2, 25),
        D=date(2026, 2, 25),
        M=date(2026, 2, 25),
        W=date(2026, 2, 25),
        L=date(2026, 2, 25),
    )
    baseline = {
        "assigned": True,
        "baseline_id": "BL-2026",
        "finishes": {
            "A": "2026-02-20",  # late against its counterpart
            "B": "2026-03-02",  # on time against its counterpart
            "M": "2026-01-01",  # excluded kinds: late, and invisible
            "W": "2026-01-01",
            "L": "2026-01-01",
        },
    }

    late = [
        item
        for item in evaluate_schedule_checks(
            source, date_result=date_result, baseline=baseline
        )
        if item.rule_id is ScheduleCheckRuleId.LATE_ACTIVITIES
    ]
    assert [item.activity_id for item in late] == ["A", "C"]
    assert late[0].message == (
        "activity A is scheduled to finish later than the project baseline "
        "(scheduled 2026-02-25, reference 2026-02-20)"
    )
    assert late[0].details["case"] == "LATER_THAN_BASELINE_FINISH"
    assert late[0].details["baseline_id"] == "BL-2026"
    assert late[1].details["case"] == "NO_BASELINE_COUNTERPART_LATER_THAN_PLAN"
    assert late[1].message == (
        "activity C has no counterpart in the project baseline and is scheduled past its planned "
        "finish (scheduled 2026-02-25, reference 2026-02-10)"
    )

    # D is not a finding and not in the base either: with neither a baseline row nor a planned finish
    # there is nothing to be late against, and counting it would report a share of a population the
    # rule never judged.
    bases = schedule_check_rule_populations(source, date_result=date_result, baseline=baseline)
    assert bases["LATE_ACTIVITIES"] == 3
    assert (
        [entry["rule_id"] for entry in schedule_check_analyses(
            source, date_result=date_result, baseline=baseline
        )
         if entry["rule_id"] == "LATE_ACTIVITIES"]
        == []
    )


def test_late_activities_reports_an_analysis_that_could_not_run_four_ways():
    """Nothing read, nothing assigned, nothing calculated, nothing judgeable: four different causes."""
    source = _source(
        Activity("A", 1, planned_finish=date(2026, 2, 1)),
        Activity("M", 0, activity_type=ActivityType.START_MILESTONE, planned_finish=date(2026, 2, 1)),
        relationships=(),
    )
    date_result = _early_result(A=date(2026, 2, 25), M=date(2026, 2, 25))
    assigned = {"assigned": True, "baseline_id": "BL", "finishes": {"A": "2026-02-01"}}

    # No facts at all is a caller that never read the baseline tables.
    assert "given no project baseline facts" in _late_reason(schedule_check_analyses(source))
    # An assigned slot that says the project has no project baseline is a fact the operator can act on,
    # and a different sentence: comparing every activity against nothing would pass them all.
    assert "no project baseline assigned" in _late_reason(
        schedule_check_analyses(
            source,
            date_result=date_result,
            baseline={"assigned": False, "baseline_id": None, "finishes": {}},
        )
    )
    # Assigned baseline, but this caller supplied no calculation, so there is no scheduled finish.
    assert "no calculated early finish date" in _late_reason(
        schedule_check_analyses(source, baseline=assigned)
    )
    # Every judgeable activity removed: only a milestone is left, and Help keeps milestones out.
    only_milestones = _source(
        Activity("M", 0, activity_type=ActivityType.START_MILESTONE, planned_finish=date(2026, 2, 1)),
        relationships=(),
    )
    assert "produced an early finish for is one this analysis can judge" in _late_reason(
        schedule_check_analyses(
            only_milestones,
            date_result=_early_result(M=date(2026, 2, 25)),
            baseline={"assigned": True, "baseline_id": "BL", "finishes": {"M": "2026-02-01"}},
        )
    )
    # A baseline that names no activity here is still an assigned baseline with a reference for nobody:
    # the activities fall to the no-counterpart clause against their own planned finish, which is why
    # an empty map is not reported as unrun.
    empty_reference = {"assigned": True, "baseline_id": "BL", "finishes": {}}
    assert (
        _late_reason(
            schedule_check_analyses(source, date_result=date_result, baseline=empty_reference)
        )
        == ""
    )
    assert schedule_check_rule_populations(
        source, date_result=date_result, baseline=empty_reference
    )["LATE_ACTIVITIES"] == 1


def _late_reason(analyses):
    """The Late Activities line of a not-run census, or absent when the analysis ran."""
    for entry in analyses:
        if entry["rule_id"] == "LATE_ACTIVITIES":
            return entry["reason"]
    return ""


def test_baseline_facts_are_validated_before_any_activity_is_judged():
    """A half-stated baseline is refused: a silent blank would move an activity to the wrong clause."""
    assert resolve_schedule_check_baseline(None) is None
    with pytest.raises(ValueError, match="must be a mapping"):
        resolve_schedule_check_baseline(["BL"])
    with pytest.raises(ValueError, match="not baseline facts"):
        resolve_schedule_check_baseline(
            {"assigned": True, "baseline_id": "BL", "finishes": {}, "planned_finish": "2026-01-01"}
        )
    with pytest.raises(ValueError, match="do not state assigned"):
        resolve_schedule_check_baseline({"baseline_id": "BL", "finishes": {}})
    with pytest.raises(ValueError, match="yes or no"):
        resolve_schedule_check_baseline({"assigned": "yes", "baseline_id": "BL", "finishes": {}})
    with pytest.raises(ValueError, match="plain baseline id"):
        resolve_schedule_check_baseline({"assigned": True, "baseline_id": "   ", "finishes": {}})
    with pytest.raises(ValueError, match="without naming it"):
        resolve_schedule_check_baseline({"assigned": True, "baseline_id": None, "finishes": {}})
    with pytest.raises(ValueError, match="must be a mapping"):
        resolve_schedule_check_baseline({"assigned": True, "baseline_id": "BL", "finishes": ["A"]})
    with pytest.raises(ValueError, match="non-empty activity id"):
        resolve_schedule_check_baseline(
            {"assigned": True, "baseline_id": "BL", "finishes": {"  ": "2026-01-01"}}
        )
    for bad in ("next tuesday", "2026-13-01", "20260101", None, 5, True):
        with pytest.raises(ValueError, match="is not a date"):
            resolve_schedule_check_baseline(
                {"assigned": True, "baseline_id": "BL", "finishes": {"A": bad}}
            )

    # An unassigned slot is a complete answer, and the only shape that may carry no id.
    assert resolve_schedule_check_baseline(
        {"assigned": False, "baseline_id": None, "finishes": {}}
    ) == {"assigned": False, "baseline_id": None, "finishes": {}, "covered": None}

    # ISO text is what the authorized read publishes, and the mapping is copied: a caller that mutates
    # its own facts afterwards cannot move a report that was already built.
    raw = {"assigned": True, "baseline_id": "  BL-1 ", "finishes": {"A": "2026-02-20"}}
    resolved = resolve_schedule_check_baseline(raw)
    assert resolved["baseline_id"] == "BL-1"
    assert resolved["finishes"] == {"A": date(2026, 2, 20)}
    raw["finishes"]["B"] = "2026-03-01"
    assert resolved["finishes"] == {"A": date(2026, 2, 20)}
    # The coverage list is optional and stays distinct from an empty one: a caller that reads only
    # windows gets ``None``, which is what makes the two baseline analyses report themselves unrun
    # instead of calling every dateless activity missing.
    assert resolved["covered"] is None
    assert resolve_schedule_check_baseline(
        {"assigned": True, "baseline_id": "BL-1", "finishes": {}, "covered": []}
    )["covered"] == set()
    assert resolve_schedule_check_baseline(
        {"assigned": True, "baseline_id": "BL-1", "finishes": {"A": "2026-02-20"}, "covered": [" A "]}
    )["covered"] == {"A"}
    with pytest.raises(ValueError, match="coverage must be a list"):
        resolve_schedule_check_baseline(
            {"assigned": True, "baseline_id": "BL", "finishes": {}, "covered": "A1"}
        )
    with pytest.raises(ValueError, match="coverage needs a non-empty activity id"):
        resolve_schedule_check_baseline(
            {"assigned": True, "baseline_id": "BL", "finishes": {}, "covered": ["  "]}
        )
    # A window the coverage list does not claim is the contradiction the list exists to catch.
    with pytest.raises(ValueError, match="does not: A1"):
        resolve_schedule_check_baseline(
            {
                "assigned": True,
                "baseline_id": "BL",
                "finishes": {"A1": "2026-02-20"},
                "covered": ["A2"],
            }
        )


def test_late_activities_reads_the_early_finish_off_the_real_result():
    """``early_activities`` decides what "scheduled to finish" means, on both result shapes.

    An As-Late-As-Possible run keeps its late dates in ``activities``, so preferring that map would
    compare the baseline with a date Help's sentence does not name. ``activities`` is only a fallback
    for a result that carries no early-pass map at all, and the calendar-aware result is read the same
    way through its own ``early_activities``.
    """
    source = _source(Activity("A", 1), relationships=())
    baseline = {"assigned": True, "baseline_id": "BL", "finishes": {"A": "2026-02-20"}}
    early = {
        "A": ScheduledActivity("A", date(2026, 2, 25), date(2026, 2, 25), 1),
    }
    late = {
        "A": ScheduledActivity("A", date(2026, 3, 10), date(2026, 3, 10), 1),
    }
    result = ScheduleResult(
        activities=late,
        floats={},
        project_finish=date(2026, 3, 10),
        early_activities=early,
        late_activities=late,
    )

    def late_findings(**kwargs):
        return [
            item
            for item in evaluate_schedule_checks(source, baseline=baseline, **kwargs)
            if item.rule_id is ScheduleCheckRuleId.LATE_ACTIVITIES
        ]

    assert [item.details["scheduled_finish"] for item in late_findings(date_result=result)] == [
        "2026-02-25"
    ]

    # A result with no early-pass map at all still answers, from the rows it does carry.
    only_activities = ScheduleResult(
        activities=late, floats={}, project_finish=date(2026, 3, 10)
    )
    assert [item.details["scheduled_finish"] for item in late_findings(date_result=only_activities)] == [
        "2026-03-10"
    ]

    # The time-aware result carries datetimes; the date it is late against is the same calendar day.
    time_rows = {
        "A": TimeScheduledActivity(
            activity_id="A",
            start=datetime(2026, 2, 25, 8, 0),
            finish=datetime(2026, 2, 25, 16, 0),
            duration=TimeQuantity.working_days(1),
        )
    }
    assert [
        item.details["scheduled_finish"]
        for item in late_findings(time_result=SimpleNamespace(early_activities=time_rows))
    ] == ["2026-02-25"]


def test_missing_baseline_lists_every_activity_the_assigned_baseline_has_no_row_for():
    """Help ch.6's "Baseline - Activities missing assigned baseline" (pages.txt:16235, :16293-16294).

    The analysis is a different question from Late Activities: it asks which activities the assigned
    baseline holds no row for, so a captured-then-added activity is a finding even when its dates are
    perfectly on plan. The book states no exclusion for it, which is why the derived kinds count too -
    they are exactly the rows an operator finds missing after a capture.
    """
    source = _source(
        Activity("A", 1, name="Erection"),
        # In the coverage list with no window: the baseline holds the row, so it is not missing.
        Activity("D", 1, name="Curing"),
        # Captured after the baseline was taken.
        Activity("B", 1, name="Rebar", status=ActivityStatus.COMPLETED),
        Activity("M", 0, name="Top out", activity_type=ActivityType.START_MILESTONE),
        Activity("W", 1, name="Structure", activity_type=ActivityType.WBS_SUMMARY),
        Activity("L", 1, name="Punch list", activity_type=ActivityType.LEVEL_OF_EFFORT),
        relationships=(),
    )
    baseline = {
        "assigned": True,
        "baseline_id": "BL-2026",
        "finishes": {"A": "2026-02-20"},
        "covered": ["A", "D", "M"],
    }

    findings = [
        item
        for item in evaluate_schedule_checks(source, baseline=baseline)
        if item.rule_id is ScheduleCheckRuleId.MISSING_BASELINE
    ]
    assert [item.activity_id for item in findings] == ["B", "L", "W"]
    assert findings[0].message == "activity B has no row in the assigned baseline BL-2026"
    # The report Help prints carries project id, activity id and activity name, so the name the input
    # states travels with the finding rather than being rebuilt downstream from an id.
    assert findings[0].details == {
        "activity_name": "Rebar",
        "baseline_id": "BL-2026",
        "activity_type": "Task Dependent",
        "status": "Completed",
    }
    assert findings[1].details["activity_type"] == "Level of Effort"

    # The analysis ran, so it is not in the census, and it needs no base of its own: it judged every
    # activity in the population, which is the number the payload already states.
    bases = schedule_check_rule_populations(source, baseline=baseline)
    assert "MISSING_BASELINE" not in bases
    assert [
        entry["rule_id"]
        for entry in schedule_check_analyses(source, baseline=baseline)
        if entry["rule_id"] == "MISSING_BASELINE"
    ] == []

    payload = build_schedule_check_payload(
        tuple(
            item
            for item in evaluate_schedule_checks(source, baseline=baseline)
            if item.rule_id is ScheduleCheckRuleId.MISSING_BASELINE
        ),
        rule_populations=bases,
        **_threshold_payload_kwargs(population={"activities": 6, "relationships": 0}),
    )
    row = {item["rule_id"]: item for item in payload["rules"]}["MISSING_BASELINE"]
    assert row["count"] == 3
    assert "analysed" not in row
    assert payload["counts"]["total"] == 3


def test_missing_baseline_keeps_three_absences_three_ways_apart():
    """No read, nothing assigned, and no coverage list are three different reports to the operator."""
    source = _source(Activity("A", 1), Activity("B", 1), relationships=())
    missing = lambda **kwargs: [  # noqa: E731 - one-line helper used three times below
        item
        for item in evaluate_schedule_checks(source, **kwargs)
        if item.rule_id is ScheduleCheckRuleId.MISSING_BASELINE
    ]
    reasons = lambda **kwargs: {  # noqa: E731
        entry["rule_id"]: entry["reason"]
        for entry in schedule_check_analyses(source, **kwargs)
    }

    assert missing() == []
    assert "no project baseline facts" in reasons()["MISSING_BASELINE"]

    assert missing(baseline={"assigned": False, "baseline_id": None, "finishes": {}, "covered": []}) == []
    assert "no project baseline assigned" in reasons(
        baseline={"assigned": False, "baseline_id": None, "finishes": {}, "covered": []}
    )["MISSING_BASELINE"]

    # Dates without coverage is the shape a caller that reads only windows produces. Scoring every
    # activity as missing from the dates would be a wrong answer, so the analysis declines instead.
    dates_only = {"assigned": True, "baseline_id": "BL", "finishes": {"A": "2026-01-01"}}
    assert missing(baseline=dates_only) == []
    assert "state finish dates but not which activities" in reasons(baseline=dates_only)["MISSING_BASELINE"]

    # An assigned baseline with no rows at all is the opposite case: every activity is missing from it,
    # and that is a report the operator can act on.
    empty = {"assigned": True, "baseline_id": "BL", "finishes": {}, "covered": []}
    assert [item.activity_id for item in missing(baseline=empty)] == ["A", "B"]
    assert missing(baseline=empty)[0].message == "activity A has no row in the assigned baseline BL"


def test_baseline_execution_index_states_helps_two_counts_not_a_share_of_findings():
    """BEI is "completed activities … against baseline activities … before the data date" (:30750-30764).

    The two counts are independent, so the pair has to travel with the rule: a row derived as
    findings-over-base would state the complement of the index and label it BEI. Help also names the
    kinds out of both sides, and a baseline row finishing after the data date is out of the denominator.
    """
    source = _source(
        Activity("A", 1, status=ActivityStatus.COMPLETED),  # due, done
        Activity("B", 1, status=ActivityStatus.IN_PROGRESS),  # due, outstanding
        Activity("C", 1),  # due, not started
        Activity("E", 1, status=ActivityStatus.COMPLETED),  # done, never in the baseline
        Activity("D", 1, status=ActivityStatus.NOT_STARTED),  # in the baseline, not due yet
        Activity("M", 0, activity_type=ActivityType.START_MILESTONE),
        Activity("W", 1, activity_type=ActivityType.WBS_SUMMARY, status=ActivityStatus.COMPLETED),
        Activity("L", 1, activity_type=ActivityType.LEVEL_OF_EFFORT, status=ActivityStatus.COMPLETED),
        relationships=(),
        schedule_options=SimpleNamespace(data_date=date(2026, 2, 1)),
    )
    baseline = {
        "assigned": True,
        "baseline_id": "BL-2026",
        "finishes": {
            "A": "2026-01-15",
            "B": "2026-01-20",
            "C": "2026-02-01",  # "before" includes the data date itself: the day is due
            "D": "2026-03-30",
            "M": "2026-01-05",
            "W": "2026-01-05",
            "L": "2026-01-05",
        },
        "covered": ["A", "B", "C", "D", "M", "W", "L"],
    }

    assert schedule_check_rule_indices(source, baseline=baseline) == {
        # A and E are the two completed activities the index can see; W and L are completed too but are
        # kinds Help takes out. The denominator is the three baseline rows due by the data date.
        "BASELINE_EXECUTION_INDEX": {"numerator": 2, "denominator": 3}
    }
    assert schedule_check_rule_populations(source, baseline=baseline)["BASELINE_EXECUTION_INDEX"] == 3

    findings = [
        item
        for item in evaluate_schedule_checks(source, baseline=baseline)
        if item.rule_id is ScheduleCheckRuleId.BASELINE_EXECUTION_INDEX
    ]
    # The index is the row; the findings are the work behind it, and they are not the numerator.
    assert [item.activity_id for item in findings] == ["B", "C"]
    assert findings[0].message == (
        "activity B was due in the baseline on 2026-01-20 and is not completed"
    )
    assert findings[0].details == {
        "case": "BASELINE_ACTIVITY_NOT_COMPLETED",
        "baseline_finish": "2026-01-20",
        "data_date": "2026-02-01",
        "baseline_id": "BL-2026",
        "bei_numerator": 2,
        "bei_denominator": 3,
        "status": "In Progress",
    }

    payload = build_schedule_check_payload(
        tuple(findings),
        rule_populations=schedule_check_rule_populations(source, baseline=baseline),
        rule_indices=schedule_check_rule_indices(source, baseline=baseline),
        **_threshold_payload_kwargs(population={"activities": 8, "relationships": 0}),
    )
    row = {item["rule_id"]: item for item in payload["rules"]}["BASELINE_EXECUTION_INDEX"]
    assert row == {
        "rule_id": "BASELINE_EXECUTION_INDEX",
        "severity": "WARNING",
        "count": 2,
        "numerator": 2,
        "denominator": 3,
        "analysed": 3,
    }
    assert payload["counts"]["total"] == 2


def test_baseline_execution_index_declines_when_it_has_no_terms():
    """No data date and nothing due are stated reasons, not an index of zero or of one hundred."""
    baseline = {
        "assigned": True,
        "baseline_id": "BL",
        "finishes": {"A": "2026-02-01"},
        "covered": ["A"],
    }
    undated = _source(Activity("A", 1), relationships=())
    reasons = {
        entry["rule_id"]: entry["reason"] for entry in schedule_check_analyses(undated, baseline=baseline)
    }
    assert "states no data date" in reasons["BASELINE_EXECUTION_INDEX"]
    assert schedule_check_rule_indices(undated, baseline=baseline) == {}

    before_everything = _source(
        Activity("A", 1), relationships=(), schedule_options=SimpleNamespace(data_date=date(2026, 1, 1))
    )
    reasons = {
        entry["rule_id"]: entry["reason"]
        for entry in schedule_check_analyses(before_everything, baseline=baseline)
    }
    assert "finishes on or before the data date" in reasons["BASELINE_EXECUTION_INDEX"]
    assert schedule_check_rule_indices(before_everything, baseline=baseline) == {}
    assert [
        item
        for item in evaluate_schedule_checks(before_everything, baseline=baseline)
        if item.rule_id is ScheduleCheckRuleId.BASELINE_EXECUTION_INDEX
    ] == []
    # The missing-baseline analysis runs on the same facts: it does not need a data date.
    assert [
        item.rule_id.value
        for item in evaluate_schedule_checks(before_everything, baseline=baseline)
        if item.rule_id is ScheduleCheckRuleId.MISSING_BASELINE
    ] == []

    # A caller cannot invent terms for an undeclared rule, or an index over nothing.
    with pytest.raises(ValueError, match="is not a declared rule"):
        build_schedule_check_payload(
            (), rule_indices={"MADE_UP": {"numerator": 1, "denominator": 2}}, **_threshold_payload_kwargs()
        )
    with pytest.raises(ValueError, match="states an index over a denominator of 0"):
        build_schedule_check_payload(
            (),
            rule_indices={"BASELINE_EXECUTION_INDEX": {"numerator": 1, "denominator": 0}},
            **_threshold_payload_kwargs(),
        )



