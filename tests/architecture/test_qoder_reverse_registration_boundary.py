"""The reverse direction must stay out of every Qoder-facing surface.

Direction B (CUBI Chatroom -> Qoder Cloud Agents) is internal-only by design: a
Qoder connector must never be able to ask CUBI to drive another Qoder agent.
The registration function itself is unit-tested, but the composition is where a
mistake would be invisible, because a deployment normally runs without a
credential and therefore registers nothing at all. These guards pin the
composition, not the helper.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).parents[2]
RUNTIME = ROOT / "src" / "construction_pm" / "deployment" / "production_runtime.py"
CONNECTOR = ROOT / "src" / "construction_pm" / "mcp_server_cli.py"
REVERSE_MODULES = ("qoder_agent_bridge", "qoder_cloud_agents")


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _called(node: ast.AST, name: str) -> bool:
    func = node.func if isinstance(node, ast.Call) else None
    if isinstance(func, ast.Name):
        return func.id == name
    if isinstance(func, ast.Attribute):
        return func.attr == name
    return False


def _calls(tree: ast.Module, name: str) -> list[ast.Call]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and _called(node, name)]


def test_the_credential_is_read_from_the_environment_only() -> None:
    tree = _tree(RUNTIME)
    calls = _calls(tree, "client_from_environment")
    assert len(calls) == 1, "the reverse client must be built exactly once"
    arguments = calls[0].args
    assert len(arguments) == 1, "the factory takes the environment, nothing else"
    assert isinstance(arguments[0], ast.Attribute)
    assert ast.unparse(arguments[0]) == "os.environ"
    assert not calls[0].keywords, "no credential may be passed as a keyword"


def test_the_reverse_tools_are_built_only_when_a_client_exists() -> None:
    tree = _tree(RUNTIME)
    calls = _calls(tree, "build_qoder_agent_tools")
    assert len(calls) == 1
    guarded = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.IfExp) and any(call in ast.walk(node) for call in calls)
    ]
    assert guarded, "building the reverse tools must stay behind a credential check"
    assert "qoder_agent_client is None" in ast.unparse(guarded[0].test)


def test_the_qoder_visible_registration_excludes_the_reverse_tools() -> None:
    tree = _tree(RUNTIME)
    calls = _calls(tree, "register_tools_as_capabilities")
    assert len(calls) == 1
    rendered = ast.unparse(calls[0])
    assert "QODER_AGENT_TOOL_NAMES" in rendered, (
        "the Qoder-facing registration must filter the reverse tools out"
    )
    assert "not in QODER_AGENT_TOOL_NAMES" in rendered


def test_the_reverse_tools_are_registered_through_the_internal_only_path() -> None:
    tree = _tree(RUNTIME)
    calls = _calls(tree, "register_qoder_agent_capabilities")
    assert len(calls) == 1
    keywords = {keyword.arg: ast.unparse(keyword.value) for keyword in calls[0].keywords}
    assert keywords.get("client") == "qoder_agent_client", (
        "the internal-only registration must receive the same client the tools were built from"
    )
    assert "hosts" not in keywords, "the host policy belongs to the registration function"


def test_the_qoder_connector_never_touches_the_reverse_direction() -> None:
    tree = _tree(CONNECTOR)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert not any(name in module for name in REVERSE_MODULES), module
        if isinstance(node, ast.Name):
            assert node.id != "QODER_AGENT_TOOL_NAMES"
    rendered = ast.unparse(tree)
    for name in REVERSE_MODULES:
        assert name not in rendered, f"{name} must not be reachable from the Qoder connector"
