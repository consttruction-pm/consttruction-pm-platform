"""Tests for the field-event logging AI tool — the log_field_event capability."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_field_tools import (
    SUPPORTED_EVENT_TYPES,
    build_log_field_event_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.field_operations import (
    FieldOperation,
    FieldOperationService,
    FieldOperationType,
    SQLiteFieldOperationRepository,
)
from construction_pm.field_operations_api import FieldOperationAPI
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

TENANT_ID = "cubi-preview-tenant"
TOOL_NAME = "field.log_event"


class _Policy:
    def require(self, auth_context, permission) -> None:
        return None


def _api(connection: sqlite3.Connection) -> FieldOperationAPI:
    repository = SQLiteFieldOperationRepository(connection)
    return FieldOperationAPI(
        service=FieldOperationService(repository),
        repository=repository,
        authorization=_Policy(),  # type: ignore[arg-type]
    )


def _tool(connection: sqlite3.Connection):
    return build_log_field_event_tool(
        field_operations=_api(connection),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )


def test_the_tool_is_registered_as_an_approval_required_create() -> None:
    tool = _tool(sqlite3.connect(":memory:"))
    assert tool.tool_name == TOOL_NAME
    assert tool.action == "create"
    assert tool.resource_domain == "field"
    assert tool.requires_human_approval is True
    assert set(SUPPORTED_EVENT_TYPES) == {
        "daily_log", "inspection", "issue", "observation",
        "photo", "punch", "quality", "safety",
    }


def test_unsupported_semantics_are_refused_with_the_supported_list() -> None:
    tool = _tool(sqlite3.connect(":memory:"))
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "operation_type": "equipment_breakdown",
            "occurred_at": "2026-09-28T12:00:00+00:00",
            "payload": {"note": "boom"},
        })
    assert str(excinfo.value) == "AI_ACTION_FIELD_EVENT_TYPE_UNSUPPORTED"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "operation_type": "safety",
            "occurred_at": "2026-09-28T12:00:00",
            "payload": {"note": "no timezone"},
        })
    assert str(excinfo.value) == "AI_ACTION_FIELD_EVENT_DATE_INVALID"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "operation_type": "safety",
            "occurred_at": "2026-09-28T12:00:00+00:00",
            "payload": {},
        })
    assert str(excinfo.value) == "AI_ACTION_FIELD_EVENT_EVIDENCE_REQUIRED"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "operation_type": "safety",
            "occurred_at": "2026-09-28T12:00:00+00:00",
            "payload": {"note": {"nested": "object"}},
        })
    assert str(excinfo.value) == "AI_ACTION_FIELD_EVENT_EVIDENCE_INVALID"


def test_the_sqlite_repository_persists_and_reads_back() -> None:
    path = sqlite3.connect(":memory:")
    repository = SQLiteFieldOperationRepository(path)
    service = FieldOperationService(repository)
    operation = FieldOperation(
        tenant_id="tenant-1",
        project_id="project-1",
        operation_id="fo-1",
        revision=0,
        operation_type=FieldOperationType.SAFETY,
        occurred_at="2026-09-28T12:00:00+00:00",
        actor_id="user-1",
        payload={"note": "guard rail missing"},
        location_ref="site-a",
    )
    stored = service.upsert(operation, expected_revision=0, idempotency_key="k-1")
    assert stored.operation_id == "fo-1"
    read_back = repository.get("tenant-1", "project-1", "fo-1")
    assert read_back is not None
    assert read_back.operation_type is FieldOperationType.SAFETY
    assert read_back.payload == {"note": "guard rail missing"}
    assert read_back.location_ref == "site-a"
    # The same idempotency key with the same facts returns the stored record;
    # with different facts it refuses to reuse the key.
    again = service.upsert(operation, expected_revision=0, idempotency_key="k-1")
    assert again.operation_id == "fo-1"
    conflicting = FieldOperation(
        tenant_id="tenant-1",
        project_id="project-1",
        operation_id="fo-2",
        revision=0,
        operation_type=FieldOperationType.SAFETY,
        occurred_at="2026-09-28T12:00:00+00:00",
        actor_id="user-1",
        payload={"note": "different"},
    )
    with pytest.raises(Exception) as excinfo:
        service.upsert(conflicting, expected_revision=0, idempotency_key="k-1")
    assert "IDEMPOTENCY" in str(excinfo.value)


def test_a_field_event_runs_through_the_real_assistant_journey(tmp_path) -> None:
    """Prepare -> approve -> execute -> read back, over the real composition.

    The roadmap capability log_field_event is exactly this: a validated,
    approval-gated field event persisted through the canonical service and read
    back in the same journey.
    """
    import os

    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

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
                resource_domain="field",
                operation="create",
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
        message = (
            f"/{TOOL_NAME} " + json.dumps({
                "operation_type": "issue",
                "occurred_at": "2026-11-03T09:30:00+00:00",
                "payload": {
                    "subject": "Tower crane hydraulic leak",
                    "severity": "high",
                    "evidence": "photo-1042",
                },
                "location_ref": "site-a",
            })
        )
        turn = orchestrator.turn(context, user_message=message, language="en")
        assert turn.kind == "action_proposal", turn
        assert turn.proposal is not None, turn
        approved = action_runtime.decide(
            context, turn.proposal.proposal.proposal_id, approved=True
        )
        assert approved.status == "approved"
        executed = action_runtime.execute(context, turn.proposal.proposal.proposal_id)
        assert executed.status == "executed"
        result = dict(executed.result or {})
        assert result["contract_version"] == "ai-field-event.v1"
        assert result["kind"] == "field_event_logged"
        assert result["event"]["operation_type"] == "issue"
        assert result["event"]["payload"]["subject"] == "Tower crane hydraulic leak"
        assert result["read_back"]["operation_id"] == result["event"]["operation_id"]
        assert result["read_back"]["location_ref"] == "site-a"
        assert result["provenance"]["service_contract"] == "field-operation.v1"

        # The record is durable: a fresh connection reads the same event back.
        fresh = SQLiteFieldOperationRepository(
            sqlite3.connect(str(tmp_path / "preview.sqlite3"))
        )
        stored = fresh.get(TENANT_ID, project_id, result["event"]["operation_id"])
        assert stored is not None
        assert stored.payload["severity"] == "high"
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()
