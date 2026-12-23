"""Tests for the central audit history assistant capability (#2125 §4 ``audit.read``).

The tool is the assistant's read over the canonical append-only central audit register
(``cubi_audit_event``) through ``CentralAuditAPI.list_project`` -- the same object the
``GET /api/projects/{id}/audit`` route serves. The point of the suite is that history
cannot be invented, smuggled in from another project or tenant, or widened into a write:
scope comes from the session, permission from ``project.read``, the page is bounded and
truncation is named rather than hidden.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_audit_tools import (
    AUDIT_REGISTER,
    AUDIT_TOOL_CONTRACT_VERSION,
    AUDIT_TOOL_NAMES,
    DEFAULT_AUDIT_LIMIT,
    MAX_AUDIT_LIMIT,
    AuditToolDependencies,
    build_audit_tools,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.central_audit import (
    CentralAuditAPI,
    CentralAuditEvent,
    SQLiteCentralAuditStore,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT_ID = "t-audit"
PROJECT_ID = "p-audit"
PREVIEW_TENANT_ID = "cubi-preview-tenant"
PREVIEW_PROJECT_ID = "CUBI-REF-001"
NOW = datetime(2026, 12, 20, 11, 0, tzinfo=timezone.utc)


class _Unit:
    def __init__(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.store = SQLiteCentralAuditStore(self.connection)
        self.api = CentralAuditAPI(self.store, default_project_policy())
        self.dependencies = AuditToolDependencies(
            central_audit_api=self.api,
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
        self.tools = {
            tool.tool_name: tool
            for tool in build_audit_tools(
                dependencies=self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(
                    self.connection
                ),
                transaction_manager=SQLiteTransactionManager(self.connection),
            )
        }

    def seed(
        self,
        action: str,
        *,
        tenant_id: str = TENANT_ID,
        project_id: str = PROJECT_ID,
        actor: str = "audit-actor-1",
        entity_kind: str = "activity",
        entity_id: str | None = "A-100",
        detail: dict | None = None,
        occurred_at: datetime = NOW,
    ) -> CentralAuditEvent:
        return self.store.append(
            CentralAuditEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor,
                action=action,
                entity_kind=entity_kind,
                entity_id=entity_id,
                detail=detail or {},
                occurred_at=occurred_at,
            )
        )

    def answer(
        self,
        payload: dict,
        context: AIActionRuntimeContext | None = None,
    ) -> dict:
        ctx = context or _context()
        tool = self.tools["audit.read"]
        validated = dict(tool.validate_payload(payload))
        tool.validate_scope(validated, ctx)
        return dict(
            tool.execute(validated, _proposal(tool, ctx), "idem-1", ctx)
        )

    def refuse(
        self,
        payload: dict,
        code: str,
        context: AIActionRuntimeContext | None = None,
    ) -> None:
        with pytest.raises(AIActionRuntimeError) as refused:
            self.answer(payload, context)
        assert str(refused.value) == code or str(refused.value).startswith(code + ":"), (
            str(refused.value),
            code,
        )

    def close(self) -> None:
        self.connection.close()


def _context(
    *,
    tenant_id: str = TENANT_ID,
    project_id: str = PROJECT_ID,
    project_revision_id: str = "7",
    roles: frozenset[str] = frozenset({"project_admin"}),
    subject_id: str = "audit-user-1",
    account_type: str = "",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=tenant_id,
        project_id=project_id,
        subject_id=subject_id,
        project_revision_id=project_revision_id,
        roles=roles,
        account_type=account_type,
    )


def _proposal(tool: object, context: AIActionRuntimeContext, **changes) -> AIActionProposal:
    values = dict(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-1",
        tool_name=tool.tool_name,  # type: ignore[attr-defined]
        action=tool.action,  # type: ignore[attr-defined]
        requires_human_approval=tool.requires_human_approval,  # type: ignore[attr-defined]
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,  # type: ignore[attr-defined]
    )
    values.update(changes)
    proposal = AIActionProposal(**values)
    proposal.validate()
    return proposal


def test_audit_read_is_a_read_on_the_project_read_grant() -> None:
    unit = _Unit()
    try:
        assert set(unit.tools) == set(AUDIT_TOOL_NAMES) == {"audit.read"}
        tool = unit.tools["audit.read"]
        tool.validate()
        assert tool.action == "read"
        assert tool.resource_domain == "audit"
        assert tool.requires_human_approval is False
        assert canonical_permission_for("audit.read") == "project.read"
        assert len(tool.description) <= 500
        assert tool.input_schema.get("additionalProperties") is False
    finally:
        unit.close()


def test_the_gateway_registers_audit_read_as_a_host_discoverable_read() -> None:
    unit = _Unit()
    try:
        registered = register_tools_as_capabilities(
            CapabilityRegistry(), (unit.tools["audit.read"],)
        )
        contract = registered[0]
        assert contract.side_effect == "none"
        assert contract.approval_mode == "none"
        assert contract.revision_required is False
        assert contract.service_binding == "ai_action_runtime.read:audit.read"
    finally:
        unit.close()


def test_the_payload_takes_one_bounded_limit_and_refuses_writes() -> None:
    unit = _Unit()
    try:
        tool = unit.tools["audit.read"]
        assert tool.validate_payload({}) == {"limit": DEFAULT_AUDIT_LIMIT}
        assert tool.validate_payload({"limit": 1}) == {"limit": 1}
        assert tool.validate_payload({"limit": MAX_AUDIT_LIMIT}) == {
            "limit": MAX_AUDIT_LIMIT
        }
        for bad_limit in (0, 201, True, "5", 1.5):
            unit.refuse({"limit": bad_limit}, "AUDIT_LIMIT_INVALID")
        unit.refuse({"project_id": "other"}, "AUDIT_READ_PAYLOAD_INVALID")
        unit.refuse({"tenant_id": "other"}, "AUDIT_READ_PAYLOAD_INVALID")
        unit.refuse({"action": "project.create"}, "AUDIT_READ_PAYLOAD_INVALID")
        for write_field in ("delete_event", "record_event", "purge_audit", "update_detail"):
            unit.refuse({write_field: "x"}, "AUDIT_TOOL_WRITE_FIELD_UNSUPPORTED")
    finally:
        unit.close()


def test_scope_comes_from_the_session_and_the_permission_from_the_policy() -> None:
    unit = _Unit()
    try:
        unit.refuse({}, "AUDIT_TOOL_NOT_AUTHORIZED", _context(roles=frozenset()))
        unit.refuse(
            {},
            "AUDIT_TOOL_NOT_AUTHORIZED",
            _context(roles=frozenset({"planner"}), account_type="pro_user"),
        )
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.answer({}, _context(project_id=""))
        assert str(refused.value) == "AI_ACTION_CONTEXT_PROJECT_ID_REQUIRED"
        # A viewer holds project.read and the register answers them too.
        result = unit.answer({}, _context(roles=frozenset({"viewer"})))
        assert result["status"] == "read"
        assert result["events"] == []
    finally:
        unit.close()


def test_a_revision_that_is_not_an_integer_is_refused() -> None:
    unit = _Unit()
    try:
        for bad_revision in ("07", "abc", "-1"):
            unit.refuse({}, "AUDIT_PROJECT_REVISION_INVALID", _context(project_revision_id=bad_revision))
    finally:
        unit.close()


def test_a_proposal_from_another_scope_is_refused_before_the_register_is_read() -> None:
    unit = _Unit()
    try:
        context = _context()
        tool = unit.tools["audit.read"]
        validated = dict(tool.validate_payload({}))
        foreign = _proposal(tool, context, project_id="another-project")
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute(validated, foreign, "idem-1", context)
        assert str(refused.value) == "AUDIT_TOOL_SCOPE_MISMATCH"
    finally:
        unit.close()


def test_the_register_answers_newest_first_and_scopes_by_tenant_and_project() -> None:
    unit = _Unit()
    try:
        first = unit.seed(
            "project.create",
            entity_kind="project",
            entity_id=PROJECT_ID,
            occurred_at=datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc),
        )
        second = unit.seed(
            "activity.create",
            entity_id="A-100",
            detail={"name": "Erect slab"},
            occurred_at=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
        )
        third = unit.seed(
            "baseline.capture",
            entity_kind="baseline",
            entity_id="B-1",
            occurred_at=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
        )
        unit.seed("activity.create", project_id="p-other", entity_id="A-999")
        unit.store.append(
            CentralAuditEvent(
                tenant_id="other-tenant",
                project_id=PROJECT_ID,
                actor_user_id="other-actor",
                action="activity.create",
                entity_kind="activity",
                entity_id="A-888",
                detail={},
                occurred_at=NOW,
            )
        )
        result = unit.answer({})
        assert result["contract_version"] == AUDIT_TOOL_CONTRACT_VERSION
        assert result["kind"] == "project_audit_history"
        assert result["status"] == "read"
        assert result["scope"] == {"tenant_id": TENANT_ID, "project_id": PROJECT_ID}
        assert result["limit"] == DEFAULT_AUDIT_LIMIT
        assert result["count"] == 3
        assert result["truncated"] is False
        assert result["refusal"] is None
        assert [row["action"] for row in result["events"]] == [
            "baseline.capture",
            "activity.create",
            "project.create",
        ]
        assert [row["audit_id"] for row in result["events"]] == [
            third.audit_id,
            second.audit_id,
            first.audit_id,
        ]
        assert result["events"][1]["detail"] == {"name": "Erect slab"}
        assert result["events"][1]["entity_id"] == "A-100"
        assert result["events"][1]["actor_user_id"] == "audit-actor-1"
        assert result["provenance"] == {
            "service": "central-audit-api",
            "service_contract": "cubi-central-audit.v1",
            "tools_contract": AUDIT_TOOL_CONTRACT_VERSION,
            "source_register": AUDIT_REGISTER,
            "tenant_id": TENANT_ID,
            "project_id": PROJECT_ID,
            "actor_id": "audit-user-1",
            "caller_project_revision_id": "7",
            "audit_register_is_revision_scoped": False,
            "idempotency_key": "idem-1",
            "read_at": NOW.isoformat(),
        }
    finally:
        unit.close()


def test_a_full_page_is_reported_as_truncated_from_the_probe_row() -> None:
    unit = _Unit()
    try:
        for index in range(3):
            unit.seed(
                f"activity.update",
                entity_id=f"A-{100 + index}",
                occurred_at=datetime(2026, 12, 20, 8 + index, 0, tzinfo=timezone.utc),
            )
        page = unit.answer({"limit": 2})
        assert page["count"] == 2
        assert page["truncated"] is True
        assert [row["entity_id"] for row in page["events"]] == ["A-102", "A-101"]
        exact = unit.answer({"limit": 3})
        assert exact["count"] == 3
        assert exact["truncated"] is False
        wider = unit.answer({"limit": 10})
        assert wider["count"] == 3
        assert wider["truncated"] is False
    finally:
        unit.close()


def test_the_connector_qoder_launches_composes_and_discovers_audit_read(
    tmp_path, monkeypatch
) -> None:
    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(connector, config=None, **kwargs) -> None:
        # ``main`` hands the loop a factory now, so the bundle is resolved here the way
        # ``MCPServer._resolve_connector`` resolves it: no registry exists until it is called.
        bundle = connector() if callable(connector) else {"gateway": connector}
        captured["gateway"] = bundle["gateway"]
        captured["config"] = bundle["config"]

    db_path = tmp_path / "cubi-mcp.db"
    monkeypatch.setenv("CUBI_MCP_DB", str(db_path))
    monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    mcp_server_cli.main()
    ids = {contract.capability_id for contract in captured["gateway"].registry.snapshot()}
    assert "audit.read" in ids, sorted(ids)
    contract = next(
        row for row in captured["gateway"].registry.snapshot()
        if row.capability_id == "audit.read"
    )
    assert contract.side_effect == "none"
    assert contract.approval_mode == "none"
    connection = sqlite3.connect(str(db_path))
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    finally:
        connection.close()
    assert "cubi_audit_event" in tables


def _assistant(tmp_path):
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
    revision = str(
        runtime.store.get_for_tenant(PREVIEW_TENANT_ID, PREVIEW_PROJECT_ID).revision
    )
    grants = (
        AIActionPermissionGrant(
            subject_id="admin-1",
            tenant_id=PREVIEW_TENANT_ID,
            project_id=PREVIEW_PROJECT_ID,
            project_revision_id=revision,
            resource_domain="audit",
            operation="read",
            tool_name="audit.read",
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
        tenant_id=PREVIEW_TENANT_ID,
        project_id=PREVIEW_PROJECT_ID,
        subject_id="admin-1",
        project_revision_id=revision,
        roles=frozenset({"project_admin"}),
        session_id=admin.session_id,
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

    return runtime, AIAssistantTurnOrchestrator(action_runtime=action_runtime), context


def test_the_audit_history_reaches_the_native_assistant_composition(tmp_path) -> None:
    runtime, _, _ = _assistant(tmp_path)
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert "audit.read" in names, sorted(names)
        assert "audit.read" in runtime.ai_tool_names
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_the_assistant_reads_the_project_audit_history_and_the_turn_is_audited(
    tmp_path,
) -> None:
    runtime, orchestrator, context = _assistant(tmp_path)
    try:
        store = SQLiteCentralAuditStore(runtime.connection)
        store.append(
            CentralAuditEvent(
                tenant_id=PREVIEW_TENANT_ID,
                project_id=PREVIEW_PROJECT_ID,
                actor_user_id="admin-1",
                action="activity.update",
                entity_kind="activity",
                entity_id="A-100",
                detail={"expected_revision": 3},
                occurred_at=NOW,
            )
        )
        turn = orchestrator.turn(
            context,
            user_message='/audit.read {"limit": 5}',
            language="en",
        )
        assert turn.kind == "answer", turn
        assert turn.command_name == "audit.read"
        assert turn.proposal is not None
        result = dict(turn.proposal.result or {})
        assert result["status"] == "read"
        assert result["count"] == 1
        assert result["events"][0]["action"] == "activity.update"
        assert result["events"][0]["entity_id"] == "A-100"
        assert result["provenance"]["actor_id"] == "admin-1"

        rows = runtime.connection.execute(
            "SELECT proposal_json, status FROM ai_action_proposals"
        ).fetchall()
        executed = {}
        for raw, status in rows:
            proposal = json.loads(raw)
            if proposal.get("requested_by") == "admin-1":
                executed[proposal.get("tool_name")] = status
        assert executed == {"audit.read": "executed"}

        natural = orchestrator.turn(
            context, user_message="show central audit register", language="en"
        )
        assert natural.kind == "answer", natural
        assert natural.command_name == "audit.read"

        # The phrase "audit history" also matches the applied-change trail; the engine
        # asks which trail is meant instead of silently picking one.
        ambiguous = orchestrator.turn(
            context, user_message="show audit history", language="en"
        )
        assert ambiguous.kind == "clarification", ambiguous
        assert ambiguous.code == "AMBIGUOUS"
        assert "/audit.read" in ambiguous.message
        assert "/change.history.read" in ambiguous.message
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()
