from __future__ import annotations

"""AI action tool over the authenticated activity calendar assignment boundary.

Scheduling reads the calendar an activity points at, so a proposal that names a
missing activity, a missing calendar or a calendar without a stored definition
is refused before the executor starts rather than failing after approval.
"""

from typing import Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext
from .backend_p0.idempotency import fingerprint
from .backend_p0.models import BackendScope
from .p6_calendar_assignment_api import P6CalendarAssignmentAPI


def _revision(context: AIActionRuntimeContext) -> int:
    context.validate()
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("AI_ACTION_CALENDAR_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("AI_ACTION_CALENDAR_PROJECT_REVISION_INVALID")
    return revision


def build_activity_calendar_assign_tool(
    *,
    calendar_assignment_api: P6CalendarAssignmentAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real calendar assignment tool over the authenticated assignment API."""
    connection = getattr(transaction_manager, "connection", None)
    assignment_connection = getattr(
        calendar_assignment_api.assignment_repository, "connection", None
    )
    activity_connection = getattr(
        calendar_assignment_api.activity_repository, "connection", None
    )
    calendar_connection = getattr(
        calendar_assignment_api.calendar_repository, "connection", None
    )
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or assignment_connection is not connection
        or activity_connection is not connection
        or calendar_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError(
            "AI_ACTION_CALENDAR_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    required = ("activity_id", "calendar_id", "calendar_version")

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) != set(required):
            raise ValueError("ACTIVITY_CALENDAR_ASSIGN_PAYLOAD_INVALID")
        if any(
            not isinstance(payload.get(key), str) or not str(payload.get(key)).strip()
            for key in required
        ):
            raise ValueError("ACTIVITY_CALENDAR_ASSIGN_TEXT_FIELD_INVALID")
        return {key: str(payload[key]).strip() for key in required}

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        """Refuse an assignment the boundary would refuse after approval."""
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        activity_id = str(payload["activity_id"])
        if calendar_assignment_api.activity_repository.get(scope, activity_id) is None:
            raise AIActionRuntimeError("AI_ACTION_CALENDAR_ASSIGN_ACTIVITY_NOT_FOUND")
        master = calendar_assignment_api.calendar_repository.get(
            scope, str(payload["calendar_id"]), str(payload["calendar_version"])
        )
        if master is None:
            raise AIActionRuntimeError("AI_ACTION_CALENDAR_ASSIGN_CALENDAR_NOT_FOUND")
        if calendar_assignment_api.snapshot_repository.get(master) is None:
            raise AIActionRuntimeError(
                "AI_ACTION_CALENDAR_ASSIGN_CALENDAR_DEFINITION_MISSING"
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
            raise AIActionRuntimeError("AI_ACTION_CALENDAR_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        existing = calendar_assignment_api.assignment_repository.get_activity(
            scope, str(payload["activity_id"])
        )
        request_fingerprint = fingerprint({
            "operation": "activity.calendar.assign",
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
            mutation=lambda: calendar_assignment_api.assign(
                scope,
                activity_id=str(payload["activity_id"]),
                calendar_id=str(payload["calendar_id"]),
                calendar_version=str(payload["calendar_version"]),
                auth_context=auth,
                expected_revision=None if existing is None else existing.record_revision,
            ),
        )

    return AIActionToolDefinition(
        tool_name="activity.calendar.assign",
        action="update",
        resource_domain="activities",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to schedule an activity on a stored calendar version. "
            "The activity must exist and the calendar must already carry a stored "
            "definition, because a bare calendar master cannot schedule anything."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": list(required),
            "properties": {
                "activity_id": {"type": "string", "minLength": 1},
                "calendar_id": {"type": "string", "minLength": 1},
                "calendar_version": {"type": "string", "minLength": 1},
            },
        },
    )


__all__ = ["build_activity_calendar_assign_tool"]
