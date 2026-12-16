"""Reference-project pre-flight: an internal readiness service, not a public tool.

Roadmap §4.3 asks for this "first as an internal validation service, not automatically as a new
public MCP tool", reporting capability-specific readiness for "structure, WBS/activity links,
relationships, calendars, dates, baselines, calculation viability and performance", returning
``READY`` / ``READY_WITH_WARNINGS`` / ``BLOCKED`` "with diagnostics and supported operations" and
noting that "a project may be suitable for beginner training but unsuitable for CPM simulation".
Everything in this module serves that sentence, and nothing here writes: the service reads the
immutable reference rows, measures them, and returns a report. It never repairs a row, never
re-runs an engine to make a check pass, and never infers a figure the reference data does not
carry -- a check whose input is not available comes back ``SKIPPED`` with the reason instead of a
guess.

Two things make a verdict mean something:

*Every check is derived from measured rows.* :func:`facts_from_bundle` walks the reference bundle
once and records counts, referential-integrity results and a cycle test; the checks below compare
those measurements against declared thresholds. A lesson cannot be READY because the catalogue
says so -- it is READY because the checks its ``required_checks`` named all passed.

*A lesson's blocking set is its own.* Foundation coaching needs a project record, a WBS and
calendars. CPM practice additionally needs resolvable, acyclic logic, an engine-mandating setting
and open work. So the same deficient project can be READY for ``found.wbs-tree`` and BLOCKED for
``adv.scenario-simulation``, and the report says which check decided it and why.

The persisted-state extras (whether the reference project is actually materialised in this
deployment's store, the engine run that produced the published snapshot, capacity and leveling
figures) are passed in as ``persisted``. Absent means ``SKIPPED``, not assumed: a bundle that
looks perfect and has never been computed is not something to promise a learner a calculation on.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Callable, Iterable, Mapping, Sequence

from .coaching_playbook import (
    DEFAULT_PLAYBOOK,
    PLAYBOOK_VERSION,
    SKILL_LEVELS,
    CoachingLesson,
    CoachingPlaybook,
)

PREFLIGHT_CONTRACT = "cubi-coaching-preflight.v1"

#: The three verdicts §4.3 names, plus what a single check may report.
READINESS_STATUSES = ("READY", "READY_WITH_WARNINGS", "BLOCKED")
CHECK_STATUSES = ("PASS", "WARNING", "FAIL", "SKIPPED")

#: Rank used to roll both vocabularies up: a lesson is only as ready as its worst applicable
#: check, and a session is only as ready as its worst applicable lesson.
_SEVERITY_RANK = {
    "PASS": 0,
    "SKIPPED": 0,
    "READY": 0,
    "WARNING": 1,
    "READY_WITH_WARNINGS": 1,
    "FAIL": 2,
    "BLOCKED": 2,
}

#: Declared thresholds. Each is cited by the check that uses it so a verdict names its rule.
ACTIVITY_SCALE_LIMIT = 5_000
WBS_SCALE_LIMIT = 5_000
MIN_RELATIONSHIPS_PER_ACTIVITY = 0.5
MIN_ASSIGNMENT_COVERAGE = 0.3
ENGINE_RUN_WARN_MS = 30_000
CYCLE_FREE = "cycle_free"

#: The capability the roadmap names as the one a project can fail while still teaching beginners.
CPM_SIMULATION_CAPABILITY = "cpm_simulation"
CPM_SIMULATION_CHECKS = (
    "structure.activities_present",
    "schedule.relationship_endpoints",
    "schedule.relationship_types",
    "schedule.no_self_links",
    "schedule.cycle_free",
    "calendar.activity_coverage",
    "calendar.default_exists",
    "dates.data_date_order",
    "calc.options_present",
    "calc.engine_required",
    "calc.open_work",
)

#: Capability families whose readiness is reported beside the per-lesson verdicts. Each family is
#: the union of the checks its own lessons depend on, so the summary cannot disagree with the
#: lesson list.
CAPABILITY_FAMILIES: Mapping[str, tuple[str, ...]] = {
    "coaching.foundation": ("foundation",),
    "coaching.practitioner": ("foundation", "practitioner"),
    "coaching.advanced": ("foundation", "practitioner", "advanced"),
}


class PreflightError(RuntimeError):
    """A pre-flight that cannot be answered honestly, named by its refusal code."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class ReferenceFacts:
    """One pass over one reference project, as measured -- no derived judgements.

    The dictionaries are the measurements; :class:`PreflightFinding` objects are the judgements.
    Keeping them apart is what lets a check's threshold change without touching the reader, and
    lets the report cite the row counts a verdict rests on.
    """

    project_code: str
    reference_digest: str
    bundle_contract: str
    identity: Mapping[str, object] = field(default_factory=dict)
    settings: Mapping[str, object] = field(default_factory=dict)
    option: Mapping[str, object] = field(default_factory=dict)
    counts: Mapping[str, int] = field(default_factory=dict)
    structure: Mapping[str, object] = field(default_factory=dict)
    schedule: Mapping[str, object] = field(default_factory=dict)
    calendar: Mapping[str, object] = field(default_factory=dict)
    baseline: Mapping[str, object] = field(default_factory=dict)
    progress: Mapping[str, object] = field(default_factory=dict)
    cost: Mapping[str, object] = field(default_factory=dict)
    resources: Mapping[str, object] = field(default_factory=dict)
    risk: Mapping[str, object] = field(default_factory=dict)
    registers: Mapping[str, object] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "project_code": self.project_code,
            "reference_digest": self.reference_digest,
            "bundle_contract": self.bundle_contract,
            "identity": dict(self.identity),
            "settings": dict(self.settings),
            "option": dict(self.option),
            "counts": dict(self.counts),
            "structure": dict(self.structure),
            "schedule": dict(self.schedule),
            "calendar": dict(self.calendar),
            "baseline": dict(self.baseline),
            "progress": dict(self.progress),
            "cost": dict(self.cost),
            "resources": dict(self.resources),
            "risk": dict(self.risk),
            "registers": dict(self.registers),
        }


def _rows(project: Mapping[str, object], key: str) -> tuple[Mapping[str, object], ...]:
    """A section as rows: one-to-one sections are stored as mappings, the rest as lists."""

    value = project.get(key)
    if isinstance(value, Mapping):
        return (value,)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return tuple(item for item in value if isinstance(item, Mapping))
    return ()


def _map(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _text(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _day(value: object) -> str:
    """Normalise a stored ISO date to a comparable string without inventing one."""

    text = _text(value)
    return text[:10] if len(text) >= 10 and text[4:5] == "-" else ""


def _num(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def facts_from_bundle(
    bundle: Mapping[str, object],
    project_code: str,
    *,
    require_known_project: bool = True,
) -> ReferenceFacts:
    """Measure one project's reference rows. Read-only: nothing here writes back to ``bundle``."""

    if not isinstance(bundle, Mapping):
        raise PreflightError("COACHING_REFERENCE_BUNDLE_INVALID")
    contract = _text(bundle.get("contract"))
    projects = _map(bundle.get("projects"))
    if not projects:
        raise PreflightError("COACHING_REFERENCE_BUNDLE_EMPTY")
    code = _text(project_code)
    project = _map(projects.get(code))
    if not project and require_known_project:
        raise PreflightError(
            "COACHING_REFERENCE_PROJECT_UNKNOWN",
            f"{code} is not one of the approved reference projects "
            f"({', '.join(sorted(projects))}).",
        )
    digest = hashlib.sha256(
        json.dumps(project, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    project_row = next(iter(_rows(project, "project")), {})
    settings = next(iter(_rows(project, "settings")), {})
    options = _rows(project, "schedule_options")
    option = options[0] if options else {}

    calendars = _rows(project, "calendars")
    calendar_ids = {_text(row.get("calendar_id")) for row in calendars} - {""}
    workweeks = _rows(project, "calendar_workweeks")
    working_days: dict[str, int] = defaultdict(int)
    workweek_calendars: set[str] = set()
    for row in workweeks:
        cal = _text(row.get("calendar_id"))
        workweek_calendars.add(cal)
        if row.get("is_working_day") is True:
            working_days[cal] += 1
    exceptions = _rows(project, "calendar_exceptions")
    start = _day(project_row.get("planned_start"))
    finish = _day(project_row.get("planned_finish"))
    status_date = _day(settings.get("status_date")) or _day(project_row.get("status_date"))
    exceptions_in_window = sum(
        1
        for row in exceptions
        if _day(row.get("exception_date"))
        and (not start or _day(row.get("exception_date")) >= start)
        and (not finish or _day(row.get("exception_date")) <= finish)
    )

    wbs = _rows(project, "wbs")
    wbs_ids = {_text(row.get("wbs_id")) for row in wbs} - {""}
    eps_ids = {_text(row.get("eps_id")) for row in _rows(project, "eps")} - {""}
    roots = [row for row in wbs if not _text(row.get("parent_wbs_id"))]
    orphan_wbs = [
        _text(row.get("wbs_id"))
        for row in wbs
        if _text(row.get("parent_wbs_id")) and _text(row.get("parent_wbs_id")) not in wbs_ids
    ]
    roots_unknown_eps = [
        _text(row.get("wbs_id")) for row in roots if _text(row.get("eps_id")) not in eps_ids
    ]
    levels = sorted({_num(row.get("level")) for row in wbs if _num(row.get("level")) is not None})

    activities = _rows(project, "activities")
    activity_ids = {_text(row.get("activity_id")) for row in activities} - {""}
    activities_without_wbs = [
        _text(row.get("activity_id")) for row in activities if not _text(row.get("wbs_id"))
    ]
    activities_unknown_wbs = [
        _text(row.get("activity_id"))
        for row in activities
        if _text(row.get("wbs_id")) and _text(row.get("wbs_id")) not in wbs_ids
    ]
    activities_without_calendar = [
        _text(row.get("activity_id")) for row in activities if not _text(row.get("calendar_id"))
    ]
    activities_unknown_calendar = [
        _text(row.get("activity_id"))
        for row in activities
        if _text(row.get("calendar_id")) and _text(row.get("calendar_id")) not in calendar_ids
    ]
    inverted_dates = [
        _text(row.get("activity_id"))
        for row in activities
        if _day(row.get("planned_start"))
        and _day(row.get("planned_finish"))
        and _day(row.get("planned_finish")) < _day(row.get("planned_start"))
    ]
    activity_statuses: dict[str, int] = defaultdict(int)
    for row in activities:
        activity_statuses[_text(row.get("status")) or "unrecorded"] += 1

    relationships = _rows(project, "activity_relationships")
    rel_dangling = [
        _text(row.get("relationship_id"))
        for row in relationships
        if _text(row.get("predecessor_id")) not in activity_ids
        or _text(row.get("successor_id")) not in activity_ids
    ]
    rel_self = [
        _text(row.get("relationship_id"))
        for row in relationships
        if _text(row.get("predecessor_id"))
        and _text(row.get("predecessor_id")) == _text(row.get("successor_id"))
    ]
    rel_types: dict[str, int] = defaultdict(int)
    for row in relationships:
        rel_types[_text(row.get("relationship_type")) or "unrecorded"] += 1
    rel_unknown_lag_calendar = sorted(
        {
            _text(row.get("lag_calendar_id"))
            for row in relationships
            if _text(row.get("lag_calendar_id"))
            and _text(row.get("lag_calendar_id")) not in calendar_ids
        }
    )
    rel_lag_without_calendar = sum(
        1
        for row in relationships
        if (_num(row.get("lag")) or 0) != 0 and not _text(row.get("lag_calendar_id"))
    )
    graph: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {activity: 0 for activity in activity_ids}
    for row in relationships:
        pred, succ = _text(row.get("predecessor_id")), _text(row.get("successor_id"))
        if pred in indegree and succ in indegree:
            graph[pred].append(succ)
            indegree[succ] += 1
    queue = deque(activity for activity, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for nxt in graph[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    cyclic_activities = sorted(activity for activity, degree in indegree.items() if degree > 0)

    baselines = _rows(project, "baselines")
    baseline_ids = {_text(row.get("baseline_id")) for row in baselines} - {""}
    baseline_activity_ids = {_text(row.get("activity_id")) for row in _rows(project, "baseline_activities")} - {""}
    baselines_not_immutable = sorted(
        _text(row.get("baseline_id"))
        for row in baselines
        if _text(row.get("immutable_snapshot")).upper() != "YES"
    )
    approvals = _rows(project, "approval_records")
    approved_baseline_ids = sorted(
        _text(row.get("object_id"))
        for row in approvals
        if _text(row.get("object_type")) == "Baseline"
        and "approved" in _text(row.get("decision")).lower()
    )

    progress = _rows(project, "activity_progress")
    progress_unknown_activity = [
        _text(row.get("activity_id"))
        for row in progress
        if _text(row.get("activity_id")) not in activity_ids
    ]
    progress_dates = sorted({_day(row.get("status_date")) for row in progress} - {""})
    progress_contradictions = [
        _text(row.get("activity_id"))
        for row in progress
        if _text(row.get("status")) == "Completed"
        and (
            (_num(row.get("remaining_duration_days")) or 0) > 0
            or not _day(row.get("actual_finish"))
        )
    ]
    progress_by_activity = {_text(row.get("activity_id")): row for row in progress}
    status_mismatches = [
        _text(row.get("activity_id"))
        for row in activities
        if _text(row.get("activity_id")) in progress_by_activity
        and _text(progress_by_activity[_text(row.get("activity_id"))].get("status"))
        != _text(row.get("status"))
    ]
    physical_out_of_range = [
        _text(row.get("activity_id"))
        for row in activities
        if _num(row.get("physical")) is not None
        and not 0 <= float(_num(row.get("physical"))) <= 100
    ]

    cost_periods = _rows(project, "cost_periods")
    periods_cover_status = bool(status_date) and any(
        _day(row.get("period_start")) <= status_date <= _day(row.get("period_finish"))
        for row in cost_periods
    )
    actual_costs = _rows(project, "actual_costs")
    activity_budgets = _rows(project, "activity_budgets")

    resource_master = _rows(project, "resource_master")
    resource_ids = {_text(row.get("resource_id")) for row in resource_master} - {""}
    # Assignments may point at labour in the resource pool, at equipment, or at material;
    # treating only resource_master as known would call 60 of the 240 reference assignments
    # dangling, which is a defect in this reader, not in the project.
    assignable_ids = resource_ids | {
        _text(row.get("equipment_id")) for row in _rows(project, "equipment_register")
    } - {""} | {
        _text(row.get("material_id")) for row in _rows(project, "material_register")
    } - {""}
    assignments = _rows(project, "resource_assignments")
    assigned_activity_ids = {_text(row.get("activity_id")) for row in assignments} - {""}
    assignments_unknown_resource = [
        _text(row.get("assignment_id"))
        for row in assignments
        if _text(row.get("resource_id")) not in assignable_ids
    ]
    resource_calendars = _rows(project, "resource_calendars")
    resource_calendars_unknown = [
        _text(row.get("resource_id"))
        for row in resource_calendars
        if _text(row.get("calendar_id")) not in calendar_ids
    ]

    risks = _rows(project, "risk_register")
    risk_ids = {_text(row.get("risk_id")) for row in risks} - {""}
    obs_ids = {_text(row.get("obs_id")) for row in _rows(project, "obs")} - {""}
    risks_without_owner = [
        _text(row.get("risk_id")) for row in risks if not _text(row.get("owner_obs_id"))
    ]
    risks_unknown_owner = [
        _text(row.get("risk_id"))
        for row in risks
        if _text(row.get("owner_obs_id")) and _text(row.get("owner_obs_id")) not in obs_ids
    ]
    risk_responses = _rows(project, "risk_responses")
    responded_risk_ids = {_text(row.get("risk_id")) for row in risk_responses} - {""}
    risks_unknown_wbs = [
        _text(row.get("risk_id"))
        for row in risks
        if _text(row.get("wbs_id")) and _text(row.get("wbs_id")) not in wbs_ids
    ]

    counts = {key: len(_rows(project, key)) for key in sorted(project)}
    registers = {
        "quality_register": len(_rows(project, "quality_register")),
        "hse_register": len(_rows(project, "hse_register")),
        "ncr_register": len(_rows(project, "ncr_register")),
        "inspection_requests": len(_rows(project, "inspection_requests")),
        "document_register": len(_rows(project, "document_register")),
        "document_revisions": len(_rows(project, "document_revisions")),
        "forms_register": len(_rows(project, "forms_register")),
        "active_forms": sum(
            1 for row in _rows(project, "forms_register") if _text(row.get("status")) == "Active"
        ),
        "team_tasks": len(_rows(project, "team_tasks")),
        "lessons_learned": len(_rows(project, "lessons_learned")),
        "change_requests": len(_rows(project, "change_requests")),
        "milestones": len(_rows(project, "project_milestones")),
    }

    return ReferenceFacts(
        project_code=code,
        reference_digest=digest,
        bundle_contract=contract,
        identity={
            "project_id": _text(project_row.get("project_id")),
            "project_name": _text(project_row.get("project_name")),
            "sector": _text(project_row.get("sector")),
            "contract_type": _text(project_row.get("contract_type")),
            "project_status": _text(project_row.get("project_status")),
            "data_classification": _text(project_row.get("data_classification")),
            "planned_start": start,
            "planned_finish": finish,
            "status_date": _day(project_row.get("status_date")),
        },
        settings={
            "default_calendar_id": _text(settings.get("default_calendar_id")),
            "default_duration_unit": _text(settings.get("default_duration_unit")),
            "default_percent_complete_type": _text(
                settings.get("default_percent_complete_type")
            ),
            "default_activity_type": _text(settings.get("default_activity_type")),
            "evm_method": _text(settings.get("evm_method")),
            "time_zone": _text(settings.get("time_zone")),
            "status_date": status_date,
            "schedule_engine_required": settings.get("schedule_engine_required"),
        },
        option={
            "option_count": len(options),
            "data_date": _day(option.get("data_date")),
            "critical_activity_definition": _text(option.get("critical_activity_definition")),
            "float_path_count": _num(option.get("float_path_count")),
            "retained_logic": option.get("retained_logic"),
            "out_of_sequence_progress": _text(option.get("out_of_sequence_progress")),
            "calendar_for_relationship_lag": _text(option.get("calendar_for_relationship_lag")),
            "schedule_engine": _text(option.get("schedule_engine")),
            "use_expected_finish_dates": option.get("use_expected_finish_dates"),
        },
        counts=counts,
        structure={
            "wbs_nodes": len(wbs),
            "wbs_roots": len(roots),
            "wbs_orphans": orphan_wbs,
            "wbs_levels": levels,
            "roots_unknown_eps": roots_unknown_eps,
            "activities": len(activities),
            "activities_without_wbs": activities_without_wbs,
            "activities_unknown_wbs": activities_unknown_wbs,
            "activities_without_calendar": activities_without_calendar,
            "activities_unknown_calendar": activities_unknown_calendar,
            "activities_with_inverted_dates": inverted_dates,
            "activity_statuses": dict(activity_statuses),
            "eps_entries": len(_rows(project, "eps")),
            "organization_rows": len(_rows(project, "organization")),
            "obs_rows": len(_rows(project, "obs")),
        },
        schedule={
            "relationships": len(relationships),
            "relationships_dangling": rel_dangling,
            "relationships_self": rel_self,
            "relationship_types": dict(rel_types),
            "relationships_unknown_lag_calendar": rel_unknown_lag_calendar,
            "relationships_lag_without_calendar": rel_lag_without_calendar,
            CYCLE_FREE: visited == len(activity_ids) and len(activity_ids) > 0,
            "cyclic_activities": cyclic_activities,
            "relationships_per_activity": (
                round(len(relationships) / len(activity_ids), 3) if activity_ids else 0.0
            ),
        },
        calendar={
            "calendars": len(calendars),
            "calendar_ids": sorted(calendar_ids),
            "workweek_rows": len(workweeks),
            "calendars_without_workweeks": sorted(calendar_ids - workweek_calendars),
            "calendars_zero_working_days": sorted(
                cal for cal in (calendar_ids & workweek_calendars) if working_days[cal] == 0
            ),
            "exception_rows": len(exceptions),
            "exceptions_in_window": exceptions_in_window,
            "exceptions_unknown_calendar": sorted(
                {
                    _text(row.get("calendar_id"))
                    for row in exceptions
                    if _text(row.get("calendar_id")) not in calendar_ids
                }
            ),
            "shift_rows": len(_rows(project, "calendar_shifts")),
            "resource_calendar_rows": len(resource_calendars),
            "resource_calendars_unknown": resource_calendars_unknown,
            "activity_calendar_assignment_rows": len(
                _rows(project, "activity_calendar_assignments")
            ),
        },
        baseline={
            "baselines": len(baselines),
            "baseline_ids": sorted(baseline_ids),
            "baseline_activity_rows": len(_rows(project, "baseline_activities")),
            "baseline_activity_coverage": (
                round(len(baseline_activity_ids & activity_ids) / len(activity_ids), 3)
                if activity_ids
                else 0.0
            ),
            "baselines_not_immutable": baselines_not_immutable,
            "approval_rows": len(approvals),
            "approved_baseline_ids": approved_baseline_ids,
        },
        progress={
            "rows": len(progress),
            "coverage": (round(len(progress_by_activity) / len(activity_ids), 3) if activity_ids else 0.0),
            "status_dates": progress_dates,
            "unknown_activity": progress_unknown_activity,
            "completed_with_remaining": progress_contradictions,
            "status_mismatch_with_activity": status_mismatches,
            "physical_out_of_range": physical_out_of_range,
            "step_rows": len(_rows(project, "activity_steps")),
            "status_history_rows": len(_rows(project, "activity_status_history")),
        },
        cost={
            "period_rows": len(cost_periods),
            "periods_cover_status_date": periods_cover_status,
            "actual_cost_rows": len(actual_costs),
            "budget_rows": len(activity_budgets),
            "budget_coverage": (
                round(len({_text(r.get("activity_id")) for r in activity_budgets} & activity_ids) / len(activity_ids), 3)
                if activity_ids
                else 0.0
            ),
            "cost_account_rows": len(_rows(project, "cost_accounts")),
            "project_budget_rows": len(_rows(project, "project_budgets")),
            "expense_rows": len(_rows(project, "expenses")),
        },
        resources={
            "pool": len(resource_master),
            "role_rows": len(_rows(project, "resource_roles")),
            "skill_rows": len(_rows(project, "resource_skills")),
            "rate_rows": len(_rows(project, "resource_rates")),
            "availability_rows": len(_rows(project, "resource_availability")),
            "assignments": len(assignments),
            "assignments_unknown_resource": assignments_unknown_resource,
            "assigned_resource_ids": len(
                {_text(row.get("resource_id")) for row in assignments} & assignable_ids
            ),
            "assignable_pool": len(assignable_ids),
            "assigned_activity_coverage": (
                round(len(assigned_activity_ids & activity_ids) / len(activity_ids), 3)
                if activity_ids
                else 0.0
            ),
            "spread_rows": len(_rows(project, "resource_assignment_spreads")),
            "timesheet_rows": len(_rows(project, "timesheets")),
        },
        risk={
            "risks": len(risks),
            "without_owner": risks_without_owner,
            "unknown_owner": risks_unknown_owner,
            "responses": len(risk_responses),
            "risks_without_response": sorted(risk_ids - responded_risk_ids),
            "unknown_wbs": risks_unknown_wbs,
            "categories": sorted(
                {_text(row.get("category")) for row in risks if _text(row.get("category"))}
            ),
        },
        registers=registers,
    )


@dataclass(frozen=True)
class PreflightFinding:
    """One check's outcome: its verdict, the rule it applied, and the rows behind it."""

    check_id: str
    area: str
    status: str
    rule: str
    message: str
    evidence: Mapping[str, object] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "check_id": self.check_id,
            "area": self.area,
            "status": self.status,
            "rule": self.rule,
            "message": self.message,
            "evidence": dict(self.evidence),
        }


@dataclass(frozen=True)
class _Check:
    check_id: str
    area: str
    describe: str
    run: Callable[[ReferenceFacts, Mapping[str, object]], PreflightFinding]


def _finding(
    check: "_Check",
    status: str,
    message: str,
    evidence: Mapping[str, object] | None = None,
) -> PreflightFinding:
    return PreflightFinding(
        check_id=check.check_id,
        area=check.area,
        status=status,
        rule=check.describe,
        message=message,
        evidence=dict(evidence or {}),
    )


def _list(value: object, limit: int = 8) -> list[str]:
    items = [str(item) for item in value] if isinstance(value, (list, tuple, set)) else []
    return sorted(items)[:limit]


_CHECK_BUILDERS: list[tuple[Callable, str, str, str]] = []


def _register(check_id: str, area: str, describe: str):
    """Attach a measurement to the registry under the id the curriculum names it by."""

    def decorator(fn):
        _CHECK_BUILDERS.append((fn, check_id, area, describe))
        return fn

    return decorator


# ---------------------------------------------------------------- structure --


@_register("structure.identity", "structure", "project row present and self-consistent")
def _check_identity(facts, persisted):
    identity, settings = facts.identity, facts.settings
    matches = identity.get("project_id") == facts.project_code
    missing = [
        name
        for name, value in (
            ("project_name", identity.get("project_name")),
            ("project_status", identity.get("project_status")),
            ("sector", identity.get("sector")),
            ("contract_type", identity.get("contract_type")),
        )
        if not value
    ]
    if not identity or not matches:
        return _finding(
            CHECK_BY_ID["structure.identity"],
            "FAIL",
            "The project record is absent or its own id does not match the requested reference "
            "project, so no lesson can be anchored to it.",
            {"project_id": identity.get("project_id"), "requested": facts.project_code},
        )
    if missing or not settings:
        return _finding(
            CHECK_BY_ID["structure.identity"],
            "WARNING",
            "The project record exists but does not carry "
            + ", ".join(missing or ["a settings row"])
            + "; lessons that quote it will report the gap instead of the value.",
            {"missing": missing, "settings_rows": facts.counts.get("settings", 0)},
        )
    return _finding(
        CHECK_BY_ID["structure.identity"],
        "PASS",
        f"{identity.get('project_name')} ({identity.get('sector')}, "
        f"{identity.get('contract_type')}) is recorded as {identity.get('project_status')}.",
        {"project_id": identity.get("project_id"),
         "data_classification": identity.get("data_classification")},
    )


@_register("structure.wbs_roots", "structure", ">=1 root, every root's EPS resolvable")
def _check_wbs_roots(facts, persisted):
    structure = facts.structure
    check = CHECK_BY_ID["structure.wbs_roots"]
    if not structure.get("wbs_nodes"):
        return _finding(check, "FAIL", "The reference project has no WBS rows at all.")
    if not structure.get("wbs_roots"):
        return _finding(
            check,
            "FAIL",
            "Every WBS row names a parent, so the hierarchy has no entry point to descend.",
            {"wbs_nodes": structure.get("wbs_nodes")},
        )
    unknown = _list(structure.get("roots_unknown_eps"))
    if unknown:
        return _finding(
            check,
            "WARNING",
            "Root WBS nodes name an EPS entry that is not in the reference rows, so the tree "
            "cannot be placed in the portfolio.",
            {"roots": structure.get("wbs_roots"), "unknown_eps_wbs": unknown},
        )
    return _finding(
        check,
        "PASS",
        f"{structure.get('wbs_roots')} root nodes out of {structure.get('wbs_nodes')} WBS rows, "
        f"each under a recorded EPS entry.",
        {"levels": list(structure.get("wbs_levels") or []),
         "eps_entries": structure.get("eps_entries")},
    )


@_register("structure.wbs_orphans", "structure", "no child naming an unknown parent")
def _check_wbs_orphans(facts, persisted):
    check = CHECK_BY_ID["structure.wbs_orphans"]
    orphans = _list(facts.structure.get("wbs_orphans"))
    nodes = facts.structure.get("wbs_nodes") or 0
    if orphans and nodes and len(orphans) / max(nodes, 1) >= 0.5:
        return _finding(
            check,
            "FAIL",
            "Half or more of the WBS children name a parent that is not in the reference rows.",
            {"orphans": orphans, "wbs_nodes": nodes},
        )
    if orphans:
        return _finding(
            check,
            "WARNING",
            "Some WBS children name a parent that is not in the reference rows; roll-up for those "
            "branches cannot be demonstrated.",
            {"orphans": orphans, "wbs_nodes": nodes},
        )
    return _finding(
        check, "PASS", "Every WBS child's parent is present in the reference rows.",
        {"wbs_nodes": nodes},
    )


@_register("structure.wbs_depth", "structure", ">=2 WBS levels so roll-up is visible")
def _check_wbs_depth(facts, persisted):
    check = CHECK_BY_ID["structure.wbs_depth"]
    levels = list(facts.structure.get("wbs_levels") or [])
    if len(levels) < 2:
        return _finding(
            check,
            "WARNING",
            "The WBS is flat, so a learner cannot practise descending a hierarchy.",
            {"levels": levels},
        )
    return _finding(check, "PASS", f"The WBS spans {len(levels)} levels.", {"levels": levels})


@_register("structure.activities_present", "structure", ">=1 activity row")
def _check_activities(facts, persisted):
    check = CHECK_BY_ID["structure.activities_present"]
    activities = facts.structure.get("activities") or 0
    if not activities:
        return _finding(check, "FAIL", "The reference project has no activity rows.")
    return _finding(
        check,
        "PASS",
        f"{activities} activity rows are recorded.",
        {"statuses": dict(facts.structure.get("activity_statuses") or {})},
    )


@_register(
    "structure.activity_wbs_links",
    "structure",
    "every activity names a WBS node that exists",
)
def _check_activity_wbs_links(facts, persisted):
    check = CHECK_BY_ID["structure.activity_wbs_links"]
    missing = _list(facts.structure.get("activities_without_wbs"))
    unknown = _list(facts.structure.get("activities_unknown_wbs"))
    if missing or unknown:
        return _finding(
            check,
            "FAIL",
            "Activities reference a WBS node that is missing or not in the reference rows, so "
            "they cannot roll up and a lesson could not reach them by descending the tree.",
            {"without_wbs": missing, "unknown_wbs": unknown},
        )
    return _finding(
        check,
        "PASS",
        "Every activity names a WBS node that exists in the reference rows.",
        {"activities": facts.structure.get("activities"), "wbs_nodes": facts.structure.get("wbs_nodes")},
    )


# ------------------------------------------------------------- calendars --


@_register("calendar.default_exists", "calendar", "settings default calendar is a recorded calendar")
def _check_default_calendar(facts, persisted):
    check = CHECK_BY_ID["calendar.default_exists"]
    default = facts.settings.get("default_calendar_id") or ""
    known = list(facts.calendar.get("calendar_ids") or [])
    if not default:
        return _finding(
            check,
            "FAIL",
            "The project records no default calendar, so an activity with no assignment has "
            "nothing to inherit.",
            {"calendars": known},
        )
    if default not in known:
        return _finding(
            check,
            "FAIL",
            "The default calendar named in settings is not among the reference calendars.",
            {"default_calendar_id": default, "calendars": known},
        )
    return _finding(
        check,
        "PASS",
        f"The default calendar {default} is a recorded calendar out of {len(known)}.",
        {"default_calendar_id": default, "calendars": known},
    )


@_register(
    "calendar.workweeks_defined",
    "calendar",
    "each calendar with a workweek has >=1 working day; none is fully non-working",
)
def _check_workweeks(facts, persisted):
    check = CHECK_BY_ID["calendar.workweeks_defined"]
    without = _list(facts.calendar.get("calendars_without_workweeks"))
    zero = _list(facts.calendar.get("calendars_zero_working_days"))
    if zero:
        return _finding(
            check,
            "FAIL",
            "A recorded calendar defines no working day, so durations on it cannot be scheduled.",
            {"calendars_without_working_days": zero},
        )
    if without:
        return _finding(
            check,
            "WARNING",
            "Some calendars have no workweek rows, so their working pattern has to be inferred "
            "rather than read; lessons on calendars will use a calendar that does.",
            {"calendars_without_workweeks": without},
        )
    return _finding(
        check,
        "PASS",
        f"{facts.calendar.get('workweek_rows')} workweek rows cover all {facts.calendar.get('calendars')} calendars.",
        {"workweek_rows": facts.calendar.get("workweek_rows")},
    )


@_register(
    "calendar.activity_coverage",
    "calendar",
    "no activity names an unknown calendar; any unassigned activity warns",
)
def _check_calendar_coverage(facts, persisted):
    check = CHECK_BY_ID["calendar.activity_coverage"]
    unknown = _list(facts.structure.get("activities_unknown_calendar"))
    without = _list(facts.structure.get("activities_without_calendar"))
    if unknown:
        return _finding(
            check,
            "FAIL",
            "Activities name a calendar id that is not in the reference rows, so their dates have "
            "no working pattern.",
            {"unknown_calendar_activities": unknown},
        )
    if without:
        return _finding(
            check,
            "WARNING",
            "Some activities carry no calendar id and would fall back to the project default, "
            "which a scheduling lesson should say out loud.",
            {"unassigned_activities": without, "count": len(_list(facts.structure.get("activities_without_calendar"), 10_000))},
        )
    return _finding(
        check,
        "PASS",
        "Every activity resolves to a recorded calendar; "
        f"{facts.calendar.get('activity_calendar_assignment_rows')} assignment rows agree.",
        {"calendar_assignment_rows": facts.calendar.get("activity_calendar_assignment_rows")},
    )


@_register(
    "calendar.exceptions_current",
    "calendar",
    "exception rows resolvable; at least one inside the planned window",
)
def _check_exceptions(facts, persisted):
    check = CHECK_BY_ID["calendar.exceptions_current"]
    unknown = _list(facts.calendar.get("exceptions_unknown_calendar"))
    if unknown:
        return _finding(
            check,
            "FAIL",
            "A calendar exception names a calendar that is not in the reference rows.",
            {"unknown_calendar": unknown},
        )
    rows = facts.calendar.get("exception_rows") or 0
    inside = facts.calendar.get("exceptions_in_window") or 0
    if not rows:
        return _finding(
            check,
            "WARNING",
            "There are no exception dates, so a calendar lesson cannot demonstrate a holiday "
            "moving a finish date.",
        )
    if not inside:
        return _finding(
            check,
            "WARNING",
            "Every exception date falls outside the planned window, so none of them changes a "
            "duration the learner can observe.",
            {"exception_rows": rows},
        )
    return _finding(
        check,
        "PASS",
        f"{inside} of {rows} exception dates fall inside the planned window.",
        {"shift_rows": facts.calendar.get("shift_rows")},
    )


@_register(
    "calendar.resource_calendars",
    "calendar",
    "resource calendar rows resolve and cover the pool",
)
def _check_resource_calendars(facts, persisted):
    check = CHECK_BY_ID["calendar.resource_calendars"]
    unknown = _list(facts.calendar.get("resource_calendars_unknown"))
    rows = facts.calendar.get("resource_calendar_rows") or 0
    pool = facts.resources.get("pool") or 0
    if unknown:
        return _finding(
            check,
            "WARNING",
            "Some resource calendars point at a calendar id that is not in the reference rows.",
            {"unknown_calendar_resources": unknown},
        )
    if not rows:
        return _finding(
            check,
            "WARNING",
            "No resource calendar rows are recorded, so capacity has to be read from the project "
            "default instead of the resource.",
            {"resource_pool": pool},
        )
    if pool and rows < pool:
        return _finding(
            check,
            "WARNING",
            "Fewer resources carry their own calendar than exist in the pool.",
            {"resource_calendar_rows": rows, "resource_pool": pool},
        )
    return _finding(
        check, "PASS", f"{rows} resource calendar rows cover a pool of {pool}.",
    )


# ------------------------------------------------------------------ dates --


@_register("dates.status_date", "dates", "a parseable status date on settings or the project row")
def _check_status_date(facts, persisted):
    check = CHECK_BY_ID["dates.status_date"]
    value = facts.settings.get("status_date") or facts.identity.get("status_date")
    if not value:
        return _finding(
            check,
            "FAIL",
            "No status date is recorded, so as-of reporting has nothing to be as-of.",
        )
    if facts.identity.get("status_date") and facts.settings.get("status_date") and (
        facts.identity.get("status_date") != facts.settings.get("status_date")
    ):
        return _finding(
            check,
            "WARNING",
            "The project row and the settings row carry different status dates; the settings "
            "value is used and the difference is reported.",
            {"project": facts.identity.get("status_date"), "settings": facts.settings.get("status_date")},
        )
    return _finding(check, "PASS", f"The recorded status date is {value}.")


@_register(
    "dates.data_date_order",
    "dates",
    "schedule option data date recorded and not ahead of the planned finish",
)
def _check_data_date(facts, persisted):
    check = CHECK_BY_ID["dates.data_date_order"]
    data_date = facts.option.get("data_date") or ""
    status_date = facts.settings.get("status_date") or ""
    finish = facts.identity.get("planned_finish") or ""
    inverted = _list(facts.structure.get("activities_with_inverted_dates"))
    if inverted:
        return _finding(
            check,
            "FAIL",
            "Activities record a planned finish earlier than their planned start.",
            {"inverted_activities": inverted, "count": len(_list(facts.structure.get("activities_with_inverted_dates"), 10_000))},
        )
    if not data_date:
        return _finding(
            check,
            "FAIL",
            "The schedule option carries no data date, so nothing can be computed as of a date.",
        )
    if finish and data_date > finish:
        return _finding(
            check,
            "WARNING",
            "The data date is later than the planned finish, so a remaining-work lesson reports no "
            "work left.",
            {"data_date": data_date, "planned_finish": finish},
        )
    if status_date and data_date != status_date:
        return _finding(
            check,
            "WARNING",
            f"The schedule option data date ({data_date}) differs from the recorded status date "
            f"({status_date}); lessons will quote both.",
        )
    return _finding(
        check,
        "PASS",
        f"The data date {data_date} agrees with the status date and lies inside the planned window.",
        {"planned_start": facts.identity.get("planned_start"), "planned_finish": finish},
    )


@_register("dates.window", "dates", "planned start before planned finish, status date inside it")
def _check_window(facts, persisted):
    check = CHECK_BY_ID["dates.window"]
    start, finish = facts.identity.get("planned_start") or "", facts.identity.get("planned_finish") or ""
    status_date = facts.settings.get("status_date") or ""
    if not start or not finish:
        return _finding(
            check, "WARNING", "The planned window is not fully recorded.",
            {"planned_start": start, "planned_finish": finish},
        )
    if finish < start:
        return _finding(
            check, "FAIL", "The planned finish precedes the planned start.",
            {"planned_start": start, "planned_finish": finish},
        )
    if status_date and not (start <= status_date <= finish):
        return _finding(
            check,
            "WARNING",
            "The status date lies outside the planned window, so progress and variance read "
            "against an out-of-range as-of date.",
            {"status_date": status_date, "planned_start": start, "planned_finish": finish},
        )
    return _finding(check, "PASS", f"The planned window runs {start} to {finish}.")


# ------------------------------------------------------ schedule integrity --


@_register("schedule.relationship_endpoints", "schedule_logic", "both endpoints of every link exist")
def _check_rel_endpoints(facts, persisted):
    check = CHECK_BY_ID["schedule.relationship_endpoints"]
    dangling = _list(facts.schedule.get("relationships_dangling"))
    if dangling:
        return _finding(
            check,
            "FAIL",
            "Relationships reference an activity that is not in the reference rows, so the "
            "network cannot be traversed.",
            {"dangling_relationships": dangling, "count": len(_list(facts.schedule.get("relationships_dangling"), 10_000))},
        )
    return _finding(
        check,
        "PASS",
        f"All {facts.schedule.get('relationships')} relationship endpoints resolve to recorded activities.",
    )


@_register(
    "schedule.relationship_types",
    "schedule_logic",
    "types within FS/SS/FF/SF and more than one type present",
)
def _check_rel_types(facts, persisted):
    check = CHECK_BY_ID["schedule.relationship_types"]
    legal = {"FS", "SS", "FF", "SF"}
    types = dict(facts.schedule.get("relationship_types") or {})
    unknown = sorted(set(types) - legal)
    if unknown:
        return _finding(
            check,
            "FAIL",
            "Relationships carry a type outside the supported set, so the engine's convention "
            "cannot be applied.",
            {"unknown_types": unknown, "recorded": types},
        )
    if not types:
        return _finding(check, "FAIL", "There are no relationships to type.")
    if len(types) < 2:
        return _finding(
            check,
            "WARNING",
            "Only one relationship type is recorded, so a logic lesson cannot contrast how the "
            "types drive dates.",
            {"recorded": types},
        )
    return _finding(check, "PASS", "Relationship types in use: " + ", ".join(
        f"{name} x{count}" for name, count in sorted(types.items())
    ))


@_register("schedule.no_self_links", "schedule_logic", "no link whose predecessor is its successor")
def _check_self_links(facts, persisted):
    check = CHECK_BY_ID["schedule.no_self_links"]
    self_links = _list(facts.schedule.get("relationships_self"))
    if self_links:
        return _finding(
            check,
            "FAIL",
            "A relationship links an activity to itself, which makes its own dates its constraint.",
            {"self_link_relationships": self_links},
        )
    return _finding(check, "PASS", "No activity is related to itself.")


@_register("schedule.cycle_free", "schedule_logic", "topological pass reaches every activity")
def _check_cycle_free(facts, persisted):
    check = CHECK_BY_ID["schedule.cycle_free"]
    if not facts.structure.get("activities"):
        return _finding(
            check, "FAIL", "Without activity rows there is no network to test for cycles."
        )
    if facts.schedule.get(CYCLE_FREE) is not True:
        return _finding(
            check,
            "FAIL",
            "The relationship network contains a cycle, so dates cannot be forward-passed and no "
            "float figure would be meaningful.",
            {"cyclic_activities": _list(facts.schedule.get("cyclic_activities"))},
        )
    return _finding(
        check,
        "PASS",
        f"The network is acyclic across {facts.structure.get('activities')} activities and "
        f"{facts.schedule.get('relationships')} links.",
    )


@_register(
    "schedule.density",
    "schedule_logic",
    f">= {MIN_RELATIONSHIPS_PER_ACTIVITY} links per activity so the network is a network",
)
def _check_density(facts, persisted):
    check = CHECK_BY_ID["schedule.density"]
    ratio = facts.schedule.get("relationships_per_activity") or 0.0
    if float(ratio) < MIN_RELATIONSHIPS_PER_ACTIVITY:
        return _finding(
            check,
            "WARNING",
            f"{ratio} relationships per activity is too sparse for a logic or float lesson to "
            "show propagation through more than one successor.",
            {"relationships_per_activity": ratio},
        )
    return _finding(
        check,
        "PASS",
        f"{ratio} relationships per activity gives a network a change can propagate through.",
    )


@_register(
    "schedule.lag_calendars",
    "schedule_logic",
    "lag calendars resolvable; lagged links state a basis",
)
def _check_lag_calendars(facts, persisted):
    check = CHECK_BY_ID["schedule.lag_calendars"]
    unknown = _list(facts.schedule.get("relationships_unknown_lag_calendar"))
    if unknown:
        return _finding(
            check,
            "FAIL",
            "A link's lag calendar is not among the reference calendars, so the lag has no working "
            "pattern to be counted in.",
            {"unknown_lag_calendars": unknown},
        )
    without = facts.schedule.get("relationships_lag_without_calendar") or 0
    if without:
        return _finding(
            check,
            "WARNING",
            f"{without} links carry a non-zero lag with no lag calendar, so the resolution basis "
            f"({facts.option.get('calendar_for_relationship_lag') or 'unrecorded'}) decides them.",
        )
    return _finding(
        check,
        "PASS",
        "Every lagged link names a resolvable lag calendar.",
        {"calendar_for_relationship_lag": facts.option.get("calendar_for_relationship_lag")},
    )


# ------------------------------------------------------------- baselines --


@_register("baseline.present", "baseline", ">=1 baseline row")
def _check_baseline_present(facts, persisted):
    check = CHECK_BY_ID["baseline.present"]
    ids = list(facts.baseline.get("baseline_ids") or [])
    if not ids:
        return _finding(
            check,
            "FAIL",
            "There is no baseline, so variance has nothing to be measured against.",
        )
    return _finding(check, "PASS", f"{len(ids)} baseline(s) recorded: " + ", ".join(ids[:4]))


@_register(
    "baseline.activity_coverage",
    "baseline",
    "baseline activity rows cover the activity set",
)
def _check_baseline_coverage(facts, persisted):
    check = CHECK_BY_ID["baseline.activity_coverage"]
    coverage = float(facts.baseline.get("baseline_activity_coverage") or 0.0)
    if coverage <= 0:
        return _finding(
            check,
            "FAIL",
            "No baseline row reaches any recorded activity, so activity-level variance cannot be "
            "read at all.",
            {"coverage": coverage},
        )
    if coverage < 1:
        return _finding(
            check,
            "WARNING",
            f"Only {coverage:.0%} of activities appear in the baseline, so variance for the rest "
            "has no basis and will be reported as unavailable.",
            {"coverage": coverage, "baseline_activity_rows": facts.baseline.get("baseline_activity_rows")},
        )
    return _finding(
        check,
        "PASS",
        f"{coverage:.0%} of activities are covered by the baseline snapshot.",
    )


@_register("baseline.immutable", "baseline", "each baseline declares an immutable snapshot")
def _check_baseline_immutable(facts, persisted):
    check = CHECK_BY_ID["baseline.immutable"]
    not_immutable = _list(facts.baseline.get("baselines_not_immutable"))
    if not_immutable:
        return _finding(
            check,
            "FAIL",
            "A baseline is not marked as an immutable snapshot, so a variance lesson would be "
            "comparing against something that can move underneath it.",
            {"baselines": not_immutable},
        )
    return _finding(
        check,
        "PASS",
        "Every recorded baseline is marked as an immutable snapshot.",
        {"baseline_ids": list(facts.baseline.get("baseline_ids") or [])[:4]},
    )


@_register(
    "baseline.approved",
    "baseline",
    "an approval record exists for a recorded baseline id",
)
def _check_baseline_approved(facts, persisted):
    check = CHECK_BY_ID["baseline.approved"]
    approved = _list(facts.baseline.get("approved_baseline_ids"))
    known = set(facts.baseline.get("baseline_ids") or [])
    if not approved:
        return _finding(
            check,
            "FAIL",
            "No approval record names a baseline, so the snapshot the learner would compare "
            "against is unapproved reference data.",
            {"approval_rows": facts.baseline.get("approval_rows")},
        )
    if not known.intersection(approved):
        return _finding(
            check,
            "WARNING",
            "The approval record names an object id that is not among the recorded baselines.",
            {"approved_object_ids": approved, "baseline_ids": sorted(known)[:4]},
        )
    return _finding(
        check,
        "PASS",
        "A recorded baseline carries an approval decision: " + ", ".join(approved[:4]),
    )


# ------------------------------------------------------------- progress --


@_register("progress.rows", "progress", ">=1 progress row for a recorded activity")
def _check_progress_rows(facts, persisted):
    check = CHECK_BY_ID["progress.rows"]
    unknown = _list(facts.progress.get("unknown_activity"))
    rows = facts.progress.get("rows") or 0
    if unknown:
        return _finding(
            check,
            "FAIL",
            "Progress rows name an activity that is not in the reference rows.",
            {"unknown_activity": unknown},
        )
    if not rows:
        return _finding(
            check,
            "FAIL",
            "There are no progress rows, so an earned-value lesson has no as-of performance to "
            "read.",
        )
    return _finding(
        check,
        "PASS",
        f"{rows} progress rows cover {facts.progress.get('coverage'):.0%} of activities.",
        {"status_dates": list(facts.progress.get("status_dates") or [])[:3]},
    )


@_register(
    "progress.consistency",
    "progress",
    "completed rows have no remaining duration and an actual finish; physical in 0..100",
)
def _check_progress_consistency(facts, persisted):
    check = CHECK_BY_ID["progress.consistency"]
    contradictions = _list(facts.progress.get("completed_with_remaining"))
    out_of_range = _list(facts.progress.get("physical_out_of_range"))
    if contradictions or out_of_range:
        return _finding(
            check,
            "FAIL",
            "Progress rows contradict themselves (a completed activity with remaining duration or "
            "no actual finish, or a physical percent outside 0-100), so no progress figure is "
            "safe to read.",
            {"completed_with_remaining": contradictions, "physical_out_of_range": out_of_range},
        )
    mismatch = _list(facts.progress.get("status_mismatch_with_activity"))
    if mismatch:
        return _finding(
            check,
            "WARNING",
            "The status on a progress row differs from the status on its activity row; lessons will "
            "quote the activity row and name the difference.",
            {"status_mismatch_activities": mismatch},
        )
    return _finding(
        check,
        "PASS",
        "Progress rows agree with their activity rows on status, remaining duration and completion.",
    )


@_register("progress.actual_costs", "cost", "actual cost rows exist where progress is recorded")
def _check_actual_costs(facts, persisted):
    check = CHECK_BY_ID["progress.actual_costs"]
    rows = facts.cost.get("actual_cost_rows") or 0
    if not rows:
        return _finding(
            check,
            "WARNING",
            "No actual cost rows are recorded, so cost variance has a basis only in budget, not in "
            "what was spent.",
            {"progress_rows": facts.progress.get("rows")},
        )
    return _finding(check, "PASS", f"{rows} actual cost rows are recorded.")


# ----------------------------------------------------------------- cost --


@_register("cost.periods", "cost", "a cost period contains the status date")
def _check_cost_periods(facts, persisted):
    check = CHECK_BY_ID["cost.periods"]
    if not facts.cost.get("periods_cover_status_date"):
        return _finding(
            check,
            "WARNING",
            "No recorded cost period contains the status date, so a period-basis figure has to be "
            "stated as unpriced rather than interpolated.",
            {"period_rows": facts.cost.get("period_rows"), "status_date": facts.settings.get("status_date")},
        )
    return _finding(
        check,
        "PASS",
        f"{facts.cost.get('period_rows')} cost periods contain the status date.",
    )


@_register(
    "cost.budget_coverage",
    "cost",
    "activity budget rows cover the activity set",
)
def _check_budget_coverage(facts, persisted):
    check = CHECK_BY_ID["cost.budget_coverage"]
    coverage = float(facts.cost.get("budget_coverage") or 0.0)
    if coverage <= 0:
        return _finding(
            check,
            "WARNING",
            "No activity carries a budget row, so earned value has no budgeted cost to measure.",
        )
    if coverage < 1:
        return _finding(
            check,
            "WARNING",
            f"Only {coverage:.0%} of activities carry a budget row.",
            {"budget_rows": facts.cost.get("budget_rows")},
        )
    return _finding(
        check, "PASS", f"{coverage:.0%} of activities carry a budget row.",
        {"project_budget_rows": facts.cost.get("project_budget_rows")},
    )


@_register("cost.accounts", "cost", "cost accounts exist")
def _check_cost_accounts(facts, persisted):
    check = CHECK_BY_ID["cost.accounts"]
    rows = facts.cost.get("cost_account_rows") or 0
    if not rows:
        return _finding(
            check,
            "WARNING",
            "No cost accounts are recorded, so actual costs have no structure to be grouped in.",
        )
    return _finding(check, "PASS", f"{rows} cost accounts are recorded.")


# -------------------------------------------------- calculation viability --


@_register("calc.engine_required", "calculation", "settings require the CUBI schedule engine")
def _check_engine_required(facts, persisted):
    check = CHECK_BY_ID["calc.engine_required"]
    required = facts.settings.get("schedule_engine_required")
    if required is None:
        return _finding(
            check,
            "FAIL",
            "The project does not record whether its schedule must come from the engine, so a "
            "float or critical-path lesson would be teaching an unsourced figure.",
            {"schedule_engine": facts.option.get("schedule_engine") or "unrecorded"},
        )
    if not required:
        return _finding(
            check,
            "FAIL",
            "The project records that the schedule engine is not required, so calculated results "
            "on it are not engine output.",
            {"schedule_engine_required": required},
        )
    return _finding(
        check,
        "PASS",
        "The project requires the CUBI engine"
        + (f" ({facts.option.get('schedule_engine')})" if facts.option.get("schedule_engine") else "")
        + ".",
        {"float_calculation": facts.settings.get("default_duration_unit")},
    )


@_register(
    "calc.options_present",
    "calculation",
    "one schedule option row with data date, critical-activity definition and float paths",
)
def _check_options(facts, persisted):
    check = CHECK_BY_ID["calc.options_present"]
    count = facts.option.get("option_count") or 0
    if not count:
        return _finding(
            check,
            "FAIL",
            "No schedule option row is recorded, so the calculation basis is unknown.",
        )
    missing = [
        name
        for name, value in (
            ("critical_activity_definition", facts.option.get("critical_activity_definition")),
            ("out_of_sequence_progress", facts.option.get("out_of_sequence_progress")),
            ("calendar_for_relationship_lag", facts.option.get("calendar_for_relationship_lag")),
        )
        if not value
    ]
    if count > 1:
        return _finding(
            check,
            "WARNING",
            f"{count} schedule options exist; the readiness figures below describe the first only.",
            {"option_count": count},
        )
    if missing:
        return _finding(
            check,
            "WARNING",
            "The schedule option omits "
            + ", ".join(missing)
            + "; lessons will state the basis as unrecorded rather than assume one.",
            {"missing": missing},
        )
    return _finding(
        check,
        "PASS",
        f"Calculation basis: {facts.option.get('critical_activity_definition')}, "
        f"{facts.option.get('out_of_sequence_progress')} out-of-sequence, "
        f"{facts.option.get('float_path_count')} float paths, retained logic "
        f"{facts.option.get('retained_logic')}.",
        {"data_date": facts.option.get("data_date")},
    )


@_register("calc.open_work", "calculation", ">=1 activity not Completed")
def _check_open_work(facts, persisted):
    check = CHECK_BY_ID["calc.open_work"]
    statuses = dict(facts.structure.get("activity_statuses") or {})
    open_work = sum(
        count for status, count in statuses.items() if status not in {"Completed", "Finished"}
    )
    if not statuses:
        return _finding(check, "FAIL", "No activity carries a recorded status.")
    if not open_work:
        return _finding(
            check,
            "FAIL",
            "Every activity is complete, so there is no remaining work for a simulation or "
            "progress lesson to act on.",
            {"statuses": statuses},
        )
    return _finding(
        check,
        "PASS",
        f"{open_work} of {sum(statuses.values())} activities still carry work.",
        {"statuses": statuses},
    )


# ----------------------------------------------------------- performance --


@_register(
    "performance.activity_scale",
    "performance",
    f"activities <= {ACTIVITY_SCALE_LIMIT} and WBS <= {WBS_SCALE_LIMIT}",
)
def _check_activity_scale(facts, persisted):
    check = CHECK_BY_ID["performance.activity_scale"]
    activities = facts.structure.get("activities") or 0
    wbs_nodes = facts.structure.get("wbs_nodes") or 0
    if activities > ACTIVITY_SCALE_LIMIT or wbs_nodes > WBS_SCALE_LIMIT:
        return _finding(
            check,
            "WARNING",
            "This reference project is larger than the interactive coaching threshold, so a "
            "session should narrow to one WBS branch before asking for whole-network results.",
            {"activities": activities, "wbs_nodes": wbs_nodes, "limit": ACTIVITY_SCALE_LIMIT},
        )
    return _finding(
        check,
        "PASS",
        f"{activities} activities and {wbs_nodes} WBS nodes are inside the interactive limit.",
    )


@_register(
    "performance.run_duration",
    "performance",
    f"a recorded engine run completed within {ENGINE_RUN_WARN_MS} ms",
)
def _check_run_duration(facts, persisted):
    check = CHECK_BY_ID["performance.run_duration"]
    run = _map(persisted.get("run"))
    if not run:
        return _finding(
            check,
            "SKIPPED",
            "No schedule engine run is reported for this deployment, so calculation performance "
            "is unmeasured rather than assumed.",
            {"reference_digest": facts.reference_digest},
        )
    duration = _num(run.get("duration_ms"))
    status = _text(run.get("status"))
    warnings = run.get("warnings")
    evidence = {
        "run_status": status,
        "duration_ms": duration,
        "warning_count": len(warnings) if isinstance(warnings, (list, tuple)) else 0,
        "engine_version": _text(run.get("engine_version")),
        "project_revision": run.get("project_revision"),
    }
    if status and status.lower() not in {"success", "completed", "succeeded"}:
        return _finding(
            check,
            "FAIL",
            f"The recorded engine run ended {status}, so the published figures on this project are "
            "not a sound basis for a calculation lesson.",
            evidence,
        )
    if duration is not None and duration > ENGINE_RUN_WARN_MS:
        return _finding(
            check,
            "WARNING",
            f"The recorded engine run took {int(duration)} ms, so an interactive lesson should "
            "scope the request rather than recompute the whole network.",
            evidence,
        )
    if isinstance(warnings, (list, tuple)) and warnings:
        return _finding(
            check,
            "WARNING",
            "The recorded engine run completed with warnings, which the lesson will name instead "
            "of presenting the result as clean.",
            evidence,
        )
    return _finding(
        check,
        "PASS",
        f"The recorded engine run completed in {int(duration or 0)} ms.",
        evidence,
    )


# ------------------------------------------------------------ resources --


@_register("resources.pool", "resources", ">=1 resource row")
def _check_resource_pool(facts, persisted):
    check = CHECK_BY_ID["resources.pool"]
    pool = facts.resources.get("pool") or 0
    if not pool:
        return _finding(
            check, "FAIL", "The reference project records no resources, so capacity has no subject."
        )
    unknown = _list(facts.resources.get("assignments_unknown_resource"))
    if unknown:
        return _finding(
            check,
            "FAIL",
            "Assignments name a resource that is not in the resource pool.",
            {"unknown_resource_assignments": unknown},
        )
    return _finding(
        check,
        "PASS",
        f"{pool} resources with {facts.resources.get('role_rows')} role rows and "
        f"{facts.resources.get('skill_rows')} skill rows; {facts.resources.get('assignments')} "
        f"assignments resolve across a pool of "
        f"{facts.resources.get('assignable_pool')} resources, equipment and materials.",
    )


@_register(
    "resources.assignment_coverage",
    "resources",
    f">= {MIN_ASSIGNMENT_COVERAGE:.0%} of activities carry an assignment",
)
def _check_assignment_coverage(facts, persisted):
    check = CHECK_BY_ID["resources.assignment_coverage"]
    coverage = float(facts.resources.get("assigned_activity_coverage") or 0.0)
    if coverage <= 0:
        return _finding(
            check,
            "FAIL",
            "No activity carries a resource assignment, so a capacity lesson has nothing to load.",
        )
    if coverage < MIN_ASSIGNMENT_COVERAGE:
        return _finding(
            check,
            "WARNING",
            f"Only {coverage:.0%} of activities carry an assignment, so capacity reading will be "
            "about a thin slice of the schedule.",
            {"coverage": coverage, "assignments": facts.resources.get("assignments")},
        )
    return _finding(
        check,
        "PASS",
        f"{coverage:.0%} of activities carry an assignment across "
        f"{facts.resources.get('assigned_resource_ids')} resources.",
    )


@_register("resources.skills", "resources", "skill rows for pool members")
def _check_resource_skills(facts, persisted):
    check = CHECK_BY_ID["resources.skills"]
    rows = facts.resources.get("skill_rows") or 0
    pool = facts.resources.get("pool") or 0
    if not rows:
        return _finding(
            check,
            "WARNING",
            "No resource skills are recorded, so assignment-by-capability cannot be demonstrated.",
        )
    if pool and rows < pool:
        return _finding(
            check,
            "WARNING",
            "Some resources carry no skill row, so a role-matching step will report them as "
            "unskilled rather than infer a skill.",
            {"skill_rows": rows, "resource_pool": pool},
        )
    return _finding(check, "PASS", f"{rows} skill rows are recorded for {pool} resources.")


@_register("resources.availability", "resources", "availability rows exist for the pool")
def _check_availability(facts, persisted):
    check = CHECK_BY_ID["resources.availability"]
    rows = facts.resources.get("availability_rows") or 0
    pool = facts.resources.get("pool") or 0
    if not rows:
        return _finding(
            check,
            "WARNING",
            "No availability rows are recorded, so capacity can only be read from maximum units.",
        )
    if pool and rows < pool:
        return _finding(
            check,
            "WARNING",
            "Fewer resources have an availability period than exist in the pool.",
            {"availability_rows": rows, "resource_pool": pool},
        )
    return _finding(check, "PASS", f"{rows} availability rows cover the pool.")


@_register("resources.rate_coverage", "resources", "every resource has a rate row")
def _check_rate_coverage(facts, persisted):
    check = CHECK_BY_ID["resources.rate_coverage"]
    rows = facts.resources.get("rate_rows") or 0
    pool = facts.resources.get("pool") or 0
    if not rows:
        return _finding(
            check,
            "WARNING",
            "No rates are recorded, so a costed capacity answer would be unsourced.",
        )
    if pool and rows < pool:
        return _finding(
            check,
            "WARNING",
            "Some resources have no rate row, so costed figures cover part of the pool only.",
            {"rate_rows": rows, "resource_pool": pool},
        )
    return _finding(check, "PASS", f"{rows} rate rows for a pool of {pool}.")


@_register(
    "resources.overallocation",
    "resources",
    "capacity service reports load above availability for at least one resource",
)
def _check_overallocation(facts, persisted):
    check = CHECK_BY_ID["resources.overallocation"]
    load = persisted.get("capacity_load")
    if not isinstance(load, Mapping) or not load.get("resources"):
        return _finding(
            check,
            "SKIPPED",
            "Over-allocation is a computed figure and the capacity service did not supply one for "
            "this request; the reference rows cannot answer it, because availability is recorded "
            "as a fraction of an FTE while assignment spreads are recorded in hours.",
            {"availability_rows": facts.resources.get("availability_rows")},
        )
    over = [
        _text(item.get("resource_id"))
        for item in list(load.get("resources") or [])
        if isinstance(item, Mapping) and item.get("overallocated")
    ]
    if not over:
        return _finding(
            check,
            "WARNING",
            "The capacity figures report no over-allocated resource, so a leveling lesson has no "
            "real conflict to resolve and will be demonstrated on a hypothetical instead.",
            {"resources_considered": len(list(load.get("resources") or []))},
        )
    return _finding(
        check,
        "PASS",
        f"{len(over)} resources are over-allocated in the current window, which is what a leveling "
        "lesson needs.",
        {"overallocated": sorted(over)[:6]},
    )


@_register("resources.leveling_log", "resources", "a stored leveling pass exists to read")
def _check_leveling_log(facts, persisted):
    check = CHECK_BY_ID["resources.leveling_log"]
    log = persisted.get("leveling_log")
    if log is None:
        return _finding(
            check,
            "SKIPPED",
            "No leveling log service is composed for this request, so the report says the stored "
            "leveling history is unavailable rather than describing an invented pass.",
        )
    entries = log if isinstance(log, (list, tuple)) else [log]
    if not entries:
        return _finding(
            check,
            "WARNING",
            "The leveling log is empty, so the lesson reads a result the project has never produced.",
        )
    return _finding(check, "PASS", f"{len(entries)} stored leveling pass(es) can be read.")


# ----------------------------------------------------------------- risk --


@_register("risk.register_populated", "risk", ">=1 risk register row")
def _check_risk_register(facts, persisted):
    check = CHECK_BY_ID["risk.register_populated"]
    risks = facts.risk.get("risks") or 0
    if not risks:
        return _finding(
            check,
            "FAIL",
            "The risk register is empty, so there is nothing to read and no basis for a candidate.",
        )
    return _finding(
        check,
        "PASS",
        f"{risks} risks are recorded across {len(list(facts.risk.get('categories') or []))} categories.",
        {"categories": list(facts.risk.get("categories") or [])},
    )


@_register("risk.owners_assigned", "risk", "each risk names an OBS owner that exists")
def _check_risk_owners(facts, persisted):
    check = CHECK_BY_ID["risk.owners_assigned"]
    unknown = _list(facts.risk.get("unknown_owner"))
    none = _list(facts.risk.get("without_owner"))
    if unknown:
        return _finding(
            check,
            "WARNING",
            "Some risks name an owner outside the recorded OBS, so ownership will be quoted as "
            "unresolved.",
            {"unknown_owner_risks": unknown},
        )
    if none:
        return _finding(
            check,
            "WARNING",
            "Some risks have no owner, which is one of the register's own completeness findings.",
            {"ownerless_risks": none, "count": len(_list(facts.risk.get("without_owner"), 10_000))},
        )
    return _finding(check, "PASS", "Every risk names a recorded owner.")


@_register("risk.responses_present", "risk", "each risk has at least one response row")
def _check_risk_responses(facts, persisted):
    check = CHECK_BY_ID["risk.responses_present"]
    missing = _list(facts.risk.get("risks_without_response"))
    if missing:
        return _finding(
            check,
            "WARNING",
            "Some risks carry no response row, so the register's own completeness is part of the "
            "lesson rather than something to gloss over.",
            {"risks_without_response": missing, "response_rows": facts.risk.get("responses")},
        )
    return _finding(
        check,
        "PASS",
        f"{facts.risk.get('responses')} response rows cover every recorded risk.",
    )


@_register("risk.wbs_links", "risk", "risk WBS references resolve")
def _check_risk_wbs(facts, persisted):
    check = CHECK_BY_ID["risk.wbs_links"]
    unknown = _list(facts.risk.get("unknown_wbs"))
    if unknown:
        return _finding(
            check,
            "WARNING",
            "Some risks point at a WBS node that is not in the reference rows, so the risk cannot "
            "be placed in the deliverable it belongs to.",
            {"unknown_wbs_risks": unknown},
        )
    return _finding(check, "PASS", "Every risk's WBS reference resolves to a recorded node.")


# ------------------------------------------------------ other registers --


@_register("quality.registers", "quality", "at least one quality/HSE/NCR register row")
def _check_quality_registers(facts, persisted):
    check = CHECK_BY_ID["quality.registers"]
    registers = facts.registers
    total = sum(
        int(registers.get(name) or 0)
        for name in ("quality_register", "hse_register", "ncr_register", "inspection_requests")
    )
    if not total:
        return _finding(
            check,
            "WARNING",
            "No quality, HSE, NCR or inspection rows exist, so the compliance lesson covers "
            "schedule and cost findings only.",
        )
    return _finding(
        check,
        "PASS",
        f"{total} quality/HSE/NCR/inspection rows are recorded.",
        {name: registers.get(name) for name in ("quality_register", "hse_register", "ncr_register", "inspection_requests")},
    )


@_register("documents.register", "documents", "document rows with revisions")
def _check_documents(facts, persisted):
    check = CHECK_BY_ID["documents.register"]
    documents = int(facts.registers.get("document_register") or 0)
    revisions = int(facts.registers.get("document_revisions") or 0)
    if not documents:
        return _finding(
            check,
            "WARNING",
            "No documents are registered, so a deliverable-evidence step has nothing to cite.",
        )
    if revisions < documents:
        return _finding(
            check,
            "WARNING",
            "Fewer revision rows than documents, so revision history is partial.",
            {"documents": documents, "revisions": revisions},
        )
    return _finding(check, "PASS", f"{documents} documents with {revisions} revision rows.")


@_register("report.forms_available", "reporting", ">=1 active form definition")
def _check_forms(facts, persisted):
    check = CHECK_BY_ID["report.forms_available"]
    active = int(facts.registers.get("active_forms") or 0)
    forms = int(facts.registers.get("forms_register") or 0)
    if not forms:
        return _finding(
            check,
            "WARNING",
            "No forms are registered, so a reporting lesson cannot show a form-backed output.",
        )
    if not active:
        return _finding(
            check,
            "WARNING",
            f"{forms} forms exist but none is active, so a report has to be built on stored "
            "figures instead of a form.",
        )
    return _finding(check, "PASS", f"{active} active form definition(s) out of {forms}.")


CHECKS: tuple[_Check, ...] = tuple(
    _Check(check_id=check_id, area=area, describe=describe, run=fn)
    for (fn, check_id, area, describe) in _CHECK_BUILDERS
)
CHECK_IDS: tuple[str, ...] = tuple(check.check_id for check in CHECKS)
CHECK_BY_ID: Mapping[str, _Check] = {check.check_id: check for check in CHECKS}


def run_checks(
    facts: ReferenceFacts, *, persisted: Mapping[str, object] | None = None
) -> dict[str, PreflightFinding]:
    """Every check, once, in declaration order, keyed by check id."""

    context = dict(persisted or {})
    findings: dict[str, PreflightFinding] = {}
    for check in CHECKS:
        finding = check.run(facts, context)
        if finding.check_id != check.check_id:
            raise PreflightError(
                "COACHING_PREFLIGHT_CHECK_MISMATCH",
                f"{check.check_id} reported as {finding.check_id}.",
            )
        findings[check.check_id] = finding
    return findings


@dataclass(frozen=True)
class LessonReadiness:
    """Whether this learner may attempt this lesson on this project, and what decided it."""

    lesson_id: str
    skill_level: str
    domain: str
    status: str
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    skipped: tuple[str, ...]
    supported_operations: tuple[str, ...]
    unavailable_operations: tuple[str, ...]
    estimated_minutes: int

    def as_dict(self) -> dict[str, object]:
        return {
            "lesson_id": self.lesson_id,
            "skill_level": self.skill_level,
            "domain": self.domain,
            "status": self.status,
            "blockers": list(self.blockers),
            "warnings": list(self.warnings),
            "skipped": list(self.skipped),
            "supported_operations": list(self.supported_operations),
            "unavailable_operations": list(self.unavailable_operations),
            "estimated_minutes": self.estimated_minutes,
        }


@dataclass(frozen=True)
class PreflightReport:
    """The §4.3 answer: per-lesson readiness, per-capability readiness, diagnostics."""

    project_code: str
    playbook_version: str
    skill_level: str
    status: str
    lessons: tuple[LessonReadiness, ...]
    findings: Mapping[str, PreflightFinding]
    capability_readiness: Mapping[str, str]
    blocking_checks: tuple[str, ...]
    warning_checks: tuple[str, ...]
    skipped_checks: tuple[str, ...]
    supported_operations: tuple[str, ...]
    reference_digest: str
    measured: Mapping[str, object]
    contract_version: str = PREFLIGHT_CONTRACT

    def lesson(self, lesson_id: str) -> LessonReadiness | None:
        return next((item for item in self.lessons if item.lesson_id == lesson_id), None)

    def diagnostics(self, check_id: str) -> PreflightFinding | None:
        return self.findings.get(check_id)

    def as_dict(self) -> dict[str, object]:
        return {
            "contract_version": self.contract_version,
            "project_code": self.project_code,
            "playbook_version": self.playbook_version,
            "skill_level": self.skill_level,
            "status": self.status,
            "reference_digest": self.reference_digest,
            "capability_readiness": dict(self.capability_readiness),
            "blocking_checks": list(self.blocking_checks),
            "warning_checks": list(self.warning_checks),
            "skipped_checks": list(self.skipped_checks),
            "supported_operations": list(self.supported_operations),
            "measured": dict(self.measured),
            "lessons": [item.as_dict() for item in self.lessons],
            "checks": [item.as_dict() for item in self.findings.values()],
        }


def _roll_up(statuses: Iterable[str]) -> str:
    worst = max((_SEVERITY_RANK.get(status, 0) for status in statuses), default=0)
    return {0: "READY", 1: "READY_WITH_WARNINGS", 2: "BLOCKED"}[worst]


def _unknown_lesson_checks(
    lessons: Iterable[CoachingLesson], known: Iterable[str]
) -> tuple[tuple[str, tuple[str, ...]], ...]:
    known_ids = set(known)
    offenders = []
    for lesson in lessons:
        unknown = tuple(
            check_id
            for check_id in (*lesson.required_checks, *lesson.watch_checks)
            if check_id not in known_ids
        )
        if unknown:
            offenders.append((lesson.lesson_id, unknown))
    return tuple(offenders)


def evaluate_readiness(
    facts: ReferenceFacts,
    *,
    playbook: CoachingPlaybook = DEFAULT_PLAYBOOK,
    skill_level: str = "foundation",
    lesson_ids: Sequence[str] | None = None,
    persisted: Mapping[str, object] | None = None,
    composed_operations: Iterable[str] | None = None,
) -> PreflightReport:
    """The internal pre-flight service: measured rows in, readiness and diagnostics out."""

    if skill_level not in playbook.skill_levels:
        raise PreflightError(
            "COACHING_SKILL_LEVEL_UNSUPPORTED",
            f"{skill_level} is not one of {', '.join(SKILL_LEVELS)}.",
        )
    if playbook.version != PLAYBOOK_VERSION:
        raise PreflightError(f"COACHING_PLAYBOOK_VERSION_UNSUPPORTED:{playbook.version}")

    if lesson_ids is None:
        selected = playbook.plan(skill_level)
    else:
        wanted = [str(item).strip() for item in lesson_ids if str(item).strip()]
        missing = [
            lesson_id for lesson_id in wanted if playbook.lesson(lesson_id) is None
        ]
        if missing:
            raise PreflightError(
                "COACHING_LESSON_UNKNOWN",
                f"No such lesson(s) in {playbook.version}: {', '.join(missing)}.",
            )
        selected = tuple(playbook.lesson(lesson_id) for lesson_id in wanted)
    if not selected:
        raise PreflightError("COACHING_LESSON_SET_EMPTY")

    offenders = _unknown_lesson_checks(selected, CHECK_IDS)
    if offenders:
        detail = "; ".join(
            f"{lesson_id}: {', '.join(unknown)}" for lesson_id, unknown in offenders
        )
        raise PreflightError(
            "COACHING_LESSON_CHECK_UNKNOWN",
            f"The curriculum depends on checks the pre-flight service does not implement ({detail}).",
        )

    findings = run_checks(facts, persisted=persisted)
    context = dict(persisted or {})
    available = (
        None
        if composed_operations is None
        else {str(item).strip() for item in composed_operations}
    )

    lesson_rows: list[LessonReadiness] = []
    for lesson in selected:
        blockers = tuple(
            check_id
            for check_id in lesson.required_checks
            if findings[check_id].status == "FAIL"
        )
        warnings = tuple(
            check_id
            for check_id in (*lesson.required_checks, *lesson.watch_checks)
            if findings[check_id].status == "WARNING"
        )
        skipped = tuple(
            check_id
            for check_id in (*lesson.required_checks, *lesson.watch_checks)
            if findings[check_id].status == "SKIPPED"
        )
        if blockers:
            status = "BLOCKED"
        elif warnings or skipped:
            status = "READY_WITH_WARNINGS"
        else:
            status = "READY"
        if status == "BLOCKED":
            supported, unavailable = (), tuple(lesson.tools)
        elif available is None:
            supported, unavailable = tuple(lesson.tools), ()
        else:
            supported = tuple(tool for tool in lesson.tools if tool in available)
            unavailable = tuple(tool for tool in lesson.tools if tool not in available)
        lesson_rows.append(
            LessonReadiness(
                lesson_id=lesson.lesson_id,
                skill_level=lesson.skill_level,
                domain=lesson.domain,
                status=status,
                blockers=blockers,
                warnings=warnings,
                skipped=skipped,
                supported_operations=supported,
                unavailable_operations=unavailable,
                estimated_minutes=lesson.estimated_minutes,
            )
        )

    capability: dict[str, str] = {}
    for family, tiers in CAPABILITY_FAMILIES.items():
        tier_lessons = [row for row in lesson_rows if row.skill_level in tiers]
        capability[family] = (
            _roll_up([row.status for row in tier_lessons]) if tier_lessons else "BLOCKED"
        )
    cpm_checks = [findings[check_id] for check_id in CPM_SIMULATION_CHECKS]
    capability[CPM_SIMULATION_CAPABILITY] = _roll_up([item.status for item in cpm_checks])

    # The named lists describe what the selected lessons actually depend on. All 49 measurements
    # stay in ``findings``; promoting an unrelated check into ``blocking_checks`` would tell a
    # caller the session is blocked by something no lesson in it needs.
    dependent = {
        check_id
        for lesson in selected
        for check_id in (*lesson.required_checks, *lesson.watch_checks)
    }
    blocking = tuple(
        check_id
        for check_id, item in findings.items()
        if item.status == "FAIL" and check_id in dependent
    )
    warning = tuple(
        check_id
        for check_id, item in findings.items()
        if item.status == "WARNING" and check_id in dependent
    )
    skipped = tuple(
        check_id
        for check_id, item in findings.items()
        if item.status == "SKIPPED" and check_id in dependent
    )
    overall = _roll_up([row.status for row in lesson_rows])
    supported_operations = tuple(
        dict.fromkeys(op for row in lesson_rows for op in row.supported_operations)
    )

    return PreflightReport(
        project_code=facts.project_code,
        playbook_version=playbook.version,
        skill_level=skill_level,
        status=overall,
        lessons=tuple(lesson_rows),
        findings=findings,
        capability_readiness=capability,
        blocking_checks=blocking,
        warning_checks=warning,
        skipped_checks=skipped,
        supported_operations=supported_operations,
        reference_digest=facts.reference_digest,
        measured={
            "activities": facts.structure.get("activities"),
            "wbs_nodes": facts.structure.get("wbs_nodes"),
            "relationships": facts.schedule.get("relationships"),
            "calendars": facts.calendar.get("calendars"),
            "baselines": facts.baseline.get("baselines"),
            "progress_rows": facts.progress.get("rows"),
            "resource_pool": facts.resources.get("pool"),
            "risks": facts.risk.get("risks"),
            "data_date": facts.option.get("data_date"),
            "status_date": facts.settings.get("status_date"),
            "reference_project_materialised": context.get("exists"),
            "checks_run": len(findings),
        },
    )


def preflight_reference_project(
    bundle: Mapping[str, object],
    project_code: str,
    *,
    playbook: CoachingPlaybook = DEFAULT_PLAYBOOK,
    skill_level: str = "foundation",
    lesson_ids: Sequence[str] | None = None,
    persisted: Mapping[str, object] | None = None,
    composed_operations: Iterable[str] | None = None,
) -> PreflightReport:
    """Measure and judge one reference project in one call (the internal service entry point)."""

    facts = facts_from_bundle(bundle, project_code)
    return evaluate_readiness(
        facts,
        playbook=playbook,
        skill_level=skill_level,
        lesson_ids=lesson_ids,
        persisted=persisted,
        composed_operations=composed_operations,
    )


__all__ = [
    "ACTIVITY_SCALE_LIMIT",
    "CAPABILITY_FAMILIES",
    "CHECKS",
    "CHECK_IDS",
    "CHECK_STATUSES",
    "CPM_SIMULATION_CAPABILITY",
    "CPM_SIMULATION_CHECKS",
    "PreflightError",
    "PreflightFinding",
    "PreflightReport",
    "PREFLIGHT_CONTRACT",
    "READINESS_STATUSES",
    "ReferenceFacts",
    "evaluate_readiness",
    "facts_from_bundle",
    "preflight_reference_project",
    "run_checks",
]
