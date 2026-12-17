from __future__ import annotations

"""AI action tool for drafting change requests over the canonical change/claim API.

The tool is the roadmap capability ``draft_change_request``: create a typed,
structured change-request draft with its reason, its impact assumptions and its
source revision through ``ChangeClaimAPI``. The write is consequential, so it
waits for human approval; no natural-language message becomes a write or an
approval on its own, and the stored draft is read back after the write.

Unsupported claim semantics are refused with the supported list: the tool
records a draft, it never approves, rejects or executes a claim.
"""

import json
from datetime import datetime
from typing import Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext
from .change_claim_api import (
    P0_CHANGE_CLAIM_API_VERSION,
    ChangeClaimAPI,
    ChangeClaimCreateRequest,
    ChangeClaimReadRequest,
)
from .change_claims import ChangeClaimStatus, ChangeClaimType

SUPPORTED_CLAIM_TYPES = tuple(sorted(item.value for item in ChangeClaimType))
REQUIRED_DRAFT_FIELDS = ("reason", "impact", "source_revision")


def _require_text(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    return value.strip()


def build_draft_change_request_tool(
    *,
    change_claims: ChangeClaimAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build the change-request drafting tool over the authenticated claim API."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_PAYLOAD_INVALID")
        if set(payload) - {
            "resource_id", "resource_type", "payload", "evidence_refs",
            "occurred_at", "status",
        }:
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_PAYLOAD_INVALID")
        validated: dict[str, object] = {
            "resource_id": _require_text(
                payload.get("resource_id"), "AI_ACTION_CHANGE_DRAFT_ID_INVALID"
            ),
        }
        resource_type = payload.get("resource_type")
        if not isinstance(resource_type, str) or resource_type.strip() not in SUPPORTED_CLAIM_TYPES:
            # Explicit abstention with the supported list.
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_TYPE_UNSUPPORTED")
        validated["resource_type"] = resource_type.strip()
        status = payload.get("status", "draft")
        if status != "draft":
            # The tool drafts; approving or rejecting a claim is the domain
            # flow's decision, never a natural-language write.
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_STATUS_UNSUPPORTED")
        occurred_at = _require_text(payload.get("occurred_at"), "AI_ACTION_CHANGE_DRAFT_DATE_INVALID")
        try:
            moment = datetime.fromisoformat(occurred_at)
        except ValueError as exc:
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_DATE_INVALID") from exc
        if moment.tzinfo is None or moment.utcoffset() is None:
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_DATE_INVALID")
        validated["occurred_at"] = moment.isoformat()
        body = payload.get("payload")
        if not isinstance(body, Mapping):
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_BODY_INVALID")
        missing = []
        if not isinstance(body.get("reason"), str) or not str(body.get("reason")).strip():
            missing.append("reason")
        if "impact" not in body or body.get("impact") in (None, ""):
            missing.append("impact")
        if "source_revision" not in body or body.get("source_revision") in (None, ""):
            missing.append("source_revision")
        if missing:
            # A typed draft carries its reason, its impact assumptions and the
            # source revision it was estimated against.
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_FIELDS_MISSING:" + ",".join(missing))
        validated["payload"] = {
            str(key): value for key, value in body.items()
            if isinstance(key, str) and isinstance(value, (str, int, float, bool, type(None)))
        }
        evidence = payload.get("evidence_refs", [])
        if not isinstance(evidence, list) or any(
            not isinstance(item, str) or not item.strip() for item in evidence
        ):
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_EVIDENCE_INVALID")
        validated["evidence_refs"] = [item.strip() for item in evidence]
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
            raise AIActionRuntimeError("AI_ACTION_CHANGE_DRAFT_SCOPE_MISMATCH")
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        request = ChangeClaimCreateRequest(
            contract_version=P0_CHANGE_CLAIM_API_VERSION,
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            resource_id=str(payload["resource_id"]),
            revision=0,
            resource_type=ChangeClaimType(str(payload["resource_type"])),
            status=ChangeClaimStatus.DRAFT,
            actor_id=context.subject_id,
            occurred_at=datetime.fromisoformat(str(payload["occurred_at"])),
            payload=dict(payload["payload"]),
            evidence_refs=tuple(payload.get("evidence_refs", ())),
            expected_revision=0,
            idempotency_key=idempotency_key,
        )
        created = change_claims.create(request, auth_context=auth)
        stored = change_claims.get(
            ChangeClaimReadRequest(
                contract_version=P0_CHANGE_CLAIM_API_VERSION,
                tenant_id=context.tenant_id,
                project_id=context.project_id,
                resource_id=str(payload["resource_id"]),
            ),
            auth_context=auth,
        )
        return {
            "contract_version": "ai-change-draft.v1",
            "kind": "change_request_drafted",
            "draft": json.loads(json.dumps(created, default=str)),
            "read_back": json.loads(json.dumps(stored, default=str)),
            "provenance": {
                "service": "change-claim-api",
                "service_contract": P0_CHANGE_CLAIM_API_VERSION,
                "actor_id": context.subject_id,
                "source_revision": str(payload["payload"]["source_revision"]),
                "status": "draft",
            },
        }

    return AIActionToolDefinition(
        tool_name="change.draft_request",
        action="create",
        resource_domain="change",
        requires_human_approval=True,
        validate_payload=validate_payload,
        execute=execute,
        description=(
            "Create a structured change-request draft through the canonical "
            "change/claim API: a typed claim (change, variation, notice or "
            "claim) carrying its reason, impact assumptions and the source "
            "revision, with optional evidence references. The write waits for "
            "human approval and the stored draft is read back. The tool drafts "
            "only: approving or rejecting a claim is the domain flow's decision, "
            "and unsupported claim types or a non-draft status are refused."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["resource_id", "resource_type", "payload", "occurred_at"],
            "properties": {
                "resource_id": {"type": "string", "minLength": 1},
                "resource_type": {"type": "string", "enum": list(SUPPORTED_CLAIM_TYPES)},
                "status": {"type": "string", "enum": ["draft"]},
                "occurred_at": {"type": "string", "minLength": 1},
                "payload": {"type": "object"},
                "evidence_refs": {"type": "array", "items": {"type": "string", "minLength": 1}},
            },
        },
    )


__all__ = [
    "REQUIRED_DRAFT_FIELDS",
    "SUPPORTED_CLAIM_TYPES",
    "build_draft_change_request_tool",
]
