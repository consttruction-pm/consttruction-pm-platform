"""One searchable catalogue over the engineering registers CUBI already owns.

Before this module, the deterministic rules lived in four parallel places with
four different shapes: the Project Checker's 22 SQL checks, the schedule
checker's 6 rule ids, the 18 formula contracts of the P6 code reference, and the
domain enums in ``scheduling``. Nothing could answer "which engineering rules
exist, in which domain, at what severity, and who computes the number" without
importing all four. This module indexes them; it does not restate or re-decide
any of them.

Consequence of that design: a record's ``statement`` is the source register's own
words, ``source_module``/``source_ref`` name where it came from, and ``calculator``
names the service that computes it. A record never carries an executable
formula, so no caller can mistake the catalogue for a second calculation engine.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Mapping, Sequence

from construction_pm import p6_code_reference
from construction_pm import project_checker
from construction_pm.knowledge.search import tokenize
from construction_pm.scheduling import schedule_checks
from construction_pm.scheduling import activity as activity_enums
from construction_pm.scheduling import constraints as constraint_enums
from construction_pm.scheduling import relationships as relationship_enums
from construction_pm.scheduling.calendar_periods import CalendarTimePeriodFactors

from .concepts import ENGINEERING_CONCEPTS
from .contracts import (
    INTELLIGENCE_VERSION,
    EngineeringRecord,
    IntelligenceError,
    canonical_digest,
    enum_value,
)

CATALOGUE_VERSION: Final[int] = INTELLIGENCE_VERSION

_FORMULA_CALCULATOR: Final[str] = "construction_pm.p6_formula_engine.evaluate_formula"
_SCHEDULE_CALCULATOR: Final[str] = "construction_pm.scheduling.schedule_checks.evaluate_schedule_checks"
_CHECKER_CALCULATOR: Final[str] = "construction_pm.project_checker.run_check"

_SCHEDULE_CHECK_NOTES: Final[Mapping[str, str]] = {
    "NEGATIVE_FLOAT": "an activity has negative total float in the computed schedule",
    "OPEN_START": "an activity starts with no driving predecessor logic",
    "OPEN_FINISH": "an activity finishes with no driven successor logic",
    "ACTIVITY_CONSTRAINT": "an activity carries a hard constraint outside the preferred set",
    "MANDATORY_CONSTRAINT": "a mandatory constraint pins an activity date",
    "NEGATIVE_LAG": "a relationship applies negative lag",
    "POSITIVE_LAG": "a relationship applies a positive lag",
    "LONG_LAG": "a relationship lags by more than the shipped long-lag threshold",
    "NON_FINISH_TO_START": "a relationship is not Finish to Start",
    "OUT_OF_SEQUENCE": "an activity progressed before a predecessor finished",
    # Help v26 names the analysis and its exclusions (engineering-v26 pages.txt:34446-34453, printed
    # p. 124 of 187); the note states the pass rule the engine applies, not a restated title.
    "RESOURCE_COST": "an activity has no resource, role, or expense assigned to it",
    "DANGLING_START": "an activity has predecessors but none drives its start",
    "DANGLING_FINISH": "an activity has successors but none is driven by its finish",
    "INVALID_PROGRESS_DATE": "an activity's progress date is wrong against the data date",
    # Help v26 gives each threshold analysis its own paragraph and the same three exclusions
    # (engineering-v26 pages.txt:30719-30723 and :30729-30733, printed p. 52 of 187), and prints no
    # default figure for either, so the note names what the activity is measured against instead.
    "LARGE_FLOAT": "an activity's calculated total float is greater than the threshold the analysis ran with",
    "LARGE_DURATION": "an activity's remaining duration is greater than the threshold the analysis ran with",
    # Help v26 states both halves of this analysis and the three kinds it takes out
    # (engineering-v26 pages.txt:30742-30749, printed p. 52 of 187), so the note names the reference
    # the activity was measured against rather than repeating the title.
    "LATE_ACTIVITIES": "an activity is scheduled past its project baseline finish, or past its planned finish when the baseline has no counterpart for it",
    # Help v26 lists this analysis between Late Activities and Links to Closed Projects in chapter 6
    # (engineering-v26 pages.txt:16234-16236) and says what its report prints (:16293-16294, printed
    # p. 36 of 61), so the note states the test rather than the report's columns.
    "MISSING_BASELINE": "an activity has no row in the project's assigned baseline",
    # The Baseline Execution Index is defined as two counts, not as a threshold (:30750-30764, printed
    # p. 52 of 187), so the note names the work the index is short of.
    "BASELINE_EXECUTION_INDEX": "a baseline activity due by the data date is not completed",
}

_FACT_REGISTERS: Final[tuple[tuple[str, str, str, str, tuple[str, ...], str | None], ...]] = (
    (
        "relationship_type",
        "schedule",
        "relationship types",
        "Logic links CUBI stores between two activities, each with an integer lag.",
        tuple(enum_value(item) for item in relationship_enums.RelationshipType),
        _SCHEDULE_CALCULATOR,
    ),
    (
        "activity_type",
        "structure",
        "activity types",
        "The activity types the platform accepts, matching the documented set.",
        tuple(enum_value(item) for item in activity_enums.ActivityType),
        None,
    ),
    (
        "activity_status",
        "progress",
        "activity statuses",
        "Status values derived from actuals and remaining work.",
        tuple(enum_value(item) for item in activity_enums.ActivityStatus),
        None,
    ),
    (
        "percent_complete_type",
        "progress",
        "percent complete types",
        "How physical progress is computed for an activity.",
        tuple(enum_value(item) for item in activity_enums.PercentCompleteType),
        None,
    ),
    (
        "activity_duration_type",
        "cost",
        "activity duration types",
        "Which of duration, units/time and units stays fixed when the others change.",
        tuple(enum_value(item) for item in activity_enums.ActivityDurationType),
        "construction_pm.scheduling",
    ),
    (
        "leveling_priority",
        "resource",
        "leveling priorities",
        "Priority bands the leveling engine resolves in.",
        tuple(enum_value(item) for item in activity_enums.ActivityLevelingPriority),
        "construction_pm.scheduling.resource_leveling",
    ),
    (
        "constraint_type",
        "schedule",
        "constraint types",
        "Constraint types CUBI persists with their P6 wire values.",
        tuple(enum_value(item) for item in constraint_enums.ConstraintType),
        _SCHEDULE_CALCULATOR,
    ),
    (
        "secondary_constraint_type",
        "schedule",
        "secondary constraint types",
        "Secondary constraints applied after the primary date logic.",
        tuple(enum_value(item) for item in constraint_enums.SecondaryConstraintType),
        _SCHEDULE_CALCULATOR,
    ),
    (
        "calendar_time_periods",
        "calendar",
        "calendar time period factors",
        "Hours per day/week/month/year used to display durations; they are calendar metadata, "
        "not CPM arithmetic, and a project may override them.",
        tuple(
            f"{name}={getattr(CalendarTimePeriodFactors(), name)}"
            for name in ("hours_per_day", "hours_per_week", "hours_per_month", "hours_per_year")
        ),
        "construction_pm.scheduling.calendar_periods.CalendarTimePeriodFactors",
    ),
)


def _checker_records() -> tuple[EngineeringRecord, ...]:
    rows: list[EngineeringRecord] = []
    for check in project_checker.CHECKS:
        statement = check.title.strip()
        basis = (check.basis or "").strip()
        rows.append(
            EngineeringRecord(
                record_id=f"checker/{check.check_id}",
                kind="rule",
                domain=_domain_for_group(check.group),
                title=f"{check.check_id}: {statement}",
                statement=(f"{statement}. Basis: {basis}" if basis else statement),
                severity=check.severity_label.lower(),
                source_module="construction_pm.project_checker",
                source_ref=check.check_id,
                terms=tuple(tokenize(f"{check.check_id} {statement} {check.group}")),
                version=CATALOGUE_VERSION,
            )
        )
    return tuple(rows)


def _schedule_check_records() -> tuple[EngineeringRecord, ...]:
    rows: list[EngineeringRecord] = []
    for rule in schedule_checks.SCHEDULE_CHECK_RULES:
        rule_id = enum_value(rule.rule_id)
        severity = enum_value(rule.severity).lower()
        note = _SCHEDULE_CHECK_NOTES.get(rule_id, f"schedule check {rule_id}")
        rows.append(
            EngineeringRecord(
                record_id=f"schedule-check/{rule_id}",
                kind="rule",
                domain="schedule",
                title=rule_id.replace("_", " ").title(),
                statement=f"Reported when {note}.",
                severity=severity,
                source_module="construction_pm.scheduling.schedule_checks",
                source_ref=rule_id,
                calculator=_SCHEDULE_CALCULATOR,
                terms=tuple(tokenize(f"{rule_id} {note} schedule")),
                version=CATALOGUE_VERSION,
            )
        )
    return tuple(rows)


def _formula_records() -> tuple[EngineeringRecord, ...]:
    rows: list[EngineeringRecord] = []
    for entry in p6_code_reference.FORMULA_REFERENCE:
        inputs = ", ".join(entry.input_fields) or "not declared"
        units = (entry.units_and_calendar_rules or "").strip()
        statement = (
            f"{entry.formula_or_algorithm.strip()} "
            f"Inputs: {inputs}."
        )
        if units:
            statement = f"{statement} Units and calendar rules: {units}"
        rows.append(
            EngineeringRecord(
                record_id=f"formula/{entry.id}",
                kind="formula",
                domain=_domain_for_feature(entry.feature),
                title=f"{entry.id}: {entry.feature.strip()}",
                statement=statement,
                severity=None,
                source_module="construction_pm.p6_code_reference",
                source_ref=entry.id,
                official_sources=tuple(entry.official_sources),
                calculator=_FORMULA_CALCULATOR,
                terms=tuple(tokenize(f"{entry.id} {entry.feature} {inputs}")),
                version=CATALOGUE_VERSION,
            )
        )
    return tuple(rows)


def _fact_records() -> tuple[EngineeringRecord, ...]:
    rows: list[EngineeringRecord] = []
    for fact_id, domain, title, statement, values, calculator in _FACT_REGISTERS:
        rows.append(
            EngineeringRecord(
                record_id=f"fact/{fact_id}",
                kind="fact",
                domain=domain,
                title=title,
                statement=f"{statement} Registered values: {', '.join(values) or 'none'}.",
                source_module="construction_pm.intelligence.rules",
                source_ref=fact_id,
                calculator=calculator,
                terms=tuple(tokenize(f"{fact_id} {title} {' '.join(values)}")),
                version=CATALOGUE_VERSION,
            )
        )
    return tuple(rows)


def _term_records() -> tuple[EngineeringRecord, ...]:
    rows: list[EngineeringRecord] = []
    for concept in ENGINEERING_CONCEPTS:
        localized = " ".join(
            token
            for tokens in concept.by_language.values()
            for token in tokens
        )
        rows.append(
            EngineeringRecord(
                record_id=f"term/{concept.concept_id}",
                kind="term",
                domain=concept.domain,
                title=concept.canonical_en,
                statement=concept.definition,
                source_module="construction_pm.intelligence.concepts",
                source_ref=concept.concept_id,
                calculator=concept.calculator,
                terms=tuple(tokenize(f"{concept.canonical_en} {localized}")),
                version=CATALOGUE_VERSION,
            )
        )
    return tuple(rows)


def _domain_for_group(group: str) -> str:
    return {
        "business_rule": "schedule",
        "foreign_key": "data",
        "unique_key": "data",
    }.get((group or "").strip().lower(), "quality")


def _domain_for_feature(feature: str) -> str:
    lowered = (feature or "").lower()
    for needle, domain in (
        ("float", "schedule"),
        ("critical", "schedule"),
        ("lag", "schedule"),
        ("duration", "schedule"),
        ("baseline", "schedule"),
        ("calendar", "calendar"),
        ("resource", "resource"),
        ("level", "resource"),
        ("cost", "cost"),
        ("earned", "cost"),
        ("budget", "cost"),
        ("risk", "risk"),
        ("progress", "progress"),
        ("percent", "progress"),
        ("wbs", "structure"),
        ("constraint", "schedule"),
    ):
        if needle in lowered:
            return domain
    return "general"


_CATALOGUE: tuple[EngineeringRecord, ...] | None = None


def catalogue() -> tuple[EngineeringRecord, ...]:
    global _CATALOGUE
    if _CATALOGUE is None:
        rows = (
            _term_records()
            + _fact_records()
            + _checker_records()
            + _schedule_check_records()
            + _formula_records()
        )
        for row in rows:
            row.validate()
        ids = [row.record_id for row in rows]
        if len(ids) != len(set(ids)):
            raise IntelligenceError("INTELLIGENCE_RECORD_ID_DUPLICATE")
        _CATALOGUE = tuple(rows)
    return _CATALOGUE


def record(record_id: object) -> EngineeringRecord:
    if not isinstance(record_id, str):
        raise IntelligenceError("INTELLIGENCE_RECORD_ID_REQUIRED")
    wanted = record_id.strip().lower()
    for row in catalogue():
        if row.record_id == wanted:
            return row
    raise IntelligenceError("INTELLIGENCE_RECORD_UNKNOWN")


@dataclass(frozen=True)
class RecordMatch:
    record: EngineeringRecord
    score: int
    matched_terms: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "record_id": self.record.record_id,
            "kind": self.record.kind,
            "domain": self.record.domain,
            "title": self.record.title,
            "score": self.score,
            "matched_terms": list(self.matched_terms),
        }


def search_records(
    query: object,
    *,
    kind: str | None = None,
    domain: str | None = None,
    limit: int = 8,
) -> tuple[RecordMatch, ...]:
    """Deterministic lexical ranking over the catalogue.

    Scoring is term-set overlap: one point per query term present in the record,
    two when it appears in the record's own term index. Ties break on
    ``record_id`` so a repeated query always returns the same order.
    """

    if not isinstance(query, str) or not query.strip():
        raise IntelligenceError("INTELLIGENCE_QUERY_REQUIRED")
    wanted_kinds = None if kind is None else {kind}
    if kind is not None and kind not in ("term", "fact", "rule", "formula"):
        raise IntelligenceError("INTELLIGENCE_RECORD_KIND_INVALID")
    terms = [term.lower() for term in tokenize(query) if len(term) >= 2]
    if not terms:
        raise IntelligenceError("INTELLIGENCE_QUERY_TERMS_EMPTY")
    scored: list[RecordMatch] = []
    for row in catalogue():
        if wanted_kinds is not None and row.kind not in wanted_kinds:
            continue
        if domain is not None and row.domain != domain:
            continue
        haystack = {token.lower() for token in row.terms}
        title_terms = {token.lower() for token in tokenize(row.title)}
        matched: list[str] = []
        score = 0
        for term in terms:
            if term in haystack:
                score += 2
                matched.append(term)
            elif term in title_terms:
                score += 1
                matched.append(term)
        if score <= 0:
            continue
        scored.append(RecordMatch(record=row, score=score, matched_terms=tuple(matched)))
    scored.sort(key=lambda item: (-item.score, item.record.record_id))
    return tuple(scored[: max(1, int(limit))])


def calculator_for(record_id: object) -> str | None:
    return record(record_id).calculator


def catalogue_stats() -> dict[str, object]:
    rows = catalogue()
    by_kind: dict[str, int] = {}
    by_domain: dict[str, int] = {}
    delegated = 0
    for row in rows:
        by_kind[row.kind] = by_kind.get(row.kind, 0) + 1
        by_domain[row.domain] = by_domain.get(row.domain, 0) + 1
        if row.calculator:
            delegated += 1
    return {
        "version": CATALOGUE_VERSION,
        "records": len(rows),
        "by_kind": by_kind,
        "by_domain": by_domain,
        "delegated_to_canonical_service": delegated,
        "digest": catalogue_digest(),
    }


def catalogue_digest() -> str:
    return canonical_digest(
        [
            {
                "record_id": row.record_id,
                "kind": row.kind,
                "domain": row.domain,
                "severity": row.severity,
                "calculator": row.calculator,
                "source": f"{row.source_module}:{row.source_ref}",
                "statement": row.statement,
            }
            for row in sorted(catalogue(), key=lambda item: item.record_id)
        ]
    )


def rule_register() -> tuple[dict[str, object], ...]:
    return tuple(row.as_dict() for row in catalogue())


def undelegated_formula_records() -> tuple[str, ...]:
    """Every formula record must name the service that computes it."""

    return tuple(
        row.record_id
        for row in catalogue()
        if row.kind == "formula" and not row.calculator
    )


__all__ = [
    "CATALOGUE_VERSION",
    "RecordMatch",
    "calculator_for",
    "catalogue",
    "catalogue_digest",
    "catalogue_stats",
    "record",
    "rule_register",
    "search_records",
    "undelegated_formula_records",
]
