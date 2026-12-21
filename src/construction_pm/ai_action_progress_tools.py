"""Where progress stands and what the tracking view says, over the canonical read services.

The 2026-12-19 remaining-work report and the roadmap's open-families list
(``AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:853``) name ``progress.read`` / ``tracking.read`` as the
bounded pair after the knowledge corpus. Both surfaces already existed behind HTTP -- the Update
Progress dialog at ``/api/projects/<id>/p6/update-progress[…]`` and the tracking projection at
``/api/projects/<id>/tracking/read`` -- and neither had a code path from the assistant, so the
assistant abstained while the same platform answered the same question in the browser.

Two ids, both ``action="read"`` on the ``project.read`` grant that the tracking service itself
checks (``TrackingReadAPI.read`` refuses ``TRACKING_READ_NOT_AUTHORIZED`` without it) and that the
Update Progress routes' own module gate requires:

* ``progress.read`` -- the dialog's row through the deployment's own :class:`UpdateProgressService`:
  the current data date, whether schedule settings exist and at which revision, how many activities
  the project carries, and the most recent applies from the immutable run register;
* ``tracking.read`` -- the tracking projection through the deployment's own :class:`TrackingReadAPI`:
  the summary, the requested layout, bounded activity rows and, when asked, the WBS groups.

Nothing here recomputes a schedule, a percentage or a float. The tracking read model says so about
itself ("This module never runs CPM, leveling or money math", ``tracking_read_model.py:6``) and
Update Progress reads its own settings and run stores.
The assistant inherits both refusals verbatim: no published projection is
``TRACKING_SCHEDULE_NOT_PUBLISHED``, and an empty projection is ``TRACKING_SCHEDULE_HAS_NO_ACTIVITIES``.

Three honesty rules the payload carries rather than hides. A page is bounded by this module, so the
result names the projection's own totals next to the bounded slice -- a page of ten rows over a
forty-activity projection says ``count: 10`` and ``projection_activity_count: 40`` rather than
reading as the whole answer. The chart-only sections of the tracking projection (``bar_chart``,
``profile``, ``resource_analysis``) are not pasted into a text page, and the result says which were
omitted instead of pretending they do not exist. And the caller's project revision is reported and
never used as a filter, because neither store is revision-scoped; a row is a fact of *now*, and the
receipt of an Apply is the only past state this family keeps.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
    ProjectAccessResolver,
)
from .backend_p0.models import BackendScope
from .project_schedule_settings_repository import ProjectScheduleSettingsPersistenceError
from .tracking_read_model import (
    TRACKING_DIRECTIONS,
    TRACKING_READ_MODEL_VERSION,
    TRACKING_SCALES,
    TRACKING_SORTS,
    TrackingReadAPI,
    TrackingReadModelError,
    TrackingRequest,
)
from .update_progress import P6_UPDATE_PROGRESS_CONTRACT, UpdateProgressError
from .update_progress_api import UpdateProgressService
from .update_progress_persistence import MAX_LIST_LIMIT, SUMMARY_COLUMNS

PROGRESS_TOOL_NAMES = ("progress.read", "tracking.read")

PROGRESS_TOOL_CONTRACT_VERSION = "ai-progress-tracking-read.v1"

# The register's own cap is 200 rows; the assistant page stops well short of it, because the answer
# is a status line and a handful of receipts, not an export.
DEFAULT_PROGRESS_RUNS = 3
MAX_PROGRESS_RUNS = 10

DEFAULT_TRACKING_ROWS = 10
MAX_TRACKING_ROWS = 50
MAX_TRACKING_GROUPS = 20
MAX_TRACKING_WARNING_IDS = 10

_PROGRESS_FIELDS = ("runs",)
_TRACKING_FIELDS = ("scale", "sort", "direction", "group_by", "limit")

# What a tracking text page leaves out on purpose, named in the payload so an omitted section is
# never mistaken for a missing fact.
TRACKING_OMITTED_SECTIONS = ("bar_chart", "profile", "resource_analysis")

_WRITE_WORDS = (
    "add",
    "apply",
    "create",
    "delete",
    "move",
    "publish",
    "record",
    "recalculate",
    "remove",
    "run",
    "save",
    "set",
    "submit",
    "update",
    "write",
)
_WRITE_SUFFIXES = ("_to", "_by")


@dataclass(frozen=True)
class ProgressToolDependencies:
    """The two canonical read objects, the authorization policy and the grant source.

    Each object is optional because the two services are composed under different conditions:
    Update Progress needs the SQLite connection the Activity Master uses, its settings repository and
    the published-facts provider, while a tracking read needs only the activity repository plus a
    published projection. ``build_progress_tools`` therefore registers an id only over the object it
    can actually read, which is the same rule the schedule and calendar families follow on the
    connector: a surface that cannot answer must not advertise a tool that only refuses.

    The tracking object is the deployment's own instance -- the very one
    ``build_project_lifecycle_wsgi_app`` mounts on ``/tracking/read`` -- so the assistant and the
    browser cannot disagree about a float. The Update Progress service is built by the same
    construction site (``compose_update_progress_service``) over the same stores, with one
    difference the assistant can afford and the dialog cannot: ``progress_api=None``, because that
    collaborator exists to append progress events and this family only ever reads.
    """

    authorization_policy: AuthorizationPolicy
    update_progress_service: UpdateProgressService | None = None
    tracking_read_api: TrackingReadAPI | None = None
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _now(dependencies: ProgressToolDependencies) -> datetime:
    value = (
        dependencies.clock()
        if dependencies.clock is not None
        else datetime.now(timezone.utc)
    )
    if not isinstance(value, datetime):
        raise AIActionRuntimeError("PROGRESS_TOOL_CLOCK_INVALID")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _auth_context(
    context: AIActionRuntimeContext, dependencies: ProgressToolDependencies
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
    context: AIActionRuntimeContext, dependencies: ProgressToolDependencies
) -> AuthorizationContext:
    """Server-side identity, membership and the project read grant; no scope in the payload."""

    context.validate()
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("PROGRESS_TOOL_NOT_AUTHORIZED")
    return auth


def _checked_execution(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("PROGRESS_TOOL_SCOPE_MISMATCH")


def _revision(context: AIActionRuntimeContext) -> int:
    raw = context.project_revision_id
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise AIActionRuntimeError("PROGRESS_TOOL_PROJECT_REVISION_INVALID")
    text = str(raw)
    try:
        number = int(text, 10)
    except ValueError as exc:
        raise AIActionRuntimeError("PROGRESS_TOOL_PROJECT_REVISION_INVALID") from exc
    # Canonical, not merely parseable: ``07`` and ``+7`` parse as seven and ``7 `` parses with its
    # trailing space, and a session token that needs padding to be read is not the revision the
    # runtime says the caller holds.
    if number < 0 or str(number) != text:
        raise AIActionRuntimeError("PROGRESS_TOOL_PROJECT_REVISION_INVALID")
    return number


def _is_write_field(name: str) -> bool:
    lowered = name.lower()
    first = lowered.replace("-", "_").split("_")[0]
    if lowered.endswith("_at") or lowered.endswith("_date"):
        # A date named at the end of a field is a fact of a row: ``data_date`` and ``actual_start_date``
        # describe what the project already is. A date *after* a verb is an instruction -- the Update
        # Progress dialog's own write is ``set_data_date`` -- so the exemption never runs over a verb.
        return any(word in first for word in _WRITE_WORDS)
    return any(word in lowered for word in _WRITE_WORDS) or lowered.endswith(_WRITE_SUFFIXES)


def _refuse_unknown_fields(
    payload: object, allowed: tuple[str, ...]
) -> Mapping[str, object]:
    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError("PROGRESS_TOOL_PAYLOAD_INVALID")
    extra = sorted(set(payload) - set(allowed))
    if not extra:
        return payload
    write_shaped = [name for name in extra if _is_write_field(name)]
    if write_shaped:
        raise AIActionRuntimeError(
            "PROGRESS_TOOL_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError("PROGRESS_TOOL_PAYLOAD_INVALID:" + ",".join(extra))


def _integer(
    value: object, *, field: str, default: int, minimum: int, maximum: int
) -> int:
    if value is None:
        return default
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not minimum <= value <= maximum
    ):
        raise AIActionRuntimeError(f"PROGRESS_TOOL_{field}_INVALID")
    return value


def _choice(value: object, *, field: str, allowed: tuple[str, ...], default: str) -> str:
    if value is None:
        return default
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(f"PROGRESS_TOOL_{field}_INVALID")
    resolved = value.strip().lower()
    if resolved not in allowed:
        raise AIActionRuntimeError(f"PROGRESS_TOOL_{field}_INVALID")
    return resolved


def _group_by(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and value.strip().lower() in ("", "none", "null"):
        return None
    if value == "wbs":
        return "wbs"
    raise AIActionRuntimeError("PROGRESS_TOOL_GROUP_BY_INVALID")


def _tracking_request(payload: Mapping[str, object]) -> TrackingRequest:
    """The canonical tracking request, normalised and validated from this tool's own fields.

    Called twice on a turn - once by ``validate_payload``, where a bad choice has to be refused
    before any store opens, and once by ``execute``. The second call is not a second rule: the
    fields it reads are already the normalised ones, so it answers the same request back.
    """

    request = TrackingRequest(
        scale=_choice(payload.get("scale"), field="SCALE", allowed=TRACKING_SCALES, default="week"),
        group_by=_group_by(payload.get("group_by")),
        sort=_choice(payload.get("sort"), field="SORT", allowed=TRACKING_SORTS, default="start"),
        direction=_choice(
            payload.get("direction"), field="DIRECTION", allowed=TRACKING_DIRECTIONS, default="asc"
        ),
    )
    request.validate()
    return request


def _provenance(
    auth: AuthorizationContext,
    context: AIActionRuntimeContext,
    dependencies: ProgressToolDependencies,
    idempotency_key: str,
    *,
    service: str,
    service_contract: str,
) -> dict[str, object]:
    return {
        "service": service,
        "service_contract": service_contract,
        "tools_contract": PROGRESS_TOOL_CONTRACT_VERSION,
        "tenant_id": auth.tenant_id,
        "project_id": auth.project_id,
        "actor_id": auth.user_id,
        "caller_project_revision_id": context.project_revision_id,
        # Which of the stores this call reaches select on the revision the session carries. These
        # are measured, not assumed: the run register lists on tenant and project alone
        # (``update_progress_persistence.py:242``), while the schedule settings row is checked
        # against the scope's revision (``project_schedule_settings_repository.py:410``) and the
        # Activity Master select filters on it (``activity_master_repository.py:632``). So a
        # caller that states a revision the project does not hold gets the store's own refusal,
        # never a silently different page -- and the receipts it does list are the project's whole
        # register rather than one revision's slice.
        "revision_scoped_stores": ["schedule_settings", "activity_master"],
        "revision_agnostic_stores": ["update_progress_runs"],
        "idempotency_key": idempotency_key,
        "read_at": _now(dependencies).isoformat(),
    }


def _refusal(exc: Exception, *, family: str) -> dict[str, object]:
    if isinstance(exc, AuthorizationError):
        return {
            "category": "authorization",
            "code": f"{family.upper()}_TOOL_NOT_AUTHORIZED_BY_SERVICE",
            "service_message": str(exc),
            "retryable": False,
        }
    if isinstance(exc, ProjectScheduleSettingsPersistenceError):
        # ``row()`` reads the settings row at the scope's revision, and a session that claims one
        # the project does not hold gets this code rather than another revision's numbers.
        return {
            "category": "schedule_settings",
            "code": str(exc) or "SCHEDULE_SETTINGS_UNAVAILABLE",
            "retryable": False,
        }
    if isinstance(exc, UpdateProgressError):
        return {
            "category": "update_progress",
            "code": exc.code,
            "detail": dict(exc.detail) if isinstance(exc.detail, Mapping) else exc.detail,
            "retryable": False,
        }
    if isinstance(exc, TrackingReadModelError):
        return {
            "category": "tracking",
            "code": str(exc) or "TRACKING_PROJECTION_UNAVAILABLE",
            "retryable": False,
        }
    # The refusal set is closed: both read paths catch exactly these four types, which are the ways
    # the services themselves say no. Anything else -- a lock, a missing column, a driver error --
    # is an infrastructure failure, and this family lets it propagate to the runtime, which
    # records the real cause, rather than dressing it up as a readable page. That is the same shape
    # the knowledge family keeps at ``ai_action_knowledge_tools.py:344``.
    raise AssertionError(f"PROGRESS_TOOL_REFUSAL_UNCLASSIFIED:{type(exc).__name__}")


def _shell(
    kind: str,
    auth: AuthorizationContext,
    provenance: Mapping[str, object],
    refusal: dict[str, object],
    **extra: object,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "contract_version": PROGRESS_TOOL_CONTRACT_VERSION,
        "kind": kind,
        "status": "refused",
        "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
        "refusal": refusal,
        "provenance": dict(provenance),
    }
    payload.update(extra)
    return payload


def _run_rows(rows: object, limit: int) -> tuple[list[dict[str, object]], bool]:
    """Bound the receipts and keep only the columns the register itself lists."""

    listed = [dict(row) for row in (rows or ())]
    bounded = [
        {name: row[name] for name in SUMMARY_COLUMNS.names if name in row}
        for row in listed[:limit]
    ]
    return bounded, len(listed) > limit


def build_progress_read_tool(
    *,
    dependencies: ProgressToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read this project's Update Progress state through the canonical UpdateProgressService."""

    service = dependencies.update_progress_service
    if service is None:
        raise AIActionRuntimeError("PROGRESS_TOOL_SERVICE_UNAVAILABLE")

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(payload, _PROGRESS_FIELDS)
        return {
            "runs": _integer(
                payload.get("runs"),
                field="RUNS",
                default=DEFAULT_PROGRESS_RUNS,
                minimum=1,
                maximum=MAX_PROGRESS_RUNS,
            )
        }

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        _checked_scope(context, dependencies)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        auth = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        runs = int(payload["runs"])
        scope = BackendScope(auth.tenant_id, auth.project_id, _revision(context))
        provenance = _provenance(
            auth,
            context,
            dependencies,
            idempotency_key,
            service="update-progress-service",
            service_contract=P6_UPDATE_PROGRESS_CONTRACT,
        )
        empty = {
            "data_date": None,
            "settings_present": False,
            "settings_revision": None,
            "activity_count": 0,
            "runs": [],
            "runs_count": 0,
            "runs_truncated": False,
            "never_applied": True,
            "omitted_sections": ["project_name_label", "scope_modes", "recalculate_modes", "help"],
        }
        try:
            row = service.row(scope, auth_context=auth)
            # One receipt past the page, so a full page can be named truncated: the register
            # answers with rows and no total.
            listed = service.list_runs(scope, limit=min(runs + 1, MAX_LIST_LIMIT))
        except (
            AuthorizationError,
            ProjectScheduleSettingsPersistenceError,
            UpdateProgressError,
        ) as exc:
            return _shell(
                "project_progress_state",
                auth,
                provenance,
                _refusal(exc, family="progress"),
                **empty,
            )
        receipt_rows, truncated = _run_rows(listed.get("runs"), runs)
        return {
            "contract_version": PROGRESS_TOOL_CONTRACT_VERSION,
            "kind": "project_progress_state",
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "data_date": row.get("current_data_date"),
            "settings_present": bool(row.get("settings_present")),
            "settings_revision": row.get("settings_revision"),
            "activity_count": row.get("activity_count"),
            "runs": receipt_rows,
            "runs_count": len(receipt_rows),
            "runs_limit": runs,
            "runs_truncated": truncated,
            # The register is empty, not merely unlisted: this project has never applied progress.
            "never_applied": not receipt_rows and not truncated,
            "omitted_sections": [
                "project_name_label",
                "scope_modes",
                "recalculate_modes",
                "help",
            ],
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="progress.read",
        action="read",
        resource_domain="progress",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read where this project's progress stands, from the same Update Progress service the "
            "dialog uses: the current data date, whether schedule settings exist and at which "
            "revision, how many activities the project has, and the most recent applies from the "
            "immutable run register with their counts and content hash. Takes an optional run count "
            "up to ten and names a full page as truncated. Reads only; it never plans or applies an "
            "update. Needs the project read grant."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "runs": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_PROGRESS_RUNS,
                    "description": (
                        f"How many Update Progress receipts to list, newest first "
                        f"(default {DEFAULT_PROGRESS_RUNS})."
                    ),
                }
            },
            "required": [],
            "additionalProperties": False,
        },
    )


def build_tracking_read_tool(
    *,
    dependencies: ProgressToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the tracking projection through the canonical TrackingReadAPI."""

    api = dependencies.tracking_read_api
    if api is None:
        raise AIActionRuntimeError("TRACKING_TOOL_SERVICE_UNAVAILABLE")

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(payload, _TRACKING_FIELDS)
        request = _tracking_request(payload)
        return {
            # The validated payload is the shape a resolution publishes (``/tracking.read {...}``)
            # and the shape a proposal record carries, so it holds plain values only. ``execute``
            # rebuilds the canonical request from these same fields; both sides go through
            # ``_tracking_request``, so a field cannot be normalised one way when it is checked and
            # another when it is read.
            "scale": request.scale,
            "group_by": request.group_by,
            "sort": request.sort,
            "direction": request.direction,
            "limit": _integer(
                payload.get("limit"),
                field="LIMIT",
                default=DEFAULT_TRACKING_ROWS,
                minimum=1,
                maximum=MAX_TRACKING_ROWS,
            ),
        }

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        _checked_scope(context, dependencies)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        auth = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        request = _tracking_request(payload)
        limit = int(payload["limit"])
        scope = BackendScope(auth.tenant_id, auth.project_id, _revision(context))
        provenance = _provenance(
            auth,
            context,
            dependencies,
            idempotency_key,
            service="tracking-read-api",
            service_contract=TRACKING_READ_MODEL_VERSION,
        )
        layout = {
            "scale": request.scale,
            "group_by": request.group_by,
            "sort": request.sort,
            "direction": request.direction,
        }
        empty = {
            "layout": layout,
            "limit": limit,
            "summary": None,
            "rows": [],
            "count": 0,
            "truncated": False,
            "projection_activity_count": None,
            "groups": [],
            "warnings": [],
            "source": None,
            "omitted_sections": list(TRACKING_OMITTED_SECTIONS),
        }
        try:
            projection = api.read(
                scope, auth_context=auth, request=request
            )
        except (AuthorizationError, TrackingReadModelError) as exc:
            return _shell(
                "project_tracking_view",
                auth,
                provenance,
                _refusal(exc, family="tracking"),
                **empty,
            )
        rows = [dict(row) for row in projection.get("rows") or ()]
        summary = projection.get("summary") or {}
        groups = [dict(group) for group in projection.get("groups") or ()]
        bounded_groups = groups[:MAX_TRACKING_GROUPS]
        warnings = []
        for warning in projection.get("warnings") or ():
            entry = dict(warning)
            ids = entry.get("activity_ids")
            if isinstance(ids, list) and len(ids) > MAX_TRACKING_WARNING_IDS:
                entry["activity_ids"] = ids[:MAX_TRACKING_WARNING_IDS]
                entry["activity_ids_truncated"] = True
            warnings.append(entry)
        return {
            "contract_version": PROGRESS_TOOL_CONTRACT_VERSION,
            "kind": "project_tracking_view",
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "layout": layout,
            "limit": limit,
            "summary": dict(summary),
            "rows": rows[:limit],
            "count": min(len(rows), limit),
            "truncated": len(rows) > limit,
            # The projection's own total, beside the bounded slice, so ten rows do not read as the
            # whole project.
            "projection_activity_count": summary.get("activity_count", len(rows)),
            "groups": bounded_groups,
            "groups_truncated": len(groups) > len(bounded_groups),
            "warnings": warnings,
            "source": dict(projection.get("source") or {}),
            "omitted_sections": list(TRACKING_OMITTED_SECTIONS),
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="tracking.read",
        action="read",
        resource_domain="tracking",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read this project's tracking view through the tracking page's own read model: activity "
            "counts by status, the critical count, the mean percent complete, the project finish, and "
            "activity rows with float, dates and finish variance against planned. Takes a "
            "day/week/month scale, a sort field, a direction and an optional WBS grouping, and returns "
            "one bounded page over the projection's real total. Reads published schedule facts and "
            "never re-runs the schedule. Needs the project read grant."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "scale": {
                    "type": "string",
                    "enum": list(TRACKING_SCALES),
                    "description": "Time bucket the bar profile is grouped by (default week).",
                },
                "group_by": {
                    "type": "string",
                    "enum": ["wbs"],
                    "description": "Group the activity rows by WBS code when present.",
                },
                "sort": {
                    "type": "string",
                    "enum": list(TRACKING_SORTS),
                    "description": "Which column orders the rows (default start).",
                },
                "direction": {
                    "type": "string",
                    "enum": list(TRACKING_DIRECTIONS),
                    "description": "asc or desc (default asc).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_TRACKING_ROWS,
                    "description": (
                        f"How many activity rows to return (default {DEFAULT_TRACKING_ROWS})."
                    ),
                },
            },
            "required": [],
            "additionalProperties": False,
        },
    )


def build_progress_tools(
    *,
    dependencies: ProgressToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the ids whose canonical service this composition actually has."""

    builders = []
    if dependencies.update_progress_service is not None:
        builders.append(build_progress_read_tool)
    if dependencies.tracking_read_api is not None:
        builders.append(build_tracking_read_tool)
    return tuple(
        builder(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for builder in builders
    )


__all__ = [
    "DEFAULT_PROGRESS_RUNS",
    "DEFAULT_TRACKING_ROWS",
    "MAX_LIST_LIMIT",
    "MAX_PROGRESS_RUNS",
    "MAX_TRACKING_GROUPS",
    "MAX_TRACKING_ROWS",
    "PROGRESS_TOOL_CONTRACT_VERSION",
    "PROGRESS_TOOL_NAMES",
    "TRACKING_OMITTED_SECTIONS",
    "ProgressToolDependencies",
    "build_progress_read_tool",
    "build_progress_tools",
    "build_tracking_read_tool",
]
