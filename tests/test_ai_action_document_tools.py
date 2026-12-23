"""Tests for the Work Products and Documents assistant capability (#2125 §4 / G-10).

The three ids ``document.search``, ``document.read`` and ``document.version`` are what the
V1 minimum standard names for the document surface, and Help v26's "Work Products and
Documents" chapter is the feature they expose. The unit's claim is narrow on purpose:
read-only access over the canonical ``DocumentAPI``, scope from the session, permission
from the policy, and provenance that cites the stored record, revision and content
version hash. The negative cases (undeclared fields, write-shaped fields, unsupported
filters, denied permission, another project's document, missing document) are as much
the test as the positive ones.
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
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_document_tools import (
    DEFAULT_DOCUMENT_TOOL_LIMIT,
    DOCUMENT_SEARCH_FIELDS,
    DOCUMENT_TOOL_CONTRACT_VERSION,
    DOCUMENT_TOOL_NAMES,
    MAX_DOCUMENT_TOOL_LIMIT,
    RESOURCE_TYPES,
    STATUSES,
    DocumentToolDependencies,
    build_document_tools,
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
from construction_pm.document_api import DocumentAPI
from construction_pm.document_application import DocumentApplicationService
from construction_pm.document_content_repository import (
    DocumentContentVersion,
    SQLiteDocumentContentRepository,
)
from construction_pm.document_persistence import (
    DocumentRecord,
    RolePermissionDocumentLifecycleAuthorizer,
    SQLiteDocumentStore,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT_ID = "t-docs"
PROJECT_ID = "p-docs"
PREVIEW_TENANT_ID = "cubi-preview-tenant"
PREVIEW_PROJECT_ID = "CUBI-REF-001"
NOW = datetime(2026, 12, 20, 9, 30, tzinfo=timezone.utc)
HASH_A = "sha256:" + "a" * 64
HASH_B = "sha256:" + "b" * 64
HASH_C = "sha256:" + "c" * 64


def _record(
    document_id: str,
    *,
    tenant_id: str = TENANT_ID,
    project_id: str = PROJECT_ID,
    resource_type: str = "drawing",
    title: str = "Slab drawing A-100",
    status: str = "approved",
    storage_ref: str = "local:v1/drawings/a-100",
    content_hash: str = HASH_A,
    linked_entity_refs: tuple[str, ...] = ("WBS-100", "A-100"),
    deliverable: bool = True,
) -> DocumentRecord:
    return DocumentRecord(
        document_id=document_id,
        tenant_id=tenant_id,
        project_id=project_id,
        resource_type=resource_type,
        title=title,
        status=status,
        storage_ref=storage_ref,
        content_hash=content_hash,
        linked_entity_refs=linked_entity_refs,
        deliverable=deliverable,
    )


def _version(
    document_id: str,
    version: int,
    *,
    content_hash: str,
    byte_size: int = 1200,
    filename: str = "a-100.pdf",
) -> DocumentContentVersion:
    return DocumentContentVersion(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        document_id=document_id,
        version=version,
        document_revision=1,
        storage_ref=f"local:v1/{document_id}/v{version}",
        content_hash=content_hash,
        content_type="application/pdf",
        byte_size=byte_size,
        original_filename=filename,
        idempotency_key=f"upload-{document_id}-v{version}",
        actor_id="doc-user-1",
        uploaded_at=NOW,
        scan_status="clean",
        scan_engine="reference",
        scan_engine_version="1",
    )


class _Unit:
    def __init__(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.store = SQLiteDocumentStore(self.connection)
        self.store.initialize()
        self.content = SQLiteDocumentContentRepository(self.connection)
        self.content.initialize()
        self.api = DocumentAPI(
            DocumentApplicationService(
                self.store,
                default_project_policy(),
                RolePermissionDocumentLifecycleAuthorizer(),
                SQLiteTransactionManager(self.connection),
                content_repository=self.content,
            )
        )
        self.dependencies = DocumentToolDependencies(
            document_api=self.api,
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
        self.tools = {
            tool.tool_name: tool
            for tool in build_document_tools(
                dependencies=self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(
                    self.connection
                ),
                transaction_manager=SQLiteTransactionManager(self.connection),
            )
        }

    def seed(self, document: DocumentRecord) -> DocumentRecord:
        self.store.persist(
            document,
            idempotency_key=f"seed-{document.document_id}",
            actor_id="doc-user-1",
            occurred_at=NOW,
        )
        return document

    def add_version(self, version: DocumentContentVersion) -> DocumentContentVersion:
        return self.content.append(version)

    def answer(
        self,
        name: str,
        payload: dict,
        context: AIActionRuntimeContext | None = None,
    ) -> dict:
        ctx = context or _context()
        tool = self.tools[name]
        validated = dict(tool.validate_payload(payload))
        tool.validate_scope(validated, ctx)
        proposal = _proposal(tool, ctx)
        return dict(tool.execute(validated, proposal, "idem-1", ctx))

    def refuse(
        self,
        name: str,
        payload: dict,
        code: str,
        context: AIActionRuntimeContext | None = None,
    ) -> None:
        with pytest.raises(AIActionRuntimeError) as refused:
            self.answer(name, payload, context)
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
    subject_id: str = "doc-user-1",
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


def test_the_three_document_tools_are_reads_on_the_project_read_grant() -> None:
    unit = _Unit()
    try:
        assert set(unit.tools) == set(DOCUMENT_TOOL_NAMES) == {
            "document.search",
            "document.read",
            "document.version",
        }
        for name, tool in sorted(unit.tools.items()):
            tool.validate()
            assert tool.action == "read", name
            assert tool.resource_domain == "document", name
            assert tool.requires_human_approval is False, name
            assert canonical_permission_for(name) == "project.read", name
            assert len(tool.description) <= 500, name
            assert isinstance(tool.input_schema, dict), name
            assert tool.input_schema.get("additionalProperties") is False, name
    finally:
        unit.close()


def test_the_gateway_registers_all_three_as_host_discoverable_reads() -> None:
    unit = _Unit()
    try:
        for tool in unit.tools.values():
            registered = register_tools_as_capabilities(CapabilityRegistry(), (tool,))
            contract = registered[0]
            assert contract.side_effect == "none"
            assert contract.approval_mode == "none"
            assert contract.revision_required is False
            assert contract.service_binding == f"ai_action_runtime.read:{tool.tool_name}"
    finally:
        unit.close()


def test_search_accepts_only_the_declared_filters_and_refuses_write_fields() -> None:
    unit = _Unit()
    try:
        search = unit.tools["document.search"]
        accepted = search.validate_payload({"status": "approved", "deliverable": True})
        assert accepted == {
            "search": None,
            "resource_type": None,
            "status": "approved",
            "deliverable": True,
            "limit": DEFAULT_DOCUMENT_TOOL_LIMIT,
        }
        assert search.validate_payload({"limit": MAX_DOCUMENT_TOOL_LIMIT})["limit"] == 200
        assert search.validate_payload({})["limit"] == DEFAULT_DOCUMENT_TOOL_LIMIT
        unit.refuse("document.search", {"project_id": "other"}, "DOCUMENT_SEARCH_PAYLOAD_INVALID")
        unit.refuse("document.search", {"tenant_id": "other"}, "DOCUMENT_SEARCH_PAYLOAD_INVALID")
        unit.refuse(
            "document.search",
            {"update_title": "renamed"},
            "DOCUMENT_TOOL_WRITE_FIELD_UNSUPPORTED",
        )
        unit.refuse(
            "document.search",
            {"delete_document": "DOC-1"},
            "DOCUMENT_TOOL_WRITE_FIELD_UNSUPPORTED",
        )
        unit.refuse(
            "document.search",
            {"resource_type": "note"},
            "DOCUMENT_TOOL_RESOURCE_TYPE_INVALID",
        )
        assert set(RESOURCE_TYPES) == {
            "contract", "drawing", "correspondence", "rfi", "submittal",
            "delay_claim", "evidence",
        }
        unit.refuse("document.search", {"status": "open"}, "DOCUMENT_TOOL_STATUS_INVALID")
        assert set(STATUSES) == {
            "approved", "draft", "rejected", "submitted", "superseded",
        }
        unit.refuse("document.search", {"deliverable": "yes"}, "DOCUMENT_TOOL_DELIVERABLE_INVALID")
        unit.refuse("document.search", {"search": "   "}, "DOCUMENT_TOOL_SEARCH_INVALID")
        unit.refuse("document.search", {"search": 14}, "DOCUMENT_TOOL_SEARCH_INVALID")
        unit.refuse(
            "document.search",
            {"search": "x" * 201},
            "DOCUMENT_TOOL_SEARCH_TOO_LONG",
        )
        for bad_limit in (0, 201, True, "5", 1.5):
            unit.refuse(
                "document.search",
                {"limit": bad_limit},
                "DOCUMENT_TOOL_LIMIT_INVALID",
            )
    finally:
        unit.close()


def test_read_and_version_require_one_bounded_document_id() -> None:
    unit = _Unit()
    try:
        codes = {
            "document.read": "DOCUMENT_READ_PAYLOAD_INVALID",
            "document.version": "DOCUMENT_VERSION_PAYLOAD_INVALID",
        }
        for name in ("document.read", "document.version"):
            tool = unit.tools[name]
            assert tool.validate_payload({"document_id": " DOC-1 "}) == {
                "document_id": "DOC-1"
            }
            unit.refuse(name, {}, "DOCUMENT_TOOL_DOCUMENT_ID_REQUIRED")
            unit.refuse(name, {"document_id": "   "}, "DOCUMENT_TOOL_DOCUMENT_ID_INVALID")
            unit.refuse(name, {"document_id": 7}, "DOCUMENT_TOOL_DOCUMENT_ID_INVALID")
            unit.refuse(
                name,
                {"document_id": "x" * 201},
                "DOCUMENT_TOOL_DOCUMENT_ID_INVALID",
            )
            unit.refuse(
                name,
                {"document_id": "DOC\n1"},
                "DOCUMENT_TOOL_DOCUMENT_ID_INVALID",
            )
            unit.refuse(
                name,
                {"document_id": "DOC-1", "project_id": "elsewhere"},
                codes[name],
            )
            unit.refuse(
                name,
                {"document_id": "DOC-1", "upload_content": "abc"},
                "DOCUMENT_TOOL_WRITE_FIELD_UNSUPPORTED",
            )
    finally:
        unit.close()


def test_scope_comes_from_the_session_and_the_permission_from_the_policy() -> None:
    unit = _Unit()
    try:
        unit.refuse(
            "document.search",
            {},
            "DOCUMENT_TOOL_NOT_AUTHORIZED",
            _context(roles=frozenset()),
        )
        # A Pro User without a membership row in this project holds nothing in it,
        # even when a stale role token rides along.
        unit.refuse(
            "document.search",
            {},
            "DOCUMENT_TOOL_NOT_AUTHORIZED",
            _context(roles=frozenset({"planner"}), account_type="pro_user"),
        )
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.answer("document.search", {}, _context(project_id=""))
        assert str(refused.value) == "AI_ACTION_CONTEXT_PROJECT_ID_REQUIRED"
        # A read-only viewer role is enough for the read grant.
        result = unit.answer(
            "document.search",
            {},
            _context(roles=frozenset({"viewer"}), subject_id="viewer-1"),
        )
        assert result["status"] == "read"
        assert result["documents"] == []
    finally:
        unit.close()


def test_a_proposal_from_another_scope_is_refused_before_the_store_is_read() -> None:
    unit = _Unit()
    try:
        unit.seed(_record("DOC-1"))
        context = _context()
        tool = unit.tools["document.read"]
        validated = dict(tool.validate_payload({"document_id": "DOC-1"}))
        foreign = _proposal(tool, context, project_id="another-project")
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute(validated, foreign, "idem-1", context)
        assert str(refused.value) == "DOCUMENT_TOOL_SCOPE_MISMATCH"
    finally:
        unit.close()


def test_search_lists_the_stored_library_and_applies_the_canonical_filters() -> None:
    unit = _Unit()
    try:
        unit.seed(
            _record(
                "DOC-DRAWING",
                resource_type="drawing",
                title="Slab drawing A-100",
                status="approved",
                deliverable=True,
                content_hash=HASH_B,
            )
        )
        unit.seed(
            _record(
                "DOC-RFI",
                resource_type="rfi",
                title="RFI 014 concrete cover",
                status="submitted",
                deliverable=False,
                storage_ref="local:v1/rfi/014",
                content_hash=HASH_A,
            )
        )
        unit.seed(
            _record(
                "DOC-PHOTO",
                resource_type="evidence",
                title="Slab pour photos",
                status="draft",
                deliverable=False,
                storage_ref="local:v1/evidence/photos",
                content_hash=HASH_C,
            )
        )

        everything = unit.answer("document.search", {})
        assert everything["contract_version"] == DOCUMENT_TOOL_CONTRACT_VERSION
        assert everything["kind"] == "document_library"
        assert everything["status"] == "read"
        assert everything["count"] == 3
        assert everything["truncated"] is False
        assert everything["refusal"] is None
        ids = [row["document_id"] for row in everything["documents"]]
        assert ids == ["DOC-DRAWING", "DOC-PHOTO", "DOC-RFI"]
        assert everything["documents"][0]["title"] == "Slab drawing A-100"
        assert everything["documents"][0]["revision"] == 1
        assert everything["provenance"]["service"] == "document-api"
        assert everything["provenance"]["search_matches"] == list(DOCUMENT_SEARCH_FIELDS)
        assert everything["provenance"]["document_register_is_revision_scoped"] is False
        assert everything["provenance"]["caller_project_revision_id"] == "7"
        assert everything["provenance"]["read_at"] == NOW.isoformat()

        by_title = unit.answer("document.search", {"search": "slab"})
        assert [row["document_id"] for row in by_title["documents"]] == [
            "DOC-DRAWING",
            "DOC-PHOTO",
        ]
        by_id = unit.answer("document.search", {"search": "rfi"})
        assert [row["document_id"] for row in by_id["documents"]] == ["DOC-RFI"]
        by_type = unit.answer("document.search", {"resource_type": "evidence"})
        assert [row["document_id"] for row in by_type["documents"]] == ["DOC-PHOTO"]
        by_status = unit.answer("document.search", {"status": "submitted"})
        assert [row["document_id"] for row in by_status["documents"]] == ["DOC-RFI"]
        deliverable = unit.answer("document.search", {"deliverable": True})
        assert [row["document_id"] for row in deliverable["documents"]] == ["DOC-DRAWING"]
        not_deliverable = unit.answer("document.search", {"deliverable": False})
        assert [row["document_id"] for row in not_deliverable["documents"]] == [
            "DOC-PHOTO",
            "DOC-RFI",
        ]
        combined = unit.answer(
            "document.search", {"search": "slab", "status": "draft"}
        )
        assert [row["document_id"] for row in combined["documents"]] == ["DOC-PHOTO"]
        assert combined["query"] == {
            "search": "slab",
            "resource_type": None,
            "status": "draft",
            "deliverable": None,
            "limit": DEFAULT_DOCUMENT_TOOL_LIMIT,
        }

        # The page probe is the only truncation signal the store gives: one row more
        # than asked for turns into `truncated: true` instead of a silent partial page.
        page = unit.answer("document.search", {"limit": 2})
        assert page["count"] == 2
        assert page["truncated"] is True
        assert [row["document_id"] for row in page["documents"]] == [
            "DOC-DRAWING",
            "DOC-PHOTO",
        ]
        exact = unit.answer("document.search", {"limit": 3})
        assert exact["count"] == 3
        assert exact["truncated"] is False
    finally:
        unit.close()


def test_search_matches_like_wildcards_literally_and_refuses_other_scopes() -> None:
    unit = _Unit()
    try:
        unit.seed(_record("DOC-1", title="100% slab"))
        unit.seed(_record("DOC-2", title="1000 slab"))
        hit = unit.answer("document.search", {"search": "100%"})
        assert [row["document_id"] for row in hit["documents"]] == ["DOC-1"]
        # Another tenant's session cannot see this project's rows even with the same
        # project id: the store query is scoped by both tenant and project.
        other = unit.answer(
            "document.search", {}, _context(tenant_id="other-tenant")
        )
        assert other["documents"] == []
        assert other["count"] == 0
    finally:
        unit.close()


def test_read_returns_the_stored_record_and_refuses_a_missing_or_foreign_document() -> None:
    unit = _Unit()
    try:
        unit.seed(
            _record(
                "DOC-1",
                title="Slab drawing A-100",
                status="approved",
                linked_entity_refs=("WBS-100", "A-100"),
                deliverable=True,
                content_hash=HASH_B,
            )
        )
        answer = unit.answer("document.read", {"document_id": "DOC-1"})
        assert answer["contract_version"] == DOCUMENT_TOOL_CONTRACT_VERSION
        assert answer["kind"] == "document_record"
        assert answer["status"] == "read"
        assert answer["document_id"] == "DOC-1"
        assert answer["revision"] == 1
        assert answer["refusal"] is None
        document = answer["document"]
        assert document["title"] == "Slab drawing A-100"
        assert document["resource_type"] == "drawing"
        assert document["status"] == "approved"
        assert document["deliverable"] is True
        assert document["linked_entity_refs"] == ["WBS-100", "A-100"]
        assert document["content_hash"] == HASH_B
        assert document["revision"] == 1

        missing = unit.answer("document.read", {"document_id": "DOC-NONE"})
        assert missing["status"] == "refused"
        assert missing["document"] is None
        assert missing["refusal"]["code"] == "DOCUMENT_NOT_FOUND"
        assert missing["refusal"]["category"] == "validation"

        foreign = unit.answer(
            "document.read",
            {"document_id": "DOC-1"},
            _context(project_id="p-other"),
        )
        assert foreign["status"] == "refused"
        assert foreign["refusal"]["code"] == "DOCUMENT_NOT_FOUND"
        assert foreign["document"] is None
    finally:
        unit.close()


def test_version_lists_immutable_content_versions_in_order_with_the_stored_hashes() -> None:
    unit = _Unit()
    try:
        unit.seed(_record("DOC-1", content_hash=HASH_C))
        unit.seed(_record("DOC-METADATA", title="Metadata only", content_hash=HASH_A))
        unit.add_version(
            _version("DOC-1", 1, content_hash=HASH_B, byte_size=1200, filename="v1.pdf")
        )
        unit.add_version(
            _version("DOC-1", 2, content_hash=HASH_C, byte_size=2400, filename="v2.pdf")
        )
        answer = unit.answer("document.version", {"document_id": "DOC-1"})
        assert answer["contract_version"] == DOCUMENT_TOOL_CONTRACT_VERSION
        assert answer["kind"] == "document_versions"
        assert answer["status"] == "read"
        assert answer["document_id"] == "DOC-1"
        assert answer["version_count"] == 2
        assert answer["latest_version"] == 2
        assert answer["refusal"] is None
        versions = answer["versions"]
        assert [row["version"] for row in versions] == [1, 2]
        assert [row["content_hash"] for row in versions] == [HASH_B, HASH_C]
        assert [row["original_filename"] for row in versions] == ["v1.pdf", "v2.pdf"]
        assert [row["byte_size"] for row in versions] == [1200, 2400]
        assert versions[0]["uploaded_by"] == "doc-user-1"
        assert versions[0]["scan"]["status"] == "clean"
        assert versions[0]["uploaded_at"] == NOW.isoformat()
        # The document metadata's revision/hash is not rewritten by listing versions.
        stored = unit.store.get(TENANT_ID, PROJECT_ID, "DOC-1")
        assert stored.revision == 1
        assert stored.document.content_hash == HASH_C

        metadata_only = unit.answer("document.version", {"document_id": "DOC-METADATA"})
        assert metadata_only["status"] == "read"
        assert metadata_only["versions"] == []
        assert metadata_only["version_count"] == 0
        assert metadata_only["latest_version"] is None

        missing = unit.answer("document.version", {"document_id": "DOC-NONE"})
        assert missing["status"] == "refused"
        assert missing["refusal"]["code"] == "DOCUMENT_NOT_FOUND"
        assert missing["versions"] == []
    finally:
        unit.close()


def test_the_connector_qoder_launches_composes_and_discovers_the_document_ids(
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
    assert set(DOCUMENT_TOOL_NAMES) <= ids, sorted(ids)
    for name in DOCUMENT_TOOL_NAMES:
        contract = next(
            row
            for row in captured["gateway"].registry.snapshot()
            if row.capability_id == name
        )
        assert contract.side_effect == "none", name
        assert contract.approval_mode == "none", name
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
    assert {"project_documents", "project_document_audit", "project_document_content"} <= tables


def _assistant(tmp_path):
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
    revision = str(
        runtime.store.get_for_tenant(PREVIEW_TENANT_ID, PREVIEW_PROJECT_ID).revision
    )
    grants = tuple(
        AIActionPermissionGrant(
            subject_id="admin-1",
            tenant_id=PREVIEW_TENANT_ID,
            project_id=PREVIEW_PROJECT_ID,
            project_revision_id=revision,
            resource_domain="document",
            operation="read",
            tool_name=name,
        )
        for name in DOCUMENT_TOOL_NAMES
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


def _ask(orchestrator, context, tool_name: str, payload: dict | None = None):
    message = f"/{tool_name} " + json.dumps(payload or {})
    turn = orchestrator.turn(context, user_message=message, language="en")
    assert turn.kind == "answer", turn
    assert turn.proposal is not None, turn
    return dict(turn.proposal.result or {})


def _seed_preview_document(runtime, document: DocumentRecord, versions=()) -> None:
    store = SQLiteDocumentStore(runtime.connection)
    store.persist(
        document,
        idempotency_key=f"preview-{document.document_id}",
        actor_id="admin-1",
        occurred_at=NOW,
    )
    content = SQLiteDocumentContentRepository(runtime.connection)
    for version in versions:
        content.append(version)


def test_the_preview_composes_with_ai_actions_off_because_the_window_needs_it_too(
    tmp_path,
) -> None:
    """The Documents window uses ``document_api`` whether or not AI actions are enabled.

    Keeping the API construction inside the assistant gate made the preview raise
    NameError on every boot with the flag off; the route surface must still compose.
    """

    os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    os.environ.pop("CUBI_AI_ENABLED", None)
    runtime = open_preview_runtime(str(tmp_path / "preview-off.sqlite3"), reset=True)
    try:
        assert runtime.ai_action_tools == ()
        assert runtime.ai_tool_names == ()
        assert hasattr(runtime, "app")
    finally:
        runtime.close()


def test_the_document_library_reaches_the_native_assistant_composition(tmp_path) -> None:
    runtime, _, _ = _assistant(tmp_path)
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert set(DOCUMENT_TOOL_NAMES) <= names, sorted(names)
        assert set(DOCUMENT_TOOL_NAMES) <= set(runtime.ai_tool_names)
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_the_assistant_searches_reads_and_lists_versions_of_one_stored_document(
    tmp_path,
) -> None:
    runtime, orchestrator, context = _assistant(tmp_path)
    try:
        _seed_preview_document(
            runtime,
            _record(
                "PREVIEW-DOC-1",
                tenant_id=PREVIEW_TENANT_ID,
                project_id=PREVIEW_PROJECT_ID,
                title="Slab drawing A-100",
                content_hash=HASH_B,
            ),
            versions=(
                _preview_version("PREVIEW-DOC-1", 1, HASH_A),
                _preview_version("PREVIEW-DOC-1", 2, HASH_B),
            ),
        )
        found = _ask(orchestrator, context, "document.search", {"search": "slab"})
        assert found["status"] == "read"
        assert [row["document_id"] for row in found["documents"]] == ["PREVIEW-DOC-1"]

        record = _ask(
            orchestrator, context, "document.read", {"document_id": "PREVIEW-DOC-1"}
        )
        assert record["status"] == "read"
        assert record["document"]["title"] == "Slab drawing A-100"
        assert record["provenance"]["actor_id"] == "admin-1"

        listed = _ask(
            orchestrator, context, "document.version", {"document_id": "PREVIEW-DOC-1"}
        )
        assert listed["status"] == "read"
        assert listed["version_count"] == 2
        assert [row["content_hash"] for row in listed["versions"]] == [HASH_A, HASH_B]
        # Every read is attributable: the three calls stored executed proposal rows.
        rows = runtime.connection.execute(
            "SELECT proposal_json, status FROM ai_action_proposals"
        ).fetchall()
        executed = {}
        for raw, status in rows:
            proposal = json.loads(raw)
            if proposal.get("requested_by") == "admin-1":
                executed[proposal.get("tool_name")] = status
        assert executed == {
            "document.read": "executed",
            "document.search": "executed",
            "document.version": "executed",
        }

        # The natural-language path reaches the same library command in English.
        turn = orchestrator.turn(context, user_message="show documents", language="en")
        assert turn.kind == "answer", turn
        assert turn.command_name == "document.search"
        assert turn.proposal is not None
        assert turn.proposal.result["status"] == "read"
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_a_reader_without_a_grant_is_refused_and_the_library_is_untouched(tmp_path) -> None:
    runtime, orchestrator, context = _assistant(tmp_path)
    try:
        _seed_preview_document(
            runtime,
            _record(
                "PREVIEW-DOC-2",
                tenant_id=PREVIEW_TENANT_ID,
                project_id=PREVIEW_PROJECT_ID,
                title="Slab pour photos",
                content_hash=HASH_A,
            ),
        )
        # No grant carries this subject, so the permission adapter refuses before any
        # tool runs and no read result is handed back.
        stranger = AIActionRuntimeContext(
            tenant_id=PREVIEW_TENANT_ID,
            project_id=PREVIEW_PROJECT_ID,
            subject_id="stranger-1",
            project_revision_id=context.project_revision_id,
            roles=frozenset({"project_admin"}),
        )
        with pytest.raises(AIActionRuntimeError) as refused:
            _ask(orchestrator, stranger, "document.search", {})
        assert str(refused.value) == "AI_TOOL_NOT_PERMITTED"
        # No proposal row either: the refusal happened before anything was stored or run.
        assert runtime.connection.execute(
            "SELECT count(*) FROM ai_action_proposals"
        ).fetchone()[0] == 0
        # Nothing was written by the refused read: the row is still the seeded one.
        stored = SQLiteDocumentStore(runtime.connection).get(
            PREVIEW_TENANT_ID, PREVIEW_PROJECT_ID, "PREVIEW-DOC-2"
        )
        assert stored.revision == 1
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def _preview_version(document_id: str, version: int, content_hash: str):
    return DocumentContentVersion(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=PREVIEW_PROJECT_ID,
        document_id=document_id,
        version=version,
        document_revision=1,
        storage_ref=f"local:v1/{document_id}/v{version}",
        content_hash=content_hash,
        content_type="application/pdf",
        byte_size=100 * version,
        original_filename=f"preview-v{version}.pdf",
        idempotency_key=f"preview-upload-{document_id}-v{version}",
        actor_id="admin-1",
        uploaded_at=NOW,
        scan_status="clean",
        scan_engine="reference",
        scan_engine_version="1",
    )
