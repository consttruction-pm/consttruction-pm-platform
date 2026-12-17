"""Tests for the wbs.tree read tool."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_read_tools import (
    WBSReadDependencies,
    build_wbs_tree_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_wbs_master_api import P6WBSMasterAPI
from construction_pm.wbs_master_repository import (
    PercentCompleteTechnique,
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSStatus,
    WBSParentKind,
)


TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
NOW = datetime(2026, 11, 7, 12, 0, tzinfo=timezone.utc)


def _seed(conn: sqlite3.Connection) -> None:
    repo = SQLiteWBSMasterRepository(conn)
    scope = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
    repo.save(
        WBSMaster(
            scope=scope,
            wbs_id="WBS-1",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root",
            sequence_number=1,
            record_revision=1,
            status=WBSStatus.ACTIVE,
            percent_complete_technique=PercentCompleteTechnique.ACTIVITIES,
        )
    )
    repo.save(
        WBSMaster(
            scope=scope,
            wbs_id="WBS-2",
            parent_kind=WBSParentKind.WBS,
            parent_wbs_id="WBS-1",
            code="1.1",
            name="Child",
            sequence_number=2,
            record_revision=1,
            status=WBSStatus.ACTIVE,
            percent_complete_technique=PercentCompleteTechnique.ACTIVITIES,
        )
    )


def _context(subject_id: str = "user-1") -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id=subject_id,
        project_revision_id=str(REVISION),
        roles=frozenset({"project_admin"}),
    )


def _grants(*, include_read: bool = True):
    if not include_read:
        return ()
    return (
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="wbs",
            operation="read",
            tool_name="wbs.tree",
        ),
    )


def _runtime(conn: sqlite3.Connection, *, grants=None):
    transaction_manager = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    wbs_api = P6WBSMasterAPI(
        SQLiteWBSMasterRepository(conn),
        default_project_policy(),
    )
    tools = (
        build_wbs_tree_tool(
            wbs_read=WBSReadDependencies(wbs_api=wbs_api),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=transaction_manager,
        ),
    )
    return AIActionRuntime(
        store=store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(
            lambda: _grants() if grants is None else grants
        ),
        audit_sink=store,
        tools=tools,
        transaction_manager=transaction_manager,
    )


@pytest.fixture
def setup(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "wbs.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn)
    return {
        "conn": conn,
        "runtime": runtime,
        "context": _context(),
        "orchestrator": AIAssistantTurnOrchestrator(action_runtime=runtime),
    }


def test_wbs_tree_is_registered_as_an_unattended_read(setup) -> None:
    definition = setup["runtime"].tools["wbs.tree"]
    assert definition.requires_human_approval is False
    assert definition.action == "read"
    assert definition.resource_domain == "wbs"


def test_assistant_answers_wbs_tree_in_one_turn(setup) -> None:
    turn = setup["orchestrator"].turn(
        setup["context"],
        user_message="/wbs.tree",
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["kind"] == "wbs_tree"
    assert result["node_count"] == 2
    nodes = result["nodes"]
    assert len(nodes) == 2
    wbs_ids = {node["wbs"]["wbs_id"] for node in nodes}
    assert wbs_ids == {"WBS-1", "WBS-2"}


def test_wbs_tree_is_audited_and_cannot_be_replayed(setup) -> None:
    proposal_id = setup["orchestrator"].turn(
        setup["context"],
        user_message="/wbs.tree",
        language="en",
    ).proposal.proposal.proposal_id

    events = [
        row[0]
        for row in setup["conn"]
        .execute(
            "SELECT event_type FROM ai_action_audit_events WHERE proposal_id = ? "
            "ORDER BY happened_at",
            (proposal_id,),
        )
        .fetchall()
    ]
    assert "proposal_created" in events
    assert "execution_succeeded" in events
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].execute(setup["context"], proposal_id)
    assert "AI_ACTION_PROPOSAL_NOT_APPROVED" in str(exc_info.value)


def test_subject_without_a_read_grant_is_refused(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "denied.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn, grants=())

    with pytest.raises(AIActionRuntimeError) as exc_info:
        runtime.propose(
            _context(), tool_name="wbs.tree", payload={}, evidence_refs=()
        )

    assert "AI_TOOL_NOT_PERMITTED" in str(exc_info.value)
    assert conn.execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0] == 0


def test_read_tool_refuses_a_split_connection(tmp_path) -> None:
    primary = sqlite3.connect(str(tmp_path / "primary.db"))
    other = sqlite3.connect(str(tmp_path / "other.db"))
    _seed(primary)
    transaction_manager = SQLiteTransactionManager(primary)

    with pytest.raises(AIActionRuntimeError) as exc_info:
        build_wbs_tree_tool(
            wbs_read=WBSReadDependencies(
                wbs_api=P6WBSMasterAPI(
                    SQLiteWBSMasterRepository(other),
                    default_project_policy(),
                ),
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(primary),
            transaction_manager=transaction_manager,
        )

    assert "AI_ACTION_WBS_TOOL_TRANSACTION_CONNECTION_MISMATCH" in str(exc_info.value)
