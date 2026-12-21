from __future__ import annotations

"""Read-only AI action tools: live project measurements the assistant may return.

A read carries no mutation, so it is registered with
``requires_human_approval=False`` and the runtime approves it at proposal time.
It still passes the same grant check and writes the same audit trail as a
write, which is the point: every measurement the assistant takes of a
customer's project is attributable and revocable per subject.

Refusals are raised from ``validate_scope`` rather than from the executor so a
question the data cannot answer never becomes an executed record with an
uncertain outcome.
"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext
from .backend_p0.authoritative_schedule_facts import PublishedScheduleFactsProvider
from .backend_p0.models import BackendScope
from .p6_baseline_activity_repository import P6BaselineActivityRepository

if TYPE_CHECKING:
    from .ai_action_tool_registry import ResourceAssignmentDependencies
from .p6_baseline_repository import P6BaselineRepository
from .p6_baseline_update_api import P6BaselineUpdateAPI
from .p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from .p6_resource_capacity_read_api import P6ResourceCapacityReadAPI
from .p6_wbs_master_api import P6WBSMasterAPI
from .leveling_log_api import LevelingLogService


@dataclass(frozen=True)
class BaselineVarianceReadDependencies:
    """Everything the baseline-variance read tool needs beyond the shared store."""

    baseline_update_api: P6BaselineUpdateAPI
    baseline_repository: P6BaselineRepository
    baseline_activity_repository: P6BaselineActivityRepository


@dataclass(frozen=True)
class EarnedValueReadDependencies:
    """Everything the EVM read tool needs beyond the shared idempotency store."""

    earned_value_read_api: P6EarnedValueReadModelAPI
    baseline_repository: P6BaselineRepository
    baseline_activity_repository: P6BaselineActivityRepository


@dataclass(frozen=True)
class WBSReadDependencies:
    """Everything the WBS tree read tool needs beyond the shared store."""

    wbs_api: P6WBSMasterAPI


@dataclass(frozen=True)
class ResourceCapacityReadDependencies:
    """Everything the resource capacity read tool needs beyond the shared store."""

    capacity_read_api: P6ResourceCapacityReadAPI


@dataclass(frozen=True)
class ResourceLevelingReadDependencies:
    """Everything the resource leveling read tool needs beyond the shared store."""

    leveling_log_service: LevelingLogService


def _require_text(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    return value.strip()


def _revision(context: AIActionRuntimeContext) -> int:
    context.validate()
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("AI_ACTION_EVM_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("AI_ACTION_EVM_PROJECT_REVISION_INVALID")
    return revision


def _data_date(value: object) -> date:
    if not isinstance(value, str):
        raise AIActionRuntimeError("AI_ACTION_EVM_DATA_DATE_INVALID")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise AIActionRuntimeError("AI_ACTION_EVM_DATA_DATE_INVALID") from exc


def _convert_decimals(value: object) -> object:
    """Convert Decimal values to strings for JSON serialization."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _convert_decimals(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_convert_decimals(item) for item in value]
    return value


def build_evm_summary_tool(
    *,
    earned_value_read: EarnedValueReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a read tool that measures a captured baseline as of a data date."""
    connection = getattr(transaction_manager, "connection", None)
    baseline_connection = getattr(
        earned_value_read.baseline_repository, "connection", None
    )
    baseline_activity_connection = getattr(
        earned_value_read.baseline_activity_repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or baseline_connection is not connection
        or baseline_activity_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_EVM_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    required = ("baseline_id", "data_date", "currency")
    optional = ("etc_method", "performance_factor")

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("AI_ACTION_EVM_PAYLOAD_INVALID")
        keys = set(payload)
        if not set(required) <= keys or not keys <= set(required) | set(optional):
            raise ValueError("AI_ACTION_EVM_PAYLOAD_INVALID")
        validated: dict[str, object] = {}
        for key in required:
            value = payload[key]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"AI_ACTION_EVM_{key.upper()}_INVALID")
            validated[key] = value.strip()
        _data_date(validated["data_date"])
        etc_method = payload.get("etc_method")
        if etc_method is not None:
            if not isinstance(etc_method, str) or not etc_method.strip():
                raise ValueError("AI_ACTION_EVM_ETC_METHOD_INVALID")
            validated["etc_method"] = etc_method.strip()
        performance_factor = payload.get("performance_factor")
        if performance_factor is not None:
            if isinstance(performance_factor, bool) or not isinstance(
                performance_factor, (str, int, float)
            ):
                raise ValueError("AI_ACTION_EVM_PERFORMANCE_FACTOR_INVALID")
            try:
                factor = Decimal(str(performance_factor))
            except (ArithmeticError, ValueError) as exc:
                raise ValueError(
                    "AI_ACTION_EVM_PERFORMANCE_FACTOR_INVALID"
                ) from exc
            if not factor.is_finite():
                raise ValueError("AI_ACTION_EVM_PERFORMANCE_FACTOR_INVALID")
            validated["performance_factor"] = str(factor)
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        """Refuse a measurement the read model would refuse after execution."""
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        baseline_id = str(payload["baseline_id"])
        _data_date(payload["data_date"])
        if earned_value_read.baseline_repository.get(scope, baseline_id) is None:
            raise AIActionRuntimeError(
                f"AI_ACTION_EVM_BASELINE_NOT_FOUND:{baseline_id}"
            )
        if not earned_value_read.baseline_activity_repository.list(scope, baseline_id):
            raise AIActionRuntimeError(
                f"AI_ACTION_EVM_BASELINE_ACTIVITIES_EMPTY:{baseline_id}"
            )

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_EVM_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        performance_factor = payload.get("performance_factor")
        return earned_value_read.earned_value_read_api.get(
            scope,
            str(payload["baseline_id"]),
            data_date=_data_date(payload["data_date"]),
            currency=str(payload["currency"]),
            auth_context=auth,
            etc_method=payload.get("etc_method"),  # type: ignore[arg-type]
            performance_factor=(
                None
                if performance_factor is None
                else Decimal(str(performance_factor))
            ),
        )

    return AIActionToolDefinition(
        tool_name="evm.summary",
        action="read",
        resource_domain="earned_value",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the earned-value measurement of a captured baseline as of a "
            "data date: planned value, earned value, actual cost, cost and "
            "schedule variance, CPI, SPI, ETC, EAC and VAC. The baseline must "
            "already exist and carry captured activities."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": list(required),
            "properties": {
                "baseline_id": {"type": "string", "minLength": 1},
                "data_date": {"type": "string", "minLength": 10, "maxLength": 10},
                "currency": {"type": "string", "minLength": 1},
                "etc_method": {"type": "string", "minLength": 1},
                # The contract layer cannot advertise a union type, so the host
                # must send the decimal as text; the validator still coerces a
                # number for callers that reach it directly.
                "performance_factor": {"type": "string", "minLength": 1},
            },
        },
    )


CRITICAL_PATH_FIELDS = (
    "activity_id",
    "early_start",
    "early_finish",
    "late_start",
    "late_finish",
    "total_float",
    "free_float",
    "float_path",
    "float_path_order",
)


def build_schedule_critical_path_tool(
    *,
    schedule_facts_provider: PublishedScheduleFactsProvider,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a read tool that reports the driving chain of the published schedule.

    Criticality, float and Multiple Float Path membership come from the same
    Shared Core CPM run the Gantt uses; this tool only selects and orders them.
    """
    connection = getattr(transaction_manager, "connection", None)
    snapshot_connection = getattr(
        schedule_facts_provider.snapshot_repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or snapshot_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_SCHEDULE_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or payload:
            # Raised as a runtime error so the refusal keeps its own code instead
            # of the generic payload wrapper: a client cannot steer this read.
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_PAYLOAD_INVALID")
        return {}

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        if schedule_facts_provider.latest_snapshot_id(scope) is None:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_SNAPSHOT_MISSING")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        snapshot_id = schedule_facts_provider.latest_snapshot_id(scope)
        if snapshot_id is None:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_SNAPSHOT_MISSING")
        data = schedule_facts_provider(scope, auth)
        if not isinstance(data, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")
        activities = data.get("activities")
        if not isinstance(activities, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")

        critical = [
            (activity_id, facts)
            for activity_id, facts in activities.items()
            if isinstance(facts, Mapping) and facts.get("critical") is True
        ]
        # Ordered by early start, which is the direction the driving chain runs
        # once the backward pass has placed every late date.
        critical.sort(key=lambda item: (str(item[1]["early_start"]), str(item[0])))
        return {
            "contract_version": "ai-schedule-critical-path.v1",
            "kind": "schedule_critical_path",
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "snapshot_id": snapshot_id,
            "calculation_run_identity": data.get("calculation_run_identity"),
            "project_finish": data.get("project_finish"),
            "activity_count": data.get("activity_count", len(activities)),
            "critical_activity_count": len(critical),
            "critical_path": [
                {field: facts.get(field) for field in CRITICAL_PATH_FIELDS}
                for activity_id, facts in critical
                for facts in (dict(facts, activity_id=activity_id),)
            ],
        }

    return AIActionToolDefinition(
        tool_name="schedule.critical_path",
        action="read",
        resource_domain="schedule",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the driving chain of the project's latest published schedule "
            "calculation: every critical activity with its early and late dates, "
            "total and free float, and Multiple Float Path membership. Requires a "
            "published schedule snapshot."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {},
        },
    )


def build_baseline_variance_tool(
    *,
    baseline_variance: BaselineVarianceReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a read tool that measures drift of a captured baseline.

    The variance rows come from the same comparison the Update Baselines screen
    previews, over the stored current values; nothing here re-implements the
    ``CURRENT_MINUS_BASELINE`` convention.
    """
    connection = getattr(transaction_manager, "connection", None)
    baseline_connection = getattr(
        baseline_variance.baseline_repository, "connection", None
    )
    baseline_activity_connection = getattr(
        baseline_variance.baseline_activity_repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or baseline_connection is not connection
        or baseline_activity_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_BASELINE_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        # Specific codes rather than the generic payload wrapper, so an audited
        # refusal says what the caller got wrong.
        if not isinstance(payload, Mapping) or set(payload) - {
            "baseline_id",
            "activity_ids",
        } or "baseline_id" not in payload:
            raise AIActionRuntimeError("AI_ACTION_BASELINE_PAYLOAD_INVALID")
        baseline_id = payload["baseline_id"]
        if not isinstance(baseline_id, str) or not baseline_id.strip():
            raise AIActionRuntimeError("AI_ACTION_BASELINE_ID_INVALID")
        validated: dict[str, object] = {"baseline_id": baseline_id.strip()}
        activity_ids = payload.get("activity_ids")
        if activity_ids is not None:
            if not isinstance(activity_ids, (list, tuple)) or not activity_ids or any(
                not isinstance(value, str) or not value.strip() or value != value.strip()
                for value in activity_ids
            ):
                raise AIActionRuntimeError("AI_ACTION_BASELINE_ACTIVITY_IDS_INVALID")
            validated["activity_ids"] = list(dict.fromkeys(activity_ids))
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        """Refuse a comparison the authoritative service would refuse."""
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        baseline_id = str(payload["baseline_id"])
        if baseline_variance.baseline_repository.get(scope, baseline_id) is None:
            raise AIActionRuntimeError(f"AI_ACTION_BASELINE_NOT_FOUND:{baseline_id}")
        if not baseline_variance.baseline_activity_repository.list(scope, baseline_id):
            raise AIActionRuntimeError(
                f"AI_ACTION_BASELINE_ACTIVITIES_EMPTY:{baseline_id}"
            )

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_BASELINE_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        activity_ids = payload.get("activity_ids")
        return baseline_variance.baseline_update_api.compare(
            scope,
            str(payload["baseline_id"]),
            expected_revision=revision,
            auth_context=auth,
            activity_ids=None if activity_ids is None else tuple(activity_ids),
        )

    return AIActionToolDefinition(
        tool_name="baseline.variance",
        action="read",
        resource_domain="baselines",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read how the project's current stored state drifts from a captured "
            "baseline: per activity the planned windows, budgeted cost, WBS "
            "placement and earned-value technique on both sides, plus start and "
            "finish variance in days and the added, changed, deleted and "
            "unchanged counts. Variance is current minus baseline, and a one-"
            "sided activity reports no variance instead of a fabricated zero."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["baseline_id"],
            "properties": {
                "baseline_id": {"type": "string", "minLength": 1},
                "activity_ids": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string", "minLength": 1},
                },
            },
        },
    )


def build_wbs_tree_tool(
    *,
    wbs_read: WBSReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
    project_access: object | None = None,
) -> AIActionToolDefinition:
    """Build a read tool that returns the project's WBS hierarchy.

    The tool delegates to ``P6WBSMasterAPI.list``, which already enforces Limited
    WBS Read: a caller with a narrowed scope sees only the branches their grant
    permits. The assistant therefore cannot bypass the authorization boundary.

    The runtime context it is handed carries role tokens and an account type but no
    membership row, and the branch grant lives on that row. So the surface that
    knows the member supplies ``project_access`` and this tool hydrates the context
    with it, exactly as ``activity.read`` does; a surface that does not supply it
    says so in the payload instead of silently claiming the whole tree is scoped.
    """
    connection = getattr(transaction_manager, "connection", None)
    wbs_connection = getattr(wbs_read.wbs_api.repository, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or wbs_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError("AI_ACTION_WBS_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or payload:
            raise AIActionRuntimeError("AI_ACTION_WBS_PAYLOAD_INVALID")
        return {}

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # No preconditions: every project has a WBS (at minimum the root node).
        pass

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_WBS_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
            account_type=context.account_type,
        )
        # ``grant_for`` answers ``None`` for an account with no membership row, which
        # leaves the role-token authority exactly where the policy already put it.
        grant = (
            None
            if project_access is None
            else project_access.grant_for(
                context.tenant_id, context.project_id, context.subject_id
            )
        )
        if project_access is not None:
            auth = auth.with_grant(grant)
        nodes = wbs_read.wbs_api.list(scope, auth_context=auth)
        return {
            "kind": "wbs_tree",
            "node_count": len(nodes),
            "nodes": nodes,
            # Stated, not assumed: on a surface with no membership service the branch
            # grant was never applied, and a reader can see that here.
            "membership_grant_available": project_access is not None,
            "wbs_scope_limited": auth.wbs_scope_limited,
        }

    return AIActionToolDefinition(
        tool_name="wbs.tree",
        action="read",
        resource_domain="wbs",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project's Work Breakdown Structure hierarchy: every WBS "
            "node with its code, name, parent, sequence, status, percent-complete "
            "technique and milestones. The response respects Limited WBS Read: a "
            "caller with a narrowed scope sees only the branches their grant "
            "permits."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {},
        },
    )


def build_resource_capacity_tool(
    *,
    resource_capacity_read: ResourceCapacityReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a read tool that reports a resource's capacity profile.

    The tool delegates to ``P6ResourceCapacityReadAPI``, which already enforces
    scope validation and read permission. The assistant therefore cannot bypass
    the authorization boundary.
    """
    connection = getattr(transaction_manager, "connection", None)
    capacity_connection = getattr(
        resource_capacity_read.capacity_read_api.service.repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or capacity_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_RESOURCE_CAPACITY_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {"resource_id"}:
            raise AIActionRuntimeError("AI_ACTION_RESOURCE_CAPACITY_PAYLOAD_INVALID")
        resource_id = payload.get("resource_id")
        if resource_id is not None:
            if not isinstance(resource_id, str) or not resource_id.strip():
                raise AIActionRuntimeError("AI_ACTION_RESOURCE_CAPACITY_ID_INVALID")
            return {"resource_id": resource_id.strip()}
        return {}

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # No preconditions: every project has resources (or an empty list).
        pass

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError(
                "AI_ACTION_RESOURCE_CAPACITY_TOOL_SCOPE_MISMATCH"
            )

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        resource_id = payload.get("resource_id")
        if resource_id is not None:
            profile = resource_capacity_read.capacity_read_api.get_profile(
                scope, str(resource_id), auth_context=auth
            )
            return {
                "kind": "resource_capacity_profile",
                "resource_id": str(resource_id),
                "profile": _convert_decimals(profile),
            }
        segments = resource_capacity_read.capacity_read_api.list_segments(
            scope, resource_id=None, auth_context=auth
        )
        return {
            "kind": "resource_capacity_list",
            "segment_count": len(segments),
            "segments": _convert_decimals(segments),
        }

    return AIActionToolDefinition(
        tool_name="resource.capacity",
        action="read",
        resource_domain="resource",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read a resource's capacity profile: the effective-dated segments "
            "that define how many units the resource can supply per time period. "
            "If a resource_id is provided, returns that resource's full profile; "
            "otherwise returns all capacity segments in the project."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "resource_id": {"type": "string", "minLength": 1},
            },
        },
    )


def build_resource_leveling_tool(
    *,
    resource_leveling_read: ResourceLevelingReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a read tool that reports the project's leveling log history.

    The tool delegates to ``LevelingLogService.list_logs``, which returns the
    history of leveling runs recorded for the project. Each log entry contains
    the feasibility verdict, conflict counts, and moved activity counts.
    """
    connection = getattr(transaction_manager, "connection", None)
    leveling_connection = getattr(
        resource_leveling_read.leveling_log_service._store, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or leveling_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_RESOURCE_LEVELING_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {"verdict", "limit"}:
            raise AIActionRuntimeError("AI_ACTION_RESOURCE_LEVELING_PAYLOAD_INVALID")
        validated: dict[str, object] = {}
        verdict = payload.get("verdict")
        if verdict is not None:
            if not isinstance(verdict, str) or not verdict.strip():
                raise AIActionRuntimeError("AI_ACTION_RESOURCE_LEVELING_VERDICT_INVALID")
            validated["verdict"] = verdict.strip()
        limit = payload.get("limit")
        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
                raise AIActionRuntimeError("AI_ACTION_RESOURCE_LEVELING_LIMIT_INVALID")
            validated["limit"] = limit
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # No preconditions: every project has a leveling log (possibly empty).
        pass

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError(
                "AI_ACTION_RESOURCE_LEVELING_TOOL_SCOPE_MISMATCH"
            )

        return resource_leveling_read.leveling_log_service.list_logs(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            actor_user_id=context.subject_id,
            verdict=payload.get("verdict"),
            limit=payload.get("limit", 50) if isinstance(payload.get("limit"), int) else 50,
        )

    return AIActionToolDefinition(
        tool_name="resource.leveling",
        action="read",
        resource_domain="resource",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project's resource leveling history: every recorded "
            "leveling run with its feasibility verdict, conflict counts, and "
            "moved activity counts. Optionally filter by verdict or limit the "
            "number of results."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "verdict": {"type": "string", "minLength": 1},
                "limit": {"type": "integer", "minimum": 1},
            },
        },
    )


@dataclass(frozen=True)
class ScheduleHealthReadDependencies:
    """Optional read models beside the mandatory published-schedule facts.

    A section is reported only from the service that owns it. A bag left empty
    makes the section report ``unavailable`` with its reason instead of a
    guessed value: a KPI the composition cannot source is never invented here.
    """

    earned_value_read: EarnedValueReadDependencies | None = None
    baseline_variance: BaselineVarianceReadDependencies | None = None
    resource_capacity_read: ResourceCapacityReadDependencies | None = None
    resource_leveling_read: ResourceLevelingReadDependencies | None = None


def build_analyze_schedule_health_tool(
    *,
    schedule_facts_provider: PublishedScheduleFactsProvider,
    schedule_health: ScheduleHealthReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build the read tool that summarizes a project's schedule health.

    The schedule facts, the variance comparison, the earned-value measurement
    and the resource evidence are read from the same canonical services the
    dedicated tools use; this tool only selects, counts and carries their
    provenance (snapshot, calculation run, data date, baseline). Sections whose
    source facts are absent report an explicit insufficient-data reason, per the
    capability's acceptance boundary.
    """
    connection = getattr(transaction_manager, "connection", None)
    snapshot_connection = getattr(
        schedule_facts_provider.snapshot_repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or snapshot_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_SCHEDULE_HEALTH_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )
    for name, service_connection in (
        (
            "earned_value",
            getattr(
                getattr(schedule_health.earned_value_read, "baseline_repository", None),
                "connection",
                None,
            )
            if schedule_health.earned_value_read is not None
            else None,
        ),
        (
            "baseline_variance",
            getattr(
                getattr(schedule_health.baseline_variance, "baseline_repository", None),
                "connection",
                None,
            )
            if schedule_health.baseline_variance is not None
            else None,
        ),
        (
            "resource_capacity",
            getattr(
                getattr(
                    getattr(
                        getattr(
                            schedule_health.resource_capacity_read,
                            "capacity_read_api",
                            None,
                        ),
                        "service",
                        None,
                    ),
                    "repository",
                    None,
                ),
                "connection",
                None,
            )
            if schedule_health.resource_capacity_read is not None
            else None,
        ),
        (
            "resource_leveling",
            getattr(
                getattr(
                    getattr(
                        schedule_health.resource_leveling_read,
                        "leveling_log_service",
                        None,
                    ),
                    "_store",
                    None,
                ),
                "connection",
                None,
            )
            if schedule_health.resource_leveling_read is not None
            else None,
        ),
    ):
        if service_connection is not None and service_connection is not connection:
            raise AIActionRuntimeError(
                f"AI_ACTION_SCHEDULE_HEALTH_TOOL_{name.upper()}_CONNECTION_MISMATCH"
            )

    optional_keys = ("baseline_id", "currency", "data_date")

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - set(optional_keys):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_HEALTH_PAYLOAD_INVALID")
        present = [key for key in optional_keys if key in payload]
        if present and len(present) != len(optional_keys):
            # baseline_id, currency and data date are one measurement request:
            # a half-populated one cannot produce a KPI, so it is refused here
            # rather than silently downgraded to a partial measurement.
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_HEALTH_PAYLOAD_INVALID")
        if not present:
            return {}
        validated: dict[str, object] = {}
        for key in optional_keys:
            value = payload[key]
            if not isinstance(value, str) or not value.strip():
                raise AIActionRuntimeError(f"AI_ACTION_SCHEDULE_HEALTH_{key.upper()}_INVALID")
            validated[key] = value.strip()
        _data_date(validated["data_date"])
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        if schedule_facts_provider.latest_snapshot_id(scope) is None:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_SNAPSHOT_MISSING")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_HEALTH_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        snapshot_id = schedule_facts_provider.latest_snapshot_id(scope)
        if snapshot_id is None:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_SNAPSHOT_MISSING")
        data = schedule_facts_provider(scope, auth)
        if not isinstance(data, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")
        activities = data.get("activities")
        if not isinstance(activities, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")

        critical = [
            (activity_id, facts)
            for activity_id, facts in activities.items()
            if isinstance(facts, Mapping) and facts.get("critical") is True
        ]
        critical.sort(key=lambda item: (str(item[1].get("early_start")), str(item[0])))
        floats = [
            facts["total_float"]
            for facts in activities.values()
            if isinstance(facts, Mapping) and isinstance(facts.get("total_float"), (int, float))
        ]
        schedule: dict[str, object] = {
            "status": "available",
            "activity_count": data.get("activity_count", len(activities)),
            "critical_activity_count": len(critical),
            "critical_path_activity_ids": [
                activity_id for activity_id, _facts in critical
            ],
            "project_finish": data.get("project_finish"),
        }
        if floats:
            schedule["total_float_min"] = min(floats)
            schedule["total_float_max"] = max(floats)

        provenance = {
            "snapshot_id": snapshot_id,
            "calculation_run_identity": data.get("calculation_run_identity"),
            "data_date": payload.get("data_date") or data.get("data_date"),
            "baseline_id": payload.get("baseline_id"),
            "engine": "shared-scheduling-core",
        }

        variance: dict[str, object]
        earned_value: dict[str, object]
        baseline_id = payload.get("baseline_id")
        if schedule_health.baseline_variance is not None and baseline_id is not None:
            comparison = schedule_health.baseline_variance.baseline_update_api.compare(
                scope,
                str(baseline_id),
                expected_revision=revision,
                auth_context=auth,
            )
            counts = comparison.get("counts") if isinstance(comparison, Mapping) else None
            variance = {
                "status": "available",
                "baseline_id": str(baseline_id),
                "variance_convention": (
                    comparison.get("variance_convention")
                    if isinstance(comparison, Mapping)
                    else None
                ),
                "counts": _convert_decimals(counts) if counts is not None else None,
            }
        elif schedule_health.baseline_variance is None:
            variance = {
                "status": "unavailable",
                "reason": "AI_ACTION_SCHEDULE_HEALTH_VARIANCE_SERVICE_NOT_COMPOSED",
            }
        else:
            variance = {
                "status": "insufficient_data",
                "reason": "AI_ACTION_SCHEDULE_HEALTH_BASELINE_REQUIRED",
            }

        if schedule_health.earned_value_read is not None and baseline_id is not None:
            measurement = schedule_health.earned_value_read.earned_value_read_api.get(
                scope,
                str(baseline_id),
                data_date=_data_date(provenance["data_date"]),
                currency=str(payload["currency"]),
                auth_context=auth,
            )
            earned_value = {
                "status": "available",
                "baseline_id": str(baseline_id),
                "measurement": _convert_decimals(measurement),
            }
        elif schedule_health.earned_value_read is None:
            earned_value = {
                "status": "unavailable",
                "reason": "AI_ACTION_SCHEDULE_HEALTH_EVM_SERVICE_NOT_COMPOSED",
            }
        else:
            earned_value = {
                "status": "insufficient_data",
                "reason": "AI_ACTION_SCHEDULE_HEALTH_BASELINE_REQUIRED",
            }

        resources: dict[str, object] = {}
        if schedule_health.resource_capacity_read is not None:
            segments = schedule_health.resource_capacity_read.capacity_read_api.list_segments(
                scope, resource_id=None, auth_context=auth
            )
            resources["capacity_segment_count"] = len(segments)
        if schedule_health.resource_leveling_read is not None:
            logs_response = schedule_health.resource_leveling_read.leveling_log_service.list_logs(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_user_id=context.subject_id,
            )
            entries = logs_response.get("logs") if isinstance(logs_response, Mapping) else []
            latest = entries[-1] if entries else None
            resources["latest_leveling_log"] = (
                json.loads(json.dumps(latest, default=str)) if latest is not None else None
            )
        if not resources:
            resources = {
                "status": "unavailable",
                "reason": "AI_ACTION_SCHEDULE_HEALTH_RESOURCE_SERVICE_NOT_COMPOSED",
            }
        else:
            resources = {"status": "available", **resources}

        return {
            "contract_version": "ai-schedule-health.v1",
            "kind": "schedule_health",
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "provenance": provenance,
            "schedule": schedule,
            "variance": variance,
            "earned_value": earned_value,
            "resources": resources,
        }

    return AIActionToolDefinition(
        tool_name="schedule.health_summary",
        action="read",
        resource_domain="schedule",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Summarize the health of the project's latest published schedule "
            "calculation: activity and critical-path counts with the driving "
            "chain ids, float range, project finish, baseline variance counts, "
            "available SPI/CPI and resource evidence. Every section carries its "
            "source (snapshot, calculation run, data date, baseline); a section "
            "whose facts are absent reports an explicit insufficient-data "
            "reason. Pass baseline_id, currency and data date together for the "
            "baseline sections."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "baseline_id": {"type": "string", "minLength": 1},
                "currency": {"type": "string", "minLength": 1},
                "data_date": {"type": "string", "minLength": 10, "maxLength": 10},
            },
        },
    )


def build_check_resource_availability_tool(
    *,
    resource_capacity_read: ResourceCapacityReadDependencies,
    resource_assignment: ResourceAssignmentDependencies,
    schedule_facts_provider: PublishedScheduleFactsProvider,
    resource_leveling_read: ResourceLevelingReadDependencies | None = None,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build the read tool that reports availability over a requested period.

    Capacity is read from the canonical capacity API (Max Units/Time segments)
    and demand from the canonical assignment records, each anchored to the
    activity's authoritative dates from the Shared Core facts. Overallocation
    is flagged only where both sides carry comparable units-per-time semantics;
    where the stored rows do not carry them, the tool says so instead of
    inventing a spread. No leveling runs here: the leveling engine's own log
    reports conflicts when the deployment composes it.
    """
    connection = getattr(transaction_manager, "connection", None)
    capacity_connection = getattr(
        getattr(getattr(resource_capacity_read.capacity_read_api, "service", None), "repository", None),
        "connection",
        None,
    )
    assignment_connection = getattr(
        getattr(resource_assignment, "assignment_repository", None), "connection", None
    )
    snapshot_connection = getattr(
        schedule_facts_provider.snapshot_repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or capacity_connection is not connection
        or assignment_connection is not connection
        or snapshot_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_AVAILABILITY_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_AVAILABILITY_PAYLOAD_INVALID")
        if set(payload) - {"resource_id", "start_date", "end_date"}:
            raise AIActionRuntimeError("AI_ACTION_AVAILABILITY_PAYLOAD_INVALID")
        validated: dict[str, object] = {}
        resource_id = payload.get("resource_id")
        if resource_id is not None:
            validated["resource_id"] = _require_text(
                resource_id, "AI_ACTION_AVAILABILITY_RESOURCE_INVALID"
            )
        start = _require_text(payload.get("start_date"), "AI_ACTION_AVAILABILITY_DATE_INVALID")
        end = _require_text(payload.get("end_date"), "AI_ACTION_AVAILABILITY_DATE_INVALID")
        try:
            start_date = date.fromisoformat(start)
            end_date = date.fromisoformat(end)
        except ValueError as exc:
            raise AIActionRuntimeError("AI_ACTION_AVAILABILITY_DATE_INVALID") from exc
        if end_date < start_date or (end_date - start_date).days > 3650:
            raise AIActionRuntimeError("AI_ACTION_AVAILABILITY_WINDOW_INVALID")
        validated["start_date"] = start_date.isoformat()
        validated["end_date"] = end_date.isoformat()
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        if schedule_facts_provider.latest_snapshot_id(scope) is None:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_SNAPSHOT_MISSING")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_AVAILABILITY_TOOL_SCOPE_MISMATCH")
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        start_date = date.fromisoformat(str(payload["start_date"]))
        end_date = date.fromisoformat(str(payload["end_date"]))
        snapshot_id = schedule_facts_provider.latest_snapshot_id(scope)
        if snapshot_id is None:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_SNAPSHOT_MISSING")
        facts = schedule_facts_provider(scope, auth)
        if not isinstance(facts, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")
        activities = facts.get("activities")
        if not isinstance(activities, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_FACTS_UNAVAILABLE")

        def activity_window(activity_id: str) -> tuple[date | None, date | None]:
            entry = activities.get(activity_id)
            if not isinstance(entry, Mapping):
                return None, None
            raw_start = entry.get("start") or entry.get("early_start")
            raw_finish = entry.get("finish") or entry.get("early_finish")
            try:
                window_start = None if raw_start is None else date.fromisoformat(str(raw_start)[:10])
                window_finish = None if raw_finish is None else date.fromisoformat(str(raw_finish)[:10])
            except ValueError:
                return None, None
            return window_start, window_finish

        requested = payload.get("resource_id")
        segments = resource_capacity_read.capacity_read_api.list_segments(
            scope, str(requested) if requested else None, auth_context=auth
        )
        assignments = resource_assignment.assignment_repository.list(scope)
        resource_ids: list[str] = []
        if requested:
            resource_ids.append(str(requested))
        else:
            seen: set[str] = set()
            for segment in segments:
                resource_id = str(segment["capacity"]["resource_id"])
                if resource_id not in seen:
                    seen.add(resource_id)
                    resource_ids.append(resource_id)
            for assignment in assignments:
                if assignment.resource_id not in seen:
                    seen.add(assignment.resource_id)
                    resource_ids.append(assignment.resource_id)

        resources: list[dict[str, object]] = []
        for resource_id in resource_ids:
            resource_segments = [
                segment["capacity"]
                for segment in segments
                if str(segment["capacity"]["resource_id"]) == resource_id
            ]
            overlapping_segments = [
                segment
                for segment in resource_segments
                if (
                    date.fromisoformat(str(segment["effective_from"])[:10]) <= end_date
                    and (
                        segment["effective_to"] is None
                        or date.fromisoformat(str(segment["effective_to"])[:10]) >= start_date
                    )
                )
            ]
            assigned_rows: list[dict[str, object]] = []
            for assignment in assignments:
                if assignment.resource_id != resource_id:
                    continue
                window_start, window_finish = activity_window(assignment.activity_id)
                if window_start is None or window_finish is None:
                    continue
                if window_finish < start_date or window_start > end_date:
                    continue
                assigned_rows.append({
                    "assignment_id": assignment.assignment_id,
                    "activity_id": assignment.activity_id,
                    "activity_start": window_start.isoformat(),
                    "activity_finish": window_finish.isoformat(),
                    "units": None if assignment.units is None else str(assignment.units),
                    "actual_units": None if assignment.actual_units is None else str(assignment.actual_units),
                    "remaining_units": None if assignment.remaining_units is None else str(assignment.remaining_units),
                    "units_per_time": None if assignment.units_per_time is None else str(assignment.units_per_time),
                    "units_per_time_period": assignment.units_per_time_period,
                })
            comparable = [
                row for row in assigned_rows
                if row["units_per_time"] is not None and row["units_per_time_period"]
            ]
            comparable_periods = {str(row["units_per_time_period"]) for row in comparable}
            segment_periods = {str(segment["unit_basis"]) for segment in overlapping_segments}
            availability: dict[str, object]
            if not overlapping_segments:
                availability = {
                    "status": "insufficient_data",
                    "reason": "RESOURCE_CAPACITY_SEGMENT_OUTSIDE_WINDOW",
                }
            elif not comparable:
                availability = {
                    "status": "insufficient_data",
                    "reason": "RESOURCE_UNITS_PER_TIME_MISSING",
                }
            elif not comparable_periods <= segment_periods:
                availability = {
                    "status": "insufficient_data",
                    "reason": "RESOURCE_UNITS_PERIOD_MISMATCH",
                    "assignment_periods": sorted(comparable_periods),
                    "capacity_periods": sorted(segment_periods),
                }
            else:
                assigned_units_per_time = sum(
                    Decimal(str(row["units_per_time"])) for row in comparable
                )
                period = sorted(comparable_periods)[0]
                capacities = [
                    Decimal(str(segment["max_units"]))
                    for segment in overlapping_segments
                    if str(segment["unit_basis"]) == period
                ]
                capacity_units_per_time = max(capacities) if capacities else None
                availability = {
                    "status": "available",
                    "period": period,
                    "assigned_units_per_time": str(assigned_units_per_time),
                    "capacity_units_per_time": (
                        None if capacity_units_per_time is None else str(capacity_units_per_time)
                    ),
                    "overallocated": (
                        None if capacity_units_per_time is None
                        else assigned_units_per_time > capacity_units_per_time
                    ),
                }
            entry: dict[str, object] = {
                "resource_id": resource_id,
                # Decimals in the capacity DTO are not JSON-persistable; the
                # runtime refuses a result it cannot store, so they travel as
                # strings exactly like the EVM tool reports them.
                "capacity_segments_in_window": [
                    _convert_decimals(segment) for segment in overlapping_segments
                ],
                "assigned_rows_in_window": assigned_rows,
                "assigned_row_count": len(assigned_rows),
                "availability": availability,
            }
            if resource_leveling_read is not None:
                logs_response = resource_leveling_read.leveling_log_service.list_logs(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    actor_user_id=context.subject_id,
                )
                entries = logs_response.get("logs") if isinstance(logs_response, Mapping) else []
                entry["latest_leveling_log"] = (
                    json.loads(json.dumps(entries[-1], default=str)) if entries else None
                )
            else:
                entry["latest_leveling_log"] = {
                    "status": "unavailable",
                    "reason": "AI_ACTION_AVAILABILITY_LEVELING_SERVICE_NOT_COMPOSED",
                }
            resources.append(entry)

        return {
            "contract_version": "ai-resource-availability.v1",
            "kind": "resource_availability",
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "window": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
            "resource_count": len(resources),
            "resources": resources,
            "provenance": {
                "snapshot_id": snapshot_id,
                "calculation_run_identity": facts.get("calculation_run_identity"),
                "capacity_source": "p6-resource-capacity-read-api",
                "demand_source": "p6-resource-assignment",
                "dates_source": "shared-scheduling-core",
            },
        }

    return AIActionToolDefinition(
        tool_name="resource.check_availability",
        action="read",
        resource_domain="resource",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Report resource availability over a requested period: canonical "
            "Max Units/Time capacity segments covering the window beside the "
            "canonical assignments whose activities fall in it, on the Shared "
            "Core dates. Overallocation is flagged only where both sides carry "
            "comparable units-per-time semantics; missing or mismatched units "
            "report an explicit insufficient-data reason. Nothing is re-leveled."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["start_date", "end_date"],
            "properties": {
                "resource_id": {"type": "string", "minLength": 1},
                "start_date": {"type": "string", "minLength": 10, "maxLength": 10},
                "end_date": {"type": "string", "minLength": 10, "maxLength": 10},
            },
        },
    )


__all__ = [
    "BaselineVarianceReadDependencies",
    "EarnedValueReadDependencies",
    "ResourceCapacityReadDependencies",
    "ResourceLevelingReadDependencies",
    "ScheduleHealthReadDependencies",
    "WBSReadDependencies",
    "build_analyze_schedule_health_tool",
    "build_check_resource_availability_tool",
    "build_baseline_variance_tool",
    "build_evm_summary_tool",
    "build_resource_capacity_tool",
    "build_resource_leveling_tool",
    "build_schedule_critical_path_tool",
    "build_wbs_tree_tool",
]
