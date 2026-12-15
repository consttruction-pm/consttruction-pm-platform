"""CUBI's side of the reverse connection: identity, ownership, and registration.

The platform is a fake opener, so nothing here reaches Qoder. What is real is
the boundary: the Identity comes from the authenticated subject, a session id
from a payload is verified against the platform before anything is sent, and the
contracts are internal-only.
"""

from __future__ import annotations

import io
import json
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import AIActionRuntimeContext, AIActionRuntimeError
from construction_pm.ai_gateway import (
    AIGatewayError,
    CapabilityRegistry,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.qoder_agent_bridge import (
    QODER_AGENT_TOOL_NAMES,
    build_qoder_agent_tools,
)
from construction_pm.qoder_capability_registration import (
    register_qoder_agent_capabilities,
)
from construction_pm.qoder_cloud_agents import (
    MAX_MESSAGE_CHARS,
    QoderCloudAgentsClient,
)

KEY = "pt-" + "a" * 40
SAT = "sat-" + "c" * 40
IDENTITY_ANSWERS = (
    {"data": [{"id": "idn_1", "external_id": "user-1", "enabled": True}]},
    {
        "access_token": SAT,
        "auth_token_id": "atk_1",
        "expires_in": 300,
        "identity_id": "idn_1",
    },
)
OWNED_SESSION = {
    "id": "sess_1",
    "identity_id": "idn_1",
    "status": "running",
    "title": "Support",
    "template": {"id": "tmpl_support"},
}


class _Response:
    def __init__(self, payload: object, status: int = 200) -> None:
        self.status = status
        self._body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.closed = False

    def read(self, limit: int = -1) -> bytes:
        chunk, self._body = self._body[:limit], self._body[limit:]
        return chunk

    def close(self) -> None:
        self.closed = True


class _Opener:
    def __init__(self, *answers: object) -> None:
        self.answers = list(answers)
        self.calls: list[dict[str, object]] = []

    def open(self, request: Request, timeout: float | None = None) -> _Response:
        self.calls.append(
            {
                "method": request.get_method(),
                "url": request.full_url,
                "headers": {key.lower(): value for key, value in request.headers.items()},
                "body": request.data,
            }
        )
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _tools(*answers: object) -> tuple[dict[str, object], _Opener]:
    opener = _Opener(*answers)
    client = QoderCloudAgentsClient(
        KEY, opener=opener, default_template_id="tmpl_support"
    )
    built = {tool.tool_name: tool for tool in build_qoder_agent_tools(client)}
    return built, opener


def _context(subject_id: str = "user-1") -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        subject_id=subject_id,
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision_id="revision-7",
        roles=frozenset({"planner"}),
        account_type="pro_user",
    )


def _proposal(tool_name: str, requested_by: str = "user-1") -> AIActionProposal:
    return AIActionProposal(
        tenant_id="tenant-1",
        project_id="project-1",
        proposal_id="proposal-1",
        tool_name=tool_name,
        action="write",
        requires_human_approval=True,
        requested_by=requested_by,
        project_revision_id="revision-7",
        resource_domain="qoder_agent",
    )


def _http_error(status: int, body: object = None) -> HTTPError:
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    return HTTPError("https://api.qoder.com", status, "boom", {}, io.BytesIO(raw))


def _body(call: dict[str, object]) -> dict[str, object]:
    raw = call["body"]
    return json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else str(raw))


# -- the tool set ------------------------------------------------------------


def test_the_reverse_tools_carry_their_approval_policy() -> None:
    tools, _opener = _tools()
    assert set(tools) == set(QODER_AGENT_TOOL_NAMES)
    for name in (
        "qoder.agent.session.start",
        "qoder.agent.turn.send",
        "qoder.agent.connection.reconnect",
        "qoder.agent.connection.disconnect",
    ):
        assert tools[name].action == "write"
        assert tools[name].requires_human_approval is True
    assert tools["qoder.agent.reply.read"].action == "read"
    assert tools["qoder.agent.reply.read"].requires_human_approval is False


def test_the_tools_need_a_real_client() -> None:
    with pytest.raises(AIActionRuntimeError) as excinfo:
        build_qoder_agent_tools(None)  # type: ignore[arg-type]
    assert excinfo.value.args[0] == "QODER_AGENT_CLIENT_REQUIRED"


def test_a_payload_cannot_name_an_identity() -> None:
    tools, _opener = _tools()
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.session.start"].validate_payload(
            {"identity_id": "idn_9", "title": "Support"}
        )
    assert excinfo.value.args[0] == "QODER_AGENT_PAYLOAD_UNDECLARED:identity_id"


def test_a_payload_cannot_smuggle_scope_claims() -> None:
    tools, _opener = _tools()
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.turn.send"].validate_payload(
            {
                "session_id": "sess_1",
                "text": "hello",
                "project_id": "project-9",
                "tenant_id": "tenant-9",
                "roles": ["global_admin"],
                "account_type": "global_admin",
            }
        )
    assert excinfo.value.args[0] == (
        "QODER_AGENT_PAYLOAD_UNDECLARED:account_type,project_id,roles,tenant_id"
    )


def test_a_connection_tool_takes_no_argument_at_all() -> None:
    tools, _opener = _tools()
    assert tools["qoder.agent.connection.disconnect"].validate_payload({}) == {}
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.connection.disconnect"].validate_payload(
            {"identity_id": "idn_9"}
        )
    assert excinfo.value.args[0] == "QODER_AGENT_PAYLOAD_UNDECLARED:identity_id"


def test_a_turn_needs_a_session_and_a_message() -> None:
    tools, _opener = _tools()
    with pytest.raises(AIActionRuntimeError) as missing_session:
        tools["qoder.agent.turn.send"].validate_payload({"text": "hello"})
    assert missing_session.value.args[0] == "QODER_AGENT_SESSION_ID_REQUIRED"
    with pytest.raises(AIActionRuntimeError) as missing_text:
        tools["qoder.agent.turn.send"].validate_payload({"session_id": "sess_1"})
    assert missing_text.value.args[0] == "QODER_AGENT_TEXT_REQUIRED"


def test_a_message_longer_than_the_assistant_limit_is_refused() -> None:
    tools, _opener = _tools()
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.turn.send"].validate_payload(
            {"session_id": "sess_1", "text": "x" * (MAX_MESSAGE_CHARS + 1)}
        )
    assert excinfo.value.args[0] == "QODER_AGENT_TEXT_TOO_LONG"


def test_the_event_page_limit_is_bounded() -> None:
    tools, _opener = _tools()
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.reply.read"].validate_payload(
            {"session_id": "sess_1", "limit": 101}
        )
    assert excinfo.value.args[0] == "QODER_AGENT_LIMIT_INVALID"


# -- identity and ownership --------------------------------------------------


def test_a_session_starts_on_the_callers_own_identity() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response({"id": "sess_1"}),
    )
    result = tools["qoder.agent.session.start"].execute(
        {"title": "Support", "template_id": ""},
        _proposal("qoder.agent.session.start"),
        "proposal-1",
        _context(),
    )
    assert result == {
        "identity_id": "idn_1",
        "session_id": "sess_1",
        "template_id": "tmpl_support",
        "status": "started",
    }
    assert "external_id=user-1" in str(opener.calls[0]["url"])
    assert _body(opener.calls[2]) == {
        "identity_id": "idn_1",
        "template_id": "tmpl_support",
        "title": "Support",
    }


def test_a_session_start_never_returns_a_credential() -> None:
    tools, _opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response({"id": "sess_1"}),
    )
    result = tools["qoder.agent.session.start"].execute(
        {"title": "", "template_id": ""},
        _proposal("qoder.agent.session.start"),
        "proposal-1",
        _context(),
    )
    rendered = json.dumps(result)
    assert SAT not in rendered
    assert KEY not in rendered


def test_the_session_call_runs_on_an_identity_bound_token() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response({"id": "sess_1"}),
    )
    tools["qoder.agent.session.start"].execute(
        {"title": "", "template_id": ""},
        _proposal("qoder.agent.session.start"),
        "proposal-1",
        _context(),
    )
    assert opener.calls[0]["headers"]["authorization"] == f"Bearer {KEY}"
    assert opener.calls[1]["headers"]["authorization"] == f"Bearer {KEY}"
    assert opener.calls[2]["headers"]["authorization"] == f"Bearer {SAT}"


def test_a_turn_to_a_foreign_session_is_refused() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response({**OWNED_SESSION, "identity_id": "idn_9"}),
    )
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.turn.send"].execute(
            {"session_id": "sess_1", "text": "hello"},
            _proposal("qoder.agent.turn.send"),
            "proposal-1",
            _context(),
        )
    assert excinfo.value.args[0] == "QODER_AGENT_SESSION_NOT_OWNED"
    assert [call["method"] for call in opener.calls] == ["GET", "POST", "GET"]


def test_a_turn_to_an_unknown_session_is_refused() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _http_error(404, {"error": {"code": "session_not_found"}}),
    )
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.turn.send"].execute(
            {"session_id": "sess_9", "text": "hello"},
            _proposal("qoder.agent.turn.send"),
            "proposal-1",
            _context(),
        )
    assert excinfo.value.args[0] == "QODER_NOT_FOUND"
    assert len(opener.calls) == 3


def test_the_ownership_check_runs_before_a_proposal_exists() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response({**OWNED_SESSION, "identity_id": "idn_9"}),
    )
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.turn.send"].validate_scope(
            {"session_id": "sess_1", "text": "hello"}, _context()
        )
    assert excinfo.value.args[0] == "QODER_AGENT_SESSION_NOT_OWNED"
    assert len(opener.calls) == 3


def test_a_turn_is_sent_as_one_user_message() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response(OWNED_SESSION),
        _Response({"id": "evt_1"}),
    )
    result = tools["qoder.agent.turn.send"].execute(
        {"session_id": "sess_1", "text": "run the report"},
        _proposal("qoder.agent.turn.send"),
        "proposal-1",
        _context(),
    )
    assert result == {
        "identity_id": "idn_1",
        "session_id": "sess_1",
        "accepted": True,
        "event_id": "evt_1",
    }
    assert _body(opener.calls[3]) == {
        "events": [
            {
                "type": "user.message",
                "content": [{"type": "text", "text": "run the report"}],
            }
        ]
    }
    assert opener.calls[3]["headers"]["authorization"] == f"Bearer {SAT}"


def test_a_reply_is_read_without_a_credential_in_the_result() -> None:
    tools, _opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response(OWNED_SESSION),
        _Response(
            {
                "data": [
                    {
                        "id": "evt_1",
                        "type": "agent.message",
                        "content": [{"type": "text", "text": "the report is ready"}],
                    },
                    {"id": "evt_2", "type": "session.status_idle", "stop_reason": "end_turn"},
                ]
            }
        ),
    )
    result = tools["qoder.agent.reply.read"].execute(
        {"session_id": "sess_1", "after_id": "", "limit": 20},
        _proposal("qoder.agent.reply.read"),
        "proposal-1",
        _context(),
    )
    assert result["text"] == "the report is ready"
    assert result["idle"] is True
    assert result["last_event_id"] == "evt_2"
    rendered = json.dumps(result)
    assert SAT not in rendered
    assert KEY not in rendered


def test_a_platform_conflict_keeps_its_stable_code() -> None:
    tools, _opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _http_error(409, {"error": {"code": "identity_disabled"}}),
    )
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.session.start"].execute(
            {}, _proposal("qoder.agent.session.start"), "proposal-1", _context()
        )
    assert excinfo.value.args[0] == "QODER_CONFLICT"
    assert excinfo.value.__cause__ is not None


def test_a_proposal_for_another_scope_is_refused_before_any_call() -> None:
    tools, opener = _tools()
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tools["qoder.agent.turn.send"].execute(
            {"session_id": "sess_1", "text": "hello"},
            _proposal("qoder.agent.turn.send", requested_by="user-2"),
            "proposal-1",
            _context(),
        )
    assert excinfo.value.args[0] == "QODER_AGENT_SCOPE_MISMATCH"
    assert opener.calls == []


def test_a_disconnect_disables_the_callers_own_identity() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response({"id": "idn_1", "enabled": False}),
    )
    result = tools["qoder.agent.connection.disconnect"].execute(
        {}, _proposal("qoder.agent.connection.disconnect"), "proposal-1", _context()
    )
    assert result == {
        "identity_id": "idn_1",
        "enabled": False,
        "status": "disconnected",
    }
    assert str(opener.calls[1]["url"]).endswith("/identities/idn_1/disable")
    assert opener.calls[1]["headers"]["authorization"] == f"Bearer {KEY}"


def test_a_reconnect_enables_the_callers_own_identity() -> None:
    tools, opener = _tools(
        _Response(IDENTITY_ANSWERS[0]),
        _Response({"id": "idn_1", "enabled": True}),
    )
    result = tools["qoder.agent.connection.reconnect"].execute(
        {}, _proposal("qoder.agent.connection.reconnect"), "proposal-1", _context()
    )
    assert result == {"identity_id": "idn_1", "enabled": True, "status": "reconnected"}
    assert str(opener.calls[1]["url"]).endswith("/identities/idn_1/enable")


# -- gateway registration ----------------------------------------------------


def test_the_reverse_capabilities_are_internal_only() -> None:
    registry = CapabilityRegistry()
    client = QoderCloudAgentsClient(KEY, opener=_Opener(), default_template_id="tmpl")
    contracts = register_qoder_agent_capabilities(registry, client=client)
    assert {contract.capability_id for contract in contracts} == set(QODER_AGENT_TOOL_NAMES)
    for contract in contracts:
        assert contract.supported_hosts == ("internal",)
        assert contract.permission == "assistant.action"
        if contract.side_effect != "none":
            assert contract.approval_mode == "human"
            assert contract.service_binding.startswith("ai_action_runtime.propose:")


def test_no_credential_registers_nothing() -> None:
    registry = CapabilityRegistry()
    assert register_qoder_agent_capabilities(registry, client=None) == ()
    assert registry.snapshot() == ()


class _Authorizer:
    def allowed(self, principal: GatewayPrincipal, contract: object) -> bool:
        return True


class _Audit:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def record(self, **event: object) -> None:
        self.events.append(event)


def _gateway(*answers: object) -> tuple[UniversalCapabilityGateway, _Opener]:
    opener = _Opener(*answers)
    client = QoderCloudAgentsClient(
        KEY, opener=opener, default_template_id="tmpl_support"
    )
    registry = CapabilityRegistry()
    register_qoder_agent_capabilities(registry, client=client)
    gateway = UniversalCapabilityGateway(
        registry, authorizer=_Authorizer(), audit_sink=_Audit()
    )
    return gateway, opener


def _principal() -> GatewayPrincipal:
    return GatewayPrincipal(
        subject_id="user-1",
        tenant_id="tenant-1",
        roles=("planner",),
        active_context="personal",
        project_id="project-1",
        revision_id="revision-7",
        account_type="pro_user",
    )


def test_a_qoder_host_cannot_invoke_the_reverse_capability() -> None:
    gateway, opener = _gateway()
    with pytest.raises(AIGatewayError) as excinfo:
        gateway.invoke(
            _principal(),
            host="qoder",
            capability_id="qoder.agent.turn.send",
            version="1.0",
            payload={"session_id": "sess_1", "text": "hello"},
            idempotency_key="key-1",
        )
    assert excinfo.value.args[0] == "GATEWAY_HOST_NOT_SUPPORTED"
    assert opener.calls == []


def test_the_internal_host_reaches_the_reverse_capability() -> None:
    # The Gateway executor runs the ownership check and then runs it again before
    # the handler, so the platform is asked twice for the caller's own Identity.
    gateway, opener = _gateway(
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response(OWNED_SESSION),
        _Response(IDENTITY_ANSWERS[0]),
        _Response(IDENTITY_ANSWERS[1]),
        _Response(OWNED_SESSION),
        _Response(
            {
                "data": [
                    {
                        "id": "evt_1",
                        "type": "agent.message",
                        "content": [{"type": "text", "text": "done"}],
                    }
                ]
            }
        ),
    )
    result = gateway.invoke(
        _principal(),
        host="internal",
        capability_id="qoder.agent.reply.read",
        version="1.0",
        payload={"session_id": "sess_1"},
    )
    assert result["text"] == "done"
    assert result["identity_id"] == "idn_1"
    assert [call["method"] for call in opener.calls] == [
        "GET",
        "POST",
        "GET",
        "GET",
        "POST",
        "GET",
        "GET",
    ]
    assert opener.calls[-1]["headers"]["authorization"] == f"Bearer {SAT}"
