"""Mission 63841 §11-B — integration tests for the provider turn gateway.

The gateway is driven end-to-end against the REAL AIActionRuntime (SQLite
store, grants, audit) with scripted adapters: no network, no credentials, no
production data. Nine scenarios run for EVERY shipped provider profile
(MiniMax and Xiaomi MiMo), plus gateway-level rules: wire-name projection from
the one canonical registry, duplicate suppression, provenance on every record
the turn leaves behind, abort semantics, and the honest truncation/cancel
stops.
"""

from __future__ import annotations

import json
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
from construction_pm.ai_providers.minimax import build_minimax_profile
from construction_pm.ai_providers.mimo import build_mimo_profile
from construction_pm.ai_providers.registry import provider_environment_status
from construction_pm.ai_providers.router import ModelRouter, QualityLedger
from construction_pm.ai_providers.transport import AbortFlag
from construction_pm.ai_providers.turn import ProviderTurnService, wire_tool_names

FIXED_NOW = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)


# -- fixtures ---------------------------------------------------------------------

def make_runtime():
    conn = sqlite3.connect(":memory:")
    store = SQLiteAIActionRuntimeStore(conn)

    def read_validate(payload):
        if set(payload) - {"activity_id"}:
            raise ValueError("bad read payload")
        return dict(payload)

    def read_execute(payload, proposal, idem, context):
        return {"activity_id": payload.get("activity_id", "a-1"), "float_hours": -4, "critical": True}

    def write_validate(payload):
        if set(payload) != {"name"} or not str(payload.get("name", "")).strip():
            raise ValueError("bad write payload")
        return {"name": payload["name"].strip()}

    def write_execute(payload, proposal, idem, context):
        raise AssertionError("the provider path must never execute an approval-required tool")

    grants = (
        AIActionPermissionGrant(
            subject_id="u1", tenant_id="t1", project_id="p1", project_revision_id="2",
            resource_domain="activities", operation="read", tool_name="activity.read",
        ),
        AIActionPermissionGrant(
            subject_id="u1", tenant_id="t1", project_id="p1", project_revision_id="2",
            resource_domain="activities", operation="create", tool_name="activity.create",
        ),
    )
    runtime = AIActionRuntime(
        store=store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        audit_sink=store,
        tools=[
            AIActionToolDefinition(
                tool_name="activity.read", action="read", resource_domain="activities",
                requires_human_approval=False, validate_payload=read_validate, execute=read_execute,
                description="Read one activity's live schedule facts.",
                input_schema={"type": "object", "additionalProperties": False,
                              "properties": {"activity_id": {"type": "string"}}},
            ),
            AIActionToolDefinition(
                tool_name="activity.create", action="create", resource_domain="activities",
                requires_human_approval=True, validate_payload=write_validate, execute=write_execute,
                description="Create one activity when all required fields have been supplied.",
                input_schema={"type": "object", "additionalProperties": False, "required": ["name"],
                              "properties": {"name": {"type": "string", "minLength": 1}}},
            ),
        ],
        clock=lambda: FIXED_NOW,
    )
    return runtime, conn


def admin_context(**over):
    base = dict(subject_id="u1", tenant_id="t1", project_id="p1", project_revision_id="2",
                roles=frozenset({"project_admin"}))
    base.update(over)
    return AIActionRuntimeContext(**base)


class ScriptedAdapter:
    """Deterministic stand-in for an HTTP adapter; records every request."""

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


def outcome(tool_calls=(), text=""):
    return ChatOutcome(
        text=text, tool_calls=tuple(tool_calls),
        finish_reason="tool_calls" if tool_calls else "stop",
        usage=Usage(20, 5, 25), provider_id="primary", model_id="primary-model",
        reasoning_content="thinking..." if tool_calls else None,
    )


OTHER_PROFILE = ProviderProfile(
    provider_id="other", display_name="Other", base_url="https://api.other.example/v1",
    auth_styles=(AuthStyle.BEARER,), default_auth_style=AuthStyle.BEARER,
    api_key_env="CUBI_OTHER_KEY", base_url_env="CUBI_OTHER_URL",
    models=(ModelProfile(
        model_id="other-small", display_name="Other Small", context_limit=32_000, output_limit=4096,
        capabilities=ModelCapabilities(streaming=False, tool_calling=True),
    ),),
)


def build_service(primary_profile, primary_script, *, with_other=True, **service_kw):
    runtime, conn = make_runtime()
    a1 = ScriptedAdapter(primary_profile, primary_script)
    adapters = {primary_profile.provider_id: a1}
    a2 = None
    if with_other:
        a2 = ScriptedAdapter(OTHER_PROFILE, [outcome(text="fallback answer")])
        adapters[OTHER_PROFILE.provider_id] = a2
    router = ModelRouter(adapters)
    service = ProviderTurnService(runtime, adapters, router, **service_kw)
    return service, runtime, conn, a1, a2


def proposal_rows(conn):
    return conn.execute(
        "select proposal_id, status, idempotency_key, proposal_json, payload_json from ai_action_proposals"
    ).fetchall()


PROVIDERS = [build_minimax_profile(), build_mimo_profile()]
PROVIDER_IDS = ["minimax", "xiaomi-mimo"]


# -- wire-name projection (§5: one canonical registry, provider-safe names) ----------

def test_wire_names_project_dots_to_hyphens_and_stay_injective():
    mapping = wire_tool_names(["activity.read", "activity.create"])
    assert mapping == {"activity-read": "activity.read", "activity-create": "activity.create"}


def test_wire_names_collision_falls_back_to_hash_suffix():
    mapping = wire_tool_names(["a.b", "a-b"])
    assert len(mapping) == 2 and len(set(mapping.values())) == 2
    assert mapping["a-b"] == "a.b"
    hashed = [w for w in mapping if w != "a-b"][0]
    assert hashed.startswith("a-b-")  # stable sha1 tail keeps it injective


def test_wire_names_overlong_or_unsafe_results_are_sanitised():
    mapping = wire_tool_names(["x" * 70, "svc/do.ting"])
    for wire in mapping:
        assert len(wire) <= 64
        assert all(ch in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in wire)
    assert set(mapping.values()) == {"x" * 70, "svc/do.ting"}


# -- the nine provider scenarios, once per shipped profile ----------------------------

@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario1_plain_answer_turn(profile):
    service, runtime, conn, a1, _ = build_service(profile, [outcome(text="Float -4h, critical.")])
    result = service.run(admin_context(), user_text="how is a-1?")
    assert result.kind == "answer" and result.text == "Float -4h, critical."
    assert result.steps == 1 and result.usage.total_tokens == 25
    request = a1.reqs[0][0]
    assert request.messages[0].role == "system" and request.messages[-1].content == "how is a-1?"
    # advertised tools are the registry projection — wire-safe, both tools
    assert {t.name for t in request.tools} == {"activity-read", "activity-create"}
    assert proposal_rows(conn) == []  # a plain answer mutates nothing


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario2_read_executes_and_live_result_flows_back(profile):
    script = [
        outcome([ToolCall("t1", "activity-read", '{"activity_id": "a-1"}')]),
        outcome(text="Float is -4h and critical."),
    ]
    service, runtime, conn, a1, _ = build_service(profile, script)
    result = service.run(admin_context(), user_text="check a-1")
    assert result.kind == "answer" and result.steps == 2
    assert [t.outcome for t in result.tool_trace] == ["read_executed"]
    tool_message = [m for m in a1.reqs[1][0].messages if m.role == "tool"][0]
    assert json.loads(tool_message.content)["float_hours"] == -4
    rows = proposal_rows(conn)
    assert len(rows) == 1 and rows[0][3].startswith('{"')  # read went propose -> execute


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario3_write_only_becomes_pending_approval(profile):
    script = [
        outcome([ToolCall("t2", "activity-create", '{"name": "Slab pour"}')]),
        outcome(text="I filed the create request for your approval."),
    ]
    service, runtime, conn, a1, _ = build_service(profile, script)
    result = service.run(admin_context(), user_text="create Slab pour")
    assert result.kind == "answer"
    entry = result.tool_trace[0]
    assert entry.outcome == "pending_approval" and entry.proposal_id
    assert result.pending_proposals == [entry.proposal_id]
    tool_message = [m for m in a1.reqs[1][0].messages if m.role == "tool"][0]
    body = json.loads(tool_message.content)
    assert body["status"] == "pending_approval" and "nothing has been modified" in body["message"]
    rows = proposal_rows(conn)
    assert len(rows) == 1 and rows[0][1] == "proposed"  # write_execute would have raised


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario4_hallucinated_tool_is_refused_not_guessed(profile):
    script = [
        outcome([ToolCall("t3", "totally-real-tool", "{}")]),
        outcome(text="That tool does not exist, so I did nothing."),
    ]
    service, runtime, conn, a1, _ = build_service(profile, script)
    result = service.run(admin_context(), user_text="do the impossible")
    entry = result.tool_trace[0]
    assert (entry.outcome, entry.detail) == ("rejected", "unknown tool")
    tool_message = [m for m in a1.reqs[1][0].messages if m.role == "tool"][0]
    assert json.loads(tool_message.content)["error"] == "unknown_tool"
    assert proposal_rows(conn) == []


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario5_duplicate_call_answered_from_cache(profile):
    same_call = [ToolCall("t4", "activity-read", '{"activity_id": "a-1"}')]
    script = [outcome(same_call), outcome(same_call), outcome(text="Checked once; one read.") ]
    service, runtime, conn, a1, _ = build_service(profile, script)
    result = service.run(admin_context(), user_text="check a-1 twice")
    assert [t.outcome for t in result.tool_trace] == ["read_executed", "rejected"]
    assert result.tool_trace[1].detail == "duplicate call answered from cache"
    # the model still receives the same answer body from cache
    second = [m for m in a1.reqs[2][0].messages if m.role == "tool"][-1]
    assert json.loads(second.content)["float_hours"] == -4
    assert len(proposal_rows(conn)) == 1  # executed exactly once


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario6_malformed_arguments_rejected_twice(profile):
    script = [
        outcome([ToolCall("t5", "activity-read", '{"activity_id": )')]),   # invalid json
        outcome([ToolCall("t6", "activity-read", "[1,2]")]),                # not an object
        outcome(text="I could not run those; the arguments were malformed."),
    ]
    service, runtime, conn, a1, _ = build_service(profile, script)
    result = service.run(admin_context(), user_text="weird args")
    assert [t.detail for t in result.tool_trace] == ["invalid json", "arguments not an object"]
    assert proposal_rows(conn) == []


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario7_read_only_session_blocks_write_proposals(profile):
    script = [
        outcome([ToolCall("t7", "activity-create", '{"name": "Nope"}')]),
        outcome(text="This context cannot record changes."),
    ]
    service, runtime, conn, a1, _ = build_service(profile, script)
    result = service.run(admin_context(), user_text="create anyway", allow_mutations=False)
    entry = result.tool_trace[0]
    assert (entry.outcome, entry.detail) == ("rejected", "read-only session")
    assert result.pending_proposals == [] and proposal_rows(conn) == []


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario8_auth_error_never_chases_other_providers(profile):
    script = [ProviderError(ErrorKind.AUTH, 401, "the provider rejected the configured credential", False)]
    service, runtime, conn, a1, a2 = build_service(profile, script)
    result = service.run(admin_context(), user_text="hi")
    assert result.kind == "failed"
    assert result.error["code"] == "auth"
    assert a2.reqs == []  # no second provider is ever asked with another credential
    assert a1.reqs and len(a1.reqs) == 1  # and not even the first is retried
    assert service.router.health.state(profile.provider_id).last_error == "auth"


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_scenario9_timeout_failover_switches_announces_and_keeps_privacy(profile):
    history = (
        ChatMessage(role="user", content="earlier question"),
        ChatMessage(role="assistant", content="earlier answer", reasoning_content="private chain of thought"),
    )
    script = [ProviderError(ErrorKind.TIMEOUT, None, "the provider did not answer within the time limit", True)]
    events: list = []
    service, runtime, conn, a1, a2 = build_service(profile, script, audit=lambda e, m: events.append(e))
    result = service.run(admin_context(), user_text="try after the stall", history=history)
    assert result.kind == "answer" and result.text == "fallback answer"
    assert result.provider_id == OTHER_PROFILE.provider_id and result.model_id == "other-small"
    assert result.switched_from == result.routing["model_id"] and result.switched_from
    # the first adapter saw the reasoning privately; the replacement never may
    replayed = [m for m in a1.reqs[0][0].messages if m.content == "earlier answer"][0]
    assert replayed.reasoning_content == "private chain of thought"
    assert all(m.reasoning_content is None for m in a2.reqs[0][0].messages)
    # and the switch is announced on the audit seam the routes surface
    assert events == ["provider_call_failed", "provider_failover", "provider_turn_completed"]


# -- failover candidate ranking (mission 63842 §3 item 9 / §7) -------------------------

RANKED_OTHER_PROFILE = ProviderProfile(
    provider_id="other", display_name="Other", base_url="https://api.other.example/v1",
    auth_styles=(AuthStyle.BEARER,), default_auth_style=AuthStyle.BEARER,
    api_key_env="CUBI_OTHER_KEY", base_url_env="CUBI_OTHER_URL",
    models=(
        # Real ids from the declared tier table (2 vs 1); what matters is the
        # relative rank, and that alphabetical order would invert it here.
        ModelProfile(model_id="MiniMax-M3.1-Flash", display_name="Flash", context_limit=32_000,
                     output_limit=4096, capabilities=ModelCapabilities(tool_calling=True)),
        ModelProfile(model_id="MiniMax-M4-Highspeed", display_name="Highspeed", context_limit=32_000,
                     output_limit=4096, capabilities=ModelCapabilities(tool_calling=True)),
    ),
)


def build_failover_service(primary_profile, other_profile, other_script, *, quality=None):
    runtime, conn = make_runtime()
    a1 = ScriptedAdapter(primary_profile, [
        ProviderError(ErrorKind.TIMEOUT, None, "primary stalled", True),
    ])
    a2 = ScriptedAdapter(other_profile, other_script)
    adapters = {a1.profile.provider_id: a1, a2.profile.provider_id: a2}
    router = ModelRouter(adapters, quality=quality)
    service = ProviderTurnService(runtime, adapters, router)
    return service, conn, a1, a2


def test_failover_replacement_follows_quality_rank_not_alphabet():
    # A plain alphabetical pick would land on "MiniMax-M3.1-Flash" because it
    # sorts before "MiniMax-M4-Highspeed"; the declared tier says the opposite.
    service, conn, a1, a2 = build_failover_service(
        build_mimo_profile(), RANKED_OTHER_PROFILE, [outcome(text="fallback answer")],
    )
    result = service.run(admin_context(), user_text="stall then switch")
    assert result.kind == "answer" and result.text == "fallback answer"
    assert result.provider_id == "other"
    assert result.model_id == "MiniMax-M4-Highspeed"
    assert a2.reqs[0][1] == "MiniMax-M4-Highspeed"
    assert result.switched_from and result.switched_from.startswith("mimo-")


def test_failover_follows_measured_quality_even_for_unknown_models():
    # Both ids are outside the declared tier table: only the measured ledger
    # separates them. Alphabetical order here coincides with the wrong pick.
    ledger = QualityLedger()
    ledger.record("Alpha-weak", "general", passed=False)
    ledger.record("Zeta-strong", "general", passed=True)
    ledger.record("Zeta-strong", "general", passed=False)  # rate 0.5: above Alpha, below the tier-2 primary
    ranked = ProviderProfile(
        provider_id="other", display_name="Other", base_url="https://api.other.example/v1",
        auth_styles=(AuthStyle.BEARER,), default_auth_style=AuthStyle.BEARER,
        api_key_env="CUBI_OTHER_KEY", base_url_env="CUBI_OTHER_URL",
        models=(
            ModelProfile(model_id="Alpha-weak", display_name="Alpha", context_limit=32_000,
                         output_limit=4096, capabilities=ModelCapabilities(tool_calling=True)),
            ModelProfile(model_id="Zeta-strong", display_name="Zeta", context_limit=32_000,
                         output_limit=4096, capabilities=ModelCapabilities(tool_calling=True)),
        ),
    )
    service, conn, a1, a2 = build_failover_service(
        build_minimax_profile(), ranked, [outcome(text="fallback answer")], quality=ledger,
    )
    result = service.run(admin_context(), user_text="stall then switch")
    assert result.kind == "answer"
    assert result.model_id == "Zeta-strong"  # measured rate 1.0 beats Alpha's 0.0


# -- gateway-level turn rules ----------------------------------------------------------

def test_abort_before_any_call_cancels_the_turn():
    service, runtime, conn, a1, _ = build_service(build_minimax_profile(), [outcome(text="never")])
    flag = AbortFlag()
    flag.cancel()
    result = service.run(admin_context(), user_text="stop immediately", abort=flag)
    assert result.kind == "cancelled" and a1.reqs == []


def test_step_cap_truncates_instead_of_fabricating_an_ending():
    endless = [outcome([ToolCall("t", "activity-read", '{"activity_id": "a-1"}')]) for _ in range(4)]
    service, runtime, conn, a1, _ = build_service(
        build_minimax_profile(), endless, with_other=False, max_steps=2,
    )
    result = service.run(admin_context(), user_text="loop forever")
    assert result.kind == "truncated" and result.steps == 2
    assert len(result.tool_trace) == 1  # the second round was stopped, not faked
    assert len(a1.reqs) == 2


def test_write_proposal_disables_failover_for_the_rest_of_the_turn():
    script = [
        outcome([ToolCall("w1", "activity-create", '{"name": "Guard"}')]),
        ProviderError(ErrorKind.TIMEOUT, None, "stalled after a record exists", True),
    ]
    service, runtime, conn, a1, a2 = build_service(build_minimax_profile(), script)
    result = service.run(admin_context(), user_text="create then stall")
    # a proposal record exists: replaying elsewhere could duplicate it
    assert result.kind == "failed" and a2.reqs == []
    assert len(proposal_rows(conn)) == 1


def test_proposals_carry_provider_provenance_and_turn_scoped_idempotency():
    script = [
        outcome([ToolCall("p1", "activity-read", '{"activity_id": "a-1"}')]),
        outcome([ToolCall("p2", "activity-create", '{"name": "Provenance"}')]),
        outcome(text="Read done, create pending."),
    ]
    service, runtime, conn, a1, _ = build_service(build_minimax_profile(), script, with_other=False)
    result = service.run(admin_context(), user_text="read then create")
    rows = proposal_rows(conn)
    assert len(rows) == 2
    keys = {r[2] for r in rows}
    assert all(k.startswith("ai-provider-turn:") for k in keys) and len(keys) == 2
    for row in rows:
        doc = json.loads(row[3])
        evidence = doc.get("evidence_refs") or doc.get("proposal", {}).get("evidence_refs")
        assert evidence and any(ref.startswith("ai-provider:minimax:MiniMax-M") for ref in evidence)
    assert result.pending_proposals  # the write proposal id came back to the model


def test_selection_memory_is_per_subject_and_defaults_to_auto():
    service, *_ = build_service(build_minimax_profile(), [outcome(text="x")], with_other=False)
    service.remember_selection(admin_context(), "manual", "MiniMax-M3.1-Flash")
    assert service.selection_for(admin_context()) == {"mode": "manual", "model": "MiniMax-M3.1-Flash"}
    other_subject = admin_context(subject_id="u9", tenant_id="t9", project_id="p9")
    assert service.selection_for(other_subject) == {"mode": "auto", "model": ""}


def test_status_view_merges_environment_presence_with_live_health():
    service, runtime, conn, a1, _ = build_service(
        build_minimax_profile(), [outcome(text="x")], with_other=False,
        environment_status=provider_environment_status({"CUBI_MINIMAX_API_KEY": "x"}),
    )
    view = service.status_view()
    by_id = {p["provider_id"]: p for p in view["providers"]}
    assert by_id["minimax"]["configured"] is True
    assert by_id["xiaomi-mimo"]["configured"] is False
    assert by_id["xiaomi-mimo"]["health"]["state"] == "unconfigured"
    assert view["advertised_tools"] == 2
    service.router.health.record_failure("minimax", "timeout")
    service.router.health.record_failure("minimax", "timeout")
    refreshed = {p["provider_id"]: p for p in service.status_view()["providers"]}
    assert refreshed["minimax"]["health"]["state"] == "degraded"


def test_advertised_tools_come_from_the_runtime_registry_not_a_second_list():
    service, runtime, *_ = build_service(build_minimax_profile(), [outcome(text="x")], with_other=False)
    specs = service.advertised_tools()
    assert {s.name for s in specs} == {"activity-read", "activity-create"}
    assert set(runtime.tools) == {"activity.read", "activity.create"}  # same registry, projected
