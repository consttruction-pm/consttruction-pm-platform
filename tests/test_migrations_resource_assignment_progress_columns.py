"""Step 85 gives an already-deployed database the resource-assignment columns.

F-8, measured by line 4 on the canonical Postgres runtime: ``POST
/api/projects/<pid>/p6/schedule/snapshots`` answered a bare ``500 INTERNAL_ERROR``
-- the traceback raised ``psycopg.errors.UndefinedColumn: column "remaining_units"
does not exist`` from ``PostgresP6ResourceAssignmentPeriodRepository.list``, the
read ``authoritative_schedule_input_composer.compose`` makes at its
``resource_periods`` line. Step 14 ("reference-engineering") created both
resource-assignment registers through the stores' own ``initialize()``, and the
Resource-Dependent columns (``remaining_units``/``remaining_cost``/``origin`` on
the period buckets, the rate and driving columns on the assignment row) landed
in those ``initialize()`` bodies later. A recorded step never re-runs, so the
deployed database kept the pre-feature shape while every fresh one -- and every
CI database -- created the current one, which is exactly why the live pack could
stay green.

The registry converges an existing database only through a new version (the
step-43 correction), so both stores' own DDL rides here. These legs pin the
delegation, the ledger behaviour and the no-commit rule without a server; the
convergence of a real pre-feature table is witnessed on a real engine in
``tests/integration/test_p6_resource_assignment_postgres_live.py``.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_resource_assignment_progress_columns,
    apply_migrations,
)
from construction_pm.p6_resource_assignment_repository import (
    PostgresP6ResourceAssignmentPeriodRepository,
    PostgresP6ResourceAssignmentRepository,
)
from tests.test_migrations_financial_periods import (
    _LedgerConnection,
    _recording_connection,
)

_STEP_NAME = "resource-assignment-progress-columns"
_STEP_VERSION = 85

# The columns the stores gained after step 14 recorded its run.
_PERIOD_COLUMNS = (
    "ADD COLUMN IF NOT EXISTS remaining_units TEXT",
    "ADD COLUMN IF NOT EXISTS remaining_cost TEXT",
    "ADD COLUMN IF NOT EXISTS origin TEXT NOT NULL DEFAULT 'IMPORTED'",
)
_ASSIGNMENT_COLUMNS = (
    "ADD COLUMN IF NOT EXISTS calendar_version TEXT",
    "ADD COLUMN IF NOT EXISTS is_driving BOOLEAN",
    "ADD COLUMN IF NOT EXISTS units_per_time TEXT",
    "ADD COLUMN IF NOT EXISTS units_per_time_period TEXT",
    "ADD COLUMN IF NOT EXISTS hours_per_units_time_period TEXT",
)


def test_the_step_converges_both_registers_and_nothing_destructive() -> None:
    connection, statements = _recording_connection()

    _initialize_resource_assignment_progress_columns(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    assert "CREATE TABLE IF NOT EXISTS p6_resource_assignment " in sql
    assert "CREATE TABLE IF NOT EXISTS p6_resource_assignment_period_value " in sql
    for column in (*_ASSIGNMENT_COLUMNS, *_PERIOD_COLUMNS):
        assert column in sql, column
    upper = sql.upper()
    for verb in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP", "TRUNCATE"):
        assert verb not in upper, verb
    # CB-15: ``_step_scope`` owns the transaction; a body that commits fails the
    # whole boot on a real server while every in-process leg stays green.
    assert "COMMIT" not in [line.strip().upper() for line in statements]


def test_the_step_delegates_the_shapes_to_the_stores_it_converges() -> None:
    """One table definition each: the step emits the stores' own DDL and nothing else."""

    step, step_statements = _recording_connection()
    _initialize_resource_assignment_progress_columns(step)  # type: ignore[arg-type]

    assignment, assignment_statements = _recording_connection()
    PostgresP6ResourceAssignmentRepository(assignment).initialize()  # type: ignore[arg-type]

    period, period_statements = _recording_connection()
    PostgresP6ResourceAssignmentPeriodRepository(period).initialize()  # type: ignore[arg-type]

    assert step_statements == [*assignment_statements, *period_statements]


def test_the_step_is_registered_once_as_the_current_version() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == _STEP_VERSION
    assert step.revision == 1
    assert step.run is _initialize_resource_assignment_progress_columns
    # Rule 2: a later step appends behind this one, so the claim is the slot and
    # the neighbour rather than the tail of the registry. Step 86 (the F-17
    # expense-register carry) is that neighbour now.
    assert len(PRODUCTION_STEPS) == _STEP_VERSION + 1
    # Appended at the tail: step 75 stays the identity column it is.
    assert PRODUCTION_STEPS[_STEP_VERSION - 2].name == "constraint-register"
    assert PRODUCTION_STEPS[_STEP_VERSION].name == "expense-register-cost-columns"
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    names = [entry.name for entry in PRODUCTION_STEPS]
    assert len(names) == len(set(names)), "a renamed step would silently re-run or never run"


def test_a_database_recorded_through_step_84_applies_the_new_columns() -> None:
    # The deployed-database case: every recorded step, including step 14 with
    # the pre-feature period table behind it, followed by the versions since.
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < _STEP_VERSION
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert [step["version"] for step in report.applied] == [
        _STEP_VERSION,
        _STEP_VERSION + 1,
    ]
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, _STEP_VERSION))
    sql = connection.statements()
    for column in (*_ASSIGNMENT_COLUMNS, *_PERIOD_COLUMNS):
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
    for relation in (
        "p6_resource_assignment_period_value",
        "ALTER TABLE p6_resource_assignment ",
    ):
        assert relation not in sql, relation
