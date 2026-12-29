"""Mission 63842 §11 — the provider status ladder, machine-checkable.

Seven rungs, strictly cumulative: a model may only ever be RECORDED at the
highest rung whose evidence chain is complete, and an attempt to record higher
is clamped and reported, never accepted. The rule this module exists to make
un-skippable is «never record higher without passing prior»: a reachability
probe is not a connection, a connection is not a tool call, and no amount of
LOCAL_RUNTIME scripting earns a LIVE rung — evidence tokens come only from
real executions (an authenticated health completion, the §8 live-read suite,
live rows of the §10 quality suite).

Tokens (supplied by whoever records evidence, never inferred here):
  credential      — a real key exists server-side (presence-only census)
  connection      — one authenticated completion round-trip succeeded
  tool_call       — one canonical-gateway tool executed on a live turn
  multi_turn      — a live multi-turn conversation replayed tool results
  live_reads_10   — the §8 ten-step protocol passed with grounded reads
  quality_live    — the §10 cheap suite ran LIVE for this exact model id
"""

from __future__ import annotations

from typing import Dict, FrozenSet, Iterable, List, Set, Tuple

LADDER: Tuple[str, ...] = (
    "NOT_CONFIGURED",
    "CONFIGURED",
    "CONNECTION_TESTED",
    "TOOL_CALL_TESTED",
    "MULTI_TURN_TESTED",
    "CUBI_READ_VERIFIED",
    "LIVE_VERIFIED",
)

# Cumulative required-token set for each rung above the floor; index i belongs
# to LADDER[i + 1]. CUMULATIVE by construction: each entry contains the last.
_REQUIRED_TOKENS: Tuple[FrozenSet[str], ...] = (
    frozenset({"credential"}),
    frozenset({"credential", "connection"}),
    frozenset({"credential", "connection", "tool_call"}),
    frozenset({"credential", "connection", "tool_call", "multi_turn"}),
    frozenset({"credential", "connection", "tool_call", "multi_turn", "live_reads_10"}),
    frozenset(
        {"credential", "connection", "tool_call", "multi_turn", "live_reads_10", "quality_live"}
    ),
)

_REQUIRED_BY_RUNG: Dict[str, FrozenSet[str]] = {
    LADDER[i + 1]: required for i, required in enumerate(_REQUIRED_TOKENS)
}


def highest_supported(evidence: Iterable[str]) -> str:
    """The highest rung the given evidence legitimately supports. The walk
    stops at the FIRST missing token, so a later token can never jump the
    queue (no-skip): {credential, tool_call} without connection is still
    CONFIGURED."""
    have: Set[str] = set(evidence)
    rung = LADDER[0]
    for candidate in LADDER[1:]:
        if _REQUIRED_BY_RUNG[candidate] <= have:
            rung = candidate
        else:
            break
    return rung


def missing_for(desired: str, evidence: Iterable[str]) -> Tuple[str, ...]:
    """The exact evidence tokens still needed to legitimately claim desired."""
    if desired not in LADDER:
        raise ValueError(f"unknown ladder rung {desired!r}")
    required = _REQUIRED_BY_RUNG.get(desired, frozenset())
    return tuple(sorted(required - set(evidence)))


def validated_record(desired: str, evidence: Iterable[str]) -> Dict[str, object]:
    """Audit record for one model: the claimed rung clamped to what the
    evidence actually supports, with every missing token named. Recording is
    honest or it is not recording — a clamped record states the gap instead of
    silently inflating the status."""
    if desired not in LADDER:
        raise ValueError(f"unknown ladder rung {desired!r}")
    have: Set[str] = set(evidence)
    supported = highest_supported(have)
    clamped = LADDER.index(desired) > LADDER.index(supported)
    missing: List[str] = list(missing_for(desired, have)) if clamped else []
    return {
        "claimed": desired,
        "recorded": supported,
        "clamped": clamped,
        "missing_evidence": missing,
    }


__all__ = ["LADDER", "highest_supported", "missing_for", "validated_record"]
