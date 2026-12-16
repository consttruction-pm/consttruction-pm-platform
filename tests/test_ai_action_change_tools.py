"""Tests for the change-request drafting AI tool — the draft_change_request capability."""
from __future__ import annotations

import json
import sqlite3

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_change_tools import (
    REQUIRED_DRAFT_FIELDS,
    SUPPORTED_CLAIM_TYPES,
    build_draft_change_request_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.change_claim_api import ChangeClaimAPI
from construction_pm.change_claims import (
    ChangeClaim,
    ChangeClaimService,
    ChangeClaimStatus,
    ChangeClaimType,
    SQLiteChangeClaimRepository,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

TENANT_ID = "cubi-preview-tenant"
TOOL_NAME = "change.draft_request"


class _Policy:
    def require(self, auth_context, permission) -> None:
        return None


def _api(connection: sqlite3.Connection) -> ChangeClaimAPI:
    repository = SQLiteChangeClaimRepository(connection)
    return ChangeClaimAPI(
        service=ChangeClaimService(repository),
        repository=repository,
        authorization=_Policy(),  # type: ignore[arg-type]
    )


def _tool(connection: sqlite3.Connection):
    return build_draft_change_request_tool(
        change_claims=_api(connection),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )


def test_the_tool_is_registered_as_an_approval_required_create() -> None:
    tool = _tool(sqlite3.connect(":memory:"))
    assert tool.tool_name == TOOL_NAME
    assert tool.action == "create"
    assert tool.resource_domain == "change"
    assert tool.requires_human_approval is True
    assert set(SUPPORTED_CLAIM_TYPES) == {"change", "variation", "notice", "claim"}
    assert set(REQUIRED_DRAFT_FIELDS) == {"reason", "impact", "source_revision"}


def test_unsupported_semantics_are_refused_with_the_supported_list() -> None:
    tool = _tool(sqlite3.connect(":memory:"))
    body = {
        "reason": "rebar price movement",
        "impact": {"cost_delta": 12000},
        "source_revision": "rev-7",
    }
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "resource_id": "cr-1",
            "resource_type": "rfi",
            "occurred_at": "2026-10-12T09:00:00+00:00",
            "payload": body,
        })
    assert str(excinfo.value) == "AI_ACTION_CHANGE_DRAFT_TYPE_UNSUPPORTED"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "resource_id": "cr-1",
            "resource_type": "claim",
            "status": "approved",
            "occurred_at": "2026-10-12T09:00:00+00:00",
            "payload": body,
        })
    assert str(excinfo.value) == "AI_ACTION_CHANGE_DRAFT_STATUS_UNSUPPORTED"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "resource_id": "cr-1",
            "resource_type": "claim",
            "occurred_at": "2026-10-12T09:00:00",
            "payload": body,
        })
    assert str(excinfo.value) == "AI_ACTION_CHANGE_DRAFT_DATE_INVALID"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "resource_id": "cr-1",
            "resource_type": "claim",
            "occurred_at": "2026-10-12T09:00:00+00:00",
            "payload": {"reason": "only a reason"},
        })
    assert str(excinfo.value) == "AI_ACTION_CHANGE_DRAFT_FIELDS_MISSING:impact,source_revision"
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({
            "resource_id": "cr-1",
            "resource_type": "claim",
            "occurred_at": "2026-10-12T09:00:00+00:00",
            "payload": body,
            "evidence_refs": ["ok", 7],
        })
    assert str(excinfo.value) == "AI_ACTION_CHANGE_DRAFT_EVIDENCE_INVALID"


def test_the_sqlite_repository_persists_and_reads_back() -> None:
    connection = sqlite3.connect(":memory:")
    repository = SQLiteChangeClaimRepository(connection)
    service = ChangeClaimService(repository)
    claim = ChangeClaim(
        tenant_id="tenant-1",
        project_id="project-1",
        resource_id="cr-1",
        revision=0,
        resource_type=ChangeClaimType.VARIATION,
        status=ChangeClaimStatus.DRAFT,
        actor_id="user-1",
        occurred_at="2026-10-12T09:00:00+00:00",
        payload={"reason": "rebar price movement", "impact": {"cost_delta": 12000}, "source_revision": "rev-7"},
        evidence_refs=("quote-42",),
        contract_version="1.0",
    )
    stored = service.upsert(claim, expected_revision=0, idempotency_key="k-1")
    assert stored.resource_id == "cr-1"
    read_back = repository.get("tenant-1", "project-1", "cr-1")
    assert read_back is not None
    assert read_back.resource_type is ChangeClaimType.VARIATION
    assert read_back.status is ChangeClaimStatus.DRAFT
    assert read_back.payload["source_revision"] == "rev-7"
    assert read_back.evidence_refs == ("quote-42",)
    # The same idempotency key with the same facts returns the stored record;
    # with different facts it refuses to reuse the key.
    again = service.upsert(claim, expected_revision=0, idempotency_key="k-1")
    assert again.resource_id == "cr-1"
    conflicting = ChangeClaim(
        tenant_id="tenant-1",
        project_id="project-1",
        resource_id="cr-2",
        revision=0,
        resource_type=ChangeClaimType.CLAIM,
        status=ChangeClaimStatus.DRAFT,
        actor_id="user-1",
        occurred_at="2026-10-12T09:00:00+00:00",
        payload={"reason": "different", "impact": 1, "source_revision": "rev-8"},
        evidence_refs=(),
        contract_version="1.0",
    )
    with pytest.raises(Exception) as excinfo:
        service.upsert(conflicting, expected_revision=0, idempotency_key="k-1")
    assert "IDEMPOTENCY" in str(excinfo.value)


def test_a_change_draft_runs_through_the_real_assistant_journey(tmp_path) -> None:
    """Prepare -> approve -> execute -> read back, over the real composition.

    The roadmap capability draft_change_request is exactly this: a typed,
    approval-gated change-request draft persisted through the canonical
    change/claim API and read back in the same journey.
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
                resource_domain="change",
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
                "resource_id": "cr-1001",
                "resource_type": "variation",
                "occurred_at": "2026-11-03T09:30:00+00:00",
                "payload": {
                    "reason": "Tower crane hire extended by 3 weeks",
                    "impact": {"schedule_days": 21, "cost_delta": 48000},
                    "source_revision": "rev-12",
                },
                "evidence_refs": ["quote-77", "meeting-minutes-2026-11-02"],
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
        assert result["contract_version"] == "ai-change-draft.v1"
        assert result["kind"] == "change_request_drafted"
        assert result["draft"]["resource_type"] == "variation"
        assert result["draft"]["status"] == "draft"
        assert result["draft"]["payload"]["source_revision"] == "rev-12"
        assert result["read_back"]["resource_id"] == result["draft"]["resource_id"]
        assert result["provenance"]["service_contract"] == "p0-change-claim.v1"
        assert result["provenance"]["status"] == "draft"

        # The record is durable: a fresh connection reads the same draft back.
        fresh = SQLiteChangeClaimRepository(
            sqlite3.connect(str(tmp_path / "preview.sqlite3"))
        )
        stored = fresh.get(TENANT_ID, project_id, "cr-1001")
        assert stored is not None
        assert stored.status is ChangeClaimStatus.DRAFT
        assert stored.payload["reason"] == "Tower crane hire extended by 3 weeks"
        assert stored.evidence_refs == ("quote-77", "meeting-minutes-2026-11-02")
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()
