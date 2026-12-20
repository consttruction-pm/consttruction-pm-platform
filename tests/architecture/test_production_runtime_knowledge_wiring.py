"""The corpus ids must read the deployment's one knowledge base.

``build_ai_action_tools`` registers ``knowledge.search``, ``knowledge.read`` and
``knowledge.ask`` only when handed a ``KnowledgeToolDependencies``, and that bag has to
carry the same ``KnowledgeAPI`` the ``/api/knowledge*`` middleware serves. Two corpus
objects would mean two retrieval paths that can disagree: a card a reviewer publishes
over HTTP would not be the card the assistant cites. The deployment also runs Postgres,
so the store here is ``PostgresKnowledgeStore`` over the request connection, and its
schema comes from the migration registry rather than the store's own DDL - a constructor
that issues ``PRAGMA`` or ``executescript`` on the request proxy is the CB-15 failure
shape this file exists to keep out.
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
KNOWLEDGE_IDS = ("knowledge.ask", "knowledge.read", "knowledge.search")


def _calls_to(name: str) -> list[ast.Call]:
    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    found: list[ast.Call] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id != name:
            continue
        if isinstance(node.value, ast.Call):
            found.append(node.value)
    return found


def _line_of(node: ast.AST) -> int:
    return getattr(node, "lineno", 0)


def test_the_assistant_corpus_tools_are_given_one_composition() -> None:
    built = _calls_to("knowledge_services")
    assert len(built) == 1, [
        "production_runtime must compose the corpus exactly once, found "
        f"{len(built)} assignments to knowledge_services"
    ]
    compose = built[0]
    func = compose.func
    assert getattr(func, "id", getattr(func, "attr", "")) == "compose_knowledge_services"
    bound = {kw.arg: kw.value for kw in compose.keywords if kw.arg}
    assert isinstance(bound.get("store"), ast.Call)
    store_called = bound["store"].func
    assert getattr(store_called, "id", getattr(store_called, "attr", "")) == (
        "PostgresKnowledgeStore"
    ), "the deployment corpus is Postgres; a SQLite store here would read a parallel file"
    # ``migrate=False`` is what keeps the borrowed request handle untouched: the corpus
    # schema arrives from the migration registry, not from a DDL burst on the proxy.
    assert [kw.arg for kw in bound["store"].keywords] == ["migrate"]
    assert isinstance(bound["store"].keywords[0].value, ast.Constant)
    assert bound["store"].keywords[0].value.value is False
    assert "policy" in bound and "lifecycle_api" in bound

    deps = _calls_to("ai_knowledge_dependencies")
    assert len(deps) == 1
    assert isinstance(deps[0].func, ast.Name)
    assert deps[0].func.id == "KnowledgeToolDependencies"
    tool_bound = {kw.arg: kw.value for kw in deps[0].keywords if kw.arg}
    api = tool_bound.get("knowledge_api")
    assert isinstance(api, ast.Attribute) and isinstance(api.value, ast.Name)
    assert api.value.id == "knowledge_services" and api.attr == "api", (
        "the assistant must read the composed services object, not a second API"
    )
    assert isinstance(tool_bound.get("authorization_policy"), ast.Name)
    assert isinstance(tool_bound.get("project_access"), ast.Name)


def test_the_composed_corpus_feeds_both_the_tools_and_the_http_surface() -> None:
    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    keywords: dict[str, ast.expr] = {}
    mount: dict[str, ast.expr] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        called = getattr(node.func, "id", getattr(node.func, "attr", ""))
        if called == "build_ai_action_tools":
            keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg}
        elif called == "build_knowledge_runtime":
            mount = {kw.arg: kw.value for kw in node.keywords if kw.arg}
    passed = keywords.get("knowledge")
    assert isinstance(passed, ast.Name) and passed.id == "ai_knowledge_dependencies", (
        "production_runtime builds the corpus ids without the composed dependency"
    )
    assert mount, "production_runtime never mounts the /api/knowledge* surface"
    services = mount.get("services")
    assert isinstance(services, ast.Name) and services.id == "knowledge_services", (
        "the HTTP corpus and the assistant corpus must be the same object"
    )
    # One composition, and the routes are not moved behind the assistant gate: the corpus
    # object exists before the tools that read it are built.
    assert "database" not in mount and "store" not in mount, (
        "passing services plus a store would compose a second KnowledgeAPI"
    )
    assert _line_of(_calls_to("knowledge_services")[0]) < _line_of(
        next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and getattr(node.func, "id", "") == "build_ai_action_tools"
        )
    )


def test_the_corpus_ids_are_registered_as_reads_on_the_knowledge_grant() -> None:
    import sqlite3

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_knowledge_tools import (
        KNOWLEDGE_TOOL_NAMES,
        KnowledgeToolDependencies,
        build_knowledge_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.knowledge.runtime import compose_knowledge_services
    from construction_pm.knowledge.sqlite_store import SqliteKnowledgeStore
    from construction_pm.qoder_capability_registration import (
        CANONICAL_CAPABILITY_PERMISSIONS,
    )

    assert tuple(sorted(KNOWLEDGE_TOOL_NAMES)) == KNOWLEDGE_IDS
    for name in KNOWLEDGE_IDS:
        assert CANONICAL_CAPABILITY_PERMISSIONS[name] == "knowledge.read"

    connection = sqlite3.connect(":memory:")
    try:
        services = compose_knowledge_services(
            policy=default_project_policy(), store=SqliteKnowledgeStore(connection)
        )
        tools = build_knowledge_tools(
            dependencies=KnowledgeToolDependencies(
                knowledge_api=services.api,
                authorization_policy=default_project_policy(),
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
            transaction_manager=SQLiteTransactionManager(connection),
        )
    finally:
        connection.close()
    assert {tool.tool_name for tool in tools} == set(KNOWLEDGE_IDS)
    for tool in tools:
        assert tool.action == "read"
        assert tool.resource_domain == "knowledge"
        assert tool.requires_human_approval is False
