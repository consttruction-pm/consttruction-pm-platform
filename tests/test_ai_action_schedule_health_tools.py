"""Tests for the read-only AI tool that summarizes schedule health — capability 1 of the V1 roadmap."""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import AIActionPermissionGrant
from construction_pm.ai_action_read_tools import (
    BaselineVarianceReadDependencies,
    EarnedValueReadDependencies,
    ScheduleHealthReadDependencies,
    build_analyze_schedule_health_tool,
)
from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from test_ai_action_schedule_read_tools import (
    CRITICAL_IDS,
    PROJECT_ID,
    REVISION,
    SNAPSHOT_ID,
    _context,
    _facts_provider,
    _grants,
    _runtime,
    _seed_snapshot,
)

TOOL_NAME = "schedule.health_summary"


class _Stub:
    """A dependency surface that satisfies the tool's connection coherence."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.connection = conn


class _StubCompareApi:
    def __init__(self, conn: sqlite3.Connection, result: dict) -> None:
        self.connection = conn
        self._result = result
        self.calls: list[tuple] = []

    def compare(self, scope, baseline_id, *, expected_revision, auth_context):
        self.calls.append((baseline_id, expected_revision))
        return self._result


class _StubEvmApi:
    def __init__(self, conn: sqlite3.Connection, result: dict) -> None:
        self.connection = conn
        self._result = result
        self.calls: list[tuple] = []

    def get(self, scope, baseline_id, *, data_date, currency, auth_context):
        self.calls.append((baseline_id, data_date, currency))
        return self._result


def _composed_runtime(conn: sqlite3.Connection, *, compare_result, evm_result):
    transaction_manager = SQLiteTransactionManager(conn)
    _, facts_provider = _facts_provider(conn)
    compare_api = _StubCompareApi(conn, compare_result)
    evm_api = _StubEvmApi(conn, evm_result)
    baseline_variance = BaselineVarianceReadDependencies(
        baseline_update_api=compare_api,
        baseline_repository=_Stub(conn),
        baseline_activity_repository=_Stub(conn),
    )
    earned_value_read = EarnedValueReadDependencies(
        earned_value_read_api=evm_api,
        baseline_repository=_Stub(conn),
        baseline_activity_repository=_Stub(conn),
    )
    tools = {
        TOOL_NAME: build_analyze_schedule_health_tool(
            schedule_facts_provider=facts_provider,
            schedule_health=ScheduleHealthReadDependencies(
                earned_value_read=earned_value_read,
                baseline_variance=baseline_variance,
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=transaction_manager,
        )
    }
    return tools, compare_api, evm_api


def _fresh(tmp_path, name: str = "health.db") -> sqlite3.Connection:
    conn = sqlite3.connect(str(tmp_path / name))
    conn.execute("PRAGMA foreign_keys = ON")
    _seed_snapshot(conn)
    return conn


def test_health_summary_is_registered_as_an_unattended_read(tmp_path) -> None:
    conn = _fresh(tmp_path)
    runtime = _runtime(conn)
    definition = runtime.tools[TOOL_NAME]
    assert definition.requires_human_approval is False
    assert definition.action == "read"
    assert definition.resource_domain == "schedule"


def test_registry_omits_the_tool_without_a_published_schedule(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "empty.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    transaction_manager = SQLiteTransactionManager(conn)
    # A registry may not be empty, so a different read tool stands in; without a
    # schedule-facts provider the health summary must not appear.
    tools = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=transaction_manager,
        earned_value_read=EarnedValueReadDependencies(
            earned_value_read_api=_Stub(conn),
            baseline_repository=_Stub(conn),
            baseline_activity_repository=_Stub(conn),
        ),
    )
    names = {tool.tool_name for tool in tools}
    assert "evm.summary" in names
    assert TOOL_NAME not in names


def test_assistant_answers_schedule_health_in_one_turn(tmp_path) -> None:
    conn = _fresh(tmp_path)
    runtime = _runtime(conn)
    grants = (
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id="tenant-1",
            project_id=PROJECT_ID,
            project_revision_id=str(REVISION),
            resource_domain="schedule",
            operation="read",
            tool_name=TOOL_NAME,
        ),
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

    runtime_with_grant = _runtime(
        conn, grants=grants, tools=list(runtime.tools.values())
    )
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime_with_grant)
    turn = orchestrator.turn(_context(), user_message=f"/{TOOL_NAME}", language="en")

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["contract_version"] == "ai-schedule-health.v1"
    assert result["kind"] == "schedule_health"
    schedule = result["schedule"]
    assert schedule["status"] == "available"
    assert schedule["activity_count"] == 4
    assert schedule["critical_activity_count"] == len(CRITICAL_IDS)
    assert schedule["critical_path_activity_ids"] == CRITICAL_IDS
    assert schedule["project_finish"] == "2026-09-29"
    assert "total_float_min" in schedule and "total_float_max" in schedule
    provenance = result["provenance"]
    assert provenance["snapshot_id"] == SNAPSHOT_ID
    assert provenance["calculation_run_identity"]
    assert provenance["engine"] == "shared-scheduling-core"


def test_sections_without_a_composition_report_their_reason(tmp_path) -> None:
    conn = _fresh(tmp_path)
    runtime = _runtime(conn)
    definition = runtime.tools[TOOL_NAME]
    payload = definition.validate_payload({})
    definition.validate_scope(payload, _context())
    result = definition.execute(
        payload,
        type(
            "Proposal",
            (),
            {
                "tenant_id": "tenant-1",
                "project_id": PROJECT_ID,
                "project_revision_id": str(REVISION),
                "requested_by": "user-1",
            },
        )(),
        "idem-1",
        _context(),
    )
    assert result["variance"] == {
        "status": "unavailable",
        "reason": "AI_ACTION_SCHEDULE_HEALTH_VARIANCE_SERVICE_NOT_COMPOSED",
    }
    assert result["earned_value"] == {
        "status": "unavailable",
        "reason": "AI_ACTION_SCHEDULE_HEALTH_EVM_SERVICE_NOT_COMPOSED",
    }
    assert result["resources"] == {
        "status": "unavailable",
        "reason": "AI_ACTION_SCHEDULE_HEALTH_RESOURCE_SERVICE_NOT_COMPOSED",
    }


def test_a_half_populated_measurement_request_is_refused(tmp_path) -> None:
    conn = _fresh(tmp_path)
    runtime = _runtime(conn)
    definition = runtime.tools[TOOL_NAME]
    with pytest.raises(AIActionRuntimeError) as excinfo:
        definition.validate_payload({"baseline_id": "B-1"})
    assert str(excinfo.value) == "AI_ACTION_SCHEDULE_HEALTH_PAYLOAD_INVALID"


def test_baseline_sections_abstain_without_the_request(tmp_path) -> None:
    conn = _fresh(tmp_path)
    tools, compare_api, evm_api = _composed_runtime(
        conn,
        compare_result={"counts": {}},
        evm_result={},
    )
    definition = tools[TOOL_NAME]
    payload = definition.validate_payload({})
    definition.validate_scope(payload, _context())
    result = definition.execute(
        payload,
        type(
            "Proposal",
            (),
            {
                "tenant_id": "tenant-1",
                "project_id": PROJECT_ID,
                "project_revision_id": str(REVISION),
                "requested_by": "user-1",
            },
        )(),
        "idem-2",
        _context(),
    )
    assert result["variance"]["status"] == "insufficient_data"
    assert result["variance"]["reason"] == "AI_ACTION_SCHEDULE_HEALTH_BASELINE_REQUIRED"
    assert result["earned_value"]["status"] == "insufficient_data"
    assert compare_api.calls == []
    assert evm_api.calls == []


def test_baseline_sections_report_canonical_results_when_requested(tmp_path) -> None:
    conn = _fresh(tmp_path)
    tools, compare_api, evm_api = _composed_runtime(
        conn,
        compare_result={
            "variance_convention": "CURRENT_MINUS_BASELINE",
            "counts": {"added": 1, "changed": 2, "deleted": 0, "unchanged": 1, "total": 4},
        },
        evm_result={"cpi": Decimal("1.10"), "spi": Decimal("0.95")},
    )
    definition = tools[TOOL_NAME]
    payload = definition.validate_payload(
        {"baseline_id": "B-1", "currency": "USD", "data_date": "2026-09-30"}
    )
    definition.validate_scope(payload, _context())
    result = definition.execute(
        payload,
        type(
            "Proposal",
            (),
            {
                "tenant_id": "tenant-1",
                "project_id": PROJECT_ID,
                "project_revision_id": str(REVISION),
                "requested_by": "user-1",
            },
        )(),
        "idem-3",
        _context(),
    )
    variance = result["variance"]
    assert variance["status"] == "available"
    assert variance["baseline_id"] == "B-1"
    assert variance["variance_convention"] == "CURRENT_MINUS_BASELINE"
    assert variance["counts"]["changed"] == 2
    earned = result["earned_value"]
    assert earned["status"] == "available"
    assert earned["measurement"] == {"cpi": "1.10", "spi": "0.95"}
    assert result["provenance"]["data_date"] == "2026-09-30"
    assert result["provenance"]["baseline_id"] == "B-1"
    assert compare_api.calls == [("B-1", REVISION)]
    assert evm_api.calls == [("B-1", date(2026, 9, 30), "USD")]
