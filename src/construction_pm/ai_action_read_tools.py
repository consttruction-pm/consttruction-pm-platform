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

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext
from .backend_p0.models import BackendScope
from .p6_baseline_activity_repository import P6BaselineActivityRepository
from .p6_baseline_repository import P6BaselineRepository
from .p6_earned_value_read_model_api import P6EarnedValueReadModelAPI


@dataclass(frozen=True)
class EarnedValueReadDependencies:
    """Everything the EVM read tool needs beyond the shared idempotency store."""

    earned_value_read_api: P6EarnedValueReadModelAPI
    baseline_repository: P6BaselineRepository
    baseline_activity_repository: P6BaselineActivityRepository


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
                "performance_factor": {"type": ["string", "number"]},
            },
        },
    )


__all__ = [
    "EarnedValueReadDependencies",
    "build_evm_summary_tool",
]
