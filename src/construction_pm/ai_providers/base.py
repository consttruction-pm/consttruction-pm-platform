"""Shared OpenAI-compatible adapter core with per-provider hooks.

The wire contract of both initial providers is "OpenAI chat-completions
compatible" — which is *not* full OpenAI parity. Each provider subclass keeps
its own serialization of thinking fields, tool_choice, and history replay,
and must not leak one provider's private parameters into another request.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterator, List, Mapping, Optional, Tuple

from .contracts import (
    AuthStyle,
    ChatMessage,
    ChatOutcome,
    ChatRequest,
    ErrorKind,
    ModelProfile,
    ProviderError,
    ProviderProfile,
    ToolCall,
    Usage,
)
from .transport import AbortFlag, HttpsTransport, parse_json_response

MAX_COMPLETION_TOKENS_FIELD = "max_completion_tokens"


@dataclass(frozen=True)
class StreamEvent:
    """One SSE-derived increment. The final event carries ``outcome``."""

    text_delta: str = ""
    reasoning_delta: str = ""
    outcome: Optional[ChatOutcome] = None


def message_to_wire(message: ChatMessage, *, include_reasoning: bool) -> dict:
    entry: dict = {"role": message.role}
    if message.role == "tool":
        entry["tool_call_id"] = message.tool_call_id
        entry["content"] = message.content
        return entry
    if message.tool_calls:
        entry["tool_calls"] = [
            {
                "id": call.call_id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments},
            }
            for call in message.tool_calls
        ]
        # Proven integration pattern (Qoder BYOK runtime observed 2026-12-29):
        # a tool-call-only assistant turn serializes content as null, not "".
        entry["content"] = message.content if message.content else None
    else:
        entry["content"] = message.content or ""
    if include_reasoning and message.reasoning_content:
        entry["reasoning_content"] = message.reasoning_content
    if message.name:
        entry["name"] = message.name
    return entry


def tools_to_wire(tools: Tuple) -> List[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": dict(tool.input_schema) or {"type": "object", "properties": {}},
            },
        }
        for tool in tools
    ]


def usage_from_payload(payload: Mapping) -> Usage:
    raw = payload.get("usage") or {}
    if not isinstance(raw, Mapping):
        return Usage()
    completion_details = raw.get("completion_tokens_details") or {}
    prompt_details = raw.get("prompt_tokens_details") or {}
    return Usage(
        prompt_tokens=int(raw.get("prompt_tokens") or 0),
        completion_tokens=int(raw.get("completion_tokens") or 0),
        total_tokens=int(raw.get("total_tokens") or 0),
        reasoning_tokens=int(completion_details.get("reasoning_tokens") or 0) if isinstance(completion_details, Mapping) else 0,
        cached_tokens=int(prompt_details.get("cached_tokens") or 0) if isinstance(prompt_details, Mapping) else 0,
    )


def _tool_calls_from_message(message: Mapping) -> Tuple[ToolCall, ...]:
    calls = []
    for raw in message.get("tool_calls") or ():
        if not isinstance(raw, Mapping):
            continue
        function = raw.get("function") or {}
        calls.append(
            ToolCall(
                call_id=str(raw.get("id") or f"call_{len(calls)}"),
                name=str(function.get("name") or ""),
                arguments=str(function.get("arguments") or "{}"),
            )
        )
    return tuple(calls)


class OpenAICompatibleAdapter:
    """Base adapter: complete(), stream(), health probe, per-provider hooks."""

    def __init__(
        self,
        profile: ProviderProfile,
        *,
        api_key: str,
        transport: Optional[HttpsTransport] = None,
        auth_style: Optional[AuthStyle] = None,
    ) -> None:
        if not api_key:
            raise ProviderError(ErrorKind.CONFIGURATION, None, "no credential is configured for this provider", False)
        self.profile = profile
        self._api_key = api_key  # never printed, never returned, never logged
        self.transport = transport or HttpsTransport()
        self.auth_style = auth_style or profile.default_auth_style

    # -- provider hooks ----------------------------------------------------
    def model_profile(self, model_id: str) -> ModelProfile:
        profile = self.profile.model(model_id)
        if profile is None:
            raise ProviderError(ErrorKind.CONFIGURATION, None, f"unknown model id requested: {model_id!r}", False)
        return profile

    def build_body(self, request: ChatRequest, model: ModelProfile) -> dict:
        body: dict = {
            "model": model.model_id,
            "messages": [message_to_wire(m, include_reasoning=self.preserve_reasoning_in_history()) for m in request.messages],
        }
        if request.tools:
            body["tools"] = tools_to_wire(request.tools)
            tool_choice = self.tool_choice_value()
            if tool_choice:
                body["tool_choice"] = tool_choice
        self.apply_thinking(body, request, model)
        if request.max_output_tokens:
            body[self.output_budget_field()] = min(request.max_output_tokens, model.output_limit)
        else:
            self.apply_default_output_budget(body, model)
        if request.response_json:
            if not model.capabilities.structured_output:
                raise ProviderError(ErrorKind.CONFIGURATION, None, "this model does not advertise JSON output support", False)
            body["response_format"] = {"type": "json_object"}
        self.apply_sampling(body, request, model)
        return body

    def apply_thinking(self, body: dict, request: ChatRequest, model: ModelProfile) -> None:  # pragma: no cover - hook
        return None

    def apply_sampling(self, body: dict, request: ChatRequest, model: ModelProfile) -> None:
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.top_p is not None:
            body["top_p"] = request.top_p

    def apply_default_output_budget(self, body: dict, model: ModelProfile) -> None:  # pragma: no cover - hook
        return None

    def tool_choice_value(self) -> str:
        return "auto"

    def output_budget_field(self) -> str:
        """Which token-budget field this provider's endpoint actually reads.
        Both shipped providers were re-checked against their official schemas
        on 2026-12-29: MiniMax marks ``max_tokens`` deprecated and directs new
        integrations to ``max_completion_tokens``; MiMo documents
        ``max_completion_tokens`` too — so the base default is correct for
        both unless a provider's docs prove otherwise."""
        return MAX_COMPLETION_TOKENS_FIELD

    def stream_requests_usage(self) -> bool:  # pragma: no cover - hook
        """Whether ``stream_options.include_usage`` is documented for this
        provider; only then is it sent (unknown fields risk hard errors)."""
        return False

    def preserve_reasoning_in_history(self) -> bool:
        return True

    def endpoint(self) -> str:
        return self.profile.base_url.rstrip("/") + "/chat/completions"

    # -- headers ------------------------------------------------------------
    def headers(self) -> Mapping[str, str]:
        base = {"Content-Type": "application/json"}
        if self.auth_style is AuthStyle.BEARER:
            base["Authorization"] = "Bearer " + self._api_key
        else:
            base["api-key"] = self._api_key
        return base

    # -- parsing -------------------------------------------------------------
    def parse_completion(self, payload: dict, model: ModelProfile) -> ChatOutcome:
        choices = payload.get("choices") or ()
        if not choices or not isinstance(choices[0], Mapping):
            raise ProviderError(ErrorKind.INVALID_RESPONSE, None, "the provider returned no completion choice", False)
        choice = choices[0]
        message = choice.get("message") or {}
        if not isinstance(message, Mapping):
            raise ProviderError(ErrorKind.INVALID_RESPONSE, None, "the provider returned a malformed message object", False)
        return ChatOutcome(
            text=str(message.get("content") or ""),
            tool_calls=_tool_calls_from_message(message),
            finish_reason=str(choice.get("finish_reason") or ""),
            usage=usage_from_payload(payload),
            provider_id=self.profile.provider_id,
            model_id=str(payload.get("model") or model.model_id),
            reasoning_content=(str(message["reasoning_content"]) if message.get("reasoning_content") else None),
        )

    # -- public calls --------------------------------------------------------
    def complete(self, request: ChatRequest, model_id: str, *, abort: Optional[AbortFlag] = None) -> ChatOutcome:
        model = self.model_profile(model_id)
        body = self.build_body(request, model)
        response = self.transport.post_json(
            self.endpoint(), self.headers(), body, timeout=self.profile.timeout_seconds, abort=abort
        )
        return self.parse_completion(parse_json_response(response), model)

    def stream(self, request: ChatRequest, model_id: str, *, abort: Optional[AbortFlag] = None) -> Iterator[StreamEvent]:
        model = self.model_profile(model_id)
        body = self.build_body(request, model)
        body["stream"] = True
        if self.stream_requests_usage():
            body["stream_options"] = {"include_usage": True}
        text_parts: List[str] = []
        reasoning_parts: List[str] = []
        calls: dict = {}
        finish = ""
        usage = Usage()
        for chunk in self.transport.post_stream(
            self.endpoint(), self.headers(), body, timeout=self.profile.timeout_seconds, abort=abort
        ):
            try:
                parsed = json.loads(chunk)
            except ValueError:
                raise ProviderError(ErrorKind.INVALID_RESPONSE, None, "the provider stream produced a malformed chunk", False)
            if isinstance(parsed.get("usage"), Mapping):
                usage = usage_from_payload(parsed)
            chunk_text = ""
            chunk_reasoning = ""
            for choice in parsed.get("choices") or ():
                if not isinstance(choice, Mapping):
                    continue
                finish = str(choice.get("finish_reason") or finish)
                delta = choice.get("delta") or {}
                if not isinstance(delta, Mapping):
                    continue
                delta_text = str(delta.get("content") or "")
                delta_reasoning = str(delta.get("reasoning_content") or "")
                if delta_text:
                    chunk_text += delta_text
                    text_parts.append(delta_text)
                if delta_reasoning:
                    chunk_reasoning += delta_reasoning
                    reasoning_parts.append(delta_reasoning)
                for raw in delta.get("tool_calls") or ():
                    if not isinstance(raw, Mapping):
                        continue
                    slot = calls.setdefault(
                        int(raw.get("index") or 0), {"id": "", "name": "", "arguments": ""}
                    )
                    if raw.get("id"):
                        slot["id"] = str(raw["id"])
                    function = raw.get("function") or {}
                    if function.get("name"):
                        slot["name"] = str(function["name"])
                    if function.get("arguments"):
                        slot["arguments"] += str(function["arguments"])
            # Emit exactly this chunk's deltas: an empty delta means "nothing new"
            # and must never replay the previous chunk's text to consumers.
            yield StreamEvent(text_delta=chunk_text, reasoning_delta=chunk_reasoning)
        outcome = ChatOutcome(
            text="".join(text_parts),
            tool_calls=tuple(
                ToolCall(call_id=slot["id"] or f"call_{index}", name=slot["name"], arguments=slot["arguments"] or "{}")
                for index, slot in sorted(calls.items())
            ),
            finish_reason=finish,
            usage=usage,
            provider_id=self.profile.provider_id,
            model_id=model.model_id,
            reasoning_content="".join(reasoning_parts) or None,
        )
        yield StreamEvent(outcome=outcome)

    # -- health --------------------------------------------------------------
    def health_check(self, *, live: bool = False, abort: Optional[AbortFlag] = None) -> Tuple[bool, str]:
        """Reachability probe by default. ``live=True`` performs one tiny
        authenticated completion (costs tokens — call it deliberately)."""
        if live:
            probe = ChatRequest(
                messages=(ChatMessage(role="user", content="ping"),),
                max_output_tokens=8,
            )
            model = self.profile.models[0]
            try:
                outcome = self.complete(probe, model.model_id, abort=abort)
            except ProviderError as error:
                return False, error.safe_summary
            return True, f"answered with model {outcome.model_id}"
        response = None
        try:
            response = self.transport.post_json(
                self.profile.base_url.rstrip("/") + "/__reachability__",
                {"Content-Type": "application/json"},
                {"probe": True},
                timeout=min(10.0, self.profile.timeout_seconds),
                abort=abort,
            )
        except ProviderError as error:
            if error.kind in (ErrorKind.TIMEOUT, ErrorKind.NETWORK):
                return False, error.safe_summary
        if response is not None:
            # Any HTTP answer (even 404/405) proves endpoint reachability.
            return True, f"endpoint responded with HTTP {response.status}"
        return False, "endpoint produced no response"
