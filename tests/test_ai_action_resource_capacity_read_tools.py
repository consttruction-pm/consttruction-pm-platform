"""Tests for the resource.capacity read tool."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_read_tools import (
    ResourceCapacityReadDependencies,
    build_resource_capacity_tool,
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
from construction_pm.p6_resource_capacity_read_api import P6ResourceCapacityReadAPI
from construction_pm.p6_resource_capacity_repository import (
    P6ResourceCapacityApplicationService,
    P6ResourceCapacityRecord,
    SQLiteP6ResourceCapacityRepository,
)
from construction_pm.resources.max_units_time import (
    ResourceCapacityBasis,
    ResourceMaxUnitsTime,
)


TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
NOW = datetime(2026, 11, 7, 12, 0, tzinfo=timezone.utc)


def _seed(conn: sqlite3.Connection) -> None:
    scope = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
    transaction_manager = SQLiteTransactionManager(conn)
    capacity_repo = SQLiteP6ResourceCapacityRepository(conn)
    capacity_service = P6ResourceCapacityApplicationService(capacity_repo, transaction_manager)
    segment = ResourceMaxUnitsTime.create(
        resource_id="RES-1",
        max_units=Decimal("8"),
        unit_basis=ResourceCapacityBasis.DAY,
        hours_per_time_period=Decimal("8"),
        effective_from=date(2026, 1, 1),
        effective_to=None,
        source="manual",
    )
    capacity_service.save(P6ResourceCapacityRecord(scope=scope, segment=segment))
    segment2 = ResourceMaxUnitsTime.create(
        resource_id="RES-2",
        max_units=Decimal("40"),
        unit_basis=ResourceCapacityBasis.WEEK,
        hours_per_time_period=Decimal("40"),
        effective_from=date(2026, 1, 1),
        effective_to=None,
        source="manual",
    )
    capacity_service.save(P6ResourceCapacityRecord(scope=scope, segment=segment2))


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
            resource_domain="resource",
            operation="read",
            tool_name="resource.capacity",
        ),
    )


def _runtime(conn: sqlite3.Connection, *, grants=None):
    transaction_manager = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    capacity_repo = SQLiteP6ResourceCapacityRepository(conn)
    capacity_service = P6ResourceCapacityApplicationService(
        capacity_repo, transaction_manager
    )
    capacity_read_api = P6ResourceCapacityReadAPI(
        capacity_service, default_project_policy()
    )
    tools = (
        build_resource_capacity_tool(
            resource_capacity_read=ResourceCapacityReadDependencies(
                capacity_read_api=capacity_read_api,
            ),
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
    conn = sqlite3.connect(str(tmp_path / "capacity.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn)
    return {
        "conn": conn,
        "runtime": runtime,
        "context": _context(),
        "orchestrator": AIAssistantTurnOrchestrator(action_runtime=runtime),
    }


def test_resource_capacity_is_registered_as_an_unattended_read(setup) -> None:
    definition = setup["runtime"].tools["resource.capacity"]
    assert definition.requires_human_approval is False
    assert definition.action == "read"
    assert definition.resource_domain == "resource"


def test_assistant_answers_resource_capacity_list_in_one_turn(setup) -> None:
    turn = setup["orchestrator"].turn(
        setup["context"],
        user_message="/resource.capacity",
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["kind"] == "resource_capacity_list"
    assert result["segment_count"] == 2
    segments = result["segments"]
    assert len(segments) == 2
    resource_ids = {seg["capacity"]["resource_id"] for seg in segments}
    assert resource_ids == {"RES-1", "RES-2"}


def test_assistant_answers_single_resource_profile(setup) -> None:
    turn = setup["orchestrator"].turn(
        setup["context"],
        user_message='/resource.capacity {"resource_id": "RES-1"}',
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["kind"] == "resource_capacity_profile"
    assert result["resource_id"] == "RES-1"
    profile = result["profile"]
    assert profile["resource_id"] == "RES-1"
    assert profile["status"] == "REGISTERED"
    assert len(profile["segments"]) == 1


def test_resource_capacity_is_audited_and_cannot_be_replayed(setup) -> None:
    proposal_id = setup["orchestrator"].turn(
        setup["context"],
        user_message="/resource.capacity",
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
            _context(), tool_name="resource.capacity", payload={}, evidence_refs=()
        )

    assert "AI_TOOL_NOT_PERMITTED" in str(exc_info.value)
    assert conn.execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0] == 0


def test_read_tool_refuses_a_split_connection(tmp_path) -> None:
    primary = sqlite3.connect(str(tmp_path / "primary.db"))
    other = sqlite3.connect(str(tmp_path / "other.db"))
    _seed(primary)
    transaction_manager = SQLiteTransactionManager(primary)
    capacity_repo = SQLiteP6ResourceCapacityRepository(other)
    capacity_service = P6ResourceCapacityApplicationService(
        capacity_repo, SQLiteTransactionManager(other)
    )

    with pytest.raises(AIActionRuntimeError) as exc_info:
        build_resource_capacity_tool(
            resource_capacity_read=ResourceCapacityReadDependencies(
                capacity_read_api=P6ResourceCapacityReadAPI(
                    capacity_service, default_project_policy()
                ),
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(primary),
            transaction_manager=transaction_manager,
        )

    assert "AI_ACTION_RESOURCE_CAPACITY_TOOL_TRANSACTION_CONNECTION_MISMATCH" in str(
        exc_info.value
    )
