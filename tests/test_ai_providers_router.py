"""Mission 63841 §11-A — unit tests for the rule-based, explainable router.

The router is the single decision point for Auto/Manual selection and for
failover permission (§8/§9). Every rule that protects the user — never chase
credentials on auth errors, never replay a half-executed turn, never
substitute silently in manual mode — is pinned here explicitly.
"""

from __future__ import annotations

import time

import pytest

from construction_pm.ai_providers.contracts import (
    AuthStyle,
    ErrorKind,
    ModelCapabilities,
    ModelProfile,
    ProviderProfile,
)
from construction_pm.ai_providers.minimax import build_minimax_profile
from construction_pm.ai_providers.mimo import build_mimo_profile
from construction_pm.ai_providers.router import (
    HealthBoard,
    ModelRouter,
    QualityLedger,
    RateWindow,
    RoutingRefusal,
    RoutingSignal,
)


class StubAdapter:
    """The router only ever reads ``adapter.profile`` — nothing else."""

    def __init__(self, profile: ProviderProfile) -> None:
        self.profile = profile


def tiny_profile(provider_id: str, model_id: str, *, tools=True, mm=False, reasoning=False, context=32_000):
    return ProviderProfile(
        provider_id=provider_id,
        display_name=provider_id.title(),
        base_url="https://api.example.com/v1",
        auth_styles=(AuthStyle.BEARER,),
        default_auth_style=AuthStyle.BEARER,
        api_key_env=f"CUBI_{provider_id.upper()}_KEY",
        base_url_env="",
        models=(
            ModelProfile(
                model_id=model_id,
                display_name=model_id,
                context_limit=context,
                output_limit=4096,
                capabilities=ModelCapabilities(
                    streaming=True, tool_calling=tools, structured_output=False,
                    reasoning=reasoning, multimodal_input=mm,
                ),
            ),
        ),
    )


def router_with(**adapters):
    return ModelRouter({k: StubAdapter(v) for k, v in adapters.items()})


# -- capability mask ---------------------------------------------------------------

def test_candidates_drop_models_missing_required_capabilities():
    router = router_with(
        weak=tiny_profile("weak", "weak-small", tools=False, mm=False, reasoning=False),
        strong=build_minimax_profile(),
    )
    pool = {c.model_id: c.dropped for c in router.candidates(RoutingSignal(needs_tools=True, needs_multimodal=True, needs_reasoning=True))}
    assert pool["weak-small"] == "no tool calling"
    assert pool["MiniMax-M4"] == ""  # M4 advertises tools + multimodal + reasoning


def test_long_context_request_drops_small_windows():
    router = router_with(
        small=tiny_profile("small", "small-model", context=32_000),
        big=build_mimo_profile(),
    )
    pool = {c.model_id: c.dropped for c in router.candidates(RoutingSignal(needs_long_context=True))}
    assert pool["small-model"] == "context window below request needs"
    assert pool["mimo-v2.6-pro"] == ""


def test_unhealthy_provider_is_masked_with_reason():
    router = router_with(minimax=build_minimax_profile(), mimo=build_mimo_profile())
    for _ in range(3):
        router.health.record_failure("minimax", "timeout")
    pool = {c.model_id: c.dropped for c in router.candidates(RoutingSignal())}
    assert all(pool[m].startswith("provider unhealthy (timeout)") for m in
               ("MiniMax-M4", "MiniMax-M4-Highspeed", "MiniMax-M3.1-Flash"))
    assert pool["mimo-v2.6-pro"] == ""


def test_rate_budget_exhaustion_marks_candidates_dropped():
    router = ModelRouter(
        {"minimax": StubAdapter(build_minimax_profile())},
        rate_windows={"minimax": RateWindow(max_per_minute=1)},
    )
    # one window hit is consumed per model scanned: MiniMax ships three models,
    # so with a budget of 1 exactly the first stays eligible.
    pool = router.candidates(RoutingSignal())
    assert [c.dropped for c in pool] == ["", "provider rate budget exhausted", "provider rate budget exhausted"]


# -- selection refusals --------------------------------------------------------------

def test_no_provider_configured_refuses():
    with pytest.raises(RoutingRefusal) as excinfo:
        ModelRouter({}).select(RoutingSignal())
    assert excinfo.value.code == "NO_PROVIDER_CONFIGURED"


def test_manual_mode_requires_an_explicit_model():
    router = router_with(minimax=build_minimax_profile())
    with pytest.raises(RoutingRefusal) as excinfo:
        router.select(RoutingSignal(), mode="manual")
    assert excinfo.value.code == "MODEL_REQUIRED"


def test_manual_mode_never_substitutes_silently():
    router = router_with(minimax=build_minimax_profile())
    with pytest.raises(RoutingRefusal) as excinfo:
        router.select(RoutingSignal(), mode="manual", requested_model="gpt-ever-after")
    assert excinfo.value.code == "MODEL_UNAVAILABLE"
    # an unconfigured provider's model must also refuse, not swap
    router2 = router_with(minimax=build_minimax_profile(), mimo=tiny_profile("mimo", "mimo-only"))
    router2.health.record_failure("mimo", "server")
    router2.health.record_failure("mimo", "server")
    router2.health.record_failure("mimo", "server")
    with pytest.raises(RoutingRefusal) as excinfo:
        router2.select(RoutingSignal(), mode="manual", requested_model="mimo-only")
    assert excinfo.value.code == "MODEL_UNAVAILABLE"
    assert "unhealthy" in excinfo.value.message


def test_manual_happy_path_states_explicit_selection():
    router = router_with(minimax=build_minimax_profile())
    decision = router.select(RoutingSignal(), mode="manual", requested_model="MiniMax-M3.1-Flash")
    assert decision.provider_id == "minimax" and decision.mode == "manual"
    assert decision.reason == "explicit user selection of MiniMax-M3.1-Flash"


def test_auto_with_every_candidate_dropped_refuses_with_reasons():
    router = router_with(weak=tiny_profile("weak", "weak-small", tools=False))
    with pytest.raises(RoutingRefusal) as excinfo:
        router.select(RoutingSignal(needs_tools=True))
    assert excinfo.value.code == "ALL_PROVIDERS_UNAVAILABLE"
    assert "no tool calling" in excinfo.value.message


# -- explainable auto ranking ----------------------------------------------------------

def test_auto_without_measured_data_says_declared_policy_tier():
    router = router_with(minimax=build_minimax_profile(), mimo=build_mimo_profile())
    decision = router.select(RoutingSignal())
    assert "declared policy tier (no measured quality data yet — see model test suite)" in decision.reason
    # tier-2 models tie; the deterministic tie-break is the model id
    assert decision.model_id in {"MiniMax-M4", "MiniMax-M4-Highspeed", "mimo-v2.6-pro", "mimo-v2.6-pro-ultraspeed"}


def test_measured_quality_beats_declared_tier():
    quality = QualityLedger()
    for _ in range(6):
        quality.record("MiniMax-M3.1-Flash", "general", passed=True)
    # every rival (including unmeasured tier-2 models) gets measured weak results,
    # so the winner can only come from the measured numbers, not the id tie-break.
    for rival in ("MiniMax-M4", "MiniMax-M4-Highspeed", "mimo-v2.6-pro", "mimo-v2.6-pro-ultraspeed"):
        quality.record(rival, "general", passed=True)
        for _ in range(4):
            quality.record(rival, "general", passed=False)
    router = ModelRouter(
        {"minimax": StubAdapter(build_minimax_profile()), "mimo": StubAdapter(build_mimo_profile())},
        quality=quality,
    )
    decision = router.select(RoutingSignal())
    assert decision.model_id == "MiniMax-M3.1-Flash"  # measured 1.00 beats unmeasured tier 2
    assert decision.reason.startswith("measured CUBI suite quality")
    best = [c for c in decision.considered if c.model_id == "MiniMax-M3.1-Flash"][0]
    assert best.score_parts[0] == "quality:1.00"


def test_speed_preference_breaks_quality_ties():
    router = router_with(minimax=build_minimax_profile())
    decision = router.select(RoutingSignal(prefers_speed=True))
    assert decision.model_id.endswith("Highspeed")  # same tier 2, declared speed 2 > 0
    assert "speed preference on" in decision.reason


def test_neutral_speed_token_does_not_crash_ranking():
    # historical regression: "speed:neutral" is not an integer
    router = router_with(minimax=build_minimax_profile())
    decision = router.select(RoutingSignal(prefers_speed=False))
    assert decision.model_id  # selection completed


def test_decision_description_is_ui_facts_only():
    router = router_with(minimax=build_minimax_profile())
    described = router.select(RoutingSignal()).describe()
    assert described["mode"] == "auto"
    row = described["considered"][0]
    assert set(row) == {"provider", "model", "dropped", "score"}


# -- failover permission matrix (§9) -----------------------------------------------------

@pytest.mark.parametrize("kind", [ErrorKind.TIMEOUT, ErrorKind.NETWORK, ErrorKind.SERVER])
def test_failover_allowed_only_for_transient_infrastructure_errors(kind):
    router = router_with(minimax=build_minimax_profile())
    assert router.failover_allowed(mode="auto", error_kind=kind, executed_tools_this_turn=False)


@pytest.mark.parametrize("kind,reason", [
    (ErrorKind.AUTH, "auth errors must never chase other credentials"),
    (ErrorKind.RATE_LIMIT, "rate limits must never loop across providers"),
    (ErrorKind.INVALID_RESPONSE, "a refusal does not improve by switching"),
    (ErrorKind.CONFIGURATION, "local misconfiguration is not the provider's fault"),
    (ErrorKind.CANCELLED, "the caller asked to stop"),
])
def test_failover_denied_for_kinds_that_must_not_switch(kind, reason):
    router = router_with(minimax=build_minimax_profile())
    assert not router.failover_allowed(mode="auto", error_kind=kind, executed_tools_this_turn=False), reason


def test_failover_denied_in_manual_mode():
    router = router_with(minimax=build_minimax_profile())
    assert not router.failover_allowed(mode="manual", error_kind=ErrorKind.TIMEOUT, executed_tools_this_turn=False)


def test_failover_denied_once_tools_executed_this_turn():
    router = router_with(minimax=build_minimax_profile())
    assert not router.failover_allowed(mode="auto", error_kind=ErrorKind.TIMEOUT, executed_tools_this_turn=True)


# -- health / rate / quality primitives ---------------------------------------------------

def test_health_board_state_progression():
    board = HealthBoard()
    assert board.state("minimax").as_dict()["state"] == "ok"
    board.record_failure("minimax", "timeout")
    assert board.state("minimax").as_dict()["state"] == "degraded"
    board.record_failure("minimax", "timeout")
    board.record_failure("minimax", "network")
    assert board.state("minimax").down
    assert board.snapshot()["minimax"]["state"] == "down"
    assert board.snapshot()["minimax"]["last_error"] == "network"
    board.record_success("minimax")
    assert board.state("minimax").as_dict()["state"] == "ok"


def test_rate_window_is_sliding_not_cumulative():
    window = RateWindow(max_per_minute=2)
    assert window.allow() and window.allow()
    assert not window.allow()
    # age out both hits by rewinding the internal deque timestamps
    window._hits[0] -= 61.0
    window._hits[1] -= 61.0
    assert window.allow()


def test_quality_ledger_only_counts_runs_that_happened():
    ledger = QualityLedger()
    assert ledger.rate("MiniMax-M4", "schedule-analysis") is None  # unknown, never 0.0
    ledger.load([
        {"model_id": "MiniMax-M4", "task_class": "schedule-analysis", "passed": True},
        {"model_id": "MiniMax-M4", "task_class": "schedule-analysis", "passed": False},
    ])
    assert ledger.rate("MiniMax-M4", "schedule-analysis") == pytest.approx(0.5)


def test_router_reads_health_and_rate_state_live():
    # a router built after failures sees them; health/rate are shared state, not snapshots
    router = router_with(minimax=build_minimax_profile())
    router.health.record_failure("minimax", "timeout")
    router.health.record_failure("minimax", "timeout")
    router.health.record_failure("minimax", "timeout")
    with pytest.raises(RoutingRefusal) as excinfo:
        router.select(RoutingSignal())
    assert excinfo.value.code == "ALL_PROVIDERS_UNAVAILABLE"


def test_candidates_are_scanned_in_provider_order_and_never_invent_providers():
    router = router_with(zeta=build_mimo_profile(), alpha=build_minimax_profile())
    providers = [c.provider_id for c in router.candidates(RoutingSignal())]
    order = list(dict.fromkeys(providers))  # dedup keeping first-seen order
    assert order == sorted(set(providers))  # deterministic provider scan order
    assert set(providers) == {"alpha", "zeta"}

# -- mission 63842 §6/§7: operator default provider -------------------------------
# A stated policy preference used ONLY when quality and speed fully tie; it must
# never outrank measured quality and must always announce itself in the reason.

def test_operator_default_provider_breaks_full_ties_and_says_so():
    adapters = {
        "alpha": StubAdapter(tiny_profile("alpha", "a-model")),
        "zeta": StubAdapter(tiny_profile("zeta", "z-model")),
    }
    plain = ModelRouter(dict(adapters))
    assert plain.select(RoutingSignal()).provider_id == "zeta"  # deterministic id fallback, no quality claim
    defaulted = ModelRouter(dict(adapters), default_provider_id="alpha")
    decision = defaulted.select(RoutingSignal())
    assert decision.provider_id == "alpha" and decision.model_id == "a-model"
    assert "full rank tie broken by operator default provider alpha" in decision.reason


def test_operator_default_never_outranks_measured_quality():
    adapters = {
        "alpha": StubAdapter(tiny_profile("alpha", "a-model")),
        "zeta": StubAdapter(tiny_profile("zeta", "z-model")),
    }
    ledger = QualityLedger()
    ledger.record("z-model", "general", passed=True)
    router = ModelRouter(adapters, quality=ledger, default_provider_id="alpha")
    decision = router.select(RoutingSignal())
    assert decision.provider_id == "zeta"  # measured 1.00 beats the defaulted tie preference
    assert "default provider" not in decision.reason

# -- mission 63842 §7: declared cost as a tie preference, never a quality claim --
# Prices are marketing list prices from each provider's own pricing page
# (re-read 2026-12-29). The cost component sits AFTER quality and speed in the
# rank, fires only on token-heavy requests, and an undeclared price is treated
# as the dearest known model so "no published price" never reads as "cheapest".

def test_cost_preference_breaks_same_tier_ties_toward_list_price():
    router = router_with(minimax=build_minimax_profile())
    plain = router.select(RoutingSignal())
    assert plain.model_id == "MiniMax-M4-Highspeed"  # tier tie decided by the id fallback only
    costed = router.select(RoutingSignal(prefers_cost=True))
    assert costed.model_id == "MiniMax-M4"  # $3.90/M beats $7.80/M at the identical tier
    assert "cost preference on (declared list prices, tie-break only)" in costed.reason


def test_cost_never_demotes_a_higher_quality_tier():
    router = router_with(minimax=build_minimax_profile())
    decision = router.select(RoutingSignal(prefers_cost=True))
    # MiniMax-M3.1-Flash is by far the cheapest ($0.75/M) but sits one declared
    # tier below the flagships; the quality component leads and it must lose.
    assert decision.model_id != "MiniMax-M3.1-Flash"
    assert decision.model_id == "MiniMax-M4"


def test_undeclared_price_never_masquerades_as_cheapest():
    ledger = QualityLedger()
    ledger.record("mimo-v2.6-pro", "general", passed=True)  # measured 1.00, price $1.305
    ledger.record("unpriced-model", "general", passed=True)  # measured 1.00, no published price
    router = ModelRouter(
        {
            "known": StubAdapter(tiny_profile("known", "mimo-v2.6-pro")),
            "unk": StubAdapter(tiny_profile("unk", "unpriced-model")),
        },
        quality=ledger,
    )
    plain = router.select(RoutingSignal())
    assert plain.model_id == "unpriced-model"  # pure id fallback, price not consulted
    costed = router.select(RoutingSignal(prefers_cost=True))
    assert costed.model_id == "mimo-v2.6-pro"  # undeclared ranks behind every declared price
    assert "cost preference on" in costed.reason


def test_cost_component_is_scored_only_when_the_signal_prefers_it():
    router = router_with(minimax=build_minimax_profile())
    neutral = {c.model_id: c.score_parts for c in router.candidates(RoutingSignal())}
    assert neutral["MiniMax-M4"][2] == "cost:neutral"
    costed = {c.model_id: c.score_parts for c in router.candidates(RoutingSignal(prefers_cost=True))}
    assert costed["MiniMax-M4"][2] == "cost:3.90"  # 0.80 input + 3.10 output per 1M
    assert costed["MiniMax-M3.1-Flash"][2] == "cost:0.75"
    assert costed["MiniMax-M4-Highspeed"][2] == "cost:7.80"
