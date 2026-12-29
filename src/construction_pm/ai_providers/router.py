"""Rule-based, explainable model router (mission 63841 section 8/9).

The policy is deliberately NOT an opaque scorer: every selection returns the
criteria that fired and every candidate that was dropped, so the UI can say
"why this model". If no measured quality data exists for a model, the router
says so in its reason instead of inventing an intelligence claim.

Manual mode never substitutes silently; Auto mode may fail over only under
the conditions in ``failover_allowed`` — never on auth errors, never when the
turn has already emitted a tool call whose effect is uncertain, and never to
a model with fewer capabilities than the turn requires.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Mapping, Optional, Sequence, Tuple

from .contracts import ErrorKind, ModelCapabilities, ProviderProfile


@dataclass(frozen=True)
class RoutingSignal:
    """Server-derived request shape. No provider sees these flags — only the
    router does — so they cannot smuggle authority to a model."""

    needs_tools: bool = True
    needs_reasoning: bool = False
    needs_long_context: bool = False
    needs_multimodal: bool = False
    prefers_speed: bool = False
    prefers_cost: bool = False
    estimated_tokens: int = 0
    task_class: str = "general"  # matches the CUBI model-quality suite


@dataclass(frozen=True)
class Candidate:
    provider_id: str
    model_id: str
    display_name: str
    dropped: str = ""       # empty = eligible
    score_parts: Tuple[str, ...] = ()


@dataclass(frozen=True)
class RoutingDecision:
    provider_id: str
    model_id: str
    mode: str               # auto|manual
    reason: str
    considered: Tuple[Candidate, ...] = ()
    switched_from: str = ""

    def describe(self) -> Mapping[str, object]:
        return {
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "mode": self.mode,
            "reason": self.reason,
            "switched_from": self.switched_from,
            "considered": [
                {"provider": c.provider_id, "model": c.model_id, "dropped": c.dropped, "score": list(c.score_parts)}
                for c in self.considered
            ],
        }


class RoutingRefusal(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class HealthState:
    consecutive_failures: int = 0
    last_error: str = ""
    last_success_at: float = 0.0
    last_failure_at: float = 0.0

    @property
    def down(self) -> bool:
        return self.consecutive_failures >= 3

    def as_dict(self) -> Dict[str, object]:
        return {
            "consecutive_failures": self.consecutive_failures,
            "last_error": self.last_error,
            "last_success_at": self.last_success_at or None,
            "last_failure_at": self.last_failure_at or None,
            "state": "down" if self.down else ("degraded" if self.consecutive_failures else "ok"),
        }


class HealthBoard:
    def __init__(self) -> None:
        self._states: Dict[str, HealthState] = {}

    def state(self, key: str) -> HealthState:
        return self._states.setdefault(key, HealthState())

    def record_success(self, key: str) -> None:
        st = self.state(key)
        st.consecutive_failures = 0
        st.last_error = ""
        st.last_success_at = time.time()

    def record_failure(self, key: str, error_kind: str) -> None:
        st = self.state(key)
        st.consecutive_failures += 1
        st.last_error = error_kind
        st.last_failure_at = time.time()

    def snapshot(self) -> Dict[str, Dict[str, object]]:
        return {key: st.as_dict() for key, st in self._states.items()}


class RateWindow:
    """Sliding-window counter to honour provider RPM caps (documented: MiMo
    account RPM 100). Purely protective; never a queue that blocks forever."""

    def __init__(self, *, max_per_minute: int = 60) -> None:
        self.max_per_minute = max_per_minute
        self._hits: Deque[float] = deque()

    def allow(self) -> bool:
        now = time.time()
        while self._hits and now - self._hits[0] > 60.0:
            self._hits.popleft()
        if len(self._hits) >= self.max_per_minute:
            return False
        self._hits.append(now)
        return True


@dataclass
class QualityRecord:
    task_class: str
    attempts: int = 0
    passed: int = 0

    @property
    def rate(self) -> Optional[float]:
        return (self.passed / self.attempts) if self.attempts else None


class QualityLedger:
    """Measured CUBI-suite outcomes per (model, task_class). Fed only by real
    test runs — until data exists the router reports it as unknown."""

    def __init__(self) -> None:
        self._records: Dict[Tuple[str, str], QualityRecord] = {}

    def record(self, model_id: str, task_class: str, *, passed: bool) -> None:
        rec = self._records.setdefault((model_id, task_class), QualityRecord(task_class))
        rec.attempts += 1
        rec.passed += 1 if passed else 0

    def rate(self, model_id: str, task_class: str) -> Optional[float]:
        rec = self._records.get((model_id, task_class))
        return rec.rate if rec else None

    def load(self, rows: Sequence[Mapping[str, object]]) -> None:
        for row in rows:
            self.record(str(row["model_id"]), str(row["task_class"]), passed=bool(row.get("passed")))


# Declared speed preference (documented marketing speeds, not measured):
_SPEED_ORDER = {
    "MiniMax-M4-Highspeed": 2,
    "MiniMax-M3.1-Flash": 1,
    "mimo-v2.6-pro-ultraspeed": 2,
    "mimo-v2.6-flash": 1,
}
# Reference ordering for tie-break when quality data is absent. Documented
# positioning on 2026-12-29; explicitly a policy default, not a benchmark.
_QUALITY_TIER = {
    "MiniMax-M4": 2,
    "MiniMax-M4-Highspeed": 2,
    "MiniMax-M3.1-Flash": 1,
    "mimo-v2.6-pro": 2,
    "mimo-v2.6-pro-ultraspeed": 2,
    "mimo-v2.6-flash": 1,

}

# Declared list price in USD per 1M tokens (input+output, non-cached, pay-as-
# you-go), re-read from each provider's own pricing page on 2026-12-29:
#   MiniMax https://platform.minimax.io/docs/pricing/overview
#   MiMo    https://mimo.mi.com/docs/zh-CN/price/pay-as-you-go (overseas table)
# These are marketing list prices, NOT a measured spend and NOT a quality claim
# — a cheaper model is never assumed worse. The cost signal only breaks a tie
# between same-quality candidates when the request is token-heavy, so it saves
# money without ever demoting a better model. Undeclared ids score 0 (neutral).
_DECLARE_PRICE_PER_1M = {
    "MiniMax-M4": 0.80 + 3.10,
    "MiniMax-M4-Highspeed": 1.60 + 6.20,
    "MiniMax-M3.1-Flash": 0.15 + 0.60,
    "mimo-v2.6-pro": 0.435 + 0.87,
    "mimo-v2.6-pro-ultraspeed": 4.35 + 8.7,
    "mimo-v2.6-flash": 0.14 + 0.28,
}


def declared_cost(model_id: str) -> Optional[float]:
    return _DECLARE_PRICE_PER_1M.get(model_id)


# An undeclared list price is NOT a free pass: it is treated as the dearest
# declared model, so "no published price" can never masquerade as "cheapest".
_UNDECLARED_COST = -(max(_DECLARE_PRICE_PER_1M.values()) + 1.0)


class ModelRouter:
    def __init__(
        self,
        adapters: Mapping[str, object],
        *,
        health: Optional[HealthBoard] = None,
        quality: Optional[QualityLedger] = None,
        rate_windows: Optional[Dict[str, RateWindow]] = None,
        now=None,
        default_provider_id: Optional[str] = None,
    ) -> None:
        self.adapters = dict(adapters)
        self.health = health or HealthBoard()
        self.quality = quality or QualityLedger()
        self.rate_windows = rate_windows if rate_windows is not None else {}
        # §6 operator default: a stated policy preference used ONLY to break a
        # full rank tie; it never outranks measured quality or speed.
        self.default_provider_id = default_provider_id or None
        self._now = now or time.time

    # -- capability mask -----------------------------------------------------
    @staticmethod
    def _caps_match(caps: ModelCapabilities, signal: RoutingSignal) -> str:
        if signal.needs_tools and not caps.tool_calling:
            return "no tool calling"
        if signal.needs_multimodal and not caps.multimodal_input:
            return "no multimodal input"
        if signal.needs_reasoning and not caps.reasoning:
            return "no reasoning support"
        return ""

    def _key(self, provider_id: str) -> str:
        return provider_id

    def candidates(self, signal: RoutingSignal) -> Tuple[Candidate, ...]:
        out: List[Candidate] = []
        for provider_id, adapter in sorted(self.adapters.items()):
            profile: ProviderProfile = adapter.profile  # type: ignore[attr-defined]
            for model in profile.models:
                dropped = self._caps_match(model.capabilities, signal)
                if not dropped:
                    st = self.health.state(self._key(provider_id))
                    if st.down:
                        dropped = f"provider unhealthy ({st.last_error})"
                if not dropped:
                    if signal.needs_long_context and model.context_limit < 200_000:
                        dropped = "context window below request needs"
                window = self.rate_windows.get(provider_id)
                score_parts: Tuple[str, ...] = ()
                if not dropped and window is not None and not window.allow():
                    dropped = "provider rate budget exhausted"
                if not dropped:
                    quality_rate = self.quality.rate(model.model_id, signal.task_class)
                    price = declared_cost(model.model_id)
                    cost_part = f"cost:{price:.2f}" if price is not None else "cost:undeclared"
                    score_parts = (
                        f"quality:{quality_rate:.2f}" if quality_rate is not None else f"tier:{_QUALITY_TIER.get(model.model_id, 0)}",
                        f"speed:{_SPEED_ORDER.get(model.model_id, 0)}" if signal.prefers_speed else "speed:neutral",
                        cost_part if signal.prefers_cost else "cost:neutral",
                    )
                out.append(Candidate(provider_id, model.model_id, model.display_name, dropped, score_parts))
        return tuple(out)

    def rank_key(self, candidate: Candidate, signal: RoutingSignal) -> Tuple[float, int, int, str]:
        """Shared ordering key for Auto selection AND failover (higher is
        better, pairs with ``reverse=True``).

        Quality leads: the measured suite rate when the ledger has data,
        otherwise the declared tier — never the model id. Cost (declared list
        price, cheaper first) joins only when the signal prefers it, and only
        after quality and speed. The third-tier components are the §6 operator
        default-provider preference, active only when the quality/speed/cost
        components tie, then the deterministic model_id fallback which states
        no quality claim and must not become the primary ordering anywhere.
        """
        has_quality = bool(candidate.score_parts) and candidate.score_parts[0].startswith("quality:")
        qval = float(candidate.score_parts[0].split(":", 1)[1]) if has_quality else _QUALITY_TIER.get(candidate.model_id, 0) / 2.0
        sval = 0
        if signal.prefers_speed and len(candidate.score_parts) > 1 and candidate.score_parts[1].startswith("speed:"):
            token = candidate.score_parts[1].split(":", 1)[1]
            sval = int(token) if token.isdigit() else 0
        cval = 0.0
        if signal.prefers_cost and len(candidate.score_parts) > 2 and candidate.score_parts[2].startswith("cost:"):
            token = candidate.score_parts[2].split(":", 1)[1]
            if token == "undeclared":
                cval = _UNDECLARED_COST  # no published price ≠ cheapest
            elif token.replace(".", "", 1).isdigit():
                cval = -float(token)  # cheaper list price ranks higher
        dval = 1 if self.default_provider_id and candidate.provider_id == self.default_provider_id else 0
        return (qval, sval, cval, dval, candidate.model_id)

    def select(self, signal: RoutingSignal, *, mode: str = "auto", requested_model: Optional[str] = None) -> RoutingDecision:
        pool = self.candidates(signal)
        if not pool:
            raise RoutingRefusal("NO_PROVIDER_CONFIGURED", "no AI provider is configured on this server")
        if mode == "manual":
            if not requested_model:
                raise RoutingRefusal("MODEL_REQUIRED", "manual mode needs an explicit model id")
            for cand in pool:
                if cand.model_id == requested_model:
                    if cand.dropped:
                        raise RoutingRefusal("MODEL_UNAVAILABLE", f"{requested_model}: {cand.dropped}")
                    return RoutingDecision(cand.provider_id, cand.model_id, "manual", f"explicit user selection of {cand.model_id}", pool)
            raise RoutingRefusal("MODEL_UNAVAILABLE", f"{requested_model} is not offered by any configured provider")
        eligible = [c for c in pool if not c.dropped]
        if not eligible:
            reasons = "; ".join(f"{c.model_id}: {c.dropped}" for c in pool[:4])
            raise RoutingRefusal("ALL_PROVIDERS_UNAVAILABLE", f"every candidate was dropped ({reasons})")

        best = sorted(eligible, key=lambda c: self.rank_key(c, signal), reverse=True)[0]
        measured = any(part.startswith("quality:") for part in best.score_parts)
        basis = "measured CUBI suite quality" if measured else "declared policy tier (no measured quality data yet — see model test suite)"
        if signal.prefers_cost:
            basis += "; cost preference on (declared list prices, tie-break only)"
        if self.default_provider_id and any(
            c is not best and self.rank_key(c, signal)[:3] == self.rank_key(best, signal)[:3]
            and c.provider_id != best.provider_id
            for c in eligible
        ):
            # Honest basis string (§7): state when the operator default, not a
            # quality signal, decided a genuine tie.
            basis += f"; full rank tie broken by operator default provider {self.default_provider_id}"
        return RoutingDecision(
            best.provider_id, best.model_id, "auto",
            f"{basis}; speed preference {'on' if signal.prefers_speed else 'off'}", pool,
        )

    def failover_allowed(self, *, mode: str, error_kind: ErrorKind, executed_tools_this_turn: bool) -> bool:
        if mode != "auto":
            return False
        if error_kind is ErrorKind.AUTH:
            return False  # never chase credentials across providers
        if error_kind not in (ErrorKind.TIMEOUT, ErrorKind.NETWORK, ErrorKind.SERVER):
            return False  # invalid input/rate limit/repetition do not improve by switching
        if executed_tools_this_turn:
            return False  # a half-executed turn must never be replayed elsewhere
        return True
