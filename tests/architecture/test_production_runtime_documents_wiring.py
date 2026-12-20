"""The Documents window must reach the production lifecycle router.

``deployment/production_runtime.py`` composes its own object graph. The
document metadata store, content repository and handlers already existed, but
the production runtime never passed a ``document_api`` to
``build_project_lifecycle_wsgi_app``, so the deployed Preview answered
``ROUTE_NOT_FOUND`` for every ``/documents`` request. This test pins the seam.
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


def _composition_keywords() -> set[str]:
    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func
        called = name.attr if isinstance(name, ast.Attribute) else getattr(name, "id", "")
        if called == "build_project_lifecycle_wsgi_app":
            return {keyword.arg for keyword in node.keywords if keyword.arg}
    raise AssertionError("production_runtime does not call build_project_lifecycle_wsgi_app")


def test_document_routes_are_wired_in_production() -> None:
    assert "document_api" in _composition_keywords()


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


def test_the_assistant_document_tools_read_the_one_document_api() -> None:
    """The Work Products and Documents tools (#2125 §4 / G-10) compose on the deployment.

    ``build_ai_action_tools`` registers the document family only when handed a
    ``DocumentToolDependencies``, and that bag must hold the very ``DocumentAPI`` the
    ``/documents`` routes receive - one register, not a second document service.
    """

    documents = _tool_builder_keywords().get("documents")
    assert isinstance(documents, ast.Name), "production_runtime passes no documents dependency"
    assert documents.id == "ai_document_dependencies"
    built = _assigned_call("ai_document_dependencies", "DocumentToolDependencies")
    bound = {kw.arg: kw.value for kw in built.keywords if kw.arg}
    assert isinstance(bound.get("document_api"), ast.Name)
    assert bound["document_api"].id == "document_api"
    assert isinstance(bound.get("authorization_policy"), ast.Name)
    assert isinstance(bound.get("project_access"), ast.Name)
    _assigned_call("document_api", "DocumentAPI")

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
        passed = keywords.get("document_api")
        assert isinstance(passed, ast.Name) and passed.id == "document_api", (
            "the lifecycle app and the assistant must share the one DocumentAPI object"
        )
        break
    else:
        raise AssertionError("production_runtime does not call build_project_lifecycle_wsgi_app")
