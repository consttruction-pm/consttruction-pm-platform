"""MCP Server transport layer for the CUBI Universal AI Gateway.

Implements the Model Context Protocol (MCP) over STDIO, bridging Qoder
to the CUBI Gateway through the QoderHostAdapter. All discovery and
invocation goes through the Gateway — no parallel access paths.

Protocol: JSON-RPC 2.0 with Content-Length headers (same as LSP).

Supported methods:
- initialize: handshake and capability announcement
- tools/list: discover CUBI capabilities via Gateway
- tools/call: invoke a CUBI capability via Gateway
- shutdown: graceful termination
"""
from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass, field
from typing import IO, Any, Mapping

from .ai_gateway import CapabilityRegistry, GatewayPrincipal, UniversalCapabilityGateway
from .mcp_authentication import (
    MCPAuthenticatedIdentity,
    MCPAuthenticationError,
    MCPAuthenticator,
    extract_token,
)
from .qoder_host_adapter import QODER_HOST_ID, QoderHostAdapter, QoderSession


MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "cubi-gateway"
SERVER_VERSION = "0.1.0"


class MCPError(Exception):
    """JSON-RPC error with code and message."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data is not None:
            result["data"] = self.data
        return result


PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


@dataclass
class MCPServerConfig:
    """Configuration for the MCP server."""

    tenant_id: str = "default"
    subject_id: str = "mcp-user"
    project_id: str | None = None
    revision_id: str | None = None
    roles: tuple[str, ...] = ("project_manager",)


@dataclass
class MCPServer:
    """MCP Server bridging Qoder to the CUBI Universal AI Gateway.

    All tool discovery and invocation goes through the Gateway via
    QoderHostAdapter. The server does not access canonical services
    directly.

    When an authenticator is supplied, tools/list and tools/call require a
    valid CUBI session token and the principal is resolved from the real
    identity store. Without an authenticator the server refuses every
    protected operation.
    """

    gateway: UniversalCapabilityGateway
    config: MCPServerConfig = field(default_factory=MCPServerConfig)
    authenticator: MCPAuthenticator | None = None
    _session: QoderSession | None = field(default=None, init=False, repr=False)
    _initialized: bool = field(default=False, init=False, repr=False)

    def _get_session(self, identity: MCPAuthenticatedIdentity | None = None) -> QoderSession:
        if identity is not None:
            principal = GatewayPrincipal(
                subject_id=identity.user_id,
                tenant_id=identity.tenant_id,
                roles=tuple(sorted(identity.roles)),
                active_context="personal",
                project_id=self.config.project_id,
                revision_id=self.config.revision_id,
            )
            return QoderSession(
                principal=principal,
                session_id=f"mcp-{uuid.uuid4().hex[:12]}",
            )
        if self._session is None:
            principal = GatewayPrincipal(
                subject_id=self.config.subject_id,
                tenant_id=self.config.tenant_id,
                roles=self.config.roles,
                active_context="personal",
                project_id=self.config.project_id,
                revision_id=self.config.revision_id,
            )
            self._session = QoderSession(
                principal=principal,
                session_id=f"mcp-{uuid.uuid4().hex[:12]}",
            )
        return self._session

    def _require_identity(self, params: Any) -> MCPAuthenticatedIdentity:
        if self.authenticator is None:
            raise MCPError(
                INVALID_REQUEST,
                "MCP_AUTHENTICATION_NOT_CONFIGURED",
            )
        token = extract_token(params)
        try:
            return self.authenticator.resolve(token)
        except MCPAuthenticationError as exc:
            raise MCPError(INVALID_REQUEST, exc.code) from exc

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """Handle a single JSON-RPC request. Returns response dict or None for notifications."""
        jsonrpc = request.get("jsonrpc")
        if jsonrpc != "2.0":
            raise MCPError(INVALID_REQUEST, "Invalid JSON-RPC version")

        method = request.get("method")
        if not isinstance(method, str):
            raise MCPError(INVALID_REQUEST, "Missing method")

        params = request.get("params", {})
        request_id = request.get("id")

        is_notification = request_id is None

        try:
            result = self._dispatch(method, params)
        except MCPError as exc:
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": exc.to_dict(),
            }
        except Exception as exc:
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": INTERNAL_ERROR, "message": str(exc)},
            }

        if is_notification:
            return None

        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": result,
        }

    def _dispatch(self, method: str, params: Any) -> Any:
        if method == "initialize":
            return self._handle_initialize(params)
        if method == "initialized":
            return None
        if method == "shutdown":
            return self._handle_shutdown()
        if method == "exit":
            sys.exit(0)
        if method == "auth/login":
            return self._handle_auth_login(params)
        if method == "auth/logout":
            return self._handle_auth_logout(params)
        if method == "auth/status":
            return self._handle_auth_status(params)
        if method == "tools/list":
            return self._handle_tools_list(params)
        if method == "tools/call":
            return self._handle_tools_call(params)
        if method == "ping":
            return {}
        raise MCPError(METHOD_NOT_FOUND, f"Method not found: {method}")

    def _handle_auth_login(self, params: Any) -> dict[str, Any]:
        if self.authenticator is None:
            raise MCPError(INVALID_REQUEST, "MCP_AUTHENTICATION_NOT_CONFIGURED")
        if not isinstance(params, Mapping):
            raise MCPError(INVALID_PARAMS, "Params must be an object")
        username = params.get("username")
        password = params.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            raise MCPError(INVALID_PARAMS, "Username and password are required")
        client_ip = params.get("client_ip", "")
        try:
            return self.authenticator.login(
                username=username,
                password=password,
                client_ip=str(client_ip),
            )
        except MCPAuthenticationError as exc:
            raise MCPError(INVALID_REQUEST, exc.code) from exc

    def _handle_auth_logout(self, params: Any) -> dict[str, Any]:
        if self.authenticator is None:
            raise MCPError(INVALID_REQUEST, "MCP_AUTHENTICATION_NOT_CONFIGURED")
        token = extract_token(params)
        if not token:
            raise MCPError(INVALID_PARAMS, "Session token is required")
        return self.authenticator.logout(token)

    def _handle_auth_status(self, params: Any) -> dict[str, Any]:
        if self.authenticator is None:
            return {"authenticated": False}
        return self.authenticator.status(extract_token(params))

    def _handle_initialize(self, params: Any) -> dict[str, Any]:
        self._initialized = True
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": False},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
        }

    def _handle_shutdown(self) -> None:
        self._initialized = False

    def _handle_tools_list(self, params: Any) -> dict[str, Any]:
        if not self._initialized:
            raise MCPError(INTERNAL_ERROR, "Server not initialized")

        identity = self._require_identity(params)

        adapter = QoderHostAdapter(self.gateway)
        session = self._get_session(identity)
        contracts = adapter.discover(session, include_schemas=True)

        tools = []
        for contract in contracts:
            tool = {
                "name": contract["capability_id"],
                "description": contract.get("description", ""),
                "inputSchema": contract.get("input_schema", {
                    "type": "object",
                    "properties": {},
                }),
            }
            tools.append(tool)

        return {"tools": tools}

    def _handle_tools_call(self, params: Any) -> dict[str, Any]:
        if not self._initialized:
            raise MCPError(INTERNAL_ERROR, "Server not initialized")

        if not isinstance(params, Mapping):
            raise MCPError(INVALID_PARAMS, "Params must be an object")

        identity = self._require_identity(params)

        name = params.get("name")
        if not isinstance(name, str) or not name.strip():
            raise MCPError(INVALID_PARAMS, "Missing tool name")

        arguments = params.get("arguments", {})
        if not isinstance(arguments, Mapping):
            raise MCPError(INVALID_PARAMS, "Arguments must be an object")

        adapter = QoderHostAdapter(self.gateway)
        session = self._get_session(identity)

        idempotency_key = f"mcp-{uuid.uuid4().hex}"

        try:
            result = adapter.invoke(
                session,
                capability_id=name,
                version="1.0",
                payload=arguments,
                idempotency_key=idempotency_key,
            )
        except Exception as exc:
            error_msg = str(exc)
            return {
                "content": [
                    {"type": "text", "text": f"Error: {error_msg}"},
                ],
                "isError": True,
            }

        result_text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
        return {
            "content": [
                {"type": "text", "text": result_text},
            ],
        }


def _read_message(stream: IO[bytes]) -> dict[str, Any] | None:
    """Read a single MCP message from a binary stream.

    Supports both Content-Length headers (MCP/LSP standard) and
    newline-delimited JSON (alternative framing).
    """
    line = stream.readline()
    if not line:
        return None

    line_str = line.decode("utf-8", errors="replace").strip()
    if not line_str:
        return None

    # Try newline-delimited JSON first
    if line_str.startswith("{"):
        try:
            return json.loads(line_str)
        except json.JSONDecodeError:
            pass

    # Otherwise, treat as Content-Length header
    headers: dict[str, str] = {}
    if ":" in line_str:
        key, _, value = line_str.partition(":")
        headers[key.strip().lower()] = value.strip()

    while True:
        header_line = stream.readline()
        if not header_line:
            return None
        header_str = header_line.decode("utf-8", errors="replace").strip()
        if not header_str:
            break
        if ":" in header_str:
            key, _, value = header_str.partition(":")
            headers[key.strip().lower()] = value.strip()

    content_length_str = headers.get("content-length")
    if content_length_str is None:
        return None
    try:
        content_length = int(content_length_str)
    except ValueError:
        return None

    body = stream.read(content_length)
    if len(body) < content_length:
        return None

    try:
        return json.loads(body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def _write_message(stream: IO[bytes], message: dict[str, Any]) -> None:
    """Write a single MCP message to a binary stream.

    Uses Content-Length headers (MCP/LSP standard).
    """
    body = json.dumps(message, ensure_ascii=False, default=str).encode("utf-8")
    header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
    stream.write(header)
    stream.write(body)
    stream.flush()


def run_mcp_server(
    gateway: UniversalCapabilityGateway,
    config: MCPServerConfig | None = None,
    *,
    authenticator: MCPAuthenticator | None = None,
    stdin: IO[bytes] | None = None,
    stdout: IO[bytes] | None = None,
) -> None:
    """Run the MCP server loop reading from stdin and writing to stdout."""
    in_stream = stdin or sys.stdin.buffer
    out_stream = stdout or sys.stdout.buffer
    server = MCPServer(
        gateway=gateway,
        config=config or MCPServerConfig(),
        authenticator=authenticator,
    )

    while True:
        request = _read_message(in_stream)
        if request is None:
            break

        response = server.handle_request(request)
        if response is not None:
            _write_message(out_stream, response)


__all__ = [
    "MCPServer",
    "MCPServerConfig",
    "MCPError",
    "run_mcp_server",
]
