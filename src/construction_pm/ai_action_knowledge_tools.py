"""The CUBI knowledge base as an assistant capability, over the canonical KnowledgeAPI.

The 2026-12-19 remaining-work report names the gap this module closes: the knowledge
surface existed only behind ``/api/knowledge*`` and there was *"no code path from assistant
to knowledge or learning memory"*. The canonical service is
:class:`construction_pm.knowledge.api.KnowledgeAPI` -- the same object the knowledge HTTP
middleware mounts, over the deterministic (provider-free) retrieval in
:mod:`construction_pm.knowledge.search` -- so the assistant and the Knowledge window read
one corpus and cannot disagree about what CUBI knows.

Three ids, all ``action="read"`` on the ``knowledge.read`` grant the canonical service
itself checks (``KnowledgeAPI._require(principal, Permission.KNOWLEDGE_READ)``):

* ``knowledge.search`` -- ranked retrieval over the published Version 26 cards, the
  project's own knowledge entries and the assistant memory of this caller;
* ``knowledge.read`` -- one card, localized, with its publication state and source;
* ``knowledge.ask`` -- the grounded answer with citations, or an honest knowledge gap.

Nothing here re-implements retrieval, localization or the gap rules: the module turns the
trusted session scope into the same ``AssistantPrincipal`` the HTTP boundary builds from its
session, bounds the page, and refuses payloads that ask for more.

Two honesty notes the payload carries rather than hides. First, the corpus is not
project-revision scoped: the caller's revision is reported and never used as a filter,
because no knowledge table has a revision column. Second, ``knowledge.ask`` answers from a
read, but its gap path is how the assistant learns: it appends the caller's own
``knowledge_gap.last_question`` memory row and an ``assistant_knowledge_gap`` entry in the
knowledge audit table (``knowledge/assistant.py``, ``_gap``). Those are the assistant's
journals, never project data, and the result names what a call left behind.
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
from .knowledge.api import KnowledgeAPI
from .knowledge.assistant import AssistantPrincipal
from .knowledge.locales import canonical_locale
from .knowledge.model import MAX_SEARCH_RESULTS, KnowledgeError
from .knowledge.sqlite_store import SCHEMA_VERSION as KNOWLEDGE_SCHEMA_VERSION

KNOWLEDGE_TOOL_NAMES = ("knowledge.search", "knowledge.read", "knowledge.ask")

KNOWLEDGE_TOOL_CONTRACT_VERSION = "ai-knowledge-corpus.v1"
KNOWLEDGE_STORE_CONTRACT_VERSION = f"cubi-knowledge-store.v{KNOWLEDGE_SCHEMA_VERSION}"

# The canonical retrieval caps one page at MAX_SEARCH_RESULTS (50). The tool stops one
# short so a full page can always be named truncated by asking for the probe row, which is
# the only truncation signal the corpus gives.
_PAGE_PROBE_EXTRA = 1
DEFAULT_KNOWLEDGE_LIMIT = 10
MAX_KNOWLEDGE_TOOL_LIMIT = MAX_SEARCH_RESULTS - _PAGE_PROBE_EXTRA
MAX_KNOWLEDGE_QUERY_CHARS = 400
MAX_KNOWLEDGE_CARD_ID_CHARS = 128

# What the canonical assistant appends on its gap path. Reported in the payload, because a
# caller must be able to see what a read left behind.
GAP_MEMORY_KEY = "knowledge_gap.last_question"
GAP_AUDIT_ACTION = "assistant_knowledge_gap"

_SEARCH_FIELDS = ("query", "limit", "locale")
_CARD_FIELDS = ("card_id", "locale")
_ASK_FIELDS = ("question", "language")

_WRITE_WORDS = (
    "add",
    "create",
    "delete",
    "ingest",
    "publish",
    "purge",
    "record",
    "remove",
    "retire",
    "save",
    "translate",
    "update",
    "write",
)
_WRITE_SUFFIXES = ("_to", "_by")


@dataclass(frozen=True)
class KnowledgeToolDependencies:
    """The canonical knowledge API, the authorization policy and the grant source.

    ``knowledge_api`` is the deployment's own :class:`KnowledgeAPI` object -- the instance
    the ``/api/knowledge*`` middleware serves -- so this family adds no second corpus and
    no second policy. ``project_access`` is optional because a role-based session answers on
    its role tokens, exactly as the knowledge HTTP boundary does; where a project membership
    store exists the grant is re-read on every call, so a revoked collaborator loses the
    corpus with the project.
    """

    knowledge_api: KnowledgeAPI
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _now(dependencies: KnowledgeToolDependencies) -> datetime:
    value = (
        dependencies.clock()
        if dependencies.clock is not None
        else datetime.now(timezone.utc)
    )
    if not isinstance(value, datetime):
        raise AIActionRuntimeError("KNOWLEDGE_TOOL_CLOCK_INVALID")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _auth_context(
    context: AIActionRuntimeContext, dependencies: KnowledgeToolDependencies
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
    context: AIActionRuntimeContext, dependencies: KnowledgeToolDependencies
) -> AuthorizationContext:
    """Server-side identity, membership and the corpus permission; no scope in the payload."""

    context.validate()
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.KNOWLEDGE_READ):
        raise AIActionRuntimeError("KNOWLEDGE_TOOL_NOT_AUTHORIZED")
    return auth


def _principal(auth: AuthorizationContext) -> AssistantPrincipal:
    """The same principal the knowledge HTTP middleware builds from its session."""

    return AssistantPrincipal(
        user_id=auth.user_id, tenant_id=auth.tenant_id, roles=auth.roles
    )


def _checked_execution(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("KNOWLEDGE_TOOL_SCOPE_MISMATCH")


def _is_write_field(name: str) -> bool:
    lowered = name.lower()
    if lowered.endswith("_at"):
        return False
    return any(word in lowered for word in _WRITE_WORDS) or lowered.endswith(_WRITE_SUFFIXES)


def _refuse_unknown_fields(payload: object, allowed: tuple[str, ...]) -> Mapping[str, object]:
    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError("KNOWLEDGE_TOOL_PAYLOAD_INVALID")
    extra = sorted(set(payload) - set(allowed))
    if not extra:
        return payload
    write_shaped = [name for name in extra if _is_write_field(name)]
    if write_shaped:
        raise AIActionRuntimeError(
            "KNOWLEDGE_TOOL_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError("KNOWLEDGE_TOOL_PAYLOAD_INVALID:" + ",".join(extra))


def _text(value: object, *, field: str, max_chars: int) -> str:
    if isinstance(value, str) and value.strip():
        text = value.strip()
        if len(text) > max_chars:
            raise AIActionRuntimeError(f"KNOWLEDGE_TOOL_{field}_TOO_LONG")
        return text
    raise AIActionRuntimeError(f"KNOWLEDGE_TOOL_{field}_REQUIRED")


def _card_id(value: object) -> str:
    text = _text(value, field="CARD_ID", max_chars=MAX_KNOWLEDGE_CARD_ID_CHARS)
    if any(character.isspace() for character in text):
        raise AIActionRuntimeError("KNOWLEDGE_TOOL_CARD_ID_INVALID")
    return text


def _limit(value: object) -> int:
    if value is None:
        return DEFAULT_KNOWLEDGE_LIMIT
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= MAX_KNOWLEDGE_TOOL_LIMIT
    ):
        raise AIActionRuntimeError("KNOWLEDGE_TOOL_LIMIT_INVALID")
    return value


def _locale(value: object, *, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(f"KNOWLEDGE_TOOL_{field}_INVALID")
    resolved = canonical_locale(value, default=None)
    if resolved is None:
        raise AIActionRuntimeError(f"KNOWLEDGE_TOOL_{field}_INVALID")
    return resolved


def _provenance(
    auth: AuthorizationContext,
    context: AIActionRuntimeContext,
    dependencies: KnowledgeToolDependencies,
    idempotency_key: str,
) -> dict[str, object]:
    return {
        "service": "knowledge-api",
        "service_contract": KNOWLEDGE_STORE_CONTRACT_VERSION,
        "tools_contract": KNOWLEDGE_TOOL_CONTRACT_VERSION,
        "corpus_tiers": [
            "central_published_cards",
            "project_knowledge",
            "assistant_memory",
        ],
        "tenant_id": auth.tenant_id,
        "project_id": auth.project_id,
        "actor_id": auth.user_id,
        "caller_project_revision_id": context.project_revision_id,
        # Reported, never applied: no knowledge table carries a project revision.
        "knowledge_corpus_is_revision_scoped": False,
        "idempotency_key": idempotency_key,
        "read_at": _now(dependencies).isoformat(),
    }


def _refusal(exc: Exception) -> dict[str, object]:
    if isinstance(exc, AuthorizationError):
        return {
            "category": "authorization",
            "code": "KNOWLEDGE_TOOL_NOT_AUTHORIZED_BY_SERVICE",
            "service_message": str(exc),
            "retryable": False,
        }
    if isinstance(exc, KnowledgeError):
        return {
            "category": "knowledge",
            "code": str(exc) or "KNOWLEDGE_TOOL_CORPUS_UNREADABLE",
            "retryable": False,
        }
    return {
        "category": "persistence",
        "code": type(exc).__name__,
        "retryable": True,
    }


def _shell(
    kind: str,
    auth: AuthorizationContext,
    provenance: Mapping[str, object],
    refusal: dict[str, object],
    **extra: object,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "contract_version": KNOWLEDGE_TOOL_CONTRACT_VERSION,
        "kind": kind,
        "status": "refused",
        "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
        "refusal": refusal,
        "provenance": dict(provenance),
    }
    payload.update(extra)
    return payload


def build_knowledge_search_tool(
    *,
    dependencies: KnowledgeToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Search the CUBI knowledge base through the canonical KnowledgeAPI."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(payload, _SEARCH_FIELDS)
        return {
            "query": _text(payload.get("query"), field="QUERY", max_chars=MAX_KNOWLEDGE_QUERY_CHARS),
            "limit": _limit(payload.get("limit")),
            "locale": _locale(payload.get("locale"), field="LOCALE"),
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
        provenance = _provenance(auth, context, dependencies, idempotency_key)
        principal = _principal(auth)
        try:
            outcome = dependencies.knowledge_api.search(
                principal,
                str(payload["query"]),
                project_id=auth.project_id,
                # One row past the page is the only truncation signal the corpus gives.
                limit=min(limit + _PAGE_PROBE_EXTRA, MAX_SEARCH_RESULTS),
                locale=payload.get("locale") or None,
            )
        except (AuthorizationError, KnowledgeError) as exc:
            return _shell(
                "knowledge_search",
                auth,
                provenance,
                _refusal(exc),
                query=str(payload["query"]),
                limit=limit,
                count=0,
                truncated=False,
                insufficient_knowledge=True,
                hits=[],
            )
        hits = [dict(row) for row in outcome.get("hits") or ()]
        truncated = len(hits) > limit
        return {
            "contract_version": KNOWLEDGE_TOOL_CONTRACT_VERSION,
            "kind": "knowledge_search",
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "query": str(outcome.get("query") or payload["query"]),
            "query_locale": outcome.get("query_locale"),
            "response_locale": outcome.get("response_locale"),
            "limit": limit,
            "count": len(hits[:limit]),
            "truncated": truncated,
            "insufficient_knowledge": bool(outcome.get("insufficient_knowledge")),
            "hits": hits[:limit],
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="knowledge.search",
        action="read",
        resource_domain="knowledge",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Search CUBI's own engineering knowledge base for a phrase: the published "
            "Version 26 help cards, this project's knowledge entries and the assistant "
            "memory, ranked, each with its citation, source url and matched terms. Returns "
            "one bounded page and names a full page as truncated; an empty result says the "
            "corpus is insufficient rather than guessing. Needs the knowledge read grant."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": MAX_KNOWLEDGE_QUERY_CHARS},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_KNOWLEDGE_TOOL_LIMIT},
                "locale": {"type": "string"},
            },
            "required": ["query"],
        },
    )


def build_knowledge_read_tool(
    *,
    dependencies: KnowledgeToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read one knowledge card, localized, through the canonical KnowledgeAPI."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(payload, _CARD_FIELDS)
        return {
            "card_id": _card_id(payload.get("card_id")),
            "locale": _locale(payload.get("locale"), field="LOCALE"),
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
        card_id = str(payload["card_id"])
        provenance = _provenance(auth, context, dependencies, idempotency_key)
        principal = _principal(auth)
        try:
            card = dependencies.knowledge_api.get_card(
                principal, card_id, locale=payload.get("locale") or None
            )
        except (AuthorizationError, KnowledgeError) as exc:
            return _shell(
                "knowledge_card", auth, provenance, _refusal(exc), card_id=card_id
            )
        return {
            "contract_version": KNOWLEDGE_TOOL_CONTRACT_VERSION,
            "kind": "knowledge_card",
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "card_id": card_id,
            "card": dict(card),
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="knowledge.read",
        action="read",
        resource_domain="knowledge",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read one card from CUBI's engineering knowledge base by its card id: the "
            "localized title, summary, steps, warnings, limitations, relations, publication "
            "and translation state, and the official Version 26 source it cites. A card "
            "that is not published is refused to a reader, and an unknown card id says so. "
            "Needs the knowledge read grant."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "card_id": {"type": "string", "minLength": 1, "maxLength": MAX_KNOWLEDGE_CARD_ID_CHARS},
                "locale": {"type": "string"},
            },
            "required": ["card_id"],
        },
    )


def build_knowledge_ask_tool(
    *,
    dependencies: KnowledgeToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Answer from the knowledge corpus through the canonical deterministic assistant."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        payload = _refuse_unknown_fields(payload, _ASK_FIELDS)
        return {
            "question": _text(
                payload.get("question"), field="QUESTION", max_chars=MAX_KNOWLEDGE_QUERY_CHARS
            ),
            "language": _locale(payload.get("language"), field="LANGUAGE"),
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
        question = str(payload["question"])
        provenance = _provenance(auth, context, dependencies, idempotency_key)
        principal = _principal(auth)
        try:
            # ``training`` is the only mode this id takes. ``execute`` would drive the
            # project-creation workflow and ``guide`` stores step progress; both are
            # consequential writes and belong to the proposal-and-approval path, so the
            # assistant tool asks the canonical service the same way a reader would.
            answer = dependencies.knowledge_api.ask(
                principal,
                question,
                mode="training",
                project_id=auth.project_id,
                language=payload.get("language") or None,
            )
        except (AuthorizationError, KnowledgeError) as exc:
            return _shell(
                "knowledge_answer",
                auth,
                provenance,
                _refusal(exc),
                question=question,
                citations=[],
            )
        kind = str(answer.get("kind") or "")
        gap = kind == "knowledge_gap" or bool(answer.get("insufficient_knowledge"))
        return {
            "contract_version": KNOWLEDGE_TOOL_CONTRACT_VERSION,
            "kind": "knowledge_answer",
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "question": question,
            "mode": "training",
            "answer_kind": kind,
            "message": str(answer.get("message") or ""),
            "evidence_state": str(answer.get("evidence_state") or ""),
            "insufficient_knowledge": gap,
            "citations": [dict(row) for row in answer.get("citations") or ()],
            "card_ids": [str(row) for row in answer.get("card_ids") or ()],
            "steps": [str(row) for row in answer.get("steps") or ()],
            "warnings": [str(row) for row in answer.get("warnings") or ()],
            "limitations": [str(row) for row in answer.get("limitations") or ()],
            "language": answer.get("language"),
            "content_language": answer.get("content_language"),
            "fallback_used": bool(answer.get("fallback_used")),
            # Named, not hidden: the gap path is how the assistant learns. It appends the
            # caller's own memory and audit rows and touches no project data.
            "assistant_journal": {
                "written": gap,
                "memory_key": GAP_MEMORY_KEY if gap else None,
                "audit_action": GAP_AUDIT_ACTION if gap else None,
                "scope": "assistant learning journals only; no project table is written",
            },
            "refusal": None,
            "provenance": provenance,
        }

    return AIActionToolDefinition(
        tool_name="knowledge.ask",
        action="read",
        resource_domain="knowledge",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Ask CUBI's own deterministic knowledge assistant a question and get the "
            "grounded answer with its Version 26 citations, steps, warnings and evidence "
            "state. No external model is used. When the corpus cannot support an answer it "
            "reports a knowledge gap and records the question in the assistant's own "
            "learning journal, never in project data. Needs the knowledge read grant."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "question": {"type": "string", "minLength": 1, "maxLength": MAX_KNOWLEDGE_QUERY_CHARS},
                "language": {"type": "string"},
            },
            "required": ["question"],
        },
    )


def build_knowledge_tools(
    *,
    dependencies: KnowledgeToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the knowledge corpus ids over the one KnowledgeAPI."""

    return tuple(
        builder(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for builder in (
            build_knowledge_search_tool,
            build_knowledge_read_tool,
            build_knowledge_ask_tool,
        )
    )


__all__ = [
    "DEFAULT_KNOWLEDGE_LIMIT",
    "GAP_AUDIT_ACTION",
    "GAP_MEMORY_KEY",
    "KNOWLEDGE_STORE_CONTRACT_VERSION",
    "KNOWLEDGE_TOOL_CONTRACT_VERSION",
    "KNOWLEDGE_TOOL_NAMES",
    "MAX_KNOWLEDGE_CARD_ID_CHARS",
    "MAX_KNOWLEDGE_QUERY_CHARS",
    "MAX_KNOWLEDGE_TOOL_LIMIT",
    "KnowledgeToolDependencies",
    "build_knowledge_ask_tool",
    "build_knowledge_read_tool",
    "build_knowledge_search_tool",
    "build_knowledge_tools",
]
