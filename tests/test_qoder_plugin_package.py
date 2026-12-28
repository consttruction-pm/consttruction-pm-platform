"""The plugin package Qoder installs, checked as a package.

The connector suites prove what the Gateway serves once a session is authenticated.
Nothing proved the artefact a user actually imports: the manifest parses, the skills
carry frontmatter the host can activate on, the command declares its argument, the MCP
declaration launches a module that exists, and no credential travelled with any of it.
Those files are read by Qoder, not by Python, so a broken one ships silently and only
surfaces as "the plugin loaded but nothing was there".
"""

from __future__ import annotations

import importlib
import itertools
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIRS = ("skills", "commands", "rules")
PACKAGE_GLOBS = (".qoder-plugin/plugin.json", ".mcp.json", *[f"{d}/**/*" for d in PLUGIN_DIRS])

# Qoder's documented plugin package ceiling. The components the host loads are what this
# measures; shipping the repository tree would carry source the plugin never reads.
PACKAGE_LIMIT_BYTES = 20 * 1024 * 1024

from construction_pm.oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    CLIENT_SECRET_PREFIX,
    CODE_PREFIX,
    REFRESH_TOKEN_PREFIX,
)

# Every CUBI credential is recognisable by its prefix alone - that is what makes
# ``_bearer`` in the transport refuse a session cookie as a bearer - so the package check reads
# the prefixes from the module that issues them. They used to be written out by hand as
# ``cp_``/``car_``, which are not CUBI shapes at all (``cp_session`` is a cookie *name*), so this
# suite had been grepping for strings no credential has while the real ones would have shipped
# unnoticed.
_SECRET_SHAPES = (
    *(
        re.compile(rf"\b{re.escape(prefix)}[A-Za-z0-9_-]{{8,}}")
        for prefix in (CODE_PREFIX, ACCESS_TOKEN_PREFIX, REFRESH_TOKEN_PREFIX, CLIENT_SECRET_PREFIX)
    ),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{8,}"),
    re.compile(r"\b(pat|ghp|gho|xox[bap])_[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(password|client_secret|api_key|access_token)\s*[:=]\s*\S{6,}"),
)


def _manifest() -> dict:
    return json.loads((ROOT / ".qoder-plugin" / "plugin.json").read_text(encoding="utf-8"))


def _mcp_declaration() -> dict:
    return json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))


def _frontmatter(text: str) -> dict[str, str]:
    """Parse the leading ``---`` block; Qoder reads these fields, not the prose."""

    if not text.startswith("---"):
        return {}
    lines = text.splitlines()
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return {}


_REQUEST_IDS = itertools.count(1)


def _exchange(child, method: str, params: dict) -> dict:
    """One JSON-RPC round trip over the child's pipes, in either MCP framing.

    The connector answers newline-delimited now (item 13 of ``QODER-CONNECTION.md``), but
    it accepts either framing on input and can be switched back to ``Content-Length``
    output, so this helper stays framing-agnostic instead of pinning one shape.
    """

    child.stdin.write(
        json.dumps(
            {"jsonrpc": "2.0", "id": next(_REQUEST_IDS), "method": method, "params": params}
        ).encode()
        + b"\n"
    )
    child.stdin.flush()
    while True:
        line = child.stdout.readline()
        if not line:
            tail = (child.stderr.read() or b"").decode("utf-8", "replace")[-400:]
            raise AssertionError(f"connector closed stdout during {method}: {tail}")
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(b"{"):
            return json.loads(stripped.decode("utf-8"))
        key, sep, value = stripped.partition(b":")
        if sep and key.strip().lower() == b"content-length":
            while child.stdout.readline().strip():
                pass
            wanted = int(value.strip())
            body = b""
            while len(body) < wanted:
                chunk = child.stdout.read(wanted - len(body))
                assert chunk, f"connector closed stdout mid-frame during {method}"
                body += chunk
            return json.loads(body.decode("utf-8"))


def _package_files() -> list[Path]:
    found: set[Path] = set()
    for pattern in PACKAGE_GLOBS:
        found.update(p for p in ROOT.glob(pattern) if p.is_file())
    return sorted(found)


class TestTheManifestDescribesAPlugin:
    def test_parses_and_carries_the_identity_qoder_installs(self) -> None:
        manifest = _manifest()
        for field in ("name", "displayName", "version", "description", "author", "repository"):
            assert field in manifest, f"manifest is missing {field}"
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", manifest["name"]), manifest["name"]
        assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]), manifest["version"]
        assert manifest["description"].strip()
        assert manifest["author"]["name"].strip()

    def test_declares_only_components_that_exist(self) -> None:
        manifest = _manifest()
        for field in ("skills", "commands", "agents", "hooks"):
            for entry in manifest.get(field, []) or []:
                path = entry if isinstance(entry, str) else entry.get("path", "")
                assert (ROOT / path).exists(), f"manifest declares {field} -> {path}, absent"

    def test_the_convention_directories_it_relies_on_are_present(self) -> None:
        assert (ROOT / "skills").is_dir()
        assert (ROOT / ".mcp.json").is_file()
        assert any((ROOT / "skills").glob("*/SKILL.md")), "no skill to activate"


class TestEverySkillIsActivatable:
    @pytest.mark.parametrize(
        "skill", sorted((ROOT / "skills").glob("*/SKILL.md")), ids=lambda p: p.parent.name
    )
    def test_frontmatter_names_the_directory_and_says_when_to_use_it(self, skill: Path) -> None:
        fields = _frontmatter(skill.read_text(encoding="utf-8"))
        assert fields.get("name") == skill.parent.name, f"{skill}: name must match the directory"
        description = fields.get("description", "")
        assert len(description) >= 60, f"{skill}: description too thin to route on"
        assert "Use when" in description, f"{skill}: no activation trigger"
        assert skill.read_text(encoding="utf-8").split("---", 2)[-1].strip()

    @pytest.mark.parametrize(
        "skill", sorted((ROOT / "skills").glob("*/SKILL.md")), ids=lambda p: p.parent.name
    )
    def test_links_point_at_files_the_package_ships(self, skill: Path) -> None:
        text = skill.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(\$\{QODER_PLUGIN_ROOT\}/([^)#]+)", text):
            assert (ROOT / target).is_file(), f"{skill.parent.name}: dead link to {target}"


class TestEveryCommandIsLoadable:
    @pytest.mark.parametrize(
        "command", sorted((ROOT / "commands").glob("*.md")), ids=lambda p: p.stem
    )
    def test_declares_a_description_and_its_argument(self, command: Path) -> None:
        text = command.read_text(encoding="utf-8")
        fields = _frontmatter(text)
        assert fields.get("description", "").strip(), f"{command.name}: no description"
        assert fields.get("argument-hint", "").strip(), f"{command.name}: no argument-hint"
        assert "$ARGUMENTS" in text, f"{command.name}: ignores what the user typed"

    def test_the_command_names_tools_the_composition_registers(self) -> None:
        from construction_pm.qoder_capability_registration import (
            CANONICAL_CAPABILITY_PERMISSIONS,
        )

        text = (ROOT / "commands" / "cubi-project-status.md").read_text(encoding="utf-8")
        cited = set(re.findall(r"`([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+)`", text))
        assert cited, "the command cites no tool, so it cannot be checked against the surface"
        unreachable = sorted(cited - set(CANONICAL_CAPABILITY_PERMISSIONS))
        assert not unreachable, f"command promises unreachable tools: {unreachable}"

    def test_the_command_promises_no_internal_only_cloud_agents_tool(self) -> None:
        from construction_pm.qoder_agent_bridge import QODER_AGENT_TOOL_NAMES

        text = (ROOT / "commands" / "cubi-project-status.md").read_text(encoding="utf-8")
        leaked = sorted(name for name in QODER_AGENT_TOOL_NAMES if f"`{name}`" in text)
        assert not leaked, f"public command advertises an internal-only tool: {leaked}"


class TestTheDeclaredLaunchSpeaksStdio:
    """Spawn the argv ``.mcp.json`` declares, the way the host would.

    The unit checks above prove the declaration parses; only a real child process proves
    Qoder can start the connector and get a framed answer back. It runs from a directory
    outside this checkout with no ``PYTHONPATH`` and no CUBI variables, because after
    installation the plugin's cwd is the plugin cache, not the repository.
    """

    def test_the_shipped_argv_completes_the_handshake_and_refuses_an_anonymous_call(
        self, tmp_path
    ) -> None:
        server = next(iter(_mcp_declaration()["mcpServers"].values()))
        argv = [server["command"], *server["args"]]
        if shutil.which(argv[0]) is None:
            pytest.skip(f"{argv[0]} is not on this host's PATH")

        child = subprocess.Popen(
            argv,
            cwd=str(tmp_path),
            env={
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "PATH": os.environ.get("PATH", ""),
                "PYTHONIOENCODING": "utf-8",
            },
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            initialized = _exchange(child, "initialize", {
                "protocolVersion": "2024-11-05", "clientInfo": {"name": "package-test"}})
            assert initialized.get("result", {}).get("serverInfo", {}).get("name") == "cubi-gateway"
            anonymous = _exchange(child, "tools/list", {})
            message = str(anonymous.get("error", {}))
            assert "MCP_AUTHENTICATION_REQUIRED" in message, message
            assert "result" not in anonymous, "an unauthenticated session discovered tools"
        finally:
            child.stdin.close()
            try:
                assert child.wait(timeout=15) == 0
            except subprocess.TimeoutExpired:  # pragma: no cover - the child is pipe-driven
                child.kill()
            note = (child.stderr.read() or b"").decode("utf-8", "replace")
        # The shipped launch never composed the platform, and the note it used to write is
        # the proof. Before the identity surface, an anonymous ``tools/list`` built the
        # whole 501-module gateway to answer a refusal, so this line appeared on every
        # launch; now the refusal is answered from the identity bundle and a caller that
        # never proved itself never pays for the registry. The positive half - that a
        # caller which does compose the gateway still says so on stderr - is pinned by
        # ``TestTheConnectorBootsOnAnEmptyEnvironment``.
        assert "capabilities registered" not in note, note
        assert note.strip() == "", f"the anonymous launch wrote to stderr: {note!r}"


class TestTheMCPDeclarationLaunchesSomething:
    def test_is_a_qoder_compatible_stdio_registration(self) -> None:
        declaration = _mcp_declaration()
        assert set(declaration) == {"mcpServers"}, "top level must be mcpServers"
        servers = declaration["mcpServers"]
        assert servers, "no server declared"
        for name, server in servers.items():
            assert isinstance(server.get("command"), str), f"{name}: no command"
            assert isinstance(server.get("args"), list), f"{name}: no args"
            assert "url" not in server, f"{name}: a url is not this connector's transport"

    def test_the_module_it_names_imports(self) -> None:
        server = next(iter(_mcp_declaration()["mcpServers"].values()))
        argv = [server["command"], *server["args"]]
        assert "-m" in argv, argv
        module = argv[argv.index("-m") + 1]
        assert importlib.util.find_spec(module) is not None, f"{module} is not importable"

    def test_env_carries_no_credential_and_no_machine_specific_path(self) -> None:
        for name, server in _mcp_declaration()["mcpServers"].items():
            env = server.get("env") or {}
            assert isinstance(env, dict), f"{name}: env must be a mapping"
            for key, value in env.items():
                assert not str(value).strip(), f"{name}.{key}: a value cannot ship in the package"
            assert str(server.get("cwd", ".")) in {".", ""}, f"{name}: cwd must stay the plugin root"


class TestNoSecretTravelsWithThePackage:
    @pytest.mark.parametrize("path", _package_files(), ids=lambda p: str(p.relative_to(ROOT)))
    def test_shipped_file_holds_no_credential_shape(self, path: Path) -> None:
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in _SECRET_SHAPES:
            match = pattern.search(text)
            assert match is None, f"{path.relative_to(ROOT)}: looks like a secret: {match}"

    def test_the_package_stays_under_the_publishing_limit(self) -> None:
        total = sum(path.stat().st_size for path in _package_files())
        assert total < PACKAGE_LIMIT_BYTES, f"{total} bytes of plugin components"


class TestTheConnectorBootsOnAnEmptyEnvironment:
    """The declared env is empty, so booting must not need a database to be named."""

    def test_a_blank_store_setting_still_composes_the_surface(
        self, monkeypatch, capsys
    ) -> None:
        from construction_pm import mcp_server_cli

        captured: dict[str, object] = {}

        def _capture(connector, config=None, *, authenticator=None, project_access=None, **kwargs):
            bundle = connector() if callable(connector) else {"gateway": connector}
            captured["tools"] = tuple(bundle["gateway"].registry.snapshot())
            captured["gateway"] = bundle["gateway"]

        monkeypatch.setenv("CUBI_MCP_DB", "   ")
        monkeypatch.delenv("CUBI_MCP_CREDENTIAL", raising=False)
        monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
        monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
        mcp_server_cli.main()

        assert captured["tools"], "the connector registered nothing when no database was named"
        ids = {contract.capability_id for contract in captured["tools"]}
        from construction_pm.qoder_agent_bridge import QODER_AGENT_TOOL_NAMES

        assert not ids & set(QODER_AGENT_TOOL_NAMES), (
            f"the public registration advertises internal-only tools: "
            f"{sorted(ids & set(QODER_AGENT_TOOL_NAMES))}"
        )
        note = capsys.readouterr().err
        assert "capabilities registered" in note
        assert "CUBI_MCP_DB" in note, "an ephemeral store must be named on stderr"
