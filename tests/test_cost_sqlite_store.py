from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.cost_persistence import (
    EXPENSE_CATEGORIES,
    CostAccount,
    CostIdempotencyReuse,
    CostPersistenceError,
    CostRevisionConflict,
    Expense,
    SQLiteCostStore,
    money_text,
    parse_cost_amount,
    parse_cost_date,
)

NOW = datetime(2026, 11, 12, 9, 30, tzinfo=timezone.utc)


def account(**changes: object) -> CostAccount:
    values = {
        "tenant_id": "T-1",
        "project_id": "P-1",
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
        "tenant_id": "T-1",
        "project_id": "P-1",
        "expense_id": "EX-1",
        "name": "Concrete delivery",
        "category": "material",
        "currency": "USD",
        "activity_id": "A-1000",
        "wbs_id": "WBS-1",
        "cost_account_id": None,
        "expense_date": "2026-11-01",
        "accrual_type": "START",
        "planned_amount": Decimal("12000.00"),
        "actual_amount": Decimal("11800.00"),
        "remaining_amount": Decimal("200.00"),
        "note": "Batch 4",
    }
    values.update(changes)
    return Expense(**values)


@pytest.fixture()
def store() -> SQLiteCostStore:
    connection = sqlite3.connect(":memory:")
    store = SQLiteCostStore(connection)
    store.initialize()
    return store


def test_amount_and_date_parsing_reject_non_decimal_inputs() -> None:
    assert parse_cost_amount("12.30", code="BAD") == Decimal("12.30")
    assert parse_cost_amount(12, code="BAD") == Decimal("12")
    for value in (12.3, True, None, "1e3", "12.345", "NaN", "Infinity", ""):
        with pytest.raises(CostPersistenceError, match="BAD"):
            parse_cost_amount(value, code="BAD")
    with pytest.raises(CostPersistenceError, match="BAD"):
        parse_cost_amount("-1.00", code="BAD")
    assert parse_cost_amount("-1.00", code="BAD", allow_negative=True) == Decimal("-1.00")
    assert money_text(Decimal("7")) == "7.00"
    assert parse_cost_date("2026-11-12", code="BAD") == "2026-11-12"
    for value in ("2026-13-01", "12/11/2026", "", None):
        with pytest.raises(CostPersistenceError, match="BAD"):
            parse_cost_date(value, code="BAD")


def test_create_account_is_idempotent_and_rejects_conflicting_replays(store) -> None:
    first = store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    replay = store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    assert first == replay
    assert first.revision == 1

    with pytest.raises(CostIdempotencyReuse, match="COST_IDEMPOTENCY_KEY_REUSE"):
        store.create_account(
            account(name="Tampered"),
            idempotency_key="k-1",
            actor_id="u-1",
            occurred_at=NOW,
        )
    with pytest.raises(ValueError, match="COST_ACCOUNT_ALREADY_EXISTS"):
        store.create_account(account(), idempotency_key="k-2", actor_id="u-1", occurred_at=NOW)


def test_account_hierarchy_rejects_unknown_parents_and_cycles(store) -> None:
    store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    store.create_account(
        account(account_id="CA-2", name="Concrete", parent_account_id="CA-1"),
        idempotency_key="k-2",
        actor_id="u-1",
        occurred_at=NOW,
    )
    with pytest.raises(ValueError, match="COST_ACCOUNT_PARENT_NOT_FOUND"):
        store.create_account(
            account(account_id="CA-3", parent_account_id="CA-404"),
            idempotency_key="k-3",
            actor_id="u-1",
            occurred_at=NOW,
        )
    with pytest.raises(ValueError, match="COST_ACCOUNT_HIERARCHY_CYCLE"):
        store.update_account(
            account(parent_account_id="CA-2"),
            expected_revision=1,
            actor_id="u-1",
            occurred_at=NOW,
        )
    with pytest.raises(CostPersistenceError, match="COST_ACCOUNT_SELF_PARENT"):
        account(parent_account_id="CA-1").validate()


def test_default_account_is_unique_and_clears_the_previous_default(store) -> None:
    store.create_account(
        account(is_default=True), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW
    )
    store.create_account(
        account(account_id="CA-2", name="Concrete", is_default=True),
        idempotency_key="k-2",
        actor_id="u-1",
        occurred_at=NOW,
    )
    rows = {item.account.account_id: item for item in store.list_accounts("T-1", "P-1")}
    assert rows["CA-2"].account.is_default is True
    assert rows["CA-1"].account.is_default is False
    assert rows["CA-1"].revision == 2
    events = store.account_history("T-1", "P-1", "CA-1")
    assert [event.event_type for event in events] == ["created", "default_cleared"]

    changed = store.set_default_account(
        tenant_id="T-1",
        project_id="P-1",
        account_id="CA-1",
        expected_revision=2,
        actor_id="u-2",
        occurred_at=NOW,
    )
    flags = {item.account.account_id: item.account.is_default for item in changed}
    assert flags == {"CA-1": True, "CA-2": False}


def test_account_update_and_delete_are_revision_guarded(store) -> None:
    store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    store.create_account(
        account(account_id="CA-2", name="Concrete", parent_account_id="CA-1"),
        idempotency_key="k-2",
        actor_id="u-1",
        occurred_at=NOW,
    )
    updated = store.update_account(
        account(name="Direct project costs"),
        expected_revision=1,
        actor_id="u-2",
        occurred_at=NOW,
    )
    assert updated.revision == 2
    with pytest.raises(CostRevisionConflict, match="COST_REVISION_CONFLICT"):
        store.update_account(account(name="Stale"), expected_revision=1, actor_id="u-2", occurred_at=NOW)
    with pytest.raises(ValueError, match="COST_ACCOUNT_HAS_CHILDREN"):
        store.delete_account(
            tenant_id="T-1",
            project_id="P-1",
            account_id="CA-1",
            expected_revision=2,
            actor_id="u-2",
            occurred_at=NOW,
        )
    store.delete_account(
        tenant_id="T-1",
        project_id="P-1",
        account_id="CA-2",
        expected_revision=1,
        actor_id="u-2",
        occurred_at=NOW,
    )
    with pytest.raises(KeyError, match="COST_ACCOUNT_NOT_FOUND"):
        store.get_account("T-1", "P-1", "CA-2")
    assert [event.event_type for event in store.account_history("T-1", "P-1", "CA-2")] == [
        "created",
        "deleted",
    ]


def test_account_referenced_by_an_expense_cannot_be_deleted(store) -> None:
    store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    store.create_expense(
        expense(cost_account_id="CA-1"),
        idempotency_key="e-1",
        actor_id="u-1",
        occurred_at=NOW,
    )
    with pytest.raises(ValueError, match="COST_ACCOUNT_IN_USE"):
        store.delete_account(
            tenant_id="T-1",
            project_id="P-1",
            account_id="CA-1",
            expected_revision=1,
            actor_id="u-1",
            occurred_at=NOW,
        )


def test_expense_create_lists_with_filters_and_audits(store) -> None:
    store.create_expense(expense(), idempotency_key="e-1", actor_id="u-1", occurred_at=NOW)
    store.create_expense(
        expense(
            expense_id="EX-2",
            name="Excavator rental",
            category="equipment",
            currency="EUR",
            activity_id="A-2000",
        ),
        idempotency_key="e-2",
        actor_id="u-1",
        occurred_at=NOW,
    )

    def ids(**kwargs: object) -> list[str]:
        return [
            item.expense.expense_id
            for item in store.list_expenses("T-1", "P-1", **kwargs)
        ]

    assert ids() == ["EX-1", "EX-2"]
    assert ids(category="equipment") == ["EX-2"]
    assert ids(activity_id="A-1000") == ["EX-1"]
    assert ids(search="excavator") == ["EX-2"]
    assert store.list_expenses("T-2", "P-1") == ()
    assert [event.event_type for event in store.expense_history("T-1", "P-1", "EX-1")] == [
        "created"
    ]


def test_expense_update_conflict_delete_and_history_after_delete(store) -> None:
    store.create_expense(expense(), idempotency_key="e-1", actor_id="u-1", occurred_at=NOW)
    updated = store.update_expense(
        expense(name="Concrete delivery revised", actual_amount=Decimal("12000.00")),
        expected_revision=1,
        actor_id="u-2",
        occurred_at=NOW,
    )
    assert updated.revision == 2
    with pytest.raises(CostRevisionConflict, match="COST_REVISION_CONFLICT"):
        store.update_expense(expense(name="Stale"), expected_revision=1, actor_id="u-2", occurred_at=NOW)
    store.delete_expense(
        tenant_id="T-1",
        project_id="P-1",
        expense_id="EX-1",
        expected_revision=2,
        actor_id="u-2",
        occurred_at=NOW,
        reason="duplicate entry",
    )
    with pytest.raises(KeyError, match="EXPENSE_NOT_FOUND"):
        store.get_expense("T-1", "P-1", "EX-1")
    events = store.expense_history("T-1", "P-1", "EX-1")
    assert [(event.revision, event.event_type) for event in events] == [
        (1, "created"),
        (2, "updated"),
        (3, "deleted"),
    ]
    assert events[-1].reason == "duplicate entry"


def test_invalid_expense_documents_are_rejected_before_insert(store) -> None:
    store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    for bad in (
        expense(category="travel"),
        expense(currency="usd"),
        expense(expense_date="2026-02-30"),
        expense(accrual_type="MIDDLE"),
        expense(planned_amount=Decimal("1.005")),
        expense(cost_account_id="CA-404"),
        expense(name="   "),
    ):
        with pytest.raises((CostPersistenceError, ValueError)):
            store.create_expense(bad, idempotency_key="bad", actor_id="u-1", occurred_at=NOW)
    with pytest.raises(CostPersistenceError, match="INVALID_COST_AUDIT_TIMESTAMP"):
        store.create_expense(
            expense(),
            idempotency_key="e-1",
            actor_id="u-1",
            occurred_at=datetime(2026, 11, 12),
        )
    assert set(EXPENSE_CATEGORIES) == {
        "labor",
        "material",
        "equipment",
        "subcontract",
        "overhead",
        "other",
    }
    assert store.list_expenses("T-1", "P-1") == ()


def test_accrual_type_is_an_editable_category_field(store) -> None:
    store.create_expense(
        expense(accrual_type="START"), idempotency_key="e-1", actor_id="u-1", occurred_at=NOW
    )
    stored = store.get_expense("T-1", "P-1", "EX-1")
    assert stored.expense.accrual_type == "START"
    updated = store.update_expense(
        expense(accrual_type="UNIFORM"),
        expected_revision=1,
        actor_id="u-2",
        occurred_at=NOW,
    )
    assert updated.revision == 2
    assert updated.expense.accrual_type == "UNIFORM"
    assert [event.event_type for event in store.expense_history("T-1", "P-1", "EX-1")] == [
        "created",
        "updated",
    ]


def test_legacy_expense_json_with_invented_accrual_date_reads_without_a_category(store) -> None:
    import json

    # A row written before accrual was modelled as the P6 category stored an
    # invented accrual_date and no accrual_type. Reading it must not invent a
    # category; the field comes back as None while the rest of the record survives.
    payload = expense().as_dict()
    payload.pop("accrual_type")
    payload["accrual_date"] = "2026-11-02"
    store.connection.execute(
        "INSERT INTO project_expense "
        "(tenant_id,project_id,expense_id,idempotency_key,fingerprint,revision,expense_json) "
        "VALUES (?,?,?,?,?,?,?)",
        ("T-1", "P-1", "EX-1", "legacy", "x", 1, json.dumps(payload)),
    )
    stored = store.get_expense("T-1", "P-1", "EX-1")
    assert stored.expense.accrual_type is None
    assert stored.expense.name == "Concrete delivery"
    assert stored.expense.actual_amount == Decimal("11800.00")


def test_usage_counts_the_legacy_register_and_a_merge_moves_its_pointer(store) -> None:
    """The store the MCP connector mounts had no replacement branch at all.

    Before this, deleting an account that only activity or budget rows referenced was refused by the
    ``project_expense`` count alone, and an account a legacy expense did reference could not be retired at
    all: the caller had no way to say "move them to CA-2" (:13977-13978). Expense rows live in
    ``expense_json`` here, so the merge is a document rewrite rather than a column update.
    """

    store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    store.create_account(
        account(account_id="CA-2", name="Subcontract"), idempotency_key="k-2", actor_id="u-1", occurred_at=NOW
    )
    store.create_expense(
        expense(cost_account_id="CA-1"), idempotency_key="e-1", actor_id="u-1", occurred_at=NOW
    )
    usage = store.account_usage("T-1", "P-1", "CA-1")
    assert usage["expenses"] == 1
    # Carriers this database does not mount answer zero, they do not raise no such table.
    assert usage["activities"] == 0 and usage["budget_lines"] == 0
    assert usage["child_accounts"] == 0
    moved = store.delete_account(
        tenant_id="T-1",
        project_id="P-1",
        account_id="CA-1",
        expected_revision=1,
        actor_id="u-1",
        occurred_at=NOW,
        reason="retiring Civil",
        replacement_account_id="CA-2",
    )
    assert moved["expenses"] == 1
    assert store.get_expense("T-1", "P-1", "EX-1").expense.cost_account_id == "CA-2"
    with pytest.raises(KeyError, match="COST_ACCOUNT_NOT_FOUND"):
        store.get_account("T-1", "P-1", "CA-1")
    events = store.account_history("T-1", "P-1", "CA-1")
    assert [event.event_type for event in events] == ["created", "merged"]
    assert events[-1].reason == "retiring Civil -> CA-2"


def test_merge_on_the_legacy_store_refuses_its_own_id_and_an_unknown_replacement(store) -> None:
    store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    store.create_expense(
        expense(cost_account_id="CA-1"), idempotency_key="e-1", actor_id="u-1", occurred_at=NOW
    )
    with pytest.raises(ValueError, match="COST_ACCOUNT_MERGE_TARGET_IS_SOURCE"):
        store.delete_account(
            tenant_id="T-1",
            project_id="P-1",
            account_id="CA-1",
            expected_revision=1,
            actor_id="u-1",
            occurred_at=NOW,
            replacement_account_id="CA-1",
        )
    with pytest.raises(KeyError, match="COST_ACCOUNT_NOT_FOUND"):
        store.delete_account(
            tenant_id="T-1",
            project_id="P-1",
            account_id="CA-1",
            expected_revision=1,
            actor_id="u-1",
            occurred_at=NOW,
            replacement_account_id="CA-MISSING",
        )
    assert store.get_account("T-1", "P-1", "CA-1").revision == 1
    assert store.get_expense("T-1", "P-1", "EX-1").expense.cost_account_id == "CA-1"


def test_merge_on_the_legacy_store_carries_the_default_marker(store) -> None:
    """The primitive is shared, so the register the MCP connector mounts answers identically.

    Its merge used to delete the row that held the project's only Default marker, which left this register
    with no default at all - the same silent loss the authoritative register showed in the browser witness.
    """

    store.create_account(account(), idempotency_key="k-1", actor_id="u-1", occurred_at=NOW)
    store.create_account(
        account(account_id="CA-2", name="Subcontract"), idempotency_key="k-2", actor_id="u-1", occurred_at=NOW
    )
    store.set_default_account(
        tenant_id="T-1",
        project_id="P-1",
        account_id="CA-1",
        expected_revision=1,
        actor_id="u-1",
        occurred_at=NOW,
    )
    moved = store.delete_account(
        tenant_id="T-1",
        project_id="P-1",
        account_id="CA-1",
        expected_revision=2,
        actor_id="u-1",
        occurred_at=NOW,
        reason="retiring the default",
        replacement_account_id="CA-2",
    )
    assert moved["default_marker"] == 1, moved
    survivor = store.get_account("T-1", "P-1", "CA-2")
    assert survivor.account.is_default is True and survivor.revision == 2, survivor
    assert [
        item.account.account_id
        for item in store.list_accounts("T-1", "P-1")
        if item.account.is_default
    ] == ["CA-2"]
    assert [event.event_type for event in store.account_history("T-1", "P-1", "CA-2")] == [
        "created",
        "default_changed",
    ]
