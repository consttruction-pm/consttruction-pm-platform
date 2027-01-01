"""Step 48 gives a deployed database the Global Change registers.

Help v26 treats the Global Change window as a stored feature, not an ephemeral one.
"Global change" (printed pp. 44-45) names and re-opens a specification -- "When you
choose Tools, Global Change, the last set of conditions you specified are the only ones
available" is a claim about persistence -- and "Rearrange Global change statements"
(printed p. 49) fixes an execution order that only means anything once stored. The
repositories already carried idempotent ``initialize()`` methods for all six relations,
and only the SQLite branch of route composition ever called them, so a Postgres-backed
deployment had none of them: the window answered ``ROUTE_NOT_FOUND``, and mounting it
without these tables would have turned every preview into a missing-relation failure.

These tests pin that step 48 converges such a database, that it is schema-only, and that
an idle boot never replays it onto a deployment that already has stored runs.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_global_change_registers,
    apply_migrations,
)

# Every relation the Global Change window and its specification register touch on the
# first request, per the two stores' ``initialize()``.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS global_change_preview",
    "CREATE TABLE IF NOT EXISTS global_change_run",
    "CREATE TABLE IF NOT EXISTS global_change_run_entry",
    "CREATE TABLE IF NOT EXISTS global_change_idempotency",
    "CREATE TABLE IF NOT EXISTS global_change_project_token",
    "CREATE TABLE IF NOT EXISTS global_change_definition",
)

# The two indexes a correct answer depends on rather than merely speeds up: the run
# history is ordered by ``run_sequence`` per project, and a name may be stored once per
# tenant however the caller typed it ("Multiple instances of global change specifications
# are not stored", printed p. 45).
_ORDERING = (
    "CREATE INDEX IF NOT EXISTS global_change_run_order",
    "CREATE UNIQUE INDEX IF NOT EXISTS global_change_definition_name_uk",
)


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs."""

    def __init__(self, recorded: list[tuple[int, str, str, None, int]]) -> None:
        self.recorded = recorded
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        self.calls.append((sql, tuple(params)))
        statement = " ".join(sql.split())
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration"
        ):
            return _Result(list(self.recorded))
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Result([])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def _recording_connection() -> tuple[object, list[str]]:
    """A connection that records only the DDL a step body emits."""

    statements: list[str] = []

    class _Connection:
        def execute(self, sql: str, params=()):
            statements.append(sql)
            return _Result()

    return _Connection(), statements


def test_the_step_creates_the_registers_and_nothing_else() -> None:
    connection, statements = _recording_connection()

    _initialize_global_change_registers(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation
    # Schema only: converging a database must not rewrite a stored specification or run.
    # Checked statement by statement rather than by searching the joined text, because a
    # register legitimately has a TRUNCATED column.
    for line in statements:
        assert line.strip().upper().startswith("CREATE"), line
    # Statement by statement, because psycopg has no ``executescript`` and SQLite's
    # ``PRAGMA`` is not portable; either mistake fails the whole step on the deployment.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert not any("?" in line for line in statements), "psycopg binds %s, not ?"


def test_the_step_is_registered_near_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name("global-change-registers")
    assert step.version == 48
    assert step.run is _initialize_global_change_registers
    assert step.revision == 1
    # Steps 49 (the tracking-layout register), 50 (the leveling-log register) and
    # 51 (the OAuth authorization server) were appended after this one, so the claim
    # here is that nothing precedes step 48 out of order and its own position is fixed,
    # not that it is the last entry.
    assert PRODUCTION_STEPS[-1].version > step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_identity_step_applies_the_registers() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 48
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),
    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the
    # external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) land on
    # the same boot, in version order.
    assert [step["version"] for step in report.applied] == [
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,
        58,
        59,
        60,
        61,
        62,
        63,
        64,
        65,
        66,
        67,
        68,
        69,
        70,
        71,
        72,
        73,
        74,
        75,
        76,
        77,
        78,
        79,
        80,
        81,
        82,
        83,
        84,
        85,
        86,
        ]
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, 48))
    for relation in _REGISTERS + _ORDERING:
        assert relation in connection.statements(), relation


def test_a_converged_database_does_not_replay_the_registers() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # Nothing is re-run, so an idle boot cannot disturb a stored specification.
    assert "global_change" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
