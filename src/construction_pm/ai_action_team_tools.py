"""Team task coordination as assistant capabilities, over the canonical Enterprise task register.

The Roadmap's `coordinate_team_tasks` row (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:46)
asks for prepared standup / weekly-review / issue-resolution summaries with proposed follow-ups, and its
acceptance boundary holds the write side back: "task assignment, notifications or external meeting
actions require their own permission and approval contracts". This module is the read-only first slice:
it runs :mod:`construction_pm.team_coordination` over the same repository the Enterprise Task boundary
serves and publishes that every proposal was not executed.

``team.task_read``
    The register as stored for this project: status, priority, owner, dates, dependencies and related
    references per task, plus the named reasons a claim could not be made (a dependency no read
    answered for, a blocked task with no visible cause, a page that came back full).

``team.briefing_prepare``
    The prepared brief for one mode -- ``standup`` or ``weekly_review`` -- over a declared window:
    resolved / in-progress / blocked / upcoming / overdue / stale / unowned sections, per-assignee and
    per-priority rollups, and follow-up proposals that each cite the rule they came from and the
    permission and approval contract they would need before anything ran.

``team.collaboration_roster``
    Who holds a project grant, from the single writer of that register, and which assigned tasks name an
    account that holds none.

All three are ``action="read"`` on ``project.read``, which is also the permission the canonical task
service applies to a project read (``enterprise_task_application.py:66``), so the Gateway grant and the
service decision cannot drift. Three boundaries are enforced in code rather than described:

* the payload is a closed allow-list, and a field that names a write verb -- ``assign_to``, ``notify``,
  ``schedule_meeting`` -- is refused as ``TEAM_TASK_WRITE_FIELD_UNSUPPORTED`` before anything is read;
* a stored team assignment is reported, never presented as an owner, because the canonical service
  refuses team assignment (``ENTERPRISE_TASK_TEAM_ASSIGNMENT_NOT_AVAILABLE``,
  enterprise_task_application.py:106) until the organization-membership adapter exists;
* the reference vocabulary has no issue member (``EnterpriseTaskReferenceType`` is engineering_activity
  / wbs / document / risk), so an "issue resolution" line is answered from each task's stored
  ``completed_at``, and the missing link is named rather than invented.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
    ProjectAccessResolver,
)
from .enterprise_task import (
    EnterpriseTask,
    EnterpriseTaskReferenceType,
    EnterpriseTaskStatus,
)
from .enterprise_task_repository import EnterpriseTaskNotFound
from .team_coordination import (
    BRIEF_MODES,
    DUE_SOON_HORIZON_DEFAULT_DAYS,
    DUE_SOON_HORIZON_MAX_DAYS,
    RULES_VERSION,
    STALE_AFTER_DEFAULT_DAYS,
    STALE_AFTER_MAX_DAYS,
    TEAM_CONTRACT_VERSION,
    TEAM_DERIVATION_RULES,
    TeamCoordinationError,
    assess_tasks,
    build_brief,
    dependency_context_digest,
    parse_moment,
    population_digest,
    resolve_window,
)

TEAM_TOOL_NAMES = (
    "team.task_read",
    "team.briefing_prepare",
    "team.collaboration_roster",
)

MAX_TASKS_LISTED = 200
MAX_ROSTER_LISTED = 200
MAX_STATUS_FILTER = 5
MAX_DEPENDENCY_LOOKUPS = 40
MAX_ID_CHARS = 200

_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
_STATUS_VALUES = tuple(status.value for status in EnterpriseTaskStatus)
_REFERENCE_VALUES = tuple(reference.value for reference in EnterpriseTaskReferenceType)

# A write verb in a read payload is refused by name, not dropped: the answer says which field and why.
_WRITE_WORDS = (
    "assign",
    "notify",
    "notification",
    "message",
    "send",
    "create",
    "update",
    "delete",
    "complete",
    "reopen",
    "close",
    "schedule",
    "meeting",
    "invite",
    "escalate",
    "remind",
)
_WRITE_SUFFIXES = ("_to", "_by")

_ISSUE_REFERENCE_STATE = {
    "state": "no-issue-reference-type",
    "detail": (
        "EnterpriseTaskReferenceType carries "
        + ", ".join(_REFERENCE_VALUES)
        + " only, so an issue-resolution line is answered from each task's stored completed_at inside "
        "the window; a task linked to a tracked issue cannot be cited until that reference type exists"
    ),
    "published_reference_types": list(_REFERENCE_VALUES),
}

# The store answers with a plain tuple and no cursor token, so the only truncation signal available is
# asking for one row more than the caller wanted.
_PAGE_PROBE_EXTRA = 1


@dataclass(frozen=True)
class TeamToolDependencies:
    """The task register, the collaboration grant store and the one authorization policy.

    ``tasks`` is the deployment's Enterprise task repository -- the same object the Enterprise Task
    boundary writes through, whether :class:`PostgresEnterpriseTaskRepository` or the preview's SQLite
    adapter -- and only its ``list_for_tenant`` and ``get`` reads are used here. Neither constructor
    runs a statement, so this composes on the deployed request-scoped connection without the CB-15
    failure shape the SQLite-only stores have.
    """

    tasks: object
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _now(dependencies: TeamToolDependencies) -> datetime:
    value = dependencies.clock() if dependencies.clock is not None else datetime.now(timezone.utc)
    if not isinstance(value, datetime):
        raise AIActionRuntimeError("TEAM_CLOCK_INVALID")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _auth_context(
    context: AIActionRuntimeContext, dependencies: TeamToolDependencies
) -> AuthorizationContext:
    context.validate()
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    resolver = dependencies.project_access
    if resolver is not None:
        auth = auth.with_grant(
            resolver.grant_for(context.tenant_id, context.project_id, context.subject_id)
        )
    return auth


def _checked_scope(
    context: AIActionRuntimeContext, dependencies: TeamToolDependencies
) -> AuthorizationContext:
    """Server-side identity and grant; the payload never carries a scope.

    The task register is tenant- and project-scoped but not project-revision scoped, so the caller's
    revision is reported in provenance and used as a filter nowhere. Saying so is the point: an answer
    that silently claimed revision isolation would be inventing a property the store does not have.
    """

    if not context.tenant_id.strip() or not context.project_id.strip() or not context.subject_id.strip():
        raise AIActionRuntimeError("TEAM_PROJECT_SCOPE_REQUIRED")
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("TEAM_NOT_AUTHORIZED")
    return auth


def _checked_execution(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("TEAM_TOOL_SCOPE_MISMATCH")


def _is_write_field(name: str) -> bool:
    lowered = name.lower()
    if lowered.endswith("_at"):
        # A time expression ("updated_at") is an unsupported filter, not a write verb.
        return False
    return any(word in lowered for word in _WRITE_WORDS) or lowered.endswith(_WRITE_SUFFIXES)


def _refuse_unknown_fields(
    payload: object, allowed: Sequence[str], code: str
) -> Mapping[str, object]:
    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError(code)
    extra = sorted(set(payload) - set(allowed))
    if not extra:
        return payload
    write_shaped = [name for name in extra if _is_write_field(name)]
    if write_shaped:
        # Naming the field is the refusal: it is not silently dropped and it never reaches the store.
        raise AIActionRuntimeError(
            "TEAM_TASK_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError(f"{code}:" + ",".join(extra))


def _limit(value: object, default: int, cap: int, code: str) -> int:
    if value is None:
        return default
    if isinstance(value, str):
        value = int(value) if value.strip().lstrip("-").isdigit() else -1
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= cap:
        raise AIActionRuntimeError(code)
    return value


def _text_id(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    text = value.strip()
    if len(text) > MAX_ID_CHARS or any(char not in _ID_CHARS for char in text):
        raise AIActionRuntimeError(code)
    return text


def _status_filter(value: object) -> frozenset[str] | None:
    if value is None:
        return None
    raw = value.split(",") if isinstance(value, str) else value
    if not isinstance(raw, (list, tuple)) or not raw or len(raw) > MAX_STATUS_FILTER:
        raise AIActionRuntimeError("TEAM_STATUS_FILTER_INVALID")
    wanted = {_text_id(item, "TEAM_STATUS_FILTER_INVALID") for item in raw}
    unknown = sorted(wanted - set(_STATUS_VALUES))
    if unknown:
        raise AIActionRuntimeError("TEAM_STATUS_FILTER_INVALID:" + ",".join(unknown))
    return frozenset(wanted)


def _as_of(value: object, dependencies: TeamToolDependencies) -> datetime:
    if value is None:
        return _now(dependencies)
    try:
        return parse_moment(value, field_name="as_of")
    except TeamCoordinationError as exc:
        raise AIActionRuntimeError(exc.code) from exc


def _window_days(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise AIActionRuntimeError("TEAM_WINDOW_DAYS_INVALID")
    return value


def _positive_days(value: object, code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise AIActionRuntimeError(code)
    return value


def _read_page(
    dependencies: TeamToolDependencies,
    context: AIActionRuntimeContext,
    limit: int,
) -> tuple[list[EnterpriseTask], bool]:
    """One project's tasks, newest-activity first, with the store's own truncation signal."""

    try:
        stored = dependencies.tasks.list_for_tenant(  # type: ignore[attr-defined]
            context.tenant_id,
            limit=limit + _PAGE_PROBE_EXTRA,
            project_id=context.project_id,
        )
    except (EnterpriseTaskNotFound, KeyError) as exc:
        code = getattr(exc, "code", None) or str(exc)
        raise AIActionRuntimeError(f"TEAM_TASK_REGISTER_UNAVAILABLE:{code}") from exc
    except Exception as exc:  # noqa: BLE001 - bounded register boundary
        # A store that cannot answer is a refusal. An empty list here would read as "the team has no
        # open work", which is the opposite of the truth when the table is simply not there.
        raise AIActionRuntimeError("TEAM_TASK_REGISTER_UNAVAILABLE") from exc
    rows: list[EnterpriseTask] = []
    for record in stored:
        task = getattr(record, "task", record)
        if not isinstance(task, EnterpriseTask):
            raise AIActionRuntimeError("TEAM_TASK_RECORD_INVALID")
        rows.append(task)
    truncated = len(rows) > limit
    return (rows[:limit], truncated)


def _dependency_context(
    dependencies: TeamToolDependencies,
    context: AIActionRuntimeContext,
    tasks: Sequence[EnterpriseTask],
) -> tuple[dict[str, str], dict[str, Any]]:
    """Resolve blockers that fell outside the page by asking the register directly.

    Without this, a task blocked on work that finished last week reads as blocked forever, because the
    finished task is simply not on the loaded page. Each lookup is bounded, tenant-scoped and read
    through the same repository; anything the store does not answer for stays unresolved.
    """

    loaded = {task.task_id for task in tasks}
    wanted: list[str] = []
    for task in tasks:
        for dependency_id in task.dependency_ids:
            if dependency_id not in loaded and dependency_id not in wanted:
                wanted.append(dependency_id)
    wanted.sort()
    statuses: dict[str, str] = {}
    missing: list[str] = []
    other_project: list[str] = []
    for dependency_id in wanted[:MAX_DEPENDENCY_LOOKUPS]:
        try:
            record = dependencies.tasks.get(context.tenant_id, dependency_id)  # type: ignore[attr-defined]
        except EnterpriseTaskNotFound:
            missing.append(dependency_id)
            continue
        except Exception as exc:  # noqa: BLE001 - bounded register boundary
            raise AIActionRuntimeError("TEAM_TASK_REGISTER_UNAVAILABLE") from exc
        task = getattr(record, "task", record)
        if not isinstance(task, EnterpriseTask):
            missing.append(dependency_id)
            continue
        if task.project_id is not None and task.project_id != context.project_id:
            # The row exists outside the caller's project, so this answer may not quote its status; the
            # dependency stays unresolved rather than being half-answered.
            other_project.append(dependency_id)
            continue
        statuses[task.task_id] = task.status.value
    return statuses, {
        "dependencies_outside_page": len(wanted),
        "dependencies_read": min(len(wanted), MAX_DEPENDENCY_LOOKUPS),
        "dependency_read_cap": MAX_DEPENDENCY_LOOKUPS,
        "dependency_read_cap_reached": len(wanted) > MAX_DEPENDENCY_LOOKUPS,
        "dependencies_resolved_by_read": len(statuses),
        "dependencies_not_found": sorted(missing),
        "dependencies_outside_project": sorted(other_project),
    }


def _roster(
    dependencies: TeamToolDependencies, context: AIActionRuntimeContext, limit: int
) -> tuple[frozenset[str] | None, str, list[dict[str, Any]], dict[str, Any]]:
    """The project's own collaboration grants, read from the single writer of that register."""

    service = dependencies.project_access
    if service is None or not hasattr(service, "list_members"):
        return None, "roster-not-composed", [], {"roster_members": 0}
    try:
        grants = tuple(service.list_members(context.tenant_id, context.project_id))
    except Exception as exc:  # noqa: BLE001 - bounded grant-store boundary
        return None, "roster-read-failed", [], {"roster_error": type(exc).__name__}
    rows = [
        {
            "user_id": grant.user_id,
            "access_level": grant.level or "unclassified",
            "is_owner": bool(grant.is_owner),
            "legacy_unclassified": bool(getattr(grant, "legacy_unclassified", False)),
            "wbs_scope_limited": bool(getattr(grant, "wbs_scope_limited", False)),
        }
        for grant in sorted(grants, key=lambda item: (item.user_id, item.level or ""))
    ]
    return (
        frozenset(row["user_id"] for row in rows),
        "roster-read",
        rows[:limit],
        {
            "roster_members": len(rows),
            "roster_listed": min(len(rows), limit),
            "roster_truncated": len(rows) > limit,
        },
    )


_ROW_FLAG_RULES = {
    "open_work": "TEAM-B1",
    "overdue": "TEAM-B2",
    "due_soon": "TEAM-B3",
    "stale_no_activity": "TEAM-B4",
    "blocked_by_open_dependency": "TEAM-B5",
    "blocked_without_visible_cause": "TEAM-B6",
    "unowned": "TEAM-B8",
    "assignee_outside_roster": "TEAM-B9",
    "completed_with_open_dependency": "TEAM-B10",
}


def _task_projection(row: Any) -> dict[str, Any]:
    cited = [_ROW_FLAG_RULES[flag] for flag in row.flags if flag in _ROW_FLAG_RULES]
    cited.extend(gap.rule for gap in row.gaps if gap.rule)
    answer = row.as_dict()
    answer["rule_citations"] = list(dict.fromkeys(cited))
    return answer


def _scope_projection(
    statuses: frozenset[str] | None, assigned_user_id: str | None, limit: int
) -> dict[str, Any]:
    return {
        "status_filter": sorted(statuses) if statuses else None,
        "assigned_user_id": assigned_user_id,
        "limit": limit,
    }


def _load_population(
    dependencies: TeamToolDependencies,
    context: AIActionRuntimeContext,
    **kwargs: Any,
) -> dict[str, Any]:
    """The engine's own refusals surface as tool refusals, never as an unhandled exception."""

    try:
        return _assess_population(dependencies, context, **kwargs)
    except TeamCoordinationError as exc:
        raise AIActionRuntimeError(exc.code) from exc


def _assess_population(
    dependencies: TeamToolDependencies,
    context: AIActionRuntimeContext,
    *,
    task_limit: int,
    roster_limit: int,
    statuses: frozenset[str] | None,
    assigned_user_id: str | None,
    as_of: datetime,
    stale_after_days: int,
    due_soon_horizon_days: int,
    mode: str | None,
    window_days: int | None,
) -> dict[str, Any]:
    """Read the register once, resolve its blockers, then read it again to prove the first read."""

    tasks, truncated = _read_page(dependencies, context, task_limit)
    scoped = _filtered(tasks, statuses, assigned_user_id)
    external, dependency_state = _dependency_context(dependencies, context, list(scoped))
    roster_ids, roster_state, roster_rows, roster_state_extra = _roster(
        dependencies, context, roster_limit
    )
    window = None if mode is None else resolve_window(
        kind=mode, as_of=as_of, window_days=window_days
    )
    population = assess_tasks(
        scoped,
        as_of=as_of,
        window=window,
        roster_user_ids=roster_ids,
        external_statuses=external,
        stale_after_days=stale_after_days,
        due_soon_horizon_days=due_soon_horizon_days,
        population_complete=not truncated,
    )
    again, reread_truncated = _read_page(dependencies, context, task_limit)
    again_scoped = _filtered(again, statuses, assigned_user_id)
    again_external, _ = _dependency_context(dependencies, context, list(again_scoped))
    return {
        "population": population,
        "window": window,
        "roster_rows": roster_rows,
        "roster_ids": roster_ids,
        "roster_state": roster_state,
        "roster_state_extra": roster_state_extra,
        "dependency_state": {**dependency_state, **roster_state_extra},
        "external_digest": dependency_context_digest(external),
        "reread_digest": population_digest(again_scoped),
        "reread_external_digest": dependency_context_digest(again_external),
        "rows_before_filter": len(tasks),
        "store_page_truncated": truncated,
        "reread_page_truncated": reread_truncated,
    }


def _filtered(
    tasks: Sequence[EnterpriseTask],
    statuses: frozenset[str] | None,
    assigned_user_id: str | None,
) -> tuple[EnterpriseTask, ...]:
    return tuple(
        task
        for task in tasks
        if (statuses is None or task.status.value in statuses)
        and (assigned_user_id is None or task.assigned_user_id == assigned_user_id)
    )


def _provenance(
    context: AIActionRuntimeContext,
    auth: AuthorizationContext,
    idempotency_key: str,
    dependencies: TeamToolDependencies,
    loaded: Mapping[str, Any],
    *,
    service: str,
) -> dict[str, Any]:
    population = loaded["population"]
    return {
        "service": service,
        "tools_contract": TEAM_CONTRACT_VERSION,
        "rules_version": RULES_VERSION,
        "tenant_id": auth.tenant_id,
        "project_id": auth.project_id,
        # Reported, never applied: the task register has no project_revision column.
        "caller_project_revision_id": context.project_revision_id,
        "task_register_is_revision_scoped": False,
        "actor_id": auth.user_id,
        "idempotency_key": idempotency_key,
        "read_at": _now(dependencies).isoformat(),
        "population_digest": population.digest,
        "re_read_population_digest": loaded["reread_digest"],
        "sources_unchanged_during_read": population.digest == loaded["reread_digest"],
        "dependency_context_digest": loaded["external_digest"],
        "re_read_dependency_context_digest": loaded["reread_external_digest"],
        "dependency_context_unchanged": (
            loaded["external_digest"] == loaded["reread_external_digest"]
        ),
        "dependency_reads": dict(loaded["dependency_state"]),
        "roster_state": loaded["roster_state"],
    }


def build_task_read_tool(
    *,
    dependencies: TeamToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read what the task register actually holds for this project."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(
            payload, ("status", "assigned_user_id", "limit", "as_of"), "TEAM_TASK_READ_PAYLOAD_INVALID"
        )
        assignee = payload.get("assigned_user_id")
        return {
            "status": _status_filter(payload.get("status")),
            "assigned_user_id": (
                None if assignee is None else _text_id(assignee, "TEAM_ASSIGNEE_FILTER_INVALID")
            ),
            "limit": _limit(
                payload.get("limit"), MAX_TASKS_LISTED, MAX_TASKS_LISTED, "TEAM_LIMIT_INVALID"
            ),
            "as_of": payload.get("as_of"),
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        _checked_scope(context, dependencies)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        auth = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        as_of = _as_of(payload.get("as_of"), dependencies)
        loaded = _load_population(
            dependencies,
            context,
            task_limit=int(payload["limit"]),
            roster_limit=MAX_ROSTER_LISTED,
            statuses=payload["status"],
            assigned_user_id=payload["assigned_user_id"],
            as_of=as_of,
            stale_after_days=STALE_AFTER_DEFAULT_DAYS,
            due_soon_horizon_days=DUE_SOON_HORIZON_DEFAULT_DAYS,
            mode=None,
            window_days=None,
        )
        population = loaded["population"]
        return {
            "contract_version": TEAM_CONTRACT_VERSION,
            "rules_version": RULES_VERSION,
            "as_of": as_of.isoformat(),
            "scope": _scope_projection(
                payload["status"], payload["assigned_user_id"], int(payload["limit"])
            ),
            "rows_before_filter": loaded["rows_before_filter"],
            "tasks": [_task_projection(row) for row in population.rows],
            "summary": population.as_dict(),
            "derivation_rules": dict(TEAM_DERIVATION_RULES),
            "roster": {
                "state": loaded["roster_state"],
                "members": loaded["roster_rows"],
                **loaded["roster_state_extra"],
            },
            "issue_reference_state": _ISSUE_REFERENCE_STATE,
            "writes": "none",
            "provenance": _provenance(
                context, auth, idempotency_key, dependencies, loaded,
                service="enterprise-task-read",
            ),
        }

    return AIActionToolDefinition(
        tool_name="team.task_read",
        action="read",
        resource_domain="team",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project's task register as stored: each task's status, priority, owner, due "
            "date, dependencies and related references, plus the derived flags the register supports "
            "and the named reason a claim was withheld -- a dependency no read answered for, a blocked "
            "task with no open dependency, a page that came back full. Assigns nothing, notifies "
            "nobody; writes nothing."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "status": {
                    "type": "array", "minItems": 1, "maxItems": MAX_STATUS_FILTER,
                    "items": {"type": "string", "enum": list(_STATUS_VALUES)},
                },
                "assigned_user_id": {"type": "string", "minLength": 1, "maxLength": MAX_ID_CHARS},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_TASKS_LISTED},
                "as_of": {"type": "string", "minLength": 10, "maxLength": 40},
            },
        },
    )


def build_briefing_prepare_tool(
    *,
    dependencies: TeamToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Prepare a standup or weekly-review brief whose follow-ups are proposals only."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(
            payload,
            (
                "mode",
                "window_days",
                "as_of",
                "stale_after_days",
                "due_soon_horizon_days",
                "status",
                "assigned_user_id",
                "limit",
            ),
            "TEAM_BRIEF_PAYLOAD_INVALID",
        )
        mode = payload.get("mode")
        if not isinstance(mode, str) or mode.strip() not in BRIEF_MODES:
            raise AIActionRuntimeError("TEAM_BRIEF_MODE_INVALID:" + "|".join(BRIEF_MODES))
        assignee = payload.get("assigned_user_id")
        return {
            "mode": mode.strip(),
            "window_days": _window_days(payload.get("window_days")),
            "as_of": payload.get("as_of"),
            "stale_after_days": _positive_days(
                STALE_AFTER_DEFAULT_DAYS if payload.get("stale_after_days") is None
                else payload["stale_after_days"],
                "TEAM_STALE_WINDOW_INVALID",
            ),
            "due_soon_horizon_days": _positive_days(
                DUE_SOON_HORIZON_DEFAULT_DAYS if payload.get("due_soon_horizon_days") is None
                else payload["due_soon_horizon_days"],
                "TEAM_DUE_SOON_HORIZON_INVALID",
            ),
            "status": _status_filter(payload.get("status")),
            "assigned_user_id": (
                None if assignee is None else _text_id(assignee, "TEAM_ASSIGNEE_FILTER_INVALID")
            ),
            "limit": _limit(
                payload.get("limit"), MAX_TASKS_LISTED, MAX_TASKS_LISTED, "TEAM_LIMIT_INVALID"
            ),
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        _checked_scope(context, dependencies)
        # An empty scope is knowable before anything is reserved. The page read here is the page the
        # executor reads, so the refusal cannot contradict the answer it would have produced. Left to
        # ``execute``, the durable reservation already exists and the runtime can only report
        # AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN, which claims the write outcome is unknown for a tool
        # that writes nothing.
        tasks, _ = _read_page(dependencies, context, int(payload["limit"]))
        if not _filtered(tasks, payload["status"], payload["assigned_user_id"]):
            raise AIActionRuntimeError("TEAM_BRIEF_NOTHING_TO_REPORT")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        auth = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        as_of = _as_of(payload.get("as_of"), dependencies)
        stale_after_days = int(payload["stale_after_days"])
        if not 1 <= stale_after_days <= STALE_AFTER_MAX_DAYS:
            raise AIActionRuntimeError("TEAM_STALE_WINDOW_INVALID")
        due_soon_horizon_days = int(payload["due_soon_horizon_days"])
        if not 1 <= due_soon_horizon_days <= DUE_SOON_HORIZON_MAX_DAYS:
            raise AIActionRuntimeError("TEAM_DUE_SOON_HORIZON_INVALID")
        loaded = _load_population(
            dependencies,
            context,
            task_limit=int(payload["limit"]),
            roster_limit=MAX_ROSTER_LISTED,
            statuses=payload["status"],
            assigned_user_id=payload["assigned_user_id"],
            as_of=as_of,
            stale_after_days=stale_after_days,
            due_soon_horizon_days=due_soon_horizon_days,
            mode=str(payload["mode"]),
            window_days=payload["window_days"],
        )
        try:
            brief = dict(
                build_brief(
                    loaded["population"],
                    window=loaded["window"],
                    as_of=as_of,
                    roster_state=loaded["roster_state"],
                )
            )
        except TeamCoordinationError as exc:
            raise AIActionRuntimeError(exc.code) from exc
        brief["scope"] = _scope_projection(
            payload["status"], payload["assigned_user_id"], int(payload["limit"])
        )
        brief["rows_before_filter"] = loaded["rows_before_filter"]
        brief["derivation_rules"] = dict(TEAM_DERIVATION_RULES)
        brief["issue_reference_state"] = _ISSUE_REFERENCE_STATE
        brief["read_back"] = {
            "re_read_population_digest": loaded["reread_digest"],
            "population_digest_matches": (
                loaded["reread_digest"] == loaded["population"].digest
            ),
            "re_read_dependency_context_digest": loaded["reread_external_digest"],
            "dependency_context_matches": (
                loaded["external_digest"] == loaded["reread_external_digest"]
            ),
        }
        brief["provenance"] = _provenance(
            context, auth, idempotency_key, dependencies, loaded,
            service="team-coordination-brief",
        )
        return brief

    return AIActionToolDefinition(
        tool_name="team.briefing_prepare",
        action="read",
        resource_domain="team",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a standup or weekly-review brief from the task register over a declared window: "
            "what was resolved, what is in progress, blocked, upcoming, overdue, stale or unowned, "
            "with per-assignee and per-priority rollups and the follow-ups the register supports. "
            "Every follow-up is a proposal marked not-executed and names the permission and approval "
            "contract it needs; nothing is assigned, notified or scheduled. Writes nothing."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": list(BRIEF_MODES)},
                "window_days": {"type": "integer", "minimum": 1, "maximum": 31},
                "as_of": {"type": "string", "minLength": 10, "maxLength": 40},
                "stale_after_days": {
                    "type": "integer", "minimum": 1, "maximum": STALE_AFTER_MAX_DAYS
                },
                "due_soon_horizon_days": {
                    "type": "integer", "minimum": 1, "maximum": DUE_SOON_HORIZON_MAX_DAYS
                },
                "status": {
                    "type": "array", "minItems": 1, "maxItems": MAX_STATUS_FILTER,
                    "items": {"type": "string", "enum": list(_STATUS_VALUES)},
                },
                "assigned_user_id": {"type": "string", "minLength": 1, "maxLength": MAX_ID_CHARS},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_TASKS_LISTED},
            },
        },
    )


def build_collaboration_roster_tool(
    *,
    dependencies: TeamToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read who holds a grant, and which assigned tasks name an account that holds none."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(payload, ("limit",), "TEAM_ROSTER_PAYLOAD_INVALID")
        return {
            "limit": _limit(
                payload.get("limit"), MAX_ROSTER_LISTED, MAX_ROSTER_LISTED, "TEAM_LIMIT_INVALID"
            )
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        _checked_scope(context, dependencies)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        auth = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        roster_limit = int(payload["limit"])
        loaded = _load_population(
            dependencies,
            context,
            task_limit=MAX_TASKS_LISTED,
            roster_limit=roster_limit,
            statuses=None,
            assigned_user_id=None,
            as_of=_now(dependencies),
            stale_after_days=STALE_AFTER_DEFAULT_DAYS,
            due_soon_horizon_days=DUE_SOON_HORIZON_DEFAULT_DAYS,
            mode=None,
            window_days=None,
        )
        population = loaded["population"]
        return {
            "contract_version": TEAM_CONTRACT_VERSION,
            "rules_version": RULES_VERSION,
            "roster_state": loaded["roster_state"],
            "members": loaded["roster_rows"],
            **loaded["roster_state_extra"],
            "assignees_outside_roster": [
                {"task_id": row.task_id, "assigned_user_id": row.assigned_user_id}
                for row in population.rows
                if "assignee_outside_roster" in row.flags
            ],
            "tasks_assigned_to_a_team": [
                {"task_id": row.task_id, "assigned_team_id": row.assigned_team_id}
                for row in population.rows
                if row.assigned_team_id is not None
            ],
            "team_assignment_state": (
                "the canonical service refuses team assignment until the organization-membership "
                "adapter exists (ENTERPRISE_TASK_TEAM_ASSIGNMENT_NOT_AVAILABLE, "
                "enterprise_task_application.py:106), so a stored team is reported, never named as "
                "an owner"
            ),
            "tasks_considered": len(population.rows),
            "read_back": {
                "re_read_population_digest": loaded["reread_digest"],
                "population_digest_matches": loaded["reread_digest"] == population.digest,
            },
            "writes": "none",
            "provenance": _provenance(
                context, auth, idempotency_key, dependencies, loaded,
                service="project-collaboration-roster",
            ),
        }

    return AIActionToolDefinition(
        tool_name="team.collaboration_roster",
        action="read",
        resource_domain="team",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project's collaboration roster from the single grant store: which accounts hold "
            "a grant, at what access level, who owns the project, and which assigned tasks name an "
            "account with no grant. Tasks that store a team are reported as closed assignments rather "
            "than owners. Writes nothing."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ROSTER_LISTED},
            },
        },
    )


def build_team_dependencies(
    *,
    tasks: object,
    authorization_policy: AuthorizationPolicy,
    project_access: ProjectAccessResolver | None = None,
    clock: Callable[[], datetime] | None = None,
) -> TeamToolDependencies:
    """Compose the coordination surface over the deployment's own task and grant registers.

    No statement runs here: the Enterprise task repositories take a connection and their schema is
    applied by the migration registry, and the grant store is the one the Gateway already reads, so
    this builder cannot create a schema the deployment does not have.
    """

    return TeamToolDependencies(
        tasks=tasks,
        authorization_policy=authorization_policy,
        project_access=project_access,
        clock=clock,
    )


def build_team_tools(
    *,
    dependencies: TeamToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the three coordination tools over one task register."""

    if dependencies.tasks is None or dependencies.authorization_policy is None:
        raise AIActionRuntimeError("TEAM_TOOL_DEPENDENCIES_INCOMPLETE")
    return tuple(
        builder(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for builder in (
            build_task_read_tool,
            build_briefing_prepare_tool,
            build_collaboration_roster_tool,
        )
    )


__all__ = [
    "TEAM_TOOL_NAMES",
    "TeamToolDependencies",
    "build_briefing_prepare_tool",
    "build_collaboration_roster_tool",
    "build_task_read_tool",
    "build_team_dependencies",
    "build_team_tools",
]
