"""Mission 83419 WP-C — offline pins for the Qwen (Model Studio) profile.

Zero network, zero credentials: every leg injects the RecordingTransport
double from the adapter suite, and the key is a test literal. Each pin is one
of the documented wire decisions in qwen.py's module docstring (2026-12
official docs) — documentation evidence, NOT live verification. The suite
deliberably pins the ABSENCES too (thinking_budget, preserve_thinking,
max_tokens, n, invented RateWindow) because an OpenAI-compatible client's
easiest failure is silently shipping an OpenAI-only parameter.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from construction_pm.ai_providers.contracts import (
    AuthStyle,
    ChatMessage,
    ChatRequest,
    ErrorKind,
    ProviderError,
    ThinkingSpec,
    ToolCall,
    ToolSpec,
)
from construction_pm.ai_providers.live_reads import gap_report
from construction_pm.ai_providers.qwen import QWEN_CHAT_BASE_URL, QwenAdapter, build_qwen_profile
from construction_pm.ai_providers.registry import (
    base_url_for,
    build_adapters,
    configured_profiles,
    credential_fingerprint,
    provider_environment_status,
    rate_windows_for,
)

from test_ai_providers_adapters import RecordingTransport, completion_payload

TEST_KEY = "sk-test-only-not-a-credential"


def qwen_adapter(transport=None):
    return QwenAdapter(build_qwen_profile(), api_key=TEST_KEY, transport=transport)


def ask(*, thinking=None, model="qwen3.7-plus", max_output_tokens=None, response_json=False,
         tools=(), messages=None, **kw):
    return ChatRequest(
        messages=messages or (ChatMessage(role="user", content="hi"),),
        tools=tools,
        thinking=thinking or ThinkingSpec(),
        max_output_tokens=max_output_tokens,
        response_json=response_json,
        **kw,
    )


def sent_body(**kw):
    """Run one completion through a recording transport; return (body, transport)."""
    transport = RecordingTransport()
    qwen_adapter(transport).complete(ask(**kw), kw.get("model", "qwen3.7-plus"))
    return transport.calls[0]["payload"], transport


# -- profile shape is the documented census ------------------------------------------

def test_profile_is_bearer_only_with_documented_model_census():
    profile = build_qwen_profile()
    assert profile.provider_id == "qwen"
    assert profile.auth_styles == (AuthStyle.BEARER,)  # docs list no other form
    assert profile.default_auth_style is AuthStyle.BEARER
    assert profile.base_url == QWEN_CHAT_BASE_URL == "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
    assert (profile.api_key_env, profile.base_url_env, profile.enabled_env) == (
        "CUBI_QWEN_API_KEY", "CUBI_QWEN_BASE_URL", "CUBI_QWEN_ENABLED")
    assert tuple(m.model_id for m in profile.models) == ("qwen4-max", "qwen3.7-plus", "qwen3.8-flash")
    assert {m.model_id: m.output_limit for m in profile.models} == {
        "qwen4-max": 262_144, "qwen3.7-plus": 131_072, "qwen3.8-flash": 131_072}
    for model in profile.models:
        assert model.context_limit == 1_000_000  # feature tables state "1M"
        caps = model.capabilities
        assert (caps.streaming, caps.tool_calling, caps.structured_output,
                caps.reasoning, caps.reasoning_toggleable, caps.multimodal_input) == ((True,) * 6)
    assert {m.model_id: m.supports_reasoning_effort for m in profile.models} == {
        "qwen4-max": True, "qwen3.7-plus": False, "qwen3.8-flash": True}


# -- authentication and endpoint ------------------------------------------------------

def test_bearer_header_on_chat_completions_and_no_api_key_header():
    transport = RecordingTransport()
    outcome = qwen_adapter(transport).complete(ask(), "qwen4-max")
    call = transport.calls[0]
    assert call["url"] == QWEN_CHAT_BASE_URL + "/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer " + TEST_KEY
    assert "api-key" not in call["headers"]
    assert outcome.provider_id == "qwen" and outcome.model_id == "qwen4-max"


def test_history_replay_keeps_reasoning_content_and_null_content_on_tool_turns():
    # preserve_thinking defaults to TRUE for qwen4-max/qwen3.8 — the replay
    # shape the docs describe: tool_calls plus the full reasoning_content.
    history = (
        ChatMessage(role="user", content="status?"),
        ChatMessage(role="assistant", content="", reasoning_content="checked the tree first",
                    tool_calls=(ToolCall(call_id="c1", name="wbs-tree", arguments="{}"),)),
        ChatMessage(role="tool", content='{"branches": 3}', tool_call_id="c1"),
    )
    body, _ = sent_body(model="qwen4-max", messages=history)
    assistant, tool = body["messages"][1], body["messages"][2]
    assert assistant["content"] is None
    assert assistant["reasoning_content"] == "checked the tree first"
    assert assistant["tool_calls"][0]["function"]["name"] == "wbs-tree"
    assert tool["tool_call_id"] == "c1"
    assert qwen_adapter().preserve_reasoning_in_history() is True


# -- thinking semantics, pinned per model ---------------------------------------------

def test_thinking_auto_omits_on_sets_true_off_sets_false():
    for mode, expected in (("auto", None), ("on", True), ("off", False)):
        body, _ = sent_body(model="qwen4-max", thinking=ThinkingSpec(mode=mode))
        assert body.get("enable_thinking") is expected, mode


def test_effort_accepted_where_documented_rejected_where_not():
    body, _ = sent_body(model="qwen4-max", thinking=ThinkingSpec(mode="on", effort="high"))
    assert body["reasoning_effort"] == "high"
    body, _ = sent_body(model="qwen3.8-flash", thinking=ThinkingSpec(mode="on", effort="minimal"))
    assert body["reasoning_effort"] == "minimal"  # 3.8 table: minimal..max map onto the wire value
    transport = RecordingTransport()
    with pytest.raises(ProviderError) as excinfo:
        qwen_adapter(transport).complete(ask(model="qwen3.7-plus",
                                             thinking=ThinkingSpec(mode="on", effort="low")), "qwen3.7-plus")
    assert excinfo.value.kind is ErrorKind.CONFIGURATION
    assert "does not document reasoning_effort" in excinfo.value.safe_summary
    assert transport.calls == []  # refused LOUDLY — nothing half-mapped was shipped


def test_unknown_effort_never_smuggled_with_thinking_off():
    transport = RecordingTransport()
    with pytest.raises(ProviderError) as excinfo:
        qwen_adapter(transport).complete(ask(model="qwen4-max",
                                             thinking=ThinkingSpec(mode="on", effort="turbo")), "qwen4-max")
    assert excinfo.value.kind is ErrorKind.CONFIGURATION and transport.calls == []
    body, _ = sent_body(model="qwen4-max", thinking=ThinkingSpec(mode="off", effort="high"))
    assert body["enable_thinking"] is False
    assert "reasoning_effort" not in body  # an effort knob is meaningless with thinking off


def test_off_mode_refused_for_a_model_without_toggle():
    # All three shipped ids ARE toggleable; prove the guard by re-shaping one.
    profile = build_qwen_profile()
    model = replace(profile.models[1], capabilities=replace(profile.models[1].capabilities,
                                                            reasoning_toggleable=False))
    adapter = QwenAdapter(replace(profile, models=(model,)), api_key=TEST_KEY, transport=RecordingTransport())
    with pytest.raises(ProviderError) as excinfo:
        adapter.complete(ask(model=model.model_id, thinking=ThinkingSpec(mode="off")), model.model_id)
    assert excinfo.value.kind is ErrorKind.CONFIGURATION
    assert "does not allow disabling thinking" in excinfo.value.safe_summary


# -- body census: no invented parameters -----------------------------------------------

_ALLOWED_BODY_KEYS = {"model", "messages", "tools", "tool_choice", "enable_thinking",
                      "reasoning_effort", "max_completion_tokens", "response_format",
                      "temperature", "top_p", "stream", "stream_options"}


def test_body_never_carries_openai_only_or_cost_inventing_keys():
    transport = RecordingTransport()
    qwen_adapter(transport).complete(
        ask(model="qwen3.8-flash",
            thinking=ThinkingSpec(mode="on", effort="medium"),
            tools=(ToolSpec(name="wbs-tree", description="read the tree", input_schema={"type": "object"}),),
            temperature=0.2, top_p=0.9),
        "qwen3.8-flash")
    body = transport.calls[0]["payload"]
    assert set(body) <= _ALLOWED_BODY_KEYS, f"undocumented wire keys: {set(body) - _ALLOWED_BODY_KEYS}"
    # deliberately never sent: thinking_budget (mutually exclusive with effort on
    # 3.8 — never combining beats choosing a hidden budget), preserve_thinking
    # (default true is documented; overriding it would silently change billing),
    # n, max_tokens (documented as deprecated in favour of max_completion_tokens).
    for absent in ("thinking_budget", "preserve_thinking", "n", "max_tokens"):
        assert absent not in body
    assert body["tools"][0]["function"]["name"] == "wbs-tree"
    assert body["tool_choice"] == "auto"


def test_output_budget_field_and_clamp_and_provider_default():
    body, _ = sent_body(model="qwen4-max", max_output_tokens=4096)
    assert body["max_completion_tokens"] == 4096 and "max_tokens" not in body
    body, _ = sent_body(model="qwen4-max", max_output_tokens=999_999)
    assert body["max_completion_tokens"] == 262_144  # clamped to the documented maximum
    body, _ = sent_body(model="qwen3.8-flash")
    assert "max_completion_tokens" not in body and "max_tokens" not in body
    # docs: unasked default is the model's own maximum — we clip nothing.


def test_response_json_maps_to_json_object():
    body, _ = sent_body(model="qwen3.7-plus", response_json=True)
    assert body["response_format"] == {"type": "json_object"}


# -- usage and streaming -----------------------------------------------------------------

def test_completion_usage_details_are_parsed():
    payload = completion_payload("done", model="qwen4-max",
                                 extra_message={"reasoning_content": "thoughts"},
                                 usage={"prompt_tokens": 40, "completion_tokens": 12, "total_tokens": 52,
                                        "completion_tokens_details": {"reasoning_tokens": 7},
                                        "prompt_tokens_details": {"cached_tokens": 10}})
    transport = RecordingTransport(payload=payload)
    outcome = qwen_adapter(transport).complete(ask(model="qwen4-max"), "qwen4-max")
    assert outcome.reasoning_content == "thoughts"
    assert (outcome.usage.prompt_tokens, outcome.usage.completion_tokens, outcome.usage.total_tokens) == (40, 12, 52)
    assert outcome.usage.reasoning_tokens == 7 and outcome.usage.cached_tokens == 10


def test_stream_sends_include_usage_and_assembles_reasoning_and_usage():
    chunks = [
        json.dumps({"choices": [{"delta": {"reasoning_content": "think "}}]}),
        json.dumps({"choices": [{"delta": {"content": "hello"}}]}),
        json.dumps({"choices": [{"delta": {"content": " world"}, "finish_reason": "stop"}]}),
        json.dumps({"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 4, "total_tokens": 13,
                                             "completion_tokens_details": {"reasoning_tokens": 2},
                                             "prompt_tokens_details": {"cached_tokens": 1}}}),
        "[DONE]",
    ]
    transport = RecordingTransport(stream_chunks=chunks)
    adapter = qwen_adapter(transport)
    events = list(adapter.stream(ask(model="qwen4-max"), "qwen4-max"))
    body = transport.stream_calls[0]["payload"]
    assert body["stream"] is True and body["stream_options"] == {"include_usage": True}
    assert events[0].reasoning_delta == "think " and events[1].text_delta == "hello"
    outcome = events[-1].outcome
    assert outcome.text == "hello world" and outcome.reasoning_content == "think "
    assert outcome.usage.reasoning_tokens == 2 and outcome.usage.cached_tokens == 1
    assert outcome.provider_id == "qwen"


# -- region-bound key reality --------------------------------------------------------------

def test_auth_failure_surfaces_unretried():
    # A cross-region sk- key answers 401 invalid_api_key (docs). The transport
    # maps that to AUTH; the adapter must not dress it up or retry-spam it.
    boom = ProviderError(ErrorKind.AUTH, 401, "invalid_api_key", False)
    transport = RecordingTransport(raises=boom)
    with pytest.raises(ProviderError) as excinfo:
        qwen_adapter(transport).complete(ask(), "qwen3.8-flash")
    assert excinfo.value.kind is ErrorKind.AUTH and excinfo.value.retryable is False


# -- registry composition: NOT_CONFIGURED until a key exists -------------------------------

def _qwen_row(environ):
    return next(r for r in provider_environment_status(environ) if r["provider_id"] == "qwen")


def test_absent_key_is_not_configured_and_composes_nothing():
    row = _qwen_row({})
    assert row["configured"] is False and row["key_type"] is None
    assert row["credential_fingerprint"] is None and row["config_error"] is None
    assert row["enabled"] is True  # switch state is separate from credential state
    assert row["auth_styles"] == ("bearer",)
    assert [m["model_id"] for m in row["models"]] == ["qwen4-max", "qwen3.7-plus", "qwen3.8-flash"]
    assert "qwen" not in configured_profiles({}) and "qwen" not in build_adapters({})


def test_present_key_composes_the_real_adapter():
    env = {"CUBI_QWEN_API_KEY": TEST_KEY}
    profiles = {p.provider_id: p for p in configured_profiles(env)}
    assert profiles["qwen"].base_url == QWEN_CHAT_BASE_URL
    adapters = build_adapters(env, transport=RecordingTransport())
    assert isinstance(adapters["qwen"], QwenAdapter)
    row = _qwen_row(env)
    assert row["configured"] is True
    assert row["credential_fingerprint"] == credential_fingerprint(TEST_KEY)
    assert row["key_type"] == "pay-as-you-go"  # sk- shape class; Model Studio keys bill usage-based
    dumped = json.dumps(row, default=str)
    assert TEST_KEY not in dumped and "Bearer" not in dumped  # names + fingerprint only, never values


def test_operator_switch_disables_qwen():
    env = {"CUBI_QWEN_API_KEY": TEST_KEY, "CUBI_QWEN_ENABLED": "false"}
    assert all(p.provider_id != "qwen" for p in configured_profiles(env))
    assert "qwen" not in build_adapters(env)
    assert _qwen_row(env)["enabled"] is False


def test_base_url_override_is_https_enforced_and_respected():
    profile = build_qwen_profile()
    with pytest.raises(ValueError, match="https"):
        base_url_for(profile, {"CUBI_QWEN_BASE_URL": "http://insecure.example/v1"})
    workspace = "https://ws-1.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/"
    assert base_url_for(profile, {"CUBI_QWEN_BASE_URL": workspace}) == workspace.rstrip("/")
    transport = RecordingTransport()
    adapters = build_adapters({"CUBI_QWEN_API_KEY": TEST_KEY, "CUBI_QWEN_BASE_URL": workspace},
                              transport=transport)
    adapters["qwen"].complete(ask(), "qwen4-max")
    assert transport.calls[0]["url"] == workspace.rstrip("/") + "/chat/completions"


def test_no_invented_rate_window_for_qwen():
    # No flat account RPM is published on the validated pages; per-model
    # quotas live behind the console. 429 RATE_LIMIT handles it at runtime
    # instead of a fabricated window.
    assert rate_windows_for({"qwen": object()}) == {}


def test_gap_row_names_the_settings_and_next_rung():
    row = next(r for r in gap_report({}, {}) if r["provider_id"] == "qwen")
    assert row["required_env"] == ["CUBI_AI_PROVIDERS_ENABLED", "CUBI_QWEN_API_KEY"]
    assert row["adapter_composed"] is False and row["next_rung"] == "CONNECTION_TESTED"
    assert "CUBI_QWEN_API_KEY" in row["blocker"]
    assert TEST_KEY not in json.dumps(row, default=str)


# -- health probe hygiene -------------------------------------------------------------------

def test_reachability_probe_carries_no_authorization_and_mints_no_rung():
    transport = RecordingTransport(status=404)
    ok, info = qwen_adapter(transport).health_check()  # live=False default
    assert ok is True and "404" in info
    call = transport.calls[0]
    assert call["url"].endswith("/__reachability__")
    assert "Authorization" not in call["headers"]
    assert TEST_KEY not in json.dumps([call["headers"], call["payload"]])
