"""Qwen adapter (Alibaba Cloud Model Studio — models qwen4-max, qwen3.7-plus, qwen3.8-flash).

Mission 83419 WP-C. Source of truth: the official English docs re-read on
2026-12-29 (pages "Compatibility of OpenAI with Dashscope" upd. 2026-12-28,
"OpenAI-compatible Chat" parameter reference upd. 2026-12-18, "Deep thinking"
upd. 2026-12-28, "Select Model" upd. 2026-12-22, "Text generation and visual
understanding" upd. 2026-12-15). NOT live-verified: no Qwen credential exists
in any CUBI target (and none may be spent under this mission), so every claim
below is documentation evidence and the provider enters the ladder at
NOT_CONFIGURED like the others.

* OpenAI-compatible endpoint. Recommended hosts are workspace-scoped
  ``https://{WorkspaceId}.<region>.maas.aliyuncs.com/compatible-mode/v1``;
  the legacy hosts still "work as usual" per the docs, so the shipped default
  is the international (Singapore) one — no workspace id required:
  ``https://dashscope-intl.aliyuncs.com/compatible-mode/v1``. Operators with a
  workspace or another region set ``CUBI_QWEN_BASE_URL`` (HTTPS enforced).
* Bearer authentication only (``Authorization: Bearer $DASHSCOPE_API_KEY``,
  sk- style). API keys are REGION-BOUND — a cross-region key returns 401
  invalid_api_key; the transport maps 401/403 to AUTH (no retry, no failover).
* ``max_tokens`` is documented "to be deprecated; use max_completion_tokens",
  and all three profiled ids accept it (Max ≥ Qwen3.7-Max, Plus ≥ 3.5-Plus,
  Flash ≥ 3.5-Flash coverage lines) — the base adapter default is correct.
* Thinking: all three are HYBRID thinking models, thinking ON by default,
  switchable per request via top-level ``enable_thinking`` (top-level in raw
  HTTP; the SDK ``extra_body`` wrapper is not a wire difference).
* ``reasoning_effort`` is documented for qwen4-max (default high) and the
  Qwen3.8 series (default xhigh; accepts minimal/low/medium/high/xhigh/max,
  none = disable) but NOT for qwen3.7-plus — effort requests against it are a
  loud configuration error, never a silent drop. It must never be combined
  with ``thinking_budget`` on 3.8 models; CUBI never sends thinking_budget.
* Multi-turn tool calling: assistant messages replay ``tool_calls`` plus the
  full ``reasoning_content``; ``preserve_thinking`` defaults to TRUE for
  qwen4-max/qwen3.8 — retained reasoning bills as input tokens, so echoing
  it is deliberate (matches the MiMo/MiniMax replay discipline).
* ``stream_options.include_usage`` is documented; usage carries
  ``completion_tokens_details.reasoning_tokens`` and
  ``prompt_tokens_details.cached_tokens`` (proven shapes in the doc
  responses) — the base parser reads exactly these.
* Structured output: ``response_format`` ``json_object`` is listed as
  supported for all three; the docs REQUIRE an explicit "output JSON"
  instruction in the prompt, which the caller owns.
* Non-parity caveats kept in view: temperature range [0.0, 2.0); thinking mode
  rewrites sub-0.6 defaults; non-streaming calls are server-interrupted at
  ~300s returning PARTIAL content instead of erroring; a flat account RPM is
  not published on the validated pages, so no RateWindow is invented here.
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

QWEN_CHAT_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
# Beijing legacy host, for reference — only correct when the key was issued
# in that region (keys are region-bound): https://dashscope.aliyuncs.com/compatible-mode/v1

_EFFORT_LEVELS = ("minimal", "low", "medium", "high", "xhigh", "max")


def build_qwen_profile() -> ProviderProfile:
    # context_limit 1_000_000: the feature tables state "1M" without an exact
    # token figure; the precise number must be confirmed at activation (GET
    # /models + console model card) — this is a documented floor, not invented
    # precision. Output limits are the documented maximums.
    hybrid_caps = ModelCapabilities(
        streaming=True,
        tool_calling=True,  # Function Calling listed as Supported for all three.
        structured_output=True,  # json_object in the feature tables; prompt must ask for JSON.
        reasoning=True,
        reasoning_toggleable=True,  # hybrid thinking: enable_thinking true|false per request.
        multimodal_input=True,  # image/video input documented (2048 images / 64 videos caps).
    )
    return ProviderProfile(
        provider_id="qwen",
        display_name="Qwen (Model Studio)",
        base_url=QWEN_CHAT_BASE_URL,
        auth_styles=(AuthStyle.BEARER,),
        default_auth_style=AuthStyle.BEARER,
        api_key_env="CUBI_QWEN_API_KEY",
        base_url_env="CUBI_QWEN_BASE_URL",
        enabled_env="CUBI_QWEN_ENABLED",
        timeout_seconds=60.0,
        models=(
            ModelProfile(
                model_id="qwen4-max",
                display_name="Qwen4-Max",
                context_limit=1_000_000,
                output_limit=262_144,  # thinking + response combined (131,072 non-thinking)
                capabilities=hybrid_caps,
                supports_reasoning_effort=True,
                notes="flagship; effort default high; preserve_thinking default on (echoed reasoning bills input)",
            ),
            ModelProfile(
                model_id="qwen3.7-plus",
                display_name="Qwen3.7-Plus",
                context_limit=1_000_000,
                output_limit=131_072,  # documented "128k" maximum output
                capabilities=hybrid_caps,
                supports_reasoning_effort=False,  # not in the effort table — do not send it
                notes="balanced default; thinking on by default; no documented reasoning_effort",
            ),
            ModelProfile(
                model_id="qwen3.8-flash",
                display_name="Qwen3.8-Flash",
                context_limit=1_000_000,
                output_limit=131_072,  # documented "128k" maximum output
                capabilities=hybrid_caps,
                supports_reasoning_effort=True,
                notes="cost-first tier; effort default xhigh; effort and thinking_budget are mutually exclusive (we send neither budget)",
            ),
        ),
    )


class QwenAdapter(OpenAICompatibleAdapter):

    def apply_thinking(self, body: dict, request: ChatRequest, model: ModelProfile) -> None:
        mode = request.thinking.mode
        if mode == "off":
            if not model.capabilities.reasoning_toggleable:
                raise ProviderError(
                    ErrorKind.CONFIGURATION,
                    None,
                    f"{model.model_id} does not allow disabling thinking",
                    False,
                )
            body["enable_thinking"] = False
            return  # an effort knob is meaningless with thinking off — drop, never smuggle
        if mode == "on":
            # The documented default is already ON for every profiled hybrid
            # model; sending it keeps an explicit request explicit.
            body["enable_thinking"] = True
        # mode == "auto": send nothing — the provider default (thinking on)
        # applies; no invented budget either (thinking_budget stays unset).
        effort = request.thinking.effort
        if effort is not None:
            if not model.supports_reasoning_effort:
                raise ProviderError(
                    ErrorKind.CONFIGURATION,
                    None,
                    f"{model.model_id} does not document reasoning_effort; choose on/off thinking instead",
                    False,
                )
            if effort not in _EFFORT_LEVELS:
                raise ProviderError(ErrorKind.CONFIGURATION, None, f"unknown reasoning effort {effort!r}", False)
            body["reasoning_effort"] = effort

    def apply_default_output_budget(self, body: dict, model: ModelProfile) -> None:
        return None  # docs: default = the model's own maximum output length; do not clip unasked.

    def stream_requests_usage(self) -> bool:
        return True  # documented: stream_options.include_usage, final usage chunk with empty choices.


def is_qwen_profile(profile: ProviderProfile) -> bool:
    return profile.provider_id == "qwen"
