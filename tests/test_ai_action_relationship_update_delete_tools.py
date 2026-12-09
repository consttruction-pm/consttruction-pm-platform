"""Tests for AI action relationship update/delete tools — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_relationship_tools import (
    build_relationship_delete_runtime,
    build_relationship_update_runtime,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)
from construction_pm.scheduling.activity import (
    ActivityLevelingPriority,
    ActivityStatus,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit


def _seed_wbs(conn: sqlite3.Connection, *, tenant_id: str, project_id: str, revision: int = 1) -> None:
    repo = SQLiteWBSMasterRepository(conn)
    repo.save(
        WBSMaster(
            scope=BackendScope(tenant_id, project_id, revision),
            wbs_id="WBS-1",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
        ),
        expected_revision=0,
    )


def _seed_activity(
    conn: sqlite3.Connection,
    *,
    tenant_id: str,
    project_id: str,
    activity_id: str,
    revision: int = 1,
) -> None:
    repo = SQLiteActivityMasterRepository(conn)
    repo.save(
        ActivityMaster(
            scope=BackendScope(tenant_id, project_id, revision),
            activity_id=activity_id,
            name=f"Activity {activity_id}",
            duration_value=Decimal("8"),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id="WBS-1",
            activity_type=ActivityType.TASK_DEPENDENT,
            status=ActivityStatus.NOT_STARTED,
            status_code=ActivityStatusCode.PLANNED,
            percent_complete_type=PercentCompleteType.DURATION,
            leveling_priority=ActivityLevelingPriority.NORMAL,
        ),
        expected_revision=0,
    )


def _seed_relationship(
    conn: sqlite3.Connection,
    *,
    tenant_id: str,
    project_id: str,
    relationship_id: str,
    predecessor_id: str = "A1000",
    successor_id: str = "A1010",
    revision: int = 1,
) -> None:
    repo = SQLiteRelationshipMasterRepository(conn)
    repo.save(
        RelationshipMaster(
            scope=BackendScope(tenant_id, project_id, revision),
            relationship_id=relationship_id,
            predecessor_id=predecessor_id,
            successor_id=successor_id,
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )


def _build_setup(tmp_path, *, operation: str, tool_name: str, runtime_builder):
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON")
    transaction_manager = SQLiteTransactionManager(conn)

    tenant_id = "tenant-1"
    project_id = "project-1"
    revision = 1

    _seed_wbs(conn, tenant_id=tenant_id, project_id=project_id, revision=revision)
    _seed_activity(conn, tenant_id=tenant_id, project_id=project_id, activity_id="A1000", revision=revision)
    _seed_activity(conn, tenant_id=tenant_id, project_id=project_id, activity_id="A1010", revision=revision)
    _seed_activity(conn, tenant_id=tenant_id, project_id=project_id, activity_id="A1020", revision=revision)
    _seed_relationship(conn, tenant_id=tenant_id, project_id=project_id, relationship_id="REL-1", revision=revision)
    conn.commit()

    rel_repo = SQLiteRelationshipMasterRepository(conn)
    grants = [
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=tenant_id,
            project_id=project_id,
            project_revision_id=str(revision),
            resource_domain="relationships",
            operation=operation,
            tool_name=tool_name,
        )
    ]

    runtime = runtime_builder(
        relationship_repository=rel_repo,
        authorization_policy=default_project_policy(),
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: tuple(grants)),
        transaction_manager=transaction_manager,
    )

    context = AIActionRuntimeContext(
        tenant_id=tenant_id,
        project_id=project_id,
        subject_id="user-1",
        project_revision_id=str(revision),
        roles=frozenset({"project_admin"}),
    )

    return {"conn": conn, "runtime": runtime, "context": context, "rel_repo": rel_repo}


class TestRelationshipUpdateTool:
    @pytest.fixture
    def setup(self, tmp_path):
        return _build_setup(
            tmp_path,
            operation="update",
            tool_name="relationship.update",
            runtime_builder=build_relationship_update_runtime,
        )

    def test_update_relationship_type_success(self, setup) -> None:
        """Test updating a relationship type."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="relationship.update",
            payload={"relationship_id": "REL-1", "relationship_type": "SS"},
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["relationship"]["relationship_id"] == "REL-1"
        assert executed.result["relationship"]["relationship_type"] == "SS"

    def test_update_relationship_lag_success(self, setup) -> None:
        """Test updating relationship lag."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="relationship.update",
            payload={
                "relationship_id": "REL-1",
                "lag_value": 3,
                "lag_unit": "working-hour",
            },
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["relationship"]["lag_value"] == "3"
        assert executed.result["relationship"]["lag_unit"] == "working-hour"

    def test_update_relationship_successor_success(self, setup) -> None:
        """Test updating the successor activity."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="relationship.update",
            payload={"relationship_id": "REL-1", "successor_id": "A1020"},
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["relationship"]["successor_id"] == "A1020"

    def test_reject_missing_relationship(self, setup) -> None:
        """Test that updating a non-existent relationship is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.update",
                payload={"relationship_id": "REL-MISSING", "relationship_type": "SS"},
            )
        assert "NOT_FOUND" in str(exc_info.value) or "SCOPE" in str(exc_info.value)

    def test_reject_no_changes(self, setup) -> None:
        """Test that an update with no changed fields is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.update",
                payload={"relationship_id": "REL-1"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value) or "NO_CHANGES" in str(exc_info.value)

    def test_reject_invalid_type(self, setup) -> None:
        """Test that an invalid relationship type is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.update",
                payload={"relationship_id": "REL-1", "relationship_type": "XX"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value) or "TYPE_INVALID" in str(exc_info.value)

    def test_reject_missing_activity(self, setup) -> None:
        """Test that updating to a non-existent activity is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.update",
                payload={"relationship_id": "REL-1", "successor_id": "A9999"},
            )
        assert "ACTIVITY_INVALID" in str(exc_info.value) or "SCOPE" in str(exc_info.value)


class TestRelationshipDeleteTool:
    @pytest.fixture
    def setup(self, tmp_path):
        return _build_setup(
            tmp_path,
            operation="delete",
            tool_name="relationship.delete",
            runtime_builder=build_relationship_delete_runtime,
        )

    def test_delete_relationship_success(self, setup) -> None:
        """Test deleting a relationship."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="relationship.delete",
            payload={"relationship_id": "REL-1"},
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["relationship_id"] == "REL-1"
        assert executed.result["deleted"] is True

        persisted = setup["rel_repo"].get(
            BackendScope("tenant-1", "project-1", 1), "REL-1"
        )
        assert persisted is None

    def test_reject_missing_relationship(self, setup) -> None:
        """Test that deleting a non-existent relationship is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.delete",
                payload={"relationship_id": "REL-MISSING"},
            )
        assert "NOT_FOUND" in str(exc_info.value) or "SCOPE" in str(exc_info.value)

    def test_reject_extra_fields(self, setup) -> None:
        """Test that extra payload fields are rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.delete",
                payload={"relationship_id": "REL-1", "extra": "value"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value)
