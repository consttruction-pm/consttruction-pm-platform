"""Tests for the production AI action tool registry — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import date, datetime, timezone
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
    BaselineVarianceReadDependencies,
    EarnedValueReadDependencies,
    WBSReadDependencies,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_tool_registry import (
    ResourceAssignmentDependencies,
    ActivityDeleteDependencies,
    ResourceCapacityReadDependencies,
    ResourceLevelingReadDependencies,
    build_ai_action_tools,
)
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.authoritative_schedule_facts import (
    PublishedScheduleFactsProvider,
)
from construction_pm.backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryProvider,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.backend_p0.workspace_read import (
    InMemoryWorkspaceReadProvider,
    WorkspaceControlRoomReadService,
)
from construction_pm.ai_action_cost_tools import CostReadDependencies
from construction_pm.ai_action_schedule_tools import (
    ScheduleCalculateDependencies,
    ScheduleCompareDependencies,
    SchedulingJobApiHolder,
)
from construction_pm.cost_api import CostAPI
from construction_pm.cost_application import CostApplicationService
from construction_pm.cost_persistence import SQLiteCostStore
from construction_pm.http.production_composition import (
    compose_comparisons_service,
    compose_scheduling_job_api,
)
from construction_pm.scheduling_job_lifecycle import InMemorySchedulingJobRepository
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.calendar_snapshot_repository import (
    SQLiteCalendarSnapshotRepository,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
    build_persisted_context,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.p6_activity_period_actual_repository import (
    SQLiteP6ActivityPeriodActualRepository,
)
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import ActivityOperationStore
from construction_pm.p6_calendar_assignment_api import P6CalendarAssignmentAPI
from construction_pm.p6_resource_capacity_read_api import P6ResourceCapacityReadAPI
from construction_pm.p6_resource_capacity_repository import (
    P6ResourceCapacityApplicationService,
    SQLiteP6ResourceCapacityRepository,
)
from construction_pm.leveling_log_api import LevelingLogService
from construction_pm.leveling_log_persistence import SQLiteLevelingLogStore
from construction_pm.p6_wbs_master_api import P6WBSMasterAPI
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_capture import (
    P6BaselineCaptureService,
    P6BaselineCapturedActivity,
    P6BaselineScheduleSnapshot,
)
from construction_pm.p6_baseline_capture_api import P6BaselineCaptureAPI
from construction_pm.p6_baseline_repository import P6Baseline, SQLiteP6BaselineRepository
from construction_pm.p6_baseline_update import P6BaselineUpdateService
from construction_pm.p6_baseline_update_api import P6BaselineUpdateAPI
from construction_pm.p6_current_activity_value_repository import (
    P6CurrentActivityApplicationService,
    P6CurrentActivityValue,
    SQLiteP6CurrentActivityRepository,
)
from construction_pm.p6_earned_value_read_model import P6EarnedValueReadModelService
from construction_pm.p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from construction_pm.p6_expense_repository import SQLiteP6ExpenseRepository
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignmentPeriodApplicationService,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_repository import SQLiteP6ResourceRepository
from construction_pm.relationship_master_repository import (
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.activity import Activity
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
)
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.relationships import Relationship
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
    "activity.read",
    "workspace.read",
    "activity.calendar.assign",
    "relationship.create",
    "relationship.update",
    "relationship.delete",
    "baseline.capture",
    "evm.summary",
    "schedule.critical_path",
    "schedule.health_summary",
    "schedule.compare",
    "schedule.calculate",
    # The two reads of that durable run. They ride the same gate as the write, so a composition
    # that mounts a register also mounts the way to ask it what happened.
    "schedule.job_status",
    "schedule.job_result",
    "baseline.variance",
    "wbs.tree",
    "resource.assignment.create",
    "resource.capacity",
    "resource.check_availability",
    "resource.leveling",
    # The cost family's single read id, mounted over the deployment's own CostAPI.
    "cost.read",
}
PUBLISHED_AT = datetime(2026, 10, 1, 8, 0, tzinfo=timezone.utc)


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


def _publish_schedule(conn: sqlite3.Connection) -> PublishedScheduleFactsProvider:
    """Publish one Shared Core snapshot so the schedule read has real facts."""
    snapshots = SQLiteScheduleInputSnapshotRepository(conn)
    contexts = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="SNAP-1",
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        project_revision=REVISION,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2), Activity("B", 3), Activity("C", 1)),
        relationships=(Relationship("A", "B"), Relationship("A", "C")),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id=PROJECT_ID,
        project_version=REVISION,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-test",
        engine_version="engine-test",
        timezone="UTC",
        calculation_timestamp=PUBLISHED_AT.isoformat(),
        input_snapshot_id="SNAP-1",
        tenant_id=TENANT_ID,
        actor_id="user-1",
    )
    snapshots.save(build_snapshot(source, context, PUBLISHED_AT))
    contexts.save(build_persisted_context(SCOPE, context))
    conn.commit()
    return PublishedScheduleFactsProvider(
        snapshots,
        AuthoritativeScheduleQueryProvider(
            snapshot_repository=snapshots,
            calendar_registry_factory=lambda: CalendarResolverRegistry(
                day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
            ),
            calculation_context_repository=contexts,
        ),
    )


class _UncomposedComparisonGateway:
    """A lifecycle gateway that refuses by name, for a fixture whose job is to publish commands.

    ``schedule.compare`` is wired into this composition so the language engine routes the
    difference question against the command the assistant is really handed, exactly as
    ``workspace.read`` is wired over an empty provider above. This bare connection has no project
    lifecycle, and an engine that invented one would answer with a difference that exists nowhere.
    Every call here raises the scenario family's own ``ScenarioError``, which
    :meth:`ComparisonsService._translate` turns into ``COMPARISONS_ENGINE_REFUSAL`` with the
    unmapped code kept in the detail -- a named refusal, not a crash. The served comparison, over
    a real reflection on a real register, is proven in ``tests/test_ai_action_schedule_tools.py``
    and in ``tests/architecture/test_production_runtime_schedule_wiring.py``.
    """

    def __getattr__(self, name: str):
        from construction_pm.scenario_api import ScenarioError

        def _refuse(*_args, **_kwargs):
            raise ScenarioError(
                "SCENARIO_LIFECYCLE_NOT_COMPOSED",
                f"the registry fixture publishes commands; it mounts no lifecycle gateway "
                f"({name})",
            )

        return _refuse


def _durable_run_holder() -> SchedulingJobApiHolder:
    """The assistant's seam for ``schedule.calculate``, filled the way the app fills it.

    ``compose_scheduling_job_api`` is the helper :func:`build_project_lifecycle_wsgi_app` calls, so
    the register here is a real one over :class:`InMemorySchedulingJobRepository`; the provider is
    this fixture's stand-in because no calculation is executed on it. Executing a durable run end to
    end, and proving the routes and the assistant read one object, is what
    ``tests/architecture/test_production_runtime_schedule_wiring.py`` does.
    """

    holder = SchedulingJobApiHolder()
    holder.adopt(
        compose_scheduling_job_api(
            # The runner keeps this object and never dereferences it unless a run executes, and no
            # run executes on the fixture's register. ``inline`` mode without any provider at all
            # would raise THREAD_MODE_REQUIRES_PROVIDER, which is the runner's own guard.
            provider=type("StandInScheduleProvider", (), {})(),
            snapshot_repository=None,
            scheduling_job_repository=InMemorySchedulingJobRepository(),
            scheduling_execution_mode="inline",
            scheduling_worker_token="registry-fixture-token",
        )
    )
    return holder


def _cost_store(conn: sqlite3.Connection) -> SQLiteCostStore:
    """The cost tables on the fixture's own connection, so one database holds both families."""

    store = SQLiteCostStore(conn)
    store.initialize()
    return store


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

    schedule_facts = _publish_schedule(conn)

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
        # ``workspace.read`` is composed here so the language engine routes over the command the
        # assistant is actually handed. The provider is empty on purpose: this fixture exists to
        # publish tool ids, schemas and descriptions, and an unseeded control room is a real
        # answer (``WORKSPACE_READ_NOT_FOUND``), not a stub pretending to be one. The read's
        # behaviour over a validated snapshot is proven in tests/test_ai_action_workspace_tools.py.
        workspace_read_service=WorkspaceControlRoomReadService(
            InMemoryWorkspaceReadProvider({}), policy
        ),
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
        resource_assignment=ResourceAssignmentDependencies(
            activity_repository=activity_repository,
            assignment_repository=SQLiteP6ResourceAssignmentRepository(conn),
            period_service=P6ResourceAssignmentPeriodApplicationService(
                SQLiteP6ResourceAssignmentPeriodRepository(conn), transaction_manager
            ),
            resource_repository=SQLiteP6ResourceRepository(conn),
            authorization_policy=policy,
        ),
        schedule_facts=schedule_facts,
        # Composed over the family's single construction site, on the repositories this fixture
        # already seeds, so the routing below measures the command as the assistant holds it.
        schedule_compare=ScheduleCompareDependencies(
            comparisons=compose_comparisons_service(
                activities=activity_repository,
                wbs=wbs_repository,
                relationships=relationship_repository,
                lifecycle_api=_UncomposedComparisonGateway(),
                audit_recorder=None,
                clock=None,
            )
        ),
        # The write half of the family, over the same composition helper the deployed runtime
        # calls. Routing "recalculate the schedule" here measures the command as the assistant
        # holds it, on the object the durable register answers from.
        schedule_calculate=ScheduleCalculateDependencies(holder=_durable_run_holder()),
        baseline_variance=BaselineVarianceReadDependencies(
            baseline_update_api=P6BaselineUpdateAPI(
                P6BaselineUpdateService(
                    repository=SQLiteP6BaselineActivityRepository(conn),
                    transaction_manager=transaction_manager,
                    baseline_repository=SQLiteP6BaselineRepository(conn),
                    current_source=P6CurrentActivityApplicationService(
                        SQLiteP6CurrentActivityRepository(conn), transaction_manager
                    ),
                ),
                policy,
            ),
            baseline_repository=SQLiteP6BaselineRepository(conn),
            baseline_activity_repository=SQLiteP6BaselineActivityRepository(conn),
        ),
        wbs_read=WBSReadDependencies(
            wbs_api=P6WBSMasterAPI(
                wbs_repository,
                policy,
            ),
        ),
        resource_capacity_read=ResourceCapacityReadDependencies(
            capacity_read_api=P6ResourceCapacityReadAPI(
                P6ResourceCapacityApplicationService(
                    SQLiteP6ResourceCapacityRepository(conn),
                    transaction_manager,
                ),
                policy,
            ),
        ),
        resource_leveling_read=ResourceLevelingReadDependencies(
            leveling_log_service=LevelingLogService(
                store=SQLiteLevelingLogStore(conn),
                clock=lambda: datetime(2026, 11, 7, 12, 0, tzinfo=timezone.utc),
            ),
        ),
        # ``cost.read`` is composed over a live, empty CostAPI on the fixture's own connection, the
        # same construction ``production_runtime.py`` makes for the ``/cost`` routes. An unseeded
        # cost store is a real answer (``expenses: []``, not an abstention), and the language engine
        # below then routes an expense sentence against the definition the assistant actually holds.
        # The behaviour over seeded rows is proven in tests/test_ai_action_cost_tools.py.
        cost=CostReadDependencies(
            cost_api=CostAPI(
                CostApplicationService(_cost_store(conn), policy, transaction_manager)
            ),
            authorization_policy=policy,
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
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="schedule",
            operation="read",
            tool_name="schedule.critical_path",
        ),
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="baselines",
            operation="read",
            tool_name="baseline.variance",
        ),
        # The durable-run family: one write that queues, and the two reads that follow it. Granting
        # them separately is the point -- a session allowed to poll a run it may not start.
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="schedule",
            operation="create",
            tool_name="schedule.calculate",
        ),
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="schedule",
            operation="read",
            tool_name="schedule.job_status",
        ),
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="schedule",
            operation="read",
            tool_name="schedule.job_result",
        ),
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="wbs",
            operation="read",
            tool_name="wbs.tree",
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
        # The adapter resolves its grants per decision, so a test can revoke one and watch the next
        # turn see it.
        "grants": grants,
    }


def test_registry_registers_every_stage_1_5_tool(setup) -> None:
    assert set(setup["runtime"].tools) == EXPECTED_TOOLS


def test_registry_carries_reads_and_mutations_apart(setup) -> None:
    tools = setup["runtime"].tools
    for read in ("evm.summary", "schedule.critical_path", "schedule.health_summary", "schedule.compare", "schedule.job_status", "schedule.job_result", "baseline.variance", "wbs.tree", "resource.capacity", "resource.check_availability", "resource.leveling", "activity.read"):
        assert tools[read].requires_human_approval is False
        assert tools[read].action == "read"
    for mutation in ("activity.create", "activity.delete", "baseline.capture", "resource.assignment.create", "schedule.calculate"):
        assert tools[mutation].requires_human_approval is True
        assert tools[mutation].action != "read"


def test_registry_answers_a_critical_path_question_over_one_connection(setup) -> None:
    """The composed deployment reaches Shared Core facts without a second store."""
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message="/schedule.critical_path",
        language="en",
    )

    assert turn.kind == "answer"
    result = dict(turn.proposal.result)
    assert result["snapshot_id"] == "SNAP-1"
    assert [row["activity_id"] for row in result["critical_path"]] == ["A", "B"]
    assert result["activity_count"] == 3


def test_registry_answers_a_baseline_variance_question_over_one_connection(
    setup,
) -> None:
    """The composed deployment measures drift through the baseline-update authority."""
    conn = setup["conn"]
    SQLiteP6BaselineRepository(conn).upsert(
        P6Baseline(
            SCOPE, "REG-B", "Registered Baseline", "PRIMARY", REVISION,
            "2026-11-01T10:00:00Z", None,
        )
    )
    SQLiteP6BaselineActivityRepository(conn).save_many(
        (
            P6BaselineActivity(
                SCOPE, "REG-B", "V1", date(2026, 11, 2), date(2026, 11, 6),
                Decimal("1000"), "USD", "WBS-1", "ACTIVITY_PERCENT_COMPLETE",
            ),
            P6BaselineActivity(
                SCOPE, "REG-B", "V2", date(2026, 11, 9), date(2026, 11, 13),
                Decimal("500"), "USD", "WBS-1", "ACTIVITY_PERCENT_COMPLETE",
            ),
        )
    )
    SQLiteP6CurrentActivityRepository(conn).save_many(
        (
            P6CurrentActivityValue(
                scope=SCOPE,
                activity_id="V1",
                planned_start=date(2026, 11, 4),
                planned_finish=date(2026, 11, 8),
                budgeted_cost=Decimal("1200"),
                currency="USD",
                wbs_id="WBS-1",
            ),
        )
    )
    conn.commit()
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message='/baseline.variance {"baseline_id": "REG-B"}',
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal.proposal.requires_human_approval is False
    result = dict(turn.proposal.result)
    assert result["variance_convention"] == "CURRENT_MINUS_BASELINE"
    assert result["counts"] == {
        "added": 0, "changed": 1, "deleted": 1, "unchanged": 0, "total": 2,
    }
    rows = {row["activity_id"]: row for row in result["rows"]}
    assert rows["V1"]["start_variance_days"] == 2
    assert rows["V1"]["budget_variance"] == "200"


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


def test_registry_follows_a_durable_run_it_queued_on_the_same_connection(setup) -> None:
    """The whole point of the read family, measured on the composed deployment.

    ``schedule.calculate`` ends with a job id and a row that says ``QUEUED``: on a threaded
    deployment nothing about the calculation has happened yet. One runtime, one session and one
    register later, the two reads answer that same row -- the state, and the honest reason there is
    no result document yet. The fixture's context carries no session id, which every durable-run id
    requires, so this leg brings its own rather than loosening the rule for the test.
    """

    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])
    context = replace(setup["context"], session_id="session-durable")

    submitted = orchestrator.turn(
        context,
        user_message='/schedule.calculate {"snapshot_id": "SNAP-1"}',
        language="en",
    )
    assert submitted.kind == "action_proposal"
    proposal_id = submitted.proposal.proposal.proposal_id
    setup["runtime"].decide(context, proposal_id, approved=True)
    queued = dict(setup["runtime"].execute(context, proposal_id).result)
    assert queued["status"] == "queued"
    assert queued["job_state"] == "QUEUED"
    job_id = str(queued["job"]["job_id"])

    status = orchestrator.turn(
        context, user_message=f'/schedule.job_status {{"job_id": "{job_id}"}}', language="en"
    )
    assert status.kind == "answer"
    state = dict(status.proposal.result)
    assert state["status"] == "observed"
    assert state["job_state"] == "QUEUED"
    assert state["is_terminal"] is False
    assert state["awaiting_worker"] is True
    assert state["provenance"]["recalculation_performed"] is False
    assert state["provenance"]["writes_performed"] == 0

    result = orchestrator.turn(
        context, user_message=f'/schedule.job_result {{"job_id": "{job_id}"}}', language="en"
    )
    assert result.kind == "answer"
    outcome = dict(result.proposal.result)
    # The engine refuses a result for every unfinished state alike; the answer still has to say
    # whether a worker owes this run something.
    assert outcome["status"] == "pending"
    assert outcome["result"] is None
    assert outcome["no_result_yet"] is True
    assert outcome["waiting"]["will_a_future_ask_change_it"] == "yes"
    assert outcome["provenance"]["recalculation_performed"] is False

    # Asking twice changed nothing: the same row, the same attempt count, one single-flight key.
    again = dict(
        orchestrator.turn(
            context,
            user_message=f'/schedule.job_status {{"job_id": "{job_id}"}}',
            language="en",
        ).proposal.result
    )
    assert again["job"]["job_id"] == job_id
    assert again["job"]["attempts"] == state["job"]["attempts"]
    assert again["job"]["revision"] == state["job"]["revision"]

    # A run this project never queued is not found, and the assistant is not handed a hint that it
    # exists somewhere else.
    missing = dict(
        orchestrator.turn(
            context,
            user_message='/schedule.job_status {"job_id": "JOB-NEVER-QUEUED"}',
            language="en",
        ).proposal.result
    )
    assert missing["status"] == "not_found"
    assert missing["refusal"]["code"] == "SCHEDULING_JOB_NOT_FOUND"


def test_registry_gates_the_job_reads_on_grants_of_their_own(setup) -> None:
    """Revoking the two read grants stops the polls and leaves the queueing write alone.

    Reading a run is not a side effect of writing one: the grants are separate entries, the adapter
    is consulted on every decision, and a refused read never reaches the register -- so a revoked
    poll cannot even learn whether the row exists.
    """

    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])
    context = replace(setup["context"], session_id="session-gated")
    submitted = orchestrator.turn(
        context,
        user_message='/schedule.calculate {"snapshot_id": "SNAP-9"}',
        language="en",
    )
    proposal_id = submitted.proposal.proposal.proposal_id
    setup["runtime"].decide(context, proposal_id, approved=True)
    job_id = str(dict(setup["runtime"].execute(context, proposal_id).result)["job"]["job_id"])

    poll = f'/schedule.job_status {{"job_id": "{job_id}"}}'
    assert dict(orchestrator.turn(context, user_message=poll, language="en").proposal.result)[
        "status"
    ] == "observed"

    read_ids = {"schedule.job_status", "schedule.job_result"}
    setup["grants"][:] = [
        grant for grant in setup["grants"] if grant.tool_name not in read_ids
    ]
    for message in (poll, f'/schedule.job_result {{"job_id": "{job_id}"}}'):
        with pytest.raises(AIActionRuntimeError) as refused:
            orchestrator.turn(context, user_message=message, language="en")
        assert str(refused.value) == "AI_TOOL_NOT_PERMITTED", message

    # The write keeps its own grant, so the refusal above is about the reads and not about the
    # session losing the schedule domain wholesale.
    again = orchestrator.turn(
        context,
        user_message='/schedule.calculate {"snapshot_id": "SNAP-9"}',
        language="en",
    )
    assert again.kind == "action_proposal"
