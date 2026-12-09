"""Tests for the read-only AI tool that reports earned value — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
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
from construction_pm.ai_action_read_tools import (
    EarnedValueReadDependencies,
    build_evm_summary_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_period_actual_repository import (
    SQLiteP6ActivityPeriodActualRepository,
)
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_repository import (
    P6Baseline,
    SQLiteP6BaselineRepository,
)
from construction_pm.p6_earned_value_read_model import P6EarnedValueReadModelService
from construction_pm.p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from construction_pm.p6_expense_repository import P6Expense, SQLiteP6ExpenseRepository
from construction_pm.scheduling.activity import ActivityStatus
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
BASELINE_ID = "B-1"
DATA_DATE = date(2026, 11, 6)

# Baseline A runs 2-6 Nov at 1000, B runs 9-13 Nov at 500. On 6 Nov A is
# completely planned and B untouched, so PV is 1000. A is half done (500 earned)
# and B is finished under zero-hundred (500 earned), so EV is 1000. The only
# actual cost stored is A's 50, which makes CPI 20 and SPI 1.
EXPECTED = {
    "planned_value": "1000",
    "earned_value": "1000",
    "actual_cost": "50",
    "cost_performance_index": "20",
    "schedule_performance_index": "1",
    "budget_at_completion": "1500",
}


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
    activities.save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A",
            name="Activity A",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            actual_start=date(2026, 11, 2),
            percent_complete=50.0,
            status=ActivityStatus.IN_PROGRESS,
            wbs_id="WBS-1",
        ),
        expected_revision=0,
    )
    activities.save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="B",
            name="Activity B",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            actual_start=date(2026, 11, 9),
            actual_finish=date(2026, 11, 13),
            percent_complete=100.0,
            status=ActivityStatus.COMPLETED,
            wbs_id="WBS-1",
        ),
        expected_revision=0,
    )
    baselines = SQLiteP6BaselineRepository(conn)
    baselines.upsert(
        P6Baseline(
            SCOPE, BASELINE_ID, "Approved Baseline", "PRIMARY", REVISION,
            "2026-11-01T10:00:00Z", None,
        )
    )
    SQLiteP6BaselineActivityRepository(conn).save_many(
        (
            P6BaselineActivity(
                SCOPE, BASELINE_ID, "A", date(2026, 11, 2), date(2026, 11, 6),
                Decimal("1000"), "USD", "WBS-1", "ACTIVITY_PERCENT_COMPLETE",
            ),
            P6BaselineActivity(
                SCOPE, BASELINE_ID, "B", date(2026, 11, 9), date(2026, 11, 13),
                Decimal("500"), "USD", "WBS-1", "ZERO_HUNDRED",
            ),
        )
    )
    SQLiteP6ExpenseRepository(conn).upsert(
        P6Expense(
            SCOPE, "E-A", "Activity expense", "cost", activity_id="A",
            actual_cost=Decimal("50"), remaining_cost=Decimal("400"),
            currency="USD",
        )
    )
    conn.commit()


def _service(conn: sqlite3.Connection) -> P6EarnedValueReadModelService:
    return P6EarnedValueReadModelService(
        baseline_activities=SQLiteP6BaselineActivityRepository(conn),
        activities=SQLiteActivityMasterRepository(conn),
        actuals=SQLiteP6ActivityPeriodActualRepository(conn),
        expenses=SQLiteP6ExpenseRepository(conn),
        resolver=WorkingTimeResolver(
            WorkingCalendar(working_weekdays=frozenset({0, 1, 2, 3, 4}))
        ),
        wbs_repository=SQLiteWBSMasterRepository(conn),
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
    grants = []
    if include_read:
        grants.append(
            AIActionPermissionGrant(
                subject_id="user-1",
                tenant_id=TENANT_ID,
                project_id=PROJECT_ID,
                project_revision_id=str(REVISION),
                resource_domain="earned_value",
                operation="read",
                tool_name="evm.summary",
            )
        )
    return tuple(grants)


def _runtime(conn: sqlite3.Connection, *, grants=None, tools=None):
    transaction_manager = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    if tools is None:
        tools = build_ai_action_tools(
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=transaction_manager,
            activity_api=P6ActivityMasterAPI(
                SQLiteActivityMasterRepository(conn), default_project_policy()
            ),
            earned_value_read=EarnedValueReadDependencies(
                earned_value_read_api=P6EarnedValueReadModelAPI(
                    _service(conn), default_project_policy()
                ),
                baseline_repository=SQLiteP6BaselineRepository(conn),
                baseline_activity_repository=SQLiteP6BaselineActivityRepository(conn),
            ),
        )
    runtime = AIActionRuntime(
        store=store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(
            lambda: _grants() if grants is None else grants
        ),
        audit_sink=store,
        tools=tools,
        transaction_manager=transaction_manager,
    )
    return runtime


@pytest.fixture
def setup(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "evm.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn)
    return {"conn": conn, "runtime": runtime, "context": _context()}


def _payload(**overrides) -> dict:
    payload = {
        "baseline_id": BASELINE_ID,
        "data_date": DATA_DATE.isoformat(),
        "currency": "USD",
    }
    payload.update(overrides)
    return payload


def test_evm_summary_is_registered_as_an_unattended_read(setup) -> None:
    definition = setup["runtime"].tools["evm.summary"]
    assert definition.requires_human_approval is False
    assert definition.action == "read"
    assert definition.resource_domain == "earned_value"


def test_assistant_answers_evm_summary_in_one_turn(setup) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message=f"/evm.summary {json.dumps(_payload())}",
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["kind"] == "p6_earned_value_read_model"
    assert result["baseline_id"] == BASELINE_ID
    assert result["data_date"] == DATA_DATE.isoformat()
    assert result["currency"] == "USD"
    measurement = dict(result["earned_value"])
    for field, expected in EXPECTED.items():
        assert Decimal(measurement[field]) == Decimal(expected), field
    assert len(result["activities"]) == 2
    assert "cost_performance_index" in turn.message


def test_read_result_is_audited_and_replayable_only_once(setup) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message=f"/evm.summary {json.dumps(_payload())}",
        language="en",
    )

    proposal_id = turn.proposal.proposal.proposal_id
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
    # A consumed read cannot be re-run through the execution endpoint.
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].execute(setup["context"], proposal_id)
    assert "AI_ACTION_PROPOSAL_NOT_APPROVED" in str(exc_info.value)


def test_read_only_session_answers_and_still_blocks_a_write(setup) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    answer = orchestrator.turn(
        setup["context"],
        user_message=f"/evm.summary {json.dumps(_payload())}",
        language="en",
        allow_mutations=False,
    )
    refusal = orchestrator.turn(
        setup["context"],
        user_message='/activity.update {"activity_id": "A"}',
        language="en",
        allow_mutations=False,
    )

    assert answer.kind == "answer"
    assert refusal.kind == "clarification"
    assert "Mutations not allowed" in refusal.message


def test_subject_without_a_read_grant_is_refused(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "denied.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn, grants=())
    context = _context(subject_id="stranger")

    with pytest.raises(AIActionRuntimeError) as exc_info:
        runtime.propose(
            context, tool_name="evm.summary", payload=_payload(), evidence_refs=()
        )

    assert "AI_TOOL_NOT_PERMITTED" in str(exc_info.value)
    assert (
        conn.execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0] == 0
    )


def test_missing_baseline_is_refused_before_any_record_exists(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            setup["context"],
            tool_name="evm.summary",
            payload=_payload(baseline_id="B-MISSING"),
            evidence_refs=(),
        )

    assert "AI_ACTION_EVM_BASELINE_NOT_FOUND:B-MISSING" in str(exc_info.value)
    assert (
        setup["conn"].execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0]
        == 0
    )


def test_baseline_without_captured_activities_is_refused(setup) -> None:
    SQLiteP6BaselineRepository(setup["conn"]).upsert(
        P6Baseline(
            SCOPE, "B-EMPTY", "Empty Baseline", "SECONDARY", REVISION,
            "2026-11-01T10:00:00Z", None,
        )
    )
    setup["conn"].commit()

    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            setup["context"],
            tool_name="evm.summary",
            payload=_payload(baseline_id="B-EMPTY"),
            evidence_refs=(),
        )

    assert "AI_ACTION_EVM_BASELINE_ACTIVITIES_EMPTY:B-EMPTY" in str(exc_info.value)


@pytest.mark.parametrize(
    "payload,code",
    [
        ({"baseline_id": BASELINE_ID, "data_date": DATA_DATE.isoformat()},
         "AI_ACTION_TOOL_PAYLOAD_INVALID"),
        ({"baseline_id": BASELINE_ID, "data_date": "06-11-2026", "currency": "USD"},
         "AI_ACTION_EVM_DATA_DATE_INVALID"),
        ({"baseline_id": BASELINE_ID, "data_date": DATA_DATE.isoformat(),
          "currency": "USD", "unknown": "x"},
         "AI_ACTION_TOOL_PAYLOAD_INVALID"),
        ({"baseline_id": BASELINE_ID, "data_date": DATA_DATE.isoformat(),
          "currency": "USD", "performance_factor": True},
         "AI_ACTION_TOOL_PAYLOAD_INVALID"),
        ({"baseline_id": BASELINE_ID, "data_date": DATA_DATE.isoformat(),
          "currency": ""},
         "AI_ACTION_TOOL_PAYLOAD_INVALID"),
    ],
    ids=["missing-field", "bad-date", "unknown-field", "bool-factor", "blank-currency"],
)
def test_invalid_payloads_are_refused(setup, payload, code) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            setup["context"], tool_name="evm.summary", payload=payload, evidence_refs=()
        )
    assert code in str(exc_info.value)


def test_optional_etc_method_reaches_the_measurement(setup) -> None:
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    default = orchestrator.turn(
        setup["context"],
        user_message=f"/evm.summary {json.dumps(_payload())}",
        language="en",
    )
    user_pf = orchestrator.turn(
        setup["context"],
        user_message=(
            "/evm.summary "
            + json.dumps(
                _payload(etc_method="USER_PF", performance_factor="0.5")
            )
        ),
        language="en",
    )

    default_eac = Decimal(dict(default.proposal.result)["earned_value"]["estimate_at_completion"])
    user_pf_eac = Decimal(dict(user_pf.proposal.result)["earned_value"]["estimate_at_completion"])
    assert user_pf_eac != default_eac


def test_read_tool_refuses_a_split_connection(tmp_path) -> None:
    primary = sqlite3.connect(str(tmp_path / "primary.db"))
    other = sqlite3.connect(str(tmp_path / "other.db"))
    _seed(primary)

    with pytest.raises(AIActionRuntimeError) as exc_info:
        build_evm_summary_tool(
            earned_value_read=EarnedValueReadDependencies(
                earned_value_read_api=P6EarnedValueReadModelAPI(
                    _service(primary), default_project_policy()
                ),
                baseline_repository=SQLiteP6BaselineRepository(primary),
                baseline_activity_repository=SQLiteP6BaselineActivityRepository(other),
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(primary),
            transaction_manager=SQLiteTransactionManager(primary),
        )

    assert "AI_ACTION_EVM_TOOL_TRANSACTION_CONNECTION_MISMATCH" in str(exc_info.value)


class _Sessions:
    def __init__(self, session) -> None:
        self.session = session

    def get(self, session_id):
        return self.session if session_id == self.session.session_id else None


class _Projects:
    def list_for_user(self, tenant_id, user_id):
        return (ProjectSummary(PROJECT_ID, tenant_id, "Project One", REVISION),)

    def get_for_user(self, tenant_id, project_id, user_id):
        if tenant_id != TENANT_ID or user_id != "user-1" or project_id != PROJECT_ID:
            return None
        return ProjectSummary(PROJECT_ID, tenant_id, "Project One", REVISION)


def test_assistant_http_route_answers_an_earned_value_question(tmp_path) -> None:
    """The conversation endpoint returns a measured answer, not a proposal."""
    conn = sqlite3.connect(str(tmp_path / "route.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn)
    now = datetime(2026, 11, 7, 12, 0, tzinfo=timezone.utc)
    session = AuthenticatedSession(
        "session-1", "user-1", TENANT_ID, frozenset({"project_admin"}),
        now + timedelta(hours=1),
    )
    api = ProjectLifecycleAPI(
        ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
    )
    routes = ProjectLifecycleHttpRoutes(
        api,
        clock=type("Clock", (), {"now": lambda self: now})(),
        ai_action_runtime=runtime,
        ai_assistant_orchestrator=AIAssistantTurnOrchestrator(action_runtime=runtime),
    )

    status, _, body = routes.handle(
        "POST",
        f"/api/projects/{PROJECT_ID}/ai/assistant/turn",
        cookies={"cp_session": "session-1"},
        body=json.dumps(
            {
                "expected_revision": REVISION,
                "message": f"/evm.summary {json.dumps(_payload())}",
                "language": "en",
            }
        ).encode("utf-8"),
    )

    assert status == 200
    response = json.loads(body)
    assert response["kind"] == "answer"
    assert response["proposal"]["status"] == "executed"
    assert response["proposal"]["requires_human_approval"] is False
    assert response["proposal"]["requested_by"] == "user-1"
    measurement = response["proposal"]["result"]["earned_value"]
    assert Decimal(measurement["cost_performance_index"]) == Decimal("20")
    assert Decimal(measurement["schedule_performance_index"]) == Decimal("1")
