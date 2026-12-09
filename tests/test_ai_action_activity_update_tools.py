"""Tests for AI action activity update tools — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.ai_action_activity_tools import build_activity_update_runtime
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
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


class TestActivityUpdateTool:
    @pytest.fixture
    def setup(self, tmp_path):
        db_path = tmp_path / "test.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute("PRAGMA foreign_keys = ON")
        transaction_manager = SQLiteTransactionManager(conn)

        tenant_id = "tenant-1"
        project_id = "project-1"
        revision = 1

        _seed_wbs(conn, tenant_id=tenant_id, project_id=project_id, revision=revision)
        _seed_activity(conn, tenant_id=tenant_id, project_id=project_id, activity_id="A1000", revision=revision)
        conn.commit()

        activity_repo = SQLiteActivityMasterRepository(conn)
        policy = default_project_policy()

        grants = [
            AIActionPermissionGrant(
                subject_id="user-1",
                tenant_id=tenant_id,
                project_id=project_id,
                project_revision_id=str(revision),
                resource_domain="activities",
                operation="update",
                tool_name="activity.update",
            )
        ]

        runtime = build_activity_update_runtime(
            activity_master_repository=activity_repo,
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
            "activity_repo": activity_repo,
        }

    def test_update_activity_name_success(self, setup) -> None:
        """Test updating an activity name."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="activity.update",
            payload={"activity_id": "A1000", "name": "Updated Excavation"},
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["activity"]["activity_id"] == "A1000"
        assert executed.result["activity"]["name"] == "Updated Excavation"

    def test_update_activity_duration_success(self, setup) -> None:
        """Test updating activity duration and unit."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="activity.update",
            payload={
                "activity_id": "A1000",
                "duration_value": 16,
                "duration_unit": "working-hour",
            },
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["activity"]["duration_value"] == "16"
        assert executed.result["activity"]["duration_unit"] == "working-hour"

    def test_update_activity_status_success(self, setup) -> None:
        """Test updating activity status."""
        runtime = setup["runtime"]
        context = setup["context"]

        stored = runtime.propose(
            context=context,
            tool_name="activity.update",
            payload={"activity_id": "A1000", "status": "In Progress"},
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        executed = runtime.execute(context, proposal_id)

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["activity"]["status"] == "In Progress"

    def test_reject_missing_activity(self, setup) -> None:
        """Test that updating a non-existent activity is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="activity.update",
                payload={"activity_id": "A9999", "name": "Ghost"},
            )
        assert "NOT_FOUND" in str(exc_info.value) or "SCOPE" in str(exc_info.value)

    def test_reject_no_changes(self, setup) -> None:
        """Test that an update with no changed fields is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="activity.update",
                payload={"activity_id": "A1000"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value) or "NO_CHANGES" in str(exc_info.value)

    def test_reject_invalid_wbs(self, setup) -> None:
        """Test that updating to a non-existent WBS is rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="activity.update",
                payload={"activity_id": "A1000", "wbs_id": "WBS-MISSING"},
            )
        assert "WBS_INVALID" in str(exc_info.value) or "SCOPE" in str(exc_info.value)

    def test_reject_unknown_field(self, setup) -> None:
        """Test that unknown payload fields are rejected."""
        runtime = setup["runtime"]
        context = setup["context"]

        with pytest.raises(AIActionRuntimeError) as exc_info:
            runtime.propose(
                context=context,
                tool_name="activity.update",
                payload={"activity_id": "A1000", "unknown_field": "value"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value)
