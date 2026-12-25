"""End-to-end tests for the CUBI MCP Server transport layer.

Proves:
- MCP protocol handshake (initialize)
- Tool discovery through Gateway
- Tool invocation through Gateway
- Authorization enforcement
- Audit trail recording
- Disconnect/reconnect resilience
"""
from __future__ import annotations

import io
import json
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from construction_pm.ai_gateway import (
    CapabilityContract,
    CapabilityRegistry,
    GatewayAuthorizer,
    GatewayAuditSink,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.identity_session import IdentityService, SQLiteIdentityStore
from construction_pm.mcp_authentication import MCPAuthenticator
from construction_pm.mcp_server import (
    INTERNAL_ERROR,
    METHOD_NOT_FOUND,
    PROJECT_SELECT_TOOL,
    MCP_PROTOCOL_VERSION,
    MCPServer,
    MCPServerConfig,
    _read_message,
    _write_message,
)
from construction_pm.qoder_host_adapter import QODER_HOST_ID


def _capability_tools(result: dict) -> list[dict]:
    """The gateway capabilities in a ``tools/list`` answer, without the transport's own selector.

    ``cubi_project_select`` is published beside the capabilities in every catalog, so a leg written
    against the gateway surface filters it out and stays about the gateway. The selector has its own
    legs, which read the same answer without filtering.
    """

    return [tool for tool in result["tools"] if tool["name"] != PROJECT_SELECT_TOOL]


class _RecordingAuthorizer:
    """Authorizer that records calls and can be toggled."""

    def __init__(self, allow: bool = True) -> None:
        self.allow = allow
        self.calls: list[tuple[str, str]] = []
        self.principals: list[GatewayPrincipal] = []

    def allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        self.calls.append((principal.subject_id, contract.capability_id))
        self.principals.append(principal)
        return self.allow


class _RecordingAuditSink:
    """Audit sink that records all events."""

    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, *, principal, capability_id, version, event_type, metadata) -> None:
        self.events.append({
            "subject_id": principal.subject_id,
            "capability_id": capability_id,
            "version": version,
            "event_type": event_type,
            "metadata": dict(metadata),
        })


def _make_contract(
    *,
    capability_id: str = "evm-summary",
    side_effect: str = "none",
    approval_mode: str = "none",
    supported_hosts: tuple[str, ...] = (QODER_HOST_ID, "internal"),
) -> CapabilityContract:
    return CapabilityContract(
        capability_id=capability_id,
        version="1.0",
        title=capability_id.replace("-", " ").title(),
        description=f"Test: {capability_id}",
        permission="evm.read",
        scope="tenant/project",
        service_binding=f"ai_action_runtime.read:{capability_id}",
        side_effect=side_effect,
        approval_mode=approval_mode,
        idempotent=True,
        revision_required=False,
        input_schema={"type": "object", "properties": {"baseline_id": {"type": "string"}}, "additionalProperties": False},
        output_schema={"type": "object", "properties": {"result": {"type": "string"}}, "additionalProperties": True},
        supported_hosts=supported_hosts,
    )


def _make_gateway(
    *,
    contracts: list[CapabilityContract] | None = None,
    authorizer: GatewayAuthorizer | None = None,
    audit_sink: GatewayAuditSink | None = None,
    executors: dict[str, object] | None = None,
) -> tuple[UniversalCapabilityGateway, _RecordingAuthorizer, _RecordingAuditSink]:
    registry = CapabilityRegistry()
    auth = authorizer or _RecordingAuthorizer()
    audit = audit_sink or _RecordingAuditSink()

    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=auth,
        audit_sink=audit,
    )

    for contract in contracts or []:
        executor = executors.get(contract.capability_id) if executors else None
        if executor is None:
            executor = lambda c, p, payload, ik: {"result": "ok", "capability": c.capability_id}
        registry.register(contract, executor)

    return gateway, auth, audit


def _request(method: str, params: dict | None = None, *, id: int | str | None = 1) -> dict:
    req: dict = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        req["params"] = params
    if id is not None:
        req["id"] = id
    return req


def _notification(method: str, params: dict | None = None) -> dict:
    return _request(method, params, id=None)


def _make_authenticator():
    """Real CUBI identity backed MCP authenticator with one registered user."""
    import sqlite3

    conn = sqlite3.connect(":memory:")
    store = SQLiteIdentityStore(conn)
    store.initialize()
    service = IdentityService(store, csrf_secret="x" * 64)
    authenticator = MCPAuthenticator(service)
    service.register("testuser", "TestPassword123")
    login = authenticator.login(username="testuser", password="TestPassword123")
    return authenticator, login["token"]


_AUTHENTICATOR, _TOKEN = _make_authenticator()


def _auth_request(method: str, params: dict | None = None, *, id: int | str | None = 1) -> dict:
    """Request carrying a valid CUBI session token."""
    merged = dict(params or {})
    merged["_cubi_token"] = _TOKEN
    return _request(method, merged, id=id)


@pytest.fixture()
def config():
    # Deployment scope only. Identity has no place in the configuration: every
    # principal comes from the resolved session token.
    return MCPServerConfig(project_id="project-1", revision_id="1")


@pytest.fixture()
def auth_token():
    """Create a real CUBI identity session and return its MCP token."""
    import sqlite3

    conn = sqlite3.connect(":memory:")
    store = SQLiteIdentityStore(conn)
    store.initialize()
    service = IdentityService(store, csrf_secret="x" * 64)
    authenticator = MCPAuthenticator(service)
    service.register("testuser", "TestPassword123")
    login = authenticator.login(username="testuser", password="TestPassword123")
    return login["token"], authenticator


def _auth_params(params: dict | None, token: str) -> dict:
    """Attach the CUBI session token to request params."""
    merged = dict(params or {})
    merged["_cubi_token"] = token
    return merged


class TestMCPProtocolHandshake:
    """Test MCP initialize handshake."""

    def test_initialize_returns_protocol_version(self, config):
        gateway, _, _ = _make_gateway()
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)

        result = server.handle_request(_request("initialize", {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "clientInfo": {"name": "test", "version": "0.1"},
        }))

        assert result["result"]["protocolVersion"] == MCP_PROTOCOL_VERSION
        assert result["result"]["serverInfo"]["name"] == "cubi-gateway"
        assert "tools" in result["result"]["capabilities"]

    def test_initialized_notification_returns_no_response(self, config):
        gateway, _, _ = _make_gateway()
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)

        server.handle_request(_request("initialize", {}))
        response = server.handle_request(_notification("initialized"))

        assert response is None

    def test_ping_returns_empty_result(self, config):
        gateway, _, _ = _make_gateway()
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)

        result = server.handle_request(_request("ping"))
        assert result["result"] == {}


class TestMCPToolDiscovery:
    """Test tool discovery through Gateway."""

    def test_tools_list_returns_gateway_capabilities(self, config):
        contract = _make_contract(capability_id="evm-summary")
        gateway, _, _ = _make_gateway(contracts=[contract])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/list"))

        tools = _capability_tools(result["result"])
        assert len(tools) == 1
        assert tools[0]["name"] == "evm-summary"
        assert "description" in tools[0]
        assert "inputSchema" in tools[0]

    def test_tools_list_returns_multiple_capabilities(self, config):
        contracts = [
            _make_contract(capability_id="evm-summary"),
            _make_contract(capability_id="schedule-critical-path"),
            _make_contract(capability_id="project-comparison"),
        ]
        gateway, _, _ = _make_gateway(contracts=contracts)
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/list"))

        tools = _capability_tools(result["result"])
        assert len(tools) == 3
        names = {t["name"] for t in tools}
        assert "evm-summary" in names
        assert "schedule-critical-path" in names
        assert "project-comparison" in names

    def test_the_selector_is_published_beside_the_gateway_catalog(self, config):
        """A host that only speaks tools must be able to find the one call that moves a session."""

        gateway, auth, audit = _make_gateway(contracts=[_make_contract(capability_id="evm-summary")])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/list"))

        names = [tool["name"] for tool in result["result"]["tools"]]
        assert names == ["evm-summary", PROJECT_SELECT_TOOL]
        selector = result["result"]["tools"][-1]
        assert selector["inputSchema"]["required"] == ["project_id"]
        assert set(selector["inputSchema"]["properties"]) == {"project_id", "revision_id"}
        assert "enum" not in selector["inputSchema"]["properties"]["project_id"], (
            "a pinned or single-project session must not be fenced into one id"
        )
        # Publishing it is not invoking it, and it is not a gateway capability: the authorizer saw the
        # real contract during discovery and nothing was audited.
        assert {capability for _, capability in auth.calls} == {"evm-summary"}, auth.calls
        assert audit.events == []

    def test_tools_list_requires_initialization(self, config):
        gateway, _, _ = _make_gateway(contracts=[_make_contract()])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)

        result = server.handle_request(_auth_request("tools/list"))

        assert "error" in result
        assert result["error"]["code"] == INTERNAL_ERROR

    def test_tools_list_filters_by_qoder_host(self, config):
        qoder_contract = _make_contract(
            capability_id="evm-summary",
            supported_hosts=(QODER_HOST_ID,),
        )
        internal_contract = _make_contract(
            capability_id="internal-only",
            supported_hosts=("internal",),
        )
        gateway, _, _ = _make_gateway(contracts=[qoder_contract, internal_contract])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/list"))

        tools = result["result"]["tools"]
        names = {t["name"] for t in tools}
        assert "evm-summary" in names
        assert "internal-only" not in names


class TestMCPToolInvocation:
    """Test tool invocation through Gateway."""

    def test_tools_call_invokes_through_gateway(self, config):
        contract = _make_contract(capability_id="evm-summary")
        gateway, auth, audit = _make_gateway(contracts=[contract])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/call", {
            "name": "evm-summary",
            "arguments": {"baseline_id": "BL-001"},
        }))

        content = result["result"]["content"]
        assert len(content) == 1
        assert content[0]["type"] == "text"
        parsed = json.loads(content[0]["text"])
        assert parsed["result"] == "ok"

    def test_tools_call_records_audit_events(self, config):
        contract = _make_contract(capability_id="evm-summary")
        gateway, _, audit = _make_gateway(contracts=[contract])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        server.handle_request(_auth_request("tools/call", {
            "name": "evm-summary",
            "arguments": {},
        }))

        event_types = [e["event_type"] for e in audit.events]
        assert "invocation_started" in event_types or "invocation_succeeded" in event_types

    def test_tools_call_returns_error_for_unknown_tool(self, config):
        gateway, _, _ = _make_gateway()
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/call", {
            "name": "nonexistent-tool",
            "arguments": {},
        }))

        assert result["result"]["isError"] is True

    def test_tools_call_requires_initialization(self, config):
        gateway, _, _ = _make_gateway(contracts=[_make_contract()])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)

        result = server.handle_request(_auth_request("tools/call", {
            "name": "evm-summary",
            "arguments": {},
        }))

        assert "error" in result

    def test_tools_call_missing_name_returns_error(self, config):
        gateway, _, _ = _make_gateway()
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/call", {
            "arguments": {},
        }))

        assert "error" in result


class TestMCPAuthorization:
    """Test authorization enforcement through Gateway."""

    def test_denied_invocation_returns_error(self, config):
        contract = _make_contract(capability_id="evm-summary")
        authorizer = _RecordingAuthorizer(allow=False)
        gateway, _, _ = _make_gateway(contracts=[contract], authorizer=authorizer)
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_auth_request("tools/call", {
            "name": "evm-summary",
            "arguments": {},
        }))

        assert result["result"]["isError"] is True
        assert "Error" in result["result"]["content"][0]["text"]

    def test_authorizer_is_called_for_invocation(self, config):
        contract = _make_contract(capability_id="evm-summary")
        authorizer = _RecordingAuthorizer(allow=True)
        gateway, _, _ = _make_gateway(contracts=[contract], authorizer=authorizer)
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        server.handle_request(_auth_request("tools/call", {
            "name": "evm-summary",
            "arguments": {},
        }))

        identity = _AUTHENTICATOR.resolve(_TOKEN)
        assert len(authorizer.calls) > 0
        assert authorizer.calls[0][0] == identity.user_id
        # The principal the Gateway authorizes is the session's own identity: the
        # stored account type and the deployment project scope, never a value a
        # model could put in the tool arguments.
        principal = authorizer.principals[0]
        assert principal.tenant_id == identity.tenant_id
        assert principal.account_type == identity.account_type
        assert principal.project_id == config.project_id


class TestMCPMethodNotFound:
    """Test unknown method handling."""

    def test_unknown_method_returns_error(self, config):
        gateway, _, _ = _make_gateway()
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_request("unknown/method"))

        assert "error" in result
        assert result["error"]["code"] == METHOD_NOT_FOUND


class TestMCPSTDIOTransport:
    """Test STDIO transport encoding/decoding."""

    def test_write_and_read_round_trip(self):
        buf = io.BytesIO()
        message = {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}

        _write_message(buf, message)

        buf.seek(0)
        decoded = _read_message(buf)

        assert decoded == message

    def test_newline_delimited_json_read(self):
        """Server can read newline-delimited JSON (alternative framing)."""
        message = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        buf = io.BytesIO()
        buf.write(json.dumps(message).encode("utf-8") + b"\n")

        buf.seek(0)
        decoded = _read_message(buf)

        assert decoded == message

    def test_multiple_messages_round_trip(self):
        buf = io.BytesIO()
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "method": "initialized"},
        ]

        for msg in messages:
            _write_message(buf, msg)

        buf.seek(0)
        decoded = []
        while True:
            msg = _read_message(buf)
            if msg is None:
                break
            decoded.append(msg)

        assert len(decoded) == 3
        assert decoded[0]["id"] == 1
        assert decoded[1]["id"] == 2
        assert "id" not in decoded[2]


class TestMCPReconnect:
    """Test disconnect/reconnect resilience."""

    def test_shutdown_and_reinitialize(self, config):
        contract = _make_contract(capability_id="evm-summary")
        gateway, _, _ = _make_gateway(contracts=[contract])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)

        server.handle_request(_request("initialize", {}))
        result1 = server.handle_request(_auth_request("tools/list"))
        assert len(_capability_tools(result1["result"])) == 1

        server.handle_request(_request("shutdown"))

        server.handle_request(_request("initialize", {}))
        result2 = server.handle_request(_auth_request("tools/list"))
        assert len(_capability_tools(result2["result"])) == 1

    def test_gateway_survives_multiple_sessions(self, config):
        contract = _make_contract(capability_id="evm-summary")
        gateway, _, audit = _make_gateway(contracts=[contract])

        for i in range(3):
            server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
            server.handle_request(_request("initialize", {}))
            result = server.handle_request(_auth_request("tools/call", {
                "name": "evm-summary",
                "arguments": {},
            }))
            assert "error" not in result

        assert len(audit.events) >= 3


class TestMCPEndToEnd:
    """Full end-to-end flow through STDIO transport."""

    def test_full_flow_via_stdio(self, config):
        contract = _make_contract(capability_id="project-comparison")
        gateway, _, audit = _make_gateway(contracts=[contract])

        buf = io.BytesIO()
        messages = [
            _request("initialize", {"protocolVersion": MCP_PROTOCOL_VERSION}),
            _notification("initialized"),
            _auth_request("tools/list"),
            _auth_request("tools/call", {"name": "project-comparison", "arguments": {"baseline_id": "BL-001"}}),
        ]
        for msg in messages:
            _write_message(buf, msg)

        buf.seek(0)
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        responses = []
        while True:
            req = _read_message(buf)
            if req is None:
                break
            resp = server.handle_request(req)
            if resp is not None:
                responses.append(resp)

        assert len(responses) == 3
        assert responses[0]["result"]["protocolVersion"] == MCP_PROTOCOL_VERSION
        assert len(_capability_tools(responses[1]["result"])) == 1
        assert _capability_tools(responses[1]["result"])[0]["name"] == "project-comparison"
        content = responses[2]["result"]["content"]
        assert content[0]["type"] == "text"
        parsed = json.loads(content[0]["text"])
        assert parsed["capability"] == "project-comparison"

        event_types = [e["event_type"] for e in audit.events]
        assert any("succeeded" in et or "started" in et for et in event_types)


class _StubProjectAccess:
    """Project-access resolver that answers only for listed membership rows."""

    def __init__(self, rows: set[tuple[str, str]] = frozenset()) -> None:
        self.rows = rows
        self.queries: list[tuple[str, str, str]] = []

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        self.queries.append((tenant_id, project_id, user_id))
        return object() if (project_id, user_id) in self.rows else None


class TestMCPProjectScope:
    """Project scope is decided by the server from a membership row, never by the caller."""

    def test_select_without_membership_is_refused(self, config):
        gateway, authorizer, _ = _make_gateway(contracts=[_make_contract()])
        access = _StubProjectAccess()
        server = MCPServer(
            gateway=gateway, config=config, authenticator=_AUTHENTICATOR, project_access=access
        )
        server.handle_request(_request("initialize", {}))
        identity = _AUTHENTICATOR.resolve(_TOKEN)

        result = server.handle_request(
            _auth_request("cubi/project_select", {"project_id": "project-stranger"})
        )

        assert result["error"]["message"] == "MCP_PROJECT_NOT_AUTHORIZED"
        # The refusal came from reading the membership row, not from a claim in the
        # request: the resolver was asked about this user and this project.
        assert access.queries == [(identity.tenant_id, "project-stranger", identity.user_id)]
        assert authorizer.principals == []

    def test_selected_project_replaces_the_deployment_default(self, config):
        gateway, authorizer, _ = _make_gateway(contracts=[_make_contract()])
        identity = _AUTHENTICATOR.resolve(_TOKEN)
        access = _StubProjectAccess({("project-selected", identity.user_id)})
        server = MCPServer(
            gateway=gateway, config=config, authenticator=_AUTHENTICATOR, project_access=access
        )
        server.handle_request(_request("initialize", {}))

        selected = server.handle_request(
            _auth_request("cubi/project_select", {"project_id": "project-selected", "revision_id": "7"})
        )
        assert selected["result"]["selected"] is True
        assert selected["result"]["project_id"] == "project-selected"
        assert selected["result"]["account_type"] == identity.account_type

        server.handle_request(_auth_request("tools/call", {"name": "evm-summary", "arguments": {}}))

        assert authorizer.principals[0].project_id == "project-selected"
        assert authorizer.principals[0].revision_id == "7"

    def test_status_reports_where_the_scope_came_from(self, config):
        gateway, _, _ = _make_gateway(contracts=[_make_contract()])
        identity = _AUTHENTICATOR.resolve(_TOKEN)
        server = MCPServer(
            gateway=gateway,
            config=config,
            authenticator=_AUTHENTICATOR,
            project_access=_StubProjectAccess({("project-selected", identity.user_id)}),
        )
        server.handle_request(_request("initialize", {}))

        default = server.handle_request(_auth_request("auth/status"))
        assert default["result"]["scope_source"] == "deployment_default"
        assert default["result"]["project_id"] == "project-1"

        server.handle_request(_auth_request("cubi/project_select", {"project_id": "project-selected"}))
        selected = server.handle_request(_auth_request("auth/status"))
        assert selected["result"]["scope_source"] == "selected"
        assert selected["result"]["project_id"] == "project-selected"

    def test_select_requires_authentication(self, config):
        gateway, _, _ = _make_gateway(contracts=[_make_contract()])
        server = MCPServer(
            gateway=gateway, config=config, authenticator=_AUTHENTICATOR,
            project_access=_StubProjectAccess(),
        )
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(_request("cubi/project_select", {"project_id": "project-1"}))

        assert "error" in result
        assert server._project_scope == {}

    def test_select_without_a_resolver_is_refused_not_allowed(self, config):
        gateway, _, _ = _make_gateway(contracts=[_make_contract()])
        server = MCPServer(gateway=gateway, config=config, authenticator=_AUTHENTICATOR)
        server.handle_request(_request("initialize", {}))

        result = server.handle_request(
            _auth_request("cubi/project_select", {"project_id": "project-1"})
        )

        assert result["error"]["message"] == "MCP_PROJECT_ACCESS_NOT_CONFIGURED"

    def test_logout_drops_the_pinned_scope(self, config):
        gateway, _, _ = _make_gateway(contracts=[_make_contract()])
        identity = _AUTHENTICATOR.resolve(_TOKEN)
        server = MCPServer(
            gateway=gateway, config=config, authenticator=_AUTHENTICATOR,
            project_access=_StubProjectAccess({("project-selected", identity.user_id)}),
        )
        server.handle_request(_request("initialize", {}))
        server.handle_request(_auth_request("cubi/project_select", {"project_id": "project-selected"}))
        assert server._project_scope != {}

        server.handle_request(_auth_request("auth/logout"))

        assert server._project_scope == {}
