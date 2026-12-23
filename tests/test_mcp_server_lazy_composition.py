"""The stdio connector answers the handshake before it imports the platform.

Qoder drops an MCP server that has not finished handshaking inside 30 seconds. Measured on the launch the
plugin declares (``py -3 -m construction_pm.mcp_server_cli``, cwd the plugin root), importing that module at
all cost **19.8 s warm** and **28.5-31.9 s cold**, because its module scope imported the 68 platform modules
the composition needs -- while the handshake itself needs none of them. So ``main()`` now hands the loop
``_compose``, a zero-argument factory, and ``MCPServer`` calls it the first time a request touches the
composed surface. The same probe after the change: ``initialize`` answers at **t+2.55 s**, ``ping`` at
**t+2.55 s** without composing, and the composition banner appears only when ``tools/list`` is answered at
**t+23.96 s**.

These legs pin the mechanism rather than the clock, because the clock is what CI cannot promise: the module
graph is asserted in a subprocess, and the deferral and memoisation are asserted by counting factory calls.
"""
from __future__ import annotations

import io
import json
import os
import pathlib
import subprocess
import sys

import pytest

from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway
from construction_pm.mcp_server import (
    INTERNAL_ERROR,
    INVALID_REQUEST,
    PROTECTED_METHODS,
    MCPServer,
    MCPServerConfig,
    MCPError,
    run_mcp_server,
)

REPO_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"


def _request(**fields) -> bytes:
    return (json.dumps({"jsonrpc": "2.0", **fields}) + "\n").encode("utf-8")


def _frames(blob: bytes) -> list[dict]:
    """Decode the Content-Length-framed replies the loop wrote."""

    out = []
    stream = io.BytesIO(blob)
    while True:
        header = stream.readline()
        if not header:
            break
        if not header.startswith(b"Content-Length"):
            continue
        length = int(header.split(b":")[1].strip())
        while True:
            blank = stream.readline()
            if not blank or blank.strip() == b"":
                break
        out.append(json.loads(stream.read(length).decode("utf-8")))
    return out


class _CountingConnector:
    """A stand-in for ``mcp_server_cli._compose`` that records every call."""

    def __init__(self, bundle=None, raises=None):
        self.calls = 0
        self.raises = raises
        self.bundle = dict(
            bundle
            if bundle is not None
            else {
                "gateway": object(),
                "config": MCPServerConfig(project_id="pinned-by-bundle"),
                "authenticator": None,
                "project_access": None,
            }
        )

    def __call__(self):
        self.calls += 1
        if self.raises is not None and self.calls <= self.raises:
            raise RuntimeError("COMPOSE_FAILED_FOR_TEST")
        return self.bundle


class _FakeAuthorizer:
    def authorize(self, principal, contract):  # pragma: no cover - never reached
        return None


class _FakeAuditSink:
    def record(self, *args, **kwargs):  # pragma: no cover - never reached
        return None


def _gateway() -> UniversalCapabilityGateway:
    return UniversalCapabilityGateway(
        CapabilityRegistry(), authorizer=_FakeAuthorizer(), audit_sink=_FakeAuditSink()
    )


def test_the_handshake_methods_are_not_protected():
    """Adding a handshake method to ``PROTECTED_METHODS`` would re-break the boot."""

    assert PROTECTED_METHODS == frozenset(
        {
            "auth/login",
            "auth/logout",
            "auth/status",
            "cubi/project_select",
            "tools/list",
            "tools/call",
        }
    )
    for free in ("initialize", "initialized", "ping", "shutdown"):
        assert free not in PROTECTED_METHODS


def test_initialize_and_ping_reply_with_the_factory_never_called():
    connector = _CountingConnector()
    server = MCPServer(connector=connector)

    initialized = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert initialized["result"]["serverInfo"]["name"], initialized
    assert server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"] == {}
    server.handle_request({"jsonrpc": "2.0", "method": "initialized", "params": {}})

    assert connector.calls == 0, "the handshake composed the platform"
    assert server.gateway is None


def test_the_first_protected_request_composes_exactly_once():
    connector = _CountingConnector()
    server = MCPServer(connector=connector)
    server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    first = server.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}})
    second = server.handle_request({"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {}})

    # The bundle carries no credential and no authenticator, so discovery refuses on identity
    # rather than inventing a session -- and it refuses twice, after composing once.
    assert connector.calls == 1, connector.calls
    assert first["error"]["message"] == second["error"]["message"] == "MCP_AUTHENTICATION_NOT_CONFIGURED"
    assert first["error"]["code"] == INVALID_REQUEST
    assert server.gateway is connector.bundle["gateway"]
    assert server.config is connector.bundle["config"]
    assert server.config.project_id == "pinned-by-bundle"


def test_the_stdio_loop_takes_a_connector_and_answers_both_requests():
    connector = _CountingConnector()
    stdin = io.BytesIO(
        _request(id=1, method="initialize", params={})
        + _request(id=2, method="tools/list", params={})
        + _request(method="shutdown")
    )
    stdout = io.BytesIO()

    run_mcp_server(connector, stdin=stdin, stdout=stdout)

    frames = _frames(stdout.getvalue())
    assert [frame["id"] for frame in frames] == [1, 2], frames
    assert "protocolVersion" in frames[0]["result"]
    assert frames[1]["error"]["message"] == "MCP_AUTHENTICATION_NOT_CONFIGURED"
    assert connector.calls == 1
    assert connector.bundle["gateway"] is not None


def test_an_in_process_gateway_is_still_honoured_positionally():
    """Every caller that already composed a gateway keeps its behaviour unchanged."""

    gateway = _gateway()
    stdin = io.BytesIO(
        _request(id=0, method="initialize", params={}) + _request(id=1, method="tools/list", params={})
    )
    stdout = io.BytesIO()

    run_mcp_server(gateway, MCPServerConfig(), authenticator=None, stdin=stdin, stdout=stdout)

    frames = _frames(stdout.getvalue())
    assert ["result" in f for f in frames] == [True, False], frames
    assert frames[1]["error"]["message"] == "MCP_AUTHENTICATION_NOT_CONFIGURED"


def test_a_composition_that_fails_is_retried_rather_than_memoised():
    """A store that is briefly locked must not cost the session its whole connector."""

    connector = _CountingConnector(raises=1)
    server = MCPServer(connector=connector)
    server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    failed = server.handle_request({"jsonrpc": "2.0", "id": 5, "method": "tools/list", "params": {}})
    assert failed["error"]["code"] == INTERNAL_ERROR
    assert "COMPOSE_FAILED_FOR_TEST" in failed["error"]["message"]
    assert server.gateway is None

    retried = server.handle_request({"jsonrpc": "2.0", "id": 6, "method": "tools/list", "params": {}})
    assert connector.calls == 2
    assert retried["error"]["message"] == "MCP_AUTHENTICATION_NOT_CONFIGURED"
    assert server.gateway is connector.bundle["gateway"]


def test_a_server_with_neither_gateway_nor_connector_names_the_missing_surface():
    server = MCPServer()

    with pytest.raises(MCPError) as raised:
        server._require_gateway()

    assert raised.value.code == INTERNAL_ERROR
    assert raised.value.message == "MCP_SERVER_HAS_NO_COMPOSED_SURFACE"


def test_importing_the_entry_point_does_not_import_the_platform():
    """The durable form of the boot measurement: the module graph, not the clock.

    ``openpyxl`` alone was 4.0 s of the 15.8 s self time in ``-X importtime`` over the old module scope, and
    ``construction_pm.backend_p0.models`` a further 224 ms. Neither may be reachable from ``import
    construction_pm.mcp_server_cli`` any more -- only the loop and the modules the handshake needs.
    """

    code = (
        "import json, sys\n"
        "import construction_pm.mcp_server_cli  # noqa: F401\n"
        "import construction_pm.mcp_server as loop\n"
        "cp = sorted(m for m in sys.modules if m.startswith('construction_pm'))\n"
        "print(json.dumps({"
        "'openpyxl': 'openpyxl' in sys.modules, "
        "'backend_p0.models': 'construction_pm.backend_p0.models' in sys.modules, "
        "'tool_registry': 'construction_pm.ai_action_tool_registry' in sys.modules, "
        "'document_application': 'construction_pm.document_application' in sys.modules, "
        "'count': len(cp), 'has_loop': hasattr(loop, 'PROTECTED_METHODS')}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        cwd=str(REPO_SRC.parent),
        env=dict(os.environ, PYTHONPATH=str(REPO_SRC)),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stderr[-800:]
    facts = json.loads(result.stdout.strip())

    assert facts["has_loop"] is True
    assert facts["openpyxl"] is False, "the entry point imports openpyxl at module scope again"
    assert facts["backend_p0.models"] is False
    assert facts["tool_registry"] is False, "the capability registry is imported before it is needed"
    assert facts["document_application"] is False, "the document register is imported at boot again"
    # Measured 14 on the refactored tree against 501 before it; the bound leaves room for the
    # handshake's own imports without letting the old graph come back.
    assert facts["count"] < 60, facts["count"]
