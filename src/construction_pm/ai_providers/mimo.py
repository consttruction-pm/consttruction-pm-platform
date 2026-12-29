"""Xiaomi MiMo adapter (model mimo-v2.6-pro and siblings).

Source of truth: mimo.mi.com/docs/zh-CN/api/chat/openai-api-post (official API
reference; re-fetched and re-checked 2026-12-29 for mission 63842 §5) and
mimo.mi.com/models/en-US/mimo-v2.6-pro:

* Endpoint ``https://api.xiaomimimo.com/v1/chat/completions``. BOTH auth
  forms are official: header ``api-key: $MIMO_API_KEY`` or
  ``Authorization: Bearer $MIMO_API_KEY`` — configurable, api-key by default.
* ``max_completion_tokens`` is the ONLY documented output-budget field
  (range 1–131,072; default 131,072 for all three models). ``max_tokens``
  appears nowhere in the schema, so the base default is already correct.
* ``stream_options`` appears nowhere in the request schema — never sent to
  this provider. Chunk objects do carry a ``usage`` field, and the stream
  parser picks it up whenever present, so nothing is lost by omitting it.
* ``thinking.type`` is ``enabled`` (default) or ``disabled``; in enabled
  mode the server FORCES temperature/top_p, so the adapter strips them
  instead of shipping values that would silently be overridden.
* ``tool_choice`` accepts only ``auto``; other values are stripped backend
  side. Never assume OpenAI behaviour for it.
* Multi-turn tool calling in thinking mode: the model returns
  ``reasoning_content`` alongside ``tool_calls`` and the docs direct keeping
  ALL previous ``reasoning_content`` in the message array.
* finish_reason ``repetition_truncation`` is provider-specific (documented
  tool-call repetition risk on V2.6) — the turn loop must treat it as a
  stop condition, not a silent retry.
* Context window 1,048,576 tokens; max completion 131,072; account limits
  observed on the model page: RPM 100, TPM 10,000,000.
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

MIMO_CHAT_BASE_URL = "https://api.xiaomimimo.com/v1"

MIMO_RPM_LIMIT = 100
MIMO_TPM_LIMIT = 10_000_000


def build_mimo_profile() -> ProviderProfile:
    v26_caps = ModelCapabilities(
        streaming=True,
        tool_calling=True,
        structured_output=True,  # response_format json_object is documented.
        reasoning=True,
        reasoning_toggleable=True,  # thinking.type enabled|disabled both exist.
        multimodal_input=True,  # image, audio, video parts documented.
    )
    return ProviderProfile(
        provider_id="xiaomi-mimo",
        display_name="Xiaomi MiMo",
        base_url=MIMO_CHAT_BASE_URL,
        auth_styles=(AuthStyle.API_KEY_HEADER, AuthStyle.BEARER),
        default_auth_style=AuthStyle.API_KEY_HEADER,
        api_key_env="CUBI_MIMO_API_KEY",
        base_url_env="CUBI_MIMO_BASE_URL",
        enabled_env="CUBI_MIMO_ENABLED",
        timeout_seconds=60.0,
        models=(
            ModelProfile(
                model_id="mimo-v2.6-pro",
                display_name="MiMo-V2.6-Pro",
                context_limit=1_048_576,
                output_limit=131_072,
                capabilities=v26_caps,
                notes="flagship; RPM 100 / TPM 10M account caps",
            ),
            ModelProfile(
                model_id="mimo-v2.6-pro-ultraspeed",
                display_name="MiMo-V2.6-Pro Ultraspeed",
                context_limit=1_048_576,
                output_limit=131_072,
                capabilities=v26_caps,
                notes="pro quality, up to 20x faster output",
            ),
            ModelProfile(
                model_id="mimo-v2.6-flash",
                display_name="MiMo-V2.6-Flash",
                context_limit=1_048_576,
                output_limit=131_072,
                capabilities=v26_caps,
                notes="fast tier",
            ),
        ),
    )


class MiMoAdapter(OpenAICompatibleAdapter):

    def apply_thinking(self, body: dict, request: ChatRequest, model: ModelProfile) -> None:
        enabled = request.thinking.mode != "off"
        body["thinking"] = {"type": "enabled" if enabled else "disabled"}
        if enabled:
            # Documented forced defaults — do not send sampling knobs that
            # the backend would silently override.
            body.pop("temperature", None)
            body.pop("top_p", None)

    def apply_sampling(self, body: dict, request: ChatRequest, model: ModelProfile) -> None:
        # Ordering guard for the hook contract: build_body calls apply_sampling
        # AFTER apply_thinking, so in enabled mode the strip must hold here too
        # (a caller-provided temperature would otherwise sneak back in).
        if request.thinking.mode != "off":
            return
        super().apply_sampling(body, request, model)

    def tool_choice_value(self) -> str:
        # Only "auto" is defined for this provider; anything else is stripped
        # server-side, so the router must never rely on forcing one tool.
        return "auto"

    def apply_default_output_budget(self, body: dict, model: ModelProfile) -> None:
        return None

    def stream_requests_usage(self) -> bool:
        return False  # documented negative: the MiMo request schema has no stream_options.

    def parse_completion(self, payload: dict, model: ModelProfile):
        outcome = super().parse_completion(payload, model)
        if outcome.finish_reason == "repetition_truncation" and outcome.wants_tools:
            # The documented repetition failure mode surfaces here: drop the
            # truncated tool calls rather than executing half a repetition.
            raise ProviderError(
                ErrorKind.INVALID_RESPONSE,
                None,
                "the model hit its repetition guard while requesting tools; the truncated call was not executed",
                False,
            )
        return outcome


def is_mimo_profile(profile: ProviderProfile) -> bool:
    return profile.provider_id == "xiaomi-mimo"
