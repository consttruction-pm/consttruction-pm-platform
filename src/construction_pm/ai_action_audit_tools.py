"""Central audit history as an assistant capability, over the canonical CentralAuditAPI.

The assistant V1 minimum standard (#2125 §4) names ``audit.read`` as the read over the
append-only audit/event registers: "authorized history and execution evidence". The
canonical register is :class:`construction_pm.central_audit.CentralAuditAPI` over
``cubi_audit_event`` -- the same object ``GET /api/projects/{id}/audit`` serves and the
same rows the Administration Audit History view reads. This module binds that one id to
that one API, read-only, with the server-side session scope and the ``project.read``
grant the canonical service checks itself (``CentralAuditAPI.list_project``).

The register is append-only (a trigger rejects UPDATE/DELETE on the deployed engine) and
not project-revision scoped: the caller's revision is reported in provenance and never
used as a filter. The canonical read takes a single page limit and no filters, so the
tool exposes only ``limit`` and says so instead of inventing query parameters. A full page
is detected by asking the store for one row more than the caller wanted.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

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
from .central_audit import CentralAuditAPI, CentralAuditError

AUDIT_TOOL_NAMES = ("audit.read",)

AUDIT_TOOL_CONTRACT_VERSION = "ai-audit-history.v1"
CENTRAL_AUDIT_CONTRACT_VERSION = "cubi-central-audit.v1"
AUDIT_REGISTER = "cubi_audit_event"

DEFAULT_AUDIT_LIMIT = 50
MAX_AUDIT_LIMIT = 200

# One row more than asked for is the only truncation signal the canonical store gives.
_PAGE_PROBE_EXTRA = 1

_WRITE_WORDS = (
    "append",
    "clear",
    "create",
    "delete",
    "purge",
    "record",
    "remove",
    "update",
    "write",
)
_WRITE_SUFFIXES = ("_to", "_by")


@dataclass(frozen=True)
class AuditToolDependencies:
    """The canonical audit API, the authorization policy and the grant source.

    ``central_audit_api`` is the deployment's own :class:`CentralAuditAPI` object - the
    same instance the ``/api/projects/{id}/audit`` route is composed with - so this
    family adds no second register and no second authorization policy. ``project_access``
    is optional because a role-based policy answers accounts that carry their permissions
    directly; where a project membership store exists the grant is re-read on every call.
    """

    central_audit_api: CentralAuditAPI
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _now(dependencies: AuditToolDependencies) -> datetime:
    value = (
        dependencies.clock()
        if dependencies.clock is not None
        else datetime.now(timezone.utc)
    )
    if not isinstance(value, datetime):
        raise AIActionRuntimeError("AUDIT_TOOL_CLOCK_INVALID")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _auth_context(
    context: AIActionRuntimeContext, dependencies: AuditToolDependencies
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
    context: AIActionRuntimeContext, dependencies: AuditToolDependencies
) -> AuthorizationContext:
    """Server-side identity, membership and permission; the payload carries no scope."""

    context.validate()
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("AUDIT_TOOL_NOT_AUTHORIZED")
    return auth


def _checked_execution(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("AUDIT_TOOL_SCOPE_MISMATCH")


def _revision(context: AIActionRuntimeContext) -> int:
    raw = context.project_revision_id
    try:
        number = int(raw, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("AUDIT_PROJECT_REVISION_INVALID") from exc
    if number < 0 or str(number) != str(raw).strip():
        raise AIActionRuntimeError("AUDIT_PROJECT_REVISION_INVALID")
    return number


def _is_write_field(name: str) -> bool:
    lowered = name.lower()
    if lowered.endswith("_at"):
        return False
    return any(word in lowered for word in _WRITE_WORDS) or lowered.endswith(_WRITE_SUFFIXES)


def _refuse_unknown_fields(payload: object) -> Mapping[str, object]:
    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError("AUDIT_READ_PAYLOAD_INVALID")
    extra = sorted(set(payload) - {"limit"})
    if not extra:
        return payload
    write_shaped = [name for name in extra if _is_write_field(name)]
    if write_shaped:
        raise AIActionRuntimeError(
            "AUDIT_TOOL_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError("AUDIT_READ_PAYLOAD_INVALID:" + ",".join(extra))


def _limit(value: object) -> int:
    if value is None:
        return DEFAULT_AUDIT_LIMIT
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= MAX_AUDIT_LIMIT
    ):
        raise AIActionRuntimeError("AUDIT_LIMIT_INVALID")
    return value


def build_audit_read_tool(
    *,
    dependencies: AuditToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the project's append-only central audit register, newest first."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(payload)
        return {"limit": _limit(payload.get("limit"))}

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
        limit = int(payload["limit"])
        scope = BackendScope(auth.tenant_id, auth.project_id, _revision(context))
        provenance = {
            "service": "central-audit-api",
            "service_contract": CENTRAL_AUDIT_CONTRACT_VERSION,
            "tools_contract": AUDIT_TOOL_CONTRACT_VERSION,
            "source_register": AUDIT_REGISTER,
            "tenant_id": auth.tenant_id,
            "project_id": auth.project_id,
            "actor_id": auth.user_id,
            "caller_project_revision_id": context.project_revision_id,
            # Reported, never applied: the audit register has no project-revision column.
            "audit_register_is_revision_scoped": False,
            "idempotency_key": idempotency_key,
            "read_at": _now(dependencies).isoformat(),
        }
        try:
            listed = dependencies.central_audit_api.list_project(
                scope,
                auth_context=auth,
                limit=limit + _PAGE_PROBE_EXTRA,
            )
        except AuthorizationError as exc:
            return {
                "contract_version": AUDIT_TOOL_CONTRACT_VERSION,
                "kind": "project_audit_history",
                "status": "refused",
                "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
                "limit": limit,
                "count": 0,
                "truncated": False,
                "events": [],
                "refusal": {
                    "category": "authorization",
                    "code": str(exc) or "AUDIT_NOT_AUTHORIZED",
                    "retryable": False,
                },
                "provenance": provenance,
            }
        except CentralAuditError as exc:
            return {
                "contract_version": AUDIT_TOOL_CONTRACT_VERSION,
                "kind": "project_audit_history",
                "status": "refused",
                "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
                "limit": limit,
                "count": 0,
                "truncated": False,
                "events": [],
                "refusal": {
                    "category": "persistence",
                    "code": str(exc) or "AUDIT_REGISTER_UNREADABLE",
                    "retryable": True,
                },
                "provenance": provenance,
            }
        events = [dict(row) for row in listed]
        truncated = len(events) > limit
        events = events[:limit]
        return {
            "contract_version": AUDIT_TOOL_CONTRACT_VERSION,
            "kind": "project_audit_history",
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "limit": limit,
            "count": len(events),
            "truncated": truncated,
            "events": events,
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="audit.read",
        action="read",
        resource_domain="audit",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project's central audit register (cubi_audit_event), newest first: "
            "who did what, to which entity, with detail and time, up to a bounded page. "
            "This is the same append-only history GET /api/projects/{id}/audit serves; it "
            "never takes filters it does not have, and a full page is reported as "
            "truncated. Needs the project read permission."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_AUDIT_LIMIT,
                }
            },
        },
    )


def build_audit_tools(
    *,
    dependencies: AuditToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the audit history id over the one CentralAuditAPI."""

    return (
        build_audit_read_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


__all__ = [
    "AUDIT_REGISTER",
    "AUDIT_TOOL_CONTRACT_VERSION",
    "AUDIT_TOOL_NAMES",
    "AuditToolDependencies",
    "DEFAULT_AUDIT_LIMIT",
    "MAX_AUDIT_LIMIT",
    "build_audit_read_tool",
    "build_audit_tools",
]
