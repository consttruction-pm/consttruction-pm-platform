from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.cost_expense_store import (
    LegacyExpenseConflict,
    P6ExpenseCostStore,
    initialize_cost_expense_schema,
)
from construction_pm.cost_persistence import (
    CostAccount,
    CostIdempotencyReuse,
    CostRevisionConflict,
    Expense,
    SQLiteCostStore,
    StoredCostAccount,
)
from construction_pm.p6_expense_repository import SQLiteP6ExpenseRepository
from construction_pm.backend_p0.models import BackendScope

TENANT = "tenant-cost-register"
PROJECT = "project-cost-register"
NOW = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
ACTOR = "user-planner"


def _connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _store(
    connection: sqlite3.Connection,
    *,
    activities: set[str] | None = None,
    wbs: set[str] | None = None,
    revision: int = 3,
) -> P6ExpenseCostStore:
    store = P6ExpenseCostStore(
        SQLiteCostStore(connection),
        connection,
        dialect="sqlite",
        revision_resolver=lambda tenant_id, project_id: revision,
        activity_exists=(
            None
            if activities is None
            else lambda tenant_id, project_id, activity_id: activity_id in activities
        ),
        wbs_exists=(
            None
            if wbs is None
            else lambda tenant_id, project_id, wbs_id: wbs_id in wbs
        ),
    )
    store.initialize()
    return store


def _expense(**overrides) -> Expense:
    values = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "expense_id": "EXP-1",
        "name": "Concrete",
        "category": "material",
        "currency": "USD",
        "activity_id": "A100",
        "wbs_id": "WBS-1",
        "cost_account_id": None,
        "expense_date": "2026-11-15",
        "accrual_type": "START",
        "planned_amount": Decimal("1000.00"),
        "actual_amount": Decimal("600.00"),
        "remaining_amount": Decimal("400.00"),
        "note": "delivered",
    }
    values.update(overrides)
    return Expense(**values)


def _account(account_id: str = "CA-1") -> CostAccount:
    return CostAccount(TENANT, PROJECT, account_id, "Civil")


def test_expense_lifecycle_is_revisioned_and_audited() -> None:
    connection = _connection()
    store = _store(connection, activities={"A100"}, wbs={"WBS-1"})
    created = store.create_expense(
        _expense(), idempotency_key="idem-1", actor_id=ACTOR, occurred_at=NOW
    )
    assert created.revision == 1
    assert created.expense == _expense()

    # The same call replays; a different payload under the same key conflicts.
    replay = store.create_expense(
        _expense(), idempotency_key="idem-1", actor_id=ACTOR, occurred_at=NOW
    )
    assert replay == created
    with pytest.raises(CostIdempotencyReuse):
        store.create_expense(
            _expense(name="Different"),
            idempotency_key="idem-1",
            actor_id=ACTOR,
            occurred_at=NOW,
        )

    updated = store.update_expense(
        _expense(actual_amount=Decimal("750.00")),
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    assert updated.revision == 2
    assert updated.expense.actual_amount == Decimal("750.00")
    with pytest.raises(CostRevisionConflict):
        store.update_expense(
            _expense(actual_amount=Decimal("1.00")),
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )

    events = store.expense_history(TENANT, PROJECT, "EXP-1")
    assert [(event.revision, event.event_type) for event in events] == [
        (1, "created"),
        (2, "updated"),
    ]

    store.delete_expense(
        tenant_id=TENANT,
        project_id=PROJECT,
        expense_id="EXP-1",
        expected_revision=2,
        actor_id=ACTOR,
        occurred_at=NOW,
        reason="cancelled",
    )
    with pytest.raises(KeyError):
        store.get_expense(TENANT, PROJECT, "EXP-1")
    assert store.expense_history(TENANT, PROJECT, "EXP-1")[-1].event_type == "deleted"


def test_expense_is_visible_to_the_p6_native_reader_with_project_revision() -> None:
    connection = _connection()
    store = _store(connection, revision=7, activities={"A100"}, wbs={"WBS-1"})
    store.create_expense(
        _expense(), idempotency_key="idem-visible", actor_id=ACTOR, occurred_at=NOW
    )
    reader = SQLiteP6ExpenseRepository(connection)
    listed = reader.list(BackendScope(TENANT, PROJECT, 7))
    assert [item.expense_id for item in listed] == ["EXP-1"]
    assert listed[0].planned_cost == Decimal("1000.00")
    assert listed[0].actual_cost == Decimal("600.00")
    assert listed[0].remaining_cost == Decimal("400.00")
    # A different project revision is a different snapshot and sees nothing.
    assert reader.list(BackendScope(TENANT, PROJECT, 8)) == ()


def test_unknown_activity_or_wbs_is_rejected_not_stored() -> None:
    connection = _connection()
    store = _store(connection, activities={"A100"}, wbs={"WBS-1"})
    with pytest.raises(ValueError, match="EXPENSE_ACTIVITY_NOT_FOUND"):
        store.create_expense(
            _expense(activity_id="A404"),
            idempotency_key="idem-bad-activity",
            actor_id=ACTOR,
            occurred_at=NOW,
        )
    with pytest.raises(ValueError, match="EXPENSE_WBS_NOT_FOUND"):
        store.create_expense(
            _expense(wbs_id="WBS-404"),
            idempotency_key="idem-bad-wbs",
            actor_id=ACTOR,
            occurred_at=NOW,
        )
    assert store.list_expenses(TENANT, PROJECT) == ()


def test_account_in_use_cannot_be_deleted_and_children_are_respected() -> None:
    connection = _connection()
    store = _store(connection)
    store.create_account(_account(), idempotency_key="acct-1", actor_id=ACTOR, occurred_at=NOW)
    store.create_expense(
        _expense(cost_account_id="CA-1"),
        idempotency_key="idem-account",
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    with pytest.raises(ValueError, match="COST_ACCOUNT_IN_USE"):
        store.delete_account(
            tenant_id=TENANT,
            project_id=PROJECT,
            account_id="CA-1",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )

    store.create_account(
        _account("CA-2"), idempotency_key="acct-2", actor_id=ACTOR, occurred_at=NOW
    )
    store.update_account(
        CostAccount(TENANT, PROJECT, "CA-2", "Civil child", parent_account_id="CA-1"),
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    with pytest.raises(ValueError, match="COST_ACCOUNT_HAS_CHILDREN"):
        store.delete_account(
            tenant_id=TENANT,
            project_id=PROJECT,
            account_id="CA-1",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )


def test_p6_native_rows_outside_the_editable_contract_are_not_relabelled() -> None:
    connection = _connection()
    store = _store(connection)
    connection.execute(
        "INSERT INTO p6_expense (tenant_id, project_id, project_revision, expense_id, "
        "name, category, planned_cost, currency) VALUES (?,?,?,?,?,?,?,?)",
        (TENANT, PROJECT, 3, "P6-IMPORT-1", "Imported", "Equipment", "10.00", "USD"),
    )
    connection.execute(
        "INSERT INTO p6_expense (tenant_id, project_id, project_revision, expense_id, "
        "name, category, planned_cost, currency) VALUES (?,?,?,?,?,?,?,?)",
        (TENANT, PROJECT, 3, "P6-IMPORT-2", "Imported no currency", "other", "10.00", None),
    )
    assert store.list_expenses(TENANT, PROJECT) == ()
    with pytest.raises(KeyError, match="EXPENSE_NOT_READABLE"):
        store.get_expense(TENANT, PROJECT, "P6-IMPORT-1")
    # The P6-native reader still sees both rows.
    reader = SQLiteP6ExpenseRepository(connection)
    assert {item.expense_id for item in reader.list(BackendScope(TENANT, PROJECT, 3))} == {
        "P6-IMPORT-1",
        "P6-IMPORT-2",
    }


def test_legacy_project_expense_rows_are_copied_without_being_removed() -> None:
    connection = _connection()
    legacy = SQLiteCostStore(connection)
    legacy.initialize()
    legacy.create_expense(
        _expense(cost_account_id=None),
        idempotency_key="legacy-idem",
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    store = P6ExpenseCostStore(legacy, connection, dialect="sqlite", revision_resolver=lambda t, p: 5)
    store.initialize()

    first = store.migrate_legacy_expenses()
    assert (first.copied, first.already_present) == (1, 0)
    assert store.get_expense(TENANT, PROJECT, "EXP-1").expense == _expense()

    # The source table is untouched and holds the same fact.
    assert legacy.get_expense(TENANT, PROJECT, "EXP-1").expense == _expense()
    assert connection.execute("SELECT COUNT(*) FROM project_expense").fetchone()[0] == 1

    second = store.migrate_legacy_expenses()
    assert (second.copied, second.already_present) == (0, 1)


def test_legacy_migration_fails_closed_on_disagreement() -> None:
    connection = _connection()
    legacy = SQLiteCostStore(connection)
    legacy.initialize()
    legacy.create_expense(
        _expense(cost_account_id=None),
        idempotency_key="legacy-idem",
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    store = P6ExpenseCostStore(legacy, connection, dialect="sqlite", revision_resolver=lambda t, p: 5)
    store.initialize()
    store.create_expense(
        _expense(name="Authoritative", cost_account_id=None),
        idempotency_key="register-idem",
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    with pytest.raises(LegacyExpenseConflict, match="LEGACY_EXPENSE_CONFLICT"):
        store.migrate_legacy_expenses()
    # Nothing from the conflicting legacy row was written.
    stored = store.get_expense(TENANT, PROJECT, "EXP-1")
    assert stored.expense.name == "Authoritative"


def test_writes_refuse_when_no_project_revision_resolver_is_configured() -> None:
    """A row stamped for a revision no reader asks for must not be written."""

    connection = _connection()
    store = P6ExpenseCostStore(SQLiteCostStore(connection), connection, dialect="sqlite")
    store.initialize()
    with pytest.raises(ValueError, match="COST_PROJECT_REVISION_UNRESOLVED"):
        store.create_expense(
            _expense(), idempotency_key="idem-no-revision", actor_id=ACTOR, occurred_at=NOW
        )
    assert store.list_expenses(TENANT, PROJECT) == ()


def test_account_delete_uses_the_dialect_placeholder() -> None:
    """The Postgres path must not emit SQLite ``?`` placeholders."""

    class _RecordingConnection:
        def __init__(self) -> None:
            self.statements: list[str] = []

        def execute(self, statement: str, params=()):  # noqa: ANN001 - test stub
            self.statements.append(statement)
            return _RecordingCursor()

    class _RecordingCursor:
        rowcount = 1

        def fetchone(self):
            return (0,)

        def fetchall(self):
            return ()

    class _Accounts:
        def initialize(self) -> None:
            return None

        def get_account(self, tenant_id, project_id, account_id):
            return StoredCostAccount(CostAccount(tenant_id, project_id, account_id, "Civil"), 1)

    connection = _RecordingConnection()
    store = P6ExpenseCostStore(_Accounts(), connection, dialect="postgres")
    store.delete_account(
        tenant_id=TENANT,
        project_id=PROJECT,
        account_id="CA-1",
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    assert connection.statements, "no statement was executed"
    for statement in connection.statements:
        assert "?" not in statement, statement
        assert "%s" in statement, statement
    assert any("account_json::jsonb" in statement for statement in connection.statements)


def test_schema_initialization_is_idempotent_for_preexisting_table() -> None:
    connection = _connection()
    SQLiteP6ExpenseRepository(connection)
    for _ in range(2):
        initialize_cost_expense_schema(connection, dialect="sqlite")
    columns = {
        row[1] for row in connection.execute("PRAGMA table_info(p6_expense)").fetchall()
    }
    assert {
        "cost_account_id",
        "accrual_type",
        "record_revision",
        "idempotency_key",
        "fingerprint",
    } <= columns