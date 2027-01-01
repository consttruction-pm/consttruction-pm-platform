"""Mission 83419 WP-B — the AI-spending gate, separate from project licenses.

63844 G3 found that ``/ai/provider/chat`` — the one route that consumes the
owner's provider balance — asked only "may you READ this project?". Reading a
schedule page and charging a provider account are different consents, and the
commerce policy behind that second consent is the owner's to write (63844 G6).
This WP installs the SEAM and its guarantees, not a tariff:

* absent a policy, today's behaviour is kept and NAMED (default-allow);
* with a policy, denial happens before selection memory, before any provider
  call, and the turn is audited as metadata only — never the prompt;
* a hook that raises, is malformed, or answers nonsense DENIES (fail-closed);
* the project license is still evaluated first: an outsider never reaches the
  entitlement hook at all;
* the read-only status route stays free under an operator hold — it consumes
  no tokens.
"""

from __future__ import annotations

import ast
from pathlib import Path

from construction_pm.ai_entitlements import (
    ENTITLEMENT_CONTRACT_VERSION,
    AIEntitlementDecision,
    DefaultAllowAIUsage,
    DenyAllAIUsage,
    evaluate_ai_entitlement,
)
from tests.test_ai_providers_http import build, call, jdoc

COMPOSITION = (
    Path(__file__).parents[1] / "src" / "construction_pm" / "http" / "production_composition.py"
)

CHAT_PATH = "/api/projects/p1/ai/provider/chat"
STATUS_PATH = "/api/projects/p1/ai/provider/status"
CHAT_BODY = {"expected_revision": 2, "message": "how is a-1?", "language": "en"}

SCOPE = dict(tenant_id="t1", subject_id="u1", project_id="p1")


def _events(conn):
    return conn.execute("select event_type, event_json from ai_action_audit_events").fetchall()


class _Hook:
    """Records the scope it was asked about; answers however the test says."""

    def __init__(self, decision=None, *, raises=False, mapping=None):
        self.asks: list[dict] = []
        self.decision = decision
        self.mapping = mapping
        self.raises = raises

    def check(self, **scope):
        self.asks.append(scope)
        if self.raises:
            raise RuntimeError("policy store unreachable")
        if self.mapping is not None:
            return self.mapping
        return self.decision


# -- the seam module itself ---------------------------------------------------------

def test_absent_policy_is_named_default_allow():
    decision = evaluate_ai_entitlement(None, **SCOPE)
    assert decision.allowed is True
    assert decision.reason == "no_entitlement_policy_installed"
    assert decision.source == "default-allow"
    assert DefaultAllowAIUsage().check(**SCOPE).allowed is True


def test_operator_hold_denies_with_a_bounded_reason():
    hold = DenyAllAIUsage(reason="x" * 400)
    decision = evaluate_ai_entitlement(hold, **SCOPE)
    assert decision.allowed is False and decision.source == "deny-all"
    assert len(decision.reason) <= 120  # audit-safe: metadata is capped, never the prompt
    projection = decision.as_dict()
    assert projection["contract_version"] == ENTITLEMENT_CONTRACT_VERSION
    assert set(projection) == {"contract_version", "allowed", "reason", "source"}


def test_evaluation_fails_closed_on_every_misbehaviour():
    assert evaluate_ai_entitlement(object(), **SCOPE).allowed is False          # no check()
    assert evaluate_ai_entitlement(_Hook(raises=True), **SCOPE).allowed is False  # hook down
    bad = evaluate_ai_entitlement(_Hook(mapping={"allowed": "yes"}), **SCOPE)
    assert bad.allowed is False and bad.reason == "AI_ENTITLEMENT_BAD_DECISION"
    assert evaluate_ai_entitlement(_Hook(mapping=42), **SCOPE).allowed is False
    failed = evaluate_ai_entitlement(_Hook(raises=True), **SCOPE)
    assert failed.source == "fail-closed" and failed.reason == "AI_ENTITLEMENT_HOOK_FAILED"
    invalid = evaluate_ai_entitlement(object(), **SCOPE)
    assert invalid.reason == "AI_ENTITLEMENT_HOOK_INVALID"


def test_mapping_decisions_are_honoured_both_directions():
    allow = evaluate_ai_entitlement(
        _Hook(mapping={"allowed": True, "reason": "within_budget", "source": "plan-team"}), **SCOPE
    )
    assert (allow.allowed, allow.source) == (True, "plan-team")
    deny = evaluate_ai_entitlement(_Hook(mapping={"allowed": False}), **SCOPE)
    assert deny.allowed is False and deny.source == "hook-mapping"
    passthrough = evaluate_ai_entitlement(
        _Hook(decision=AIEntitlementDecision(allowed=False, reason="credit_hold", source="plan")),
        **SCOPE,
    )
    assert (passthrough.allowed, passthrough.reason, passthrough.source) == (False, "credit_hold", "plan")


# -- the route, end to end through the real dispatcher ---------------------------------

def test_no_policy_installed_chat_behaves_exactly_as_before():
    routes, conn, _store, a1, _runtime, _service = build()
    status, _, body = call(routes, CHAT_PATH, CHAT_BODY)
    assert status == 200 and jdoc(body)["kind"] == "answer"
    assert len(a1.reqs) == 1  # the provider was contacted, as it always was
    types = {event for event, _ in _events(conn)}
    assert "provider_turn_requested" in types and "provider_turn_answered" in types
    assert "provider_turn_entitlement_denied" not in types


def test_operator_hold_blocks_the_spend_before_anything_is_asked():
    hook = DenyAllAIUsage(reason="billing_hold")
    routes, conn, _store, a1, _runtime, service = build(entitlements=hook)
    status, _, body = call(routes, CHAT_PATH, {
        "expected_revision": 2, "message": "SPEND-MARKER please charge the account",
        "language": "en", "mode": "manual", "model": "MiniMax-M4",
    })
    assert status == 403 and jdoc(body)["code"] == "AI_USAGE_NOT_ENTITLED"
    assert a1.reqs == []  # zero provider contact, zero tokens, zero cost
    # remember_selection sits behind the gate: a denied manual choice must not
    # even change what the next allowed turn would route to.
    assert service.selection_for(_ctx_for(service)) == {"mode": "auto", "model": ""}
    events = _events(conn)
    types = {event for event, _ in events}
    assert "provider_turn_entitlement_denied" in types
    assert "provider_turn_requested" not in types
    denial_blob = next(blob for event, blob in events if event == "provider_turn_entitlement_denied")
    assert "billing_hold" in denial_blob
    assert "SPEND-MARKER" not in denial_blob  # metadata only, same hygiene as the turn events


def _ctx_for(service):
    from tests.test_ai_providers_turn import admin_context

    return admin_context()


def test_hook_scope_is_the_acting_identity_not_the_prompt():
    hook = _Hook(mapping={"allowed": True})
    routes, _conn, _store, a1, _runtime, _service = build(entitlements=hook)
    status, _, body = call(routes, CHAT_PATH, CHAT_BODY)
    assert status == 200 and len(a1.reqs) == 1
    assert hook.asks == [dict(tenant_id="t1", subject_id="u1", project_id="p1")]


def test_denial_is_per_identity_a_two_way_street():
    class _PerSubject:
        def check(self, *, tenant_id, subject_id, project_id):
            return AIEntitlementDecision(allowed=subject_id != "u1", reason="plan")

    routes, _conn, _store, _a1, _runtime, _service = build(entitlements=_PerSubject())
    status, _, body = call(routes, CHAT_PATH, CHAT_BODY, session="session-admin")
    assert status == 403 and jdoc(body)["code"] == "AI_USAGE_NOT_ENTITLED"
    # the same route on the same project for an entitled subject still answers
    routes2, _c2, _s2, a12, _r2, _sv2 = build(entitlements=_PerSubject())
    status2, _, body2 = call(routes2, CHAT_PATH, CHAT_BODY, session="session-viewer")
    assert status2 == 200 and jdoc(body2)["kind"] == "answer"
    assert len(a12.reqs) == 1


def test_engineering_license_is_evaluated_first():
    hook = _Hook(mapping={"allowed": True})
    routes, _conn, _store, a1, _runtime, _service = build(entitlements=hook)
    status, _, body = call(routes, CHAT_PATH, CHAT_BODY, session="session-outsider")
    assert status == 403 and jdoc(body)["code"] != "AI_USAGE_NOT_ENTITLED"
    assert a1.reqs == []
    assert hook.asks == []  # a non-member never even reaches the spending question


def test_read_only_status_stays_available_under_a_hold():
    routes, _conn, _store, a1, _runtime, _service = build(entitlements=DenyAllAIUsage())
    status, _, body = call(routes, STATUS_PATH, None, "GET")
    assert status == 200 and jdoc(body)["enabled"] is True
    assert a1.reqs == []  # and status itself spends nothing


def test_stale_revision_holds_behind_the_gate():
    # the entitlement question is cheaper than the revision conflict path:
    # an une entitled caller learns about the hold, not about the revision.
    routes, _conn, _store, _a1, _runtime, _service = build(entitlements=DenyAllAIUsage())
    status, _, body = call(routes, CHAT_PATH, {**CHAT_BODY, "expected_revision": 999})
    assert status == 403 and jdoc(body)["code"] == "AI_USAGE_NOT_ENTITLED"


# -- composition forwards the seam -----------------------------------------------------

def test_composition_accepts_and_forwards_the_entitlements_seam():
    tree = ast.parse(COMPOSITION.read_text(encoding="utf-8"))
    function = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "build_project_lifecycle_wsgi_app"
    )
    accepted = [arg.arg for arg in [*function.args.posonlyargs, *function.args.args,
                                    *function.args.kwonlyargs]]
    assert "ai_usage_entitlements" in accepted
    routes_call = next(
        node for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name) and node.func.id == "ProjectLifecycleHttpRoutes"
    )
    bound = {kw.arg: ast.unparse(kw.value) for kw in routes_call.keywords if kw.arg}
    assert bound.get("ai_usage_entitlements") == "ai_usage_entitlements"
