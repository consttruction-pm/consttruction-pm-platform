"""Tests for the read-only AI tool that reports baseline variance — Stage 1.5."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_read_tools import (
    BaselineVarianceReadDependencies,
    build_baseline_variance_tool,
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
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_repository import P6Baseline, SQLiteP6BaselineRepository
from construction_pm.p6_baseline_update import P6BaselineUpdateService
from construction_pm.p6_baseline_update import (
    BASELINE_COMPARISON_STATUS_ADDED,
    BASELINE_COMPARISON_STATUS_CHANGED,
    BASELINE_COMPARISON_STATUS_DELETED,
)
from construction_pm.p6_baseline_update_api import P6BaselineUpdateAPI
from construction_pm.p6_current_activity_value_repository import (
    P6CurrentActivityApplicationService,
    SQLiteP6CurrentActivityRepository,
)

TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
SCOPE = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
BASELINE_ID = "B-1"
NOW = datetime(2026, 11, 7, 12, 0, tzinfo=timezone.utc)

# Baseline B-1 holds A (2-6 Nov, 1000) and B (9-13 Nov, 500). The stored current
# state moved A two days later and 200 dearer, dropped B entirely and added C.
# Under CURRENT_MINUS_BASELINE that is one changed, one deleted and one added row.
VARIANCE = {
    "A": (BASELINE_COMPARISON_STATUS_CHANGED, 2, 2, "200"),
    "B": (BASELINE_COMPARISON_STATUS_DELETED, None, None, None),
    "C": (BASELINE_COMPARISON_STATUS_ADDED, None, None, None),
}


def _seed(conn: sqlite3.Connection, current=None) -> None:
    SQLiteP6BaselineRepository(conn).upsert(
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
    rows = (
        (
            _current("A", date(2026, 11, 4), date(2026, 11, 8), "1200"),
            _current("C", date(2026, 11, 20), date(2026, 11, 22), "300"),
        )
        if current is None
        else current
    )
    if rows:
        SQLiteP6CurrentActivityRepository(conn).save_many(rows)
    conn.commit()


def _current(
    activity_id: str,
    start: date,
    finish: date,
    budget: str,
    technique: str = "ACTIVITY_PERCENT_COMPLETE",
):
    from construction_pm.p6_current_activity_value_repository import (
        P6CurrentActivityValue,
    )

    return P6CurrentActivityValue(
        scope=SCOPE,
        activity_id=activity_id,
        planned_start=start,
        planned_finish=finish,
        budgeted_cost=Decimal(budget),
        currency="USD",
        wbs_id="WBS-1",
        earned_value_technique=technique,
    )


def _dependencies(
    conn: sqlite3.Connection, transaction_manager: SQLiteTransactionManager
) -> BaselineVarianceReadDependencies:
    current_service = P6CurrentActivityApplicationService(
        SQLiteP6CurrentActivityRepository(conn), transaction_manager
    )
    return BaselineVarianceReadDependencies(
        baseline_update_api=P6BaselineUpdateAPI(
            P6BaselineUpdateService(
                repository=SQLiteP6BaselineActivityRepository(conn),
                transaction_manager=transaction_manager,
                baseline_repository=SQLiteP6BaselineRepository(conn),
                current_source=current_service,
            ),
            default_project_policy(),
        ),
        baseline_repository=SQLiteP6BaselineRepository(conn),
        baseline_activity_repository=SQLiteP6BaselineActivityRepository(conn),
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
    if not include_read:
        return ()
    return (
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="baselines",
            operation="read",
            tool_name="baseline.variance",
        ),
    )


def _runtime(
    conn: sqlite3.Connection, *, grants=None, dependencies=None, transaction_manager=None
):
    transaction_manager = transaction_manager or SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    tools = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=transaction_manager,
        # A write tool belongs in this deployment too, so the read-only session
        # test proves the gate refuses a mutation rather than an unknown command.
        activity_api=P6ActivityMasterAPI(
            SQLiteActivityMasterRepository(conn), default_project_policy()
        ),
        baseline_variance=(
            _dependencies(conn, transaction_manager)
            if dependencies is None
            else dependencies
        ),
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
    conn = sqlite3.connect(str(tmp_path / "variance.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn)
    return {
        "conn": conn,
        "runtime": runtime,
        "context": _context(),
        "orchestrator": AIAssistantTurnOrchestrator(action_runtime=runtime),
    }


def _payload(**overrides) -> dict:
    payload = {"baseline_id": BASELINE_ID}
    payload.update(overrides)
    return payload


def _rows(result: dict) -> dict:
    return {row["activity_id"]: row for row in result["rows"]}


def test_baseline_variance_is_registered_as_an_unattended_read(setup) -> None:
    definition = setup["runtime"].tools["baseline.variance"]
    assert definition.requires_human_approval is False
    assert definition.action == "read"
    assert definition.resource_domain == "baselines"


def test_assistant_answers_baseline_variance_in_one_turn(setup) -> None:
    turn = setup["orchestrator"].turn(
        setup["context"],
        user_message=f"/baseline.variance {json.dumps(_payload())}",
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["contract_version"] == "p6-baseline-update-api.v1"
    assert result["kind"] == "p6_baseline_compare"
    assert result["baseline_id"] == BASELINE_ID
    assert result["variance_convention"] == "CURRENT_MINUS_BASELINE"
    assert result["counts"] == {
        "added": 1, "changed": 1, "deleted": 1, "unchanged": 0, "total": 3,
    }
    rows = _rows(result)
    assert set(rows) == {"A", "B", "C"}
    for activity_id, (status, start_days, finish_days, budget) in VARIANCE.items():
        row = rows[activity_id]
        assert row["status"] == status, activity_id
        assert row["start_variance_days"] == start_days, activity_id
        assert row["finish_variance_days"] == finish_days, activity_id
        assert row["budget_variance"] == budget, activity_id
    assert rows["A"]["baseline"]["budgeted_cost"] == "1000"
    assert rows["A"]["current"]["budgeted_cost"] == "1200"
    assert "variance_convention" in turn.message


def test_a_one_sided_difference_is_never_reported_as_zero_variance(setup) -> None:
    """B is gone and C is new: neither may be measured as a zero-day shift."""
    result = dict(
        setup["orchestrator"]
        .turn(
            setup["context"],
            user_message=f"/baseline.variance {json.dumps(_payload())}",
            language="en",
        )
        .proposal.result
    )
    rows = _rows(result)

    for activity_id in ("B", "C"):
        assert rows[activity_id]["start_variance_days"] is None, activity_id
        assert rows[activity_id]["finish_variance_days"] is None, activity_id
        assert rows[activity_id]["budget_variance"] is None, activity_id


def test_an_unchanged_baseline_reads_as_zero_variance(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "same.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(
        conn,
        current=(
            _current("A", date(2026, 11, 2), date(2026, 11, 6), "1000"),
            _current("B", date(2026, 11, 9), date(2026, 11, 13), "500", "ZERO_HUNDRED"),
        ),
    )
    runtime = _runtime(conn)

    turn = AIAssistantTurnOrchestrator(action_runtime=runtime).turn(
        _context(),
        user_message=f"/baseline.variance {json.dumps(_payload())}",
        language="en",
    )

    result = dict(turn.proposal.result)
    assert result["counts"] == {
        "added": 0, "changed": 0, "deleted": 0, "unchanged": 2, "total": 2,
    }
    rows = _rows(result)
    assert rows["A"]["start_variance_days"] == 0
    assert rows["B"]["finish_variance_days"] == 0
    assert Decimal(str(rows["B"]["budget_variance"])) == 0


def test_activity_filter_reaches_the_measurement(setup) -> None:
    turn = setup["orchestrator"].turn(
        setup["context"],
        user_message=f"/baseline.variance {json.dumps(_payload(activity_ids=['A']))}",
        language="en",
    )

    result = dict(turn.proposal.result)
    assert [row["activity_id"] for row in result["rows"]] == ["A"]


def test_variance_is_audited_and_cannot_be_replayed(setup) -> None:
    proposal_id = setup["orchestrator"].turn(
        setup["context"],
        user_message=f"/baseline.variance {json.dumps(_payload())}",
        language="en",
    ).proposal.proposal.proposal_id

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
    _seed(conn)
    runtime = _runtime(conn, grants=())

    with pytest.raises(AIActionRuntimeError) as exc_info:
        runtime.propose(
            _context(), tool_name="baseline.variance", payload=_payload(), evidence_refs=()
        )

    assert "AI_TOOL_NOT_PERMITTED" in str(exc_info.value)
    assert conn.execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0] == 0


def test_missing_baseline_is_refused_before_any_record_exists(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            setup["context"],
            tool_name="baseline.variance",
            payload=_payload(baseline_id="B-MISSING"),
            evidence_refs=(),
        )

    assert "AI_ACTION_BASELINE_NOT_FOUND:B-MISSING" in str(exc_info.value)
    assert (
        setup["conn"].execute("SELECT COUNT(*) FROM ai_action_proposals").fetchone()[0] == 0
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
            tool_name="baseline.variance",
            payload=_payload(baseline_id="B-EMPTY"),
            evidence_refs=(),
        )

    assert "AI_ACTION_BASELINE_ACTIVITIES_EMPTY:B-EMPTY" in str(exc_info.value)


@pytest.mark.parametrize(
    "payload,code",
    [
        ({}, "AI_ACTION_BASELINE_PAYLOAD_INVALID"),
        ({"baseline_id": BASELINE_ID, "unknown": "x"}, "AI_ACTION_BASELINE_PAYLOAD_INVALID"),
        ({"baseline_id": "  "}, "AI_ACTION_BASELINE_ID_INVALID"),
        ({"baseline_id": BASELINE_ID, "activity_ids": []}, "AI_ACTION_BASELINE_ACTIVITY_IDS_INVALID"),
        (
            {"baseline_id": BASELINE_ID, "activity_ids": ["A", 7]},
            "AI_ACTION_BASELINE_ACTIVITY_IDS_INVALID",
        ),
    ],
    ids=["missing", "unknown-field", "blank-id", "empty-filter", "non-string-filter"],
)
def test_invalid_payloads_are_refused(setup, payload, code) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["runtime"].propose(
            setup["context"], tool_name="baseline.variance", payload=payload, evidence_refs=()
        )
    assert code in str(exc_info.value)


def test_read_only_session_answers_and_still_blocks_a_write(setup) -> None:
    answer = setup["orchestrator"].turn(
        setup["context"],
        user_message=f"/baseline.variance {json.dumps(_payload())}",
        language="en",
        allow_mutations=False,
    )
    refusal = setup["orchestrator"].turn(
        setup["context"],
        user_message='/activity.create {"activity_id": "X", "name": "Work"}',
        language="en",
        allow_mutations=False,
    )

    assert answer.kind == "answer"
    assert refusal.kind == "clarification"
    assert "Mutations not allowed" in refusal.message


def test_read_tool_refuses_a_split_connection(tmp_path) -> None:
    primary = sqlite3.connect(str(tmp_path / "primary.db"))
    other = sqlite3.connect(str(tmp_path / "other.db"))
    _seed(primary)
    transaction_manager = SQLiteTransactionManager(primary)

    with pytest.raises(AIActionRuntimeError) as exc_info:
        build_baseline_variance_tool(
            baseline_variance=BaselineVarianceReadDependencies(
                baseline_update_api=P6BaselineUpdateAPI(
                    P6BaselineUpdateService(
                        repository=SQLiteP6BaselineActivityRepository(primary),
                        transaction_manager=transaction_manager,
                        baseline_repository=SQLiteP6BaselineRepository(primary),
                        current_source=P6CurrentActivityApplicationService(
                            SQLiteP6CurrentActivityRepository(primary), transaction_manager
                        ),
                    ),
                    default_project_policy(),
                ),
                baseline_repository=SQLiteP6BaselineRepository(primary),
                baseline_activity_repository=SQLiteP6BaselineActivityRepository(other),
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(primary),
            transaction_manager=transaction_manager,
        )

    assert "AI_ACTION_BASELINE_TOOL_TRANSACTION_CONNECTION_MISMATCH" in str(exc_info.value)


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


def test_assistant_http_route_answers_a_variance_question(tmp_path) -> None:
    """The conversation endpoint measures drift against the stored baseline."""
    conn = sqlite3.connect(str(tmp_path / "route.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed(conn)
    runtime = _runtime(conn)
    session = AuthenticatedSession(
        "session-1", "user-1", TENANT_ID, frozenset({"project_admin"}),
        NOW + timedelta(hours=1),
    )
    routes = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(
            ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
        ),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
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
                "message": f"/baseline.variance {json.dumps(_payload())}",
                "language": "fa",
            }
        ).encode("utf-8"),
    )

    assert status == 200
    response = json.loads(body)
    assert response["kind"] == "answer"
    assert response["proposal"]["status"] == "executed"
    assert response["proposal"]["requires_human_approval"] is False
    assert response["proposal"]["requested_by"] == "user-1"
    result = response["proposal"]["result"]
    assert result["counts"] == {
        "added": 1, "changed": 1, "deleted": 1, "unchanged": 0, "total": 3,
    }
    assert _rows(result)["A"]["finish_variance_days"] == 2
