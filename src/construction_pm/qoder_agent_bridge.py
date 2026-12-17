"""CUBI's side of the reverse connection: tools that drive a Qoder Cloud Agent.

The CUBI assistant is the only caller. A user asks it to run something on their
own Qoder agent; the assistant proposes one of these tools, a human approves it,
and only then does the turn leave CUBI. Nothing here is a chatroom button and
nothing here is reachable from Qoder itself.

Three boundaries are enforced on every call:

* The Qoder Identity is derived from the authenticated CUBI subject, never from
  a payload. A model cannot name another user's Identity.
* A session id *is* accepted from a payload, so it is verified against the
  platform: the session's own ``identity_id`` must equal the caller's Identity
  before a turn is sent or a reply is read.
* The session calls run on an Identity-bound token, which the platform says
  "can act only as that Identity and cannot operate on another Identity's data".
  The token is minted for one call and never stored, logged, or returned.

The deployment credential reaches these tools only through
``qoder_cloud_agents.client_from_environment``. Without it there is no client,
these tools are never built, and the reverse direction stays switched off.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .qoder_cloud_agents import (
    MAX_EVENT_PAGE,
    MAX_MESSAGE_CHARS,
    QoderCloudAgentsClient,
    QoderCloudAgentsError,
)

QODER_AGENT_TOOL_NAMES = (
    "qoder.agent.session.start",
    "qoder.agent.turn.send",
    "qoder.agent.reply.read",
    "qoder.agent.connection.reconnect",
    "qoder.agent.connection.disconnect",
)

_SESSION_ID = {"type": "string", "minLength": 1, "maxLength": 128}
_TEMPLATE_ID = {"type": "string", "minLength": 1, "maxLength": 128}
_EVENT_ID = {"type": "string", "minLength": 1, "maxLength": 128}
_TITLE = {"type": "string", "maxLength": 200}
_MESSAGE = {"type": "string", "minLength": 1, "maxLength": MAX_MESSAGE_CHARS}


def _call(operation: Callable[[], Any]) -> Any:
    """Run one platform call and keep its stable code in the runtime's own error."""

    try:
        return operation()
    except QoderCloudAgentsError as exc:
        raise AIActionRuntimeError(exc.code) from exc


def _payload_of(payload: object, declared: frozenset[str]) -> Mapping[str, object]:
    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError("QODER_AGENT_PAYLOAD_INVALID")
    unexpected = sorted(set(payload) - declared)
    if unexpected:
        raise AIActionRuntimeError("QODER_AGENT_PAYLOAD_UNDECLARED:" + ",".join(unexpected))
    return payload


def _text(payload: Mapping[str, object], key: str, *, required: bool, max_len: int) -> str:
    value = payload.get(key)
    if value is None:
        if required:
            raise AIActionRuntimeError(f"QODER_AGENT_{key.upper()}_REQUIRED")
        return ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise AIActionRuntimeError(f"QODER_AGENT_{key.upper()}_INVALID")
    if len(value) > max_len:
        raise AIActionRuntimeError(f"QODER_AGENT_{key.upper()}_TOO_LONG")
    return value.strip()


def _limit(payload: Mapping[str, object]) -> int:
    value = payload.get("limit")
    if value is None:
        return 20
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_EVENT_PAGE:
        raise AIActionRuntimeError("QODER_AGENT_LIMIT_INVALID")
    return value


def _require_proposal_scope(
    proposal: AIActionProposal, context: AIActionRuntimeContext
) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("QODER_AGENT_SCOPE_MISMATCH")


def _scoped(
    client: QoderCloudAgentsClient, context: AIActionRuntimeContext
) -> tuple[str, QoderCloudAgentsClient]:
    """Resolve the caller's own Identity and a client bound to it."""

    context.validate()
    identity = _call(lambda: client.ensure_identity(context.subject_id))
    identity_id = str(identity["identity_id"])
    scoped, _token_id = _call(lambda: client.identity_client(identity_id))
    return identity_id, scoped


def _owned_session(
    client: QoderCloudAgentsClient, context: AIActionRuntimeContext, session_id: str
) -> tuple[str, QoderCloudAgentsClient]:
    identity_id, scoped = _scoped(client, context)
    session = _call(lambda: scoped.get_session(session_id))
    if session["identity_id"] != identity_id:
        raise AIActionRuntimeError("QODER_AGENT_SESSION_NOT_OWNED")
    return identity_id, scoped


def _tool(
    *,
    tool_name: str,
    action: str,
    description: str,
    input_schema: Mapping[str, object],
    validate_payload: Callable[[Mapping[str, object]], Mapping[str, object]],
    execute: Callable[..., Mapping[str, object]],
    requires_human_approval: bool,
    validate_scope: Callable[[Mapping[str, object], AIActionRuntimeContext], None] | None = None,
) -> AIActionToolDefinition:
    definition = AIActionToolDefinition(
        tool_name=tool_name,
        action=action,
        resource_domain="qoder_agent",
        requires_human_approval=requires_human_approval,
        validate_payload=validate_payload,
        execute=execute,
        description=description,
        input_schema=input_schema,
        validate_scope=validate_scope,
    )
    definition.validate()
    return definition


def build_qoder_agent_tools(
    client: QoderCloudAgentsClient,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the reverse-direction tools around one configured client."""

    if not isinstance(client, QoderCloudAgentsClient):
        raise AIActionRuntimeError("QODER_AGENT_CLIENT_REQUIRED")

    start_declared = frozenset({"title", "template_id"})

    def validate_start(payload: object) -> Mapping[str, object]:
        raw = _payload_of(payload, start_declared)
        return {
            "title": _text(raw, "title", required=False, max_len=200),
            "template_id": _text(raw, "template_id", required=False, max_len=128),
        }

    def execute_start(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _require_proposal_scope(proposal, context)
        identity_id, scoped = _scoped(client, context)
        started = _call(
            lambda: scoped.start_session(
                identity_id=identity_id,
                template_id=str(payload["template_id"]) or None,
                title=str(payload["title"]) or None,
                idempotency_key=idempotency_key,
            )
        )
        return {
            "identity_id": identity_id,
            "session_id": started["session_id"],
            "template_id": started["template_id"],
            "status": "started",
        }

    turn_declared = frozenset({"session_id", "text"})

    def validate_turn(payload: object) -> Mapping[str, object]:
        raw = _payload_of(payload, turn_declared)
        return {
            "session_id": _text(raw, "session_id", required=True, max_len=128),
            "text": _text(raw, "text", required=True, max_len=MAX_MESSAGE_CHARS),
        }

    def scope_turn(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        _owned_session(client, context, str(payload["session_id"]))

    def execute_turn(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _require_proposal_scope(proposal, context)
        session_id = str(payload["session_id"])
        identity_id, scoped = _owned_session(client, context, session_id)
        sent = _call(
            lambda: scoped.send_message(
                session_id=session_id,
                text=str(payload["text"]),
                idempotency_key=idempotency_key,
            )
        )
        return {
            "identity_id": identity_id,
            "session_id": sent["session_id"],
            "accepted": True,
            "event_id": sent["event_id"],
        }

    read_declared = frozenset({"session_id", "after_id", "limit"})

    def validate_read(payload: object) -> Mapping[str, object]:
        raw = _payload_of(payload, read_declared)
        return {
            "session_id": _text(raw, "session_id", required=True, max_len=128),
            "after_id": _text(raw, "after_id", required=False, max_len=128),
            "limit": _limit(raw),
        }

    def scope_read(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        _owned_session(client, context, str(payload["session_id"]))

    def execute_read(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _require_proposal_scope(proposal, context)
        session_id = str(payload["session_id"])
        identity_id, scoped = _owned_session(client, context, session_id)
        reply = _call(
            lambda: scoped.read_reply(
                session_id=session_id,
                after_id=str(payload["after_id"]) or None,
                limit=int(payload["limit"]),
            )
        )
        return {"identity_id": identity_id, **reply}

    connection_declared: frozenset[str] = frozenset()

    def validate_connection(payload: object) -> Mapping[str, object]:
        _payload_of(payload, connection_declared)
        return {}

    def execute_reconnect(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _require_proposal_scope(proposal, context)
        identity = _call(lambda: client.ensure_identity(context.subject_id))
        identity_id = str(identity["identity_id"])
        enabled = _call(lambda: client.enable_identity(identity_id))
        return {
            "identity_id": identity_id,
            "enabled": bool(enabled["enabled"]),
            "status": "reconnected",
        }

    def execute_disconnect(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _require_proposal_scope(proposal, context)
        identity = _call(lambda: client.ensure_identity(context.subject_id))
        identity_id = str(identity["identity_id"])
        disabled = _call(lambda: client.disable_identity(identity_id))
        return {
            "identity_id": identity_id,
            "enabled": bool(disabled["enabled"]),
            "status": "disconnected",
        }

    return (
        _tool(
            tool_name="qoder.agent.session.start",
            action="write",
            description=(
                "Start a Qoder Cloud Agent session for the signed-in CUBI user, on "
                "that user's own Forward Identity. Returns the session id; never "
                "returns a credential."
            ),
            input_schema={
                "type": "object",
                "additionalProperties": False,
                "properties": {"title": _TITLE, "template_id": _TEMPLATE_ID},
            },
            validate_payload=validate_start,
            execute=execute_start,
            requires_human_approval=True,
        ),
        _tool(
            tool_name="qoder.agent.turn.send",
            action="write",
            description=(
                "Send one user message to a Qoder Cloud Agent session that belongs "
                "to the signed-in CUBI user. The session's ownership is verified "
                "before anything is sent."
            ),
            input_schema={
                "type": "object",
                "additionalProperties": False,
                "required": ["session_id", "text"],
                "properties": {"session_id": _SESSION_ID, "text": _MESSAGE},
            },
            validate_payload=validate_turn,
            execute=execute_turn,
            requires_human_approval=True,
            validate_scope=scope_turn,
        ),
        _tool(
            tool_name="qoder.agent.reply.read",
            action="read",
            description=(
                "Read one page of a Qoder Cloud Agent session's public events: "
                "agent messages, the idle signal, and any session error. Reads "
                "once and never waits for a turn."
            ),
            input_schema={
                "type": "object",
                "additionalProperties": False,
                "required": ["session_id"],
                "properties": {
                    "session_id": _SESSION_ID,
                    "after_id": _EVENT_ID,
                    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_EVENT_PAGE},
                },
            },
            validate_payload=validate_read,
            execute=execute_read,
            requires_human_approval=False,
            validate_scope=scope_read,
        ),
        _tool(
            tool_name="qoder.agent.connection.reconnect",
            action="write",
            description=(
                "Re-enable the signed-in CUBI user's Qoder Identity so new "
                "execution requests and new turns are accepted again."
            ),
            input_schema={"type": "object", "additionalProperties": False, "properties": {}},
            validate_payload=validate_connection,
            execute=execute_reconnect,
            requires_human_approval=True,
        ),
        _tool(
            tool_name="qoder.agent.connection.disconnect",
            action="write",
            description=(
                "Disable the signed-in CUBI user's Qoder Identity. The platform "
                "then accepts no new execution request for it."
            ),
            input_schema={"type": "object", "additionalProperties": False, "properties": {}},
            validate_payload=validate_connection,
            execute=execute_disconnect,
            requires_human_approval=True,
        ),
    )


__all__ = ["QODER_AGENT_TOOL_NAMES", "build_qoder_agent_tools"]
