"""AI usage entitlement seam (mission 83419 WP-B, closes 63844 gap G3).

Consuming provider tokens is a *spending* act, but until now the only gate on
``/api/projects/<id>/ai/provider/chat`` was ``PROJECT_READ`` — the same
engineering license that reads a schedule page. Whoever may read the project
may, in effect, charge the owner's provider account. That conflates three
decisions the owner has not made yet (63844 G6: plans, credit budgets,
entitlements are commerce decisions, not code defaults).

This module installs the SEAM, not the policy:

* the route asks an injected ``AIUsageEntitlements`` before a turn reaches any
  provider, and NOTHING else — reading the project still works, the native
  assistant (provider-free) still works, the status read still works;
* the shipped default is an explicit ``DefaultAllowAIUsage``: today's
  behaviour, named. No invented tariff, no implicit quota;
* evaluation is fail-CLOSED: a hook that raises, returns a non-decision or a
  malformed mapping denies the turn. A broken entitlement check must never
  silently become a spending pass.

The decision object is metadata-only (reason code, source label) — it is safe
to audit and can never carry conversation content.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Protocol

ENTITLEMENT_CONTRACT_VERSION = "ai-entitlements.v1"


@dataclass(frozen=True)
class AIEntitlementDecision:
    allowed: bool
    reason: str = ""
    source: str = "default"

    def as_dict(self) -> dict:
        return {
            "contract_version": ENTITLEMENT_CONTRACT_VERSION,
            "allowed": self.allowed,
            "reason": self.reason,
            "source": self.source,
        }


class AIUsageEntitlements(Protocol):
    """Answers one question: may THIS identity spend provider tokens on THIS
    project, right now? Synchronous and side-effect free by contract."""

    def check(
        self, *, tenant_id: str, subject_id: str, project_id: str
    ) -> "AIEntitlementDecision | Mapping[str, object]":
        ...


class DefaultAllowAIUsage:
    """The named no-op: no commerce policy is installed, so nothing changes.

    Choosing a plan/credit rule is the owner's decision (63844 G6); this class
    exists so the deployment states its CURRENT behaviour explicitly instead
    of leaving the gate absent.
    """

    def check(self, *, tenant_id: str, subject_id: str, project_id: str) -> AIEntitlementDecision:
        return AIEntitlementDecision(
            allowed=True, reason="no_entitlement_policy_installed", source="default-allow"
        )


class DenyAllAIUsage:
    """Operator hold (maintenance, abuse stop). Denials are audited by the
    route as ``provider_turn_entitlement_denied`` with this source label."""

    def __init__(self, reason: str = "operator_hold") -> None:
        self.reason = reason[:120]

    def check(self, *, tenant_id: str, subject_id: str, project_id: str) -> AIEntitlementDecision:
        return AIEntitlementDecision(allowed=False, reason=self.reason, source="deny-all")


def evaluate_ai_entitlement(
    entitlements: Optional[object],
    *,
    tenant_id: str,
    subject_id: str,
    project_id: str,
) -> AIEntitlementDecision:
    """The single fail-closed funnel every consuming route must use.

    ``None`` is the explicit default-allow seam (no policy installed); an
    installed hook that misbehaves DENIES rather than spends.
    """
    if entitlements is None:
        return DefaultAllowAIUsage().check(
            tenant_id=tenant_id, subject_id=subject_id, project_id=project_id
        )
    check = getattr(entitlements, "check", None)
    if not callable(check):
        return AIEntitlementDecision(
            allowed=False, reason="AI_ENTITLEMENT_HOOK_INVALID", source="fail-closed"
        )
    try:
        raw = check(tenant_id=tenant_id, subject_id=subject_id, project_id=project_id)
    except Exception:
        return AIEntitlementDecision(
            allowed=False, reason="AI_ENTITLEMENT_HOOK_FAILED", source="fail-closed"
        )
    if isinstance(raw, AIEntitlementDecision):
        return raw
    if isinstance(raw, Mapping):
        allowed = raw.get("allowed")
        if isinstance(allowed, bool):
            return AIEntitlementDecision(
                allowed=allowed,
                reason=str(raw.get("reason", ""))[:120],
                source=str(raw.get("source", "hook-mapping"))[:64],
            )
    return AIEntitlementDecision(
        allowed=False, reason="AI_ENTITLEMENT_BAD_DECISION", source="fail-closed"
    )
