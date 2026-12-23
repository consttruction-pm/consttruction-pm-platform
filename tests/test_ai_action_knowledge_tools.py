"""Tests for the knowledge corpus assistant capabilities (#2125 §4 / G-10 ``knowledge.*``).

The three ids are the assistant's read over the canonical knowledge base through
``KnowledgeAPI`` -- the same object the ``/api/knowledge*`` middleware mounts. The suite's
point is that the corpus cannot be invented, widened into a write, or reached from another
tenant or project: scope comes from the session, permission from ``knowledge.read`` (the
grant the service itself checks), the page is bounded and truncation is named, an
unpublished card stays unpublished, and the only rows a call can leave behind are the
assistant's own learning journals.
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import replace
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
from construction_pm.ai_action_knowledge_tools import (
    DEFAULT_KNOWLEDGE_LIMIT,
    GAP_AUDIT_ACTION,
    GAP_MEMORY_KEY,
    KNOWLEDGE_STORE_CONTRACT_VERSION,
    KNOWLEDGE_TOOL_CONTRACT_VERSION,
    KNOWLEDGE_TOOL_NAMES,
    MAX_KNOWLEDGE_CARD_ID_CHARS,
    MAX_KNOWLEDGE_QUERY_CHARS,
    MAX_KNOWLEDGE_TOOL_LIMIT,
    KnowledgeToolDependencies,
    build_knowledge_tools,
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
from construction_pm.knowledge.assistant import AssistantPrincipal
from construction_pm.knowledge.cards import publish_card, review_card
from construction_pm.knowledge.model import (
    CardStatus,
    CardType,
    KnowledgeCard,
    card_content_hash,
    card_id_for,
)
from construction_pm.knowledge.runtime import build_knowledge_runtime, compose_knowledge_services
from construction_pm.knowledge.sqlite_store import SCHEMA_VERSION, SqliteKnowledgeStore
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.qoder_capability_registration import (
    CANONICAL_CAPABILITY_PERMISSIONS,
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT_ID = "t-know"
PROJECT_ID = "p-know"
PREVIEW_TENANT_ID = "cubi-preview-tenant"
PREVIEW_PROJECT_ID = "CUBI-REF-001"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def make_card(
    title: str,
    topic_key: str,
    *,
    steps: tuple[str, ...] = ("Open the WBS view.", "Choose Add Step."),
    warnings: tuple[str, ...] = ("A step code cannot be reused.",),
    published: bool = True,
) -> KnowledgeCard:
    """One Version 26 help card, reviewed and published unless asked otherwise."""

    card = KnowledgeCard(
        card_id=card_id_for("p6-26-help", topic_key),
        card_type=CardType.OPERATION,
        title=title,
        category="Working with the WBS",
        purpose=f"{title} in the official application.",
        steps=steps,
        prerequisites=(),
        inputs=(),
        outputs=(),
        warnings=warnings,
        limitations=(),
        relations=(),
        source_url=f"https://example.test/help/{topic_key}",
        source_title="Version 26 Professional Help",
        source_version="26",
        extracted_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        validation_status=CardStatus.VALIDATED,
        publication_status=CardStatus.DRAFT,
        content_hash="0" * 64,
        reviewer=None,
        published_at=None,
    )
    card = replace(card, content_hash=card_content_hash(card))
    if not published:
        return card
    return publish_card(
        review_card(card, reviewer="admin-1", accept=True),
        reviewer="admin-1",
        published_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )


FA_TRANSLATION = {
    "title": "افزودن یک مرحله به ساختار شکست کار",
    "summary": "با این دستور یک مرحلهٔ جدید به ساختار شکست کار افزوده می‌شود.",
    "body": "ساختار شکست کار فعالیت‌ها را در قالب مرحله‌ها سازمان می‌دهد.",
    "steps": ("نمای WBS را باز کنید.", "گزینهٔ Add Step را انتخاب کنید."),
    "source_note": "راهنمای رسمی نسخهٔ ۲۶.",
}


def publish_fa_translation(store: SqliteKnowledgeStore, card: KnowledgeCard) -> None:
    """Take one Persian translation through the real review and publication lifecycle.

    The assistant must answer from a human-approved, published translation rather than
    from a row somebody dropped into the table, so the record is built, reviewed and
    published with the same three calls the Knowledge window makes.
    """

    from construction_pm.knowledge.model import TranslationSource
    from construction_pm.knowledge.translations import (
        build_translation,
        publish_translation,
        review_translation,
    )

    record = build_translation(
        card,
        "fa",
        {**FA_TRANSLATION, "translation_source": TranslationSource.HUMAN.value},
        actor_id="translator-1",
        now=card.published_at,
    )
    store.save_translation(record)
    approved = review_translation(
        record, reviewer="reviewer-1", accept=True, now=card.published_at
    )
    store.save_translation(approved)
    store.save_translation(
        publish_translation(card, approved, reviewer="reviewer-1", now=card.published_at)
    )


class _Unit:
    """The three tools over one real knowledge store, as a deployment composes them."""

    def __init__(self, *, project_access: object | None = None) -> None:
        # One plain-tuple SQLite handle carries the corpus, the idempotency register and
        # the transaction manager, exactly as the stdio connector composes them. The
        # knowledge store reads by column name, so it has to do that without turning
        # every other family's rows into ``sqlite3.Row`` objects.
        self.connection = sqlite3.connect(":memory:")
        self.store = SqliteKnowledgeStore(self.connection)
        self.policy = default_project_policy()
        self.services = compose_knowledge_services(
            policy=self.policy, store=self.store, clock=lambda: NOW
        )
        self.api = self.services.api
        self.dependencies = KnowledgeToolDependencies(
            knowledge_api=self.api,
            authorization_policy=self.policy,
            project_access=project_access,
            clock=lambda: NOW,
        )
        self.tools = {
            tool.tool_name: tool
            for tool in build_knowledge_tools(
                dependencies=self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(
                    self.connection
                ),
                transaction_manager=SQLiteTransactionManager(self.connection),
            )
        }
        # ``save_card`` is an upsert that returns nothing: the identity is derived from
        # (source_id, topic_key), so the card the test built is the card the store holds.
        self.card = make_card("Add a WBS Step", "wbs_add.html")
        self.store.save_card(self.card)
        self.published = self.card.card_id
        self.draft_card = make_card(
            "Retire a calendar", "calendar_retire.html", published=False
        )
        self.store.save_card(self.draft_card)
        self.draft = self.draft_card.card_id

    def close(self) -> None:
        self.connection.close()

    def note(
        self,
        content: str,
        *,
        tenant_id: str = TENANT_ID,
        project_id: str = PROJECT_ID,
        title: str = "Site inspection note",
        created_by: str = "know-user-1",
    ) -> str:
        return self.store.add_project_knowledge(
            tenant_id=tenant_id,
            project_id=project_id,
            title=title,
            kind="note",
            content=content,
            source_ref=None,
            created_by=created_by,
            occurred_at="2026-02-01T08:00:00+00:00",
        )

    def memory(
        self,
        key: str,
        value: dict,
        *,
        user_id: str = "know-user-1",
        tenant_id: str = TENANT_ID,
        project_id: str = PROJECT_ID,
    ) -> None:
        self.store.save_memory(
            user_id=user_id,
            tenant_id=tenant_id,
            project_id=project_id,
            memory_key=key,
            value=value,
            occurred_at="2026-02-02T08:00:00+00:00",
        )

    def answer(
        self,
        name: str,
        payload: dict,
        context: AIActionRuntimeContext | None = None,
        proposal: AIActionProposal | None = None,
    ) -> dict:
        ctx = context or _context()
        tool = self.tools[name]
        validated = dict(tool.validate_payload(payload))
        tool.validate_scope(validated, ctx)
        return dict(
            tool.execute(
                validated, proposal or _proposal(tool, ctx), "idem-1", ctx
            )
        )

    def refuse(
        self,
        payload: dict,
        code: str,
        name: str = "knowledge.search",
        context: AIActionRuntimeContext | None = None,
    ) -> None:
        with pytest.raises(AIActionRuntimeError) as refused:
            self.tools[name].validate_payload(payload)
            self.answer(name, payload, context)
        assert code in str(refused.value), str(refused.value)

    def rows(self, table: str) -> int:
        return list(self.store._connection.execute(f"SELECT COUNT(*) FROM {table}"))[0][0]


def _context(
    *,
    tenant_id: str = TENANT_ID,
    project_id: str = PROJECT_ID,
    project_revision_id: str = "7",
    roles: frozenset[str] = frozenset({"project_admin"}),
    subject_id: str = "know-user-1",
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


class _LevelResolver:
    """A membership resolver that hands out one fixed access level."""

    def __init__(self, level: str) -> None:
        self.level = level

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        return type(
            "Grant",
            (),
            {"level": self.level, "is_owner": False, "project_id": project_id},
        )()


# --- contract -------------------------------------------------------------


def test_the_corpus_ids_are_reads_on_the_knowledge_read_grant() -> None:
    unit = _Unit()
    try:
        assert set(unit.tools) == set(KNOWLEDGE_TOOL_NAMES) == {
            "knowledge.search",
            "knowledge.read",
            "knowledge.ask",
        }
        for name, tool in unit.tools.items():
            tool.validate()
            assert tool.action == "read", name
            assert tool.resource_domain == "knowledge", name
            assert tool.requires_human_approval is False, name
            assert len(tool.description) <= 500, name
            assert tool.input_schema.get("additionalProperties") is False, name
            assert canonical_permission_for(name) == "knowledge.read", name
        # The grant the map names is the grant the canonical service checks, and the
        # store contract version is the schema the deployment actually migrated.
        assert CANONICAL_CAPABILITY_PERMISSIONS["knowledge.ask"] == "knowledge.read"
        assert KNOWLEDGE_STORE_CONTRACT_VERSION == f"cubi-knowledge-store.v{SCHEMA_VERSION}"
    finally:
        unit.close()


def test_the_gateway_registers_the_corpus_ids_as_discoverable_reads() -> None:
    unit = _Unit()
    try:
        registered = register_tools_as_capabilities(
            CapabilityRegistry(), tuple(unit.tools.values())
        )
        assert [contract.capability_id for contract in registered] == list(
            KNOWLEDGE_TOOL_NAMES
        )
        for contract in registered:
            assert contract.side_effect == "none", contract.capability_id
            assert contract.approval_mode == "none", contract.capability_id
            assert contract.revision_required is False, contract.capability_id
            assert (
                contract.service_binding
                == f"ai_action_runtime.read:{contract.capability_id}"
            )
    finally:
        unit.close()


def test_the_search_page_is_bounded_and_refuses_writes() -> None:
    unit = _Unit()
    try:
        tool = unit.tools["knowledge.search"]
        assert tool.validate_payload({"query": "  wbs  "}) == {
            "query": "wbs",
            "limit": DEFAULT_KNOWLEDGE_LIMIT,
            "locale": None,
        }
        assert tool.validate_payload({"query": "wbs", "limit": MAX_KNOWLEDGE_TOOL_LIMIT})[
            "limit"
        ] == MAX_KNOWLEDGE_TOOL_LIMIT
        assert tool.validate_payload({"query": "wbs", "locale": "fa-IR"})["locale"] == "fa"
        for bad in (0, MAX_KNOWLEDGE_TOOL_LIMIT + 1, True, "5", 1.5):
            unit.refuse({"query": "wbs", "limit": bad}, "KNOWLEDGE_TOOL_LIMIT_INVALID")
        unit.refuse({"query": "   "}, "KNOWLEDGE_TOOL_QUERY_REQUIRED")
        unit.refuse({}, "KNOWLEDGE_TOOL_QUERY_REQUIRED")
        unit.refuse(
            {"query": "x" * (MAX_KNOWLEDGE_QUERY_CHARS + 1)},
            "KNOWLEDGE_TOOL_QUERY_TOO_LONG",
        )
        unit.refuse({"query": "wbs", "locale": "xx"}, "KNOWLEDGE_TOOL_LOCALE_INVALID")
        # Scope is never a payload field, and no payload can widen a read into a write.
        unit.refuse({"query": "wbs", "project_id": "other"}, "KNOWLEDGE_TOOL_PAYLOAD_INVALID")
        unit.refuse({"query": "wbs", "filters": {}}, "KNOWLEDGE_TOOL_PAYLOAD_INVALID")
        for write_field in ("add_card", "publish_card", "ingest_page", "delete_hits", "save_note"):
            unit.refuse(
                {"query": "wbs", write_field: True}, "KNOWLEDGE_TOOL_WRITE_FIELD_UNSUPPORTED"
            )
    finally:
        unit.close()


def test_the_card_id_and_question_are_named_not_invented() -> None:
    unit = _Unit()
    try:
        read = unit.tools["knowledge.read"]
        assert read.validate_payload({"card_id": " KC-1 "}) == {
            "card_id": "KC-1",
            "locale": None,
        }
        unit.refuse({"card_id": ""}, "KNOWLEDGE_TOOL_CARD_ID_REQUIRED", name="knowledge.read")
        unit.refuse(
            {"card_id": "KC 1"}, "KNOWLEDGE_TOOL_CARD_ID_INVALID", name="knowledge.read"
        )
        unit.refuse(
            {"card_id": "C" * (MAX_KNOWLEDGE_CARD_ID_CHARS + 1)},
            "KNOWLEDGE_TOOL_CARD_ID_TOO_LONG",
            name="knowledge.read",
        )
        ask = unit.tools["knowledge.ask"]
        assert ask.validate_payload({"question": "how do I add a step"})["question"] == (
            "how do I add a step"
        )
        assert ask.validate_payload({"question": "salam", "language": "fa"})["language"] == "fa"
        unit.refuse({"question": ""}, "KNOWLEDGE_TOOL_QUESTION_REQUIRED", name="knowledge.ask")
        unit.refuse(
            {"question": "x" * (MAX_KNOWLEDGE_QUERY_CHARS + 1)},
            "KNOWLEDGE_TOOL_QUESTION_TOO_LONG",
            name="knowledge.ask",
        )
        unit.refuse(
            {"question": "wbs", "language": "xx"},
            "KNOWLEDGE_TOOL_LANGUAGE_INVALID",
            name="knowledge.ask",
        )
        unit.refuse(
            {"question": "wbs", "mode": "execute"},
            "KNOWLEDGE_TOOL_PAYLOAD_INVALID",
            name="knowledge.ask",
        )
    finally:
        unit.close()


# --- scope and permission -------------------------------------------------


def test_scope_comes_from_the_session_and_the_permission_from_the_policy() -> None:
    unit = _Unit()
    unit.note("Record every site inspection note before the weekly report.")
    try:
        unit.refuse({"query": "wbs"}, "KNOWLEDGE_TOOL_NOT_AUTHORIZED", context=_context(roles=frozenset()))
        unit.refuse(
            {"query": "wbs"},
            "KNOWLEDGE_TOOL_NOT_AUTHORIZED",
            context=_context(roles=frozenset({"planner"}), account_type="pro_user"),
        )
        with pytest.raises(AIActionRuntimeError) as refused:
            unit.answer("knowledge.search", {"query": "wbs"}, _context(project_id=""))
        assert str(refused.value) == "AI_ACTION_CONTEXT_PROJECT_ID_REQUIRED"
        # A viewer holds knowledge.read, so the corpus answers them on the same tier.
        result = unit.answer("knowledge.search", {"query": "site inspection"}, _context(roles=frozenset({"viewer"})))
        assert result["status"] == "read"
        assert result["count"] == 1
    finally:
        unit.close()


def test_a_proposal_from_another_scope_is_refused_before_the_corpus_is_read() -> None:
    unit = _Unit()
    try:
        context = _context()
        tool = unit.tools["knowledge.search"]
        validated = dict(tool.validate_payload({"query": "wbs"}))
        for change in (
            {"project_id": "another-project"},
            {"tenant_id": "another-tenant"},
            {"project_revision_id": "8"},
            {"requested_by": "someone-else"},
        ):
            with pytest.raises(AIActionRuntimeError) as refused:
                tool.execute(validated, _proposal(tool, context, **change), "idem", context)
            assert str(refused.value) == "KNOWLEDGE_TOOL_SCOPE_MISMATCH", change
    finally:
        unit.close()


def test_membership_levels_reach_the_service_and_narrow_levels_are_refused() -> None:
    # ``read`` and ``write`` bundles both carry knowledge.read; the narrowed WBS-visible
    # bundle does not, and a member of it cannot read the corpus -- the same decision the
    # Knowledge window's own routes make on that grant.
    for level, allowed in (("read", True), ("write", True), ("limited_wbs_read", False)):
        unit = _Unit(project_access=_LevelResolver(level))
        try:
            context = _context(roles=frozenset({"planner"}), account_type="pro_user")
            if allowed:
                result = unit.answer("knowledge.search", {"query": "wbs"}, context)
                assert result["status"] == "read", level
            else:
                unit.refuse(
                    {"query": "wbs"},
                    "KNOWLEDGE_TOOL_NOT_AUTHORIZED",
                    context=context,
                )
        finally:
            unit.close()


# --- the corpus answers ---------------------------------------------------


def test_the_three_tiers_are_searchable_and_scoped_by_tenant_and_project() -> None:
    unit = _Unit()
    unit.note("Record every site inspection note before the weekly report.")
    unit.memory("project.last_question", {"question": "float days meaning"})
    try:
        cards = unit.answer("knowledge.search", {"query": "wbs step"})
        assert [hit["entity_kind"] for hit in cards["hits"]] == ["knowledge_card"]
        assert cards["hits"][0]["card_id"] == unit.published
        project_rows = unit.answer("knowledge.search", {"query": "site inspection note"})
        assert [hit["entity_kind"] for hit in project_rows["hits"]] == ["project_knowledge"]
        memory_rows = unit.answer("knowledge.search", {"query": "float days meaning"})
        assert [hit["entity_kind"] for hit in memory_rows["hits"]] == ["assistant_memory"]
        # Nothing crosses the scope: the same query in another tenant or project is empty,
        # and it says so instead of borrowing the nearest row.
        other = unit.answer(
            "knowledge.search", {"query": "site inspection note"}, _context(project_id="p-other")
        )
        assert other["status"] == "read"
        assert other["hits"] == []
        assert other["insufficient_knowledge"] is True
        foreign_tenant = unit.answer(
            "knowledge.search", {"query": "site inspection note"}, _context(tenant_id="t-other")
        )
        assert foreign_tenant["hits"] == []
    finally:
        unit.close()


def test_a_hit_carries_the_citation_and_matched_terms_the_card_was_built_from() -> None:
    unit = _Unit()
    try:
        result = unit.answer("knowledge.search", {"query": "add a wbs step"})
        hit = result["hits"][0]
        assert hit["title"] == "Add a WBS Step"
        assert hit["card_id"] == unit.published
        assert hit["source_url"].endswith("wbs_add.html")
        assert hit["scope"] == "central"
        assert hit["translation_status"] == "official_source"
        assert hit["fallback_used"] is False
        assert set(hit["matched_terms"]) == {"add", "step", "wbs"}
        assert result["query_locale"] == "en"
        # The version pin lives with the card body, not with a ranking row: the reader
        # follows the citation to knowledge.read, which carries the manual edition.
        read = unit.answer("knowledge.read", {"card_id": unit.published})
        assert read["card"]["source_version"] == "26"
        assert read["card"]["source_title"] == "Version 26 Professional Help"
        assert result["provenance"]["corpus_tiers"] == [
            "central_published_cards",
            "project_knowledge",
            "assistant_memory",
        ]
    finally:
        unit.close()


def test_a_full_page_is_reported_truncated_from_the_probe_row() -> None:
    unit = _Unit()
    try:
        # Ten cards answer the same phrase; a page of nine must name that more exists.
        for index in range(9):
            unit.store.save_card(
                make_card(f"Add a WBS Step variant {index}", f"wbs_step_{index}.html")
            )
        page = unit.answer("knowledge.search", {"query": "add a wbs step", "limit": 3})
        assert page["count"] == 3
        assert page["truncated"] is True
        assert len(page["hits"]) == 3
        whole = unit.answer("knowledge.search", {"query": "add a wbs step", "limit": 10})
        assert whole["count"] == 10
        # The corpus itself caps one page; the tool refuses to ask for more instead of
        # silently returning fewer rows than the caller believed they had.
        assert whole["truncated"] is False
    finally:
        unit.close()


def test_an_unknown_card_and_a_draft_are_refused_as_data_not_exceptions() -> None:
    unit = _Unit()
    try:
        missing = unit.answer("knowledge.read", {"card_id": "KC-does-not-exist"})
        assert missing["status"] == "refused"
        assert missing["refusal"]["category"] == "knowledge"
        assert missing["refusal"]["code"] == "KNOWLEDGE_CARD_NOT_FOUND"
        assert missing["card_id"] == "KC-does-not-exist"
        assert missing["provenance"]["service"] == "knowledge-api"
        draft = unit.answer(
            "knowledge.read", {"card_id": unit.draft}, _context(roles=frozenset({"viewer"}))
        )
        assert draft["status"] == "refused"
        assert draft["refusal"]["code"] == "KNOWLEDGE_CARD_NOT_PUBLISHED"
        # A reviewer sees their own queue: the service decides, the tool only reports it.
        as_admin = unit.answer("knowledge.read", {"card_id": unit.draft})
        assert as_admin["status"] == "read"
        assert as_admin["card"]["publication_status"] == "draft"
    finally:
        unit.close()


def test_a_published_card_answers_localized_with_its_official_source() -> None:
    unit = _Unit()
    try:
        publish_fa_translation(unit.store, unit.card)
        result = unit.answer("knowledge.read", {"card_id": unit.published, "locale": "fa"})
        card = result["card"]
        assert result["status"] == "read"
        assert card["card_id"] == unit.published
        assert card["locale"] == "fa"
        assert card["content_language"] == "fa"
        assert card["fallback_used"] is False
        assert card["translation_status"] == "published"
        assert card["title"] == "افزودن یک مرحله به ساختار شکست کار"
        assert card["steps"] == ["نمای WBS را باز کنید.", "گزینهٔ Add Step را انتخاب کنید."]
        # Localizing a card never detaches it from the edition it was extracted from.
        assert card["source_title"] == "Version 26 Professional Help"
        assert card["source_version"] == "26"
        assert card["source_url"].endswith("wbs_add.html")
        assert {row["locale"] for row in card["available_locales"] if row["available"]} == {
            "en",
            "fa",
        }
        assert card["content_hash"]

        # A locale nobody has translated falls back to the official English body and says
        # so, rather than passing the Persian text off as Arabic.
        arabic = unit.answer("knowledge.read", {"card_id": unit.published, "locale": "ar"})
        assert arabic["card"]["requested_locale"] == "ar"
        assert arabic["card"]["locale"] == "en"
        assert arabic["card"]["content_language"] == "en"
        assert arabic["card"]["fallback_used"] is True
        assert arabic["card"]["steps"] == ["Open the WBS view.", "Choose Add Step."]

        # The same corpus answers a Persian question through the assistant.
        asked = unit.answer(
            "knowledge.ask",
            {"question": "چگونه یک مرحله به ساختار شکست کار اضافه کنم؟", "language": "fa"},
        )
        assert asked["status"] == "read"
        assert asked["answer_kind"] == "answer"
        assert asked["card_ids"] == [unit.published]
        assert asked["language"] == "fa"
    finally:
        unit.close()


def test_ask_answers_from_the_corpus_and_reports_an_honest_gap() -> None:
    unit = _Unit()
    try:
        answered = unit.answer("knowledge.ask", {"question": "how do I add a wbs step"})
        assert answered["status"] == "read"
        assert answered["answer_kind"] == "answer"
        assert answered["mode"] == "training"
        assert answered["evidence_state"] == "verified"
        assert answered["insufficient_knowledge"] is False
        assert [citation["title"] for citation in answered["citations"]] == ["Add a WBS Step"]
        assert answered["citations"][0]["source_version"] == "26"
        assert answered["card_ids"] == [unit.published]
        assert "Open the WBS view." in answered["steps"]
        assert answered["assistant_journal"] == {
            "written": False,
            "memory_key": None,
            "audit_action": None,
            "scope": "assistant learning journals only; no project table is written",
        }

        gap = unit.answer("knowledge.ask", {"question": "how do I calibrate a total station"})
        assert gap["answer_kind"] == "knowledge_gap"
        assert gap["insufficient_knowledge"] is True
        assert gap["citations"] == []
        assert gap["evidence_state"] == "missing"
        assert gap["assistant_journal"]["written"] is True
        assert gap["assistant_journal"]["memory_key"] == GAP_MEMORY_KEY
        assert gap["assistant_journal"]["audit_action"] == GAP_AUDIT_ACTION
    finally:
        unit.close()


def test_the_gap_path_appends_only_the_assistant_journals() -> None:
    unit = _Unit()
    unit.note("Record every site inspection note before the weekly report.")
    try:
        before = (
            unit.rows("project_knowledge"),
            unit.rows("knowledge_card"),
            unit.rows("assistant_memory"),
            unit.rows("knowledge_audit"),
        )
        unit.answer("knowledge.ask", {"question": "how do I add a wbs step"})
        after_answer = (
            unit.rows("project_knowledge"),
            unit.rows("knowledge_card"),
            unit.rows("assistant_memory"),
            unit.rows("knowledge_audit"),
        )
        # A grounded answer is a pure read.
        assert after_answer == before
        unit.answer("knowledge.ask", {"question": "how do I calibrate a total station"})
        after_gap = (
            unit.rows("project_knowledge"),
            unit.rows("knowledge_card"),
            unit.rows("assistant_memory"),
            unit.rows("knowledge_audit"),
        )
        assert after_gap[0] == before[0], "project entries are never written by a read"
        assert after_gap[1] == before[1], "cards are never written by a read"
        assert after_gap[2] == before[2] + 1
        assert after_gap[3] == before[3] + 1
        journals = [
            str(row["memory_key"])
            for row in unit.store.list_memory(
                user_id="know-user-1", tenant_id=TENANT_ID, project_id=PROJECT_ID
            )
        ]
        assert journals == [GAP_MEMORY_KEY]
        actions = [
            str(row["action"]) for row in unit.store.list_audit(tenant_id=TENANT_ID, limit=20)
        ]
        assert actions == [GAP_AUDIT_ACTION]
    finally:
        unit.close()


def test_the_provenance_names_the_call_and_says_the_corpus_is_not_revision_scoped() -> None:
    unit = _Unit()
    try:
        first = unit.answer("knowledge.search", {"query": "wbs step"})["provenance"]
        assert first["service"] == "knowledge-api"
        assert first["service_contract"] == KNOWLEDGE_STORE_CONTRACT_VERSION
        assert first["tools_contract"] == KNOWLEDGE_TOOL_CONTRACT_VERSION
        assert first["tenant_id"] == TENANT_ID
        assert first["project_id"] == PROJECT_ID
        assert first["actor_id"] == "know-user-1"
        assert first["caller_project_revision_id"] == "7"
        assert first["knowledge_corpus_is_revision_scoped"] is False
        assert first["idempotency_key"] == "idem-1"
        assert first["read_at"] == NOW.isoformat()
        # Another revision reads the same corpus: the field is reported, never applied.
        later = unit.answer(
            "knowledge.search", {"query": "wbs step"}, _context(project_revision_id="9")
        )["provenance"]
        assert later["caller_project_revision_id"] == "9"
        assert later["read_at"] == first["read_at"]
    finally:
        unit.close()


# --- composition ----------------------------------------------------------


def test_the_tool_reads_the_same_api_the_http_route_mounts() -> None:
    # One KnowledgeAPI, two surfaces: the corpus the assistant tool answers from is the
    # corpus the /api/knowledge* middleware serves, so publishing a card on one path is
    # visible on the other without a second retrieval implementation.
    unit = _Unit()

    def inner(environ, start_response):
        start_response("404 Not Found", [("Content-Type", "text/plain")])
        return [b""]

    runtime = build_knowledge_runtime(
        inner, policy=unit.policy, lifecycle_api=object(), services=unit.services
    )
    try:
        assert runtime.api is unit.api
        assert runtime.api is unit.dependencies.knowledge_api
        reader = AssistantPrincipal("know-user-1", TENANT_ID, frozenset({"viewer"}))
        assert [
            hit["entity_kind"] for hit in unit.api.search(reader, "wbs step", project_id=PROJECT_ID)["hits"]
        ] == ["knowledge_card"]
        assert unit.answer("knowledge.search", {"query": "wbs step"})["count"] == 1
    finally:
        runtime.close()
        unit.close()


def test_the_connector_qoder_launches_composes_and_discovers_the_corpus_ids(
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
    for name in KNOWLEDGE_TOOL_NAMES:
        assert name in ids, sorted(ids)
        contract = next(
            row for row in captured["gateway"].registry.snapshot()
            if row.capability_id == name
        )
        assert contract.side_effect == "none"
        assert contract.permission == "knowledge.read"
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
    assert {"knowledge_card", "project_knowledge", "assistant_memory"} <= tables


def _corpus(tmp_path):
    """The knowledge file a preview runtime opened on ``tmp_path`` composes.

    ``open_preview_runtime`` puts its database at ``tmp_path/preview.sqlite3`` and the
    corpus beside it, so a journey test seeds the deployment's own register instead of a
    parallel store the assistant never reads.
    """

    return tmp_path / "knowledge.sqlite3"


def _assistant(tmp_path, monkeypatch):
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    # Pin the corpus file the preview composes. Without this the preview falls back to
    # "knowledge.sqlite3" beside its database, which happens to be the same path, and a
    # stray CUBI_KNOWLEDGE_DB in the ambient environment would silently point the
    # assistant at another installation's cards.
    monkeypatch.setenv("CUBI_KNOWLEDGE_DB", str(_corpus(tmp_path)))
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
            resource_domain="knowledge",
            operation="read",
            tool_name=name,
        )
        for name in KNOWLEDGE_TOOL_NAMES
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


def test_the_corpus_ids_reach_the_native_assistant_composition(tmp_path, monkeypatch) -> None:
    runtime, _, _ = _assistant(tmp_path, monkeypatch)
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        for name in KNOWLEDGE_TOOL_NAMES:
            assert name in names, sorted(names)
            assert name in runtime.ai_tool_names
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_the_assistant_searches_the_corpus_and_the_turn_is_audited(tmp_path, monkeypatch) -> None:
    runtime, orchestrator, context = _assistant(tmp_path, monkeypatch)
    try:
        # Seeded through the preview's own corpus file: the assistant answers from the
        # deployment's knowledge base, so this is the register an engineer's published
        # card would land in, not a fixture store wired only to this test.
        store = SqliteKnowledgeStore(str(_corpus(tmp_path)))
        card = make_card("Add a WBS Step", "wbs_add.html")
        store.save_card(card)
        store.add_project_knowledge(
            tenant_id=PREVIEW_TENANT_ID,
            project_id=PREVIEW_PROJECT_ID,
            title="Site inspection note",
            kind="note",
            content="Record every site inspection note before the weekly report.",
            source_ref=None,
            created_by="admin-1",
            occurred_at="2026-02-01T08:00:00+00:00",
        )
        store.close()
        turn = orchestrator.turn(
            context,
            user_message='/knowledge.search {"query": "site inspection note", "limit": 5}',
            language="en",
        )
        assert turn.kind == "answer", turn
        assert turn.command_name == "knowledge.search"
        assert turn.proposal is not None
        result = dict(turn.proposal.result or {})
        assert result["status"] == "read"
        assert result["count"] == 1
        assert result["hits"][0]["entity_kind"] == "project_knowledge"
        assert result["provenance"]["actor_id"] == "admin-1"

        asked = orchestrator.turn(
            context,
            user_message='/knowledge.ask {"question": "how do I add a wbs step"}',
            language="en",
        )
        assert asked.kind == "answer", asked
        asked_result = dict(asked.proposal.result or {})
        assert asked_result["answer_kind"] == "answer"
        assert [citation["title"] for citation in asked_result["citations"]] == [
            "Add a WBS Step"
        ]

        rows = runtime.connection.execute(
            "SELECT proposal_json, status FROM ai_action_proposals"
        ).fetchall()
        executed = {}
        for raw, status in rows:
            proposal = json.loads(raw)
            if proposal.get("requested_by") == "admin-1":
                executed[proposal.get("tool_name")] = status
        assert executed == {"knowledge.search": "executed", "knowledge.ask": "executed"}

        # One corpus, two surfaces: the card the turn cited is the card the mounted route
        # serves on this same runtime, so the assistant has no private store to drift in.
        status, payload = _get(runtime, f"/api/knowledge/cards/{card.card_id}")
        assert status.startswith("200"), (status, payload)
        assert payload["title"] == "Add a WBS Step"
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_the_preview_serves_the_corpus_routes_with_ai_actions_off(
    tmp_path, monkeypatch
) -> None:
    # Moving the composition above the assistant gate must not move the corpus behind it:
    # a deployment with both AI flags off still serves /api/knowledge* from the same store,
    # and the card an engineer published is the card the route answers with.
    os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    monkeypatch.setenv("CUBI_KNOWLEDGE_DB", str(_corpus(tmp_path)))
    runtime = open_preview_runtime(str(tmp_path / "preview-off.sqlite3"), reset=True)
    try:
        assert runtime.ai_actions_enabled is False
        assert runtime.ai_action_tools == () or not {
            name for name in KNOWLEDGE_TOOL_NAMES
        } & {tool.tool_name for tool in runtime.ai_action_tools}

        card = make_card("Add a WBS Step", "wbs_add.html")
        store = SqliteKnowledgeStore(str(_corpus(tmp_path)))
        store.save_card(card)
        store.close()

        status, locales = _get(runtime, "/api/knowledge/locales")
        assert status.startswith("200"), status
        assert "fa" in locales["product_locales"]
        assert locales["default_language"] == "en"

        status, payload = _get(runtime, f"/api/knowledge/cards/{card.card_id}")
        assert status.startswith("200"), (status, payload)
        assert payload["title"] == "Add a WBS Step"
        assert payload["source_version"] == "26"

        status, payload = _get(runtime, "/api/knowledge/search", query="q=add+a+wbs+step")
        assert status.startswith("200"), (status, payload)
        assert [hit["card_id"] for hit in payload["hits"]] == [card.card_id]
    finally:
        runtime.close()


def _get(runtime, path: str, *, query: str = "") -> tuple[str, dict]:
    """One authorized GET against the mounted preview application."""

    seen: list = []

    def start_response(status, headers, exc_info=None):
        seen.append(status)

    body = b"".join(
        runtime.app(
            {
                "REQUEST_METHOD": "GET",
                "PATH_INFO": path,
                "QUERY_STRING": query,
                "HTTP_COOKIE": f"cp_session={_preview_session_cookie(runtime)}",
                "wsgi.input": _empty_stream(),
                "CONTENT_LENGTH": "0",
                "wsgi.url_scheme": "http",
                "SERVER_NAME": "127.0.0.1",
                "SERVER_PORT": "80",
                "HTTP_HOST": "127.0.0.1",
            },
            start_response,
        )
    )
    payload = json.loads(body.decode("utf-8")) if body else {}
    return (seen[0] if seen else "000 No Status"), payload


def _preview_session_cookie(runtime) -> str:
    return runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id


def _empty_stream():
    import io

    return io.BytesIO(b"")
