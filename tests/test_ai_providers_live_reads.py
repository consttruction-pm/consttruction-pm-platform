"""Mission 63842 §8 — guards for the live CUBI-reads protocol.

Everything here is deliberately offline-verifiable: the protocol's SHAPE (ten
distinct canonical read ids, all registered as ``action="read"``), the honest
GAP machinery (presence-only, exact env names, never values), and the two
anti-fabrication refusals (scripted doubles are not live; a gateway missing a
step tool does not silently shrink to nine steps). The real ten-step LIVE run
is opt-in, credential-gated and project-bound — on a host with no credentials
it can only report its GAP, which is exactly what §8 asks to be logged.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionToolDefinition,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_providers.contracts import ToolCall  # noqa: F401  (wire-shape reference for future steps)
from construction_pm.ai_providers.live_reads import (
    LIVE_READ_STEPS,
    LiveReadGap,
    gap_report,
    record_suite_to_ledger,
    run_live_read_suite,
    validate_steps_against_runtime,
)
from construction_pm.ai_providers.minimax import MiniMaxAdapter, build_minimax_profile
from construction_pm.ai_providers.registry import build_adapters
from construction_pm.ai_providers.router import ModelRouter, QualityLedger
from construction_pm.ai_providers.transport import HttpResponse
from construction_pm.ai_providers.turn import ProviderTurnService

from test_ai_providers_quality import ScriptedAdapter  # reuse the scripted double to prove it is refused

FIXED_NOW = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)
TEST_KEY = "test-only-not-a-credential"


def ctx():
    return AIActionRuntimeContext(subject_id="u1", tenant_id="t1", project_id="p1",
                                  project_revision_id="2", roles=frozenset({"project_admin"}))


# -- the protocol targets REAL canonical read ids (STATIC source evidence) -------------

def _declared_read_ids():
    root = Path(__file__).resolve().parents[1] / "src" / "construction_pm"
    ids = set()
    for path in root.glob("ai_action_*tool*.py"):
        text = path.read_text(encoding="utf-8")
        ids.update(re.findall(r'tool_name="([a-z0-9_.]+)",\s*\n\s*action="read"', text))
    return ids


def test_protocol_is_ten_distinct_canonical_read_steps():
    assert len(LIVE_READ_STEPS) == 10
    assert len({s.step_id for s in LIVE_READ_STEPS}) == 10
    assert len({s.canonical_tool for s in LIVE_READ_STEPS}) == 10  # one tool per step


def test_every_step_tool_is_registered_as_read_in_the_canonical_registry():
    declared = _declared_read_ids()
    missing = [s.canonical_tool for s in LIVE_READ_STEPS if s.canonical_tool not in declared]
    assert not missing, f"step tools are not greppable action=read in src: {missing}"


# -- gateway validation: nine steps must never pass as ten -----------------------------

def _lite_runtime(tool_names, *, approval_for=(), execute=None):
    conn = sqlite3.connect(":memory:")
    store = SQLiteAIActionRuntimeStore(conn)
    grants = tuple(
        AIActionPermissionGrant(subject_id="u1", tenant_id="t1", project_id="p1",
                                project_revision_id="2", resource_domain="reads",
                                operation="read", tool_name=name)
        for name in tool_names
    )
    tools = [
        AIActionToolDefinition(
            tool_name=name, action="read", resource_domain="reads",
            requires_human_approval=name in approval_for,
            validate_payload=lambda p: dict(p),
            execute=execute or (lambda payload, proposal, idem, context: {"ok": True, "echo": dict(payload)}),
            description=f"lite read {name}",
            input_schema={"type": "object", "properties": {}},
        )
        for name in tool_names
    ]
    return AIActionRuntime(store=store, permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
                           audit_sink=store, tools=tools, clock=lambda: FIXED_NOW), conn


def test_validate_flags_missing_and_gated_tools_not_silently_skipped():
    runtime, conn = _lite_runtime(["wbs.tree", "activity.read"])
    gaps = validate_steps_against_runtime(runtime)
    assert len(gaps) == 8  # the other eight step tools are absent — loudly
    gated_runtime, _ = _lite_runtime([s.canonical_tool for s in LIVE_READ_STEPS], approval_for={"wbs.tree"})
    gated = validate_steps_against_runtime(gated_runtime)
    assert any("approval gate" in g for g in gated)


def test_runner_refuses_a_gateway_that_does_not_offer_all_ten_reads():
    runtime, _ = _lite_runtime(["wbs.tree"])  # only one of the ten step tools exists
    adapter = MiniMaxAdapter(build_minimax_profile(), api_key=TEST_KEY)
    service = ProviderTurnService(runtime, {"minimax": adapter}, ModelRouter({"minimax": adapter}))
    with pytest.raises(LiveReadGap) as excinfo:
        run_live_read_suite(service, ctx(), provider_id="minimax", model_id="MiniMax-M4")
    assert excinfo.value.code == "CANONICAL_GATEWAY_INCOMPLETE"


# -- never Mock as Live ---------------------------------------------------------------

def test_runner_refuses_scripted_test_adapter_as_live_evidence():
    runtime, _ = _lite_runtime([s.canonical_tool for s in LIVE_READ_STEPS])
    scripted = {"minimax": ScriptedAdapter(build_minimax_profile(), [])}
    service = ProviderTurnService(runtime, scripted, ModelRouter(scripted))
    with pytest.raises(LiveReadGap) as excinfo:
        run_live_read_suite(service, ctx(), provider_id="minimax", model_id="MiniMax-M4")
    assert excinfo.value.code == "MOCK_NOT_LIVE"


def test_runner_refuses_an_uncomposed_provider():
    runtime, _ = _lite_runtime([s.canonical_tool for s in LIVE_READ_STEPS])
    adapters = {"minimax": MiniMaxAdapter(build_minimax_profile(), api_key=TEST_KEY)}
    service = ProviderTurnService(runtime, adapters, ModelRouter(adapters))
    with pytest.raises(LiveReadGap) as excinfo:
        run_live_read_suite(service, ctx(), provider_id="ghost", model_id="m")
    assert excinfo.value.code == "LIVE_PROVIDER_NOT_COMPOSED"


# -- the GAP machinery: names and presence only, values never -------------------------

def test_gap_report_names_exact_settings_and_never_values():
    rows = gap_report({}, {})
    # 83419 WP-C: qwen ships as a NOT_CONFIGURED profile — same honest GAP row.
    assert [r["provider_id"] for r in rows] == ["minimax", "xiaomi-mimo", "qwen"]
    for row in rows:
        assert row["adapter_composed"] is False
        assert "CUBI_AI_PROVIDERS_ENABLED" in row["blocker"]
        assert row["next_rung"] == "CONNECTION_TESTED"
    dumped = json.dumps(rows, default=str)
    assert "api_key=" not in dumped.lower()  # structurally no place for a value

    env = {"CUBI_MINIMAX_API_KEY": TEST_KEY}
    both = gap_report(env, build_adapters(env))
    by_id = {r["provider_id"]: r for r in both}
    assert by_id["minimax"]["adapter_composed"] is True and by_id["minimax"]["blocker"] == ""
    assert by_id["minimax"]["next_rung"].startswith("CUBI_READ_VERIFIED")
    assert TEST_KEY not in json.dumps(both, default=str)


# -- mechanics over a transport-injected REAL adapter (LOCAL_RUNTIME) -----------------

class SequencedTransport:
    """Acts as the HTTP layer only; the adapter, gateway and runtime above it
    are the real classes. Two canned completions: tool call, then answer."""

    def __init__(self, bodies):
        self.bodies = list(bodies)
        self.calls = []

    def post_json(self, url, headers, payload, *, timeout, abort=None):
        self.calls.append({"url": url})
        body = self.bodies.pop(0) if self.bodies else json.dumps({"choices": [{"message": {"content": "done"}, "finish_reason": "stop"}]})
        return HttpResponse(200, {}, body.encode("utf-8"))


def _completion(body_text=None, tool_calls=None):
    message = {"content": body_text} if tool_calls is None else {"content": None, "tool_calls": tool_calls}
    return json.dumps({"choices": [{"message": message, "finish_reason": "stop" if tool_calls is None else "tool_calls"}],
                       "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}})


def _live_service(bodies):
    runtime, conn = _lite_runtime([s.canonical_tool for s in LIVE_READ_STEPS])
    adapter = MiniMaxAdapter(build_minimax_profile(), api_key=TEST_KEY, transport=SequencedTransport(bodies))
    service = ProviderTurnService(runtime, {"minimax": adapter}, ModelRouter({"minimax": adapter}))
    return service, conn


def test_grounded_read_rows_pass_and_silent_answers_are_recorded_as_failures():
    # step 1 answers WITH a canonical read; steps 2-10 answer with pure text.
    tool_call = _completion(tool_calls=[{
        "id": "c1", "type": "function",
        "function": {"name": "wbs-tree", "arguments": "{}"},
    }])
    service, conn = _live_service([tool_call] + [_completion(body_text="looks fine")] * 20)
    rows = run_live_read_suite(service, ctx(), provider_id="minimax", model_id="MiniMax-M4")
    assert len(rows) == 10
    assert rows[0]["grounded_read"] is True and rows[0]["kind"] == "answer"
    assert all(r["grounded_read"] is False and r["silent"] is True for r in rows[1:])
    ledger = QualityLedger()
    passed = record_suite_to_ledger(ledger, "MiniMax-M4", "general", rows)
    # a text answer that never touched the gateway earns NO quality credit (1/10)
    assert passed == 1 and ledger.rate("MiniMax-M4", "general") == pytest.approx(0.1)


# -- the live run itself: opt-in, credential-gated, project-bound ----------------------

def test_live_ten_step_execution_is_opt_in_and_reports_honest_gap():
    if os.environ.get("CUBI_AI_LIVE_READS") != "1":
        rows = gap_report(os.environ, build_adapters(os.environ))
        blockers = "; ".join(f"{r['provider_id']}: {r['blocker'] or 'ready'}" for r in rows)
        pytest.skip(f"live 10-step run needs CUBI_AI_LIVE_READS=1 + real credential + bound project — GAP now: {blockers}")
    factory_spec = os.environ.get("CUBI_AI_LIVE_RUNTIME_FACTORY", "")
    provider = os.environ.get("CUBI_AI_LIVE_PROVIDER", "")
    model = os.environ.get("CUBI_AI_LIVE_MODEL", "")
    assert factory_spec and provider and model, (
        "CUBI_AI_LIVE_READS=1 but CUBI_AI_LIVE_RUNTIME_FACTORY / CUBI_AI_LIVE_PROVIDER / CUBI_AI_LIVE_MODEL incomplete"
    )
    module_name, _, attr = factory_spec.partition(":")
    runtime, context = getattr(__import__(module_name, fromlist=[attr]), attr)(os.environ)
    adapters = build_adapters(os.environ)
    service = ProviderTurnService(runtime, adapters, ModelRouter(adapters))
    rows = run_live_read_suite(service, context, provider_id=provider, model_id=model)
    assert all(r["grounded_read"] and r["kind"] == "answer" for r in rows), f"live GAP: {rows}"
