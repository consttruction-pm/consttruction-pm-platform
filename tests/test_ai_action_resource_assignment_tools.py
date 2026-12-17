"""Tests for the AI action resource assignment tool — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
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
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_tool_registry import (
    ResourceAssignmentDependencies,
    build_ai_action_tools,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignmentPeriodApplicationService,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    SQLiteP6ResourceRepository,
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
    SQLiteActivityMasterRepository(conn).save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A1000",
            name="Excavation",
            duration_value=Decimal("8"),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id="WBS-1",
        ),
        expected_revision=0,
    )
    resources = SQLiteP6ResourceRepository(conn)
    resources.save(
        P6Resource(
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision=REVISION,
            resource_id="R-1",
            name="Crew",
        )
    )
    resources.save(
        P6Resource(
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision=REVISION,
            resource_id="R-2",
            name="Retired crane",
            is_active=False,
        )
    )
    conn.commit()


@pytest.fixture
def setup(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "test.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)

    transaction_manager = SQLiteTransactionManager(conn)
    activity_repository = SQLiteActivityMasterRepository(conn)
    assignment_repository = SQLiteP6ResourceAssignmentRepository(conn)
    policy = default_project_policy()

    tools = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=transaction_manager,
        resource_assignment=ResourceAssignmentDependencies(
            activity_repository=activity_repository,
            assignment_repository=assignment_repository,
            period_service=P6ResourceAssignmentPeriodApplicationService(
                SQLiteP6ResourceAssignmentPeriodRepository(conn), transaction_manager
            ),
            resource_repository=SQLiteP6ResourceRepository(conn),
            authorization_policy=policy,
        ),
    )

    grants = [
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="resource_assignments",
            operation="create",
            tool_name="resource.assignment.create",
        )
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
        "assignments": assignment_repository,
    }


def _run(setup, payload):
    runtime = setup["runtime"]
    context = setup["context"]
    stored = runtime.propose(
        context=context,
        tool_name="resource.assignment.create",
        payload=payload,
    )
    proposal_id = stored.proposal.proposal_id
    runtime.decide(context, proposal_id, approved=True)
    return runtime.execute(context, proposal_id)


def test_create_resource_assignment(setup) -> None:
    executed = _run(
        setup,
        {
            "assignment_id": "AS-1",
            "activity_id": "A1000",
            "resource_id": "R-1",
            "units": "16",
            "planned_cost": "1250.50",
            "currency": "USD",
        },
    )

    assert executed.status == "executed"
    assert executed.result is not None
    assert executed.result["kind"] == "resource_assignment"
    stored = setup["assignments"].get(SCOPE, "AS-1")
    assert stored is not None
    assert stored.activity_id == "A1000"
    assert stored.resource_id == "R-1"
    assert stored.units == Decimal("16")
    assert stored.planned_cost == Decimal("1250.50")
    assert stored.currency == "USD"


def test_reject_existing_assignment(setup) -> None:
    _run(
        setup,
        {"assignment_id": "AS-1", "activity_id": "A1000", "resource_id": "R-1"},
    )

    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            context=setup["context"],
            tool_name="resource.assignment.create",
            payload={"assignment_id": "AS-1", "activity_id": "A1000", "resource_id": "R-1"},
        )
    assert "ALREADY_EXISTS" in str(exc_info.value)


def test_reject_missing_activity(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            context=setup["context"],
            tool_name="resource.assignment.create",
            payload={"assignment_id": "AS-1", "activity_id": "A9999", "resource_id": "R-1"},
        )
    assert "ACTIVITY_NOT_FOUND" in str(exc_info.value)
    assert setup["assignments"].get(SCOPE, "AS-1") is None


def test_reject_unknown_resource(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            context=setup["context"],
            tool_name="resource.assignment.create",
            payload={"assignment_id": "AS-1", "activity_id": "A1000", "resource_id": "R-9"},
        )
    assert "RESOURCE_NOT_FOUND" in str(exc_info.value)


def test_reject_inactive_resource(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            context=setup["context"],
            tool_name="resource.assignment.create",
            payload={"assignment_id": "AS-1", "activity_id": "A1000", "resource_id": "R-2"},
        )
    assert "RESOURCE_INACTIVE" in str(exc_info.value)


def test_reject_unknown_field(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            context=setup["context"],
            tool_name="resource.assignment.create",
            payload={
                "assignment_id": "AS-1",
                "activity_id": "A1000",
                "resource_id": "R-1",
                "force": True,
            },
        )
    assert "PAYLOAD_INVALID" in str(exc_info.value)


def test_reject_invalid_decimal(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            context=setup["context"],
            tool_name="resource.assignment.create",
            payload={
                "assignment_id": "AS-1",
                "activity_id": "A1000",
                "resource_id": "R-1",
                "units": "many",
            },
        )
    assert "PAYLOAD_INVALID" in str(exc_info.value)
