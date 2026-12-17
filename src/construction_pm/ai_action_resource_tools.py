from __future__ import annotations

"""AI action tool over the authoritative resource assignment write boundary.

An assignment only means something when its activity and its resource both
exist in the same project, so every refusal the write API would raise inside
the executor is decided in ``validate_scope`` instead. The AI runtime wraps
execution in one transaction, so the AI path runs the assignment service
without a transaction boundary of its own.
"""

from contextlib import nullcontext
from decimal import Decimal, InvalidOperation
from typing import Mapping

from .activity_master_repository import ActivityMasterRepository
from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext, AuthorizationPolicy
from .backend_p0.idempotency import fingerprint
from .backend_p0.models import BackendScope
from .p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentRepository,
)
from .p6_resource_master_repository import P6ResourceRepository
from .p6_resource_write_api import P6ResourceWriteAPI

_DECIMAL_FIELDS = ("units", "planned_cost")
_OPTIONAL_TEXT_FIELDS = ("role_id", "unit", "currency", "note")


class _RuntimeOwnedTransactionManager:
    """Run a service inside the transaction the AI runtime already owns.

    The assignment service commits when its own boundary exits, which would end
    the runtime's transaction before the proposal outcome and audit rows are
    written and would leave a half-recorded proposal behind a committed write.
    """

    def transaction(self):
        return nullcontext()


def build_resource_assignment_write_api(
    *,
    assignment_repository: P6ResourceAssignmentRepository,
    period_service: P6ResourceAssignmentPeriodApplicationService,
    resource_repository: P6ResourceRepository,
    authorization_policy: AuthorizationPolicy,
) -> P6ResourceWriteAPI:
    """Compose the write API for the AI path, without a nested commit."""
    return P6ResourceWriteAPI(
        period_service,
        authorization_policy,
        resource_repository,
        assignment_service=P6ResourceAssignmentApplicationService(
            assignment_repository, _RuntimeOwnedTransactionManager()
        ),
    )


def _revision(context: AIActionRuntimeContext) -> int:
    context.validate()
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("AI_ACTION_RESOURCE_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("AI_ACTION_RESOURCE_PROJECT_REVISION_INVALID")
    return revision


def _optional_decimal(value: object, code: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(code)
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(code) from exc
    if not number.is_finite() or number < 0:
        raise ValueError(code)
    return str(number)


def _json_safe_value(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Mapping):
        return {key: _json_safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe_value(item) for item in value]
    return value


def _json_safe_result(value: Mapping[str, object]) -> dict[str, object]:
    """The proposal record is persisted as JSON, and the write API answers in Decimals."""
    return {key: _json_safe_value(item) for key, item in value.items()}


def build_resource_assignment_create_tool(
    *,
    resource_write_api: P6ResourceWriteAPI,
    activity_repository: ActivityMasterRepository,
    assignment_repository: P6ResourceAssignmentRepository,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real resource assignment create tool over the authenticated write API."""
    connection = getattr(transaction_manager, "connection", None)
    activity_connection = getattr(activity_repository, "connection", None)
    assignment_connection = getattr(assignment_repository, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    resource_connection = getattr(
        resource_write_api.resource_repository, "connection", None
    )
    if (
        connection is None
        or activity_connection is not connection
        or assignment_connection is not connection
        or idempotency_connection is not connection
        or resource_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_RESOURCE_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    allowed_keys = {
        "assignment_id",
        "activity_id",
        "resource_id",
        "role_id",
        "units",
        "planned_cost",
        "currency",
        "unit",
        "note",
    }

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or not set(payload).issubset(allowed_keys):
            raise ValueError("RESOURCE_ASSIGNMENT_PAYLOAD_INVALID")
        required = ("assignment_id", "activity_id", "resource_id")
        if any(key not in payload for key in required):
            raise ValueError("RESOURCE_ASSIGNMENT_REQUIRED_FIELD_MISSING")
        if any(
            not isinstance(payload.get(key), str) or not str(payload.get(key)).strip()
            for key in required
        ):
            raise ValueError("RESOURCE_ASSIGNMENT_TEXT_FIELD_INVALID")
        for key in _OPTIONAL_TEXT_FIELDS:
            value = payload.get(key)
            if value is not None and (
                not isinstance(value, str) or not str(value).strip()
            ):
                raise ValueError("RESOURCE_ASSIGNMENT_TEXT_FIELD_INVALID")
        normalized: dict[str, object] = {
            key: str(payload[key]).strip() for key in required
        }
        for key in _OPTIONAL_TEXT_FIELDS:
            value = payload.get(key)
            normalized[key] = None if value is None else str(value).strip()
        for key in _DECIMAL_FIELDS:
            normalized[key] = _optional_decimal(
                payload.get(key), "RESOURCE_ASSIGNMENT_DECIMAL_FIELD_INVALID"
            )
        return normalized

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        """Refuse an assignment the write API would reject after approval."""
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        activity_id = str(payload["activity_id"])
        if activity_repository.get(scope, activity_id) is None:
            raise AIActionRuntimeError("AI_ACTION_RESOURCE_ASSIGNMENT_ACTIVITY_NOT_FOUND")
        assignment_id = str(payload["assignment_id"])
        if assignment_repository.get(scope, assignment_id) is not None:
            raise AIActionRuntimeError("AI_ACTION_RESOURCE_ASSIGNMENT_ALREADY_EXISTS")
        resource = resource_write_api.resource_repository.get_any_revision(
            context.tenant_id, context.project_id, str(payload["resource_id"])
        )
        if resource is None:
            raise AIActionRuntimeError("AI_ACTION_RESOURCE_ASSIGNMENT_RESOURCE_NOT_FOUND")
        if not resource.is_active:
            raise AIActionRuntimeError("AI_ACTION_RESOURCE_ASSIGNMENT_RESOURCE_INACTIVE")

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
            raise AIActionRuntimeError("AI_ACTION_RESOURCE_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        assignment = P6ResourceAssignment(
            scope=scope,
            assignment_id=str(payload["assignment_id"]),
            activity_id=str(payload["activity_id"]),
            resource_id=str(payload["resource_id"]),
            role_id=payload.get("role_id"),
            units=None if payload.get("units") is None else Decimal(str(payload["units"])),
            planned_cost=(
                None
                if payload.get("planned_cost") is None
                else Decimal(str(payload["planned_cost"]))
            ),
            unit=payload.get("unit"),
            currency=payload.get("currency"),
            note=payload.get("note"),
        )
        request_fingerprint = fingerprint({
            "operation": "resource.assignment.create",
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
            mutation=lambda: _json_safe_result(
                resource_write_api.save_assignment(assignment, auth_context=auth)
            ),
        )

    return AIActionToolDefinition(
        tool_name="resource.assignment.create",
        action="create",
        resource_domain="resource_assignments",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to assign a resource to an activity. The activity, the "
            "resource dictionary entry and the assignment ID must all be real: a new "
            "assignment never overwrites an existing one, and an inactive resource is "
            "refused."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["assignment_id", "activity_id", "resource_id"],
            "properties": {
                "assignment_id": {"type": "string", "minLength": 1},
                "activity_id": {"type": "string", "minLength": 1},
                "resource_id": {"type": "string", "minLength": 1},
                "role_id": {"type": "string", "minLength": 1},
                "units": {"type": "string"},
                "planned_cost": {"type": "string"},
                "currency": {"type": "string", "minLength": 1},
                "unit": {"type": "string", "minLength": 1},
                "note": {"type": "string", "minLength": 1},
            },
        },
    )


__all__ = [
    "build_resource_assignment_create_tool",
    "build_resource_assignment_write_api",
]
