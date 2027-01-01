"""Step 46 gives a deployed database the stored-baseline registers.

G57535-02 treats a baseline as a stored object: Ch.6 (printed pp. 266-269) lists
it in the Maintain Baselines dialog, copies it and assigns it a baseline type,
and printed p. 535 gives the Assign Baselines dialog its own project, primary,
secondary and tertiary roles. The DDL for all four relations lives in the three
repositories' idempotent ``initialize()`` and no recorded step ever called them,
so a database brought up from this registry had none of them: capture failed on a
missing relation instead of storing the window, and the role table cannot even be
created before its ``p6_baseline`` foreign-key target exists. These tests pin
that step 46 converges such a database, in dependency order, without replaying
any recorded step.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_baseline_registers,
    apply_migrations,
)

# Every relation the Baselines, Assign Baselines and Baseline Update surfaces
# read or write on their first request, in the order the foreign keys require.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS p6_baseline (",
    "CREATE TABLE IF NOT EXISTS p6_baseline_activity (",
    "CREATE TABLE IF NOT EXISTS p6_baseline_role_assignment (",
    "CREATE TABLE IF NOT EXISTS p6_baseline_role_assignment_history (",
)


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs."""

    def __init__(self, recorded: list[tuple[int, str, str, None]]) -> None:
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

    _initialize_baseline_registers(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for relation in _REGISTERS:
        assert relation in sql, relation
    # The role table carries a foreign key to p6_baseline, so the parent register
    # must be issued first or the whole step fails on a fresh database.
    assert sql.index("p6_baseline (") < sql.index("p6_baseline_role_assignment (")
    # Schema only: converging a database must not touch a stored baseline.
    upper = sql.upper()
    for verb in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP", "TRUNCATE"):
        assert verb not in upper, verb


def test_the_step_is_registered_near_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name("baseline-registers")
    assert step.version == 46
    assert step.run is _initialize_baseline_registers
    assert step.revision == 1
    # The registry keeps growing at the tail (47 identity columns, 48 global change
    # registers), so this step's claim is that nothing precedes it and its own
    # position is fixed, not that it is last.
    assert PRODUCTION_STEPS[-1].version > step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_gateway_step_applies_the_registers() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 46
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Step 46 was the tail of the registry until step 47 (the identity
    # account-type columns) and step 48 (the global change registers), so a boot
    # recorded through the AI gateway step applies the baseline registers and the
    # steps that followed it.
    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),
    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the
    # external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) were
    # appended after the global change registers, and the registry runs in version order, so a boot recorded
    # through the gateway step applies all of the steps that followed it.
    assert [step["version"] for step in report.applied] == [
        46,
        47,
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
    assert sorted(report.already_applied) == list(range(1, 46))
    for relation in _REGISTERS:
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
    # Nothing is re-run, so an idle boot cannot rewrite a deployed baseline.
    assert "p6_baseline" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
