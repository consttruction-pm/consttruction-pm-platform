"""Mission 63841 §11-A — unit tests for the provider adapter layer.

Everything here runs offline: transports are scripted fakes, keys are test
literals, and no network, credential, or project data is involved. The wire
behaviours asserted below were proven from the vendors' documentation
snapshots (2026-12-29) recorded in the adapter module docstrings —
"OpenAI-compatible" is NOT full OpenAI parity, and each pin below is one of
those non-parity details.
"""

from __future__ import annotations

import json

import pytest

from construction_pm.ai_providers.base import (
    OpenAICompatibleAdapter,
    message_to_wire,
    tools_to_wire,
    usage_from_payload,
)
from construction_pm.ai_providers.contracts import (
    AuthStyle,
    ChatMessage,
    ChatRequest,
    ErrorKind,
    ModelCapabilities,
    ModelProfile,
    ProviderError,
    ProviderProfile,
    ThinkingSpec,
    ToolCall,
    ToolSpec,
    Usage,
)
from construction_pm.ai_providers.minimax import MiniMaxAdapter, build_minimax_profile
from construction_pm.ai_providers.mimo import MiMoAdapter, build_mimo_profile
from construction_pm.ai_providers.registry import (
    base_url_for,
    build_adapters,
    configured_profiles,
    default_provider_id_for,
    provider_environment_status,
    rate_windows_for,
)
from construction_pm.ai_providers.transport import HttpResponse

TEST_KEY = "test-only-not-a-credential"


def completion_payload(text="ok", *, model="", finish="stop", extra_message=None, usage=None):
    message = {"role": "assistant", "content": text}
    message.update(extra_message or {})
    return {
        "choices": [{"message": message, "finish_reason": finish}],
        "model": model,
        "usage": usage if usage is not None else {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


class RecordingTransport:
    """Fake transport: returns prepared HTTP responses, records every call."""

    def __init__(self, *, status=200, payload=None, raises=None, stream_chunks=None):
        self.calls = []
        self.stream_calls = []
        self._status = status
        self._body = json.dumps(payload if payload is not None else completion_payload()).encode("utf-8")
        self._raises = raises
        self._stream_chunks = stream_chunks or []

    def post_json(self, url, headers, payload, *, timeout, abort=None):
        self.calls.append({"url": url, "headers": dict(headers), "payload": payload, "timeout": timeout})
        if self._raises is not None:
            raise self._raises
        return HttpResponse(self._status, {}, self._body)

    def post_stream(self, url, headers, payload, *, timeout, abort=None):
        self.stream_calls.append({"url": url, "payload": payload})
        for chunk in self._stream_chunks:
            # mirror the real transport: [DONE] terminates, it is not data
            if chunk == "[DONE]":
                return
            yield chunk


def minimax_adapter(transport=None):
    return MiniMaxAdapter(build_minimax_profile(), api_key=TEST_KEY, transport=transport)


def mimo_adapter(transport=None, auth_style=None):
    return MiMoAdapter(build_mimo_profile(), api_key=TEST_KEY, transport=transport, auth_style=auth_style)


# -- contracts validation ---------------------------------------------------------

def test_provider_profile_requires_https():
    with pytest.raises(ValueError, match="https"):
        ProviderProfile(
            provider_id="x", display_name="X", base_url="http://api.example.com/v1",
            auth_styles=(AuthStyle.BEARER,), default_auth_style=AuthStyle.BEARER,
            api_key_env="K", base_url_env="U", models=(),
        )


def test_default_auth_style_must_be_supported():
    with pytest.raises(ValueError, match="auth style"):
        ProviderProfile(
            provider_id="x", display_name="X", base_url="https://api.example.com/v1",
            auth_styles=(AuthStyle.API_KEY_HEADER,), default_auth_style=AuthStyle.BEARER,
            api_key_env="K", base_url_env="U", models=(),
        )


def test_tool_spec_rejects_canonical_dot_names():
    with pytest.raises(ValueError, match="provider-safe"):
        ToolSpec(name="project.status", description="d", input_schema={})
    with pytest.raises(ValueError, match="1..64"):
        ToolSpec(name="n" * 65, description="d", input_schema={})


def test_model_profile_limits_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        ModelProfile(
            model_id="m", display_name="M", context_limit=0, output_limit=100,
            capabilities=ModelCapabilities(),
        )


def test_adapter_without_credential_is_a_configuration_error():
    with pytest.raises(ProviderError) as excinfo:
        MiniMaxAdapter(build_minimax_profile(), api_key="")
    assert excinfo.value.kind is ErrorKind.CONFIGURATION
    assert TEST_KEY not in str(excinfo.value)


# -- wire serialization -----------------------------------------------------------

def test_tool_only_assistant_turn_serializes_content_null():
    message = ChatMessage(role="assistant", content="", tool_calls=(ToolCall("c1", "activity-read", "{}"),))
    entry = message_to_wire(message, include_reasoning=True)
    assert entry["content"] is None  # proven BYOK runtime pattern, not ""
    assert entry["tool_calls"][0]["function"]["name"] == "activity-read"


def test_message_to_wire_preserves_reasoning_only_when_allowed():
    message = ChatMessage(role="assistant", content="hi", reasoning_content="think")
    assert message_to_wire(message, include_reasoning=True)["reasoning_content"] == "think"
    assert "reasoning_content" not in message_to_wire(message, include_reasoning=False)


def test_tool_role_message_carries_tool_call_id_without_reasoning():
    entry = message_to_wire(ChatMessage(role="tool", content="{}", tool_call_id="c9"), include_reasoning=True)
    assert entry == {"role": "tool", "tool_call_id": "c9", "content": "{}"}


def test_tools_to_wire_falls_back_to_empty_object_schema():
    wire = tools_to_wire((ToolSpec(name="t", description="d", input_schema={}),))[0]
    assert wire["function"]["parameters"] == {"type": "object", "properties": {}}


def test_usage_from_payload_reads_nested_detail_counters():
    usage = usage_from_payload({
        "usage": {
            "prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14,
            "completion_tokens_details": {"reasoning_tokens": 3},
            "prompt_tokens_details": {"cached_tokens": 5},
        }
    })
    assert usage == Usage(10, 4, 14, 3, 5)
    assert usage_from_payload({"usage": "garbage"}) == Usage()
    assert Usage().is_empty


# -- MiniMax specific wire behaviour ----------------------------------------------

def test_minimax_sends_max_completion_tokens_per_official_schema():
    # Official docs (re-read 2026-12-29) deprecate max_tokens; new
    # integrations must send max_completion_tokens.
    adapter = minimax_adapter()
    model = adapter.model_profile("MiniMax-M4")
    request = ChatRequest(messages=(ChatMessage(role="user", content="go"),), max_output_tokens=1000)
    body = adapter.build_body(request, model)
    assert body["max_completion_tokens"] == 1000
    assert "max_tokens" not in body


def test_minimax_output_budget_is_clipped_to_model_limit():
    adapter = minimax_adapter()
    body = adapter.build_body(
        ChatRequest(messages=(ChatMessage(role="user", content="go"),), max_output_tokens=200_000),
        adapter.model_profile("MiniMax-M4"),
    )
    assert body["max_completion_tokens"] == 131_072


def test_minimax_thinking_cannot_be_disabled():
    adapter = minimax_adapter()
    model = adapter.model_profile("MiniMax-M4")
    with pytest.raises(ProviderError) as excinfo:
        adapter.build_body(
            ChatRequest(messages=(ChatMessage(role="user", content="go"),), thinking=ThinkingSpec(mode="off")),
            model,
        )
    assert excinfo.value.kind is ErrorKind.CONFIGURATION
    assert "cannot" in excinfo.value.safe_summary or "disabling" in excinfo.value.safe_summary


def test_minimax_effort_levels_pass_through_and_unknown_is_refused():
    adapter = minimax_adapter()
    model = adapter.model_profile("MiniMax-M4")
    for effort in ("low", "medium", "high", "xhigh", "max"):
        body = adapter.build_body(
            ChatRequest(messages=(ChatMessage(role="user", content="go"),), thinking=ThinkingSpec(effort=effort)),
            model,
        )
        assert body["reasoning_effort"] == effort
    with pytest.raises(ProviderError) as excinfo:
        adapter.build_body(
            ChatRequest(messages=(ChatMessage(role="user", content="go"),), thinking=ThinkingSpec(effort="ultra")),
            model,
        )
    assert excinfo.value.kind is ErrorKind.CONFIGURATION


def test_minimax_unset_effort_keeps_provider_default():
    adapter = minimax_adapter()
    body = adapter.build_body(
        ChatRequest(messages=(ChatMessage(role="user", content="go"),)), adapter.model_profile("MiniMax-M4")
    )
    assert "reasoning_effort" not in body  # do not invent a level the operator did not choose


def test_minimax_json_mode_allowed_on_m4_and_refused_on_the_others():
    # Official docs: response_format json_object is supported only by
    # MiniMax-M4 (and not on US hosting). The adapter must advertise and gate
    # exactly that — no covert capability on the sibling models.
    adapter = minimax_adapter()
    body = adapter.build_body(
        ChatRequest(messages=(ChatMessage(role="user", content="go"),), response_json=True),
        adapter.model_profile("MiniMax-M4"),
    )
    assert body["response_format"] == {"type": "json_object"}
    for model_id in ("MiniMax-M4-Highspeed", "MiniMax-M3.1-Flash"):
        with pytest.raises(ProviderError) as excinfo:
            adapter.build_body(
                ChatRequest(messages=(ChatMessage(role="user", content="go"),), response_json=True),
                adapter.model_profile(model_id),
            )
        assert excinfo.value.kind is ErrorKind.CONFIGURATION


def test_minimax_uses_bearer_only():
    adapter = minimax_adapter()
    headers = dict(adapter.headers())
    assert headers["Authorization"] == "Bearer " + TEST_KEY
    assert "api-key" not in headers
    assert build_minimax_profile().auth_styles == (AuthStyle.BEARER,)


def test_minimax_replays_reasoning_content_in_history():
    adapter = minimax_adapter()
    body = adapter.build_body(
        ChatRequest(messages=(
            ChatMessage(role="assistant", content="", tool_calls=(ToolCall("c1", "t", "{}"),), reasoning_content="deep"),
        )),
        adapter.model_profile("MiniMax-M4"),
    )
    assert body["messages"][0]["reasoning_content"] == "deep"


# -- Xiaomi MiMo specific wire behaviour -------------------------------------------

def test_mimo_replays_reasoning_content_in_history():
    # Official docs (mission 63844 §4-5 pin): thinking-mode multi-turn tool
    # calling keeps ALL previous reasoning_content in the message array, and a
    # tool-call-only assistant turn serializes content as null, not "".
    adapter = mimo_adapter()
    assert adapter.preserve_reasoning_in_history() is True
    body = adapter.build_body(
        ChatRequest(messages=(
            ChatMessage(role="assistant", content="", tool_calls=(ToolCall("c1", "t", "{}"),), reasoning_content="deep-mimo"),
            ChatMessage(role="tool", content="{}", tool_call_id="c1"),
        )),
        adapter.model_profile("mimo-v2.6-pro"),
    )
    assert body["messages"][0]["reasoning_content"] == "deep-mimo"
    assert body["messages"][0]["content"] is None
    assert body["messages"][1]["tool_call_id"] == "c1"


def test_mimo_thinking_enabled_strips_sampling_knobs():
    adapter = mimo_adapter()
    body = adapter.build_body(
        ChatRequest(
            messages=(ChatMessage(role="user", content="go"),),
            temperature=0.7, top_p=0.95, thinking=ThinkingSpec(mode="on"),
        ),
        adapter.model_profile("mimo-v2.6-pro"),
    )
    assert body["thinking"] == {"type": "enabled"}
    assert "temperature" not in body and "top_p" not in body  # forced server-side; never sneak back


def test_mimo_thinking_off_keeps_sampling_and_marks_disabled():
    adapter = mimo_adapter()
    body = adapter.build_body(
        ChatRequest(
            messages=(ChatMessage(role="user", content="go"),),
            temperature=0.7, top_p=0.95, thinking=ThinkingSpec(mode="off"),
        ),
        adapter.model_profile("mimo-v2.6-pro"),
    )
    assert body["thinking"] == {"type": "disabled"}
    assert body["temperature"] == 0.7 and body["top_p"] == 0.95


def test_mimo_uses_max_completion_tokens_field():
    adapter = mimo_adapter()
    body = adapter.build_body(
        ChatRequest(messages=(ChatMessage(role="user", content="go"),), max_output_tokens=500),
        adapter.model_profile("mimo-v2.6-pro"),
    )
    assert body["max_completion_tokens"] == 500
    assert "max_tokens" not in body


def test_mimo_tool_choice_is_always_auto_only():
    adapter = mimo_adapter()
    body = adapter.build_body(
        ChatRequest(messages=(ChatMessage(role="user", content="go"),), tools=tools_to_wire_tuple()),
        adapter.model_profile("mimo-v2.6-pro"),
    )
    assert body["tool_choice"] == "auto"


def tools_to_wire_tuple():
    return (ToolSpec(name="activity-read", description="d", input_schema={"type": "object", "properties": {}}),)


def test_mimo_default_auth_is_api_key_header_and_bearer_selectable():
    api_keyed = dict(mimo_adapter().headers())
    assert api_keyed.get("api-key") == TEST_KEY and "Authorization" not in api_keyed
    bearer = dict(mimo_adapter(auth_style=AuthStyle.BEARER).headers())
    assert bearer["Authorization"] == "Bearer " + TEST_KEY and "api-key" not in bearer


def test_mimo_repetition_truncation_with_tool_calls_is_refused():
    adapter = mimo_adapter()
    model = adapter.model_profile("mimo-v2.6-pro")
    payload = completion_payload(
        text="", finish="repetition_truncation",
        extra_message={"tool_calls": [{"id": "c1", "function": {"name": "activity-read", "arguments": "{}"}}]},
    )
    with pytest.raises(ProviderError) as excinfo:
        adapter.parse_completion(payload, model)
    assert excinfo.value.kind is ErrorKind.INVALID_RESPONSE
    assert "repetition" in excinfo.value.safe_summary


def test_mimo_repetition_truncation_without_tools_is_returned_as_stop():
    adapter = mimo_adapter()
    outcome = adapter.parse_completion(
        completion_payload(text="partial", finish="repetition_truncation"),
        adapter.model_profile("mimo-v2.6-pro"),
    )
    assert outcome.text == "partial" and not outcome.wants_tools


def test_mimo_json_mode_supported():
    adapter = mimo_adapter()
    body = adapter.build_body(
        ChatRequest(messages=(ChatMessage(role="user", content="go"),), response_json=True),
        adapter.model_profile("mimo-v2.6-pro"),
    )
    assert body["response_format"] == {"type": "json_object"}


# -- shared parsing / error classification ------------------------------------------

def test_parse_completion_missing_choice_is_invalid_response():
    adapter = minimax_adapter()
    with pytest.raises(ProviderError) as excinfo:
        adapter.parse_completion({"choices": []}, adapter.model_profile("MiniMax-M4"))
    assert excinfo.value.kind is ErrorKind.INVALID_RESPONSE


def test_parse_completion_extracts_reasoning_and_tool_calls():
    adapter = minimax_adapter()
    outcome = adapter.parse_completion(
        completion_payload(
            text="", extra_message={
                "reasoning_content": "because",
                "tool_calls": [{"id": "c1", "function": {"name": "activity-read", "arguments": '{"a":1}'}}],
            },
            model="MiniMax-M4",
        ),
        adapter.model_profile("MiniMax-M4"),
    )
    assert outcome.reasoning_content == "because"
    assert outcome.tool_calls[0].arguments == '{"a":1}'
    assert outcome.model_id == "MiniMax-M4"


def test_complete_end_to_end_through_fake_transport():
    transport = RecordingTransport(payload=completion_payload(text="pong", model="MiniMax-M4"))
    adapter = minimax_adapter(transport)
    outcome = adapter.complete(ChatRequest(messages=(ChatMessage(role="user", content="ping"),)), "MiniMax-M4")
    assert outcome.text == "pong"
    call = transport.calls[0]
    assert call["url"] == "https://api.minimax.io/v1/chat/completions"
    assert call["payload"]["messages"][-1]["content"] == "ping"
    # the credential travelled only in headers — never in the JSON body
    assert TEST_KEY not in json.dumps(call["payload"])


def test_non_json_body_and_http_errors_classify():
    transport = RecordingTransport(status=401, payload={"error": {"message": "bad key"}})
    adapter = minimax_adapter(transport)
    with pytest.raises(ProviderError) as excinfo:
        adapter.complete(ChatRequest(messages=(ChatMessage(role="user", content="x"),)), "MiniMax-M4")
    assert excinfo.value.kind is ErrorKind.AUTH
    assert excinfo.value.status_code == 401
    assert TEST_KEY not in excinfo.value.safe_summary


# -- streaming -----------------------------------------------------------------------

def test_stream_assembles_split_tool_call_and_final_outcome():
    chunks = [
        json.dumps({"choices": [{"delta": {"content": "Hel"}}]}),
        json.dumps({"choices": [{"delta": {"reasoning_content": "th", "tool_calls": [
            {"index": 0, "id": "call_9", "function": {"name": "activity-read", "arguments": '{"act'}}]}}]}),
        json.dumps({
            "choices": [{"delta": {"tool_calls": [
                {"index": 0, "function": {"arguments": 'ivity_id":"a-1"}'}}]}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
        }),
        "[DONE]",
    ]
    transport = RecordingTransport(stream_chunks=chunks)
    adapter = minimax_adapter(transport)
    events = list(adapter.stream(ChatRequest(messages=(ChatMessage(role="user", content="go"),)), "MiniMax-M4"))
    assert transport.stream_calls[0]["payload"]["stream"] is True
    final = events[-1].outcome
    assert final is not None
    assert final.text == "Hel" and final.reasoning_content == "th"
    assert final.tool_calls[0].call_id == "call_9"
    assert final.tool_calls[0].arguments == '{"activity_id":"a-1"}'
    assert final.usage.total_tokens == 7


def test_stream_deltas_are_per_chunk_and_never_replay_stale_text():
    # A chunk that carries only tool arguments (or only reasoning) must yield
    # empty deltas. Re-emitting the last text fragment would duplicate words in
    # any consumer that appends streamed deltas.
    chunks = [
        json.dumps({"choices": [{"delta": {"content": "A"}}]}),
        json.dumps({"choices": [{"delta": {"tool_calls": [
            {"index": 0, "id": "c1", "function": {"name": "activity-read", "arguments": "{}"}}]}}]}),
        json.dumps({"choices": [{"delta": {"reasoning_content": "R"}}]}),
        json.dumps({"choices": [{"delta": {"content": "B"}, "finish_reason": "tool_calls"}]}),
        "[DONE]",
    ]
    transport = RecordingTransport(stream_chunks=chunks)
    adapter = minimax_adapter(transport)
    events = list(adapter.stream(ChatRequest(messages=(ChatMessage(role="user", content="go"),)), "MiniMax-M4"))
    assert [(e.text_delta, e.reasoning_delta) for e in events[:-1]] == [
        ("A", ""), ("", ""), ("", "R"), ("B", ""),
    ]
    final = events[-1].outcome
    assert final is not None
    assert final.text == "AB" and final.reasoning_content == "R"
    assert final.tool_calls[0].name == "activity-read"


def test_completion_tool_calls_without_ids_get_synthesised_stable_ids():
    # §3 item 6: some providers omit the call id. The gateway still needs a
    # unique handle to pair the tool result message, so ids are synthesised in
    # order and the real name/arguments survive untouched.
    payload = completion_payload(extra_message={"tool_calls": [
        {"function": {"name": "activity-read", "arguments": '{"activity_id":"a-1"}'}},
        {"function": {"name": "activity-read", "arguments": '{"activity_id":"a-2"}'}},
    ]}, finish="tool_calls")
    transport = RecordingTransport(payload=payload)
    adapter = minimax_adapter(transport)
    outcome = adapter.complete(ChatRequest(messages=(ChatMessage(role="user", content="go"),)), "MiniMax-M4")
    assert [c.call_id for c in outcome.tool_calls] == ["call_0", "call_1"]
    assert [c.arguments for c in outcome.tool_calls] == ['{"activity_id":"a-1"}', '{"activity_id":"a-2"}']


def test_stream_tool_call_without_id_gets_index_based_id():
    chunks = [
        json.dumps({"choices": [{"delta": {"tool_calls": [
            {"index": 2, "function": {"name": "activity-read", "arguments": "{}"}}]}}]}),
        "[DONE]",
    ]
    transport = RecordingTransport(stream_chunks=chunks)
    adapter = minimax_adapter(transport)
    events = list(adapter.stream(ChatRequest(messages=(ChatMessage(role="user", content="go"),)), "MiniMax-M4"))
    final = events[-1].outcome
    assert final.tool_calls[0].call_id == "call_2"


def test_stream_requests_usage_only_where_documented():
    # MiniMax documents stream_options.include_usage; MiMo's public docs have
    # not been observed confirming it, so the field is never sent there.
    transport = RecordingTransport(stream_chunks=["[DONE]"])
    list(minimax_adapter(transport).stream(ChatRequest(messages=(ChatMessage(role="user", content="go"),)), "MiniMax-M4"))
    assert transport.stream_calls[0]["payload"]["stream_options"] == {"include_usage": True}
    mimo_transport = RecordingTransport(stream_chunks=["[DONE]"])
    list(mimo_adapter(mimo_transport).stream(ChatRequest(messages=(ChatMessage(role="user", content="go"),)), "mimo-v2.6-pro"))
    assert "stream_options" not in mimo_transport.stream_calls[0]["payload"]


def test_stream_malformed_chunk_raises_invalid_response():
    transport = RecordingTransport(stream_chunks=["not-json"])
    adapter = minimax_adapter(transport)
    with pytest.raises(ProviderError) as excinfo:
        list(adapter.stream(ChatRequest(messages=(ChatMessage(role="user", content="go"),)), "MiniMax-M4"))
    assert excinfo.value.kind is ErrorKind.INVALID_RESPONSE


# -- health probe semantics -------------------------------------------------------------

def test_health_check_reachability_counts_any_http_answer():
    transport = RecordingTransport(status=404, payload={"error": "nope"})
    adapter = minimax_adapter(transport)
    ok, note = adapter.health_check()
    assert ok is True and "404" in note
    # the probe never sends the credential
    assert TEST_KEY not in json.dumps(transport.calls[-1]["headers"])


def test_health_check_timeout_reports_unreachable():
    adapter = minimax_adapter(RecordingTransport(raises=ProviderError(ErrorKind.TIMEOUT, None, "timed out", True)))
    ok, note = adapter.health_check()
    assert ok is False and "timed out" in note


def test_health_check_live_one_shot_completion():
    transport = RecordingTransport(payload=completion_payload(text="pong", model="MiniMax-M4"))
    adapter = minimax_adapter(transport)
    ok, note = adapter.health_check(live=True)
    assert ok is True and "MiniMax-M4" in note
    live_body = transport.calls[-1]["payload"]
    assert live_body["messages"][-1]["content"] == "ping" and live_body["max_completion_tokens"] == 8


# -- registry composition (presence-only, fail-closed) -----------------------------------

def test_environment_status_reports_presence_never_value():
    entries = provider_environment_status({"CUBI_MINIMAX_API_KEY": "super-secret-value", "CUBI_MIMO_API_KEY": "  "})
    by_id = {e["provider_id"]: e for e in entries}
    assert by_id["minimax"]["configured"] is True
    assert by_id["xiaomi-mimo"]["configured"] is False  # whitespace-only counts as absent
    assert by_id["minimax"]["api_key_env"] == "CUBI_MINIMAX_API_KEY"  # NAME is fine to show
    dumped = json.dumps([{k: str(v) for k, v in e.items()} for e in entries], default=str)
    assert "super-secret-value" not in dumped


def test_configured_profiles_fail_closed_without_keys():
    assert configured_profiles({}) == ()
    profiles = configured_profiles({"CUBI_MINIMAX_API_KEY": TEST_KEY})
    assert [p.provider_id for p in profiles] == ["minimax"]


# -- mission 63842 §6: operator switch, change fingerprint, default provider ---------

def test_operator_switch_disables_provider_even_with_valid_key():
    env = {"CUBI_MINIMAX_API_KEY": TEST_KEY, "CUBI_MINIMAX_ENABLED": "off"}
    assert configured_profiles(env) == ()
    assert build_adapters(env) == {}
    by_id = {e["provider_id"]: e for e in provider_environment_status(env)}
    # honest split: the credential exists, the operator has switched it out
    assert by_id["minimax"]["configured"] is True and by_id["minimax"]["enabled"] is False
    truthy = {"CUBI_MINIMAX_API_KEY": TEST_KEY, "CUBI_MINIMAX_ENABLED": "true"}
    assert [p.provider_id for p in configured_profiles(truthy)] == ["minimax"]
    # unset keeps older deployments active unchanged
    assert all(e["enabled"] is True for e in provider_environment_status({"CUBI_MINIMAX_API_KEY": TEST_KEY}))


def test_credential_fingerprint_tracks_changes_without_exposing_value():
    def fp(env):
        return {e["provider_id"]: e for e in provider_environment_status(env)}["minimax"]["credential_fingerprint"]

    alpha, beta, alpha_again = (
        fp({"CUBI_MINIMAX_API_KEY": "key-alpha-value"}),
        fp({"CUBI_MINIMAX_API_KEY": "key-beta-value"}),
        fp({"CUBI_MINIMAX_API_KEY": "key-alpha-value"}),
    )
    assert alpha == alpha_again and alpha != beta and len(alpha) == 12
    assert all(c in "0123456789abcdef" for c in alpha)
    assert fp({}) is None  # absent key has no marker to audit
    # the whole status surface is serialisable with the raw value never inside
    dumped = json.dumps(provider_environment_status({"CUBI_MINIMAX_API_KEY": "key-alpha-value"}), default=str)
    assert "key-alpha-value" not in dumped and alpha in dumped


def test_default_provider_must_be_a_configured_provider():
    adapters = build_adapters({"CUBI_MINIMAX_API_KEY": TEST_KEY})
    assert default_provider_id_for({}, adapters) is None
    assert default_provider_id_for({"CUBI_AI_DEFAULT_PROVIDER": "minimax"}, adapters) == "minimax"
    # shipped-but-unconfigured and unknown ids fail loudly at composition
    with pytest.raises(ValueError, match="DEFAULT_PROVIDER_UNKNOWN"):
        default_provider_id_for({"CUBI_AI_DEFAULT_PROVIDER": "xiaomi-mimo"}, adapters)
    with pytest.raises(ValueError, match="DEFAULT_PROVIDER_UNKNOWN"):
        default_provider_id_for({"CUBI_AI_DEFAULT_PROVIDER": "no-such-provider"}, adapters)


def test_rate_windows_exist_only_for_documented_caps():
    # §7: MiMo publishes an account RPM of 100, so it gets a protective window.
    # MiniMax publishes no flat per-tier RPM on the validated pages, so it is
    # deliberately left unmanaged — inventing a number would be dishonest.
    assert rate_windows_for({}) == {}
    assert rate_windows_for({"minimax": object()}) == {}
    windows = rate_windows_for({"minimax": object(), "xiaomi-mimo": object()})
    assert set(windows) == {"xiaomi-mimo"}
    assert windows["xiaomi-mimo"].max_per_minute == 100


def test_base_url_override_must_stay_https():
    profile = build_minimax_profile()
    assert base_url_for(profile, {}) == "https://api.minimax.io/v1"
    assert base_url_for(profile, {"CUBI_MINIMAX_BASE_URL": "https://api-us.minimax.io/v1/"}) == "https://api-us.minimax.io/v1"
    with pytest.raises(ValueError, match="https"):
        base_url_for(profile, {"CUBI_MINIMAX_BASE_URL": "http://evil.example/v1"})


def test_mimo_auth_style_selected_by_environment_and_invalid_refused():
    profiles = configured_profiles({"CUBI_MIMO_API_KEY": TEST_KEY, "CUBI_MIMO_AUTH_STYLE": "bearer"})
    assert [p for p in profiles if p.provider_id == "xiaomi-mimo"][0].default_auth_style is AuthStyle.BEARER
    with pytest.raises(ValueError, match="auth style"):
        configured_profiles({"CUBI_MIMO_API_KEY": TEST_KEY, "CUBI_MIMO_AUTH_STYLE": "magic"})


def test_build_adapters_keys_by_provider_id_and_skips_unconfigured():
    adapters = build_adapters({"CUBI_MINIMAX_API_KEY": TEST_KEY})
    assert set(adapters) == {"minimax"}
    assert isinstance(adapters["minimax"], MiniMaxAdapter)
    both = build_adapters({"CUBI_MINIMAX_API_KEY": TEST_KEY, "CUBI_MIMO_API_KEY": TEST_KEY})
    assert set(both) == {"minimax", "xiaomi-mimo"}
    assert isinstance(both["xiaomi-mimo"], MiMoAdapter)
    assert build_adapters({}) == {}


def test_adapter_rejects_unknown_model_id():
    adapter = minimax_adapter()
    with pytest.raises(ProviderError) as excinfo:
        adapter.complete(ChatRequest(messages=(ChatMessage(role="user", content="x"),)), "MiniMax-M9")
    assert excinfo.value.kind is ErrorKind.CONFIGURATION
