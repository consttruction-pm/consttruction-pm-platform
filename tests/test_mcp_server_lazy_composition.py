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

A second half arrived on 2026-12-24, and it is the half the clock story was missing: what the loop *writes*.
It framed its replies with ``Content-Length`` headers while Qoder reads newline-delimited JSON, so a connector
answering ``initialize`` in 0.43 s was still dropped at 30000 ms -- and every local probe passed because it was
written to read that same framing. The wire legs at the end of this module assert the default shape, the switch,
the lenient input, and the refusal of an unknown value.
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
from construction_pm import mcp_server_cli
from construction_pm.mcp_authentication import MCPAuthenticatedIdentity, MCPAuthenticationError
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


def _messages(blob: bytes) -> list[dict]:
    """Decode the newline-delimited replies the stdio loop writes by default.

    This is the framing the MCP stdio transport specifies, and the only one Qoder parses: a
    connector whose reply begins with a header line is dropped at "did not finish connecting
    within 30000ms" no matter how fast its process is. See
    ``test_the_stdio_loop_answers_one_message_per_line``.
    """

    return [json.loads(line) for line in blob.decode("utf-8").splitlines() if line.strip()]


def _header_frames(blob: bytes) -> list[dict]:
    """Decode ``Content-Length`` frames, which only the opt-in switch may produce."""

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

    replies = _messages(stdout.getvalue())
    assert [reply["id"] for reply in replies] == [1, 2], replies
    assert "protocolVersion" in replies[0]["result"]
    assert replies[1]["error"]["message"] == "MCP_AUTHENTICATION_NOT_CONFIGURED"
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

    replies = _messages(stdout.getvalue())
    assert ["result" in r for r in replies] == [True, False], replies
    assert replies[1]["error"]["message"] == "MCP_AUTHENTICATION_NOT_CONFIGURED"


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


# ---------------------------------------------------------------------------
# The second, cheaper factory: refusing an anonymous caller without the platform.
#
# ``PROTECTED_METHODS`` used to resolve one bundle, so an anonymous ``tools/list`` paid for the
# whole surface before it was refused. Measured on the launch the plugin declares, with the
# identity of the caller missing: the full composition is **18.46 s warm** (11.93 s across the 59
# platform modules plus 6.53 s of construction) and the identity surface alone is **0.956 s** in a
# cold process. The refusal is the commonest request a fresh connector answers, and it was the
# most expensive one.
# ---------------------------------------------------------------------------


class _CountingIdentityConnector:
    """A stand-in for ``mcp_server_cli._compose_identity`` that records every call."""

    def __init__(self, authenticator=None, config=None):
        self.calls = 0
        self.bundle = {
            "authenticator": authenticator if authenticator is not None else _RefusingAuthenticator(),
            "config": config if config is not None else MCPServerConfig(),
        }

    def __call__(self):
        self.calls += 1
        return self.bundle


class _RefusingAuthenticator:
    """Resolves nothing: every token is missing, expired or unscoped, as it is for a stranger."""

    def __init__(self, code="MCP_AUTHENTICATION_REQUIRED"):
        self.code = code
        self.resolved = 0

    def resolve(self, token):
        self.resolved += 1
        raise MCPAuthenticationError(self.code)

    def require_scope(self, identity, scope):  # pragma: no cover - resolve already refused
        return None


class _AdmittingAuthenticator(_RefusingAuthenticator):
    """Resolves one identity carrying every scope the surface asks for."""

    def __init__(self, identity):
        super().__init__(code="")
        self.identity = identity

    def resolve(self, token):
        self.resolved += 1
        return self.identity

    def require_scope(self, identity, scope):
        return None


def test_an_anonymous_tools_list_refusal_never_builds_the_gateway():
    """The unit in one line: say no from the identity surface, and leave the platform imported-not."""

    connector = _CountingConnector(bundle={
        "gateway": _gateway(),
        "config": MCPServerConfig(),
        "authenticator": None,
        "project_access": None,
    })
    identity = _CountingIdentityConnector()
    server = MCPServer(connector=connector, identity_connector=identity)
    server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    first = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    second = server.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {}})

    assert connector.calls == 0, "the refusal composed the capability surface"
    assert server.gateway is None
    assert identity.calls == 1, "the identity bundle was rebuilt for the second request"
    assert identity.bundle["authenticator"].resolved == 2
    assert first["error"]["message"] == "MCP_AUTHENTICATION_REQUIRED"
    assert second["error"]["message"] == "MCP_AUTHENTICATION_REQUIRED"
    assert first["error"]["code"] == INVALID_REQUEST


def test_the_stdio_loop_takes_both_factories_and_refuses_without_the_gateway():
    connector = _CountingConnector(bundle={
        "gateway": _gateway(),
        "config": MCPServerConfig(),
        "authenticator": None,
        "project_access": None,
    })
    identity = _CountingIdentityConnector()
    stdin = io.BytesIO(
        _request(id=1, method="initialize", params={})
        + _request(id=2, method="tools/list", params={})
        + _request(method="shutdown")
    )
    stdout = io.BytesIO()

    run_mcp_server(connector, identity_connector=identity, stdin=stdin, stdout=stdout)

    replies = _messages(stdout.getvalue())
    assert [reply["id"] for reply in replies] == [1, 2], replies
    assert replies[1]["error"]["message"] == "MCP_AUTHENTICATION_REQUIRED"
    assert connector.calls == 0, "the loop composed the platform to answer a refusal"
    assert identity.calls == 1


def test_an_authenticated_discovery_composes_the_gateway_exactly_once():
    """The other half: a caller that passes the identity check does pay for the surface, once."""

    identity = MCPAuthenticatedIdentity(
        user_id="u-1",
        tenant_id="t-1",
        roles=frozenset({"Pro User"}),
        account_type="pro",
        scope_key="mcp-u-1",
    )
    authenticator = _AdmittingAuthenticator(identity)
    connector = _CountingConnector(bundle={
        "gateway": _gateway(),
        "config": MCPServerConfig(project_id="pinned-by-bundle"),
        "authenticator": authenticator,
        "project_access": None,
    })
    server = MCPServer(
        connector=connector, identity_connector=_CountingIdentityConnector(authenticator=authenticator)
    )
    server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    listed = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    again = server.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}})

    assert connector.calls == 1, connector.calls
    # The registry here is empty, so the gateway contributes nothing — and a hosted catalog is never
    # empty bytes again: the selector the transport publishes itself is the one entry a host can act on.
    assert [tool["name"] for tool in listed["result"]["tools"]] == ["cubi_project_select"]
    assert listed["result"] == again["result"], (listed, again)
    assert server.gateway is connector.bundle["gateway"]
    assert server.config.project_id == "pinned-by-bundle"


def test_a_deployment_without_the_identity_factory_still_composes_the_full_bundle():
    """The fallback keeps every existing declaration working, including ``auth/status``."""

    connector = _CountingConnector()
    server = MCPServer(connector=connector)
    server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    status = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "auth/status", "params": {}})

    assert connector.calls == 1, connector.calls
    assert status["result"] == {"authenticated": False}, status
    assert server.gateway is connector.bundle["gateway"]


def test_the_cli_hands_both_factories_and_shares_one_identity_bundle():
    """``main()`` wires the two factories over one connection, one store, one CSRF secret.

    Run in a subprocess against a real SQLite file: the point is object identity between the
    bundles, which no in-process double can show, plus the census contract that the gateway
    bundle still returns exactly the five keys ``MCPServer`` reads.
    """

    code = (
        "import json, os, pathlib, tempfile\n"
        "os.environ['CUBI_MCP_DB'] = str(pathlib.Path(tempfile.mkdtemp()) / 'shared.db')\n"
        "import construction_pm.mcp_server_cli as cli\n"
        "ident = cli._compose_identity()\n"
        "full = cli._compose(ident)\n"
        "print(json.dumps({\n"
        "    'identity_keys': sorted(ident),\n"
        "    'bundle_keys': sorted(full),\n"
        "    'same_authenticator': full['authenticator'] is ident['authenticator'],\n"
        "    'same_config': full['config'] is ident['config'],\n"
        "    'store_opened_by_identity': os.path.exists(ident['database_path']),\n"
        "    'gateway_in_identity': 'gateway' in ident,\n"
        "}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        cwd=str(REPO_SRC.parent),
        env=dict(os.environ, PYTHONPATH=str(REPO_SRC)),
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stderr[-800:]
    facts = json.loads(result.stdout.strip())

    assert facts["identity_keys"] == ["authenticator", "config", "connection", "database_path"], facts
    assert facts["gateway_in_identity"] is False, "the cheap bundle carries the platform again"
    assert facts["bundle_keys"] == [
        "authenticator",
        "config",
        "gateway",
        "project_access",
        "project_reader",
        "project_selection",
    ], facts
    assert facts["same_authenticator"] is True, "the gateway rebuilt identity beside the refused one"
    assert facts["same_config"] is True
    assert facts["store_opened_by_identity"] is True, "the identity bundle never opened the engineer's file"


def test_the_main_wiring_passes_both_factories_to_the_loop():
    """``main()`` is the deployment: the loop must be handed the connector *and* the identity half."""

    seen = {}

    def fake_loop(connector_or_gateway, config=None, **kwargs):
        seen["connector"] = connector_or_gateway
        seen["identity"] = kwargs.get("identity_connector")

    real = mcp_server_cli.run_mcp_server
    mcp_server_cli.run_mcp_server = fake_loop
    try:
        mcp_server_cli.main()
    finally:
        mcp_server_cli.run_mcp_server = real

    assert callable(seen["connector"]) and callable(seen["identity"]), seen
    assert seen["identity"].__name__ == "identity_surface", seen["identity"].__name__
    assert set(seen["identity"]()) == {"connection", "database_path", "authenticator", "config"}
    assert seen["identity"]() is seen["identity"](), "the held bundle is rebuilt per request"


# -- the wire the host can actually parse ---------------------------------
#
# Every leg above is about *when* the platform is composed. These are about what the loop puts on
# stdout, and they exist because the answer used to be wrong in a way no leg measured: the loop
# framed its replies with ``Content-Length`` headers, Qoder's stdio client reads newline-delimited
# JSON, and so a connector that answered ``initialize`` in 0.43 s was still dropped at
# "did not finish connecting within 30000ms". A/B on one host in one minute, same paths: a
# zero-work server that answers in headers goes ``failed``, the same file answering line-delimited
# goes ``ready`` with its tools listed. The clock was never the problem, so CI needed a wire test.


def test_the_stdio_loop_answers_one_message_per_line():
    connector = _CountingConnector()
    stdin = io.BytesIO(
        _request(id=1, method="initialize", params={}) + _request(id=2, method="ping")
    )
    stdout = io.BytesIO()

    run_mcp_server(connector, stdin=stdin, stdout=stdout)

    blob = stdout.getvalue()
    assert b"Content-Length" not in blob, blob[:160]
    lines = blob.decode("utf-8").splitlines()
    assert len(lines) == 2, blob[:160]
    assert all(line.startswith("{") for line in lines), lines
    assert [json.loads(line)["id"] for line in lines] == [1, 2], lines


def test_the_header_framing_is_still_available_behind_its_switch():
    """A caller written against the old shape opts back in; nothing else about the loop changes."""

    stdin = io.BytesIO(_request(id=7, method="initialize", params={}))
    stdout = io.BytesIO()

    run_mcp_server(
        _CountingConnector(),
        MCPServerConfig(stdio_framing="content-length"),
        stdin=stdin,
        stdout=stdout,
    )

    blob = stdout.getvalue()
    assert blob.startswith(b"Content-Length: "), blob[:80]
    assert _header_frames(blob)[0]["result"]["serverInfo"]["name"] == "cubi-gateway"


def test_a_client_that_frames_its_requests_is_still_understood():
    """Input stays lenient in both directions, so only the reply shape is a deployment choice."""

    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).encode()
    stdin = io.BytesIO(b"Content-Length: %d\r\n\r\n%s" % (len(body), body))
    stdout = io.BytesIO()

    run_mcp_server(_CountingConnector(), stdin=stdin, stdout=stdout)

    assert _messages(stdout.getvalue())[0]["id"] == 1


def test_an_unknown_stdio_framing_is_refused_at_construction():
    """A typo would put the connector back behind a 30-second wall, so it is not defaulted away."""

    with pytest.raises(ValueError, match="MCP_STDIO_FRAMING_UNSUPPORTED"):
        MCPServerConfig(stdio_framing="lsp")


def test_the_cli_hands_the_environment_framing_to_the_config():
    code = (
        "import json, os, pathlib, tempfile\n"
        "os.environ['CUBI_MCP_DB'] = str(pathlib.Path(tempfile.mkdtemp()) / 'framing.db')\n"
        "os.environ['CUBI_MCP_STDIO_FRAMING'] = 'CONTENT-LENGTH'\n"
        "import construction_pm.mcp_server_cli as cli\n"
        "switched = cli._compose_identity()['config'].stdio_framing\n"
        "del os.environ['CUBI_MCP_STDIO_FRAMING']\n"
        "defaulted = cli._compose_identity()['config'].stdio_framing\n"
        "print(json.dumps({'switched': switched, 'defaulted': defaulted}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        cwd=str(REPO_SRC.parent),
        env=dict(os.environ, PYTHONPATH=str(REPO_SRC)),
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stderr[-800:]

    assert json.loads(result.stdout.strip()) == {"switched": "content-length", "defaulted": "ndjson"}


def test_main_hands_the_framing_to_the_loop_before_anything_is_composed(monkeypatch):
    """The framing is a property of the first byte, so ``main`` cannot wait for the bundle for it.

    ``_compose_identity`` is what builds a config from the environment, and it is deliberately lazy. That
    meant the handshake was answered from ``MCPServer.run_mcp_server``'s default config, so a deployment
    that asked for ``content-length`` got one message in each shape: ``initialize`` newline-delimited and
    everything after it framed. Measured on the wire, that is what the loop did -- ``{"jsonrpc"...}\n``
    followed by ``Content-Length: 96\r\n\r\n{...}``. A legacy reader skips the stray line, so nothing
    broke, but the switch did not mean what it said.
    """

    seen: dict[str, object] = {}

    def loop(connector_or_gateway, config=None, **kwargs):
        seen["config"] = config
        seen["kwargs"] = kwargs

    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", loop)
    monkeypatch.setenv("CUBI_MCP_STDIO_FRAMING", "CONTENT-LENGTH")

    mcp_server_cli.main()

    handed = seen.get("config")
    assert handed is not None, "main() still lets the loop default the framing"
    assert handed.stdio_framing == "content-length"
    assert set(seen["kwargs"]) == {"identity_connector"}, seen["kwargs"]
    assert handed.project_id is None and handed.credential is None, "no scope rides along with framing"


def test_the_handshake_framing_defaults_to_newline_delimited(monkeypatch):
    seen: dict[str, object] = {}

    monkeypatch.setattr(
        mcp_server_cli, "run_mcp_server", lambda g, config=None, **kw: seen.__setitem__("config", config)
    )
    monkeypatch.delenv("CUBI_MCP_STDIO_FRAMING", raising=False)

    mcp_server_cli.main()

    assert seen["config"].stdio_framing == "ndjson"


def test_an_unknown_framing_refuses_the_spawn_before_the_handshake(monkeypatch):
    """Fail at spawn, not behind a 30-second wall: a typo is now loud rather than silent and slow."""

    calls: list[object] = []

    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", lambda *a, **k: calls.append(a))
    monkeypatch.setenv("CUBI_MCP_STDIO_FRAMING", "lsp")

    with pytest.raises(ValueError, match="MCP_STDIO_FRAMING_UNSUPPORTED"):
        mcp_server_cli.main()

    assert calls == [], "the loop was entered despite an unusable framing"


# ---------------------------------------------------------------------------
# The catalog describes capabilities; it does not open a workbook or a database.
#
# The entry-point leg above proves the handshake imports nothing heavy. It said nothing about the first
# request that *needs* a surface, and that request was still walking the whole platform: measured in fresh
# processes against a throwaway SQLite file, ``_compose_identity()`` plus ``_compose()`` cost **12.3-17.0 s
# warm** for 63 capabilities. Two libraries were most of it, and neither is a catalog concern -- ``openpyxl``
# (3.01 s standalone) arrived through ``resources/__init__.py:22`` -> ``resources/xlsx_io.py`` and through
# ``importing/__init__.py:9`` -> ``importing/excel_fidelity.py``, and ``psycopg`` (2.13 s) arrived through
# ``http/production_composition.py:186`` -> ``summarize_postgres.py`` on a deployment whose store is SQLite.
# All four module-scope imports are local now, taken by the functions that actually open a workbook or ask
# whether a driver exists. Same legs, same tree, after: **4.61-5.14 s total**, ``compose`` 3.98-4.61 s, and
# the heaviest remaining family is ``construction_pm.preview`` at 1.35 s.
# ---------------------------------------------------------------------------


def test_the_composed_catalog_leaves_the_spreadsheet_and_the_driver_unimported():
    """The durable form of the boot cost: which libraries the listing needed, not how long it took."""

    code = (
        "import json, os, sys, tempfile, pathlib\n"
        "os.environ['CUBI_MCP_DB'] = str(pathlib.Path(tempfile.mkdtemp()) / 'catalog-graph.db')\n"
        "for gone in ('CUBI_MCP_PROJECT', 'CUBI_MCP_REVISION', 'CUBI_MCP_CREDENTIAL',\n"
        "             'CUBI_MCP_STDIO_FRAMING', 'CUBI_PUBLIC_ORIGIN'):\n"
        "    os.environ.pop(gone, None)\n"
        "import construction_pm.mcp_server_cli as cli\n"
        "bundle = cli._compose(cli._compose_identity())\n"
        "print(json.dumps({\n"
        "    'caps': len(bundle['gateway'].registry.snapshot()),\n"
        "    'issue': sorted(c.capability_id for c in bundle['gateway'].registry.snapshot()\n"
        "                    if c.capability_id.startswith('issue.')),\n"
        "    'heavy': sorted(m.split('.')[0] for m in sys.modules\n"
        "                    if m.split('.')[0] in {'openpyxl', 'et_xmlfile', 'psycopg', 'psycopg2'}),\n"
        "    'helpers': (hasattr(cli, '_compose'), hasattr(cli, '_compose_identity'))}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        cwd=str(REPO_SRC.parent),
        env=dict(os.environ, PYTHONPATH=str(REPO_SRC)),
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stderr[-800:]
    facts = json.loads(result.stdout.strip())

    assert facts["helpers"] == [True, True]
    # 63 -> 70 on 2026-12-26: the connector gained the seven ``issue.*`` ids over the deployment's own
    # issue register. The guard's point is that the catalog never shrinks while the boot stays cheap, so
    # a rise is recorded here with its cause rather than absorbed silently.
    assert facts["caps"] == 70, "the catalog lost a capability on the way to being cheap"
    assert facts["issue"] == [
        "issue.comment",
        "issue.create",
        "issue.delete",
        "issue.history",
        "issue.list",
        "issue.read",
        "issue.update",
    ], f"the issue family reached the connector as {facts['issue']}"
    assert facts["heavy"] == [], f"composition imported {facts['heavy']} to describe a listing"


def test_naming_the_summary_store_does_not_import_the_driver():
    """A fresh ``import construction_pm.summarize_postgres`` binds no driver, and the check still answers.

    The module used to import psycopg at module scope for one question, asked only in its constructor. The
    question is now answered by ``_driver_available()``, which imports inside the function, so the refusal
    test reads the driver from a live import instead of from a name the module no longer binds -- and the
    2.13 s stays off the path the connector walks.
    """

    code = (
        "import json, sys\n"
        "import construction_pm.summarize_postgres as m\n"
        "print(json.dumps({'loaded': 'psycopg' in sys.modules, 'resolves': m._driver_available()}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        cwd=str(REPO_SRC.parent),
        env=dict(os.environ, PYTHONPATH=str(REPO_SRC)),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stderr[-600:]
    facts = json.loads(result.stdout.strip())

    assert facts["loaded"] is False, "psycopg is back at module scope in summarize_postgres"
    assert facts["resolves"] is True, "the driver is installed, so the lazy check must find it"


def test_the_excel_import_still_names_the_library_when_it_is_absent(monkeypatch):
    """The lazy import moved, the refusal did not: a missing openpyxl is still an install hint.

    The module used to raise at import with that message. Callers now get it when a workbook is opened,
    which is the moment the hint is actionable -- and it is still an ``ImportError`` carrying the same words.
    """

    from construction_pm.importing import excel_fidelity

    monkeypatch.setitem(sys.modules, "openpyxl", None)

    with pytest.raises(ImportError, match="openpyxl is required for Excel import") as raised:
        excel_fidelity._load_workbook("whatever.xlsx")

    assert raised.value.__cause__ is not None, "the original import error was swallowed"


def test_the_form_builder_helper_reads_the_driver_row_factory(monkeypatch):
    """``_dict_row`` replaces the module-scope import, with the same two answers.

    With the driver present it is the factory the cursor needs; with it absent the helper is ``None``,
    exactly what the old ``except ModuleNotFoundError`` left behind, so the SQLite path is unchanged.
    """

    from construction_pm import form_builder_repository as repo

    real = repo._dict_row()
    assert callable(real), "a deployment with psycopg must still get its row factory"

    cache = repo._DICT_ROW
    monkeypatch.setitem(sys.modules, "psycopg.rows", None)
    monkeypatch.setattr(repo, "_DICT_ROW", "unset")
    try:
        assert repo._dict_row() is None
    finally:
        repo._DICT_ROW = cache
