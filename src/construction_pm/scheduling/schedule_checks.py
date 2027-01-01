from __future__ import annotations

"""Explicit schedule-quality checks over one authoritative calculation.

The check layer never rewrites a schedule and never calculates dates. It reads
the immutable calculation input and the already-computed result, then emits
stable rule identifiers, severities, affected facts and counts. Producers may
add rules only by appending to ``SCHEDULE_CHECK_RULES`` so every emitted
finding has a declared severity and the UI can list zero-count rules too.

This is a deliberately bounded rule set: open ends, negative and large float, activity constraints,
negative/positive/long relationship lag, non-Finish-to-Start relationship types, out-of-sequence
progress, dangling start and finish, invalid progress dates against the data date, and large
remaining durations. Those are the Help analyses the immutable calculation input can answer for; the
rest of the Check Schedule catalog is named in ``SCHEDULE_CHECK_UNEVALUATED`` on the client and in
:meth:`schedule_check_analyses`. Three analyses take a number the operator sets - Long Lags, Large
Float, Large Durations - and a rule whose number is missing is reported as not run rather than
counted against a value Help never printed.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Final, Mapping, Sequence

from .constraints import ActivityConstraint, ConstraintType
# Large Durations has to mean the same remaining work the CPM pass schedules, so it reads the core's
# own function instead of restating its rules here. Private name, same package.
from .schedule import _remaining_cpm_duration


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
    RESOURCE_COST = "RESOURCE_COST"
    DANGLING_START = "DANGLING_START"
    DANGLING_FINISH = "DANGLING_FINISH"
    INVALID_PROGRESS_DATE = "INVALID_PROGRESS_DATE"
    LARGE_FLOAT = "LARGE_FLOAT"
    LARGE_DURATION = "LARGE_DURATION"
    LATE_ACTIVITIES = "LATE_ACTIVITIES"
    # Help's chapter 6 lists "Baseline - Activities missing assigned baseline" between Late Activities
    # and Links to Closed Projects (engineering-v26 pages.txt:16234-16236) and "BEI - Baseline
    # Execution Index" in the same book's lateness list (:16262-16263, printed p. 34-35 of 61). The two
    # that the project baseline read makes possible are appended here, in that order. Links to Closed
    # Projects is not appended, and not because nobody looked: the dialog's own tab pages (printed
    # pp. 123-124, 52-53, 39 of 187) never offer it as an analysis, and CUBI has no link for such an
    # analysis to read. Both endpoints of a logic link are checked against the link's own project
    # (p6_relationship_api.py:96-98), the snapshot builder refuses an endpoint outside its activity
    # set (authoritative_schedule.py:329), and the batch path that already knows every project's finish
    # boundary (schedule_batch.py:57, consumed at authoritative_schedule_batch.py:507) raises before it
    # schedules anything as soon as a relationship leaves the project (:486-490). Reading a closed
    # project's dates is therefore the missing capability, not the analysis itself.
    MISSING_BASELINE = "MISSING_BASELINE"
    BASELINE_EXECUTION_INDEX = "BASELINE_EXECUTION_INDEX"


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
    # 352 hours (pages.txt:16223, printed p. 35 of 61). CUBI stores lag in working days, so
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
    # Help v26 "Resource / Cost - Activities that do not have an expense or a resource assigned"
    # (engineering-v26 pages.txt:34446-34453, printed p. 124 of 187): "An activity will be
    # considered to pass this test if at least one resource, role, or expense has been assigned,
    # regardless of whether any costs have been assigned to the resources or expenses. Milestones,
    # WBS Summary activities, and Level of Effort activities are not included in this analysis."
    # Assignments are not part of the schedule input, so this rule answers only when the caller
    # hands them in; without them it is listed as unanalyzed rather than counted as zero.
    ScheduleCheckRule(ScheduleCheckRuleId.RESOURCE_COST, ScheduleCheckSeverity.WARNING),
    # Help v26 "Dangling Start - Activities with start dates that are not driven by
    # predecessors" (engineering-v26 pages.txt:34456-34461, printed p. 124 of 187): "including
    # activities with only finish-to-finish or start-to-finish relationships with their
    # predecessors".
    ScheduleCheckRule(ScheduleCheckRuleId.DANGLING_START, ScheduleCheckSeverity.WARNING),
    # Help v26 "Dangling Finish - Activities with finish dates that do not drive successorts"
    # [sic] (engineering-v26 pages.txt:34476-34481, printed p. 125 of 187).
    ScheduleCheckRule(ScheduleCheckRuleId.DANGLING_FINISH, ScheduleCheckSeverity.WARNING),
    # Help v26 "Activities with invalid progress dates" (engineering-v26 pages.txt:30734-30741,
    # printed p. 52 of 187) names the three cases this rule reports, all of them relative to
    # the data date, so the analysis is listed as not run when no data date is set.
    ScheduleCheckRule(ScheduleCheckRuleId.INVALID_PROGRESS_DATE, ScheduleCheckSeverity.WARNING),
    # Help v26 "Large Float - Activities with total float greater than" (engineering-v26
    # pages.txt:30719-30723, printed p. 52 of 187): "Mark to analyze the percentage of activities
    # calculated by the scheduler to have a float duration greater than the value you specify.
    # Completed, WBS Summary, and Level of Effort activities are not included in this analysis."
    ScheduleCheckRule(ScheduleCheckRuleId.LARGE_FLOAT, ScheduleCheckSeverity.WARNING),
    # Help v26 "Large Durations - Activities that have a remaining duration greater than"
    # (engineering-v26 pages.txt:30729-30733, printed p. 52 of 187), which names the same three
    # exclusions. Unlike Large Float it reads a stored fact, so a schedule with no calculated dates
    # can still answer it.
    ScheduleCheckRule(ScheduleCheckRuleId.LARGE_DURATION, ScheduleCheckSeverity.WARNING),
    # Help v26 "Late Activities - Activities scheduled to finish later than the project baseline"
    # (engineering-v26 pages.txt:30742-30749, printed p. 52 of 187): "If an activity has no
    # corresponding activity in the project baseline, it is considered to fail this test if its
    # remaining early finish date is later than its planned finish date. Milestones, WBS Summary
    # activities, and Level of Effort activities are not included in this analysis." Like Resource /
    # Cost the fact lives outside the immutable snapshot - a baseline window is its own table and
    # which baseline is the project's is an assignment - so the analysis is listed as unrun when the
    # caller supplies neither.
    ScheduleCheckRule(ScheduleCheckRuleId.LATE_ACTIVITIES, ScheduleCheckSeverity.WARNING),
    # Help v26 "Baseline - Activities missing assigned baseline" (engineering-v26
    # pages.txt:16235, printed p. 34 of 61) and what the report is supposed to carry for it: "The
    # project ID, activity ID, and activity name for any activities missing from the assigned
    # baseline of the checked projects" (pages.txt:16293-16294, printed p. 36 of 61). The book prints
    # no exclusion clause for this one, unlike the analyses beside it, so every activity in the
    # project is judged and an activity with no baseline row is a finding.
    ScheduleCheckRule(ScheduleCheckRuleId.MISSING_BASELINE, ScheduleCheckSeverity.WARNING),
    # Help v26 "BEI - Baseline Execution Index" (engineering-v26 pages.txt:30750-30764, printed
    # p. 52 of 187): completed activities in the open project against baseline activities calculated
    # to finish before the open project's data date, with exclusions stated on both sides. It is an
    # index, not a share of failures, which is why its rule entry carries its two terms
    # (``numerator`` and ``denominator``) as well as its findings.
    ScheduleCheckRule(ScheduleCheckRuleId.BASELINE_EXECUTION_INDEX, ScheduleCheckSeverity.WARNING),
)

_RULE_ORDER = {rule.rule_id: index for index, rule in enumerate(SCHEDULE_CHECK_RULES)}
_MANDATORY_TYPES = frozenset(
    {ConstraintType.MANDATORY_START, ConstraintType.MANDATORY_FINISH}
)
_DERIVED_ACTIVITY_TYPES = frozenset({"WBS Summary", "Level of Effort"})
# Help v26 "Logic - Activities missing predecessors or successors" (engineering-v26
# pages.txt:34419-34423, printed p. 124 of 187): "Started activities and start milestones are not
# required by this analysis to have predecessors. Completed activities and WBS summary activities
# are not included in this analysis." Help names only those two kinds of exclusion on this
# parameter, so Level of Effort stays inside the Logic analysis unlike the float and constraint
# analyses below.
_LOGIC_EXCLUDED_ACTIVITY_TYPES = frozenset({"WBS Summary"})
# Help v26 "Negative Float - Activities with a total float less than 0" (engineering-v26
# pages.txt:30724-30728, printed p. 52 of 187): "Completed, WBS Summary, and Level of Effort
# activities are not included in this analysis." The Constraints tab removes the same three kinds
# from its hard and soft analyses (pages.txt:30045-30058, printed p. 39 of 187), so one set
# answers both and the two cannot disagree about what a schedule is made of.
_PROGRESS_EXCLUDED_ACTIVITY_TYPES = frozenset({"WBS Summary", "Level of Effort"})
# Help v26 takes "Milestones, WBS Summary activities, and Level of Effort activities" out of the
# Resource / Cost analysis (engineering-v26 pages.txt:34446-34453, printed p. 124 of 187): a
# milestone is not work an operator assigns. CUBI splits the book's single "Milestones" word across
# the two milestone types its activity enum carries (scheduling/activity.py:38-39), so both go.
_ASSIGNMENT_EXCLUDED_ACTIVITY_TYPES = frozenset(
    {"Start Milestone", "Finish Milestone", "WBS Summary", "Level of Effort"}
)
# Help's glossary makes a start milestone an Activity Type rather than a status (engineering-v26
# pages.txt:38838-38841, printed p. 24 of 28): "A start milestone activity marks the beginning of
# a major stage in the project."
_START_MILESTONE_ACTIVITY_TYPE: Final[str] = "Start Milestone"
# "Started activities" in the Logic clause and in the Constraints clause is the same status word
# (engineering-v26 pages.txt:34419-34423, printed p. 124 of 187): "Started activities and start
# milestones are not required by this analysis to have predecessors."
_STARTED_STATUSES = frozenset({"In Progress"})
# The third status word Help's analyses use, and the one the Baseline Execution Index counts
# (engineering-v26 pages.txt:30750-30764, printed p. 52 of 187): "the number of completed activities in
# the project".
_COMPLETED_STATUS: Final[str] = "Completed"
# Help's hard constraints are "Mandatory Start, Start On, Mandatory Finish, and Finish On" and its
# soft ones are "Start On or Before, Start On or After, Finish On or Before, Finish On or After,
# and As Late As Possible" (engineering-v26 pages.txt:30045-30058, printed p. 39 of 187). CUBI's
# enum carries no As Late As Possible, so its soft class is the four dated bounds. Both analyses
# then exempt a start-typed constraint - the three below - on an activity that has already begun.
_START_CONSTRAINT_TYPES: Final = frozenset(
    {
        ConstraintType.START_NO_EARLIER_THAN,
        ConstraintType.START_NO_LATER_THAN,
        ConstraintType.MANDATORY_START,
    }
)
_LONG_LAG_HOURS: Final = Decimal("352")
_LONG_LAG_HOURS_PER_DAY: Final = Decimal("8")
LONG_LAG_WORKING_DAYS: Final = _LONG_LAG_HOURS / _LONG_LAG_HOURS_PER_DAY
# Help names three analyses whose value the operator owns: "The Check Schedule Thresholds option
# allows you to modify the thresholds for Long Lags, Large Float, and Large Durations"
# (engineering-v26 pages.txt:16284-16286, printed p. 36 of 61).
#: Each key is the threshold a rule divides its findings by, in the working days this engine
#: stores lags and durations in.
THRESHOLD_KEYS: Final[tuple[str, ...]] = (
    "LONG_LAG_WORKING_DAYS",
    "LARGE_FLOAT_WORKING_DAYS",
    "LARGE_DURATION_WORKING_DAYS",
)
#: Threshold keys per rule, so a caller can ask "why did this analysis not run" from the rule alone.
THRESHOLD_KEY_BY_RULE: Final[Mapping[str, str]] = {
    ScheduleCheckRuleId.LONG_LAG.value: "LONG_LAG_WORKING_DAYS",
    ScheduleCheckRuleId.LARGE_FLOAT.value: "LARGE_FLOAT_WORKING_DAYS",
    ScheduleCheckRuleId.LARGE_DURATION.value: "LARGE_DURATION_WORKING_DAYS",
}
#: Only Long Lags prints a number anywhere in the corpus - 352 hours read at the eight-hour day the
#: schedule composer defaults to (authoritative_schedule_input_composer.py:201) - and no printed
#: default for Large Float or Large Durations exists in it, so the other two stay unapplied until
#: the operator supplies one. A missing threshold is reported as an analysis that did not run:
#: inventing a value would publish a percentage nothing measured.
DEFAULT_SCHEDULE_CHECK_THRESHOLDS: Final[Mapping[str, Decimal]] = {
    "LONG_LAG_WORKING_DAYS": LONG_LAG_WORKING_DAYS,
}
_START_DRIVING_TYPES = frozenset({"FS", "SS"})
_FINISH_DRIVING_TYPES = frozenset({"FS", "FF"})
#: Help p.124 reports out-of-sequence for activities "which are completed or in-progress".
_PROGRESSED_STATUSES = frozenset({"In Progress", "Completed"})

#: Analyses that need an input a given calculation may not carry. The rule is then
#: reported through ``schedule_check_analyses`` instead of being listed with a zero
#: count, because a zero count reads as "checked and clean".
_DATA_DATE_RULES = (ScheduleCheckRuleId.INVALID_PROGRESS_DATE,)
#: Rules whose count is only meaningful against a number the operator sets.
_THRESHOLD_RULES = (
    ScheduleCheckRuleId.LONG_LAG,
    ScheduleCheckRuleId.LARGE_FLOAT,
    ScheduleCheckRuleId.LARGE_DURATION,
)
#: Time-aware float records carry their own unit (time_schedule.py:44-46), and a float in working
#: hours cannot be compared with a threshold in working days without the calendar's Hours per Time
#: Period, which the check layer is not given. Such an activity is left out of both the Large Float
#: numerator and its ``analysed`` base rather than converted on an assumed day length.
_TIME_DAY_FLOAT_UNIT: Final[str] = "working-day"


def resolve_schedule_check_thresholds(
    requested: Mapping[str, object] | None = None,
) -> dict[str, Decimal]:
    """Merge the operator's threshold settings over the defaults this build applies.

    Only ``THRESHOLD_KEYS`` are accepted, and every value has to be a finite, non-negative number:
    a negative threshold would report almost every activity, a non-numeric one would report
    nothing, and either reading silently is worse than refusing the request. Absent keys stay absent
    so ``schedule_check_analyses`` can say the analysis did not run.
    """
    applied: dict[str, Decimal] = dict(DEFAULT_SCHEDULE_CHECK_THRESHOLDS)
    for key, raw in (requested or {}).items():
        if key not in THRESHOLD_KEYS:
            raise ValueError(
                f"schedule check threshold {key!r} is not one of {', '.join(THRESHOLD_KEYS)}"
            )
        if isinstance(raw, bool) or raw is None:
            raise ValueError(f"schedule check threshold {key} needs a number of working days")
        try:
            value = Decimal(str(getattr(raw, "value", raw)).strip())
        except Exception:
            raise ValueError(
                f"schedule check threshold {key} is not a number of working days: {raw!r}"
            ) from None
        if not value.is_finite() or value < 0:
            raise ValueError(
                f"schedule check threshold {key} must be a finite non-negative number of working "
                f"days, got {value}"
            )
        applied[key] = value
    return applied


# Help's Check Schedule Thresholds option is where the operator sets these numbers, and the book
# prints no default for Large Float or Large Durations (engineering-v26 pages.txt:16284-16286,
# printed p. 36 of 61; the dialog text at pages.txt:30719-30733, printed p. 52 of 187 prints none
# either), so an unset threshold is an analysis that did not run rather than one that found nothing.
def _threshold_reason(rule_id: ScheduleCheckRuleId) -> str:
    """Why a threshold rule has nothing to compare against, for the report's "Not analysed reason"."""
    label = rule_id.value.replace("_", " ").title()
    return f"no {label} threshold is set, and Help prints no default value for this analysis"


# What the Resource / Cost analysis has to know per activity, from the pass clause: "An activity will
# be considered to pass this test if at least one resource, role, or expense has been assigned,
# regardless of whether any costs have been assigned to the resources or expenses"
# (engineering-v26 pages.txt:34446-34453, printed p. 124 of 187). Three counts are the whole fact the
# rule reads - the book sends costs to a different analysis, so this rule never asks for them.
#: Each key is one assignment kind Help names, counted for one activity.
ASSIGNMENT_COUNT_KEYS: Final[tuple[str, ...]] = (
    "resource_count",
    "role_count",
    "expense_count",
)
#: Rules that need an input the schedule calculation does not carry. Like the threshold pair, they
#: read as "not analysed" instead of a clean zero when the caller cannot supply it.
_ASSIGNMENT_RULES: Final[tuple[ScheduleCheckRuleId, ...]] = (ScheduleCheckRuleId.RESOURCE_COST,)
_ASSIGNMENT_NOT_SUPPLIED: Final[str] = (
    "this calculation was given no resource, role, or expense assignment facts, so no activity could "
    "be tested against the pass rule"
)
_ASSIGNMENT_NOT_MATCHED: Final[str] = (
    "the assignment facts this calculation was given name no activity in this input"
)
_ASSIGNMENT_ALL_EXCLUDED: Final[str] = (
    "every activity these assignment facts name is one this analysis excludes as a milestone, WBS "
    "Summary or Level of Effort activity"
)


def _assignment_count(activity_id: str, key: str, raw: object) -> int:
    """One stated assignment count, refused rather than guessed at when it is not a whole number."""
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"schedule check {key} for {activity_id} needs a whole number of assignments")
    try:
        value = Decimal(str(raw).strip())
    except Exception:
        raise ValueError(
            f"schedule check {key} for {activity_id} is not a count of assignments: {raw!r}"
        ) from None
    if not value.is_finite() or value < 0 or value != value.to_integral_value():
        raise ValueError(
            f"schedule check {key} for {activity_id} must be a whole non-negative count of "
            f"assignments, got {raw!r}"
        )
    return int(value)


def resolve_schedule_check_assignments(
    requested: Mapping[str, object] | None = None,
) -> dict[str, dict[str, int]]:
    """Normalise the assignment facts a caller hands the Resource / Cost analysis.

    Every entry is an activity id mapped to all three counts named in ``ASSIGNMENT_COUNT_KEYS``. An
    activity the mapping does not name is unknown, so it leaves both the findings and the analysed
    base; an entry that states only some kinds is refused rather than completed with zeros, because a
    silent zero would turn an activity that has expenses into a reported finding. Counts are whole
    and non-negative, and an unrecognised key is refused so a caller cannot hand over a fact this
    rule would not read. ``None`` means no assignment facts at all, which
    :func:`schedule_check_analyses` reports as an analysis that did not run.
    """
    if requested is None:
        return {}
    if not isinstance(requested, Mapping):
        raise ValueError("schedule check assignments must be a mapping of activity id to counts")
    resolved: dict[str, dict[str, int]] = {}
    for raw_id, raw_counts in requested.items():
        activity_id = str(raw_id).strip()
        if not activity_id:
            raise ValueError("schedule check assignments need a non-empty activity id")
        if not isinstance(raw_counts, Mapping):
            raise ValueError(
                f"schedule check assignments for {activity_id} must be a mapping of assignment counts"
            )
        unknown = sorted(str(key) for key in raw_counts if key not in ASSIGNMENT_COUNT_KEYS)
        if unknown:
            raise ValueError(
                f"schedule check assignments for {activity_id} are not assignment counts: "
                f"{', '.join(unknown)}"
            )
        missing = [key for key in ASSIGNMENT_COUNT_KEYS if key not in raw_counts]
        if missing:
            raise ValueError(
                f"schedule check assignments for {activity_id} do not state {', '.join(missing)}"
            )
        resolved[activity_id] = {
            key: _assignment_count(activity_id, key, raw_counts[key])
            for key in ASSIGNMENT_COUNT_KEYS
        }
    return resolved


# What the Late Activities analysis has to know per activity, from the pass clause: an activity fails
# when it is "scheduled to finish later than the corresponding activity in the project baseline", and
# when the baseline has no counterpart for it, when its "remaining early finish date is later than its
# planned finish date" (engineering-v26 pages.txt:30742-30749, printed p. 52 of 187). So one date per
# baseline row is the whole fact the rule reads from outside the snapshot; the two schedule dates it
# compares that against come from the calculation and the input it was given.
#: Each key is one fact the baseline analyses state. The seam module imports this tuple the same
#: way it imports ``ASSIGNMENT_COUNT_KEYS``, so the reader and the rule cannot drift apart.
#: ``finishes`` answers Late Activities. ``covered`` is what the Baseline analysis needs beside it:
#: the ids the assigned baseline holds rows for, whether or not a row carries a window. Deriving the
#: second from the first would report a row that stores no finish as an activity the baseline never
#: covered, which is a different claim about the project, so an absent ``covered`` leaves the Baseline
#: and BEI analyses unrun rather than answering them from a fact nobody stated.
BASELINE_FACT_KEYS: Final[tuple[str, ...]] = (
    "assigned",
    "baseline_id",
    "finishes",
    "covered",
)
_BASELINE_REQUIRED_KEYS: Final[tuple[str, ...]] = ("assigned", "baseline_id", "finishes")
_LATE_RULES: Final[tuple[ScheduleCheckRuleId, ...]] = (ScheduleCheckRuleId.LATE_ACTIVITIES,)
#: The two analyses that read the baseline the way Late Activities does: outside the immutable
#: snapshot, and only once a project baseline is assigned.
_BASELINE_RULES: Final[tuple[ScheduleCheckRuleId, ...]] = (
    ScheduleCheckRuleId.MISSING_BASELINE,
    ScheduleCheckRuleId.BASELINE_EXECUTION_INDEX,
)
_LATE_NOT_SUPPLIED: Final[str] = (
    "this calculation was given no project baseline facts, so no activity could be compared with a "
    "baseline finish date"
)
_LATE_NO_BASELINE: Final[str] = (
    "the project has no project baseline assigned, so Help's comparison has no reference and its "
    "no-counterpart clause would judge every activity against nothing"
)
_LATE_NO_DATES: Final[str] = (
    "the answer carries no calculated early finish date, so neither half of the pass rule has a date "
    "to compare"
)
_LATE_ALL_EXCLUDED: Final[str] = (
    "no activity this calculation produced an early finish for is one this analysis can judge - the "
    "rest are milestones, WBS Summary or Level of Effort activities, or have no date to compare"
)
_BASELINE_NOT_SUPPLIED: Final[str] = (
    "this calculation was given no project baseline facts, so nothing could be tested for a row in "
    "the assigned baseline"
)
_BASELINE_NOT_STATED: Final[str] = (
    "the baseline facts this calculation was given state finish dates but not which activities the "
    "assigned baseline holds rows for, so an activity absent from the dates could not be told apart "
    "from a row that carries no window"
)
_BASELINE_NO_BASELINE: Final[str] = (
    "the project has no project baseline assigned, so Help's list of activities missing from the "
    "assigned baseline has no baseline to be missing from"
)
_BEI_NOT_SUPPLIED: Final[str] = (
    "this calculation was given no project baseline facts, so no baseline activity could be counted "
    "against the data date"
)
_BEI_NOT_STATED: Final[str] = (
    "the baseline facts this calculation was given do not state which activities the assigned "
    "baseline covers, so the index's denominator could not be separated from its numerator"
)
_BEI_NO_BASELINE: Final[str] = (
    "the project has no project baseline assigned, so the index has no baseline activities to measure "
    "completion against"
)
_BEI_NO_DATA_DATE: Final[str] = (
    "the schedule input states no data date, and Help's index is completed work measured against the "
    "baseline activities that fall before that date"
)
_BEI_NOTHING_DUE: Final[str] = (
    "no activity the assigned baseline covers finishes on or before the data date, so the index has "
    "nothing it expected to be done and no denominator to state a ratio over"
)


def resolve_schedule_check_baseline(
    requested: Mapping[str, object] | None = None,
) -> dict[str, object] | None:
    """Normalise the baseline facts a caller hands the Late Activities analysis.

    Three keys are required and one is optional. ``assigned`` says whether the project has a project
    baseline at all, ``baseline_id`` names it, and ``finishes`` maps an activity id to the ISO date that
    baseline gives it. An activity the mapping does not name is a baseline with no counterpart for it,
    which is the case Help wrote a second clause for - it is not the same as the baseline being
    unreadable, which is what ``None`` means here. A date that is not a date is refused rather than
    skipped: a blank baseline finish would silently move an activity into the no-counterpart clause and
    report it for a reason the book does not state. ``covered`` is optional and states the activity ids
    the baseline holds rows for; absent, the two analyses that need it report themselves unrun instead
    of inferring coverage from the dates.
    """
    if requested is None:
        return None
    if not isinstance(requested, Mapping):
        raise ValueError("schedule check baseline facts must be a mapping")
    unknown = sorted(str(key) for key in requested if key not in BASELINE_FACT_KEYS)
    if unknown:
        raise ValueError(
            f"schedule check baseline facts are not baseline facts: {', '.join(unknown)}"
        )
    missing = [key for key in _BASELINE_REQUIRED_KEYS if key not in requested]
    if missing:
        raise ValueError(f"schedule check baseline facts do not state {', '.join(missing)}")
    assigned = requested["assigned"]
    if not isinstance(assigned, bool):
        raise ValueError("schedule check baseline facts need assigned to be a yes or no")
    baseline_id = requested["baseline_id"]
    if baseline_id is not None and (
        not isinstance(baseline_id, str) or not baseline_id.strip()
    ):
        raise ValueError("schedule check baseline facts need a plain baseline id")
    if assigned and baseline_id is None:
        raise ValueError(
            "schedule check baseline facts cannot claim an assigned baseline without naming it"
        )
    raw_finishes = requested["finishes"]
    if not isinstance(raw_finishes, Mapping):
        raise ValueError("schedule check baseline finishes must be a mapping of activity id to date")
    finishes: dict[str, date] = {}
    for raw_id, raw_finish in raw_finishes.items():
        activity_id = str(raw_id).strip()
        if not activity_id:
            raise ValueError("schedule check baseline finishes need a non-empty activity id")
        parsed = _as_date(
            raw_finish if isinstance(raw_finish, (date, datetime)) else _iso_date(raw_finish)
        )
        if parsed is None:
            raise ValueError(
                f"schedule check baseline finish for {activity_id} is not a date: {raw_finish!r}"
            )
        finishes[activity_id] = parsed
    covered = requested.get("covered")
    if covered is None:
        return {
            "assigned": assigned,
            "baseline_id": None if baseline_id is None else str(baseline_id).strip(),
            "finishes": finishes,
            "covered": None,
        }
    if not isinstance(covered, (list, tuple, set, frozenset)):
        raise ValueError("schedule check baseline coverage must be a list of activity ids")
    covered_ids: set[str] = set()
    for raw_id in covered:
        activity_id = str(raw_id).strip()
        if not activity_id:
            raise ValueError("schedule check baseline coverage needs a non-empty activity id")
        covered_ids.add(activity_id)
    unlisted = sorted(set(finishes) - covered_ids)
    if unlisted:
        # A stated window without a row is the contradiction the coverage list exists to prevent: the
        # Baseline analysis would call the activity missing while Late Activities compares it.
        raise ValueError(
            "schedule check baseline finishes name activities the coverage list does not: "
            + ", ".join(unlisted)
        )
    return {
        "assigned": assigned,
        "baseline_id": None if baseline_id is None else str(baseline_id).strip(),
        "finishes": finishes,
        "covered": covered_ids,
    }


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


@dataclass(frozen=True)
class _ScheduleCheckScope:
    """The population each Help analysis is calculated over, shared by rule and base.

    ``evaluate_schedule_checks`` and :func:`schedule_check_rule_populations` read the same
    object, so a finding count and the base its percentage divides by cannot drift apart and
    a consumer is never shown a share of a population the rule did not actually look at.
    """

    activity_ids: frozenset[str]
    activity_index: Mapping[str, object]
    relationships: tuple[object, ...]
    derived_excluded: frozenset[str]
    logic_excluded: frozenset[str]
    start_exempt: frozenset[str]
    progress_excluded: frozenset[str]
    assignment_excluded: frozenset[str]
    constraint_target_ids: frozenset[str]


def _schedule_check_scope(source: object) -> _ScheduleCheckScope:
    activities = tuple(getattr(source, "activities", ()))
    ids = {str(getattr(activity, "id")) for activity in activities}
    index = {str(getattr(activity, "id")): activity for activity in activities}

    def _matching(predicate) -> frozenset[str]:
        return frozenset(
            str(getattr(activity, "id")) for activity in activities if predicate(activity)
        )

    return _ScheduleCheckScope(
        activity_ids=frozenset(ids),
        activity_index=index,
        relationships=tuple(getattr(source, "relationships", ())),
        derived_excluded=_matching(
            lambda activity: _activity_type_value(activity) in _DERIVED_ACTIVITY_TYPES
        ),
        # Help p. 124 removes Completed and WBS Summary activities from the Logic analysis.
        logic_excluded=_matching(
            lambda activity: _is_completed(activity)
            or _activity_type_value(activity) in _LOGIC_EXCLUDED_ACTIVITY_TYPES
        ),
        # "Started activities and start milestones are not required by this analysis to have
        # predecessors" - the exemption is only ever about the predecessor half.
        start_exempt=_matching(
            lambda activity: _status_value(activity) in _STARTED_STATUSES
            or _activity_type_value(activity) == _START_MILESTONE_ACTIVITY_TYPE
        ),
        # Help p. 52 removes Completed, WBS Summary and Level of Effort from the float analyses,
        # and p. 39 names the same three kinds for the hard and soft constraint analyses.
        progress_excluded=_matching(
            lambda activity: _is_completed(activity)
            or _activity_type_value(activity) in _PROGRESS_EXCLUDED_ACTIVITY_TYPES
        ),
        # Help p. 124 keeps milestones, WBS Summary and Level of Effort out of the Resource / Cost
        # analysis. Unlike the float analyses it does not exclude finished work: a completed task
        # that nobody ever assigned is still a finding the operator has to answer for.
        assignment_excluded=_matching(
            lambda activity: _activity_type_value(activity) in _ASSIGNMENT_EXCLUDED_ACTIVITY_TYPES
        ),
        # Which activities the constraint analyses are asked about at all, including an id the
        # input does not describe: a constraint on an unknown activity is still a finding, so it
        # has to sit in the base its percentage divides by.
        constraint_target_ids=frozenset(
            str(getattr(constraint, "activity_id"))
            for constraint in getattr(source, "constraints", ())
            if isinstance(constraint, ActivityConstraint)
        ),
    )


def _analysed_relationship_count(scope: _ScheduleCheckScope) -> int:
    """Count the relationships Help's lag and relationship-type analyses include.

    Each of those parameters prints "Relationships between completed activities are not included
    in this analysis" (engineering-v26 pages.txt:34424-34441, printed p. 124 of 187), so the base
    is every edge whose pair is not wholly finished. The open-end and dangling rules still read
    every edge, because Help gives them no such clause.
    """
    analysed = 0
    for relationship in scope.relationships:
        predecessor = scope.activity_index.get(str(getattr(relationship, "predecessor_id")))
        successor = scope.activity_index.get(str(getattr(relationship, "successor_id")))
        if _is_completed(predecessor) and _is_completed(successor):
            continue
        analysed += 1
    return analysed


def _progress_analysed(scope: _ScheduleCheckScope, activity_id: str) -> bool:
    """Help's float and constraint population, extended to ids the input does not carry.

    A calculated float, or a constraint written against an id the input does not describe, cannot
    be tested against Help's exclusion clause, so it stays inside both the numerator and the base
    rather than vanishing from the analysis because the input and the result disagree.
    """
    activity = scope.activity_index.get(activity_id)
    if activity is None:
        return True
    return activity_id not in scope.progress_excluded


def evaluate_schedule_checks(
    source: object,
    *,
    date_result: object | None = None,
    time_result: object | None = None,
    thresholds: Mapping[str, object] | None = None,
    assignments: Mapping[str, object] | None = None,
    baseline: Mapping[str, object] | None = None,
) -> tuple[ScheduleCheckFinding, ...]:
    """Return deterministic findings for one immutable input and result.

    ``date_result`` is a ``ScheduleResult`` and ``time_result`` is a
    ``TimeScheduleResult``. At most one is expected; both are optional so the
    input-only rules can be tested and reused without calculating a schedule.

    ``thresholds`` carries the operator's Check Schedule Thresholds settings by the key named in
    ``THRESHOLD_KEYS``. Only Long Lags has a default, so Large Float and Large Durations stay quiet
    until a value arrives; the pair of rules that did not run is reported by
    :func:`schedule_check_analyses`, which has to be given the same mapping.

    ``assignments`` carries how many resources, roles and expenses each activity has, by the keys in
    ``ASSIGNMENT_COUNT_KEYS``. Assignments are not part of a schedule input, so an absent mapping
    leaves the Resource / Cost analysis unrun rather than reporting every activity, and an activity
    the mapping does not name is left out of the analysis entirely.

    ``baseline`` carries the project baseline's own finish date per activity, by the keys in
    ``BASELINE_FACT_KEYS``. A baseline window is not part of a schedule input either, so an absent
    mapping leaves the Late Activities analysis unrun; an unassigned slot leaves it unrun for its own
    stated reason, which is a different fact about the project than an unreadable one.
    """
    applied = resolve_schedule_check_thresholds(thresholds)
    resolved_assignments = resolve_schedule_check_assignments(assignments)
    resolved_baseline = resolve_schedule_check_baseline(baseline) or {}
    long_lag_threshold = applied.get("LONG_LAG_WORKING_DAYS")
    large_float_threshold = applied.get("LARGE_FLOAT_WORKING_DAYS")
    large_duration_threshold = applied.get("LARGE_DURATION_WORKING_DAYS")
    scope = _schedule_check_scope(source)
    relationships = scope.relationships
    constraints = tuple(getattr(source, "constraints", ()))
    activity_ids = scope.activity_ids
    excluded = scope.derived_excluded
    # Help's Logic population, and the smaller set that is required to have a predecessor.
    logic_base = activity_ids - scope.logic_excluded
    open_start_base = logic_base - scope.start_exempt
    has_predecessor = {
        str(getattr(relationship, "successor_id")) for relationship in relationships
    }
    has_successor = {
        str(getattr(relationship, "predecessor_id")) for relationship in relationships
    }

    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(logic_base):
        if activity_id in open_start_base and activity_id not in has_predecessor:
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

    findings.extend(_constraint_findings_by_activity(scope, constraints))

    for relationship in relationships:
        lag = _lag_value(relationship)
        if lag < 0:
            predecessor_id = str(getattr(relationship, "predecessor_id"))
            successor_id = str(getattr(relationship, "successor_id"))
            if _is_completed(scope.activity_index.get(predecessor_id)) and _is_completed(
                scope.activity_index.get(successor_id)
            ):
                # Help p. 124: "Relationships between completed activities are not included in
                # this analysis." The same clause is applied to the positive- and long-lag rules
                # below, so a finished pair cannot be reported once and exempted the next line.
                continue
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

    activity_index = scope.activity_index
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
        if long_lag_threshold is not None and lag > long_lag_threshold:
            findings.append(
                ScheduleCheckFinding(
                    rule_id=ScheduleCheckRuleId.LONG_LAG,
                    severity=ScheduleCheckSeverity.WARNING,
                    message=(
                        f"relationship {predecessor_id} -> {successor_id} "
                        f"({relationship_type}) carries a lag of {lag}, over the "
                        f"{long_lag_threshold} working-day threshold"
                    ),
                    activity_id=successor_id,
                    relationship_id=pair,
                    details={
                        **relationship_details,
                        "lag": str(lag),
                        "threshold_working_days": str(long_lag_threshold),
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

    findings.extend(_large_duration_findings(scope, threshold=large_duration_threshold))
    findings.extend(_resource_cost_findings(scope, resolved_assignments))
    findings.extend(
        _late_activity_findings(
            scope,
            resolved_baseline,
            _scheduled_finishes(date_result, time_result) or {},
        )
    )
    findings.extend(_missing_baseline_findings(scope, resolved_baseline))
    findings.extend(
        _baseline_execution_index_findings(scope, resolved_baseline, _data_date(source))
    )
    findings.extend(
        _progress_date_findings(
            source, scope, date_result=date_result, time_result=time_result
        )
    )

    if date_result is not None:
        for activity_id, value in sorted(
            getattr(date_result, "floats", {}).items(), key=lambda item: str(item[0])
        ):
            if not _progress_analysed(scope, str(activity_id)):
                continue
            total_float = getattr(value, "total_float", None)
            if isinstance(total_float, Decimal):
                negative = total_float < 0
            elif isinstance(total_float, (int, float)) and not isinstance(total_float, bool):
                negative = total_float < 0
            else:
                negative = False
            if negative:
                findings.append(_negative_float_finding(str(activity_id), total_float))
        findings.extend(
            _large_float_findings(
                scope,
                getattr(date_result, "floats", {}),
                threshold=large_float_threshold,
                time_aware=False,
            )
        )
    elif time_result is not None:
        for activity_id, value in sorted(
            getattr(time_result, "floats", {}).items(), key=lambda item: str(item[0])
        ):
            if not _progress_analysed(scope, str(activity_id)):
                continue
            total_float = getattr(value, "total_float_value", None)
            if isinstance(total_float, Decimal) and total_float < 0:
                findings.append(_negative_float_finding(str(activity_id), total_float))
        findings.extend(
            _large_float_findings(
                scope,
                getattr(time_result, "floats", {}),
                threshold=large_float_threshold,
                time_aware=True,
            )
        )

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
    thresholds: Mapping[str, object] | None = None,
    assignments: Mapping[str, object] | None = None,
    baseline: Mapping[str, object] | None = None,
) -> tuple[dict[str, str], ...]:
    """Name the declared analyses this calculation cannot run, with the reason.

    A rule listed here is left out of the payload's ``rules`` so a consumer reads it
    as "not analyzed". Listing it with a zero count would say "analyzed and clean",
    which is the failure mode Help's own dialog avoids by graying out an analysis
    whose parameter is missing. That is why ``thresholds`` has to be the same mapping
    :func:`evaluate_schedule_checks` was given: a threshold rule counted without a value
    would otherwise arrive as a clean zero. ``assignments`` is read the same way, and an
    empty one leaves the Resource / Cost analysis unrun for the same reason.
    """
    has_dates = date_result is not None or time_result is not None
    scope = _schedule_check_scope(source)
    entries: list[dict[str, str]] = []
    for rule_id in _DATA_DATE_RULES:
        if _data_date(source) is None:
            reason = "no data date is set, so Help's progress-date cases have no reference date"
        elif not has_dates:
            reason = "the answer carries no calculated dates to compare with the data date"
        elif not _progress_date_base(scope, date_result, time_result):
            reason = (
                "no activity in this calculation states a date this analysis can judge: the scheduler "
                "placed no start for a not started activity and no remaining early start for an in "
                "progress one, and no completed activity is in the input"
            )
        else:
            continue
        entries.append({"rule_id": rule_id.value, "reason": reason})
    applied = resolve_schedule_check_thresholds(thresholds)
    calculated = date_result if date_result is not None else time_result
    # The time-aware path is the only one that stamps a unit on its floats, so it is the only one
    # whose readings have to be checked before they can be compared with a working-day value.
    time_aware = date_result is None
    for rule_id in _THRESHOLD_RULES:
        if THRESHOLD_KEY_BY_RULE[rule_id.value] not in applied:
            entries.append({"rule_id": rule_id.value, "reason": _threshold_reason(rule_id)})
            continue
        if rule_id is ScheduleCheckRuleId.LARGE_FLOAT:
            if not has_dates:
                entries.append(
                    {
                        "rule_id": rule_id.value,
                        "reason": "the answer carries no calculated float to compare with the "
                        "threshold",
                    }
                )
                continue
            if not _large_float_ids(
                scope, getattr(calculated, "floats", {}), time_aware=time_aware
            ):
                entries.append(
                    {
                        "rule_id": rule_id.value,
                        "reason": "no activity in this calculation states a total float in working "
                        "days, so the threshold has nothing to compare",
                    }
                )
                continue
        if rule_id is ScheduleCheckRuleId.LARGE_DURATION and not _large_duration_ids(scope):
            entries.append(
                {
                    "rule_id": rule_id.value,
                    "reason": "no activity in the input states a remaining duration this analysis "
                    "can read",
                }
            )
    resolved_assignments = resolve_schedule_check_assignments(assignments)
    for rule_id in _ASSIGNMENT_RULES:
        if assignments is None:
            entries.append({"rule_id": rule_id.value, "reason": _ASSIGNMENT_NOT_SUPPLIED})
            continue
        if not set(resolved_assignments) & scope.activity_ids:
            # Covers both halves of the same cause: no facts at all, and facts that describe some
            # other input. Either way there is nothing here the pass rule could be applied to.
            entries.append({"rule_id": rule_id.value, "reason": _ASSIGNMENT_NOT_MATCHED})
            continue
        if not _resource_cost_ids(scope, resolved_assignments):
            entries.append({"rule_id": rule_id.value, "reason": _ASSIGNMENT_ALL_EXCLUDED})
    resolved_baseline = resolve_schedule_check_baseline(baseline)
    for rule_id in _LATE_RULES:
        if resolved_baseline is None:
            entries.append({"rule_id": rule_id.value, "reason": _LATE_NOT_SUPPLIED})
            continue
        if resolved_baseline["assigned"] is not True:
            # Distinct from the line above on purpose: an unassigned slot is a project fact the
            # operator can act on, an unreadable store is not.
            entries.append({"rule_id": rule_id.value, "reason": _LATE_NO_BASELINE})
            continue
        if _scheduled_finishes(date_result, time_result) is None:
            entries.append({"rule_id": rule_id.value, "reason": _LATE_NO_DATES})
            continue
        if not _late_activity_ids(
            scope, resolved_baseline, _scheduled_finishes(date_result, time_result) or {}
        ):
            entries.append({"rule_id": rule_id.value, "reason": _LATE_ALL_EXCLUDED})
    data_date = _data_date(source)
    for rule_id in _BASELINE_RULES:
        if resolved_baseline is None:
            entries.append(
                {
                    "rule_id": rule_id.value,
                    "reason": (
                        _BASELINE_NOT_SUPPLIED
                        if rule_id is ScheduleCheckRuleId.MISSING_BASELINE
                        else _BEI_NOT_SUPPLIED
                    ),
                }
            )
            continue
        if resolved_baseline["assigned"] is not True:
            entries.append(
                {
                    "rule_id": rule_id.value,
                    "reason": (
                        _BASELINE_NO_BASELINE
                        if rule_id is ScheduleCheckRuleId.MISSING_BASELINE
                        else _BEI_NO_BASELINE
                    ),
                }
            )
            continue
        if resolved_baseline["covered"] is None:
            # Both analyses need the coverage list on principle, not just where it is convenient:
            # inferring it from the finish dates would let one seam state two different facts about
            # the same project, and the Baseline row would report a dateless row as no row.
            entries.append(
                {
                    "rule_id": rule_id.value,
                    "reason": (
                        _BASELINE_NOT_STATED
                        if rule_id is ScheduleCheckRuleId.MISSING_BASELINE
                        else _BEI_NOT_STATED
                    ),
                }
            )
            continue
        if rule_id is ScheduleCheckRuleId.MISSING_BASELINE:
            # Nothing to say why this one would not run beyond the three gates above: an assigned
            # baseline that covers every activity is a clean answer, not an unanalysed one.
            continue
        if data_date is None:
            entries.append({"rule_id": rule_id.value, "reason": _BEI_NO_DATA_DATE})
            continue
        if _bei_terms(scope, resolved_baseline, data_date) is None:
            entries.append({"rule_id": rule_id.value, "reason": _BEI_NOTHING_DUE})
    return tuple(entries)


def schedule_check_rule_populations(
    source: object,
    *,
    date_result: object | None = None,
    time_result: object | None = None,
    assignments: Mapping[str, object] | None = None,
    baseline: Mapping[str, object] | None = None,
) -> dict[str, int]:
    """Return the population each excluded rule actually analysed, keyed by rule id.

    Help prints an exclusion clause on most of its analyses - "Completed, WBS Summary, and Level
    of Effort activities are not included in this analysis" (printed p. 52 and p. 39 of 187),
    "Relationships between completed activities are not included in this analysis" (p. 124) - and
    a percentage over the whole project would then divide a shrunken numerator by an unshrunk
    denominator: a schedule of mostly finished work reads as clean without anything being checked
    harder. A rule absent from this mapping has no exclusion clause, so its base stays the
    payload's ``population``. The Resource / Cost base shrinks twice over - once for the kinds Help
    excludes and again for the activities this caller's assignment facts say nothing about.
    """
    scope = _schedule_check_scope(source)
    relationships_analysed = _analysed_relationship_count(scope)
    logic_base = scope.activity_ids - scope.logic_excluded
    # Every activity-centred rule that drops only the derived types - the dangling pair, the
    # out-of-sequence pair and the progress-date cases - reads this base.
    structure_base = scope.activity_ids - scope.derived_excluded
    # Help's constraint analyses are a percentage of the activities left after its own
    # exclusions, plus any id a constraint names that the input never described.
    constraint_base = (scope.activity_ids - scope.progress_excluded) | (
        scope.constraint_target_ids - scope.activity_ids
    )
    populations: dict[str, int] = {
        ScheduleCheckRuleId.OPEN_START.value: len(logic_base - scope.start_exempt),
        ScheduleCheckRuleId.OPEN_FINISH.value: len(logic_base),
        ScheduleCheckRuleId.MANDATORY_CONSTRAINT.value: len(constraint_base),
        ScheduleCheckRuleId.ACTIVITY_CONSTRAINT.value: len(constraint_base),
        ScheduleCheckRuleId.NEGATIVE_LAG.value: relationships_analysed,
        ScheduleCheckRuleId.POSITIVE_LAG.value: relationships_analysed,
        ScheduleCheckRuleId.LONG_LAG.value: relationships_analysed,
        ScheduleCheckRuleId.NON_FINISH_TO_START.value: relationships_analysed,
        ScheduleCheckRuleId.OUT_OF_SEQUENCE.value: len(structure_base),
        ScheduleCheckRuleId.DANGLING_START.value: len(structure_base),
        ScheduleCheckRuleId.DANGLING_FINISH.value: len(structure_base),
        # Only the activities whose reference date this calculation actually states: a not started
        # activity the scheduler never placed, or an in progress activity on a shape with no remaining
        # early start, leaves the base rather than passing on a comparison nobody made.
        ScheduleCheckRuleId.INVALID_PROGRESS_DATE.value: len(
            _progress_date_base(scope, date_result, time_result)
        ),
        # Both duration analyses state their own base because both carry an exclusion clause, so a
        # reader divides by what was measurable rather than by the whole project.
        ScheduleCheckRuleId.LARGE_DURATION.value: len(_large_duration_ids(scope)),
        # Only the activities this caller's facts describe can be judged, so an incomplete read
        # shrinks the base instead of inventing unassigned work.
        ScheduleCheckRuleId.RESOURCE_COST.value: len(
            _resource_cost_ids(scope, resolve_schedule_check_assignments(assignments))
        ),
        # The same set the findings loop walks, so a late percentage never divides by activities the
        # rule refused to judge. An unassigned or unreadable baseline leaves this at zero, which
        # :func:`schedule_check_analyses` reports as an analysis that did not run.
        ScheduleCheckRuleId.LATE_ACTIVITIES.value: len(
            _late_activity_ids(
                scope,
                resolve_schedule_check_baseline(baseline) or {},
                _scheduled_finishes(date_result, time_result) or {},
            )
        ),
        # BEI's base is its own denominator - the baseline activities the data date expected done - so
        # the row divides by exactly the set the index was built from. The Baseline analysis states no
        # exclusion clause in the book, so it has no entry here and keeps the payload's population.
        ScheduleCheckRuleId.BASELINE_EXECUTION_INDEX.value: int(
            (
                _bei_terms(
                    scope,
                    resolve_schedule_check_baseline(baseline) or {},
                    _data_date(source),
                )
                or {}
            ).get("denominator", 0)
        ),
    }
    calculated = date_result if date_result is not None else time_result
    if calculated is not None:
        # Help p. 52 counts "activities calculated by the scheduler", so the float analyses are
        # measured over the activities this calculation produced a float for.
        populations[ScheduleCheckRuleId.NEGATIVE_FLOAT.value] = len(
            {
                str(activity_id)
                for activity_id in getattr(calculated, "floats", {})
                if _progress_analysed(scope, str(activity_id))
            }
        )
        populations[ScheduleCheckRuleId.LARGE_FLOAT.value] = len(
            _large_float_ids(
                scope,
                getattr(calculated, "floats", {}),
                time_aware=date_result is None,
            )
        )
    return populations


def schedule_check_rule_indices(
    source: object,
    *,
    baseline: Mapping[str, object] | None = None,
) -> dict[str, dict[str, int]]:
    """The terms each index-style rule is a ratio of, keyed by rule id.

    Every other row in Help's sheet is a count of findings over a base, so it needs no terms of its
    own. BEI is the exception: the book defines it as "the number of completed activities in the
    project against the number of baseline activities calculated to finish before the open project's
    data date" (engineering-v26 pages.txt:30750-30764, printed p. 52 of 187), and those two counts are
    independent - completed work the baseline never covered raises the numerator without touching the
    denominator. A reader that divided findings by the base would print the complement of the index and
    call it BEI, so the pair travels with the rule. An index that has no terms - no baseline, no data
    date, nothing due - carries no key, which is the same state :func:`schedule_check_analyses` reports
    as an analysis that did not run.
    """
    scope = _schedule_check_scope(source)
    terms = _bei_terms(scope, resolve_schedule_check_baseline(baseline) or {}, _data_date(source))
    if terms is None:
        return {}
    return {
        ScheduleCheckRuleId.BASELINE_EXECUTION_INDEX.value: {
            "numerator": int(terms["numerator"]),
            "denominator": int(terms["denominator"]),
        }
    }


def _rule_entry(
    rule: ScheduleCheckRule,
    count: int,
    populations: Mapping[str, int],
    indices: Mapping[str, Mapping[str, int]] | None = None,
) -> dict[str, object]:
    """One rule's answer, plus the population its count is a share of when they differ.

    ``indices`` carries the two terms of an index-style rule; only BEI uses it today. A rule absent from
    it states a plain finding count, which is what every other row in Help's sheet is.

    ``analysed`` is absent unless the engine shrank that rule's population to honour one of
    Help's exclusion clauses, so an old consumer divides by the payload's ``population`` exactly as
    it did before. A count larger than its own base is refused here rather than shipped: it means
    a rule's loop and its base drifted apart, and a report that divides by one while counting the
    other is worse than no report.
    """
    entry: dict[str, object] = {
        "rule_id": rule.rule_id.value,
        "severity": rule.severity.value,
        "count": count,
    }
    terms = (indices or {}).get(rule.rule_id.value)
    if terms is not None:
        # An index row states the two numbers it is a ratio of. ``count`` stays the findings count the
        # payload derives from the finding list, so the terms cannot be read as a share of it: a
        # schedule that has completed work the baseline never covers reports more completed activities
        # than it has baseline rows, and only the pair says that.
        numerator = int(terms.get("numerator", 0))
        denominator = int(terms.get("denominator", 0))
        if denominator < 1 or numerator < 0:
            raise ValueError(
                f"schedule check rule {rule.rule_id.value} states an index over a denominator of "
                f"{denominator}"
            )
        entry["numerator"] = numerator
        entry["denominator"] = denominator
    base = populations.get(rule.rule_id.value)
    if base is None:
        return entry
    if base < count:
        raise ValueError(
            f"schedule check rule {rule.rule_id.value} reports {count} findings over an analysed "
            f"base of {base}"
        )
    entry["analysed"] = int(base)
    return entry


def build_schedule_check_payload(
    findings: tuple[ScheduleCheckFinding, ...],
    *,
    scope: Mapping[str, object],
    snapshot_id: str,
    snapshot_hash: str,
    calculation_run_identity: str,
    population: Mapping[str, int] | None = None,
    not_run: Sequence[Mapping[str, object]] = (),
    rule_populations: Mapping[str, int] | None = None,
    rule_indices: Mapping[str, Mapping[str, int]] | None = None,
    thresholds: Mapping[str, object] | None = None,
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
    populations: dict[str, int] = {}
    for rule_id, base in (rule_populations or {}).items():
        if rule_id not in _RULE_ORDER:
            raise ValueError(f"schedule check base {rule_id!r} is not a declared rule")
        populations[rule_id] = int(base)
    indices: dict[str, dict[str, int]] = {}
    for rule_id, terms in (rule_indices or {}).items():
        if rule_id not in _RULE_ORDER:
            raise ValueError(f"schedule check index {rule_id!r} is not a declared rule")
        indices[rule_id] = {str(key): int(value) for key, value in terms.items()}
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
        # Help's parameter sheet expresses every target as a percentage of activities or
        # relationships (printed p. 124 and p. 52 of 187). These are the whole-project
        # denominators, counted from the same input the findings came from so the report never
        # guesses one; a rule whose own analysis excluded part of that population carries its
        # true base in ``rules[].analysed``.
        "population": {
            "activities": int((population or {}).get("activities", 0)),
            "relationships": int((population or {}).get("relationships", 0)),
        },
        # The values the threshold rules were actually counted against. Echoed per run rather than
        # read from a constant so a report cannot claim a percentage measured with a number the
        # engine did not use; a rule with no value appears in ``not_run`` and has no key here.
        "thresholds": {
            key: str(value)
            for key, value in resolve_schedule_check_thresholds(thresholds).items()
        },
        "counts": {"total": len(findings), **counts},
        "rules": [
            _rule_entry(rule, rule_counts[rule.rule_id], populations, indices)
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



def _constraint_findings_by_activity(
    scope: _ScheduleCheckScope, constraints: tuple[object, ...]
) -> list[ScheduleCheckFinding]:
    """Help's two constraint analyses, one finding per activity.

    The Constraints tab analyses "the percentage of activities that have constraints applied" and
    removes "Completed activities, WBS Summary activities, Level of Effort activities, and start
    constraints on started activities" from both of them (engineering-v26 pages.txt:30045-30058,
    printed p. 39 of 187). Counting one finding per constraint would let an activity with three
    constraints weigh three times against a population counted once, which is the mistake the
    activity-centred rules above already refuse.
    """
    kept: dict[str, dict[str, list[str]]] = {}
    for constraint in constraints:
        if not isinstance(constraint, ActivityConstraint):
            continue
        activity = scope.activity_index.get(constraint.activity_id)
        if not _progress_analysed(scope, constraint.activity_id):
            continue
        if (
            constraint.type in _START_CONSTRAINT_TYPES
            and activity is not None
            and _status_value(activity) in _STARTED_STATUSES
        ):
            # "start constraints applied to started activities are not included in this analysis".
            continue
        bucket = kept.setdefault(
            constraint.activity_id, {"hard": [], "soft": [], "hard_dates": [], "soft_dates": []}
        )
        if constraint.type in _MANDATORY_TYPES:
            bucket["hard"].append(constraint.type.value)
            bucket["hard_dates"].append(constraint.date.isoformat())
        else:
            bucket["soft"].append(constraint.type.value)
            bucket["soft_dates"].append(constraint.date.isoformat())
    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(kept):
        bucket = kept[activity_id]
        for mandatory, types, dates in (
            (True, bucket["hard"], bucket["hard_dates"]),
            (False, bucket["soft"], bucket["soft_dates"]),
        ):
            if not types:
                continue
            joined_types = _joined_ids(sorted(set(types)))
            joined_dates = _joined_ids(sorted(set(dates)))
            findings.append(
                ScheduleCheckFinding(
                    rule_id=(
                        ScheduleCheckRuleId.MANDATORY_CONSTRAINT
                        if mandatory
                        else ScheduleCheckRuleId.ACTIVITY_CONSTRAINT
                    ),
                    severity=(
                        ScheduleCheckSeverity.WARNING if mandatory else ScheduleCheckSeverity.INFO
                    ),
                    message=(
                        f"activity {activity_id} carries "
                        f"{'constraint' if len(types) == 1 else 'constraints'} {joined_types} "
                        f"on {joined_dates}"
                    ),
                    activity_id=activity_id,
                    details={
                        "constraint_types": joined_types,
                        "constraint_dates": joined_dates,
                        "constraint_count": len(types),
                        "mandatory": mandatory,
                    },
                )
            )
    return findings


def _negative_float_finding(activity_id: str, total_float: object) -> ScheduleCheckFinding:
    return ScheduleCheckFinding(
        rule_id=ScheduleCheckRuleId.NEGATIVE_FLOAT,
        severity=ScheduleCheckSeverity.WARNING,
        message=f"activity {activity_id} has negative total float of {total_float}",
        activity_id=activity_id,
        details={"total_float": str(total_float)},
    )


def _float_working_days(value: object, *, time_aware: bool) -> Decimal | None:
    """One activity's total float in working days, or None when the record is not readable as days.

    The date path stores total float as a count of working days. The time path stamps every float
    with the unit its activity was scheduled in (time_schedule.py:36-47), and a working-hour float
    only becomes days through the calendar's Hours per Time Period, which this layer is not given.
    Such an activity is left out of Large Float entirely - numerator and base both - rather than
    converted on an assumed day length, which would report a percentage nothing measured.
    """
    if not time_aware:
        raw: object = getattr(value, "total_float", None)
    else:
        if _enum_value(getattr(value, "float_unit", None)) != _TIME_DAY_FLOAT_UNIT:
            return None
        raw = getattr(value, "total_float_value", None)
    if isinstance(raw, bool) or not isinstance(raw, (Decimal, int, float)):
        return None
    try:
        return Decimal(str(raw))
    except Exception:
        return None


def _large_float_ids(
    scope: _ScheduleCheckScope, floats: object, *, time_aware: bool
) -> set[str]:
    """The activities Help's Large Float analysis can read a float for.

    Help p. 52 excludes Completed, WBS Summary and Level of Effort activities, and Ch.6 counts the
    analysis over "activities calculated by the scheduler", so an id with no float record is outside
    the base. An id the calculation produced a float for but the input never described stays inside,
    exactly as it does for Negative Float - the two float rules cannot disagree about their
    population.
    """
    if not isinstance(floats, Mapping):
        return set()
    return {
        str(activity_id)
        for activity_id, value in floats.items()
        if _progress_analysed(scope, str(activity_id))
        and _float_working_days(value, time_aware=time_aware) is not None
    }


def _large_float_findings(
    scope: _ScheduleCheckScope,
    floats: object,
    *,
    threshold: Decimal | None,
    time_aware: bool,
) -> list[ScheduleCheckFinding]:
    """Help p. 52's "Large Float": activities whose total float is greater than the operator's value.

    The comparison is strict because Help says "greater than", so an activity sitting exactly on the
    threshold is not a finding. One activity is one finding whatever its float, matching the
    percentage-of-activities wording the parameter sheet uses.
    """
    if threshold is None:
        return []
    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(_large_float_ids(scope, floats, time_aware=time_aware)):
        days = _float_working_days(floats[activity_id], time_aware=time_aware)  # type: ignore[index]
        if days is None or days <= threshold:
            continue
        findings.append(
            ScheduleCheckFinding(
                rule_id=ScheduleCheckRuleId.LARGE_FLOAT,
                severity=ScheduleCheckSeverity.WARNING,
                message=(
                    f"activity {activity_id} has total float of {days} working days, over the "
                    f"{threshold} working-day threshold"
                ),
                activity_id=activity_id,
                details={
                    "total_float": str(days),
                    "threshold_working_days": str(threshold),
                },
            )
        )
    return findings


def _remaining_duration_days(activity: object) -> Decimal | None:
    """Remaining duration in working days, or None when the input does not state one.

    This is the reading the CPM pass itself uses: Remaining Duration once an activity has started,
    nothing after it finishes, otherwise the budgeted duration (schedule.py:83-94). Sharing that one
    function is what keeps the analysis and the schedule from disagreeing about "remaining".
    """
    try:
        raw: object = _remaining_cpm_duration(activity)  # type: ignore[arg-type]
    except (AttributeError, TypeError):
        return None
    if isinstance(raw, bool) or not isinstance(raw, (Decimal, int, float)):
        return None
    try:
        return Decimal(str(raw))
    except Exception:
        return None


def _large_duration_ids(scope: _ScheduleCheckScope) -> set[str]:
    """The activities Help's Large Durations analysis can read a remaining duration for."""
    return {
        activity_id
        for activity_id in scope.activity_ids - scope.progress_excluded
        if _remaining_duration_days(scope.activity_index.get(activity_id)) is not None
    }


def _large_duration_findings(
    scope: _ScheduleCheckScope, *, threshold: Decimal | None
) -> list[ScheduleCheckFinding]:
    """Help p. 52's "Large Durations": activities whose remaining duration exceeds the value.

    A stored fact, so unlike the float analyses this one answers a schedule that has never been
    calculated - which is why it needs the operator's threshold rather than a date result to know
    whether it ran at all.
    """
    if threshold is None:
        return []
    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(_large_duration_ids(scope)):
        days = _remaining_duration_days(scope.activity_index.get(activity_id))
        if days is None or days <= threshold:
            continue
        activity = scope.activity_index.get(activity_id)
        findings.append(
            ScheduleCheckFinding(
                rule_id=ScheduleCheckRuleId.LARGE_DURATION,
                severity=ScheduleCheckSeverity.WARNING,
                message=(
                    f"activity {activity_id} has a remaining duration of {days} working days, over "
                    f"the {threshold} working-day threshold"
                ),
                activity_id=activity_id,
                details={
                    "remaining_duration": str(days),
                    "threshold_working_days": str(threshold),
                    "activity_type": _activity_type_value(activity) or "",
                    "status": _status_value(activity) or "",
                },
            )
        )
    return findings


def _resource_cost_ids(
    scope: _ScheduleCheckScope, assignments: Mapping[str, Mapping[str, int]]
) -> set[str]:
    """The activities Help's Resource / Cost analysis can judge: its population, described by facts.

    An activity the assignment facts never mention is unknown rather than unassigned, so it leaves the
    base with the excluded kinds instead of becoming a finding. The rule's findings and the percentage
    it divides by both come from this one set.
    """
    judged = scope.activity_ids - scope.assignment_excluded
    return {activity_id for activity_id in judged if activity_id in assignments}


def _resource_cost_findings(
    scope: _ScheduleCheckScope, assignments: Mapping[str, Mapping[str, int]]
) -> list[ScheduleCheckFinding]:
    """Help p. 124's "Resource / Cost": activities with not one resource, role, or expense assigned.

    The book says what such an activity costs the plan - "These activities might contribute to the
    miscalculation of project costs" (engineering-v26 pages.txt:34446-34453, printed p. 124 of 187) -
    and passes an activity on any single assignment of any of the three kinds, so the counts are
    reported but never weighted: two resources do not make an activity twice as assigned as one.
    """
    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(_resource_cost_ids(scope, assignments)):
        counts = assignments[activity_id]
        if any(counts[key] for key in ASSIGNMENT_COUNT_KEYS):
            continue
        activity = scope.activity_index.get(activity_id)
        findings.append(
            ScheduleCheckFinding(
                rule_id=ScheduleCheckRuleId.RESOURCE_COST,
                severity=ScheduleCheckSeverity.WARNING,
                message=f"activity {activity_id} has no resource, role, or expense assigned",
                activity_id=activity_id,
                details={
                    **{key: counts[key] for key in ASSIGNMENT_COUNT_KEYS},
                    "activity_type": _activity_type_value(activity) or "",
                    "status": _status_value(activity) or "",
                },
            )
        )
    return findings


def _late_activity_ids(
    scope: _ScheduleCheckScope,
    facts: Mapping[str, object] | None,
    finishes: Mapping[str, date] | None,
) -> set[str]:
    """The activities Help's Late Activities analysis can judge, feeding both count and base.

    Three things have to line up before an activity is judged at all: it is not one of the kinds the
    book removes - the same "Milestones, WBS Summary activities, and Level of Effort activities"
    sentence as the Resource / Cost analysis (engineering-v26 pages.txt:34446-34453 and :30742-30749),
    so one exclusion set answers both and the two cannot disagree about what a schedule is made of - the
    calculation placed an early finish for it, and it has a reference to be late against: a baseline row
    for the same activity, or its own planned finish for the no-counterpart clause. An activity with
    neither leaves the numerator and the base instead of passing quietly.
    """
    if not facts or facts.get("assigned") is not True or finishes is None:
        return set()
    baseline_finishes = facts["finishes"]  # type: ignore[index]
    judged: set[str] = set()
    for activity_id in scope.activity_ids - scope.assignment_excluded:
        if activity_id not in finishes:
            continue
        if activity_id in baseline_finishes:  # type: ignore[operator]
            judged.add(activity_id)
            continue
        activity = scope.activity_index.get(activity_id)
        if _as_date(getattr(activity, "planned_finish", None)) is not None:
            judged.add(activity_id)
    return judged


def _late_activity_findings(
    scope: _ScheduleCheckScope,
    facts: Mapping[str, object],
    finishes: Mapping[str, date],
) -> list[ScheduleCheckFinding]:
    """Help p.52's "Late Activities": work scheduled past the baseline, or past plan with no baseline row.

    Both clauses are the same comparison against a different reference, which is why one loop answers
    them and one detail key records which: the book treats the no-counterpart case as a failure of this
    test rather than as a separate analysis, so it must not disappear from the report. The date the
    activity was late against is printed beside the scheduled one, because a percentage without the
    reference tells an operator nothing they can act on.
    """
    findings: list[ScheduleCheckFinding] = []
    if not facts or facts.get("assigned") is not True:
        # No baseline read, or a project with nothing assigned: the analysis is not run, and
        # :func:`schedule_check_analyses` is what says so. Nothing here may be counted against an
        # empty reference.
        return findings
    baseline_finishes = facts["finishes"]  # type: ignore[assignment]
    baseline_id = str(facts.get("baseline_id") or "")
    for activity_id in sorted(_late_activity_ids(scope, facts, finishes)):
        scheduled = finishes[activity_id]
        activity = scope.activity_index.get(activity_id)
        reference = baseline_finishes.get(activity_id)  # type: ignore[union-attr]
        if reference is None:
            reference = _as_date(getattr(activity, "planned_finish", None))
            case = "NO_BASELINE_COUNTERPART_LATER_THAN_PLAN"
            phrase = "has no counterpart in the project baseline and is scheduled past its planned finish"
        else:
            case = "LATER_THAN_BASELINE_FINISH"
            phrase = "is scheduled to finish later than the project baseline"
        if reference is None or scheduled <= reference:
            continue
        findings.append(
            ScheduleCheckFinding(
                rule_id=ScheduleCheckRuleId.LATE_ACTIVITIES,
                severity=ScheduleCheckSeverity.WARNING,
                message=(
                    f"activity {activity_id} {phrase} "
                    f"(scheduled {scheduled.isoformat()}, reference {reference.isoformat()})"
                ),
                activity_id=activity_id,
                details={
                    "case": case,
                    "scheduled_finish": scheduled.isoformat(),
                    "reference_finish": reference.isoformat(),
                    "baseline_id": baseline_id,
                    "activity_type": _activity_type_value(activity) or "",
                    "status": _status_value(activity) or "",
                },
            )
        )
    return findings


def _baseline_is_assigned(facts: Mapping[str, object] | None) -> bool:
    """Whether the caller stated a baseline the analyses can measure against."""
    return bool(facts) and facts.get("assigned") is True


def _baseline_coverage(
    facts: Mapping[str, object] | None
) -> frozenset[str] | None:
    """The activity ids the assigned baseline holds rows for, or ``None`` when unstated.

    Absent is kept distinct from empty: an assigned baseline with no rows at all is a project fact the
    operator can act on - every activity is missing from it - while an unstated coverage list says only
    that this caller's read cannot tell rows from dates.
    """
    if not facts:
        return None
    covered = facts.get("covered")
    if covered is None:
        return None
    return frozenset(str(activity_id) for activity_id in covered)


def _missing_baseline_ids(
    scope: _ScheduleCheckScope, facts: Mapping[str, object] | None
) -> set[str] | None:
    """Help's "activities missing from the assigned baseline" (engineering-v26 pages.txt:16293-16294).

    The book names no exclusion for this analysis, so every activity the schedule input describes is
    judged - including the derived kinds, which are exactly the rows an operator finds missing when a
    baseline was captured before they were added. ``None`` answers instead of a set when there is no
    baseline or no coverage list to compare against, because "nothing covered" and "nobody looked" are
    different reports; :func:`schedule_check_analyses` turns either into a stated reason.
    """
    if not _baseline_is_assigned(facts):
        return None
    covered = _baseline_coverage(facts)
    if covered is None:
        return None
    return set(scope.activity_ids) - covered


def _missing_baseline_findings(
    scope: _ScheduleCheckScope, facts: Mapping[str, object] | None
) -> list[ScheduleCheckFinding]:
    """One finding per activity the assigned baseline holds no row for.

    Help's report for this check carries "the project ID, activity ID, and activity name", so the
    finding states the name it read from the input rather than only the id the other analyses print.
    """
    missing = _missing_baseline_ids(scope, facts)
    if not missing:
        return []
    baseline_id = str((facts or {}).get("baseline_id") or "")
    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(missing):
        activity = scope.activity_index.get(activity_id)
        name = str(getattr(activity, "name", "") or "").strip()
        findings.append(
            ScheduleCheckFinding(
                rule_id=ScheduleCheckRuleId.MISSING_BASELINE,
                severity=ScheduleCheckSeverity.WARNING,
                message=(
                    f"activity {activity_id} has no row in the assigned baseline {baseline_id}"
                    if baseline_id
                    else f"activity {activity_id} has no row in the assigned baseline"
                ),
                activity_id=activity_id,
                details={
                    "activity_name": name,
                    "baseline_id": baseline_id,
                    "activity_type": _activity_type_value(activity) or "",
                    "status": _status_value(activity) or "",
                },
            )
        )
    return findings


def _bei_terms(
    scope: _ScheduleCheckScope,
    facts: Mapping[str, object] | None,
    data_date: date | None,
) -> dict[str, object] | None:
    """Help p.52's Baseline Execution Index as the two numbers it names, plus what is outstanding.

    "the number of completed activities in the project against the number of baseline activities
    calculated to finish before the open project's data date", with "Not started activities, in progress
    activities, Milestones, WBS Summary activities, and Level of Effort activities in the open project"
    out of the first and "milestones, WBS Summary activities, Level of Effort activities, and activities
    with a finish date later than the open project's data date" out of the second.

    The baseline is read back through the project's own activity list for the kinds, because a stored
    baseline row states a window and a cost, not an activity type - a row whose id the project no longer
    describes is left out of the denominator rather than counted forever against work that cannot be
    completed. The index can therefore exceed 100 when completed work has no baseline counterpart, which
    is what the book's two independent counts say, not an arithmetic slip. ``None`` answers when the
    index has no terms at all.
    """
    if not _baseline_is_assigned(facts) or data_date is None:
        return None
    covered = _baseline_coverage(facts)
    if covered is None:
        return None
    finishes = facts.get("finishes") or {}
    judgeable = scope.activity_ids - scope.assignment_excluded
    due = {
        activity_id
        for activity_id in covered & judgeable
        if isinstance(finishes.get(activity_id), date)
        and finishes[activity_id] <= data_date  # type: ignore[operator]
    }
    if not due:
        return None
    completed = {
        activity_id
        for activity_id in judgeable
        if _status_value(scope.activity_index.get(activity_id)) == _COMPLETED_STATUS
    }
    outstanding = sorted(due - completed)
    return {
        "numerator": len(completed),
        "denominator": len(due),
        "outstanding": outstanding,
        "data_date": data_date,
        "baseline_id": str(facts.get("baseline_id") or "") if facts else "",
        "unmatched_baseline_rows": len(covered - scope.activity_ids),
    }


def _baseline_execution_index_findings(
    scope: _ScheduleCheckScope,
    facts: Mapping[str, object] | None,
    data_date: date | None,
) -> list[ScheduleCheckFinding]:
    """One finding per baseline activity the data date says should be done and is not.

    The row itself is the index Help defines, and the index is published from the terms, not from these
    findings. They are there because the operator's next question is which work: an index of 23% over
    thirteen activities tells a planner to act and tells them nothing to act on.
    """
    terms = _bei_terms(scope, facts, data_date)
    if not terms:
        return []
    findings: list[ScheduleCheckFinding] = []
    finishes = (facts or {}).get("finishes") or {}
    for activity_id in terms["outstanding"]:  # type: ignore[index]
        activity = scope.activity_index.get(activity_id)
        findings.append(
            ScheduleCheckFinding(
                rule_id=ScheduleCheckRuleId.BASELINE_EXECUTION_INDEX,
                severity=ScheduleCheckSeverity.WARNING,
                message=(
                    f"activity {activity_id} was due in the baseline on "
                    f"{finishes[activity_id].isoformat()} and is not completed"
                ),
                activity_id=activity_id,
                details={
                    "case": "BASELINE_ACTIVITY_NOT_COMPLETED",
                    "baseline_finish": finishes[activity_id].isoformat(),
                    "data_date": terms["data_date"].isoformat(),  # type: ignore[union-attr]
                    "baseline_id": str(terms["baseline_id"]),
                    "bei_numerator": int(terms["numerator"]),
                    "bei_denominator": int(terms["denominator"]),
                    "status": _status_value(activity) or "",
                },
            )
        )
    return findings


def _progress_date_findings(
    source: object,
    scope: _ScheduleCheckScope,
    *,
    date_result: object | None,
    time_result: object | None,
) -> list[ScheduleCheckFinding]:
    """Help p.52's three invalid-progress-date cases, against the calculation's data date.

    "Invalid dates for not started activities are start dates earlier than the data date.
    Invalid dates for in progress activities are remaining early start dates earlier than
    the data date or actual start dates later than the data date. Invalid dates for
    completed activities are actual finish dates later than the data date."

    The two calculated dates are different reads - see :func:`_scheduled_start_dates` - and only the
    activities :func:`_progress_date_ids` can judge are walked, which is the same set the rule's base
    reports, so an activity the calculation never placed cannot slip through as a clean one.
    """
    data_date = _data_date(source)
    if data_date is None:
        return []
    dates = _scheduled_start_dates(date_result, time_result)
    if dates is None:
        return []
    starts, remaining = dates
    findings: list[ScheduleCheckFinding] = []
    for activity_id in sorted(_progress_date_ids(scope, starts, remaining)):
        activity = scope.activity_index.get(activity_id)
        if activity is None:
            continue
        status = _status_value(activity) or ""
        scheduled_start = starts.get(activity_id)
        remaining_start = None if remaining is None else remaining.get(activity_id)
        actual_start = _as_date(getattr(activity, "actual_start", None))
        actual_finish = _as_date(getattr(activity, "actual_finish", None))
        cases: list[tuple[str, str, str]] = []
        if status == "Not Started":
            if scheduled_start is not None and scheduled_start < data_date:
                cases.append(
                    ("SCHEDULED_START_BEFORE_DATA_DATE", "start earlier than", scheduled_start.isoformat())
                )
        elif status == "In Progress":
            if remaining_start is not None and remaining_start < data_date:
                cases.append(
                    (
                        "REMAINING_EARLY_START_BEFORE_DATA_DATE",
                        "remaining early start earlier than",
                        remaining_start.isoformat(),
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


def _iso_date(value: object) -> date | None:
    """A date the caller stated as text, the way an API DTO carries it - and nothing else.

    The baseline seam hands over ``planned_finish`` in ISO spelling because that is the shape the
    authorized read publishes, so the rule accepts exactly that and refuses everything else rather than
    reading a free-text date into a comparison it cannot justify.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]) if len(text) >= 10 else None
    except ValueError:
        return None


def _scheduled_start_dates(
    date_result: object | None, time_result: object | None
) -> tuple[dict[str, date], dict[str, date] | None] | None:
    """The two calculated starts Help's progress-date cases name, or None when no calculation was given.

    The first map is the scheduled start of "start dates earlier than the data date"; the second is the
    remaining early start of "remaining early start dates earlier than the data date". They are different
    dates for in-progress work and the book tests each of them against a different status, so one map
    cannot answer both clauses.

    Returning None rather than empty maps is what keeps "no dates were calculated" distinct from "no
    activity failed the test". A second None lives inside the answer: the remaining map is None when the
    calculation shape publishes no remaining early start at all. The date pass carries one for every
    activity with work left (``ScheduledActivity.remaining_start``, forward_pass.py:39, anchored on the
    Data Date for in-progress work while ``start`` keeps the reported early/actual start); the time pass
    stops at start, finish and duration (time_forward_pass.py:69), so an in-progress activity there has
    no such fact to judge rather than a clean one.

    ``early_activities`` is the read on both shapes and ``activities`` is only a fallback, exactly as in
    :func:`_scheduled_finishes`: on an As-Late-As-Possible run ``activities`` is the late set
    (schedule.py:1134 selects it), which would silently change what "earlier than the data date" means.
    """
    for result, states_remaining in ((date_result, True), (time_result, False)):
        if result is None:
            continue
        activities = getattr(result, "early_activities", None)
        if activities is None or not hasattr(activities, "items"):
            activities = getattr(result, "activities", None)
        if activities is None or not hasattr(activities, "items"):
            continue
        starts: dict[str, date] = {}
        remaining: dict[str, date] = {}
        for activity_id, value in activities.items():
            start = _as_date(getattr(value, "start", None))
            if start is not None:
                starts[str(activity_id)] = start
            later = _as_date(getattr(value, "remaining_start", None))
            if later is not None:
                remaining[str(activity_id)] = later
        return starts, remaining if states_remaining else None
    return None


def _progress_date_ids(
    scope: _ScheduleCheckScope,
    starts: Mapping[str, date] | None,
    remaining: Mapping[str, date] | None,
) -> set[str]:
    """The activities Help's Invalid Progress Date analysis can judge, feeding both count and base.

    Each of the book's three cases is measured against a different fact. A completed activity is judged
    on its own actual finish, which the input row carries, so it needs nothing from the calculation. A
    not started activity needs the start the scheduler placed for it, and an in-progress activity needs
    the remaining early start - so an activity whose date the calculation never states leaves the base
    instead of passing quietly, and an in-progress activity on a shape that publishes no remaining early
    start leaves it too. A status the book does not describe is not judged at all. Same one-set shape as
    :func:`_late_activity_ids` and :func:`_resource_cost_ids`, so the numerator and the percentage the
    caller divides it by cannot drift apart.
    """
    if starts is None:
        return set()
    judged: set[str] = set()
    for activity_id in scope.activity_ids - scope.derived_excluded:
        activity = scope.activity_index.get(activity_id)
        status = _status_value(activity) or ""
        if status == "Completed":
            judged.add(activity_id)
        elif status == "Not Started" and activity_id in starts:
            judged.add(activity_id)
        elif status == "In Progress" and remaining is not None and activity_id in remaining:
            judged.add(activity_id)
    return judged


def _progress_date_base(
    scope: _ScheduleCheckScope, date_result: object | None, time_result: object | None
) -> set[str]:
    """Read the calculation's two start maps and hand them to :func:`_progress_date_ids`.

    One function calls the pair so :func:`evaluate_schedule_checks`,
    :func:`schedule_check_rule_populations` and :func:`schedule_check_analyses` all judge the same set.
    """
    starts, remaining = _scheduled_start_dates(date_result, time_result) or (None, None)
    return _progress_date_ids(scope, starts, remaining)


def _scheduled_finishes(
    date_result: object | None, time_result: object | None
) -> dict[str, date] | None:
    """The early finish the calculation placed for every activity, or None when no calculation was given.

    Help's Late Activities clauses both compare one date - the baseline's finish for the counterpart, or
    the activity's own planned finish - against what this calculation scheduled. The early pass is that
    date on either result shape, and it is what the tree already calls P6's remaining early finish
    (p6_activity_scheduler_outputs.py:50 maps ``early_activities[id].finish`` onto
    ``remaining_early_finish_date``), so the rule reads the same field the P6 output model does instead
    of inventing a third one. ``activities`` is only a fallback: on an As-Late-As-Possible run it holds
    the late dates, which would silently change what "scheduled to finish" means.

    None and an empty map mean different things here, as in :func:`_scheduled_starts`: no calculation
    was supplied, versus a calculation that placed no finish any of this analysis can judge.
    """
    for result, key in ((date_result, "early_activities"), (time_result, "early_activities")):
        if result is None:
            continue
        activities = getattr(result, key, None)
        if activities is None or not hasattr(activities, "items"):
            activities = getattr(result, "activities", None)
        if activities is None or not hasattr(activities, "items"):
            continue
        finishes = {
            str(activity_id): _as_date(getattr(value, "finish", None))
            for activity_id, value in activities.items()
        }
        return {activity_id: value for activity_id, value in finishes.items() if value is not None}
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
    "ASSIGNMENT_COUNT_KEYS",
    "BASELINE_FACT_KEYS",
    "DEFAULT_SCHEDULE_CHECK_THRESHOLDS",
    "LONG_LAG_WORKING_DAYS",
    "SCHEDULE_CHECK_RULES",
    "THRESHOLD_KEYS",
    "THRESHOLD_KEY_BY_RULE",
    "ScheduleCheckFinding",
    "ScheduleCheckRule",
    "ScheduleCheckRuleId",
    "ScheduleCheckSeverity",
    "build_schedule_check_payload",
    "evaluate_schedule_checks",
    "resolve_schedule_check_assignments",
    "resolve_schedule_check_baseline",
    "resolve_schedule_check_thresholds",
    "schedule_check_analyses",
    "schedule_check_rule_indices",
    "schedule_check_rule_populations",
]
