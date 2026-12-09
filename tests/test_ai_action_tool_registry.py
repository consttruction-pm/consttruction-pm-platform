"""Tests for the production AI action tool registry — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_read_tools import EarnedValueReadDependencies
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_tool_registry import (
    ActivityDeleteDependencies,
    build_ai_action_tools,
)
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.calendar_snapshot_repository import (
    SQLiteCalendarSnapshotRepository,
)
from construction_pm.p6_activity_period_actual_repository import (
    SQLiteP6ActivityPeriodActualRepository,
)
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import ActivityOperationStore
from construction_pm.p6_calendar_assignment_api import P6CalendarAssignmentAPI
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
from construction_pm.p6_earned_value_read_model import P6EarnedValueReadModelService
from construction_pm.p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from construction_pm.p6_expense_repository import SQLiteP6ExpenseRepository
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.p6_resource_assignment_repository import (
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.relationship_master_repository import (
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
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

EXPECTED_TOOLS = {
    "activity.create",
    "activity.update",
    "activity.delete",
    "activity.calendar.assign",
    "relationship.create",
    "relationship.update",
    "relationship.delete",
    "baseline.capture",
    "evm.summary",
}


class StaticScheduleSource:
    def latest_schedule(self, scope, *, auth_context=None):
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


def _seed(conn: sqlite3.Connection) -> None:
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
    activities = SQLiteActivityMasterRepository(conn)
    for activity_id in ("A1000", "A1010"):
        activities.save(
            ActivityMaster(
                scope=SCOPE,
                activity_id=activity_id,
                name=f"Activity {activity_id}",
                duration_value=Decimal("8"),
                duration_unit=DurationUnit.WORKING_DAY,
                wbs_id="WBS-1",
            ),
            expected_revision=0,
        )
    calendars = SQLiteCalendarMasterRepository(conn)
    master = calendars.save(
        CalendarMaster(SCOPE, "CAL-1", "1", "working-day", "Project Calendar")
    )
    SQLiteCalendarSnapshotRepository(conn).save(
        master,
        WorkingCalendar(working_weekdays=frozenset({0, 1, 2, 3, 4})),
    )
    conn.commit()


@pytest.fixture
def setup(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "test.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)

    transaction_manager = SQLiteTransactionManager(conn)
    activity_repository = SQLiteActivityMasterRepository(conn)
    wbs_repository = SQLiteWBSMasterRepository(conn)
    relationship_repository = SQLiteRelationshipMasterRepository(conn)
    policy = default_project_policy()

    operation_store = ActivityOperationStore(conn, placeholder="?")
    operation_store.initialize(commit=False)
    conn.commit()

    baseline_capture_api = P6BaselineCaptureAPI(
        P6BaselineCaptureService(
            baseline_repository=SQLiteP6BaselineRepository(conn),
            baseline_activity_repository=SQLiteP6BaselineActivityRepository(conn),
            activity_repository=activity_repository,
            assignment_repository=SQLiteP6ResourceAssignmentRepository(conn),
            expense_repository=SQLiteP6ExpenseRepository(conn),
            schedule_source=StaticScheduleSource(),
            transaction_manager=transaction_manager,
            clock=lambda: "2026-11-02T12:00:00+00:00",
        ),
        policy,
    )

    tools = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=transaction_manager,
        activity_api=P6ActivityMasterAPI(activity_repository, policy),
        activity_delete=ActivityDeleteDependencies(
            activity_repository=activity_repository,
            wbs_repository=wbs_repository,
            store=operation_store,
            authorization_policy=policy,
        ),
        relationship_api=P6RelationshipAPI(
            relationship_repository, policy, activity_repository
        ),
        baseline_capture_api=baseline_capture_api,
        calendar_assignment=P6CalendarAssignmentAPI(
            assignment_repository=SQLiteCalendarAssignmentRepository(conn),
            calendar_repository=SQLiteCalendarMasterRepository(conn),
            snapshot_repository=SQLiteCalendarSnapshotRepository(conn),
            activity_repository=activity_repository,
            authorization_policy=policy,
            transaction_manager=None,
        ),
        earned_value_read=EarnedValueReadDependencies(
            earned_value_read_api=P6EarnedValueReadModelAPI(
                P6EarnedValueReadModelService(
                    baseline_activities=SQLiteP6BaselineActivityRepository(conn),
                    activities=activity_repository,
                    actuals=SQLiteP6ActivityPeriodActualRepository(conn),
                    expenses=SQLiteP6ExpenseRepository(conn),
                    resolver=WorkingTimeResolver(
                        WorkingCalendar(working_weekdays=frozenset({0, 1, 2, 3, 4}))
                    ),
                    wbs_repository=wbs_repository,
                ),
                policy,
            ),
            baseline_repository=SQLiteP6BaselineRepository(conn),
            baseline_activity_repository=SQLiteP6BaselineActivityRepository(conn),
        ),
    )

    grants = [
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="activities",
            operation="delete",
            tool_name="activity.delete",
        ),
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="activities",
            operation="update",
            tool_name="activity.calendar.assign",
        ),
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="earned_value",
            operation="read",
            tool_name="evm.summary",
        ),
    ]
    store = SQLiteAIActionRuntimeStore(conn)
    runtime = AIActionRuntime(
        store=store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: tuple(grants)),
        audit_sink=store,
        tools=tools,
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
        "activity_repository": activity_repository,
    }


def test_registry_registers_every_stage_1_5_tool(setup) -> None:
    assert set(setup["runtime"].tools) == EXPECTED_TOOLS


def test_registry_carries_reads_and_mutations_apart(setup) -> None:
    tools = setup["runtime"].tools
    assert tools["evm.summary"].requires_human_approval is False
    for mutation in ("activity.create", "activity.delete", "baseline.capture"):
        assert tools[mutation].requires_human_approval is True


def test_registry_refuses_an_empty_composition() -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        build_ai_action_tools(
            idempotency_store=object(),
            transaction_manager=object(),
        )
    assert "REGISTRY_EMPTY" in str(exc_info.value)


def test_assistant_offers_every_registered_command(setup) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message="what can you do?",
        language="en",
    )

    assert turn.kind == "clarification"
    for tool_name in EXPECTED_TOOLS:
        assert tool_name in turn.message


def test_assistant_turn_executes_calendar_assignment(setup) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message='/activity.calendar.assign {"activity_id": "A1000", '
        '"calendar_id": "CAL-1", "calendar_version": "1"}',
        language="en",
    )

    assert turn.kind == "action_proposal"
    proposal_id = turn.proposal.proposal.proposal_id
    setup["runtime"].decide(setup["context"], proposal_id, approved=True)
    executed = setup["runtime"].execute(setup["context"], proposal_id)

    assert executed.status == "executed"
    stored = setup["conn"].execute(
        "SELECT calendar_id, calendar_version FROM activity_calendar_assignment "
        "WHERE activity_id = 'A1000'"
    ).fetchone()
    assert stored == ("CAL-1", "1")


def test_assistant_turn_proposes_and_executes_activity_delete(setup) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message='/activity.delete {"activity_id": "A1000"}',
        language="en",
    )

    assert turn.kind == "action_proposal"
    assert turn.proposal is not None
    proposal_id = turn.proposal.proposal.proposal_id
    setup["runtime"].decide(setup["context"], proposal_id, approved=True)
    executed = setup["runtime"].execute(setup["context"], proposal_id)

    assert executed.status == "executed"
    assert setup["activity_repository"].get(SCOPE, "A1000") is None
    assert setup["activity_repository"].get(SCOPE, "A1010") is not None
