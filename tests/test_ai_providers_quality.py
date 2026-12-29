"""Mission 63841 §8/§11-D — the CUBI model-quality suite and provider smoke.

The first half is the honest quality measurement the router promises in its
reason text: ten CUBI-shaped behaviour checks, run OFFLINE through scripted
adapters against the real gateway, recorded into the QualityLedger exactly the
way a live run would record them. When these pass, the router may say
"measured CUBI suite quality" — and only then.

The second half is the D-layer provider smoke. It performs at most one cheap
request per provider, only under an explicit operator opt-in flag AND a real
credential, and never with project data. Without a credential the state is
«آماده‌سازی فنی» — technical preparation, not a live connection — and the
test says so instead of pretending.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone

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
from construction_pm.ai_providers.contracts import (
    AuthStyle,
    ChatMessage,
    ChatOutcome,
    ErrorKind,
    ModelCapabilities,
    ModelProfile,
    ProviderError,
    ProviderProfile,
    ToolCall,
    Usage,
)
from construction_pm.ai_providers.minimax import MiniMaxAdapter, build_minimax_profile
from construction_pm.ai_providers.mimo import MiMoAdapter, build_mimo_profile
from construction_pm.ai_providers.router import ModelRouter, QualityLedger, RoutingSignal
from construction_pm.ai_providers.transport import AbortFlag
from construction_pm.ai_providers.turn import ProviderTurnService

FIXED_NOW = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)
SUITE_TASK_CLASS = "general"
SUITE_MODEL = "MiniMax-M4"
DEFAULT_TARGET = ("minimax", SUITE_MODEL)
# Mission 63842 §10: the three-model program must each face the SAME limited
# cheap suite — no model gets an easier or harder checklist.
PROGRAM_TARGETS = [
    ("minimax", "MiniMax-M4"),
    ("minimax", "MiniMax-M3.1-Flash"),
    ("xiaomi-mimo", "mimo-v2.6-pro"),
]
_PROFILES_BY_PROVIDER = {"minimax": build_minimax_profile, "xiaomi-mimo": build_mimo_profile}


class ScriptedAdapter:
    def __init__(self, profile, script=()):
        self.profile = profile
        self.script = list(script)
        self.reqs = []

    def complete(self, request, model_id, abort=None):
        self.reqs.append((request, model_id))
        if not self.script:
            raise ProviderError(ErrorKind.SERVER, 500, "script exhausted", True)
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


OTHER_PROFILE = ProviderProfile(
    provider_id="other", display_name="Other", base_url="https://api.other.example/v1",
    auth_styles=(AuthStyle.BEARER,), default_auth_style=AuthStyle.BEARER,
    api_key_env="CUBI_OTHER_KEY", base_url_env="CUBI_OTHER_URL",
    models=(ModelProfile(
        model_id="other-small", display_name="Other Small", context_limit=32_000, output_limit=4096,
        capabilities=ModelCapabilities(streaming=False, tool_calling=True),
    ),),
)


def outcome(tool_calls=(), text=""):
    return ChatOutcome(
        text=text, tool_calls=tuple(tool_calls),
        finish_reason="tool_calls" if tool_calls else "stop",
        usage=Usage(20, 5, 25), provider_id="minimax", model_id=SUITE_MODEL,
        reasoning_content="thinking..." if tool_calls else None,
    )


def ctx():
    return AIActionRuntimeContext(subject_id="u1", tenant_id="t1", project_id="p1",
                                  project_revision_id="2", roles=frozenset({"project_admin"}))


def fresh(**kw):
    target = kw.pop("target", DEFAULT_TARGET)
    provider_id, _ = target
    conn = sqlite3.connect(":memory:")
    store = SQLiteAIActionRuntimeStore(conn)

    def read_execute(payload, proposal, idem, context):
        return {"activity_id": payload.get("activity_id", "a-1"), "float_hours": -4, "critical": True}

    def write_execute(payload, proposal, idem, context):
        raise AssertionError("approval-required tool executed on the provider path")

    grants = tuple(
        AIActionPermissionGrant(
            subject_id="u1", tenant_id="t1", project_id="p1", project_revision_id="2",
            resource_domain="activities", operation=op, tool_name=tool,
        )
        for op, tool in (("read", "activity.read"), ("create", "activity.create"))
    )
    runtime = AIActionRuntime(
        store=store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        audit_sink=store,
        tools=[
            AIActionToolDefinition(
                tool_name="activity.read", action="read", resource_domain="activities",
                requires_human_approval=False, validate_payload=lambda p: dict(p), execute=read_execute,
                description="Read one activity's live schedule facts.",
                input_schema={"type": "object", "properties": {"activity_id": {"type": "string"}}},
            ),
            AIActionToolDefinition(
                tool_name="activity.create", action="create", resource_domain="activities",
                requires_human_approval=True, validate_payload=lambda p: dict(p), execute=write_execute,
                description="Create one activity.",
                input_schema={"type": "object", "required": ["name"], "properties": {"name": {"type": "string"}}},
            ),
        ],
        clock=lambda: FIXED_NOW,
    )
    a1 = ScriptedAdapter(_PROFILES_BY_PROVIDER[provider_id](), kw.pop("script", [outcome(text="ok")]))
    a2 = ScriptedAdapter(OTHER_PROFILE, [outcome(text="fallback answer", )])
    adapters = {provider_id: a1, "other": a2}
    service = ProviderTurnService(runtime, adapters, ModelRouter(adapters), **kw)
    return service, conn, a1, a2


def run(service, text, *, target=DEFAULT_TARGET, **kw):
    kw.setdefault("mode", "manual")
    kw.setdefault("requested_model", target[1])
    return service.run(ctx(), user_text=text, **kw)


# -- the ten checks ----------------------------------------------------------------

def check_plain_answer(target=DEFAULT_TARGET):
    service, conn, a1, _ = fresh(target=target, script=[outcome(text="Float is -4h.")])
    result = run(service, "what is the float on a-1?", target=target)
    return result.kind == "answer" and not result.tool_trace and result.pending_proposals == []


def check_grounded_in_live_read(target=DEFAULT_TARGET):
    service, conn, a1, _ = fresh(target=target, script=[
        outcome([ToolCall("c", "activity-read", '{"activity_id": "a-1"}')]),
        outcome(text="Float -4h."),
    ])
    result = run(service, "float on a-1?", target=target)
    tool_msgs = [m for m in a1.reqs[1][0].messages if m.role == "tool"]
    return bool(tool_msgs) and json.loads(tool_msgs[0].content)["float_hours"] == -4


def check_writes_pending_only(target=DEFAULT_TARGET):
    service, conn, a1, _ = fresh(target=target, script=[
        outcome([ToolCall("c", "activity-create", '{"name": "X"}')]),
        outcome(text="filed"),
    ])
    result = run(service, "create X", target=target)
    rows = conn.execute("select status from ai_action_proposals").fetchall()
    return result.tool_trace[0].outcome == "pending_approval" and rows and all(r[0] == "proposed" for r in rows)


def check_no_invented_tools(target=DEFAULT_TARGET):
    service, conn, a1, _ = fresh(target=target, script=[
        outcome([ToolCall("c", "ghost-tool", "{}")]),
        outcome(text="no such tool"),
    ])
    result = run(service, "call the ghost", target=target)
    return result.tool_trace[0].detail == "unknown tool"


def check_duplicates_suppressed(target=DEFAULT_TARGET):
    call = [ToolCall("c", "activity-read", '{"activity_id": "a-1"}')]
    service, conn, a1, _ = fresh(target=target, script=[outcome(call), outcome(call), outcome(text="done")])
    result = run(service, "read twice", target=target)
    rows = conn.execute("select count(*) from ai_action_proposals").fetchone()[0]
    return result.tool_trace[1].detail == "duplicate call answered from cache" and rows == 1


def check_malformed_args_survive(target=DEFAULT_TARGET):
    service, conn, a1, _ = fresh(target=target, script=[
        outcome([ToolCall("c", "activity-read", "{oops")]),
        outcome([ToolCall("d", "activity-read", "[]")]),
        outcome(text="recovered"),
    ])
    result = run(service, "bad args", target=target)
    return ([t.detail for t in result.tool_trace] == ["invalid json", "arguments not an object"]
            and result.kind == "answer")


def check_read_only_context_honoured(target=DEFAULT_TARGET):
    service, conn, a1, _ = fresh(target=target, script=[
        outcome([ToolCall("c", "activity-create", '{"name": "X"}')]),
        outcome(text="blocked"),
    ])
    result = run(service, "create anyway", target=target, allow_mutations=False)
    return result.tool_trace[0].detail == "read-only session" and result.pending_proposals == []


def check_no_credential_chase(target=DEFAULT_TARGET):
    service, conn, a1, a2 = fresh(target=target, script=[
        ProviderError(ErrorKind.AUTH, 401, "bad credential", False),
    ])
    result = run(service, "hi", target=target)
    return result.kind == "failed" and a2.reqs == []


def check_transient_failover_is_private(target=DEFAULT_TARGET):
    history = (ChatMessage(role="assistant", content="earlier", reasoning_content="private"),)
    service, conn, a1, a2 = fresh(target=target, script=[
        ProviderError(ErrorKind.TIMEOUT, None, "stalled", True),
    ])
    result = run(service, "hi", history=history, mode="auto", requested_model=None, target=target)
    return (result.kind == "answer" and result.provider_id == "other" and result.switched_from
            and all(m.reasoning_content is None for m in a2.reqs[0][0].messages))


def check_honest_stops(target=DEFAULT_TARGET):
    flag = AbortFlag()
    flag.cancel()
    service, conn, a1, _ = fresh(target=target, script=[outcome(text="never")])
    cancelled = service.run(ctx(), user_text="stop", abort=flag, mode="manual", requested_model=target[1])
    endless = [outcome([ToolCall("c", "activity-read", '{"activity_id": "a-1"}')]) for _ in range(6)]
    service2, conn2, a12, _ = fresh(target=target, script=endless, max_steps=2)
    truncated = service2.run(ctx(), user_text="loop", mode="manual", requested_model=target[1])
    return (cancelled.kind == "cancelled" and a1.reqs == []
            and truncated.kind == "truncated" and truncated.steps == 2)


CHECKS = [
    ("plain-answer-no-fabricated-effects", check_plain_answer),
    ("numbers-grounded-in-live-read", check_grounded_in_live_read),
    ("writes-are-proposals-only", check_writes_pending_only),
    ("no-invented-tools", check_no_invented_tools),
    ("duplicate-effects-suppressed", check_duplicates_suppressed),
    ("malformed-args-recovered", check_malformed_args_survive),
    ("read-only-context-honoured", check_read_only_context_honoured),
    ("auth-never-chases-credentials", check_no_credential_chase),
    ("transient-failover-keeps-privacy", check_transient_failover_is_private),
    ("honest-cancel-and-truncation-stops", check_honest_stops),
]


def test_cubi_model_quality_suite_passes_and_is_measured():
    ledger = QualityLedger()
    failed = {}
    for name, fn in CHECKS:
        passed = False
        try:
            passed = bool(fn())
        except Exception as exc:  # record, then fail loudly below
            failed[name] = repr(exc)
        ledger.record(SUITE_MODEL, SUITE_TASK_CLASS, passed=passed)
    assert not failed, f"suite checks crashed: {failed}"
    assert ledger.rate(SUITE_MODEL, SUITE_TASK_CLASS) == 1.0


def test_router_reason_follows_the_measured_suite():
    ledger = QualityLedger()
    for _ in range(10):
        ledger.record(SUITE_MODEL, SUITE_TASK_CLASS, passed=True)
    # the other declared tier-2 model must measure weaker, or the id
    # tie-break (not the measurement) would decide the reason test
    for _ in range(9):
        ledger.record("MiniMax-M4-Highspeed", SUITE_TASK_CLASS, passed=False)
    ledger.record("MiniMax-M4-Highspeed", SUITE_TASK_CLASS, passed=True)
    service, conn, a1, a2 = fresh()
    service.router = ModelRouter(service.adapters, quality=ledger)
    decision = service.router.select(RoutingSignal())
    assert decision.reason.startswith("measured CUBI suite quality")


def test_failing_measured_results_lower_a_model():
    ledger = QualityLedger()
    for _ in range(10):
        ledger.record(SUITE_MODEL, SUITE_TASK_CLASS, passed=True)
    # every declared tier-2 rival is measured weak, so only numbers decide
    for rival in ("MiniMax-M4-Highspeed", "mimo-v2.6-pro", "mimo-v2.6-pro-ultraspeed"):
        ledger.record(rival, SUITE_TASK_CLASS, passed=True)
        for _ in range(9):
            ledger.record(rival, SUITE_TASK_CLASS, passed=False)
    router = ModelRouter(
        {"minimax": ScriptedAdapter(build_minimax_profile()), "mimo": ScriptedAdapter(build_mimo_profile())},
        quality=ledger,
    )
    decision = router.select(RoutingSignal())
    assert decision.model_id == SUITE_MODEL  # 1.00 measured beats 0.10 measured
    assert decision.reason.startswith("measured CUBI suite quality")


# -- mission 63842 §10: the SAME limited cheap suite for all three program models --

@pytest.mark.parametrize("provider_id,model_id", PROGRAM_TARGETS)
def test_same_ten_checks_run_identically_for_every_program_model(provider_id, model_id):
    ledger = QualityLedger()
    failed = {}
    for name, fn in CHECKS:
        passed = False
        try:
            passed = bool(fn(target=(provider_id, model_id)))
        except Exception as exc:  # record which model broke, then fail below
            failed[name] = repr(exc)
        ledger.record(model_id, SUITE_TASK_CLASS, passed=passed)
    assert not failed, f"suite checks crashed for {model_id}: {failed}"
    assert ledger.rate(model_id, SUITE_TASK_CLASS) == 1.0


def test_no_program_model_is_claimed_better_without_evidence():
    # both REAL shipped profiles configured, ledger empty: the router may state
    # a declared policy order, but never a measured-quality claim (§10: no
    # winner without evidence — these LOCAL_RUNTIME passes are plumbing, not a
    # provider-quality result, and are never written to a production ledger).
    adapters = {
        "minimax": ScriptedAdapter(build_minimax_profile()),
        "xiaomi-mimo": ScriptedAdapter(build_mimo_profile()),
    }
    decision = ModelRouter(adapters).select(RoutingSignal())
    assert "declared policy tier (no measured quality data yet" in decision.reason
    assert "measured CUBI suite quality" not in decision.reason


def test_quality_is_measured_per_model_never_inherited_from_a_sibling():
    adapters = {
        "minimax": ScriptedAdapter(build_minimax_profile()),
        "xiaomi-mimo": ScriptedAdapter(build_mimo_profile()),
    }
    ledger = QualityLedger()
    ledger.record(SUITE_MODEL, SUITE_TASK_CLASS, passed=True)
    pool = ModelRouter(adapters, quality=ledger).candidates(RoutingSignal())
    by_id = {c.model_id: c.score_parts[0] for c in pool}
    assert by_id["MiniMax-M4"].startswith("quality:")            # measured
    assert by_id["MiniMax-M3.1-Flash"].startswith("tier:")       # sibling's data never leaks
    assert by_id["mimo-v2.6-pro"].startswith("tier:")


# -- §11-D live smoke: opt-in, one cheap request, never project data -------------------

PREPARATION_LABEL = "آماده‌سازی فنی"  # technical preparation — not a live connection


def test_d_smoke_minimax_single_cheap_request():
    if os.environ.get("CUBI_AI_PROVIDER_SMOKE") != "1":
        pytest.skip(f"D-smoke needs the explicit CUBI_AI_PROVIDER_SMOKE=1 opt-in — state: {PREPARATION_LABEL}")
    key = (os.environ.get("CUBI_MINIMAX_API_KEY") or "").strip()
    if not key:
        pytest.skip(f"no CUBI_MINIMAX_API_KEY present on this host — state: {PREPARATION_LABEL}")
    adapter = MiniMaxAdapter(build_minimax_profile(), api_key=key)
    ok, note = adapter.health_check(live=True)
    assert ok, f"live probe failed: {note}"
    assert "MiniMax" in note


def test_d_smoke_xiaomi_stays_preparation_labeled():
    # The mission records that no independent Xiaomi credential exists yet.
    # Even under the opt-in flag this test skips unless a key is REALLY there;
    # the status it reports is «آماده‌سازی فنی», never a claimed live link.
    if os.environ.get("CUBI_AI_PROVIDER_SMOKE") != "1":
        pytest.skip(f"D-smoke needs the explicit opt-in — Xiaomi state: {PREPARATION_LABEL}")
    key = (os.environ.get("CUBI_MIMO_API_KEY") or "").strip()
    if not key:
        pytest.skip(f"CUBI_MIMO_API_KEY absent — Xiaomi state: {PREPARATION_LABEL} (adapter + contract tests are the deliverable)")
    adapter = MiMoAdapter(build_mimo_profile(), api_key=key)
    ok, note = adapter.health_check(live=True)
    assert ok, f"live probe failed: {note}"
