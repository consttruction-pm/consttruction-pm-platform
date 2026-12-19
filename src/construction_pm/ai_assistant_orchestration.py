from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Mapping

from .ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionStoredProposal,
)
from .intelligence.language import ASSISTANT_LANGUAGES, resolve_request


MAX_ASSISTANT_MESSAGE_CHARS = 6_000
MAX_ASSISTANT_REPLY_CHARS = 4_000
MAX_TOOL_PAYLOAD_BYTES = 64_000
_LANGUAGE_TAG = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
_COMMAND_PATTERN = re.compile(r"^/([a-z][a-z0-9_.-]+)(?:\s+(\{.*\}))?$", re.IGNORECASE | re.DOTALL)


def is_valid_language_tag(value: object) -> bool:
    return isinstance(value, str) and _LANGUAGE_TAG.fullmatch(value.strip()) is not None


def _registry_language(language: object) -> str:
    """The engine's fallback language for a request the sentence leaves undecided.

    A client sends a UI locale such as ``fa-IR`` or ``pt-BR``; the engine's default
    must be one of the ten languages it understands, or detection would report the
    request unsupported. The sentence always wins when it carries its own language:
    this value only breaks a tie.
    """

    candidate = str(language or "").strip().lower()
    if candidate in ASSISTANT_LANGUAGES:
        return candidate
    base = candidate.split("-")[0]
    return base if base in ASSISTANT_LANGUAGES else "en"


def _render_answer(command_name: str, result: Mapping[str, object] | None) -> str:
    """Render a read result as the assistant's reply text.

    The structured payload travels with the turn untouched; this string only
    has to be readable, so an oversized measurement is truncated rather than
    dropped.
    """
    if not isinstance(result, Mapping):
        return f"{command_name} returned no data."
    try:
        body = json.dumps(
            dict(result), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
    except (TypeError, ValueError, RecursionError):
        return f"{command_name} returned data that could not be rendered."
    # The reply limit is a client-facing contract, so the rendered message is
    # clipped to fit it rather than cut at the payload boundary.
    message = f"{command_name}: {body}"
    if len(message) > MAX_ASSISTANT_REPLY_CHARS:
        message = message[: MAX_ASSISTANT_REPLY_CHARS - 3] + "..."
    return message


class AIAssistantProviderError(RuntimeError):
    """Safe, stable error code for orchestration failures."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class AIAssistantTurnResult:
    kind: str
    message: str
    proposal: AIActionStoredProposal | None = None
    # The command the turn was understood as, and the payload its own schema and
    # validator accepted. Carrying them here is what lets one turn be understood
    # once: the orchestrator executes these values instead of re-parsing the
    # user's sentence, so a natural-language request and a structured command
    # reach ``propose`` through the same validated path.
    command_name: str | None = None
    payload: Mapping[str, object] | None = None
    # The language engine's reason when a request could not become a command:
    # NO_MATCH, AMBIGUOUS, MISSING_PARAMETERS, INVALID_PARAMETER or
    # NO_REGISTERED_COMMANDS. A client needs the reason, not only the sentence,
    # to decide whether to ask for a value or to offer the competing commands.
    code: str | None = None
    # The language the reply is written in, which is the language the request was
    # written in unless the client asked otherwise. A client that renders the
    # assistant's sentence cannot know its direction from its own UI setting alone.
    language: str | None = None


class DeterministicCommandParser:
    """Provider-free command parser. Accepts structured commands and returns validated actions."""

    def __init__(self, action_runtime: AIActionRuntime) -> None:
        self._action_runtime = action_runtime

    def parse(
        self,
        *,
        user_message: str,
        language: str,
        allow_mutations: bool = True,
        session_project: str | None = None,
    ) -> AIAssistantTurnResult:
        """Parse user message and return a turn result."""
        message = user_message.strip()
        if not message:
            return AIAssistantTurnResult(
                kind="clarification",
                message="Empty message. Please provide a command or question.",
            )

        # Try structured command format: /command.name {json}
        match = _COMMAND_PATTERN.match(message)
        if match:
            command_name = match.group(1).lower()
            payload_str = match.group(2)

            if command_name not in self._action_runtime.tools:
                return AIAssistantTurnResult(
                    kind="clarification",
                    message=f"Unknown command: {command_name}. Available commands: {', '.join(self._action_runtime.tools.keys())}",
                )

            # A read carries no mutation, so a read-only session may still ask it.
            definition = self._action_runtime.tools[command_name]
            if not allow_mutations and definition.requires_human_approval:
                return AIAssistantTurnResult(
                    kind="clarification",
                    message="Mutations not allowed in this context.",
                )

            # Parse payload
            if payload_str:
                try:
                    payload = json.loads(payload_str)
                except json.JSONDecodeError as exc:
                    return AIAssistantTurnResult(
                        kind="clarification",
                        message=f"Invalid JSON payload: {exc}",
                    )
            else:
                payload = {}

            if not isinstance(payload, Mapping):
                return AIAssistantTurnResult(
                    kind="clarification",
                    message="Payload must be a JSON object.",
                )

            # Validate payload size
            try:
                serialized = json.dumps(dict(payload), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            except (TypeError, ValueError, RecursionError) as exc:
                return AIAssistantTurnResult(
                    kind="clarification",
                    message=f"Invalid payload: {exc}",
                )
            if len(serialized.encode("utf-8")) > MAX_TOOL_PAYLOAD_BYTES:
                return AIAssistantTurnResult(
                    kind="clarification",
                    message="Payload too large.",
                )

            # Return the parsed request (the orchestrator creates the record).
            return AIAssistantTurnResult(
                kind="action_proposal" if definition.requires_human_approval else "query",
                message=(
                    f"Command {command_name} parsed. Awaiting approval."
                    if definition.requires_human_approval
                    else f"Command {command_name} parsed. Reading project data."
                ),
                proposal=None,  # Orchestrator creates the record
                command_name=command_name,
                payload=payload,
            )

        # No structured command: understand the sentence against the live registry.
        return self._understand(
            message=message,
            language=language,
            allow_mutations=allow_mutations,
            session_project=session_project,
        )

    def _understand(
        self,
        *,
        message: str,
        language: str,
        allow_mutations: bool,
        session_project: str | None,
    ) -> AIAssistantTurnResult:
        """Turn written language into a registered command, or into a clarification.

        The registry the runtime was given is the only source of what exists, and the
        tool's own ``input_schema`` and ``validate_payload`` are the only source of
        what a call needs. So an understood request arrives here already constrained
        to commands the caller can actually run: nothing is invented, and a request
        the registry cannot answer comes back in the language it was written in.
        """

        resolution = resolve_request(
            message,
            tools=self._action_runtime.tools,
            language=_registry_language(language),
            allow_mutations=allow_mutations,
            session_project=session_project,
        )
        if resolution.status != "resolved" or resolution.command is None:
            return AIAssistantTurnResult(
                kind="clarification",
                message=resolution.reply,
                code=resolution.code,
                language=resolution.language,
            )

        command_name = resolution.command.command_name
        payload = dict(resolution.command.payload)
        definition = self._action_runtime.tools[command_name]
        return AIAssistantTurnResult(
            kind="action_proposal" if definition.requires_human_approval else "query",
            message=(
                f"Command {command_name} parsed. Awaiting approval."
                if definition.requires_human_approval
                else f"Command {command_name} parsed. Reading project data."
            ),
            proposal=None,  # Orchestrator creates the record
            command_name=command_name,
            payload=payload,
            language=resolution.language,
        )


class AIAssistantTurnOrchestrator:
    """Turns one user request into a reply or a validated action proposal. Provider-free."""

    def __init__(
        self,
        *,
        action_runtime: AIActionRuntime,
    ) -> None:
        self._parser = DeterministicCommandParser(action_runtime)
        self._action_runtime = action_runtime

    def turn(
        self,
        context: AIActionRuntimeContext,
        *,
        user_message: str,
        language: str,
        history: tuple[Mapping[str, str], ...] = (),
        allow_mutations: bool = True,
    ) -> AIAssistantTurnResult:
        context.validate()
        if (
            not isinstance(user_message, str)
            or not 1 <= len(user_message.strip()) <= MAX_ASSISTANT_MESSAGE_CHARS
            or not is_valid_language_tag(language)
            or len(language) > 64
        ):
            raise AIAssistantProviderError("AI_ASSISTANT_REQUEST_INVALID")

        # Parse the command
        parse_result = self._parser.parse(
            user_message=user_message,
            language=language,
            allow_mutations=allow_mutations,
            session_project=context.project_id,
        )

        # If the turn needs no record, return the parse result directly
        if parse_result.kind not in {"action_proposal", "query"}:
            return parse_result

        # The parser already resolved this turn into a command and a payload its
        # schema accepted; re-reading the user's sentence here would be a second
        # interpretation of one request.
        command_name = parse_result.command_name
        payload = parse_result.payload
        if command_name is None or payload is None:
            raise AIAssistantProviderError("AI_ASSISTANT_REQUEST_INVALID")

        # Validate tool exists
        definition = self._action_runtime.tools.get(command_name)
        if definition is None:
            raise AIAssistantProviderError("AI_ASSISTANT_TOOL_NOT_REGISTERED")

        if not definition.requires_human_approval:
            return self._answer(
                context,
                command_name=command_name,
                payload=payload,
                language=parse_result.language,
            )

        # Create the proposal
        try:
            proposal = self._action_runtime.propose(
                context,
                tool_name=command_name,
                payload=payload,
                evidence_refs=(),
            )
        except AIActionRuntimeError as exc:
            if str(exc) in {"AI_ACTION_TOOL_NOT_REGISTERED", "AI_ACTION_TOOL_PAYLOAD_INVALID"}:
                raise AIAssistantProviderError("AI_ASSISTANT_PROPOSAL_INVALID") from exc
            raise

        if proposal.status != "proposed" or not proposal.proposal.requires_human_approval:
            raise AIAssistantProviderError("AI_ASSISTANT_ACTION_APPROVAL_POLICY_INVALID")

        return AIAssistantTurnResult(
            kind="action_proposal",
            message=f"Command {command_name} parsed. Awaiting approval.",
            proposal=proposal,
            command_name=command_name,
            payload=payload,
            language=parse_result.language,
        )

    def _answer(
        self,
        context: AIActionRuntimeContext,
        *,
        command_name: str,
        payload: Mapping[str, object],
        language: str | None = None,
    ) -> AIAssistantTurnResult:
        """Answer a read command in one turn, still through grant checks and audit.

        A read is registered with ``requires_human_approval=False``, so the
        runtime approves it while creating the record. The record is what makes
        the answer attributable: the same permission adapter and audit sink
        that guard a write guard a query, and revoking a subject's grant
        silences the measurement too.
        """
        try:
            proposal = self._action_runtime.propose(
                context,
                tool_name=command_name,
                payload=payload,
                evidence_refs=(),
            )
        except AIActionRuntimeError as exc:
            if str(exc) in {"AI_ACTION_TOOL_NOT_REGISTERED", "AI_ACTION_TOOL_PAYLOAD_INVALID"}:
                raise AIAssistantProviderError("AI_ASSISTANT_PROPOSAL_INVALID") from exc
            raise

        if proposal.status != "approved" or proposal.proposal.requires_human_approval:
            raise AIAssistantProviderError("AI_ASSISTANT_ACTION_APPROVAL_POLICY_INVALID")

        executed = self._action_runtime.execute(context, proposal.proposal.proposal_id)
        return AIAssistantTurnResult(
            kind="answer",
            message=_render_answer(command_name, executed.result),
            proposal=executed,
            command_name=command_name,
            payload=payload,
            language=language,
        )


__all__ = [
    "AIAssistantProviderError",
    "AIAssistantTurnResult",
    "DeterministicCommandParser",
    "is_valid_language_tag",
    "AIAssistantTurnOrchestrator",
]
