"""``cost.read`` over the deployment's own Cost API, on a real store.

No stub appears in this file. The reason is the specific claim the family makes: that the assistant's
answer is the same bytes the ``/cost`` routes answer with. A double would let the tool pass while the
composition stayed broken, and the one defect this family could plausibly introduce is a second cost
engine -- so the amounts are compared against what :class:`construction_pm.cost_api.CostAPI` itself
returns, from the same call, in :func:`test_the_envelope_carries_the_api_rows_unchanged`.

The store composition below is the one ``tests/test_cost_api.py`` uses (``SQLiteCostStore`` +
``CostApplicationService`` + ``SQLiteTransactionManager`` over one in-memory connection), so an
expense here is a stored expense with a real revision and a real Help-shaped remaining cost.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_cost_tools import (
    COST_READ_CONTRACT_VERSION,
    COST_READ_MODES,
    COST_TOOL_NAMES,
    MAX_EXPENSE_ROWS,
    CostReadDependencies,
    build_cost_read_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.cost_api import COST_API_VERSION, CostAPI
from construction_pm.cost_application import CostApplicationService
from construction_pm.cost_persistence import CostAccount, Expense, SQLiteCostStore

TENANT = "T-1"
PROJECT = "P-1"
REVISION = 7
NOW = datetime(2026, 11, 12, 12, 0, tzinfo=timezone.utc)


def account(**changes: object) -> CostAccount:
    values = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "account_id": "CA-1",
        "name": "Direct costs",
        "parent_account_id": None,
        "description": "Direct project costs",
        "is_default": False,
    }
    values.update(changes)
    return CostAccount(**values)


def expense(**changes: object) -> Expense:
    values = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "expense_id": "EX-1",
        "name": "Concrete delivery",
        "category": "material",
        "currency": "USD",
        "activity_id": "A-1000",
        "wbs_id": "WBS-1",
        "cost_account_id": "CA-1",
        "expense_date": "2026-11-01",
        "accrual_type": "START",
        "planned_amount": Decimal("1000.00"),
        "actual_amount": Decimal("900.00"),
        "remaining_amount": None,
        "note": "Batch 4",
    }
    values.update(changes)
    return Expense(**values)


class Harness:
    """One store, one CostAPI, read both by the tool and by the test."""

    def __init__(self) -> None:
        connection = sqlite3.connect(":memory:")
        store = SQLiteCostStore(connection)
        store.initialize()
        self.cost_api = CostAPI(
            CostApplicationService(
                store, default_project_policy(), SQLiteTransactionManager(connection)
            )
        )
        self.tool = build_cost_read_tool(
            deps=CostReadDependencies(
                cost_api=self.cost_api, authorization_policy=default_project_policy()
            ),
            idempotency_store=object(),
            transaction_manager=object(),
        )

    def write_auth(self) -> AuthorizationContext:
        return AuthorizationContext(TENANT, PROJECT, "cost-owner", frozenset({"planner"}))

    def seed(self, *rows: Expense, accounts: tuple[CostAccount, ...] = ()) -> None:
        for row in accounts:
            self.cost_api.create_account(
                row,
                idempotency_key=f"acct-{row.account_id}",
                context=self.write_auth(),
                actor_id="cost-owner",
                occurred_at=NOW,
            )
        for row in rows:
            created = self.cost_api.create_expense(
                row,
                idempotency_key=f"exp-{row.expense_id}",
                context=self.write_auth(),
                actor_id="cost-owner",
                occurred_at=NOW,
            )
            assert "expense_id" in created, created


def context(
    *,
    roles: frozenset[str] = frozenset({"planner"}),
    revision: str = str(REVISION),
    session_id: str | None = "session-1",
    project_id: str = PROJECT,
    subject_id: str = "cost-owner",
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


def answer(tool: AIActionToolDefinition, ctx: AIActionRuntimeContext, payload: dict) -> dict:
    validated = tool.validate_payload(payload)
    tool.validate_scope(validated, ctx)
    return dict(tool.execute(validated, proposal(tool, ctx), "key-1", ctx))


@pytest.fixture()
def seeded() -> Harness:
    harness = Harness()
    harness.seed(
        expense(),
        expense(
            expense_id="EX-2",
            name="Site hut rental",
            category="subcontract",
            currency="USD",
            activity_id="A-1001",
            planned_amount=Decimal("500.00"),
            actual_amount=Decimal("120.00"),
            accrual_type="UNIFORM",
        ),
        expense(
            expense_id="EX-3",
            name="Surveyor",
            category="labor",
            currency="IRR",
            activity_id=None,
            planned_amount=None,
            actual_amount=Decimal("4000000.00"),
            accrual_type="END",
        ),
        accounts=(account(), account(account_id="CA-2", name="Subcontract", parent_account_id="CA-1")),
    )
    return harness


# ------------------------------------------------------------------ the contract


def test_the_family_registers_one_read_id_without_approval() -> None:
    tool = Harness().tool
    assert COST_TOOL_NAMES == ("cost.read",)
    assert tool.tool_name == "cost.read"
    assert tool.action == "read"
    assert tool.resource_domain == "cost"
    assert tool.requires_human_approval is False
    tool.validate()


def test_the_input_schema_lists_only_the_modes_the_service_can_answer() -> None:
    schema = Harness().tool.input_schema or {}
    assert schema["type"] == "object"
    assert schema["properties"]["mode"]["enum"] == list(COST_READ_MODES)
    # No write field is offered, and the schema's keys are exactly what validate_payload accepts.
    from construction_pm.ai_action_cost_tools import _ALLOWED_FIELDS

    assert set(schema["properties"]) == set(_ALLOWED_FIELDS)


# ---------------------------------------------------------------- the expenses leg


def test_the_envelope_carries_the_api_rows_unchanged(seeded: Harness) -> None:
    """The pass-through claim, tested as identity against the same service's own answer."""

    direct = seeded.cost_api.list_expenses(
        tenant_id=TENANT, project_id=PROJECT, context=seeded.write_auth()
    )
    result = answer(seeded.tool, context(), {"mode": "expenses", "limit": MAX_EXPENSE_ROWS})

    assert result["contract_version"] == COST_READ_CONTRACT_VERSION
    assert result["status"] == "read"
    assert result["source_contract_version"] == COST_API_VERSION
    assert result["refusal"] is None
    # Same rows, same order, same strings: this module adds none and edits none.
    assert result["expenses"] == direct["expenses"]
    assert result["provenance"]["amounts_recomputed"] is False


def test_helps_expense_triple_arrives_as_the_api_states_it(seeded: Harness) -> None:
    rows = {row["expense_id"]: row for row in answer(seeded.tool, context(), {})["expenses"]}

    first = rows["EX-1"]
    assert first["planned_amount"] == "1000.00"
    assert first["actual_amount"] == "900.00"
    # Written blank, returned as Help's formula: G57535-02 page 23 says Remaining = Planned - Actual,
    # and the canonical write boundary applied it. Neither the tool nor this test did the subtraction.
    assert first["remaining_amount"] == "100.00"
    assert first["accrual_type"] == "START"
    assert rows["EX-2"]["remaining_amount"] == "380.00"


def test_an_unanswered_amount_stays_none_rather_than_becoming_zero(seeded: Harness) -> None:
    rows = {row["expense_id"]: row for row in answer(seeded.tool, context(), {})["expenses"]}

    third = rows["EX-3"]
    assert third["planned_amount"] is None
    assert third["actual_amount"] == "4000000.00"
    # Help's formula has no planned side to subtract from, so the store leaves it unanswered too.
    assert third["remaining_amount"] is None


def test_the_store_vocabulary_is_reported_not_rewritten(seeded: Harness) -> None:
    from construction_pm.cost_persistence import EXPENSE_CATEGORIES

    result = answer(seeded.tool, context(), {})
    assert result["accrual_vocabulary"] == ["START", "END", "UNIFORM"]
    assert result["category_vocabulary"] == list(EXPENSE_CATEGORIES)
    assert all(row["accrual_type"] in result["accrual_vocabulary"] for row in result["expenses"])
    assert all(row["category"] in result["category_vocabulary"] for row in result["expenses"])


def test_a_page_is_named_as_a_page(seeded: Harness) -> None:
    result = answer(seeded.tool, context(), {"limit": 2})
    assert len(result["expenses"]) == 2
    assert result["row_count_total"] == 3
    assert result["truncated"] is True

    whole = answer(seeded.tool, context(), {"limit": MAX_EXPENSE_ROWS})
    assert whole["truncated"] is False
    assert whole["row_count_total"] == 3


def test_the_apis_own_filters_are_the_only_narrowing(seeded: Harness) -> None:
    by_category = answer(seeded.tool, context(), {"category": "material"})
    assert [row["expense_id"] for row in by_category["expenses"]] == ["EX-1"]
    assert by_category["filters_applied"] == {"category": "material"}

    by_account = answer(seeded.tool, context(), {"cost_account_id": "CA-2"})
    assert by_account["expenses"] == []
    assert by_account["row_count_total"] == 0
    # An empty answer is a read, not an abstention: only a refusal carries a code.
    assert by_account["status"] == "read"
    assert by_account["refusal"] is None


def test_a_search_uses_the_stores_matching_and_says_so(seeded: Harness) -> None:
    result = answer(seeded.tool, context(), {"search": "Surveyor"})
    assert [row["expense_id"] for row in result["expenses"]] == ["EX-3"]


# ------------------------------------------------------------------- other modes


def test_one_expense_by_id_carries_the_whole_record(seeded: Harness) -> None:
    result = answer(seeded.tool, context(), {"mode": "expense", "expense_id": "EX-2"})
    assert result["expense"]["name"] == "Site hut rental"
    assert result["expense"]["revision"] == 1
    assert result["row_count_total"] == 1
    assert result["expenses"] == []


def test_the_summary_is_the_per_currency_triple_it_already_returns(seeded: Harness) -> None:
    direct = seeded.cost_api.summary(
        tenant_id=TENANT, project_id=PROJECT, context=seeded.write_auth()
    )
    result = answer(seeded.tool, context(), {"mode": "summary"})
    assert result["currencies"] == direct["currencies"]
    assert {row["currency"] for row in result["currencies"]} == {"USD", "IRR"}
    usd = next(row for row in result["currencies"] if row["currency"] == "USD")
    assert usd == {
        "currency": "USD",
        "planned_amount": "1500.00",
        "actual_amount": "1020.00",
        "remaining_amount": "480.00",
        "expense_count": 2,
    }


def test_accounts_come_back_flat_with_their_parent_ids(seeded: Harness) -> None:
    result = answer(seeded.tool, context(), {"mode": "accounts"})
    assert result["account_shape"] == "flat_with_parent_ids"
    assert [row["account_id"] for row in result["cost_accounts"]] == ["CA-1", "CA-2"]
    assert result["cost_accounts"][1]["parent_account_id"] == "CA-1"
    assert result["row_count_total"] == 2


def test_a_whole_project_read_refuses_the_filters_it_does_not_take(seeded: Harness) -> None:
    for mode in ("summary", "accounts"):
        with pytest.raises(AIActionRuntimeError) as excinfo:
            answer(seeded.tool, context(), {"mode": mode, "category": "material"})
        assert str(excinfo.value).endswith(f"{mode}:category")
        assert "FILTER_NOT_APPLICABLE" in str(excinfo.value)


# --------------------------------------------------------------------- refusals


def test_a_cost_api_error_dict_becomes_a_refusal_not_an_empty_answer(seeded: Harness) -> None:
    """The trap this family inherits: the Cost API returns its refusals rather than raising them.

    ``read_expense`` for a missing id answers with ``{"code": ..., "category": ...}``. Copied
    straight into the envelope that would read as a well-formed record; ignored, it would read as
    "no such expense in this project", which is a different claim entirely.
    """
    direct = seeded.cost_api.read_expense(
        tenant_id=TENANT, project_id=PROJECT, expense_id="EX-404", context=seeded.write_auth()
    )
    assert direct["code"] == "EXPENSE_NOT_FOUND"

    result = answer(seeded.tool, context(), {"mode": "expense", "expense_id": "EX-404"})
    assert result["status"] == "refused"
    assert result["refusal"]["code"] == direct["code"]
    assert result["refusal"]["category"] == direct["category"]
    assert result["refusal"]["retryable"] is bool(direct["retryable"])
    assert result["expense"] is None


def test_a_scope_with_nothing_in_it_answers_empty_rather_than_refusing(seeded: Harness) -> None:
    """The read is scoped to the caller's project, and an empty project is a real answer.

    ``EX-1`` exists in ``P-1`` only. Asking as ``P-OTHER`` must not see it and must not pretend to
    be denied: a refusal would hide the difference between "you cannot read this" and "this project
    has no expenses", which is the difference a planner acts on.
    """
    result = answer(seeded.tool, context(project_id="P-OTHER"), {})
    assert result["status"] == "read"
    assert result["refusal"] is None
    assert result["expenses"] == []
    assert result["row_count_total"] == 0
    assert result["scope"] == {"tenant_id": TENANT, "project_id": "P-OTHER"}


def test_a_caller_without_the_read_grant_is_refused_before_any_store_lookup() -> None:
    tool = Harness().tool
    with pytest.raises(AIActionRuntimeError) as excinfo:
        answer(tool, context(roles=frozenset({"observer"})), {})
    assert "AI_ACTION_COST_READ_NOT_AUTHORIZED" in str(excinfo.value)


def test_a_missing_session_is_refused_at_scope_not_at_execution() -> None:
    tool = Harness().tool
    ctx = context(session_id=None)
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_scope(tool.validate_payload({}), ctx)
    assert "SESSION_REQUIRED" in str(excinfo.value)


def test_a_proposal_from_another_subject_never_reaches_the_store(seeded: Harness) -> None:
    ctx = context()
    validated = seeded.tool.validate_payload({})
    stolen = AIActionProposal(
        tenant_id=ctx.tenant_id,
        project_id=ctx.project_id,
        proposal_id="prop-2",
        tool_name="cost.read",
        action="read",
        requires_human_approval=False,
        requested_by="someone-else",
        project_revision_id=ctx.project_revision_id,
        resource_domain="cost",
    )
    with pytest.raises(AIActionRuntimeError) as excinfo:
        seeded.tool.execute(validated, stolen, "key-1", ctx)
    assert "SCOPE_MISMATCH" in str(excinfo.value)


@pytest.mark.parametrize(
    "field",
    ["planned_amount_to_create", "record_actual", "delete_expense", "update_note", "post_cost"],
)
def test_a_write_shaped_request_is_refused_by_name(seeded: Harness, field: str) -> None:
    """The same service can write, so the read tool says which field it will not accept."""

    with pytest.raises(AIActionRuntimeError) as excinfo:
        seeded.tool.validate_payload({"mode": "expenses", field: "x"})
    assert "WRITE_FIELD_UNSUPPORTED" in str(excinfo.value)
    assert field in str(excinfo.value)


def test_an_unknown_harmless_field_is_still_refused(seeded: Harness) -> None:
    with pytest.raises(AIActionRuntimeError) as excinfo:
        seeded.tool.validate_payload({"mode": "expenses", "budget_line": "x"})
    assert "AI_ACTION_COST_READ_PAYLOAD_INVALID" in str(excinfo.value)


def test_mode_and_limit_are_validated_rather_than_defaulted_silently(seeded: Harness) -> None:
    with pytest.raises(AIActionRuntimeError) as bad_mode:
        seeded.tool.validate_payload({"mode": "ledger"})
    assert "MODE_INVALID" in str(bad_mode.value)

    with pytest.raises(AIActionRuntimeError) as bad_id_mode:
        seeded.tool.validate_payload({"mode": "summary", "expense_id": "EX-1"})
    assert "EXPENSE_ID_NOT_APPLICABLE" in str(bad_id_mode.value)

    with pytest.raises(AIActionRuntimeError) as no_id:
        seeded.tool.validate_payload({"mode": "expense"})
    assert "EXPENSE_ID_REQUIRED" in str(no_id.value)

    for limit in (0, -1, MAX_EXPENSE_ROWS + 1, "10", True):
        with pytest.raises(AIActionRuntimeError):
            seeded.tool.validate_payload({"limit": limit})


def test_the_absent_expense_id_rather_than_an_empty_one_is_normalised(seeded: Harness) -> None:
    with pytest.raises(AIActionRuntimeError):
        seeded.tool.validate_payload({"mode": "expense", "expense_id": "   "})
    # A filter nobody typed is dropped, not sent to the store as "".
    validated = seeded.tool.validate_payload({"mode": "expenses", "category": " material "})
    assert validated["category"] == "material"


# ------------------------------------------------------------------- mounting


def test_the_registry_mounts_only_over_a_supplied_cost_api(seeded: Harness) -> None:
    from construction_pm.ai_action_tool_registry import build_ai_action_tools

    mounted = build_ai_action_tools(
        idempotency_store=object(),
        transaction_manager=object(),
        cost=CostReadDependencies(
            cost_api=seeded.cost_api, authorization_policy=default_project_policy()
        ),
    )
    assert "cost.read" in {tool.tool_name for tool in mounted}

    # Without a Cost API the id is absent, and this registry says so by refusing to build an empty
    # catalogue rather than advertising a tool that can only decline.
    with pytest.raises(AIActionRuntimeError) as empty:
        build_ai_action_tools(idempotency_store=object(), transaction_manager=object())
    assert "AI_ACTION_TOOL_REGISTRY_EMPTY" in str(empty.value)


def test_what_is_not_covered_is_named_in_the_payload(seeded: Harness) -> None:
    result = answer(seeded.tool, context(), {})
    assert result["omitted_surfaces"]["expense_history"] == "audit.read"
    assert result["omitted_surfaces"]["spending_plan"].startswith("not mounted")
