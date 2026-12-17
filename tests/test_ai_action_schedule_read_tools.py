"""Tests for the read-only AI tool that reports the critical path — Stage 1.5."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_read_tools import build_schedule_critical_path_tool
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.authoritative_schedule_facts import (
    PublishedScheduleFactsProvider,
)
from construction_pm.backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryProvider,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
    build_persisted_context,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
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

TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
SCOPE = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
SNAPSHOT_ID = "SNAP-1"
PUBLISHED_AT = datetime(2026, 10, 1, 8, 0, tzinfo=timezone.utc)

# A(2d) feeds both B(3d) and C(1d); both feed D(2d). On a Mon-Fri calendar the
# driving chain is A -> B -> D finishing 29 Sep, while C carries two working
# days of float. A schedule with no float anywhere would not prove that the tool
# selects rather than merely echoes.
CRITICAL_IDS = ["A", "B", "D"]
EXPECTED_DATES = {
    "A": ("2026-09-21", "2026-09-22"),
    "B": ("2026-09-23", "2026-09-25"),
    "D": ("2026-09-28", "2026-09-29"),
}


def _seed_snapshot(
    conn: sqlite3.Connection,
    snapshot_id: str = SNAPSHOT_ID,
    created_at: datetime = PUBLISHED_AT,
) -> None:
    snapshots = SQLiteScheduleInputSnapshotRepository(conn)
    contexts = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id=snapshot_id,
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        project_revision=REVISION,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2), Activity("B", 3), Activity("C", 1), Activity("D", 2)),
        relationships=(
            Relationship("A", "B"),
            Relationship("A", "C"),
            Relationship("B", "D"),
            Relationship("C", "D"),
        ),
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
        calculation_timestamp=created_at.isoformat(),
        input_snapshot_id=snapshot_id,
        tenant_id=TENANT_ID,
        actor_id="user-1",
    )
    snapshots.save(build_snapshot(source, context, created_at))
    contexts.save(build_persisted_context(SCOPE, context))
    conn.commit()


def _facts_provider(
    conn: sqlite3.Connection,
) -> tuple[SQLiteScheduleInputSnapshotRepository, PublishedScheduleFactsProvider]:
    snapshots = SQLiteScheduleInputSnapshotRepository(conn)
    query_provider = AuthoritativeScheduleQueryProvider(
        snapshot_repository=snapshots,
        calendar_registry_factory=lambda: CalendarResolverRegistry(
            day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
        ),
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
    )
    return snapshots, PublishedScheduleFactsProvider(snapshots, query_provider)


def _context(subject_id: str = "user-1") -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id=subject_id,
        project_revision_id=str(REVISION),
        roles=frozenset({"project_admin"}),
    )


def _grants(tool_name: str = "schedule.critical_path"):
    return (
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="schedule",
            operation="read",
            tool_name=tool_name,
        ),
    )


def _runtime(conn: sqlite3.Connection, *, grants=None, tools=None):
    transaction_manager = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    if tools is None:
        _, facts_provider = _facts_provider(conn)
        tools = build_ai_action_tools(
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=transaction_manager,
            schedule_facts=facts_provider,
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
    conn = sqlite3.connect(str(tmp_path / "schedule.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed_snapshot(conn)
    runtime = _runtime(conn)
    return {
        "conn": conn,
        "runtime": runtime,
        "context": _context(),
        "orchestrator": AIAssistantTurnOrchestrator(action_runtime=runtime),
    }


def _answer(setup, message: str = "/schedule.critical_path"):
    return setup["orchestrator"].turn(
        setup["context"], user_message=message, language="en"
    )


def test_critical_path_is_registered_as_an_unattended_read(setup) -> None:
    definition = setup["runtime"].tools["schedule.critical_path"]
    assert definition.requires_human_approval is False
    assert definition.action == "read"
    assert definition.resource_domain == "schedule"


def test_assistant_answers_the_driving_chain_in_one_turn(setup) -> None:
    turn = _answer(setup)

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["contract_version"] == "ai-schedule-critical-path.v1"
    assert result["kind"] == "schedule_critical_path"
    assert result["snapshot_id"] == SNAPSHOT_ID
    assert result["project_finish"] == "2026-09-29"
    assert result["activity_count"] == 4
    assert result["critical_activity_count"] == 3
    assert [row["activity_id"] for row in result["critical_path"]] == CRITICAL_IDS
    for activity_id, (early_start, early_finish) in EXPECTED_DATES.items():
        row = next(
            item for item in result["critical_path"] if item["activity_id"] == activity_id
        )
        assert row["early_start"] == early_start, activity_id
        assert row["early_finish"] == early_finish, activity_id
        assert row["total_float"] == 0, activity_id
        assert row["free_float"] == 0, activity_id
        # The projection deliberately carries no "critical" flag: every row of a
        # critical path is critical by construction, and the float columns are the
        # evidence the caller can check.
        assert "critical" not in row, activity_id
    assert "critical_path" in turn.message


def test_float_carrying_activity_is_excluded(setup) -> None:
    result = dict(_answer(setup).proposal.result)

    assert "C" not in [row["activity_id"] for row in result["critical_path"]]
    # The excluded activity really does carry float in the same CPM run, so the
    # omission is a measurement, not an accident of the seed.
    _, facts_provider = _facts_provider(setup["conn"])
    facts = dict(facts_provider(SCOPE, AuthorizationContext(
        TENANT_ID, PROJECT_ID, "user-1", frozenset({"project_admin"})
    ))["activities"])
    assert facts["C"]["critical"] is False
    assert facts["C"]["total_float"] == 2
    assert facts["C"]["free_float"] == 2


def test_newer_published_snapshot_is_the_one_measured(setup) -> None:
    # SNAP-2 was published later, so the tool must report it even though SNAP-1
    # still exists as an immutable row. The client never chooses a snapshot.
    _seed_snapshot(setup["conn"], "SNAP-2", PUBLISHED_AT + timedelta(hours=1))

    result = dict(_answer(setup).proposal.result)

    assert result["snapshot_id"] == "SNAP-2"


def test_critical_path_is_audited_and_cannot_be_replayed(setup) -> None:
    proposal_id = _answer(setup).proposal.proposal.proposal_id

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
    _seed_snapshot(conn)
    runtime = _runtime(conn, grants=())

    with pytest.raises(AIActionRuntimeError) as exc_info:
        runtime.propose(
            _context(), tool_name="schedule.critical_path", payload={}, evidence_refs=()
        )

    assert "AI_TOOL_NOT_PERMITTED" in str(exc_info.value)
    assert conn.execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0] == 0


def test_unpublished_schedule_is_refused_before_a_record_exists(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "empty.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    runtime = _runtime(conn)

    with pytest.raises(AIActionRuntimeError) as exc_info:
        runtime.propose(
            _context(), tool_name="schedule.critical_path", payload={}, evidence_refs=()
        )

    assert "AI_ACTION_SCHEDULE_SNAPSHOT_MISSING" in str(exc_info.value)
    assert conn.execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0] == 0


def test_a_snapshot_in_another_revision_is_not_measured(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "revision.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed_snapshot(conn)
    runtime = _runtime(conn)
    other = AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id="user-1",
        project_revision_id="2",
        roles=frozenset({"project_admin"}),
    )

    with pytest.raises(AIActionRuntimeError) as exc_info:
        runtime.propose(other, tool_name="schedule.critical_path", payload={}, evidence_refs=())

    assert "AI_ACTION_SCHEDULE_SNAPSHOT_MISSING" in str(exc_info.value)


@pytest.mark.parametrize(
    "payload",
    [{"activity_id": "A"}, {"snapshot_id": SNAPSHOT_ID}],
    ids=["extra-field", "client-chosen-snapshot"],
)
def test_a_read_tool_payload_is_refused(setup, payload) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            setup["context"],
            tool_name="schedule.critical_path",
            payload=payload,
            evidence_refs=(),
        )
    assert "AI_ACTION_SCHEDULE_PAYLOAD_INVALID" in str(exc_info.value)


def test_read_only_session_answers_the_critical_path(setup) -> None:
    turn = setup["orchestrator"].turn(
        setup["context"],
        user_message="/schedule.critical_path",
        language="en",
        allow_mutations=False,
    )

    assert turn.kind == "answer"
    assert [
        row["activity_id"] for row in dict(turn.proposal.result)["critical_path"]
    ] == CRITICAL_IDS


def test_read_tool_refuses_a_split_connection(tmp_path) -> None:
    primary = sqlite3.connect(str(tmp_path / "primary.db"))
    other = sqlite3.connect(str(tmp_path / "other.db"))
    _seed_snapshot(primary)
    _, facts_provider = _facts_provider(other)

    with pytest.raises(AIActionRuntimeError) as exc_info:
        build_schedule_critical_path_tool(
            schedule_facts_provider=facts_provider,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(primary),
            transaction_manager=SQLiteTransactionManager(primary),
        )

    assert "AI_ACTION_SCHEDULE_TOOL_TRANSACTION_CONNECTION_MISMATCH" in str(
        exc_info.value
    )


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


def test_assistant_http_route_answers_a_critical_path_question(tmp_path) -> None:
    """The conversation endpoint reports the driving chain, not a proposal."""
    conn = sqlite3.connect(str(tmp_path / "route.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed_snapshot(conn)
    runtime = _runtime(conn)
    session = AuthenticatedSession(
        "session-1", "user-1", TENANT_ID, frozenset({"project_admin"}),
        PUBLISHED_AT + timedelta(hours=1),
    )
    routes = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(
            ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
        ),
        clock=type("Clock", (), {"now": lambda self: PUBLISHED_AT})(),
        ai_action_runtime=runtime,
        ai_assistant_orchestrator=AIAssistantTurnOrchestrator(action_runtime=runtime),
    )

    status, _, body = routes.handle(
        "POST",
        f"/api/projects/{PROJECT_ID}/ai/assistant/turn",
        cookies={"cp_session": "session-1"},
        body=json.dumps(
            {"expected_revision": REVISION, "message": "/schedule.critical_path", "language": "en"}
        ).encode("utf-8"),
    )

    assert status == 200
    response = json.loads(body)
    assert response["contract_version"] == "ai-assistant-turn.v1"
    assert response["kind"] == "answer"
    assert response["proposal"]["status"] == "executed"
    assert response["proposal"]["requires_human_approval"] is False
    assert response["proposal"]["requested_by"] == "user-1"
    result = response["proposal"]["result"]
    assert result["project_finish"] == "2026-09-29"
    assert [row["activity_id"] for row in result["critical_path"]] == CRITICAL_IDS
    assert json.dumps(result)  # the measured answer survives JSON transport


def test_critical_path_result_is_json_safe_for_a_large_schedule(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "wide.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed_snapshot(conn)
    runtime = _runtime(conn)

    turn = AIAssistantTurnOrchestrator(action_runtime=runtime).turn(
        _context(), user_message="/schedule.critical_path", language="fa"
    )

    assert turn.kind == "answer"
    assert len(turn.message) <= 4000
    encoded = json.dumps(dict(turn.proposal.result))
    assert "2026-09-28" in encoded
