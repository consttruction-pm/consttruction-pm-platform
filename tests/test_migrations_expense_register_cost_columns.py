"""Step 86 gives an already-deployed database the expense register's cost columns.

F-17, measured by line 4 on the canonical Postgres runtime: ``GET
/api/projects/<pid>/p6/expenses`` answered a bare ``500 INTERNAL_ERROR`` -- the
shape ``production_web.py``'s catch-all writes when nothing in the route handles
the exception, unlike the route-level envelope with ``message_key``. The raised
error is ``psycopg.errors.UndefinedColumn``, and the columns are ``vendor`` and
``auto_compute_actuals``: Help's Expenses-tab pair that COST-001 (``a2ed959c8``,
#2672, 2026-12-22) added to both expense stores' DDL, in the commit that also put
them into every read -- ``_SELECT`` in ``cost_expense_store`` and the
``get``/``list``/``upsert`` statements in ``p6_expense_repository``. COST-002b
(``7b5c52968``, #2689) widened the same table the next day. Neither commit landed
a registry version.

``p6_expense`` belongs to step 24 ("cost-expense-register", ``4cf839ab1``,
2026-12-01), and a recorded step never re-runs, so a database already through
step 24 kept the pre-COST-001 shape while every fresh one -- and every CI
database -- created the current one. That is why the live pack stayed green over
a live route that could not answer. Same drift class as F-8's step 85, so the fix
rides the same rule: the registry converges an existing database only through a
new version (the step-43 correction), and the new version delegates to the two
stores' own additive DDL instead of copying an ``ALTER``.

These legs pin the delegation, the ledger behaviour and the no-commit rule without
a server; the convergence of a real pre-COST-001 table is witnessed on a real
engine in ``tests/integration/test_cost_expense_register_postgres_live.py``.
"""

from __future__ import annotations

from construction_pm.cost_expense_store import initialize_cost_expense_schema
from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_expense_register_cost_columns,
    apply_migrations,
)
from construction_pm.p6_expense_repository import PostgresP6ExpenseRepository
from tests.test_migrations_financial_periods import (
    _LedgerConnection,
    _recording_connection,
)

_STEP_NAME = "expense-register-cost-columns"
_STEP_VERSION = 86

# The pair COST-001 added to the stores after step 24 recorded the register.
_HELP_COLUMNS = (
    "ADD COLUMN IF NOT EXISTS vendor TEXT",
    "ADD COLUMN IF NOT EXISTS auto_compute_actuals INTEGER NOT NULL DEFAULT 0",
)
# Columns step 24 already owned. The step must stay additive over them, so they
# appear here only inside the guarded CREATE, never as a fresh ALTER.
_BASE_COLUMNS = (
    "expense_id TEXT NOT NULL",
    "planned_cost TEXT",
    "remaining_cost TEXT",
)


def test_the_step_converges_the_expense_register_and_nothing_destructive() -> None:
    connection, statements = _recording_connection()

    _initialize_expense_register_cost_columns(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    assert "CREATE TABLE IF NOT EXISTS p6_expense (" in sql
    assert "CREATE TABLE IF NOT EXISTS p6_expense" in sql
    for column in _HELP_COLUMNS:
        assert column in sql, column
    # The editable half of the register comes along so one step converges the
    # whole table, exactly as step 24 does.
    assert "ADD COLUMN IF NOT EXISTS cost_account_id" in sql
    assert "ADD COLUMN IF NOT EXISTS idempotency_key" in sql
    upper = sql.upper()
    for verb in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP", "TRUNCATE"):
        assert verb not in upper, verb
    for column in _BASE_COLUMNS:
        assert f"ADD COLUMN IF NOT EXISTS {column}" not in sql, column
    # CB-15: ``_step_scope`` owns the transaction; a body that commits fails the
    # whole boot on a real server while every in-process leg stays green.
    assert "COMMIT" not in [line.strip().upper() for line in statements]


def test_the_step_delegates_the_shapes_to_the_stores_it_converges() -> None:
    """One definition each: the step emits the stores' own DDL and nothing else."""

    step, step_statements = _recording_connection()
    _initialize_expense_register_cost_columns(step)  # type: ignore[arg-type]

    repository, repository_statements = _recording_connection()
    PostgresP6ExpenseRepository(repository).initialize()  # type: ignore[arg-type]

    schema, schema_statements = _recording_connection()
    initialize_cost_expense_schema(schema, dialect="postgres")  # type: ignore[arg-type]

    assert step_statements == [*repository_statements, *schema_statements]


def test_the_step_is_registered_once_as_the_current_version() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == _STEP_VERSION
    assert step.revision == 1
    assert step.run is _initialize_expense_register_cost_columns
    assert len(PRODUCTION_STEPS) == _STEP_VERSION
    # Appended at the tail: step 85 stays the resource-assignment carry it is.
    assert PRODUCTION_STEPS[_STEP_VERSION - 2].name == (
        "resource-assignment-progress-columns"
    )
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    names = [entry.name for entry in PRODUCTION_STEPS]
    assert len(names) == len(set(names)), "a renamed step would silently re-run or never run"


def test_a_database_recorded_through_step_85_applies_the_new_columns() -> None:
    # The deployed-database case: every recorded step, including step 24 with the
    # pre-COST-001 table behind it, followed by the one new version.
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < _STEP_VERSION
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert [step["version"] for step in report.applied] == [_STEP_VERSION]
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, _STEP_VERSION))
    sql = connection.statements()
    for column in _HELP_COLUMNS:
        assert column in sql, column


def test_a_converged_database_does_not_replay_the_columns() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # The ledger harness writes its own ADD COLUMN statements; the step's own
    # relations must not appear at all when nothing was applied.
    sql = connection.statements()
    for relation in ("p6_expense_audit", "ALTER TABLE p6_expense "):
        assert relation not in sql, relation
