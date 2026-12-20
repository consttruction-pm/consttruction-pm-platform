"""The audit.read assistant tool must read the production runtime's own audit register.

``build_ai_action_tools`` registers the audit id only when handed an
``AuditToolDependencies``, and that bag must hold the very ``CentralAuditAPI`` the
``/api/projects/{id}/audit`` route serves - one register, not a second audit view.
"""

from __future__ import annotations

import ast
from pathlib import Path

RUNTIME = (
    Path(__file__).parents[2]
    / "src"
    / "construction_pm"
    / "deployment"
    / "production_runtime.py"
)


def _assigned_call(name: str, called: str) -> ast.Call:
    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id != name:
            continue
        if not isinstance(node.value, ast.Call):
            continue
        func = node.value.func
        fn = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if fn == called:
            return node.value
    raise AssertionError(f"{name} = {called}(...) not found in production_runtime")


def _tool_builder_keywords() -> dict[str, ast.expr]:
    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "build_ai_action_tools":
            return {keyword.arg: keyword.value for keyword in node.keywords if keyword.arg}
    raise AssertionError("production_runtime does not call build_ai_action_tools")


def test_the_assistant_audit_tool_reads_the_one_central_audit_api() -> None:
    audit = _tool_builder_keywords().get("audit")
    assert isinstance(audit, ast.Name), "production_runtime passes no audit dependency"
    assert audit.id == "ai_audit_dependencies"
    built = _assigned_call("ai_audit_dependencies", "AuditToolDependencies")
    bound = {kw.arg: kw.value for kw in built.keywords if kw.arg}
    assert isinstance(bound.get("central_audit_api"), ast.Name)
    assert bound["central_audit_api"].id == "central_audit_api"
    assert isinstance(bound.get("authorization_policy"), ast.Name)
    assert isinstance(bound.get("project_access"), ast.Name)
    _assigned_call("central_audit_api", "CentralAuditAPI")

    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        called = (
            node.func.attr if isinstance(node.func, ast.Attribute)
            else getattr(node.func, "id", "")
        )
        if called != "build_project_lifecycle_wsgi_app":
            continue
        keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg}
        passed = keywords.get("central_audit_api")
        assert isinstance(passed, ast.Name) and passed.id == "central_audit_api", (
            "the /audit route and the assistant must share the one CentralAuditAPI object"
        )
        break
    else:
        raise AssertionError("production_runtime does not call build_project_lifecycle_wsgi_app")
