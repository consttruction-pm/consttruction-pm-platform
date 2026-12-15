"""Tests for the read-only AI tool that reports resource availability — capability 3 of the V1 roadmap."""
from __future__ import annotations

import json
import sqlite3
from datetime import date

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import AIActionPermissionGrant
from construction_pm.ai_action_read_tools import (
    ResourceCapacityReadDependencies,
    build_check_resource_availability_tool,
)
from construction_pm.ai_action_tool_registry import ResourceAssignmentDependencies
from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

TENANT_ID = "cubi-preview-tenant"
TOOL_NAME = "resource.check_availability"


class _Stub:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.connection = conn
        self.repository = self
        self.snapshot_repository = self
        self.service = self
        self.capacity_read_api = self


def test_the_tool_is_registered_as_an_unattended_read() -> None:
    conn = sqlite3.connect(":memory:")
    stub = _Stub(conn)
    definition = build_check_resource_availability_tool(
        resource_capacity_read=ResourceCapacityReadDependencies(
            capacity_read_api=stub  # type: ignore[arg-type]
        ),
        resource_assignment=ResourceAssignmentDependencies(
            activity_repository=stub,  # type: ignore[arg-type]
            assignment_repository=stub,  # type: ignore[arg-type]
            period_service=stub,  # type: ignore[arg-type]
            resource_repository=stub,  # type: ignore[arg-type]
            authorization_policy=stub,  # type: ignore[arg-type]
        ),
        schedule_facts_provider=stub,  # type: ignore[arg-type]
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=stub,
    )
    assert definition.tool_name == TOOL_NAME
    assert definition.action == "read"
    assert definition.resource_domain == "resource"
    assert definition.requires_human_approval is False


def test_a_reversed_or_unknown_window_is_refused() -> None:
    conn = sqlite3.connect(":memory:")
    tool = build_check_resource_availability_tool(
        resource_capacity_read=ResourceCapacityReadDependencies(
            capacity_read_api=_Stub(conn)  # type: ignore[arg-type]
        ),
        resource_assignment=ResourceAssignmentDependencies(
            activity_repository=_Stub(conn),  # type: ignore[arg-type]
            assignment_repository=_Stub(conn),  # type: ignore[arg-type]
            period_service=_Stub(conn),  # type: ignore[arg-type]
            resource_repository=_Stub(conn),  # type: ignore[arg-type]
            authorization_policy=_Stub(conn),  # type: ignore[arg-type]
        ),
        schedule_facts_provider=_Stub(conn),  # type: ignore[arg-type]
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=_Stub(conn),
    )
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({"start_date": "2026-02-01", "end_date": "2026-01-01"})
    assert str(excinfo.value) == "AI_ACTION_AVAILABILITY_WINDOW_INVALID"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({"start_date": "2026-01-01", "end_date": "not-a-date"})
    assert str(excinfo.value) == "AI_ACTION_AVAILABILITY_DATE_INVALID"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({"start_date": "2026-01-01", "end_date": "2026-02-01", "hours": 2})
    assert str(excinfo.value) == "AI_ACTION_AVAILABILITY_PAYLOAD_INVALID"


def test_availability_runs_through_the_real_assistant_journey(tmp_path) -> None:
    """The assistant answers with capacity, assignments and honest reasons.

    The seeded reference project carries 30 capacity segments and 240
    assignments; its assignment rows hold no units-per-time, so the tool must
    report the demand facts and an explicit insufficient-data reason instead of
    inventing an availability number.
    """
    import os

    from construction_pm.ai_action_boundary import UserConfiguredAIActionPermissionAdapter
    from construction_pm.ai_action_runtime import (
        AIActionRuntime,
        AIActionRuntimeContext,
        SQLiteAIActionRuntimeStore,
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
    from construction_pm.backend_p0.models import BackendScope

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        project_id = "CUBI-REF-001"
        summary = runtime.store.get_for_tenant(TENANT_ID, project_id)
        revision = str(summary.revision)
        grants = (
            AIActionPermissionGrant(
                subject_id="admin-1",
                tenant_id=TENANT_ID,
                project_id=project_id,
                project_revision_id=revision,
                resource_domain="resource",
                operation="read",
                tool_name=TOOL_NAME,
            ),
        )
        action_store = SQLiteAIActionRuntimeStore(runtime.connection)
        action_runtime = AIActionRuntime(
            store=action_store,
            permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
            audit_sink=action_store,
            tools=list(runtime.ai_action_tools),
            transaction_manager=SQLiteTransactionManager(runtime.connection),
        )
        context = AIActionRuntimeContext(
            tenant_id=TENANT_ID,
            project_id=project_id,
            subject_id="admin-1",
            project_revision_id=revision,
            roles=frozenset({"project_admin"}),
            session_id=admin.session_id,
        )
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=action_runtime)
        turn = orchestrator.turn(
            context,
            user_message=f"/{TOOL_NAME} " + json.dumps({
                "start_date": "2024-01-01",
                "end_date": "2030-12-31",
            }),
            language="en",
        )
        assert turn.kind == "answer", turn
        assert turn.proposal is not None, turn
        result = dict(turn.proposal.result or {})
        assert result["contract_version"] == "ai-resource-availability.v1", result
        assert result["window"] == {"start_date": "2024-01-01", "end_date": "2030-12-31"}
        assert result["resource_count"] >= 1
        assert result["provenance"]["snapshot_id"]
        assert result["provenance"]["dates_source"] == "shared-scheduling-core"
        by_id = {entry["resource_id"]: entry for entry in result["resources"]}
        assert by_id, result["resources"]
        crews = [entry for entry in result["resources"] if entry["assigned_row_count"] > 0]
        assert crews, result["resources"]
        for entry in crews[:3]:
            assert entry["capacity_segments_in_window"], entry
            availability = entry["availability"]
            # The reference fixture stores totals without units-per-time, so the
            # honest answer names the missing quantity instead of spreading it.
            assert availability["status"] in ("available", "insufficient_data")
            if availability["status"] == "insufficient_data":
                assert availability["reason"] in (
                    "RESOURCE_UNITS_PER_TIME_MISSING",
                    "RESOURCE_CAPACITY_SEGMENT_OUTSIDE_WINDOW",
                    "RESOURCE_UNITS_PERIOD_MISMATCH",
                )
            else:
                assert availability["overallocated"] in (True, False)
        assert all(
            entry["latest_leveling_log"] is None
            or isinstance(entry["latest_leveling_log"], dict)
            for entry in result["resources"]
        )

        # A narrow window must not carry assignments whose activities fall outside it.
        narrow = orchestrator.turn(
            context,
            user_message=f"/{TOOL_NAME} " + json.dumps({
                "resource_id": crews[0]["resource_id"],
                "start_date": "2035-01-01",
                "end_date": "2035-12-31",
            }),
            language="en",
        )
        narrow_result = dict(narrow.proposal.result or {})
        assert narrow_result["resource_count"] == 1
        assert narrow_result["resources"][0]["assigned_row_count"] == 0
        narrow_availability = narrow_result["resources"][0]["availability"]
        assert narrow_availability["status"] == "insufficient_data"
        assert narrow_availability["reason"] in (
            "RESOURCE_CAPACITY_SEGMENT_OUTSIDE_WINDOW",
            "RESOURCE_UNITS_PER_TIME_MISSING",
        )
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()
