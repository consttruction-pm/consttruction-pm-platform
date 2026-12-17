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
