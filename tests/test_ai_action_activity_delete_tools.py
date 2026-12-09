"""Tests for the AI action activity delete tool — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.ai_action_activity_tools import build_activity_delete_runtime
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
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
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1


def _seed_wbs(conn: sqlite3.Connection) -> None:
    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(
            scope=BackendScope(TENANT_ID, PROJECT_ID, REVISION),
            wbs_id="WBS-1",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
        ),
        expected_revision=0,
    )


def _seed_activity(conn: sqlite3.Connection, activity_id: str) -> None:
    SQLiteActivityMasterRepository(conn).save(
        ActivityMaster(
            scope=BackendScope(TENANT_ID, PROJECT_ID, REVISION),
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


def _seed_relationship(conn: sqlite3.Connection) -> None:
    SQLiteRelationshipMasterRepository(conn).save(
        RelationshipMaster(
            scope=BackendScope(TENANT_ID, PROJECT_ID, REVISION),
            relationship_id="REL-1",
            predecessor_id="A1000",
            successor_id="A1010",
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )


def _seed_baseline_reference(conn: sqlite3.Connection, activity_id: str) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS p6_baseline_activity ("
        "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, activity_id TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO p6_baseline_activity (tenant_id, project_id, activity_id) VALUES (?, ?, ?)",
        (TENANT_ID, PROJECT_ID, activity_id),
    )


class TestActivityDeleteTool:
    @pytest.fixture
    def setup(self, tmp_path):
        conn = sqlite3.connect(str(tmp_path / "test.db"))
        conn.execute("PRAGMA foreign_keys = ON")
        transaction_manager = SQLiteTransactionManager(conn)

        _seed_wbs(conn)
        _seed_activity(conn, "A1000")
        _seed_activity(conn, "A1010")
        conn.commit()

        activity_repo = SQLiteActivityMasterRepository(conn)
        wbs_repo = SQLiteWBSMasterRepository(conn)
        grants = [
            AIActionPermissionGrant(
                subject_id="user-1",
                tenant_id=TENANT_ID,
                project_id=PROJECT_ID,
                project_revision_id=str(REVISION),
                resource_domain="activities",
                operation="delete",
                tool_name="activity.delete",
            )
        ]

        runtime = build_activity_delete_runtime(
            activity_master_repository=activity_repo,
            wbs_repository=wbs_repo,
            authorization_policy=default_project_policy(),
            permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: tuple(grants)),
            transaction_manager=transaction_manager,
        )

        context = AIActionRuntimeContext(
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            subject_id="user-1",
            project_revision_id=str(REVISION),
            roles=frozenset({"project_admin"}),
        )

        return {"conn": conn, "runtime": runtime, "context": context, "activity_repo": activity_repo}

    def _run(self, setup, payload):
        runtime = setup["runtime"]
        context = setup["context"]
        stored = runtime.propose(
            context=context,
            tool_name="activity.delete",
            payload=payload,
        )
        proposal_id = stored.proposal.proposal_id
        runtime.decide(context, proposal_id, approved=True)
        return runtime.execute(context, proposal_id)

    def test_delete_activity_without_dependents(self, setup) -> None:
        executed = self._run(setup, {"activity_id": "A1000"})

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["operation"] == "delete"
        assert executed.result["deleted"] == ["A1000"]
        scope = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
        assert setup["activity_repo"].get(scope, "A1000") is None
        assert setup["activity_repo"].get(scope, "A1010") is not None

    def test_delete_cascades_relationship_only_when_confirmed(self, setup) -> None:
        conn = setup["conn"]
        _seed_relationship(conn)
        conn.commit()

        with pytest.raises(AIActionRuntimeError) as exc_info:
            self._run(setup, {"activity_id": "A1000"})
        assert "CONFIRMATION_REQUIRED" in str(exc_info.value)
        assert conn.execute(
            "SELECT count(*) FROM relationship_master WHERE relationship_id='REL-1'"
        ).fetchone()[0] == 1

        executed = self._run(setup, {"activity_id": "A1000", "confirm_dependencies": True})
        assert executed.status == "executed"
        assert conn.execute(
            "SELECT count(*) FROM relationship_master WHERE relationship_id='REL-1'"
        ).fetchone()[0] == 0

    def test_delete_blocked_by_baseline_reference(self, setup) -> None:
        conn = setup["conn"]
        _seed_baseline_reference(conn, "A1000")
        conn.commit()

        with pytest.raises(AIActionRuntimeError) as exc_info:
            self._run(setup, {"activity_id": "A1000", "confirm_dependencies": True})
        assert "BLOCKED_DEPENDENCIES" in str(exc_info.value)
        scope = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
        assert setup["activity_repo"].get(scope, "A1000") is not None

    def test_reject_missing_activity(self, setup) -> None:
        with pytest.raises(AIActionRuntimeError) as exc_info:
            setup["runtime"].propose(
                context=setup["context"],
                tool_name="activity.delete",
                payload={"activity_id": "A9999"},
            )
        assert "NOT_FOUND" in str(exc_info.value)

    def test_reject_unknown_field(self, setup) -> None:
        with pytest.raises(AIActionRuntimeError) as exc_info:
            setup["runtime"].propose(
                context=setup["context"],
                tool_name="activity.delete",
                payload={"activity_id": "A1000", "force": True},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value)

    def test_reject_non_boolean_confirmation(self, setup) -> None:
        with pytest.raises(AIActionRuntimeError) as exc_info:
            setup["runtime"].propose(
                context=setup["context"],
                tool_name="activity.delete",
                payload={"activity_id": "A1000", "confirm_dependencies": "yes"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value)
