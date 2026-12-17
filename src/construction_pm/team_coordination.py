"""Coordination derivations over the canonical Enterprise task register.

The Roadmap row this implements (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:46) asks for
prepared standup / weekly-review / issue-resolution summaries with proposed follow-ups, and its
acceptance boundary says the slice begins read-only: "task assignment, notifications or external meeting
actions require their own permission and approval contracts". So this module computes nothing that is not
stored and executes nothing at all. It never opens a store, and it borrows its whole vocabulary from the
canonical modules — status, priority and reference type come from
:mod:`construction_pm.enterprise_task`, never from a parallel list invented here.

Every claim an answer makes is attributable to a rule id in :data:`TEAM_DERIVATION_RULES`, and what the
register does not say is reported as a named absence rather than filled in:

* a blocked task with no open dependency in the loaded population is ``blocked_without_visible_cause``
  — the reason is unknown, not absent;
* a dependency id outside the loaded page is ``TASK_DEPENDENCY_UNRESOLVED`` — the chain is open, so no
  answer may claim it is closed;
* a page that came back full is ``TASK_POPULATION_MAY_BE_TRUNCATED`` — rollups stay, the census claim
  does not;
* a team assignment cannot be presented as an owner, because the canonical service refuses team
  assignment outright (``ENTERPRISE_TASK_TEAM_ASSIGNMENT_NOT_AVAILABLE``,
  enterprise_task_application.py:106) until the organization-membership adapter exists.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable, Mapping, Sequence

from .enterprise_task import (
    EnterpriseTask,
    EnterpriseTaskPriority,
    EnterpriseTaskReference,
    EnterpriseTaskStatus,
)

TEAM_CONTRACT_VERSION = "ai-team-task-tools.v1"
BRIEF_CONTRACT_VERSION = "cubi-team-task-briefing.v1"
RULES_VERSION = "coordinate-team-tasks-rules-v1"

BRIEF_MODES = ("standup", "weekly_review")

STANDUP_WINDOW_DEFAULT_DAYS = 1
STANDUP_WINDOW_MIN_DAYS = 1
STANDUP_WINDOW_MAX_DAYS = 3
REVIEW_WINDOW_DEFAULT_DAYS = 7
REVIEW_WINDOW_MIN_DAYS = 5
REVIEW_WINDOW_MAX_DAYS = 31

DUE_SOON_HORIZON_DEFAULT_DAYS = 3
DUE_SOON_HORIZON_MAX_DAYS = 90
STALE_AFTER_DEFAULT_DAYS = 7
STALE_AFTER_MAX_DAYS = 365

MAX_DETAIL_CHARS = 400
MAX_PROPOSALS_LISTED = 50
MAX_LISTED_IDS = 40

OPEN_STATUSES = (
    EnterpriseTaskStatus.OPEN,
    EnterpriseTaskStatus.IN_PROGRESS,
    EnterpriseTaskStatus.BLOCKED,
)
OPEN_STATUS_VALUES = frozenset(status.value for status in OPEN_STATUSES)

TEAM_DERIVATION_RULES: Mapping[str, str] = {
    "TEAM-B1": "open work is a task whose stored status is open, in_progress or blocked",
    "TEAM-B2": "overdue is a non-terminal task whose stored due_at precedes the comparison instant",
    "TEAM-B3": "due soon is a non-terminal task whose due_at falls inside the declared horizon",
    "TEAM-B4": "stale is a non-terminal task untouched for at least the declared stale window",
    "TEAM-B5": "a blocked task names the stored open dependencies that hold it",
    "TEAM-B6": "a blocked task with no open stored dependency has no visible cause and says so",
    "TEAM-B7": "resolved in window is a completed task whose stored completed_at falls in the window",
    "TEAM-B8": "unowned is a non-terminal task with neither an assigned user nor an assigned team",
    "TEAM-B9": "an assigned user holding no project grant is outside the collaboration roster",
    "TEAM-B10": "a completed task still naming an open dependency is reported as an inconsistency",
    "TEAM-P1": "follow-ups are proposals: no assignment, notification or meeting action is executed",
}

FOLLOWUP_RULES: Mapping[str, str] = {
    "TEAM-P1": "propose an owner for work that has none",
    "TEAM-P2": "propose a re-date or an escalation for overdue work",
    "TEAM-P3": "propose that the blocking task's date be confirmed",
    "TEAM-P4": "propose a status request for stale work",
    "TEAM-P5": "propose that a completion with an open dependency be reviewed",
}


class TeamCoordinationError(ValueError):
    """Stable refusal code for a coordination request the register cannot answer."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail or code


@dataclass(frozen=True)
class CoordinationWindow:
    """A declared reporting window: a half-open interval [start, end) on aware datetimes."""

    kind: str
    start: datetime
    end: datetime
    source: str
    days: int

    def as_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "days": self.days,
            "source": self.source,
            "contains_start_excludes_end": True,
        }

    def covers(self, moment: datetime | None) -> bool:
        return moment is not None and self.start <= moment < self.end


@dataclass(frozen=True)
class GapRow:
    """One named reason a claim could not be made, with the task and rule that produced it."""

    code: str
    detail: str
    rule: str | None = None
    task_id: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "detail": self.detail[:MAX_DETAIL_CHARS],
            "rule": self.rule,
            "task_id": self.task_id,
        }


@dataclass(frozen=True)
class TaskAssessment:
    """A stored task plus the derived flags this register supports for it."""

    task_id: str
    revision: int
    status: str
    priority: str
    title: str
    assigned_user_id: str | None
    assigned_team_id: str | None
    project_id: str | None
    due_at: str | None
    created_at: str
    updated_at: str | None
    completed_at: str | None
    last_touched: datetime
    last_touched_source: str
    dependency_ids: tuple[str, ...]
    open_dependency_ids: tuple[str, ...]
    unresolved_dependency_ids: tuple[str, ...]
    context_dependency_ids: tuple[str, ...]
    related_refs: tuple[dict[str, object], ...]
    flags: tuple[str, ...]
    gaps: tuple[GapRow, ...]
    in_window: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "task_id": self.task_id,
            "revision": self.revision,
            "status": self.status,
            "priority": self.priority,
            "title": self.title,
            "assigned_user_id": self.assigned_user_id,
            "assigned_team_id": self.assigned_team_id,
            "project_id": self.project_id,
            "due_at": self.due_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
            "last_touched": self.last_touched.isoformat(),
            "last_touched_source": self.last_touched_source,
            "dependency_ids": list(self.dependency_ids),
            "open_dependency_ids": list(self.open_dependency_ids),
            "unresolved_dependency_ids": list(self.unresolved_dependency_ids),
            "context_dependency_ids": list(self.context_dependency_ids),
            "related_refs": [dict(ref) for ref in self.related_refs],
            "flags": list(self.flags),
            "gaps": [gap.as_dict() for gap in self.gaps],
            "in_window": self.in_window,
        }


@dataclass(frozen=True)
class FollowupProposal:
    """A proposed next step. Proposals are never executed by this capability."""

    rule: str
    intent: str
    task_id: str
    basis_flags: tuple[str, ...]
    requires: dict[str, object]

    def as_dict(self) -> dict[str, object]:
        return {
            "rule": self.rule,
            "intent": self.intent,
            "task_id": self.task_id,
            "basis_flags": list(self.basis_flags),
            "execution": "not-executed",
            "requires": dict(self.requires),
        }


@dataclass(frozen=True)
class TaskPopulation:
    """One loaded page of the register, digested, with the closure state of its dependency graph."""

    rows: tuple[TaskAssessment, ...]
    statuses: Mapping[str, int]
    priorities: Mapping[str, int]
    distinct_assignees: tuple[str, ...]
    unassigned_count: int
    population_complete: bool
    truncation: GapRow | None
    gaps: tuple[GapRow, ...]
    digest: str
    loaded_task_ids: frozenset[str] = field(default_factory=frozenset)

    def as_dict(self) -> dict[str, object]:
        return {
            "tasks_listed": len(self.rows),
            "status_counts": dict(self.statuses),
            "priority_counts": dict(self.priorities),
            "distinct_assigned_users": list(self.distinct_assignees),
            "unassigned_tasks": self.unassigned_count,
            "population_complete": self.population_complete,
            "truncation": None if self.truncation is None else self.truncation.as_dict(),
            "open_dependencies_unresolved": sum(
                1 for row in self.rows if row.unresolved_dependency_ids
            ),
            "dependencies_resolved_by_direct_read": sum(
                len(row.context_dependency_ids) for row in self.rows
            ),
            "population_digest": self.digest,
            "gaps": [gap.as_dict() for gap in self.gaps],
        }


def _aware(value: object, code: str) -> datetime:
    if not isinstance(value, datetime):
        raise TeamCoordinationError(code)
    if value.tzinfo is None or value.utcoffset() is None:
        raise TeamCoordinationError(code)
    return value


def parse_moment(raw: object, *, field_name: str) -> datetime:
    """Strict instant parsing: an unknown shape refuses rather than being guessed.

    A naive instant would make "overdue" depend on the server's zone, and calendar strings such as
    ``16/12/2026`` or ``yesterday`` are exactly what an assistant tends to offer, so they are refused with
    their own code instead of being defaulted.
    """

    if not isinstance(raw, str) or not raw.strip() or raw != raw.strip():
        raise TeamCoordinationError(
            f"TEAM_{field_name.upper()}_INVALID", f"{field_name} must be text"
        )
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise TeamCoordinationError(
            f"TEAM_{field_name.upper()}_INVALID", f"{field_name} is not an ISO-8601 instant"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TeamCoordinationError(
            f"TEAM_{field_name.upper()}_INVALID", f"{field_name} must carry a UTC offset"
        )
    return parsed.astimezone(timezone.utc)


def resolve_window(
    *,
    kind: object,
    as_of: datetime,
    window_days: object = None,
) -> CoordinationWindow:
    """Turn a mode plus an optional length into the interval the brief will report on."""

    if kind not in BRIEF_MODES:
        raise TeamCoordinationError(
            "TEAM_BRIEF_MODE_INVALID", f"mode must be one of {', '.join(BRIEF_MODES)}"
        )
    if kind == "standup":
        low, high, default = (
            STANDUP_WINDOW_MIN_DAYS,
            STANDUP_WINDOW_MAX_DAYS,
            STANDUP_WINDOW_DEFAULT_DAYS,
        )
    else:
        low, high, default = (
            REVIEW_WINDOW_MIN_DAYS,
            REVIEW_WINDOW_MAX_DAYS,
            REVIEW_WINDOW_DEFAULT_DAYS,
        )
    if window_days is None:
        days = default
        source = f"default-{days}d"
    else:
        if isinstance(window_days, bool) or not isinstance(window_days, int):
            raise TeamCoordinationError("TEAM_WINDOW_DAYS_INVALID")
        if not low <= window_days <= high:
            raise TeamCoordinationError(
                "TEAM_WINDOW_DAYS_OUT_OF_BOUNDS",
                f"{kind} windows run from {low} to {high} days, not {window_days}",
            )
        days = window_days
        source = "caller-declared"
    end = _aware(as_of, "TEAM_AS_OF_INVALID")
    start = end - timedelta(days=days)
    return CoordinationWindow(kind=kind, start=start, end=end, source=source, days=days)


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def population_digest(tasks: Iterable[EnterpriseTask]) -> str:
    """A stable digest of the loaded rows, so a read-back can actually disagree with the first read.

    Only the fields a briefing's claims depend on are digested: a row whose status, revision, assignee or
    dates moved changes the digest, and a re-read of an untouched register does not.
    """

    material = [
        {
            "task_id": task.task_id,
            "revision": task.revision,
            "status": task.status.value,
            "priority": task.priority.value,
            "assigned_user_id": task.assigned_user_id,
            "assigned_team_id": task.assigned_team_id,
            "due_at": _iso(task.due_at),
            "updated_at": _iso(task.updated_at),
            "completed_at": _iso(task.completed_at),
            "dependency_ids": sorted(task.dependency_ids),
        }
        for task in sorted(tasks, key=lambda item: item.task_id)
    ]
    return hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


def dependency_context_digest(external_statuses: Mapping[str, str] | None) -> str:
    """Digest of the out-of-page dependency reads, so a re-read can disagree about those too."""

    material = sorted((external_statuses or {}).items())
    return hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _guard_rows(records: Sequence[object]) -> tuple[EnterpriseTask, ...]:
    tasks = []
    for record in records:
        task = getattr(record, "task", record)
        if not isinstance(task, EnterpriseTask):
            raise TeamCoordinationError("TEAM_TASK_RECORD_INVALID")
        tasks.append(task)
    return tuple(tasks)


def _refs(task: EnterpriseTask) -> tuple[dict[str, object], ...]:
    out = []
    for ref in task.related_refs:
        if not isinstance(ref, EnterpriseTaskReference):
            raise TeamCoordinationError("TEAM_TASK_REFERENCE_INVALID")
        out.append(
            {
                "reference_type": ref.reference_type.value,
                "reference_id": ref.reference_id,
                "revision": ref.revision,
            }
        )
    return tuple(out)


def assess_tasks(
    records: Sequence[object],
    *,
    as_of: datetime,
    window: CoordinationWindow | None = None,
    roster_user_ids: frozenset[str] | None = None,
    external_statuses: Mapping[str, str] | None = None,
    stale_after_days: int = STALE_AFTER_DEFAULT_DAYS,
    due_soon_horizon_days: int = DUE_SOON_HORIZON_DEFAULT_DAYS,
    population_complete: bool = True,
) -> TaskPopulation:
    """Classify a loaded page against the declared rules; store nothing, decide nothing."""

    as_of = _aware(as_of, "TEAM_AS_OF_INVALID")
    if isinstance(stale_after_days, bool) or not isinstance(stale_after_days, int) or not (
        1 <= stale_after_days <= STALE_AFTER_MAX_DAYS
    ):
        raise TeamCoordinationError("TEAM_STALE_WINDOW_INVALID")
    if isinstance(due_soon_horizon_days, bool) or not isinstance(due_soon_horizon_days, int) or not (
        1 <= due_soon_horizon_days <= DUE_SOON_HORIZON_MAX_DAYS
    ):
        raise TeamCoordinationError("TEAM_DUE_SOON_HORIZON_INVALID")
    tasks = _guard_rows(records)
    context = {
        key: value for key, value in (external_statuses or {}).items()
        if isinstance(key, str) and isinstance(value, str)
    }
    by_id = {task.task_id: task for task in tasks}
    if len(by_id) != len(tasks):
        raise TeamCoordinationError("TEAM_TASK_DUPLICATE_ROW")
    loaded = frozenset(by_id)

    rows: list[TaskAssessment] = []
    gaps: list[GapRow] = []
    for task in sorted(tasks, key=lambda item: item.task_id):
        flags: list[str] = []
        row_gaps: list[GapRow] = []
        is_open = task.status in OPEN_STATUSES
        if is_open:
            flags.append("open_work")
        last_touched = task.updated_at if task.updated_at is not None else task.created_at
        last_touched_source = "updated_at" if task.updated_at is not None else "created_at_fallback"

        open_dependencies: list[str] = []
        unresolved: list[str] = []
        resolved_by_context: list[str] = []
        for dependency_id in task.dependency_ids:
            dependency = by_id.get(dependency_id)
            if dependency is None:
                outside = context.get(dependency_id)
                if outside is None:
                    unresolved.append(dependency_id)
                    continue
                resolved_by_context.append(dependency_id)
                if outside in OPEN_STATUS_VALUES:
                    open_dependencies.append(dependency_id)
                continue
            if dependency.status in OPEN_STATUSES:
                open_dependencies.append(dependency_id)
        if unresolved:
            row_gaps.append(
                GapRow(
                    code="TASK_DEPENDENCY_UNRESOLVED",
                    detail=(
                        f"dependency {', '.join(sorted(unresolved)[:MAX_LISTED_IDS])} of task "
                        f"{task.task_id} is neither in the loaded page nor a task the tenant store "
                        "answered for, so the chain cannot be reported as closed"
                    ),
                    rule="TEAM-B5",
                    task_id=task.task_id,
                )
            )

        if task.due_at is not None:
            _aware(task.due_at, "TEAM_TASK_DUE_AT_INVALID")
            if is_open and task.due_at < as_of:
                flags.append("overdue")
            elif is_open and task.due_at < as_of + timedelta(days=due_soon_horizon_days):
                flags.append("due_soon")
        elif is_open:
            row_gaps.append(
                GapRow(
                    code="TASK_DUE_DATE_UNDECLARED",
                    detail=f"task {task.task_id} declares no due date, so it cannot be overdue or due soon",
                    rule="TEAM-B2",
                    task_id=task.task_id,
                )
            )

        if is_open and as_of - last_touched >= timedelta(days=stale_after_days):
            flags.append("stale_no_activity")
        if task.status is EnterpriseTaskStatus.BLOCKED:
            if open_dependencies:
                flags.append("blocked_by_open_dependency")
            elif not unresolved:
                # Only a chain that was read end to end can be called causeless. When a dependency
                # went unanswered the candidate cause exists and TASK_DEPENDENCY_UNRESOLVED already
                # names it, so saying "no visible cause" here would over-claim the other way.
                flags.append("blocked_without_visible_cause")
                row_gaps.append(
                    GapRow(
                        code="TASK_BLOCKED_WITHOUT_VISIBLE_CAUSE",
                        detail=(
                            f"task {task.task_id} is stored blocked with no open dependency in the "
                            "register; the cause is unknown, not absent"
                        ),
                        rule="TEAM-B6",
                        task_id=task.task_id,
                    )
                )
        if task.status is EnterpriseTaskStatus.COMPLETED and open_dependencies:
            flags.append("completed_with_open_dependency")
        if is_open and task.assigned_user_id is None and task.assigned_team_id is None:
            flags.append("unowned")
        if task.assigned_team_id is not None:
            row_gaps.append(
                GapRow(
                    code="TEAM_TASK_TEAM_ASSIGNMENT_CLOSED",
                    detail=(
                        f"task {task.task_id} stores assigned_team_id "
                        f"{task.assigned_team_id}; the canonical service refuses team assignment "
                        "(ENTERPRISE_TASK_TEAM_ASSIGNMENT_NOT_AVAILABLE) until the organization-"
                        "membership adapter exists, so no team is named as the owner here"
                    ),
                    rule="TEAM-B8",
                    task_id=task.task_id,
                )
            )
        if roster_user_ids is not None and task.assigned_user_id is not None:
            if task.assigned_user_id not in roster_user_ids:
                flags.append("assignee_outside_roster")
                row_gaps.append(
                    GapRow(
                        code="TASK_ASSIGNEE_OUTSIDE_ROSTER",
                        detail=(
                            f"task {task.task_id} is assigned to {task.assigned_user_id}, which holds "
                            "no collaboration grant on this project"
                        ),
                        rule="TEAM-B9",
                        task_id=task.task_id,
                    )
                )
        if window is not None and _in_window(task, window):
            flags.append("touched_in_window")

        rows.append(
            TaskAssessment(
                task_id=task.task_id,
                revision=task.revision,
                status=task.status.value,
                priority=task.priority.value,
                title=task.title,
                assigned_user_id=task.assigned_user_id,
                assigned_team_id=task.assigned_team_id,
                project_id=task.project_id,
                due_at=_iso(task.due_at),
                created_at=_iso(task.created_at) or "",
                updated_at=_iso(task.updated_at),
                completed_at=_iso(task.completed_at),
                last_touched=last_touched,
                last_touched_source=last_touched_source,
                dependency_ids=tuple(task.dependency_ids),
                open_dependency_ids=tuple(sorted(open_dependencies)),
                unresolved_dependency_ids=tuple(sorted(unresolved)),
                context_dependency_ids=tuple(sorted(resolved_by_context)),
                related_refs=_refs(task),
                flags=tuple(flags),
                gaps=tuple(row_gaps),
                in_window=window.covers(last_touched) if window is not None else False,
            )
        )
        gaps.extend(row_gaps)

    statuses = {status.value: 0 for status in EnterpriseTaskStatus}
    for row in rows:
        statuses[row.status] = statuses.get(row.status, 0) + 1
    priorities = {priority.value: 0 for priority in EnterpriseTaskPriority}
    for row in rows:
        priorities[row.priority] = priorities.get(row.priority, 0) + 1
    assignees = sorted({row.assigned_user_id for row in rows if row.assigned_user_id})
    truncation = None
    if not population_complete:
        truncation = GapRow(
            code="TASK_POPULATION_MAY_BE_TRUNCATED",
            detail=(
                "the page came back full, so counts describe the loaded rows only and the register "
                "may hold more"
            ),
            rule="TEAM-B1",
        )
        gaps.append(truncation)
    if not rows:
        gaps.append(
            GapRow(
                code="TEAM_TASK_REGISTER_EMPTY",
                detail="no task row in this scope matched, so no briefing section can be populated",
                rule="TEAM-B1",
            )
        )
    return TaskPopulation(
        rows=tuple(rows),
        statuses=statuses,
        priorities=priorities,
        distinct_assignees=tuple(assignees),
        unassigned_count=sum(1 for row in rows if "unowned" in row.flags),
        population_complete=population_complete,
        truncation=truncation,
        gaps=tuple(gaps),
        digest=population_digest(tasks),
        loaded_task_ids=loaded,
    )


def _in_window(task: EnterpriseTask, window: CoordinationWindow) -> bool:
    touched = task.updated_at if task.updated_at is not None else task.created_at
    return window.covers(touched)


def resolved_in_window(population: TaskPopulation, window: CoordinationWindow) -> tuple[TaskAssessment, ...]:
    """The rule TEAM-B7 states: a completed task whose stored completed_at falls in the window."""

    completed = EnterpriseTaskStatus.COMPLETED.value
    return tuple(
        row
        for row in population.rows
        if row.status == completed and window.covers(_parse(row.completed_at))
    )


def _parse(value: str | None) -> datetime | None:
    """Only an aware instant can be compared against a window; a naive one is treated as unknown."""

    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None and parsed.utcoffset() is not None else None


def build_brief(
    population: TaskPopulation,
    *,
    window: CoordinationWindow,
    as_of: datetime,
    roster_state: str,
) -> dict[str, object]:
    """Assemble the sections one briefing mode asked for, citing the rule behind each."""

    as_of = _aware(as_of, "TEAM_AS_OF_INVALID")
    if not population.rows:
        raise TeamCoordinationError(
            "TEAM_BRIEF_NOTHING_TO_REPORT",
            "the register holds no task in this scope, so no standup or review summary can be prepared",
        )
    completed = resolved_in_window(population, window)
    open_value = EnterpriseTaskStatus.OPEN.value
    in_progress_value = EnterpriseTaskStatus.IN_PROGRESS.value
    blocked_value = EnterpriseTaskStatus.BLOCKED.value
    sections: dict[str, object] = {
        "resolved": [row.task_id for row in completed],
        "in_progress": [row.task_id for row in population.rows if row.status == in_progress_value],
        "blocked": [row.task_id for row in population.rows if row.status == blocked_value],
        "upcoming": [row.task_id for row in population.rows if "due_soon" in row.flags],
        "overdue": [row.task_id for row in population.rows if "overdue" in row.flags],
        "stale": [row.task_id for row in population.rows if "stale_no_activity" in row.flags],
        "unowned": [row.task_id for row in population.rows if "unowned" in row.flags],
    }
    if window.kind == "standup":
        sections["today_candidates"] = [
            row.task_id
            for row in population.rows
            if row.status in {open_value, in_progress_value} and "overdue" not in row.flags
        ]
    else:
        sections["carried_forward"] = [
            row.task_id for row in population.rows if row.status == open_value and not row.in_window
        ]

    by_assignee: dict[str, list[str]] = {}
    for row in population.rows:
        if row.assigned_user_id is None or row.status not in OPEN_STATUS_VALUES:
            continue
        by_assignee.setdefault(row.assigned_user_id, []).append(row.task_id)

    proposals_all = _raw_proposals(population)
    proposals = proposals_all[:MAX_PROPOSALS_LISTED]
    return {
        "contract_version": BRIEF_CONTRACT_VERSION,
        "rules_version": RULES_VERSION,
        "mode": window.kind,
        "window": window.as_dict(),
        "as_of": as_of.isoformat(),
        "sections": sections,
        "rollups": {
            "status_counts": dict(population.statuses),
            "priority_counts": dict(population.priorities),
            "per_assignee_open_counts": {
                user: len(task_ids) for user, task_ids in sorted(by_assignee.items())
            },
            "distinct_assigned_users": len(population.distinct_assignees),
            "unowned_open_tasks": population.unassigned_count,
            "reliable_census": population.population_complete,
        },
        "roster_state": roster_state,
        "follow_up_proposals": [proposal.as_dict() for proposal in proposals],
        "follow_ups_listed": len(proposals),
        "follow_ups_truncated": len(proposals_all) > MAX_PROPOSALS_LISTED,
        "derived_gaps": [gap.as_dict() for gap in population.gaps],
        "population_digest": population.digest,
        "writes": "none",
    }


def _raw_proposals(population: TaskPopulation) -> tuple[FollowupProposal, ...]:
    out: list[FollowupProposal] = []
    for row in population.rows:
        if "unowned" in row.flags:
            out.append(
                FollowupProposal(
                    rule="TEAM-P1",
                    intent=FOLLOWUP_RULES["TEAM-P1"],
                    task_id=row.task_id,
                    basis_flags=tuple(["unowned"]),
                    requires={
                        "permission": "project.write",
                        "canonical_gate": "proposal/approval runtime (absent for this read-only slice)",
                        "assignment_note": (
                            "the canonical service refuses team assignment until the organization-"
                            "membership adapter exists"
                        ),
                    },
                )
            )
        if "overdue" in row.flags:
            out.append(
                FollowupProposal(
                    rule="TEAM-P2",
                    intent=FOLLOWUP_RULES["TEAM-P2"],
                    task_id=row.task_id,
                    basis_flags=tuple(["overdue"]),
                    requires={"permission": "project.write"},
                )
            )
        if "blocked_by_open_dependency" in row.flags:
            out.append(
                FollowupProposal(
                    rule="TEAM-P3",
                    intent=FOLLOWUP_RULES["TEAM-P3"],
                    task_id=row.task_id,
                    basis_flags=tuple(["blocked_by_open_dependency"]),
                    requires={"permission": "project.read"},
                )
            )
        if "stale_no_activity" in row.flags:
            out.append(
                FollowupProposal(
                    rule="TEAM-P4",
                    intent=FOLLOWUP_RULES["TEAM-P4"],
                    task_id=row.task_id,
                    basis_flags=tuple(["stale_no_activity"]),
                    requires={"permission": "project.read"},
                )
            )
        if "completed_with_open_dependency" in row.flags:
            out.append(
                FollowupProposal(
                    rule="TEAM-P5",
                    intent=FOLLOWUP_RULES["TEAM-P5"],
                    task_id=row.task_id,
                    basis_flags=tuple(["completed_with_open_dependency"]),
                    requires={"permission": "project.read"},
                )
            )
    return tuple(out)


__all__ = [
    "BRIEF_CONTRACT_VERSION",
    "BRIEF_MODES",
    "FOLLOWUP_RULES",
    "RULES_VERSION",
    "TEAM_CONTRACT_VERSION",
    "TEAM_DERIVATION_RULES",
    "CoordinationWindow",
    "FollowupProposal",
    "GapRow",
    "TaskAssessment",
    "TaskPopulation",
    "TeamCoordinationError",
    "assess_tasks",
    "build_brief",
    "dependency_context_digest",
    "parse_moment",
    "population_digest",
    "resolved_in_window",
    "resolve_window",
]
