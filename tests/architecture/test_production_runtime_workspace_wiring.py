"""The Workspace read must serve the same control room as the window does.

``build_ai_action_tools`` registers ``workspace.read`` only when handed a
``WorkspaceControlRoomReadService``, and the assistant has to be given the object behind
``GET /api/v2/workspace/control-room/read``. A second service would be a second read model:
the grid could show a layout the assistant then denies having, and the snapshot revision the
tool compares against the scope would not be the one the window drew. Preview is the sharper
case - it composes both a legacy v1 service and the canonical v2 one, over the same provider but
with different contract versions, so handing the assistant the wrong variable is possible and
would silently drop ``wbs_nodes`` and ``relationships`` from the answer.
"""

from __future__ import annotations

import ast
import os
import sqlite3
from pathlib import Path

SRC = Path(__file__).parents[2] / "src" / "construction_pm"
PRODUCTION = SRC / "deployment" / "production_runtime.py"
PREVIEW = SRC / "preview" / "runtime.py"
CONNECTOR = SRC / "mcp_server_cli.py"


def _bound_keywords(path: Path, called: str) -> dict[str, ast.expr]:
    """The keyword arguments of the one call to ``called`` in ``path``."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = [
        {kw.arg: kw.value for kw in node.keywords if kw.arg}
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", "")) == called
    ]
    assert found, f"{path.name} never calls {called}"
    return found[0]


def _assignments_to(path: Path, name: str) -> list[ast.Call]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == name
        and isinstance(node.value, ast.Call)
    ]


def test_the_deployment_hands_the_assistant_its_only_control_room_service() -> None:
    built = _assignments_to(PRODUCTION, "workspace_read_service")
    assert len(built) == 1, (
        "the deployment must compose the control room once; two services would be two read "
        f"models, found {len(built)} assignments to workspace_read_service"
    )
    assert getattr(built[0].func, "id", "") == "WorkspaceControlRoomReadService"

    keywords = _bound_keywords(PRODUCTION, "build_ai_action_tools")
    passed = keywords.get("workspace_read_service")
    assert isinstance(passed, ast.Name) and passed.id == "workspace_read_service", (
        "production_runtime registers no workspace read, or registers one built elsewhere"
    )
    mount = _bound_keywords(PRODUCTION, "build_project_lifecycle_wsgi_app")
    assert isinstance(mount.get("workspace_read_v2_service"), ast.Name)
    assert mount["workspace_read_v2_service"].id == "workspace_read_service", (
        "the v2 route and the assistant must read the same composed service"
    )
    # The service exists before the tools that read it are built.
    tools_line = min(
        node.lineno
        for node in ast.walk(ast.parse(PRODUCTION.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "build_ai_action_tools"
    )
    assert built[0].lineno < tools_line, (
        f"the service is composed at line {built[0].lineno}, the tools at {tools_line}"
    )


def test_preview_gives_the_assistant_the_canonical_v2_service() -> None:
    keywords = _bound_keywords(PREVIEW, "build_ai_action_tools")
    passed = keywords.get("workspace_read_service")
    assert isinstance(passed, ast.Name), (
        "preview passes no workspace service to the assistant"
    )
    # The v1 service at ``workspace_service`` is the legacy display mapping
    # (``workspace-control-room.v1``); it answers without the canonical WBS and relationship
    # sections, so the tool that reports whether the read is canonical must not be built on it.
    assert passed.id == "workspace_v2_service", (
        f"preview hands the assistant the {passed.id} service, which is not the canonical read"
    )
    mount = _bound_keywords(PREVIEW, "build_project_lifecycle_wsgi_app")
    assert isinstance(mount.get("workspace_read_v2_service"), ast.Name)
    assert mount["workspace_read_v2_service"].id == "workspace_v2_service"
    v2 = _assignments_to(PREVIEW, "workspace_v2_service")
    assert len(v2) == 1
    assert getattr(v2[0].func, "id", "") == "WorkspaceControlRoomReadService"


def test_the_connector_composes_no_workspace_read_and_says_nothing_about_it() -> None:
    # The connector builds no P6 register: it carries forms, reports, documents, audit and the
    # corpus over its own SQLite file. Without the authoritative schedule snapshot behind
    # ``WorkspaceControlRoomReadService`` the early/late dates and criticality it is asked for
    # would not exist, so the honest composition is to register nothing rather than a service
    # that answers "unavailable" to every column. This assertion exists so that wiring the
    # connector up later is a decision someone records here, with the read model behind it.
    keywords = _bound_keywords(CONNECTOR, "build_ai_action_tools")
    assert "workspace_read_service" not in keywords
    assert "activity_api" not in keywords


def test_the_workspace_id_is_a_read_on_the_project_grant_built_on_the_real_service() -> None:
    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_tool_registry import build_ai_action_tools
    from construction_pm.ai_action_workspace_tools import build_workspace_read_tool
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.backend_p0.workspace_read import (
        InMemoryWorkspaceReadProvider,
        WorkspaceControlRoomReadService,
    )
    from construction_pm.qoder_capability_registration import (
        CANONICAL_CAPABILITY_PERMISSIONS,
    )

    assert CANONICAL_CAPABILITY_PERMISSIONS["workspace.read"] == "project.read"

    policy = default_project_policy()
    service = WorkspaceControlRoomReadService(InMemoryWorkspaceReadProvider({}), policy)
    # One connection for the store and the manager: the builder refuses the pair that points at
    # different files, which is what would let a proposal be audited somewhere else.
    connection = sqlite3.connect(":memory:")
    tool = build_workspace_read_tool(
        workspace_service=service,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
        project_access=None,
    )
    assert tool.tool_name == "workspace.read"
    assert tool.action == "read"
    assert tool.resource_domain == "workspace"
    assert tool.requires_human_approval is False

    # And the registry reaches the same id only when handed the service, so the composition
    # assertions above decide whether the assistant can see the screen at all.
    try:
        with_service = build_ai_action_tools(
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
            transaction_manager=SQLiteTransactionManager(connection),
            workspace_read_service=service,
        )
    finally:
        connection.close()
    assert "workspace.read" in {tool.tool_name for tool in with_service}


def test_the_preview_advertises_the_workspace_read_and_none_with_the_flag_off(tmp_path) -> None:
    from construction_pm.preview.runtime import open_preview_runtime

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "workspace-on.sqlite3"), reset=True)
    try:
        assert runtime.ai_actions_enabled is True
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert "workspace.read" in names, sorted(names)
        assert "workspace.read" in runtime.ai_tool_names
    finally:
        runtime.close()

    # Same composition path, assistant off: the page still resolves, and the id does not escape a
    # gate that was closed.
    os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    runtime = open_preview_runtime(str(tmp_path / "workspace-off.sqlite3"), reset=True)
    try:
        assert runtime.ai_actions_enabled is False
        assert runtime.ai_tool_names == ()
        assert "workspace.read" not in {tool.tool_name for tool in runtime.ai_action_tools}
        assert hasattr(runtime, "app")
    finally:
        runtime.close()
