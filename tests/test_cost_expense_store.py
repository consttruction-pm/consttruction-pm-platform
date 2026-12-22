from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.cost_expense_store import (
    LegacyExpenseConflict,
    P6ExpenseCostStore,
    initialize_cost_expense_schema,
    migrate_legacy_project_expenses,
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

def _carrier_tables(connection: sqlite3.Connection, account_id: str = "CA-A") -> None:
    """The two registers Help counts, created with only the columns the cost store touches.

    ``activity_master`` and ``project_budget_line`` are owned by other modules; the merge counts them and
    re-points them, and nothing else. Creating them here is what lets the witness assert a non-zero count,
    which is the half that catches a wrong table or column name.
    """

    connection.execute(
        "CREATE TABLE activity_master (tenant_id TEXT, project_id TEXT, activity_id TEXT,"
        " record_revision INTEGER, cost_account_id TEXT)"
    )
    connection.execute(
        "CREATE TABLE project_budget_line (tenant_id TEXT, project_id TEXT, budget_line_id TEXT,"
        " revision INTEGER, line_json TEXT)"
    )
    connection.execute(
        "INSERT INTO activity_master VALUES (?,?,?,?,?)", (TENANT, PROJECT, "A100", 4, account_id)
    )
    connection.execute(
        "INSERT INTO project_budget_line VALUES (?,?,?,?,?)",
        (
            TENANT,
            PROJECT,
            "BL-1",
            2,
            json.dumps({"budget_line_id": "BL-1", "cost_account_id": account_id}),
        ),
    )


def test_account_usage_counts_activity_and_budget_assignments_the_old_check_ignored() -> None:
    """Help :13975-13976 says "activities or projects", and only expenses were counted.

    The control is the interesting part: with no expense row at all, an account an activity and a budget
    line both point at used to delete cleanly, leaving both pointing at a row that no longer exists.
    """

    connection = _connection()
    store = _store(connection)
    _carrier_tables(connection)
    store.create_account(_account("CA-A"), idempotency_key="acct-a", actor_id=ACTOR, occurred_at=NOW)

    assert store.account_usage(TENANT, PROJECT, "CA-A") == {
        "activities": 1,
        "expenses": 0,
        "budget_lines": 1,
        "child_accounts": 0,
    }
    with pytest.raises(ValueError, match="COST_ACCOUNT_IN_USE"):
        store.delete_account(
            tenant_id=TENANT,
            project_id=PROJECT,
            account_id="CA-A",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )
    assert store.get_account(TENANT, PROJECT, "CA-A").account.account_id == "CA-A"


def test_account_usage_answers_zero_for_registers_not_mounted_in_this_database() -> None:
    """A cost-only deployment must still be able to retire an unused account.

    Without the guard the read raises ``no such table: activity_master`` inside Help's dialog. A row in a
    mounted carrier is counted by the test above, so this is absence tolerance and not a swallowed error.
    """

    connection = _connection()
    store = _store(connection)
    store.create_account(_account("CA-A"), idempotency_key="acct-a", actor_id=ACTOR, occurred_at=NOW)
    assert store.account_usage(TENANT, PROJECT, "CA-A") == {
        "activities": 0,
        "expenses": 0,
        "budget_lines": 0,
        "child_accounts": 0,
    }
    store.delete_account(
        tenant_id=TENANT,
        project_id=PROJECT,
        account_id="CA-A",
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    with pytest.raises(KeyError):
        store.get_account(TENANT, PROJECT, "CA-A")


def test_select_replacement_account_moves_each_assignment_then_retires_the_source() -> None:
    """The "Select Replacement Account" branch of :13977-13978, measured on every carrier."""

    connection = _connection()
    store = _store(connection, activities={"A100"}, wbs={"WBS-1"})
    _carrier_tables(connection)
    store.create_account(_account("CA-A"), idempotency_key="acct-a", actor_id=ACTOR, occurred_at=NOW)
    replacement = store.create_account(
        _account("CA-B"), idempotency_key="acct-b", actor_id=ACTOR, occurred_at=NOW
    )
    store.create_expense(
        _expense(cost_account_id="CA-A"),
        idempotency_key="idem-assign",
        actor_id=ACTOR,
        occurred_at=NOW,
    )

    moved = store.delete_account(
        tenant_id=TENANT,
        project_id=PROJECT,
        account_id="CA-A",
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
        reason="retiring Civil",
        replacement_account_id="CA-B",
    )
    assert moved == {"activities": 1, "expenses": 1, "budget_lines": 1, "default_marker": 0}

    assert (
        connection.execute(
            "SELECT cost_account_id FROM activity_master WHERE activity_id='A100'"
        ).fetchone()[0]
        == "CA-B"
    )
    assert (
        json.loads(
            connection.execute(
                "SELECT line_json FROM project_budget_line WHERE budget_line_id='BL-1'"
            ).fetchone()[0]
        )["cost_account_id"]
        == "CA-B"
    )
    assert {
        row[0]
        for row in connection.execute("SELECT cost_account_id FROM p6_expense").fetchall()
    } == {"CA-B"}
    assert [item.account.account_id for item in store.list_accounts(TENANT, PROJECT)] == ["CA-B"]
    # The replacement keeps its own revision: what moved was a pointer, not the account record.
    assert store.get_account(TENANT, PROJECT, "CA-B").revision == replacement.revision
    events = store.account_history(TENANT, PROJECT, "CA-A")
    assert [event.event_type for event in events] == ["created", "merged"]
    assert events[-1].reason == "retiring Civil -> CA-B"
    # The destination records nothing: its row is unchanged, and an audit row here would imply a revision
    # the account never took.
    assert [event.event_type for event in store.account_history(TENANT, PROJECT, "CA-B")] == ["created"]


def test_merge_carries_the_register_default_marker_onto_the_replacement() -> None:
    """Help's replacement branch moves what the account held; the register's marker is one of them.

    ``project_cost_account.is_default`` is a column of this register, and ``set_default_account`` already
    rewrites it in a single transaction, so a merge that deleted the marked row without carrying the marker
    left the project with no default cost account at all - the answer the browser witness recorded on this
    unit's first head, where merging the register default returned 200 and the marker disappeared with it.
    """

    connection = _connection()
    store = _store(connection)
    store.create_account(_account("CA-A"), idempotency_key="acct-a", actor_id=ACTOR, occurred_at=NOW)
    store.create_account(_account("CA-B"), idempotency_key="acct-b", actor_id=ACTOR, occurred_at=NOW)
    store.set_default_account(
        tenant_id=TENANT,
        project_id=PROJECT,
        account_id="CA-A",
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
    )

    moved = store.delete_account(
        tenant_id=TENANT,
        project_id=PROJECT,
        account_id="CA-A",
        expected_revision=2,
        actor_id=ACTOR,
        occurred_at=NOW,
        reason="retiring the default",
        replacement_account_id="CA-B",
    )
    assert moved["default_marker"] == 1, moved

    survivor = store.get_account(TENANT, PROJECT, "CA-B")
    assert survivor.account.is_default is True, survivor
    assert survivor.revision == 2, survivor
    columns = connection.execute(
        "SELECT is_default, account_json FROM project_cost_account WHERE account_id='CA-B'"
    ).fetchone()
    assert columns[0] == 1 and json.loads(columns[1])["is_default"] is True, columns
    with pytest.raises(KeyError):
        store.get_account(TENANT, PROJECT, "CA-A")
    assert [
        item.account.account_id
        for item in store.list_accounts(TENANT, PROJECT)
        if item.account.is_default
    ] == ["CA-B"]
    # The target's history says why it became the default; the source's says the merge retired it.
    target_events = store.account_history(TENANT, PROJECT, "CA-B")
    assert [event.event_type for event in target_events] == ["created", "default_changed"]
    assert target_events[-1].reason == "default <- CA-A"
    source_events = store.account_history(TENANT, PROJECT, "CA-A")
    assert [event.event_type for event in source_events] == [
        "created",
        "default_changed",
        "merged",
    ]


def test_merge_guards_children_target_itself_and_a_stale_revision() -> None:
    connection = _connection()
    store = _store(connection)
    _carrier_tables(connection)
    store.create_account(_account("CA-A"), idempotency_key="acct-a", actor_id=ACTOR, occurred_at=NOW)
    store.create_account(_account("CA-B"), idempotency_key="acct-b", actor_id=ACTOR, occurred_at=NOW)
    store.update_account(
        CostAccount(TENANT, PROJECT, "CA-B", "Civil child", parent_account_id="CA-A"),
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    # Help names no rule for a subtree under a merge, so the existing refusal stands for both branches.
    with pytest.raises(ValueError, match="COST_ACCOUNT_HAS_CHILDREN"):
        store.delete_account(
            tenant_id=TENANT,
            project_id=PROJECT,
            account_id="CA-A",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
            replacement_account_id="CA-B",
        )
    store.create_account(_account("CA-C"), idempotency_key="acct-c", actor_id=ACTOR, occurred_at=NOW)
    with pytest.raises(ValueError, match="COST_ACCOUNT_MERGE_TARGET_IS_SOURCE"):
        store.delete_account(
            tenant_id=TENANT,
            project_id=PROJECT,
            account_id="CA-C",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
            replacement_account_id="CA-C",
        )
    with pytest.raises(KeyError, match="COST_ACCOUNT_NOT_FOUND"):
        store.delete_account(
            tenant_id=TENANT,
            project_id=PROJECT,
            account_id="CA-C",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
            replacement_account_id="NOPE-404",
        )
    with pytest.raises(CostRevisionConflict):
        store.delete_account(
            tenant_id=TENANT,
            project_id=PROJECT,
            account_id="CA-C",
            expected_revision=99,
            actor_id=ACTOR,
            occurred_at=NOW,
            replacement_account_id="CA-B",
        )
    assert {item.account.account_id for item in store.list_accounts(TENANT, PROJECT)} == {
        "CA-A",
        "CA-B",
        "CA-C",
    }


def test_merge_moves_the_legacy_mirror_too_or_the_next_boot_migration_would_abort() -> None:
    """The boot migration compares every field of a legacy row against its register twin.

    ``migrate_legacy_project_expenses`` raises ``LegacyExpenseConflict`` on a disagreement (:887-894) and
    ``cost_account_id`` is part of that signature (:983), so a merge that repointed only ``p6_expense``
    would boot the preview runtime into an abort over the merge it had just made. The first block below
    measures that hazard instead of asserting it; the measured control is skipping the mirror rewrite for a
    database that also mounts the authoritative register, which fails this test on the moved count.
    """

    connection = _connection()
    store = _store(connection)
    for account_id in ("CA-A", "CA-B"):
        store.create_account(
            _account(account_id),
            idempotency_key=f"acct:{account_id}",
            actor_id=ACTOR,
            occurred_at=NOW,
        )
    store.create_expense(
        _expense(cost_account_id="CA-A"),
        idempotency_key="exp-1",
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    legacy = SQLiteCostStore(connection)
    legacy.create_expense(
        _expense(cost_account_id="CA-A"),
        idempotency_key="legacy-exp-1",
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    connection.execute(
        "UPDATE p6_expense SET cost_account_id='CA-B' WHERE expense_id='EXP-1'"
    )
    with pytest.raises(LegacyExpenseConflict):
        migrate_legacy_project_expenses(connection, revision_resolver=None)
    connection.execute(
        "UPDATE p6_expense SET cost_account_id='CA-A' WHERE expense_id='EXP-1'"
    )
    moved = store.delete_account(
        tenant_id=TENANT,
        project_id=PROJECT,
        account_id="CA-A",
        expected_revision=1,
        actor_id=ACTOR,
        occurred_at=NOW,
        replacement_account_id="CA-B",
    )
    assert moved["expenses"] == 1
    assert moved["legacy_expenses"] == 1
    assert [
        json.loads(row[0])["cost_account_id"]
        for row in connection.execute(
            "SELECT expense_json FROM project_expense WHERE expense_id='EXP-1'"
        ).fetchall()
    ] == ["CA-B"]
    result = migrate_legacy_project_expenses(connection, revision_resolver=None)
    assert (result.copied, result.already_present) == (0, 1)
