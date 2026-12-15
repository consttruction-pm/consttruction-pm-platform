from __future__ import annotations

"""AI action tool for logging field events over the canonical field operations API.

The tool is the roadmap capability ``log_field_event``: prepare and record a
field event — a daily log, an issue such as an equipment breakdown, an
observation, an inspection, a quality record such as an NCR, a safety record, a
punch item or a photo record — through ``FieldOperationAPI``. The write is
consequential, so it waits for human approval; the event type, the project
scope, the timezone-aware date and the evidence payload are validated before a
proposal exists, and the stored record is read back after the write.

Unsupported event semantics are refused with the supported list instead of
being approximated: this tool records what happened, it does not re-plan,
re-calculate or invent evidence.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext
from .field_operations import FieldOperationType
from .field_operations_api import (
    FieldOperationAPI,
    FieldOperationCreateRequest,
    FieldOperationReadRequest,
)

SUPPORTED_EVENT_TYPES = tuple(sorted(item.value for item in FieldOperationType))


def _require_text(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    return value.strip()


def build_log_field_event_tool(
    *,
    field_operations: FieldOperationAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build the field-event logging tool over the authenticated field API."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_PAYLOAD_INVALID")
        if set(payload) - {
            "operation_type", "occurred_at", "payload", "location_ref", "operation_id",
        }:
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_PAYLOAD_INVALID")
        event_type = payload.get("operation_type")
        if not isinstance(event_type, str) or event_type.strip() not in SUPPORTED_EVENT_TYPES:
            # Explicit abstention with the supported list: the roadmap requires
            # a named event type, not an approximate one.
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_TYPE_UNSUPPORTED")
        occurred_at = _require_text(payload.get("occurred_at"), "AI_ACTION_FIELD_EVENT_DATE_INVALID")
        try:
            moment = datetime.fromisoformat(occurred_at)
        except ValueError as exc:
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_DATE_INVALID") from exc
        if moment.tzinfo is None or moment.utcoffset() is None:
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_DATE_INVALID")
        details = payload.get("payload")
        if not isinstance(details, Mapping) or not details:
            # Evidence, not a bare label: an event without recorded facts is a
            # note, not a record.
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_EVIDENCE_REQUIRED")
        if not all(
            isinstance(key, str) and key.strip() and isinstance(value, (str, int, float, bool, type(None)))
            for key, value in details.items()
        ):
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_EVIDENCE_INVALID")
        validated: dict[str, object] = {
            "operation_type": event_type.strip(),
            "occurred_at": moment.isoformat(),
            "payload": {
                str(key): value for key, value in details.items()
            },
        }
        location_ref = payload.get("location_ref")
        if location_ref is not None:
            validated["location_ref"] = _require_text(
                location_ref, "AI_ACTION_FIELD_EVENT_LOCATION_INVALID"
            )
        operation_id = payload.get("operation_id")
        if operation_id is not None:
            validated["operation_id"] = _require_text(
                operation_id, "AI_ACTION_FIELD_EVENT_ID_INVALID"
            )
        return validated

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
            raise AIActionRuntimeError("AI_ACTION_FIELD_EVENT_SCOPE_MISMATCH")
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        operation_id = str(payload.get("operation_id") or f"fo-{idempotency_key.strip()[:16]}")
        request = FieldOperationCreateRequest(
            contract_version="field-operation.v1",
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            operation_id=operation_id,
            revision=0,
            operation_type=FieldOperationType(str(payload["operation_type"])),
            occurred_at=datetime.fromisoformat(str(payload["occurred_at"])),
            actor_id=context.subject_id,
            payload=dict(payload["payload"]),
            expected_revision=0,
            idempotency_key=idempotency_key,
            location_ref=payload.get("location_ref") or None,
        )
        created = field_operations.create(request, auth_context=auth)
        stored = field_operations.get(
            FieldOperationReadRequest(
                contract_version="field-operation.v1",
                tenant_id=context.tenant_id,
                project_id=context.project_id,
                operation_id=operation_id,
            ),
            auth_context=auth,
        )
        return {
            "contract_version": "ai-field-event.v1",
            "kind": "field_event_logged",
            "event": json.loads(json.dumps(created, default=str)),
            "read_back": json.loads(json.dumps(stored, default=str)),
            "provenance": {
                "service": "field-operation-api",
                "service_contract": "field-operation.v1",
                "actor_id": context.subject_id,
                "event_type": str(payload["operation_type"]),
                "occurred_at": str(payload["occurred_at"]),
            },
        }

    return AIActionToolDefinition(
        tool_name="field.log_event",
        action="create",
        resource_domain="field",
        requires_human_approval=True,
        validate_payload=validate_payload,
        execute=execute,
        description=(
            "Prepare and record a field event through the canonical field "
            "operations API: daily log, issue (such as an equipment breakdown), "
            "observation, inspection, quality (such as an NCR), safety, punch or "
            "photo. The event type, the project scope, the timezone-aware date "
            "and the evidence payload are validated first; the write waits for "
            "human approval and the stored record is read back. Unsupported "
            "event types are refused with the supported list."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["operation_type", "occurred_at", "payload"],
            "properties": {
                "operation_type": {
                    "type": "string",
                    "enum": list(SUPPORTED_EVENT_TYPES),
                },
                "occurred_at": {"type": "string", "minLength": 1},
                "payload": {"type": "object"},
                "location_ref": {"type": "string", "minLength": 1},
                "operation_id": {"type": "string", "minLength": 1},
            },
        },
    )


__all__ = [
    "SUPPORTED_EVENT_TYPES",
    "build_log_field_event_tool",
]
