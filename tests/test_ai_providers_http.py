"""Mission 63841 §11-C — HTTP integration tests for the provider surface.

These drive the real ProjectLifecycleHttpRoutes dispatcher with a real
AIActionRuntime (SQLite) and scripted adapters: contract envelopes, revision
staleness, tenant isolation, write-permission downgrade, audit hygiene (the
prompt text never reaches storage), status-code mapping, and the guarantee
that the provider-free native assistant route answers exactly as before.
Ported verbatim in intent from the boot-proof scratch runs of this mission.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionToolDefinition,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.ai_providers.contracts import (
    AuthStyle,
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
from construction_pm.ai_providers.registry import provider_environment_status
from construction_pm.ai_providers.router import ModelRouter
from construction_pm.ai_providers.turn import ProviderTurnService
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes

NOW = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)

SESSIONS = {
    "session-admin": AuthenticatedSession("session-admin", "u1", "t1", frozenset({"project_admin"}), NOW + timedelta(hours=1)),
    "session-viewer": AuthenticatedSession("session-viewer", "u3", "t1", frozenset({"viewer"}), NOW + timedelta(hours=1)),
    "session-outsider": AuthenticatedSession("session-outsider", "u2", "t2", frozenset({"project_admin"}), NOW + timedelta(hours=1)),
}

MEMBERS = {("t1", "u1"), ("t1", "u3")}  # the outsider tenant is not a member of p1

OTHER_PROFILE = ProviderProfile(
    provider_id="other", display_name="Other", base_url="https://api.other.example/v1",
    auth_styles=(AuthStyle.BEARER,), default_auth_style=AuthStyle.BEARER,
    api_key_env="CUBI_OTHER_KEY", base_url_env="CUBI_OTHER_URL",
    models=(ModelProfile(
        model_id="other-small", display_name="Other Small", context_limit=32_000, output_limit=4096,
        capabilities=ModelCapabilities(streaming=False, tool_calling=True),
    ),),
)


class Sessions:
    def __init__(self, primary: str) -> None:
        self.primary = primary

    def get(self, session_id):
        return SESSIONS.get(session_id)


class Projects:
    def list_for_user(self, tenant_id, user_id):
        return tuple(
            ProjectSummary("p1", tenant_id, "Project One", 2) for (t, u) in MEMBERS if (t, u) == (tenant_id, user_id)
        )

    def get_for_user(self, tenant_id, project_id, user_id):
        if (tenant_id, user_id) in MEMBERS and project_id == "p1":
            return ProjectSummary("p1", tenant_id, "Project One", 2)
        return None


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


def outcome(tool_calls=(), text="", model_id="MiniMax-M4"):
    return ChatOutcome(
        text=text, tool_calls=tuple(tool_calls),
        finish_reason="tool_calls" if tool_calls else "stop",
        usage=Usage(20, 5, 25), provider_id="minimax", model_id=model_id,
        reasoning_content="thinking..." if tool_calls else None,
    )


def build(script=(), *, session="session-admin", extra_adapters=None, no_service=False,
          no_adapters=False, env_keys=None, default_provider=None, write_executor=None,
          entitlements=None):
    api = ProjectLifecycleAPI(ProjectLifecycleService(Sessions(session), Projects(), default_project_policy()))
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
        # §9: only a HUMAN-approved execution may reach the writer. Every
        # other test keeps the trap: the provider turn itself executing a
        # write is an instant failure.
        if write_executor is not None:
            return write_executor(payload)
        raise AssertionError("the provider path must never execute an approval-required tool")

    grants = tuple(
        AIActionPermissionGrant(
            subject_id=subject, tenant_id="t1", project_id="p1", project_revision_id="2",
            resource_domain="activities", operation=op, tool_name=tool,
        )
        for subject in ("u1", "u3")
        for op, tool in (("read", "activity.read"), ("create", "activity.create"))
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
        clock=lambda: NOW,
    )
    a1 = ScriptedAdapter(build_minimax_profile(), script or [outcome(text="nothing more")])
    adapters = ({} if no_adapters else {
        "minimax": a1,
        **({"other": ScriptedAdapter(OTHER_PROFILE, [outcome(text="fallback answer", model_id="other-small")])} if extra_adapters else {}),
    })
    service = None
    if not no_service:
        service = ProviderTurnService(
            runtime, adapters, ModelRouter(adapters, default_provider_id=default_provider),
            environment_status=provider_environment_status(
                env_keys if env_keys is not None else {"CUBI_MINIMAX_API_KEY": "x", "CUBI_MIMO_API_KEY": ""}
            ),
        )
    routes = ProjectLifecycleHttpRoutes(
        api,
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        ai_action_runtime=runtime,
        ai_assistant_orchestrator=AIAssistantTurnOrchestrator(action_runtime=runtime),
        ai_provider_service=service,
        ai_usage_entitlements=entitlements,
    )
    return routes, conn, store, a1, runtime, service


def call(routes, path, payload=None, method="POST", session="session-admin", raw=None):
    if raw is not None:
        body = raw
    else:
        body = b"{}" if payload is None else json.dumps(payload).encode("utf-8")
    return routes.handle(method, path, cookies={"cp_session": session}, body=body)


def jdoc(body):
    return json.loads(body)


# -- the six boot-proofs, ported --------------------------------------------------------

def test_proof1_multi_step_turn_over_http():
    script = [
        outcome([ToolCall("t1", "activity-read", '{"activity_id": "a-1"}')]),
        outcome([ToolCall("t2", "activity-create", '{"name": "Slab pour"}')]),
        outcome(text="Read the float (-4h, critical) and filed the create request for approval."),
    ]
    routes, conn, store, a1, runtime, _ = build(script)
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": "check a-1 and create 'Slab pour'", "language": "en",
        "mode": "auto", "history": [{"role": "user", "content": "earlier"}],
    })
    doc = jdoc(body)
    assert status == 200 and doc["contract_version"] == "ai-provider-chat.v1"
    assert doc["kind"] == "answer" and doc["provider_id"] == "minimax"
    assert [t["outcome"] for t in doc["tools"]] == ["read_executed", "pending_approval"]
    assert doc["usage"]["total_tokens"] == 75 and doc["steps"] == 3
    proposal_id = doc["pending_proposals"][0]
    # the proposal really exists server-side, status "proposed", exact payload
    _, _, ledger_body = call(routes, "/api/projects/p1/ai/actions/proposals", None, "GET")
    ledger = jdoc(ledger_body)
    rows = ledger.get("proposals", ledger.get("items", []))
    entry = [p for p in rows if p["proposal_id"] == proposal_id][0]
    assert entry["status"] == "proposed" and entry["payload"] == {"name": "Slab pour"}
    # wire history carried reasoning + tool replay to the second call
    roles = [m.role for m in a1.reqs[1][0].messages]
    assert roles == ["system", "user", "user", "assistant", "tool"]
    events = {r[0] for r in conn.execute("select event_type from ai_action_audit_events")}
    assert any("provider_turn" in e for e in events)


def test_proof2_status_lists_every_shipped_provider_honestly():
    routes, *_ = build()
    status, _, body = call(routes, "/api/projects/p1/ai/provider/status", None, "GET")
    doc = jdoc(body)
    assert status == 200 and doc["contract_version"] == "ai-provider-status.v1"
    by_id = {p["provider_id"]: p for p in doc["providers"]}
    assert by_id["minimax"]["configured"] is True and by_id["xiaomi-mimo"]["configured"] is False
    assert doc["selection"] == {"mode": "auto", "model": ""}
    assert doc["advertised_tools"] == 2
    dumped = json.dumps(doc)
    # the env var NAME may appear; a credential VALUE never does
    assert "CUBI_MINIMAX_API_KEY" in dumped and '"x"' not in dumped and '"api_key":' not in dumped


def test_six_status_reports_switch_and_fingerprint_never_the_value():
    routes, *_ = build(env_keys={
        "CUBI_MINIMAX_API_KEY": "live-key-value",
        "CUBI_MINIMAX_ENABLED": "off",
        "CUBI_MIMO_API_KEY": "",
    })
    status, _, body = call(routes, "/api/projects/p1/ai/provider/status", None, "GET")
    doc = jdoc(body)
    assert status == 200
    by_id = {p["provider_id"]: p for p in doc["providers"]}
    assert by_id["minimax"]["configured"] is True and by_id["minimax"]["enabled"] is False
    assert by_id["minimax"]["health"]["state"] == "disabled"
    fp = by_id["minimax"]["credential_fingerprint"]
    assert fp is not None and len(fp) == 12 and all(c in "0123456789abcdef" for c in fp)
    assert by_id["xiaomi-mimo"]["credential_fingerprint"] is None
    dumped = json.dumps(doc)
    # auditable change marker present, secret absent — the §6 audit bargain
    assert fp in dumped and "live-key-value" not in dumped


def test_six_default_provider_is_visible_on_the_status_surface():
    routes, *_ = build(default_provider="minimax")
    _, _, body = call(routes, "/api/projects/p1/ai/provider/status", None, "GET")
    assert jdoc(body)["default_provider"] == "minimax"
    routes_plain, *_ = build()
    _, _, body2 = call(routes_plain, "/api/projects/p1/ai/provider/status", None, "GET")
    assert jdoc(body2)["default_provider"] is None


def test_proof3_request_hygiene():
    routes, conn, *_ = build()
    for bad in (
        {"expected_revision": 2, "message": "hi", "history": [{"role": "tool", "content": "x"}]},
        {"expected_revision": 2, "message": "hi", "mode": "yolo"},
        {"expected_revision": 2, "message": "hi", "model": "m" * 65},
        {"expected_revision": 2, "message": "hi", "worker_token": "nope"},
        {"expected_revision": 2, "message": "   "},
        {"expected_revision": "2", "message": "hi"},
        {"expected_revision": 2, "message": "hi", "language": "x" * 65},
        {"expected_revision": 2, "message": "hi", "history": [{"role": "user", "content": "x"}] * 13},
        {"expected_revision": 2, "message": "hi", "history": [{"role": "user", "content": "x" * 4001}]},
    ):
        status, _, _ = call(routes, "/api/projects/p1/ai/provider/chat", bad)
        assert status == 400, bad
    assert call(routes, "/api/projects/p1/ai/provider/chat", None, raw=b"not json")[0] == 400
    assert call(routes, "/api/projects/p1/ai/provider/chat", None, raw=b"[1,2]")[0] == 400
    assert call(routes, "/api/projects/p1/ai/provider/chat", None, raw=b"x" * 130_000)[0] == 400


def test_proof4_manual_model_of_unconfigured_provider_is_503():
    routes, conn, _, a1, *_ = build()
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": "use mimo", "mode": "manual", "model": "mimo-v2.6-pro",
    })
    doc = jdoc(body)
    assert status == 503 and doc["kind"] == "unavailable"
    assert doc["error"]["code"] == "MODEL_UNAVAILABLE"
    assert a1.reqs == []  # refusal happened before any provider call


def test_proof5_native_assistant_route_is_provider_free_as_before():
    routes, *_ = build()
    status, _, body = call(routes, "/api/projects/p1/ai/assistant/turn", {
        "expected_revision": 2, "message": "Hello", "language": "en",
    })
    assert status == 200 and jdoc(body)["kind"] == "clarification"


def test_proof6_flag_on_zero_credentials_fails_closed():
    routes, *_ = build(no_adapters=True, env_keys={})
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {"expected_revision": 2, "message": "hello"})
    doc = jdoc(body)
    assert status == 503 and doc["error"]["code"] == "NO_PROVIDER_CONFIGURED"
    status, _, body = call(routes, "/api/projects/p1/ai/provider/status", None, "GET")
    doc = jdoc(body)
    assert status == 200 and all(p["configured"] is False for p in doc["providers"])


# -- authorization seams ------------------------------------------------------------------

def test_stale_revision_conflicts_before_any_provider_call():
    routes, conn, _, a1, *_ = build()
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 1, "message": "stale", "language": "en",
    })
    assert status == 409
    assert jdoc(body)["code"] == "AI_ASSISTANT_STALE_REVISION"
    assert a1.reqs == []
    events = {r[0] for r in conn.execute("select event_type from ai_action_audit_events")}
    assert "provider_turn_stale_revision" in events


def test_viewer_session_downgrades_the_turn_to_read_only():
    script = [
        outcome([ToolCall("v1", "activity-create", '{"name": "Viewer tries"}')]),
        outcome(text="Changes need write permission; this session has none."),
    ]
    routes, conn, _, a1, *_ = build(script, session="session-viewer")
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": "create Slab pour", "language": "en",
    }, session="session-viewer")
    doc = jdoc(body)
    assert status == 200 and doc["kind"] == "answer"
    # the trace carries the canonical registry id, never a wire name
    assert doc["tools"][0] == {
        "step": 1, "tool": "activity.create", "outcome": "rejected",
        "proposal_id": "", "detail": "read-only session",
    }
    assert doc["pending_proposals"] == []
    assert conn.execute("select count(*) from ai_action_proposals").fetchone()[0] == 0


def test_cross_tenant_session_is_forbidden_without_provider_contact():
    routes, conn, _, a1, *_ = build()
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": "someone else's project",
    }, session="session-outsider")
    assert status == 403
    assert a1.reqs == []
    status, _, _ = call(routes, "/api/projects/p1/ai/provider/status", None, "GET", session="session-outsider")
    assert status == 403


def test_provider_service_absent_is_an_honest_503():
    routes, *_ = build(no_service=True)
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {"expected_revision": 2, "message": "hi"})
    assert status == 503 and jdoc(body)["code"] == "AI_PROVIDERS_NOT_CONFIGURED"
    status, _, _ = call(routes, "/api/projects/p1/ai/provider/status", None, "GET")
    assert status == 503


def test_provider_subpath_shapes_are_404():
    routes, *_ = build()
    for method, path in (
        ("GET", "/api/projects/p1/ai/provider/chat"),
        ("POST", "/api/projects/p1/ai/provider/status"),
        ("POST", "/api/projects/p1/ai/provider/chat/extra"),
        ("POST", "/api/projects/p1/ai/provider/nope"),
        ("POST", "/api/projects//ai/provider/chat"),
    ):
        status, _, _ = call(routes, path, {}, method)
        assert status == 404, path


# -- outcomes over the wire -----------------------------------------------------------------

def test_failed_provider_turn_maps_to_502_with_classified_code():
    routes, *_ = build([ProviderError(ErrorKind.AUTH, 401, "the provider rejected the configured credential", False)])
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {"expected_revision": 2, "message": "hi"})
    doc = jdoc(body)
    assert status == 502 and doc["kind"] == "failed" and doc["error"]["code"] == "auth"
    # the credential the route never had, the response never repeats
    assert "Bearer" not in json.dumps(doc)


def test_failover_is_announced_on_the_response_envelope():
    routes, *_ = build(
        [ProviderError(ErrorKind.TIMEOUT, None, "the provider did not answer within the time limit", True)],
        extra_adapters=True,
    )
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {"expected_revision": 2, "message": "hi"})
    doc = jdoc(body)
    assert status == 200 and doc["kind"] == "answer"
    assert doc["provider_id"] == "other" and doc["model_id"] == "other-small"
    assert doc["switched_from"] and doc["switched_from"].startswith("MiniMax-")
    assert doc["routing"]["considered"]  # the UI can say why, from server facts


def test_selection_memory_survives_between_requests_per_subject():
    routes, *_ = build([
        outcome(text="picked manually", model_id="MiniMax-M4"),
        outcome(text="second", model_id="MiniMax-M4"),
    ])
    status, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": "use m4", "mode": "manual", "model": "MiniMax-M4",
    })
    assert status == 200
    assert jdoc(body)["selection"] == {"mode": "manual", "model": "MiniMax-M4"}
    # a later status read echoes the remembered selection for this subject
    _, _, body = call(routes, "/api/projects/p1/ai/provider/status", None, "GET")
    assert jdoc(body)["selection"] == {"mode": "manual", "model": "MiniMax-M4"}


def test_audit_stays_metadata_only_prompt_never_stored():
    secret_prompt = "CONFIDENTIAL-PROMPT-MARKER create a new activity"
    routes, conn, *_ = build()
    status, _, _ = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": secret_prompt, "language": "en",
    })
    assert status == 200
    rows = conn.execute("select event_type, event_json from ai_action_audit_events").fetchall()
    types = {event for event, _ in rows}
    assert "provider_turn_requested" in types and "provider_turn_answered" in types
    for event, blob in rows:
        assert secret_prompt not in blob, event
        assert "CONFIDENTIAL-PROMPT-MARKER" not in blob

# -- mission 63842 §9: provider proposals hold until the EXISTING human flow -----------

def test_nine_provider_proposal_holds_before_approval_and_executes_once_after():
    calls = {"ran": 0}

    def human_gated_write(payload):
        calls["ran"] += 1
        return {"created": payload["name"]}

    script = [
        outcome([ToolCall("w1", "activity-create", '{"name": "Hold test"}')]),
        outcome(text="filed as a proposal, nothing has changed yet"),
    ]
    routes, conn, store, a1, runtime, _ = build(script, write_executor=human_gated_write)
    _, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": "create the Hold test activity", "language": "en",
    })
    doc = jdoc(body)
    proposal_id = doc["pending_proposals"][0]
    assert doc["tools"][0]["outcome"] == "pending_approval"
    assert calls["ran"] == 0  # the provider turn created a RECORD, not a change

    # execution attempted before any human decision is refused, writer untouched
    status, _, err = call(routes, f"/api/projects/p1/ai/actions/proposals/{proposal_id}/execute", {"expected_revision": 2}, "POST")
    assert status != 200 and calls["ran"] == 0
    assert "NOT_APPROVED" in jdoc(err).get("code", "").upper() or status in (400, 403, 409)

    # the EXISTING approval flow governs this proposal — no provider bypass
    status, _, dec = call(routes, f"/api/projects/p1/ai/actions/proposals/{proposal_id}/decision",
                          {"approved": True, "expected_revision": 2}, "POST")
    assert status == 200 and jdoc(dec)["status"] == "approved"
    status, _, ex = call(routes, f"/api/projects/p1/ai/actions/proposals/{proposal_id}/execute", {"expected_revision": 2}, "POST")
    assert status == 200 and jdoc(ex)["status"] == "executed" and calls["ran"] == 1

    # provenance survives: the executed record still names the provider turn
    row = conn.execute(
        "select proposal_json from ai_action_proposals where proposal_id=?", (proposal_id,)
    ).fetchone()[0]
    assert "ai-provider:minimax:MiniMax-M4" in row and calls["ran"] == 1  # never re-executed


def test_nine_rejected_provider_proposal_never_reaches_the_writer():
    calls = {"ran": 0}
    script = [
        outcome([ToolCall("w1", "activity-create", '{"name": "Doomed"}')]),
        outcome(text="awaiting a human decision"),
    ]
    routes, conn, store, a1, runtime, _ = build(script, write_executor=lambda p: calls.__setitem__("ran", calls["ran"] + 1) or {"created": p["name"]})
    _, _, body = call(routes, "/api/projects/p1/ai/provider/chat", {
        "expected_revision": 2, "message": "create Doomed", "language": "en",
    })
    proposal_id = jdoc(body)["pending_proposals"][0]
    status, _, _ = call(routes, f"/api/projects/p1/ai/actions/proposals/{proposal_id}/decision",
                        {"approved": False, "expected_revision": 2}, "POST")
    assert status == 200
    status, _, _ = call(routes, f"/api/projects/p1/ai/actions/proposals/{proposal_id}/execute", {"expected_revision": 2}, "POST")
    assert status != 200 and calls["ran"] == 0
