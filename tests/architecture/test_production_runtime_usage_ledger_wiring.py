"""The usage ledger must survive from the composition seam to the durable connection.

Mission 83419 WP-A puts accounting in three places at once — the turn service
(``usage_ledger=``), ``build_project_lifecycle_wsgi_app`` (``ai_usage_ledger=``)
and the production runtime (``PostgresUsageLedger(connection)``). A kwarg that
is accepted but never forwarded, or forwarded but never bound to the real
connection, silently degrades the deployment to process-local memory: rows
would vanish on the next boot while every in-process test stayed green. This
file is the wiring pin, in the same AST shape as the rest of the directory —
text grepping a docstring would pass against a comment while the call site
dropped the keyword.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).parents[2]
SRC = REPO / "src" / "construction_pm"
COMPOSITION = SRC / "http" / "production_composition.py"
RUNTIME = SRC / "deployment" / "production_runtime.py"


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _calls(node: ast.AST, name: str):
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            found = func.attr if isinstance(func, ast.Attribute) else (
                func.id if isinstance(func, ast.Name) else ""
            )
            if found == name:
                yield child


def _keywords(call: ast.Call) -> dict[str, str]:
    return {kw.arg: ast.unparse(kw.value) for kw in call.keywords if kw.arg}


def test_the_composition_accepts_the_ledger_as_an_explicit_seam():
    tree = _tree(COMPOSITION)
    function = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "build_project_lifecycle_wsgi_app"
    )
    accepted = [arg.arg for arg in [*function.args.posonlyargs, *function.args.args,
                                    *function.args.kwonlyargs]]
    assert "ai_usage_ledger" in accepted
    # Explicitly keyword-only would be stricter, but the repo convention binds
    # plain args; what must not happen is the parameter being positional-only.
    assert "ai_usage_ledger" not in [arg.arg for arg in function.args.posonlyargs]


def test_the_turn_service_receives_the_caller_ledger_or_an_honest_fallback():
    tree = _tree(COMPOSITION)
    calls = [call for call in _calls(tree, "AIProviderTurnService")
             if "usage_ledger" in _keywords(call)]
    assert len(calls) == 1, "the gateway is built at exactly one composition site"
    bound = _keywords(calls[0])["usage_ledger"]
    # Accounting is never silently off: absent a durable sink the composition
    # substitutes the process-local ledger rather than dropping the keyword.
    assert "ai_usage_ledger" in bound and "InMemoryUsageLedger()" in bound, bound


def test_the_production_runtime_hands_the_turn_service_a_postgres_ledger():
    tree = _tree(RUNTIME)
    calls = [call for call in _calls(tree, "build_project_lifecycle_wsgi_app")
             if "ai_usage_ledger" in _keywords(call)]
    assert len(calls) == 1, "the deployment builds the app exactly once"
    assert _keywords(calls[0])["ai_usage_ledger"] == "PostgresUsageLedger(connection)"
    # The relation comes from migration step 76; the runtime must not DDL at
    # boot outside the registry (that is how the gateway family avoids the
    # half-created table on a failed first request).
    assert not any(
        "CREATE TABLE IF NOT EXISTS ai_usage_ledger" in ast.unparse(node)
        for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)
    )
