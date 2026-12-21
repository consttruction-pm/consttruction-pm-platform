from __future__ import annotations

"""AI action tools over the authoritative baseline capture boundary.

A baseline is only meaningful when its rows come from the calculated schedule,
so this tool never assembles rows itself: it proposes the capture and lets
``P6BaselineCaptureAPI`` evaluate the newest published snapshot and write the
baseline and its activity rows in one transaction.
"""

import sqlite3
from datetime import datetime
from typing import Callable, Mapping

from .ai_action_activity_tools import (
    AIActionExecutionIdempotencyStore,
    PostgresAIActionExecutionIdempotencyStore,
    SQLiteAIActionExecutionIdempotencyStore,
)
from .ai_action_boundary import AIActionProposal, AIToolPermissionAdapter
from .ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
    PostgresAIActionRuntimeStore,
    SQLiteAIActionRuntimeStore,
)
from .application.authorization import AuthorizationContext
from .backend_p0.idempotency import fingerprint
from .backend_p0.models import BackendScope
from .p6_baseline_capture import BASELINE_CAPTURE_BASELINE_TYPES
from .p6_baseline_capture_api import P6BaselineCaptureAPI
from .scheduling.evm_source import (
    EVM_TECHNIQUES,
)


def _revision(context: AIActionRuntimeContext) -> int:
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("AI_ACTION_BASELINE_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("AI_ACTION_BASELINE_PROJECT_REVISION_INVALID")
    return revision


def _auth_context(context: AIActionRuntimeContext) -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
    )


def build_baseline_capture_tool(
    *,
    baseline_capture_api: P6BaselineCaptureAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real baseline capture tool over the authoritative capture API.

    The capture service, the idempotency store and the AI proposal/audit store
    must share one connection, otherwise the baseline rows and the AI execution
    record could not commit or roll back together.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(
        baseline_capture_api.service.baseline_repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or repository_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError("AI_ACTION_BASELINE_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    allowed_keys = {
        "baseline_id",
        "name",
        "baseline_type",
        "notes",
        "currency",
        "earned_value_technique",
    }

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or not set(payload).issubset(allowed_keys):
            raise ValueError("BASELINE_CAPTURE_PAYLOAD_INVALID")
        for key in ("baseline_id", "name"):
            value = payload.get(key)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError("BASELINE_CAPTURE_TEXT_FIELD_INVALID")
        baseline_type = payload.get("baseline_type", "USER_SELECTED")
        if baseline_type not in BASELINE_CAPTURE_BASELINE_TYPES:
            raise ValueError("BASELINE_CAPTURE_TYPE_INVALID")
        # A proposal that names no technique is not a proposal that chose Activity Percent
        # Complete: the key is left out so the capture stamps the Admin, Preferences Earned
        # Value tab's stored technique instead (ch. 12 printed p. 7, ch. 14 printed p. 57).
        technique = payload.get("earned_value_technique")
        if technique is not None and technique not in EVM_TECHNIQUES:
            raise ValueError("BASELINE_CAPTURE_EARNED_VALUE_TECHNIQUE_INVALID")
        result: dict[str, object] = {
            "baseline_id": payload["baseline_id"],
            "name": payload["name"],
            "baseline_type": baseline_type,
        }
        if technique is not None:
            result["earned_value_technique"] = technique
        for key in ("notes", "currency"):
            if key not in payload:
                continue
            value = payload[key]
            if value is not None and (
                not isinstance(value, str) or not value.strip() or value != value.strip()
            ):
                raise ValueError("BASELINE_CAPTURE_TEXT_FIELD_INVALID")
            result[key] = value
        return result

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        """Refuse a capture the authoritative boundary would refuse anyway.

        Both checks run before the executor starts, so a proposal that cannot
        succeed is rejected instead of ending as an uncertain execution.
        """
        context.validate()
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        service = baseline_capture_api.service
        if service.baseline_repository.get(scope, str(payload["baseline_id"])) is not None:
            raise AIActionRuntimeError("AI_ACTION_BASELINE_ALREADY_EXISTS")
        if service.schedule_source.latest_schedule(
            scope, auth_context=_auth_context(context)
        ) is None:
            raise AIActionRuntimeError("AI_ACTION_BASELINE_SCHEDULE_SNAPSHOT_MISSING")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_BASELINE_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = _auth_context(context)
        request_fingerprint = fingerprint({
            "operation": "baseline.capture",
            "tenant_id": context.tenant_id,
            "project_id": context.project_id,
            "project_revision_id": context.project_revision_id,
            "payload": dict(payload),
        })

        return idempotency_store.execute(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            tool_name=proposal.tool_name,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            mutation=lambda: baseline_capture_api.capture(
                scope,
                baseline_id=str(payload["baseline_id"]),
                name=str(payload["name"]),
                expected_revision=revision,
                auth_context=auth,
                baseline_type=str(payload["baseline_type"]),
                notes=payload.get("notes"),
                currency=payload.get("currency"),
                earned_value_technique=payload.get("earned_value_technique"),
            ),
        )

    return AIActionToolDefinition(
        tool_name="baseline.capture",
        action="create",
        resource_domain="baselines",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to capture the project's newest calculated schedule as an "
            "immutable baseline. The user must provide the baseline ID and name; the "
            "baseline type, notes, currency and earned value technique are optional and "
            "must never be invented."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["baseline_id", "name"],
            "properties": {
                "baseline_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The exact baseline ID supplied or confirmed by the user.",
                },
                "name": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The baseline name supplied or confirmed by the user.",
                },
                "baseline_type": {
                    "type": "string",
                    "enum": ["PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"],
                    "description": "The baseline type supplied or confirmed by the user.",
                },
                "notes": {
                    "type": "string",
                    "description": "Optional notes stored with the baseline.",
                },
                "currency": {
                    "type": "string",
                    "description": (
                        "Optional currency for the budgeted cost rollup. Required when the "
                        "project's cost rows carry no single currency."
                    ),
                },
                "earned_value_technique": {
                    "type": "string",
                    "description": "The earned value technique for the captured rows.",
                },
            },
        },
    )


def build_baseline_capture_runtime(
    *,
    baseline_capture_api: P6BaselineCaptureAPI,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
) -> AIActionRuntime:
    """Compose the baseline capture tool only when real dependencies are supplied."""
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(
        baseline_capture_api.service.baseline_repository, "connection", None
    )
    if connection is None or repository_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_BASELINE_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    if isinstance(connection, sqlite3.Connection):
        runtime_store = SQLiteAIActionRuntimeStore(connection)
        idempotency_store = SQLiteAIActionExecutionIdempotencyStore(connection)
    else:
        runtime_store = PostgresAIActionRuntimeStore(connection)
        idempotency_store = PostgresAIActionExecutionIdempotencyStore(connection)

    tool = build_baseline_capture_tool(
        baseline_capture_api=baseline_capture_api,
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    return AIActionRuntime(
        store=runtime_store,
        permission_adapter=permission_adapter,
        audit_sink=runtime_store,
        tools=(tool,),
        clock=clock,
        transaction_manager=transaction_manager,
    )


__all__ = [
    "build_baseline_capture_tool",
    "build_baseline_capture_runtime",
]
