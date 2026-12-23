"""``expense.create`` / ``expense.update`` / ``expense.delete`` over the deployment's own cost register.

No stub appears in this file, for the same reason ``tests/test_ai_action_cost_tools.py`` gives one: the
claim these tools make is that the assistant's answer is the row the Expenses tab writes and reads. A
double would let the module pass while the composition stayed broken, and the defect this family could
plausibly introduce is a second cost engine -- so every expected code, revision and amount below was
printed off a real ``SQLiteCostStore`` first, and each leg compares the tool's answer against what
:class:`construction_pm.cost_api.CostAPI` itself answers for the same row.

The composition is the one ``tests/test_cost_api.py`` and ``tests/test_ai_action_cost_tools.py`` use
(``SQLiteCostStore`` + ``CostApplicationService`` + ``SQLiteTransactionManager`` over one in-memory
connection), which is also what the connector mounts. The P6-backed store that production and preview
use is covered by its own suites; where the two differ the module's own docstring says so, and nothing
here asserts a code only one of them can answer.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_cost_tools import CostReadDependencies
from construction_pm.ai_action_expense_tools import (
    EXPENSE_CREATE_FIELDS,
    EXPENSE_CREATE_REQUIRED,
    EXPENSE_DELETE_FIELDS,
    EXPENSE_DELETE_FIELD_AUDIT,
    EXPENSE_DELETE_UNDOCUMENTED,
    EXPENSE_HELP_FIELD_AUDIT,
    EXPENSE_HELP_TOPICS,
    EXPENSE_HELP_UNDOCUMENTED,
    EXPENSE_MONEY_FIELDS,
    EXPENSE_PATCH_FIELDS,
    EXPENSE_REGISTER_CODES,
    EXPENSE_TOOL_NAMES,
    EXPENSE_UPDATE_FIELDS,
    EXPENSE_WRITE_CONTRACT_VERSION,
    MONEY_TEXT_PATTERN,
    build_expense_dependencies,
    build_expense_tools,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.cost_api import COST_API_VERSION, CostAPI
from construction_pm.cost_application import CostApplicationService
from construction_pm.cost_persistence import (
    ACCRUAL_TYPES,
    EXPENSE_CATEGORIES,
    CostAccount,
    SQLiteCostStore,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT = "T-1"
PROJECT = "P-1"
REVISION = "7"
SUBJECT = "cost-owner"
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)


def context(
    *,
    roles: frozenset[str] = frozenset({"planner"}),
    revision: str = REVISION,
    project_id: str = PROJECT,
    subject_id: str = SUBJECT,
    session_id: str | None = "session-1",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT,
        project_id=project_id,
        subject_id=subject_id,
        project_revision_id=revision,
        roles=roles,
        session_id=session_id,
    )


def proposal(tool: AIActionToolDefinition, ctx: AIActionRuntimeContext) -> AIActionProposal:
    value = AIActionProposal(
        tenant_id=ctx.tenant_id,
        project_id=ctx.project_id,
        proposal_id="prop-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=ctx.subject_id,
        project_revision_id=ctx.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    value.validate()
    return value


class Harness:
    """One store, one CostAPI, one transaction manager -- read by the tools and by the test."""

    def __init__(self) -> None:
        connection = sqlite3.connect(":memory:")
        store = SQLiteCostStore(connection)
        store.initialize()
        self.connection = connection
        self.store = store
        self.transaction_manager = SQLiteTransactionManager(connection)
        self.cost_api = CostAPI(
            CostApplicationService(store, default_project_policy(), self.transaction_manager)
        )
        self.dependencies = build_expense_dependencies(
            cost_api=self.cost_api,
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
        self.tools = {
            tool.tool_name: tool
            for tool in build_expense_tools(
                dependencies=self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
                transaction_manager=self.transaction_manager,
            )
        }

    def tools_on(self, transaction_manager: object) -> tuple[AIActionToolDefinition, ...]:
        return build_expense_tools(
            dependencies=self.dependencies,
            idempotency_store=object(),
            transaction_manager=transaction_manager,
        )

    def auth(self) -> AuthorizationContext:
        return AuthorizationContext(TENANT, PROJECT, SUBJECT, frozenset({"planner"}))

    def answer(
        self,
        name: str,
        payload: dict,
        *,
        key: str = "key-1",
        ctx: AIActionRuntimeContext | None = None,
    ) -> dict:
        ctx = ctx or context()
        tool = self.tools[name]
        validated = tool.validate_payload(payload)
        tool.validate_scope(validated, ctx)
        return dict(tool.execute(validated, proposal(tool, ctx), key, ctx))

    def row(self, expense_id: str) -> dict:
        return self.cost_api.read_expense(
            tenant_id=TENANT, project_id=PROJECT, expense_id=expense_id, context=self.auth()
        )

    def history(self, expense_id: str) -> list[dict]:
        trail = self.cost_api.expense_history(
            tenant_id=TENANT, project_id=PROJECT, expense_id=expense_id, context=self.auth()
        )
        return list(trail["events"])

    def ids(self) -> list[str]:
        return [stored.expense.expense_id for stored in self.store.list_expenses(TENANT, PROJECT)]

    def seed_account(self, account_id: str = "CA-1") -> None:
        created = self.cost_api.create_account(
            CostAccount(
                tenant_id=TENANT,
                project_id=PROJECT,
                account_id=account_id,
                name="Direct costs",
                parent_account_id=None,
                description="Direct project costs",
                is_default=False,
            ),
            idempotency_key="acct-%s" % account_id,
            context=self.auth(),
            actor_id=SUBJECT,
            occurred_at=NOW,
        )
        assert "account_id" in created, created

    def seed_expense(
        self,
        expense_id: str = "EX-1",
        key: str = "seed",
        ctx: AIActionRuntimeContext | None = None,
        **changes: object,
    ) -> dict:
        payload: dict[str, object] = {
            "expense_id": expense_id,
            "name": "Concrete delivery",
            "category": "material",
            "currency": "USD",
            "activity_id": "A-1000",
        }
        payload.update(changes)
        return self.answer("expense.create", payload, key="%s-%s" % (key, expense_id), ctx=ctx)


def test_the_three_write_tools_are_the_whole_expense_surface() -> None:
    harness = Harness()
    assert tuple(harness.tools) == EXPENSE_TOOL_NAMES == (
        "expense.create", "expense.update", "expense.delete")
    expected = {
        "expense.create": ("create", EXPENSE_CREATE_REQUIRED, EXPENSE_CREATE_FIELDS),
        "expense.update": ("update", ("expense_id", "expected_revision"), EXPENSE_UPDATE_FIELDS),
        "expense.delete": ("delete", ("expense_id", "expected_revision"), EXPENSE_DELETE_FIELDS),
    }
    for name, tool in harness.tools.items():
        tool.validate()
        action, required, fields = expected[name]
        assert tool.action == action, name
        assert tool.resource_domain == "expense", name
        # Nothing in this family executes without a person: Help's own procedures end in a
        # confirmation click ("Click Yes.", printed p.60 of 68), and a proposal is that click's input.
        assert tool.requires_human_approval is True, name
        assert 0 < len(tool.description) <= 500, (name, len(tool.description))
        schema = tool.input_schema
        assert schema["type"] == "object" and schema["additionalProperties"] is False, name
        assert tuple(schema["required"]) == required, name
        assert set(schema["properties"]) == set(fields), name
        assert set(required) <= set(fields), name
        assert json.loads(json.dumps(schema)) == schema, name
    # The create audit and the create vocabulary are one list, seen two ways.
    assert set(EXPENSE_HELP_FIELD_AUDIT) == set(EXPENSE_CREATE_FIELDS), sorted(EXPENSE_HELP_FIELD_AUDIT)
    assert set(EXPENSE_DELETE_FIELD_AUDIT) | {"expense_id"} == set(EXPENSE_DELETE_FIELDS)
    assert EXPENSE_PATCH_FIELDS == EXPENSE_CREATE_FIELDS[1:], (
        "expense_id is the row's identity, not a patchable field")


def test_money_travels_as_text_and_the_register_keeps_its_own_ranges() -> None:
    """The schema's shape is the payload form; the vocabulary and the ranges stay the register's."""

    harness = Harness()
    create = harness.tools["expense.create"]
    for field in EXPENSE_MONEY_FIELDS:
        assert create.input_schema["properties"][field] == {
            "type": "string", "pattern": MONEY_TEXT_PATTERN}, field
        validated = create.validate_payload({
            "expense_id": "EX-9", "name": "n", "category": "other", "currency": "USD",
            "activity_id": "A-1", field: "12.00"})
        assert isinstance(validated[field], str) and Decimal(validated[field]) == Decimal("12.00")
    assert create.input_schema["properties"]["category"]["enum"] == list(EXPENSE_CATEGORIES)
    assert create.input_schema["properties"]["accrual_type"]["enum"] == list(ACCRUAL_TYPES)

    for label, value in (
        ("three decimals", "12.345"),
        ("an exponent", "1e3"),
        ("a float", 12.5),
        ("a negative", "-5.00"),
        ("a boolean", True),
    ):
        with pytest.raises(ValueError, match="INVALID_EXPENSE_AMOUNT"):
            create.validate_payload({
                "expense_id": "EX-9", "name": "n", "category": "other", "currency": "USD",
                "activity_id": "A-1", "planned_amount": value})
    # ``money_text`` normalizes a shorter accepted value, which is why the payload is gated by shape
    # here while the range stays the register's answer rather than a second validator.
    normalized = create.validate_payload({
        "expense_id": "EX-9", "name": "n", "category": "other", "currency": "USD",
        "activity_id": "A-1", "planned_amount": "1.0"})
    assert normalized["planned_amount"] == "1.00", normalized

    for name, payload, code in (
        ("expense.create", {"expense_id": "EX-9", "name": 5, "category": "other",
                            "currency": "USD", "activity_id": "A-1"},
         "EXPENSE_CREATE_TEXT_FIELD_INVALID"),
        ("expense.create", {"expense_id": "EX-9", "name": "n", "category": "other",
                            "currency": "USD", "activity_id": "A-1",
                            "auto_compute_actuals": "yes"}, "EXPENSE_CREATE_FLAG_INVALID"),
        ("expense.update", {"expense_id": "EX-9", "expected_revision": "1",
                            "actual_amount": "1.00"}, "INVALID_EXPECTED_COST_REVISION"),
        ("expense.update", {"expense_id": "EX-9", "expected_revision": True,
                            "actual_amount": "1.00"}, "INVALID_EXPECTED_COST_REVISION"),
        ("expense.update", {"expense_id": "EX-9", "expected_revision": 1,
                            "actual_amount": 12.5}, "INVALID_EXPENSE_AMOUNT"),
        ("expense.update", {"expense_id": "EX-9", "expected_revision": 1},
         "EXPENSE_UPDATE_NOTHING_TO_CHANGE"),
        ("expense.delete", {"expense_id": "EX-9", "expected_revision": "1"},
         "INVALID_EXPECTED_COST_REVISION"),
        ("expense.delete", {"expense_id": "EX-9", "expected_revision": 1, "reason": 4},
         "EXPENSE_DELETE_TEXT_FIELD_INVALID"),
    ):
        with pytest.raises(ValueError, match=code):
            harness.tools[name].validate_payload(payload)

    for name in EXPENSE_TOOL_NAMES:
        with pytest.raises(ValueError, match="_PAYLOAD_INVALID"):
            harness.tools[name].validate_payload(["expense_id"])


def test_create_stores_helps_three_costs_and_answers_with_the_row() -> None:
    harness = Harness()
    answer = harness.seed_expense(
        "EX-9",
        name="Concrete pump hire",
        category="equipment",
        expense_date="2026-12-01",
        accrual_type="UNIFORM",
        planned_amount=1200,
        actual_amount="300.50",
        note="two-day hire",
        vendor="Rahsaz",
    )
    row = answer["expense"]
    assert (row["planned_amount"], row["actual_amount"]) == ("1200.00", "300.50"), row
    # Help: "Remaining Cost = Budgeted or Planned Cost - Actual Cost" (printed p.24 of 79).
    assert row["remaining_amount"] == "899.50", row
    # Help: "At Completion Cost = Remaining Cost + Actual Cost" -- the register's own arithmetic.
    assert row["at_completion_amount"] == "1200.00", row
    assert row["revision"] == 1, row
    assert answer["kind"] == "expense_created"
    assert answer["contract_version"] == EXPENSE_WRITE_CONTRACT_VERSION
    assert answer["register_contract"] == COST_API_VERSION
    assert answer["scope"] == {"tenant_id": TENANT, "project_id": PROJECT}
    assert answer["derived_by_register"] == ["at_completion_amount"], (
        "remaining is an editable field on the tab, so only at-completion is a pure derivation")
    assert answer["read_back"] == {"verified": True, "revision": 1}
    assert answer["writes_performed"] == 1
    assert answer["revision_after"] == 1
    assert answer["idempotency_key_source"] == "proposal"
    assert answer["cost_account_source"] == "none"
    assert answer["provenance"] == {
        "service": "cost-api", "service_contract": COST_API_VERSION, "actor_id": SUBJECT,
        "idempotency_key": "seed-EX-9"}
    assert answer["fields_written"] == sorted(
        "expense_id name category currency activity_id expense_date accrual_type planned_amount "
        "actual_amount note vendor".split())
    assert "Budgeted or Planned Cost - Actual Cost" in answer["cost_derivation"]["remaining_amount"]
    assert "Remaining Cost + Actual Cost" in answer["cost_derivation"]["at_completion_amount"]
    # The row the tool answers with is the row the register holds, field for field.
    stored = harness.row("EX-9")
    for field in ("planned_amount", "actual_amount", "remaining_amount", "at_completion_amount",
                  "revision", "category", "currency", "expense_date", "accrual_type", "vendor",
                  "note", "name", "activity_id"):
        assert stored[field] == row[field], (field, stored[field], row[field])


def test_the_default_cost_account_is_reported_as_not_applied() -> None:
    """The one honest negative in the envelope: no cost route exposes the project record.

    The browser reads the pointer off the project (http/project_lifecycle_routes.py:6248-6261) and
    passes it at :6495; this surface passes "", so ``CostApplicationService._project_default_account``
    leaves the row untouched and the answer says so instead of implying the window's behaviour.
    """

    harness = Harness()
    answer = harness.seed_expense("EX-9", planned_amount="10.00")
    assert answer["expense"]["cost_account_id"] is None
    assert answer["cost_account_source"] == "none"
    assert answer["project_default_cost_account"].startswith("not applied:")
    assert "p.62 of 68" in answer["project_default_cost_account"]

    harness.seed_account("CA-1")
    named = harness.answer("expense.create", {
        "expense_id": "EX-11", "name": "Formwork", "category": "material", "currency": "USD",
        "activity_id": "A-2000", "cost_account_id": "CA-1"}, key="key-2")
    assert named["expense"]["cost_account_id"] == "CA-1", named["expense"]
    assert named["cost_account_source"] == "proposal"
    # An account the register does not know is the register's own refusal, not a silently dropped field.
    with pytest.raises(AIActionRuntimeError, match="COST_ACCOUNT_NOT_FOUND"):
        harness.answer("expense.create", {
            "expense_id": "EX-12", "name": "Unknown account", "category": "other",
            "currency": "USD", "activity_id": "A-2000", "cost_account_id": "CA-9"}, key="key-3")
    assert "EX-12" not in harness.ids()


def test_remaining_is_filled_only_when_the_proposal_leaves_it_blank() -> None:
    harness = Harness()
    blank = harness.seed_expense("EX-20", planned_amount="900.00")
    assert blank["expense"]["remaining_amount"] is None, blank["expense"]
    assert blank["expense"]["at_completion_amount"] is None, blank["expense"]
    filled = harness.answer("expense.update", {
        "expense_id": "EX-20", "expected_revision": 1, "actual_amount": "100.00"})
    assert filled["expense"]["remaining_amount"] == "800.00", filled["expense"]
    assert filled["expense"]["at_completion_amount"] == "900.00", filled["expense"]

    typed = harness.answer("expense.create", {
        "expense_id": "EX-30", "name": "Crane", "category": "equipment", "currency": "USD",
        "activity_id": "A-2000", "planned_amount": "500.00", "actual_amount": "200.00",
        "remaining_amount": "999.99"}, key="key-2")
    assert typed["expense"]["remaining_amount"] == "999.99", (
        "Help invites editing remaining on the tab, so a typed value stays the user's own")
    assert typed["expense"]["at_completion_amount"] == "1199.99", typed["expense"]


def test_an_update_keeps_unnamed_fields_and_advances_the_revision_by_one() -> None:
    harness = Harness()
    harness.seed_expense(
        "EX-9", planned_amount="1200.00", actual_amount="300.50", expense_date="2026-12-01",
        accrual_type="UNIFORM", vendor="Rahsaz")
    answer = harness.answer("expense.update", {
        "expense_id": "EX-9", "expected_revision": 1, "actual_amount": "400.00", "note": "revised"})
    row = answer["expense"]
    assert row["planned_amount"] == "1200.00", row
    assert row["actual_amount"] == "400.00", row
    # The register does not recompute a stored remaining cost behind the user's back: the tab edits it.
    assert row["remaining_amount"] == "899.50", row
    assert row["at_completion_amount"] == "1299.50", row
    assert answer["kind"] == "expense_updated"
    assert (answer["revision_before"], answer["revision_after"]) == (1, 2)
    assert answer["read_back"] == {"verified": True, "revision": 2}
    assert answer["fields_written"] == ["actual_amount", "note"]
    assert answer["unchanged_fields"] == sorted(set(EXPENSE_PATCH_FIELDS) - {"actual_amount", "note"})
    assert len(answer["unchanged_fields"]) == 12, answer["unchanged_fields"]
    assert harness.row("EX-9")["vendor"] == "Rahsaz"
    assert harness.row("EX-9")["expense_date"] == "2026-12-01"
    assert harness.row("EX-9")["note"] == "revised"


def test_a_stale_proposal_is_refused_before_the_register_is_reached() -> None:
    harness = Harness()
    harness.seed_expense("EX-9", planned_amount="1200.00", actual_amount="300.50")
    harness.answer("expense.update", {"expense_id": "EX-9", "expected_revision": 1,
                                      "actual_amount": "400.00"})
    before = harness.row("EX-9")
    with pytest.raises(AIActionRuntimeError, match="COST_REVISION_CONFLICT"):
        harness.answer("expense.update", {"expense_id": "EX-9", "expected_revision": 1,
                                          "actual_amount": "999.00"})
    assert harness.row("EX-9") == before, "a refused proposal must not touch the row"
    with pytest.raises(AIActionRuntimeError, match="COST_REVISION_CONFLICT"):
        harness.answer("expense.delete", {"expense_id": "EX-9", "expected_revision": 1,
                                          "reason": "stale"})
    assert harness.ids() == ["EX-9"]
    # Revision 0 is never a revision the register can have written, so it is stale rather than blank.
    with pytest.raises(AIActionRuntimeError, match="COST_REVISION_CONFLICT"):
        harness.answer("expense.update", {"expense_id": "EX-9", "expected_revision": 0,
                                          "actual_amount": "1.00"})
    assert harness.row("EX-9")["revision"] == 2


def test_update_accepts_no_reason_and_the_register_journals_an_empty_one() -> None:
    harness = Harness()
    harness.seed_expense("EX-9", planned_amount="10.00")
    for payload in (
        {"expense_id": "EX-9", "expected_revision": 1, "reason": "because"},
        {"expense_id": "EX-9", "expected_revision": 1, "at_completion_amount": "9.00"},
    ):
        with pytest.raises(ValueError, match="EXPENSE_UPDATE_FIELD_NOT_ALLOWED"):
            harness.tools["expense.update"].validate_payload(payload)
    harness.answer("expense.update", {"expense_id": "EX-9", "expected_revision": 1,
                                      "note": "revised"})
    updated = [event for event in harness.history("EX-9") if event["event_type"] == "updated"]
    assert len(updated) == 1, harness.history("EX-9")
    assert updated[0]["reason"] == "", (
        "the store journals an update with no reason, so a reason accepted here would be a field "
        "that goes nowhere")
    assert updated[0]["actor_id"] == SUBJECT


def test_delete_proves_the_row_is_gone_and_the_reason_survives_it() -> None:
    harness = Harness()
    harness.seed_expense("EX-9", planned_amount="1200.00", actual_amount="300.50")
    harness.answer("expense.update", {"expense_id": "EX-9", "expected_revision": 1,
                                      "actual_amount": "400.00"})
    answer = harness.answer("expense.delete", {
        "expense_id": "EX-9", "expected_revision": 2, "reason": "duplicate of EX-3"})
    assert answer["kind"] == "expense_deleted"
    assert answer["deleted_expense_id"] == "EX-9"
    assert answer["audit_event"] == "deleted"
    assert answer["audit_revision"] == 3
    assert answer["reason"] == "duplicate of EX-3"
    assert answer["history_events"] == 3
    assert answer["revision_before"] == 2
    assert answer["read_back"] == {"verified": True, "row_absent": True, "revision": 3}
    assert answer["writes_performed"] == 1
    # What was removed is cited from the row as it stood, not from a row that no longer exists.
    assert answer["expense"]["actual_amount"] == "400.00", answer["expense"]
    with pytest.raises(KeyError, match="EXPENSE_NOT_FOUND"):
        harness.store.get_expense(TENANT, PROJECT, "EX-9")
    assert harness.ids() == []
    trail = harness.history("EX-9")
    assert [(event["event_type"], event["revision"]) for event in trail] == [
        ("created", 1), ("updated", 2), ("deleted", 3)], trail
    assert trail[-1]["reason"] == "duplicate of EX-3"
    assert trail[-1]["actor_id"] == SUBJECT
    assert harness.row("EX-9")["code"] == "EXPENSE_NOT_FOUND"


def test_a_delete_without_a_reason_still_journals_the_deletion() -> None:
    harness = Harness()
    harness.seed_expense("EX-7", planned_amount="10.00")
    answer = harness.answer("expense.delete", {"expense_id": "EX-7", "expected_revision": 1})
    assert answer["reason"] == ""
    assert answer["audit_revision"] == 2
    assert answer["history_events"] == 2
    assert harness.history("EX-7")[-1]["event_type"] == "deleted"


def test_a_second_write_on_a_removed_row_is_the_registers_own_not_found() -> None:
    harness = Harness()
    harness.seed_expense("EX-9", planned_amount="10.00")
    harness.answer("expense.delete", {"expense_id": "EX-9", "expected_revision": 1,
                                      "reason": "obsolete"})
    with pytest.raises(AIActionRuntimeError, match="EXPENSE_NOT_FOUND"):
        harness.answer("expense.delete", {"expense_id": "EX-9", "expected_revision": 1,
                                          "reason": "again"}, key="key-2")
    with pytest.raises(AIActionRuntimeError, match="EXPENSE_NOT_FOUND"):
        harness.answer("expense.update", {"expense_id": "EX-NONE", "expected_revision": 1,
                                          "actual_amount": "1.00"}, key="key-3")
    with pytest.raises(ValueError, match="EXPENSE_DELETE_FIELD_NOT_ALLOWED"):
        harness.tools["expense.delete"].validate_payload({
            "expense_id": "EX-9", "expected_revision": 1, "note": "not a delete field"})
    assert harness.ids() == []


def test_a_replayed_key_cannot_write_the_row_twice() -> None:
    harness = Harness()
    payload = {"expense_id": "EX-1", "name": "a", "category": "other", "currency": "USD",
               "activity_id": "A-1", "planned_amount": "5.00"}
    first = harness.answer("expense.create", payload, key="K-1")
    assert first["expense"]["revision"] == 1
    # The identity gate refuses a second approval before the register's replay path is consulted.
    with pytest.raises(AIActionRuntimeError, match="EXPENSE_ALREADY_EXISTS"):
        harness.answer("expense.create", payload, key="K-1")
    assert harness.ids() == ["EX-1"]
    # The register replays the key onto the stored row instead of adding a second one.
    tool = harness.tools["expense.create"]
    validated = tool.validate_payload(payload)
    ctx = context()
    again = dict(tool.execute(validated, proposal(tool, ctx), "K-1", ctx))
    assert again["expense"]["revision"] == 1, again["expense"]
    assert harness.ids() == ["EX-1"]
    with pytest.raises(AIActionRuntimeError, match="COST_IDEMPOTENCY_KEY_REUSE"):
        harness.answer("expense.create", dict(payload, expense_id="EX-2", name="b"), key="K-1")
    assert harness.ids() == ["EX-1"]


def test_the_scope_comes_from_the_session_and_never_from_the_payload() -> None:
    harness = Harness()
    with pytest.raises(AIActionRuntimeError, match="EXPENSE_WRITE_NOT_AUTHORIZED"):
        harness.seed_expense("EX-11", ctx=context(roles=frozenset({"viewer"})))
    with pytest.raises(AIActionRuntimeError, match="EXPENSE_PROJECT_SCOPE_REQUIRED"):
        harness.seed_expense("EX-11", ctx=context(project_id=""))
    for revision in ("07", "-1", "x", ""):
        with pytest.raises(AIActionRuntimeError, match="EXPENSE_PROJECT_REVISION_INVALID"):
            harness.seed_expense("EX-11", ctx=context(revision=revision))
    for name, smuggled in (
        ("expense.create", {"tenant_id": "T-2", "project_id": "P-2", "expense_id": "EX-9",
                            "name": "n", "category": "other", "currency": "USD",
                            "activity_id": "A-1"}),
        ("expense.update", {"expense_id": "EX-9", "expected_revision": 1, "actor_id": "someone-else",
                            "note": "x"}),
        ("expense.delete", {"expense_id": "EX-9", "expected_revision": 1,
                            "idempotency_key": "hand-written"}),
    ):
        with pytest.raises(ValueError, match="_FIELD_NOT_ALLOWED"):
            harness.tools[name].validate_payload(smuggled)
    tool = harness.tools["expense.create"]
    validated = tool.validate_payload({
        "expense_id": "EX-9", "name": "n", "category": "other", "currency": "USD",
        "activity_id": "A-1"})
    ctx = context()
    tool.validate_scope(validated, ctx)
    borrowed = AIActionProposal(
        tenant_id=TENANT, project_id=PROJECT, proposal_id="prop-1", tool_name=tool.tool_name,
        action=tool.action, requires_human_approval=True, requested_by="someone-else",
        project_revision_id=REVISION, resource_domain=tool.resource_domain)
    with pytest.raises(AIActionRuntimeError, match="EXPENSE_TOOL_SCOPE_MISMATCH"):
        tool.execute(validated, borrowed, "key-9", ctx)
    assert harness.ids() == []


def test_the_register_vocabulary_answers_the_fields_the_tools_pass_through() -> None:
    """Shape is checked here; the vocabulary and the ranges are ``Expense.validate``'s own answer."""

    harness = Harness()
    for field, value, code in (
        ("category", "capital", "INVALID_EXPENSE_CATEGORY"),
        ("currency", "usd", "INVALID_EXPENSE_CURRENCY"),
        ("accrual_type", "LINEAR", "INVALID_EXPENSE_ACCRUAL_TYPE"),
        ("expense_date", "2026-13-40", "INVALID_EXPENSE_DATE"),
    ):
        with pytest.raises(AIActionRuntimeError, match=code):
            harness.seed_expense("EX-V", key=field, **{field: value})
        assert harness.ids() == [], (field, harness.ids())
    for payload in (
        {"expense_id": "EX-10", "name": "no activity", "category": "other", "currency": "USD"},
        {"expense_id": "EX-10", "name": "blank activity", "category": "other", "currency": "USD",
         "activity_id": "   "},
        {"name": "no id", "category": "other", "currency": "USD", "activity_id": "A-1"},
        {"expense_id": "  ", "name": "blank id", "category": "other", "currency": "USD",
         "activity_id": "A-1"},
    ):
        with pytest.raises(ValueError, match="EXPENSE_CREATE_FIELD_REQUIRED"):
            harness.tools["expense.create"].validate_payload(payload)
    for payload in (
        {"expense_id": "EX-10", "name": "extra", "category": "other", "currency": "USD",
         "activity_id": "A-1", "reason": "no"},
        {"expense_id": "EX-10", "name": "read only", "category": "other", "currency": "USD",
         "activity_id": "A-1", "at_completion_amount": "9.00"},
    ):
        with pytest.raises(ValueError, match="EXPENSE_CREATE_FIELD_NOT_ALLOWED"):
            harness.tools["expense.create"].validate_payload(payload)


def test_every_code_the_module_publishes_exists_in_the_register_it_defers_to() -> None:
    """No invented refusal: each published code is a string one of the two cost stores can answer."""

    src = Path(__file__).resolve().parents[1] / "src" / "construction_pm"
    stores = (
        (src / "cost_persistence.py").read_text(encoding="utf-8")
        + (src / "cost_expense_store.py").read_text(encoding="utf-8")
    )
    for code in EXPENSE_REGISTER_CODES:
        assert code in stores, "%s is not a code either store can answer" % code
    for code in (
        "INVALID_EXPENSE_AMOUNT", "INVALID_EXPENSE_CATEGORY", "INVALID_EXPENSE_CURRENCY",
        "INVALID_EXPENSE_DATE", "INVALID_EXPENSE_ACCRUAL_TYPE", "INVALID_EXPECTED_COST_REVISION",
    ):
        assert code in stores, code


def test_an_answer_is_json_safe_because_money_never_travels_as_a_decimal() -> None:
    harness = Harness()
    answer = harness.seed_expense("EX-9", planned_amount="1200.00", actual_amount="300.50")
    money = {field: answer["expense"][field]
             for field in EXPENSE_MONEY_FIELDS + ("at_completion_amount",)}
    assert all(isinstance(value, str) for value in money.values()), money
    assert money == {"planned_amount": "1200.00", "actual_amount": "300.50",
                     "remaining_amount": "899.50", "at_completion_amount": "1200.00"}, money
    dumped = json.dumps(answer, ensure_ascii=False)
    round_tripped = json.loads(dumped)
    # The row and the provenance survive the trip unchanged; the runtime stores this bytes, not the
    # module's objects, so a Decimal anywhere in the answer would fail here rather than in production.
    assert round_tripped["expense"] == answer["expense"]
    assert round_tripped["provenance"] == answer["provenance"]
    assert round_tripped["read_back"] == answer["read_back"]
    assert round_tripped["derived_by_register"] == ["at_completion_amount"]
    assert round_tripped["help_basis"]["cubi_extension"] == list(EXPENSE_HELP_UNDOCUMENTED)
    assert "G57535-02" in dumped and "G57529-01" in dumped, "an answer that stops naming its corpora"


def test_the_help_basis_is_published_on_every_answer() -> None:
    harness = Harness()
    create = harness.seed_expense("EX-9", planned_amount="10.00")
    update = harness.answer("expense.update", {"expense_id": "EX-9", "expected_revision": 1,
                                               "actual_amount": "1.00"})
    verdicts = {name: str(entry["verdict"]) for name, entry in EXPENSE_HELP_FIELD_AUDIT.items()}
    for answer in (create, update):
        basis = answer["help_basis"]
        assert basis["topics"] == {k: dict(v) for k, v in EXPENSE_HELP_TOPICS.items()}
        assert basis["fields"] == {k: dict(v) for k, v in EXPENSE_HELP_FIELD_AUDIT.items()}
        assert basis["cubi_extension"] == list(EXPENSE_HELP_UNDOCUMENTED)
        assert basis["cubi_extension"] == [
            name for name, verdict in verdicts.items() if verdict == "extension"]
    assert sorted(EXPENSE_HELP_UNDOCUMENTED) == ["currency", "expense_date", "expense_id", "wbs_id"]
    assert sum(1 for verdict in verdicts.values() if verdict == "documented") == 11
    delete = harness.answer("expense.delete", {"expense_id": "EX-9", "expected_revision": 2,
                                               "reason": "gone"})
    assert delete["help_basis"]["fields"] == {
        k: dict(v) for k, v in EXPENSE_DELETE_FIELD_AUDIT.items()}
    assert delete["help_basis"]["cubi_extension"] == list(EXPENSE_DELETE_UNDOCUMENTED) == [
        "expected_revision", "reason"]


def test_the_builder_refuses_a_transaction_manager_it_cannot_match_to_the_register() -> None:
    harness = Harness()
    for manager in (
        SQLiteTransactionManager(sqlite3.connect(":memory:")),
        object(),
    ):
        with pytest.raises(AIActionRuntimeError,
                           match="AI_ACTION_EXPENSE_TOOL_TRANSACTION_CONNECTION_MISMATCH"):
            harness.tools_on(manager)
    # The manager the register was composed with is the one the read-back proof means something under.
    assert tuple(t.tool_name for t in harness.tools_on(harness.transaction_manager)) == (
        EXPENSE_TOOL_NAMES)


def test_building_the_tools_writes_nothing() -> None:
    """No statement runs at composition time, which is where the deployed runtime builds this bag."""

    connection = sqlite3.connect(":memory:")
    store = SQLiteCostStore(connection)
    store.initialize()
    manager = SQLiteTransactionManager(connection)
    api = CostAPI(CostApplicationService(store, default_project_policy(), manager))
    listed = api.list_expenses(
        tenant_id=TENANT, project_id=PROJECT,
        context=AuthorizationContext(TENANT, PROJECT, SUBJECT, frozenset({"planner"})))
    assert listed.get("code") in (None, ""), listed
    before = len(store.list_expenses(TENANT, PROJECT))
    build_expense_tools(
        dependencies=build_expense_dependencies(
            cost_api=api, authorization_policy=default_project_policy(), clock=lambda: NOW),
        idempotency_store=object(),
        transaction_manager=manager,
    )
    assert len(store.list_expenses(TENANT, PROJECT)) == before == 0


# -- the doors the family is reachable through ----------------------------------------------------


def _registry_bags(conn: sqlite3.Connection, manager: SQLiteTransactionManager):
    """The deployed composition in miniature: one CostAPI, read and write bags over the same store."""

    api = CostAPI(CostApplicationService(SQLiteCostStore(conn), default_project_policy(), manager))
    return (
        CostReadDependencies(cost_api=api, authorization_policy=default_project_policy()),
        build_expense_dependencies(
            cost_api=api, authorization_policy=default_project_policy(), clock=lambda: NOW),
    )


def test_the_registry_publishes_the_three_writes_only_when_mounted() -> None:
    """``build_ai_action_tools`` is the one place a family becomes reachable, so the mount is read
    back rather than asserted in prose: over one connection and one CostAPI, the cost read bag alone
    publishes no expense id and adding ``expenses=`` publishes exactly the three beside it."""

    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    manager = SQLiteTransactionManager(conn)
    SQLiteCostStore(conn).initialize()
    cost, expenses = _registry_bags(conn, manager)
    without = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=manager,
        cost=cost,
    )
    with_writes = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=manager,
        cost=cost,
        expenses=expenses,
    )
    names = {tool.tool_name for tool in with_writes}
    assert set(EXPENSE_TOOL_NAMES) <= names, sorted(names)
    assert names - {tool.tool_name for tool in without} == set(EXPENSE_TOOL_NAMES)
    by_name = {tool.tool_name: tool for tool in with_writes}
    for name in EXPENSE_TOOL_NAMES:
        tool = by_name[name]
        assert tool.action == name.split(".", 1)[1], tool.action
        assert tool.resource_domain == "expense", tool.resource_domain
        # A write the engineer has not approved is a refusal the family cannot negotiate around by
        # mounting, so the gate travels with the id rather than with a caller's choice.
        assert tool.requires_human_approval is True
        assert canonical_permission_for(tool.tool_name) == "project.write"
        tool.validate()
        assert len(tool.description) <= 500, (name, len(tool.description))
        assert tool.input_schema["additionalProperties"] is False


def test_the_gateway_registers_the_writes_as_gated_proposals() -> None:
    """Registration is the assertion: ``CapabilityRegistry.register`` validates the contract, so an
    unmapped permission or an unusable schema fails here instead of shrinking what Qoder can see."""

    conn = sqlite3.connect(":memory:")
    manager = SQLiteTransactionManager(conn)
    SQLiteCostStore(conn).initialize()
    _, expenses = _registry_bags(conn, manager)
    for tool in build_expense_tools(
        dependencies=expenses,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=manager,
    ):
        contract = register_tools_as_capabilities(CapabilityRegistry(), (tool,))[0]
        name = tool.tool_name
        expected = "destructive" if name.endswith(".delete") else "write"
        # Derived, not declared: the class is what the tool's own verb means to the Gateway
        # (_SIDE_EFFECT_MAP at qoder_capability_registration.py:32-40), and it is the same class that
        # binds the contract to the proposal path and makes it revision-ordered.
        assert contract.capability_id == name
        assert contract.side_effect == expected, contract.side_effect
        assert contract.revision_required is True
        assert contract.permission == "project.write"
        assert contract.service_binding == f"ai_action_runtime.propose:{name}"
        assert contract.approval_mode == "human"
        assert contract.supported_hosts == ("qoder", "internal")


def test_the_connector_qoder_launches_discovers_the_expense_writes(tmp_path, monkeypatch) -> None:
    """The stdio entry point, not a test-built server.

    An expense capability the connector cannot list is one the engineer never sees, so discovery runs
    on the composition ``python -m construction_pm.mcp_server_cli`` actually starts, over the database
    that bootstraps its own cost register.
    """

    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(connector, config=None, **kwargs) -> None:
        # ``main`` hands the loop a factory now, so the bundle is resolved here the way
        # ``MCPServer._resolve_connector`` resolves it: no registry exists until it is called.
        bundle = connector() if callable(connector) else {"gateway": connector}
        captured["gateway"] = bundle["gateway"]

    monkeypatch.setenv("CUBI_MCP_DB", str(tmp_path / "cubi-mcp.db"))
    monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    mcp_server_cli.main()
    contracts = {
        contract.capability_id: contract for contract in captured["gateway"].registry.snapshot()
    }
    assert set(EXPENSE_TOOL_NAMES) <= set(contracts), sorted(contracts)
    for name in EXPENSE_TOOL_NAMES:
        assert contracts[name].permission == "project.write", contracts[name].permission
        # The grant matches what the register itself asks: CostApplicationService._authorize_write
        # (cost_application.py:469/:478) is the check the Expenses tab's own POST/PUT/PATCH/DELETE
        # routes reach through the session's AuthorizationContext
        # (http/project_lifecycle_routes.py:6226-6240), so the contract cannot open a door the
        # served surface would refuse.
        assert contracts[name].approval_mode == "human"


def test_the_expense_writes_reach_the_preview_composition(tmp_path) -> None:
    """Composition only: the native assistant's catalog is built by ``preview/runtime.py`` over the
    preview app's own CostAPI, which is the seam the write tools defer to for every amount."""

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    try:
        runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
        try:
            names = {tool.tool_name for tool in runtime.ai_action_tools}
            assert set(EXPENSE_TOOL_NAMES) <= names, sorted(names)
            by_name = {tool.tool_name: tool for tool in runtime.ai_action_tools}
            for name in EXPENSE_TOOL_NAMES:
                assert by_name[name].requires_human_approval is True
        finally:
            runtime.close()
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)

