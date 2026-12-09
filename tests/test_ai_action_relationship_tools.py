"""Tests for AI action relationship tools — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.relationship_master_repository import SQLiteRelationshipMasterRepository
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
    ActivityStatus,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
    ActivityLevelingPriority,
)
from construction_pm.scheduling.time_duration import DurationUnit


def _new_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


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


def _seed_activity(conn: sqlite3.Connection, *, tenant_id: str, project_id: str, activity_id: str, revision: int = 1) -> None:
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


class TestRelationshipCreateTool:
    @pytest.fixture
    def setup(self, tmp_path):
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("PRAGMA foreign_keys = ON")
        transaction_manager = SQLiteTransactionManager(conn)

        tenant_id = "tenant-1"
        project_id = "project-1"
        revision = 1

        # Seed data
        _seed_wbs(conn, tenant_id=tenant_id, project_id=project_id, revision=revision)
        _seed_activity(conn, tenant_id=tenant_id, project_id=project_id, activity_id="A1000", revision=revision)
        _seed_activity(conn, tenant_id=tenant_id, project_id=project_id, activity_id="A1010", revision=revision)
        conn.commit()

        # Build APIs
        rel_repo = SQLiteRelationshipMasterRepository(conn)
        policy = default_project_policy()

        # Build runtime with relationship tool
        grants = [
            AIActionPermissionGrant(
                subject_id="user-1",
                tenant_id=tenant_id,
                project_id=project_id,
                project_revision_id=str(revision),
                resource_domain="relationships",
                operation="create",
                tool_name="relationship.create",
            )
        ]

        from construction_pm.ai_action_relationship_tools import build_relationship_create_runtime
        runtime = build_relationship_create_runtime(
            relationship_repository=rel_repo,
            authorization_policy=policy,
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

        return {
            "conn": conn,
            "runtime": runtime,
            "context": context,
        }

    def test_create_fs_relationship_success(self, setup) -> None:
        """Test creating a basic FS relationship."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="relationship.create",
            payload={
                "relationship_id": "REL-1",
                "predecessor_id": "A1000",
                "successor_id": "A1010",
            },
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["relationship"]["relationship_id"] == "REL-1"
        assert executed.result["relationship"]["predecessor_id"] == "A1000"
        assert executed.result["relationship"]["successor_id"] == "A1010"
        assert executed.result["relationship"]["relationship_type"] == "FS"

    def test_create_ss_relationship_with_lag(self, setup) -> None:
        """Test creating SS relationship with lag."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="relationship.create",
            payload={
                "relationship_id": "REL-2",
                "predecessor_id": "A1000",
                "successor_id": "A1010",
                "relationship_type": "SS",
                "lag_value": 5,
                "lag_unit": "working-day",
            },
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["relationship"]["relationship_type"] == "SS"
        assert executed.result["relationship"]["lag_value"] == "5"
        assert executed.result["relationship"]["lag_unit"] == "working-day"

    def test_reject_self_relationship(self, setup) -> None:
        """Test that self-relationships are rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.create",
                payload={
                    "relationship_id": "REL-SELF",
                    "predecessor_id": "A1000",
                    "successor_id": "A1000",  # Same as predecessor
                },
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value) or "SELF_RELATIONSHIP" in str(exc_info.value)

    def test_reject_missing_activity(self, setup) -> None:
        """Test that relationships referencing non-existent activities are rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.create",
                payload={
                    "relationship_id": "REL-MISSING",
                    "predecessor_id": "A1000",
                    "successor_id": "A9999",  # Does not exist
                },
            )
        assert "ACTIVITY_INVALID" in str(exc_info.value) or "SCOPE" in str(exc_info.value)

    def test_reject_invalid_relationship_type(self, setup) -> None:
        """Test that invalid relationship types are rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="relationship.create",
                payload={
                    "relationship_id": "REL-TYPE",
                    "predecessor_id": "A1000",
                    "successor_id": "A1010",
                    "relationship_type": "XX",  # Invalid type
                },
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value) or "TYPE_INVALID" in str(exc_info.value)
