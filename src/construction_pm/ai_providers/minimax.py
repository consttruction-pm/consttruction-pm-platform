"""MiniMax adapter (models MiniMax-M4, MiniMax-M4-Highspeed, MiniMax-M3.1-Flash).

Source of truth: platform.minimax.io/docs/api-reference/text-openai-api and
.../text-chat-openai (official OpenAPI schema), re-read 2026-12-29 for
mission 63842 §4:

* OpenAI-compatible endpoint ``https://api.minimax.io/v1`` (+ optional US
  hosting via ``https://api-us.minimax.io/v1``, pay-as-you-go keys only);
  Bearer authentication (``bearerAuth`` in the schema).
* ``max_tokens`` is DEPRECATED in the official schema; new integrations send
  ``max_completion_tokens``. (An intermediary integration observed during
  mission 63841 used the legacy field — that is not the official contract and
  was not copied here.)
* Thinking: on M4 / M4-Highspeed / M3.1-Flash thinking is ON BY DEFAULT, the
  disable form returns parameter error 2013, and ``reasoning_effort`` accepts
  ``low/medium/high/xhigh/max`` (default ``max``).
* Tool calling: supported; full ``tool_choice`` strategies and JSON mode are
  MiniMax-M4-only and excluded on US hosting; responses pair tool results by
  the returned ``id``.
* Multi-turn tool calling requires appending the FULL response message —
  including ``reasoning_content`` (when present; it may be absent for simple
  calls) and ``tool_calls`` — before the matching ``role=tool`` messages.
* Streaming supports ``stream_options.include_usage`` (final usage chunk).
"""

from __future__ import annotations

from .base import OpenAICompatibleAdapter
from .contracts import (
    AuthStyle,
    ChatRequest,
    ErrorKind,
    ModelCapabilities,
    ModelProfile,
    ProviderError,
    ProviderProfile,
)

MINIMAX_CHAT_BASE_URL = "https://api.minimax.io/v1"
MINIMAX_US_CHAT_BASE_URL = "https://api-us.minimax.io/v1"

_EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


def build_minimax_profile() -> ProviderProfile:
    m4_caps = ModelCapabilities(
        streaming=True,
        tool_calling=True,
        structured_output=True,  # json_object confirmed for MiniMax-M4 (non-US hosting).
        reasoning=True,
        reasoning_toggleable=False,  # disabling thinking returns 2013 on M4 / M3.1-Flash.
        multimodal_input=True,  # M4 is natively multimodal.
    )
    m4_highspeed_caps = ModelCapabilities(
        streaming=True,
        tool_calling=True,
        structured_output=False,  # JSON mode is documented for MiniMax-M4 only.
        reasoning=True,
        reasoning_toggleable=False,
        multimodal_input=True,
    )
    return ProviderProfile(
        provider_id="minimax",
        display_name="MiniMax",
        base_url=MINIMAX_CHAT_BASE_URL,
        auth_styles=(AuthStyle.BEARER,),
        default_auth_style=AuthStyle.BEARER,
        api_key_env="CUBI_MINIMAX_API_KEY",
        base_url_env="CUBI_MINIMAX_BASE_URL",
        enabled_env="CUBI_MINIMAX_ENABLED",
        timeout_seconds=60.0,
        models=(
            ModelProfile(
                model_id="MiniMax-M4",
                display_name="MiniMax-M4",
                context_limit=1_000_000,
                output_limit=131_072,
                capabilities=m4_caps,
                supports_reasoning_effort=True,
                notes="flagship; effort default max; thinking cannot be disabled",
            ),
            ModelProfile(
                model_id="MiniMax-M4-Highspeed",
                display_name="MiniMax-M4 Highspeed",
                context_limit=1_000_000,
                output_limit=131_072,
                capabilities=m4_highspeed_caps,
                supports_reasoning_effort=True,
                notes="same quality, ~2-3x output speed, pay-as-you-go only",
            ),
            ModelProfile(
                model_id="MiniMax-M3.1-Flash",
                display_name="MiniMax-M3.1-Flash",
                context_limit=1_000_000,
                output_limit=131_072,
                capabilities=ModelCapabilities(
                    streaming=True,
                    tool_calling=True,
                    structured_output=False,  # JSON mode is documented for MiniMax-M4 only.
                    reasoning=True,
                    reasoning_toggleable=False,
                    multimodal_input=True,
                ),
                supports_reasoning_effort=True,
                notes="tunable thinking depth; thinking cannot be disabled",
            ),
        ),
    )


class MiniMaxAdapter(OpenAICompatibleAdapter):

    def apply_thinking(self, body: dict, request: ChatRequest, model: ModelProfile) -> None:
        if request.thinking.mode == "off":
            if not model.capabilities.reasoning_toggleable:
                raise ProviderError(
                    ErrorKind.CONFIGURATION,
                    None,
                    f"{model.model_id} does not allow disabling thinking; lower the effort instead",
                    False,
                )
            body["reasoning_effort"] = "none"
            return
        effort = request.thinking.effort
        if model.supports_reasoning_effort:
            if effort is not None:
                if effort not in _EFFORT_LEVELS:
                    raise ProviderError(ErrorKind.CONFIGURATION, None, f"unknown reasoning effort {effort!r}", False)
                body["reasoning_effort"] = effort
            # When unset, the provider default (max on M4) applies — do not
            # invent a level the operator did not choose.

    def apply_default_output_budget(self, body: dict, model: ModelProfile) -> None:
        return None  # MiniMax defaults are acceptable; do not clip unasked.

    def stream_requests_usage(self) -> bool:
        return True  # documented: stream_options.include_usage final chunk.


def is_minimax_profile(profile: ProviderProfile) -> bool:
    return profile.provider_id == "minimax"
