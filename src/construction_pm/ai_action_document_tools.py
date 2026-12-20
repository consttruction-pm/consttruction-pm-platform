"""Work Products and Documents as assistant capabilities, over the canonical DocumentAPI.

Help v26 (P6 Professional User Guide, Ch. 7, "Adding and Assigning Work Products and
Documents") describes the project document library: records that carry a type/category,
title, status, deliverable flag, public/private location reference and WBS/activity
references. The assistant V1 minimum standard (#2125 §4 and gap G-10) names the three
missing tool ids for that surface: ``document.search``, ``document.read`` and
``document.version``, each citing the source document and its stored version.

All three tools call the one :class:`construction_pm.document_api.DocumentAPI` the
Documents window and the ``/api/projects/{id}/documents`` routes already serve, so an
assistant answer and a window read cannot disagree about a record. Scope comes from the
authenticated session context and is never read from the payload; the permission is the
``project.read`` grant the canonical service checks on every read (``DocumentApplicationService._check_permission``),
and the Gateway contract is bound to the same permission. Nothing here writes: the
object library is read-only for the assistant, and a payload naming a write field is
refused by name before any store is read.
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
from .document_api import DOCUMENT_API_VERSION, DocumentAPI
from .document_persistence import (
    DEFAULT_DOCUMENT_PAGE_SIZE,
    DOCUMENT_STATUSES,
    DOCUMENT_TYPES,
    MAX_DOCUMENT_SEARCH_LENGTH,
)

DOCUMENT_TOOL_NAMES = (
    "document.search",
    "document.read",
    "document.version",
)

DOCUMENT_TOOL_CONTRACT_VERSION = "ai-document-tools.v1"

#: The matching is the canonical library filter, which compares these two fields only.
DOCUMENT_SEARCH_FIELDS = ("document_id", "title")

RESOURCE_TYPES = tuple(sorted(DOCUMENT_TYPES))
STATUSES = tuple(sorted(DOCUMENT_STATUSES))

MAX_DOCUMENT_ID_CHARS = 200
MAX_DOCUMENT_TOOL_LIMIT = DEFAULT_DOCUMENT_PAGE_SIZE
DEFAULT_DOCUMENT_TOOL_LIMIT = 50

# One row more than the caller asked for is the only truncation signal the store gives.
_PAGE_PROBE_EXTRA = 1

_WRITE_WORDS = (
    "create",
    "update",
    "delete",
    "upload",
    "remove",
    "publish",
    "approve",
    "reject",
    "transition",
    "set_status",
    "write",
    "attach",
    "detach",
    "assign",
)
_WRITE_SUFFIXES = ("_to", "_by")


@dataclass(frozen=True)
class DocumentToolDependencies:
    """The canonical document API, the authorization policy and the grant source.

    ``document_api`` is the deployment's own :class:`DocumentAPI` object - the same
    instance the Documents window's routes are composed with - so this family adds no
    second store and no second authorization policy. ``project_access`` is optional
    because a role-based policy answers accounts that carry their permissions directly;
    where a project membership store exists the grant is re-read on every invoke.
    """

    document_api: DocumentAPI
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _now(dependencies: DocumentToolDependencies) -> datetime:
    value = (
        dependencies.clock()
        if dependencies.clock is not None
        else datetime.now(timezone.utc)
    )
    if not isinstance(value, datetime):
        raise AIActionRuntimeError("DOCUMENT_TOOL_CLOCK_INVALID")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _auth_context(
    context: AIActionRuntimeContext, dependencies: DocumentToolDependencies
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
    context: AIActionRuntimeContext, dependencies: DocumentToolDependencies
) -> AuthorizationContext:
    """Server-side identity, membership and permission; the payload carries no scope."""

    context.validate()
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("DOCUMENT_TOOL_NOT_AUTHORIZED")
    return auth


def _checked_execution(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("DOCUMENT_TOOL_SCOPE_MISMATCH")


def _is_write_field(name: str) -> bool:
    lowered = name.lower()
    if lowered.endswith("_at"):
        # A timestamp field is an unsupported filter, not a write verb.
        return False
    if any(word in lowered for word in _WRITE_WORDS):
        return True
    return lowered.endswith(_WRITE_SUFFIXES)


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
        raise AIActionRuntimeError(
            "DOCUMENT_TOOL_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError(f"{code}:" + ",".join(extra))


def _document_id(value: object, code: str = "DOCUMENT_TOOL_DOCUMENT_ID_INVALID") -> str:
    if not isinstance(value, str):
        raise AIActionRuntimeError(code)
    text = value.strip()
    if (
        not text
        or len(text) > MAX_DOCUMENT_ID_CHARS
        or any(ord(char) < 32 for char in text)
    ):
        raise AIActionRuntimeError(code)
    return text


def _search_text(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise AIActionRuntimeError("DOCUMENT_TOOL_SEARCH_INVALID")
    text = value.strip()
    if not text:
        raise AIActionRuntimeError("DOCUMENT_TOOL_SEARCH_INVALID")
    if len(text) > MAX_DOCUMENT_SEARCH_LENGTH:
        raise AIActionRuntimeError("DOCUMENT_TOOL_SEARCH_TOO_LONG")
    return text


def _resource_type(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or value.strip() not in RESOURCE_TYPES:
        raise AIActionRuntimeError(
            "DOCUMENT_TOOL_RESOURCE_TYPE_INVALID:" + "|".join(RESOURCE_TYPES)
        )
    return value.strip()


def _status(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or value.strip() not in STATUSES:
        raise AIActionRuntimeError(
            "DOCUMENT_TOOL_STATUS_INVALID:" + "|".join(STATUSES)
        )
    return value.strip()


def _deliverable(value: object) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise AIActionRuntimeError("DOCUMENT_TOOL_DELIVERABLE_INVALID")
    return value


def _limit(value: object) -> int:
    if value is None:
        return DEFAULT_DOCUMENT_TOOL_LIMIT
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= MAX_DOCUMENT_TOOL_LIMIT
    ):
        raise AIActionRuntimeError("DOCUMENT_TOOL_LIMIT_INVALID")
    return value


def _api_refusal(raw: object) -> dict[str, Any] | None:
    """The canonical API's refusal envelope, or ``None`` for a record answer."""

    if not isinstance(raw, Mapping):
        raise AIActionRuntimeError("DOCUMENT_TOOL_UNEXPECTED_RESPONSE")
    if "category" in raw and "code" in raw and not (
        "document_id" in raw or "documents" in raw or "versions" in raw
    ):
        return {
            "category": str(raw.get("category", "")),
            "code": str(raw.get("code", "")),
            "message": str(raw.get("message", "")),
            "retryable": bool(raw.get("retryable", False)),
        }
    return None


def _provenance(
    context: AIActionRuntimeContext,
    auth: AuthorizationContext,
    idempotency_key: str,
    dependencies: DocumentToolDependencies,
    service_contract: str,
    *,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "service": "document-api",
        "service_contract": service_contract,
        "tools_contract": DOCUMENT_TOOL_CONTRACT_VERSION,
        "tenant_id": auth.tenant_id,
        "project_id": auth.project_id,
        "actor_id": auth.user_id,
        "caller_project_revision_id": context.project_revision_id,
        # Reported, never applied: the document register has no project-revision column.
        "document_register_is_revision_scoped": False,
        "idempotency_key": idempotency_key,
        "read_at": _now(dependencies).isoformat(),
    }
    if extra:
        payload.update(extra)
    return payload


def build_document_search_tool(
    *,
    dependencies: DocumentToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Search the project's Work Products and Documents library, read-only."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(
            payload,
            ("search", "resource_type", "status", "deliverable", "limit"),
            "DOCUMENT_SEARCH_PAYLOAD_INVALID",
        )
        return {
            "search": _search_text(payload.get("search")),
            "resource_type": _resource_type(payload.get("resource_type")),
            "status": _status(payload.get("status")),
            "deliverable": _deliverable(payload.get("deliverable")),
            "limit": _limit(payload.get("limit")),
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
        limit = int(payload["limit"])
        query = {
            "search": payload["search"],
            "resource_type": payload["resource_type"],
            "status": payload["status"],
            "deliverable": payload["deliverable"],
            "limit": limit,
        }
        raw = dependencies.document_api.list(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            context=auth,
            resource_type=payload["resource_type"],
            status=payload["status"],
            search=payload["search"],
            deliverable=payload["deliverable"],
            limit=limit + _PAGE_PROBE_EXTRA,
        )
        refusal = _api_refusal(raw)
        service_contract = str(raw.get("contract_version") or DOCUMENT_API_VERSION)
        provenance = _provenance(
            context,
            auth,
            idempotency_key,
            dependencies,
            service_contract,
            extra={"search_matches": list(DOCUMENT_SEARCH_FIELDS)},
        )
        if refusal is not None:
            return {
                "contract_version": DOCUMENT_TOOL_CONTRACT_VERSION,
                "kind": "document_library",
                "status": "refused",
                "query": query,
                "count": 0,
                "truncated": False,
                "documents": [],
                "refusal": refusal,
                "provenance": provenance,
            }
        listed = raw.get("documents")
        if not isinstance(listed, (list, tuple)):
            raise AIActionRuntimeError("DOCUMENT_TOOL_UNEXPECTED_RESPONSE")
        documents = [dict(item) for item in listed if isinstance(item, Mapping)]
        truncated = len(documents) > limit
        documents = documents[:limit]
        return {
            "contract_version": DOCUMENT_TOOL_CONTRACT_VERSION,
            "kind": "document_library",
            "status": "read",
            "query": query,
            "count": len(documents),
            "truncated": truncated,
            "documents": documents,
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="document.search",
        action="read",
        resource_domain="document",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Search the project's Work Products and Documents register: returns matching "
            "document records (id, type, title, status, deliverable flag, revision, content "
            "hash) narrowed by type, status, deliverable or a title/id search term. The "
            "search is the canonical library filter over document id and title, not "
            "full-text content search. Read-only; needs the project read permission."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "search": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": MAX_DOCUMENT_SEARCH_LENGTH,
                },
                "resource_type": {"type": "string", "enum": list(RESOURCE_TYPES)},
                "status": {"type": "string", "enum": list(STATUSES)},
                "deliverable": {"type": "boolean"},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_DOCUMENT_TOOL_LIMIT,
                },
            },
        },
    )


def build_document_read_tool(
    *,
    dependencies: DocumentToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read one stored document record from the project's library, read-only."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(
            payload, ("document_id",), "DOCUMENT_READ_PAYLOAD_INVALID"
        )
        if "document_id" not in payload:
            raise AIActionRuntimeError("DOCUMENT_TOOL_DOCUMENT_ID_REQUIRED")
        return {"document_id": _document_id(payload["document_id"])}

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
        document_id = str(payload["document_id"])
        raw = dependencies.document_api.read(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            document_id=document_id,
            context=auth,
        )
        refusal = _api_refusal(raw)
        service_contract = str(raw.get("contract_version") or DOCUMENT_API_VERSION)
        provenance = _provenance(
            context, auth, idempotency_key, dependencies, service_contract
        )
        if refusal is not None:
            return {
                "contract_version": DOCUMENT_TOOL_CONTRACT_VERSION,
                "kind": "document_record",
                "status": "refused",
                "document_id": document_id,
                "document": None,
                "revision": None,
                "refusal": refusal,
                "provenance": provenance,
            }
        document = dict(raw)
        return {
            "contract_version": DOCUMENT_TOOL_CONTRACT_VERSION,
            "kind": "document_record",
            "status": "read",
            "document_id": document_id,
            "document": document,
            "revision": document.get("revision"),
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="document.read",
        action="read",
        resource_domain="document",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read one document record from the project's Work Products and Documents "
            "register: its title, resource type, status, deliverable flag, linked entity "
            "references, location reference, content hash and stored revision. A missing "
            "or foreign document is refused with the canonical document code. Read-only; "
            "needs the project read permission."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["document_id"],
            "properties": {
                "document_id": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": MAX_DOCUMENT_ID_CHARS,
                }
            },
        },
    )


def build_document_version_tool(
    *,
    dependencies: DocumentToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """List one document's immutable stored content versions, read-only."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(
            payload, ("document_id",), "DOCUMENT_VERSION_PAYLOAD_INVALID"
        )
        if "document_id" not in payload:
            raise AIActionRuntimeError("DOCUMENT_TOOL_DOCUMENT_ID_REQUIRED")
        return {"document_id": _document_id(payload["document_id"])}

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
        document_id = str(payload["document_id"])
        raw = dependencies.document_api.list_content_versions(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            document_id=document_id,
            context=auth,
        )
        refusal = _api_refusal(raw)
        service_contract = str(raw.get("contract_version") or DOCUMENT_API_VERSION)
        provenance = _provenance(
            context, auth, idempotency_key, dependencies, service_contract
        )
        if refusal is not None:
            return {
                "contract_version": DOCUMENT_TOOL_CONTRACT_VERSION,
                "kind": "document_versions",
                "status": "refused",
                "document_id": document_id,
                "version_count": 0,
                "latest_version": None,
                "versions": [],
                "refusal": refusal,
                "provenance": provenance,
            }
        listed = raw.get("versions")
        if not isinstance(listed, (list, tuple)):
            raise AIActionRuntimeError("DOCUMENT_TOOL_UNEXPECTED_RESPONSE")
        versions = [dict(item) for item in listed if isinstance(item, Mapping)]
        versions.sort(key=lambda row: (int(row.get("version") or 0),))
        return {
            "contract_version": DOCUMENT_TOOL_CONTRACT_VERSION,
            "kind": "document_versions",
            "status": "read",
            "document_id": document_id,
            "version_count": len(versions),
            "latest_version": versions[-1]["version"] if versions else None,
            "versions": versions,
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="document.version",
        action="read",
        resource_domain="document",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "List the immutable content versions stored for one document: each version's "
            "number, content hash, type, byte size, original filename, uploader, upload "
            "time and scan verdict. Versions are append-only, so an older version's hash "
            "never changes. Read-only; needs the project read permission."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["document_id"],
            "properties": {
                "document_id": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": MAX_DOCUMENT_ID_CHARS,
                }
            },
        },
    )


def build_document_tools(
    *,
    dependencies: DocumentToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the three Work Products and Documents ids over one DocumentAPI."""

    return (
        build_document_search_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_document_read_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_document_version_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


__all__ = [
    "DOCUMENT_SEARCH_FIELDS",
    "DOCUMENT_TOOL_CONTRACT_VERSION",
    "DOCUMENT_TOOL_NAMES",
    "DocumentToolDependencies",
    "MAX_DOCUMENT_TOOL_LIMIT",
    "RESOURCE_TYPES",
    "STATUSES",
    "build_document_read_tool",
    "build_document_search_tool",
    "build_document_tools",
    "build_document_version_tool",
]
