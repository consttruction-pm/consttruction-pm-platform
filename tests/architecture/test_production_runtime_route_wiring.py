"""Routes a window calls must be composed into the production runtime.

The deployment composes its own narrower object graph in
``deployment/production_runtime.py`` instead of reusing the preview runtime.
When a persisted product surface is built in the preview but its API is not
passed to ``build_project_lifecycle_wsgi_app``, the deployed Preview answers
``ROUTE_NOT_FOUND`` even though the handler and repositories exist. These tests
pin the keyword seam so a new surface cannot ship half-wired again.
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


def test_formula_column_routes_are_wired_in_production() -> None:
    keywords = _composition_keywords()
    # The saved formula-column list and the shared validation authority back
    # the Formula editor; without both kwargs the routes are ROUTE_NOT_FOUND.
    assert "p6_formula_column_api" in keywords
    assert "p6_formula_authority_api" in keywords
