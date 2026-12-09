"""Tests for the AI action baseline capture tool — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_baseline_tools import build_baseline_capture_runtime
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
from construction_pm.p6_baseline_activity_repository import (
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_capture import (
    P6BaselineCaptureService,
    P6BaselineCapturedActivity,
    P6BaselineScheduleSnapshot,
)
from construction_pm.p6_baseline_capture_api import P6BaselineCaptureAPI
from construction_pm.p6_baseline_repository import SQLiteP6BaselineRepository
from construction_pm.p6_expense_repository import SQLiteP6ExpenseRepository
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
SCOPE = BackendScope(TENANT_ID, PROJECT_ID, REVISION)


class StaticScheduleSource:
    def __init__(self, snapshot: P6BaselineScheduleSnapshot | None) -> None:
        self.snapshot = snapshot

    def latest_schedule(self, scope, *, auth_context=None):
        return self.snapshot


def _snapshot() -> P6BaselineScheduleSnapshot:
    return P6BaselineScheduleSnapshot(
        snapshot_id="snap-1",
        calculation_run_identity="calc-1",
        project_finish=date(2026, 11, 6),
        activities=(
            P6BaselineCapturedActivity(
                activity_id="A1000",
                planned_start=date(2026, 11, 2),
                planned_finish=date(2026, 11, 6),
                duration=Decimal("5"),
            ),
        ),
    )


def _build(tmp_path, snapshot: P6BaselineScheduleSnapshot | None) -> dict:
    conn = sqlite3.connect(str(tmp_path / "test.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    transaction_manager = SQLiteTransactionManager(conn)

    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(
            scope=SCOPE,
            wbs_id="WBS-1",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
        ),
        expected_revision=0,
    )
    SQLiteActivityMasterRepository(conn).save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A1000",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id="WBS-1",
            name="Excavation",
        ),
        expected_revision=0,
    )
    SQLiteP6ResourceAssignmentRepository(conn).upsert(
        P6ResourceAssignment(
            scope=SCOPE,
            assignment_id="AS-A1000",
            activity_id="A1000",
            resource_id="R-1",
            planned_cost=Decimal("1000"),
            currency="USD",
        )
    )
    conn.commit()

    baseline_rows = SQLiteP6BaselineActivityRepository(conn)
    capture_api = P6BaselineCaptureAPI(
        P6BaselineCaptureService(
            baseline_repository=SQLiteP6BaselineRepository(conn),
            baseline_activity_repository=baseline_rows,
            activity_repository=SQLiteActivityMasterRepository(conn),
            assignment_repository=SQLiteP6ResourceAssignmentRepository(conn),
            expense_repository=SQLiteP6ExpenseRepository(conn),
            schedule_source=StaticScheduleSource(snapshot),
            transaction_manager=transaction_manager,
            clock=lambda: "2026-11-02T12:00:00+00:00",
        ),
        default_project_policy(),
    )

    grants = [
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="baselines",
            operation="create",
            tool_name="baseline.capture",
        )
    ]
    runtime = build_baseline_capture_runtime(
        baseline_capture_api=capture_api,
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
    return {
        "conn": conn,
        "runtime": runtime,
        "context": context,
        "baseline_rows": baseline_rows,
    }


def _capture(setup, payload):
    runtime = setup["runtime"]
    context = setup["context"]
    stored = runtime.propose(
        context=context,
        tool_name="baseline.capture",
        payload=payload,
    )
    proposal_id = stored.proposal.proposal_id
    runtime.decide(context, proposal_id, approved=True)
    return runtime.execute(context, proposal_id)


class TestBaselineCaptureTool:
    @pytest.fixture
    def setup(self, tmp_path):
        return _build(tmp_path, _snapshot())

    def test_capture_baseline_success(self, setup) -> None:
        executed = _capture(
            setup,
            {
                "baseline_id": "BL-1",
                "name": "Captured Baseline",
                "baseline_type": "PRIMARY",
            },
        )

        assert executed.status == "executed"
        assert executed.result is not None
        assert executed.result["baseline"]["baseline_id"] == "BL-1"
        assert executed.result["baseline"]["baseline_type"] == "PRIMARY"
        assert executed.result["counts"]["activities"] == 1
        assert executed.result["currency"] == "USD"
        rows = setup["baseline_rows"].list(SCOPE, "BL-1")
        assert len(rows) == 1
        assert rows[0].activity_id == "A1000"
        assert rows[0].budgeted_cost == Decimal("1000")

    def test_reject_existing_baseline(self, setup) -> None:
        _capture(setup, {"baseline_id": "BL-1", "name": "Captured Baseline"})

        with pytest.raises(AIActionRuntimeError) as exc_info:
            setup["runtime"].propose(
                context=setup["context"],
                tool_name="baseline.capture",
                payload={"baseline_id": "BL-1", "name": "Second Attempt"},
            )
        assert "ALREADY_EXISTS" in str(exc_info.value)

    def test_reject_missing_required_field(self, setup) -> None:
        with pytest.raises(AIActionRuntimeError) as exc_info:
            setup["runtime"].propose(
                context=setup["context"],
                tool_name="baseline.capture",
                payload={"baseline_id": "BL-1"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value)

    def test_reject_invalid_baseline_type(self, setup) -> None:
        with pytest.raises(AIActionRuntimeError) as exc_info:
            setup["runtime"].propose(
                context=setup["context"],
                tool_name="baseline.capture",
                payload={"baseline_id": "BL-1", "name": "Captured", "baseline_type": "QUATERNARY"},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value)

    def test_reject_unknown_field(self, setup) -> None:
        with pytest.raises(AIActionRuntimeError) as exc_info:
            setup["runtime"].propose(
                context=setup["context"],
                tool_name="baseline.capture",
                payload={"baseline_id": "BL-1", "name": "Captured", "force": True},
            )
        assert "PAYLOAD_INVALID" in str(exc_info.value)


def test_reject_without_published_schedule(tmp_path) -> None:
    setup = _build(tmp_path, None)

    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            context=setup["context"],
            tool_name="baseline.capture",
            payload={"baseline_id": "BL-1", "name": "Captured Baseline"},
        )
    assert "SCHEDULE_SNAPSHOT_MISSING" in str(exc_info.value)
