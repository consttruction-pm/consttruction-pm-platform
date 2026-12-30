from __future__ import annotations

"""Explicit schedule-quality checks over one authoritative calculation.

The check layer never rewrites a schedule and never calculates dates. It reads
the immutable calculation input and the already-computed result, then emits
stable rule identifiers, severities, affected facts and counts. Producers may
add rules only by appending to ``SCHEDULE_CHECK_RULES`` so every emitted
finding has a declared severity and the UI can list zero-count rules too.

This is a deliberately bounded rule set: open ends, negative float, activity
constraints, negative/positive/long relationship lag, non-Finish-to-Start
relationship types, out-of-sequence progress, dangling start and finish, and
invalid progress dates against the data date. Those are the Help analyses the
immutable calculation input can answer for; the rest of the Check Schedule
catalog is named in ``SCHEDULE_CHECK_UNEVALUATED`` on the client and in
:meth:`schedule_check_analyses`, and no rule is inferred from an unavailable
vendor fixture or from a threshold the product has no field for.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Final, Mapping, Sequence

from .constraints import ActivityConstraint, ConstraintType


class ScheduleCheckRuleId(str, Enum):
    NEGATIVE_FLOAT = "NEGATIVE_FLOAT"
    OPEN_START = "OPEN_START"
    OPEN_FINISH = "OPEN_FINISH"
    ACTIVITY_CONSTRAINT = "ACTIVITY_CONSTRAINT"
    MANDATORY_CONSTRAINT = "MANDATORY_CONSTRAINT"
    NEGATIVE_LAG = "NEGATIVE_LAG"
    # Appended in Help's own tab order (Relationships and Assignments first,
    # then Dates and Durations), because the tuple below is the payload order.
    POSITIVE_LAG = "POSITIVE_LAG"
    LONG_LAG = "LONG_LAG"
    NON_FINISH_TO_START = "NON_FINISH_TO_START"
    OUT_OF_SEQUENCE = "OUT_OF_SEQUENCE"
    DANGLING_START = "DANGLING_START"
    DANGLING_FINISH = "DANGLING_FINISH"
    INVALID_PROGRESS_DATE = "INVALID_PROGRESS_DATE"


class ScheduleCheckSeverity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


@dataclass(frozen=True)
class ScheduleCheckRule:
    rule_id: ScheduleCheckRuleId
    severity: ScheduleCheckSeverity


# The order is the presentation and payload order. A rule stays listed even
# when its count is zero so the condition set is explicit to every consumer.
SCHEDULE_CHECK_RULES: tuple[ScheduleCheckRule, ...] = (
    ScheduleCheckRule(ScheduleCheckRuleId.NEGATIVE_FLOAT, ScheduleCheckSeverity.WARNING),
    ScheduleCheckRule(ScheduleCheckRuleId.OPEN_START, ScheduleCheckSeverity.WARNING),
    ScheduleCheckRule(ScheduleCheckRuleId.OPEN_FINISH, ScheduleCheckSeverity.WARNING),
    ScheduleCheckRule(ScheduleCheckRuleId.ACTIVITY_CONSTRAINT, ScheduleCheckSeverity.INFO),
    ScheduleCheckRule(ScheduleCheckRuleId.MANDATORY_CONSTRAINT, ScheduleCheckSeverity.WARNING),
    ScheduleCheckRule(ScheduleCheckRuleId.NEGATIVE_LAG, ScheduleCheckSeverity.INFO),
    # Help v26 "Positive Lags - Relationships with a positive lag duration"
    # (engineering-v26 pages.txt:34428-34431, printed p. 124 of 187): "Mark to analyze the
    # percentage of relationships with positive lag applied. Relationships between completed
    # activities are not included in this analysis."
    ScheduleCheckRule(ScheduleCheckRuleId.POSITIVE_LAG, ScheduleCheckSeverity.INFO),
    # Help v26 "Long Lags - Relationships with a lag duration greater than"
    # (engineering-v26 pages.txt:34432-34437, printed p. 124 of 187), which Ch.6 states at
    # 352 hours (pages.txt:16223, printed p. 34 of 61). CUBI stores lag in working days, so
    # the shipped threshold is that figure at the eight-hour day the schedule composer
    # defaults to (authoritative_schedule_input_composer.py:201): 352 / 8 = 44 days.
    ScheduleCheckRule(ScheduleCheckRuleId.LONG_LAG, ScheduleCheckSeverity.WARNING),
    # Help v26 "Relationship Types - The majority of relationships should be Finish to Start"
    # (engineering-v26 pages.txt:34438-34441, printed p. 124 of 187): "Relationships between
    # completed activities are not included in this analysis."
    ScheduleCheckRule(ScheduleCheckRuleId.NON_FINISH_TO_START, ScheduleCheckSeverity.INFO),
    # Help v26 "Out of Sequence - Activities which are completed or in-progress before
    # predecessor" (engineering-v26 pages.txt:34442-34445, printed p. 124 of 187).
    ScheduleCheckRule(ScheduleCheckRuleId.OUT_OF_SEQUENCE, ScheduleCheckSeverity.WARNING),
    # Help v26 "Dangling Start - Activities with start dates that are not driven by
    # predecessors" (engineering-v26 pages.txt:34456-34461, printed p. 124 of 187): "including
    # activities with only finish-to-finish or start-to-finish relationships with their
    # predecessors".
    ScheduleCheckRule(ScheduleCheckRuleId.DANGLING_START, ScheduleCheckSeverity.WARNING),
    # Help v26 "Dangling Finish - Activities with finish dates that do not drive successorts"
    # [sic] (engineering-v26 pages.txt:34476-34481, printed p. 124 of 187).
    ScheduleCheckRule(ScheduleCheckRuleId.DANGLING_FINISH, ScheduleCheckSeverity.WARNING),
    # Help v26 "Activities with invalid progress dates" (engineering-v26 pages.txt:30734-30741,
    # printed p. 51 of 187) names the three cases this rule reports, all of them relative to
    # the data date, so the analysis is listed as not run when no data date is set.
    ScheduleCheckRule(ScheduleCheckRuleId.INVALID_PROGRESS_DATE, ScheduleCheckSeverity.WARNING),
)

_RULE_ORDER = {rule.rule_id: index for index, rule in enumerate(SCHEDULE_CHECK_RULES)}
_MANDATORY_TYPES = frozenset(
    {ConstraintType.MANDATORY_START, ConstraintType.MANDATORY_FINISH}
)
_DERIVED_ACTIVITY_TYPES = frozenset({"WBS Summary", "Level of Effort"})
_LONG_LAG_HOURS: Final = Decimal("352")
_LONG_LAG_HOURS_PER_DAY: Final = Decimal("8")
LONG_LAG_WORKING_DAYS: Final = _LONG_LAG_HOURS / _LONG_LAG_HOURS_PER_DAY
#: The thresholds this build applies to a rule whose Help value the operator sets
#: elsewhere. They are printed in the payload so no consumer has to guess that a
#: long-lag finding came out of 44 working days rather than some browser constant.
SCHEDULE_CHECK_THRESHOLDS: Final[Mapping[str, str]] = {
    "LONG_LAG_WORKING_DAYS": str(LONG_LAG_WORKING_DAYS),
}
_START_DRIVING_TYPES = frozenset({"FS", "SS"})
_FINISH_DRIVING_TYPES = frozenset({"FS", "FF"})
#: Help p.124 reports out-of-sequence for activities "which are completed or in-progress".
_PROGRESSED_STATUSES = frozenset({"In Progress", "Completed"})

#: Analyses that need an input a given calculation may not carry. The rule is then
#: reported through ``schedule_check_analyses`` instead of being listed with a zero
#: count, because a zero count reads as "checked and clean".
_DATA_DATE_RULES = (ScheduleCheckRuleId.INVALID_PROGRESS_DATE,)



@dataclass(frozen=True)
class ScheduleCheckFinding:
    rule_id: ScheduleCheckRuleId
    severity: ScheduleCheckSeverity
    message: str
    activity_id: str | None = None
    relationship_id: str | None = None
    constraint_id: str | None = None
    details: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.rule_id, ScheduleCheckRuleId):
            raise TypeError("rule_id must be a ScheduleCheckRuleId")
        if not isinstance(self.severity, ScheduleCheckSeverity):
            raise TypeError("severity must be a ScheduleCheckSeverity")
        if not isinstance(self.message, str) or not self.message:
            raise ValueError("message must be a non-empty string")

    def to_payload(self) -> dict[str, object]:
        return {
            "rule_id": self.rule_id.value,
            "severity": self.severity.value,
            "message": self.message,
            "activity_id": self.activity_id,
            "relationship_id": self.relationship_id,
            "constraint_id": self.constraint_id,
            "details": {str(key): value for key, value in sorted(self.details.items())},
        }


def evaluate_schedule_checks(
    source: object,
    *,
    date_result: object | None = None,
    time_result: object | None = None,
) -> tuple[ScheduleCheckFinding, ...]:
    """Return deterministic findings for one immutable input and result.

    ``date_result`` is a ``ScheduleResult`` and ``time_result`` is a
    ``TimeScheduleResult``. At most one is expected; both are optional so the
    input-only rules can be tested and reused without calculating a schedule.
    """
    activities = tuple(getattr(source, "activities", ()))
    relationships = tuple(getattr(source, "relationships", ()))
    constraints = tuple(getattr(source, "constraints", ()))
    activity_ids = {str(getattr(activity, "id")) for activity in activities}
    excluded = {
        str(getattr(activity, "id"))
        for activity in activities
        if _activity_type_value(activity) in _DERIVED_ACTIVITY_TYPES
    }
    has_predecessor = {
        str(getattr(relationship, "successor_id")) for relationship in relationships
    }
    has_successor = {
        str(getattr(relationship, "predecessor_id")) for relationship in relationships
    }

    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(activity_ids - excluded):
        if activity_id not in has_predecessor:
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.OPEN_START,
                    severity=ScheduleCheckSeverity.WARNING,
                    message=f"activity {activity_id} has no predecessor",
                    activity_id=activity_id,
                    details={"predecessor_count": 0},
                )
            )
        if activity_id not in has_successor:
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.OPEN_FINISH,
                    severity=ScheduleCheckSeverity.WARNING,
                    message=f"activity {activity_id} has no successor",
                    activity_id=activity_id,
                    details={"successor_count": 0},
                )
            )

    for constraint in constraints:
        _append_constraint_finding(findings, constraint)

    for relationship in relationships:
        lag = _lag_value(relationship)
        if lag < 0:
            predecessor_id = str(getattr(relationship, "predecessor_id"))
            successor_id = str(getattr(relationship, "successor_id"))
            relationship_type = _enum_value(getattr(relationship, "type", ""))
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.NEGATIVE_LAG,
                    severity=ScheduleCheckSeverity.INFO,
                    message=(
                        f"relationship {predecessor_id} -> {successor_id} "
                        f"({relationship_type}) carries a negative lag of {lag}"
                    ),
                    activity_id=successor_id,
                    relationship_id=f"{predecessor_id}->{successor_id}:{relationship_type}",
                    details={
                        "predecessor_id": predecessor_id,
                        "successor_id": successor_id,
                        "relationship_type": relationship_type,
                        "lag": str(lag),
                    },
                )
            )

    activity_index = {str(getattr(activity, "id")): activity for activity in activities}
    predecessors: dict[str, list[tuple[str, str]]] = {}
    successors: dict[str, list[tuple[str, str]]] = {}
    for relationship in relationships:
        predecessor_id = str(getattr(relationship, "predecessor_id"))
        successor_id = str(getattr(relationship, "successor_id"))
        relationship_type = _enum_value(getattr(relationship, "type", "")) or ""
        predecessors.setdefault(successor_id, []).append((predecessor_id, relationship_type))
        successors.setdefault(predecessor_id, []).append((successor_id, relationship_type))
        # Help p.124 removes "relationships between completed activities" from the lag and
        # relationship-type analyses: a link whose both ends are finished is history, not
        # logic an operator can still change.
        if _is_completed(activity_index.get(predecessor_id)) and _is_completed(
            activity_index.get(successor_id)
        ):
            continue
        lag = _lag_value(relationship)
        pair = f"{predecessor_id}->{successor_id}:{relationship_type}"
        relationship_details = {
            "predecessor_id": predecessor_id,
            "successor_id": successor_id,
            "relationship_type": relationship_type,
        }
        if lag > 0:
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.POSITIVE_LAG,
                    severity=ScheduleCheckSeverity.INFO,
                    message=(
                        f"relationship {predecessor_id} -> {successor_id} "
                        f"({relationship_type}) applies a positive lag of {lag}"
                    ),
                    activity_id=successor_id,
                    relationship_id=pair,
                    details={**relationship_details, "lag": str(lag)},
                )
            )
        if lag > LONG_LAG_WORKING_DAYS:
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.LONG_LAG,
                    severity=ScheduleCheckSeverity.WARNING,
                    message=(
                        f"relationship {predecessor_id} -> {successor_id} "
                        f"({relationship_type}) carries a lag of {lag}, over the "
                        f"{LONG_LAG_WORKING_DAYS} working-day threshold"
                    ),
                    activity_id=successor_id,
                    relationship_id=pair,
                    details={
                        **relationship_details,
                        "lag": str(lag),
                        "threshold_working_days": str(LONG_LAG_WORKING_DAYS),
                    },
                )
            )
        if relationship_type and relationship_type != "FS":
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.NON_FINISH_TO_START,
                    severity=ScheduleCheckSeverity.INFO,
                    message=(
                        f"relationship {predecessor_id} -> {successor_id} is "
                        f"{relationship_type}, not Finish to Start"
                    ),
                    activity_id=successor_id,
                    relationship_id=pair,
                    details=relationship_details,
                )
            )

    for activity_id in sorted(activity_ids - excluded):
        activity = activity_index.get(activity_id)
        # One finding per activity: every rule on Help's sheet is a percentage of
        # activities, so an activity that fails through three predecessors must not
        # be counted three times against a population counted once.
        progressed = _status_value(activity) in _PROGRESSED_STATUSES
        known_predecessors = [
            (pid, rtype) for pid, rtype in predecessors.get(activity_id, ()) if pid in activity_index
        ]
        known_successors = [
            (sid, rtype) for sid, rtype in successors.get(activity_id, ()) if sid in activity_index
        ]
        if progressed:
            open_predecessors = sorted(
                pid for pid, _ in known_predecessors if not _is_completed(activity_index.get(pid))
            )
            if open_predecessors:
                findings.append(
                    ScheduleCheckFinding(
                        rule_id=ScheduleCheckRuleId.OUT_OF_SEQUENCE,
                        severity=ScheduleCheckSeverity.WARNING,
                        message=(
                            f"activity {activity_id} is {_status_value(activity)} while "
                            f"predecessor {open_predecessors[0]} is not completed"
                        ),
                        activity_id=activity_id,
                        details={
                            "predecessor_ids": _joined_ids(open_predecessors),
                            "predecessor_count": len(open_predecessors),
                            "status": _status_value(activity) or "",
                        },
                    )
                )
        if known_predecessors and not any(
            rtype in _START_DRIVING_TYPES for _, rtype in known_predecessors
        ):
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.DANGLING_START,
                    severity=ScheduleCheckSeverity.WARNING,
                    message=(
                        f"activity {activity_id} has predecessors but none drives its start "
                        f"({_joined_ids(sorted(rtype for _, rtype in known_predecessors))})"
                    ),
                    activity_id=activity_id,
                    details={
                        "predecessor_ids": _joined_ids(sorted(pid for pid, _ in known_predecessors)),
                        "predecessor_count": len(known_predecessors),
                    },
                )
            )
        if known_successors and not any(
            rtype in _FINISH_DRIVING_TYPES for _, rtype in known_successors
        ):
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.DANGLING_FINISH,
                    severity=ScheduleCheckSeverity.WARNING,
                    message=(
                        f"activity {activity_id} has successors but none is driven by its finish "
                        f"({_joined_ids(sorted(rtype for _, rtype in known_successors))})"
                    ),
                    activity_id=activity_id,
                    details={
                        "successor_ids": _joined_ids(sorted(sid for sid, _ in known_successors)),
                        "successor_count": len(known_successors),
                    },
                )
            )

    findings.extend(_progress_date_findings(source, activity_index, activity_ids, excluded,
                                            date_result=date_result, time_result=time_result))

    if date_result is not None:
        for activity_id, value in sorted(
            getattr(date_result, "floats", {}).items(), key=lambda item: str(item[0])
        ):
            total_float = getattr(value, "total_float", None)
            if isinstance(total_float, Decimal):
                negative = total_float < 0
            elif isinstance(total_float, (int, float)) and not isinstance(total_float, bool):
                negative = total_float < 0
            else:
                negative = False
            if negative:
                findings.append(_negative_float_finding(str(activity_id), total_float))
    elif time_result is not None:
        for activity_id, value in sorted(
            getattr(time_result, "floats", {}).items(), key=lambda item: str(item[0])
        ):
            total_float = getattr(value, "total_float_value", None)
            if isinstance(total_float, Decimal) and total_float < 0:
                findings.append(_negative_float_finding(str(activity_id), total_float))

    return tuple(
        sorted(
            findings,
            key=lambda item: (
                _RULE_ORDER[item.rule_id],
                item.activity_id or "",
                item.relationship_id or "",
                item.constraint_id or "",
                item.message,
            ),
        )
    )


def schedule_check_analyses(
    source: object,
    *,
    date_result: object | None = None,
    time_result: object | None = None,
) -> tuple[dict[str, str], ...]:
    """Name the declared analyses this calculation cannot run, with the reason.

    A rule listed here is left out of the payload's ``rules`` so a consumer reads it
    as "not analyzed". Listing it with a zero count would say "analyzed and clean",
    which is the failure mode Help's own dialog avoids by graying out an analysis
    whose parameter is missing.
    """
    has_dates = date_result is not None or time_result is not None
    entries: list[dict[str, str]] = []
    for rule_id in _DATA_DATE_RULES:
        if _data_date(source) is None:
            reason = "no data date is set, so Help's progress-date cases have no reference date"
        elif not has_dates:
            reason = "the answer carries no calculated dates to compare with the data date"
        else:
            continue
        entries.append({"rule_id": rule_id.value, "reason": reason})
    return tuple(entries)


def build_schedule_check_payload(
    findings: tuple[ScheduleCheckFinding, ...],
    *,
    scope: Mapping[str, object],
    snapshot_id: str,
    snapshot_hash: str,
    calculation_run_identity: str,
    population: Mapping[str, int] | None = None,
    not_run: Sequence[Mapping[str, object]] = (),
) -> dict[str, object]:
    counts: dict[str, int] = {
        ScheduleCheckSeverity.ERROR.value: 0,
        ScheduleCheckSeverity.WARNING.value: 0,
        ScheduleCheckSeverity.INFO.value: 0,
    }
    rule_counts: dict[ScheduleCheckRuleId, int] = {
        rule.rule_id: 0 for rule in SCHEDULE_CHECK_RULES
    }
    for finding in findings:
        counts[finding.severity.value] += 1
        rule_counts[finding.rule_id] += 1
    skipped: dict[str, str] = {}
    for entry in not_run:
        rule_id = str(entry.get("rule_id", ""))
        if rule_id not in _RULE_ORDER:
            raise ValueError(f"schedule check analysis {rule_id!r} is not a declared rule")
        if rule_counts.get(ScheduleCheckRuleId(rule_id), 0):
            # A rule cannot be both unanalyzed and the source of a finding. Refusing
            # the pair is cheaper than shipping a report that contradicts itself.
            raise ValueError(f"schedule check analysis {rule_id!r} reports findings and no run")
        skipped[rule_id] = str(entry.get("reason", ""))
    return {
        "contract_version": "p6-schedule-check.v1",
        "kind": "schedule_check",
        "scope": dict(scope),
        "snapshot_id": snapshot_id,
        "snapshot_hash": snapshot_hash,
        "calculation_run_identity": calculation_run_identity,
        # Help p.34 expresses every target as a percentage of activities or
        # relationships. These are those denominators, counted from the same
        # input the findings came from so the report never guesses one.
        "population": {
            "activities": int((population or {}).get("activities", 0)),
            "relationships": int((population or {}).get("relationships", 0)),
        },
        # The values a rule divides by when Help leaves the number to the operator.
        "thresholds": dict(SCHEDULE_CHECK_THRESHOLDS),
        "counts": {"total": len(findings), **counts},
        "rules": [
            {
                "rule_id": rule.rule_id.value,
                "severity": rule.severity.value,
                "count": rule_counts[rule.rule_id],
            }
            for rule in SCHEDULE_CHECK_RULES
            if rule.rule_id.value not in skipped
        ],
        # Declared analyses that had no input to run against, so a reader can tell an
        # unchecked checkbox from a clean one.
        "not_run": [
            {"rule_id": rule_id, "reason": skipped[rule_id]} for rule_id in sorted(skipped)
        ],
        "findings": [finding.to_payload() for finding in findings],
    }



def _append_constraint_finding(
    findings: list[ScheduleCheckFinding], constraint: object
) -> None:
    if not isinstance(constraint, ActivityConstraint):
        return
    constraint_type = constraint.type.value
    mandatory = constraint.type in _MANDATORY_TYPES
    findings.append(
        ScheduleCheckFinding(
            rule_id=(
                ScheduleCheckRuleId.MANDATORY_CONSTRAINT
                if mandatory
                else ScheduleCheckRuleId.ACTIVITY_CONSTRAINT
            ),
            severity=(
                ScheduleCheckSeverity.WARNING
                if mandatory
                else ScheduleCheckSeverity.INFO
            ),
            message=(
                f"activity {constraint.activity_id} carries "
                f"{constraint_type} on {constraint.date.isoformat()}"
            ),
            activity_id=constraint.activity_id,
            details={
                "constraint_type": constraint_type,
                "constraint_date": constraint.date.isoformat(),
                "mandatory": mandatory,
            },
        )
    )


def _negative_float_finding(activity_id: str, total_float: object) -> ScheduleCheckFinding:
    return ScheduleCheckFinding(
        rule_id=ScheduleCheckRuleId.NEGATIVE_FLOAT,
        severity=ScheduleCheckSeverity.WARNING,
        message=f"activity {activity_id} has negative total float of {total_float}",
        activity_id=activity_id,
        details={"total_float": str(total_float)},
    )


def _progress_date_findings(
    source: object,
    activity_index: Mapping[str, object],
    activity_ids: set[str],
    excluded: set[str],
    *,
    date_result: object | None,
    time_result: object | None,
) -> list[ScheduleCheckFinding]:
    """Help p.51's three invalid-progress-date cases, against the calculation's data date.

    "Invalid dates for not started activities are start dates earlier than the data date.
    Invalid dates for in progress activities are remaining early start dates earlier than
    the data date or actual start dates later than the data date. Invalid dates for
    completed activities are actual finish dates later than the data date."
    """
    data_date = _data_date(source)
    if data_date is None:
        return []
    starts = _scheduled_starts(date_result, time_result)
    if starts is None:
        return []
    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(activity_ids - excluded):
        activity = activity_index.get(activity_id)
        if activity is None:
            continue
        status = _status_value(activity) or ""
        scheduled_start = starts.get(activity_id)
        actual_start = _as_date(getattr(activity, "actual_start", None))
        actual_finish = _as_date(getattr(activity, "actual_finish", None))
        cases: list[tuple[str, str, str]] = []
        if status == "Not Started":
            if scheduled_start is not None and scheduled_start < data_date:
                cases.append(
                    ("SCHEDULED_START_BEFORE_DATA_DATE", "start earlier than", scheduled_start.isoformat())
                )
        elif status == "In Progress":
            if scheduled_start is not None and scheduled_start < data_date:
                cases.append(
                    (
                        "REMAINING_EARLY_START_BEFORE_DATA_DATE",
                        "remaining early start earlier than",
                        scheduled_start.isoformat(),
                    )
                )
            if actual_start is not None and actual_start > data_date:
                cases.append(("ACTUAL_START_AFTER_DATA_DATE", "actual start later than", actual_start.isoformat()))
        elif status == "Completed":
            if actual_finish is not None and actual_finish > data_date:
                cases.append(("ACTUAL_FINISH_AFTER_DATA_DATE", "actual finish later than", actual_finish.isoformat()))
        if not cases:
            continue
        case, phrase, value = cases[0]
        findings.append(
            ScheduleCheckFinding(
                rule_id=ScheduleCheckRuleId.INVALID_PROGRESS_DATE,
                severity=ScheduleCheckSeverity.WARNING,
                message=(
                    f"activity {activity_id} is {status} with its {phrase} the data date "
                    f"({value}, data date {data_date.isoformat()})"
                ),
                activity_id=activity_id,
                details={
                    "case": case,
                    "date": value,
                    "data_date": data_date.isoformat(),
                    "status": status,
                },
            )
        )
    return findings


def _is_completed(activity: object | None) -> bool:
    return _status_value(activity) == "Completed"


def _status_value(activity: object | None) -> str | None:
    return _enum_value(getattr(activity, "status", None))


def _activity_type_value(activity: object) -> str | None:
    return _enum_value(getattr(activity, "activity_type", None))


def _joined_ids(values: Sequence[str], limit: int = 8) -> str:
    """A readable id list that cannot grow a payload without bound."""
    ordered = sorted(values)
    if len(ordered) <= limit:
        return ",".join(ordered)
    return ",".join(ordered[:limit]) + ",+" + str(len(ordered) - limit)


def _data_date(source: object) -> date | None:
    return _as_date(getattr(getattr(source, "schedule_options", None), "data_date", None))


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _scheduled_starts(
    date_result: object | None, time_result: object | None
) -> dict[str, date] | None:
    """The calculated start of every activity, or None when no calculation was given.

    Returning None rather than an empty map is what keeps "no dates were calculated"
    distinct from "no activity failed the test".
    """
    if date_result is not None:
        activities = getattr(date_result, "activities", None)
        if activities is not None and hasattr(activities, "items"):
            starts = {
                str(key): _as_date(getattr(value, "early_start", None))
                for key, value in activities.items()
            }
            return {key: value for key, value in starts.items() if value is not None}
    if time_result is not None:
        activities = getattr(time_result, "early_activities", None)
        if activities is not None and hasattr(activities, "items"):
            starts = {
                str(key): _as_date(getattr(value, "start", None))
                for key, value in activities.items()
            }
            return {key: value for key, value in starts.items() if value is not None}
    return None



def _enum_value(value: object) -> str | None:
    raw = getattr(value, "value", value)
    return raw if isinstance(raw, str) else None


def _lag_value(relationship: object) -> Decimal:
    raw = getattr(relationship, "lag", 0)
    raw = getattr(raw, "value", raw)
    try:
        return Decimal(str(raw))
    except Exception:
        return Decimal(0)


__all__ = [
    "LONG_LAG_WORKING_DAYS",
    "SCHEDULE_CHECK_RULES",
    "SCHEDULE_CHECK_THRESHOLDS",
    "ScheduleCheckFinding",
    "ScheduleCheckRule",
    "ScheduleCheckRuleId",
    "ScheduleCheckSeverity",
    "build_schedule_check_payload",
    "evaluate_schedule_checks",
    "schedule_check_analyses",
]
