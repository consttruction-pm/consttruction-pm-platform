"""Step 35 gives a deployed database the financial period and calendar registers.

G57535-02 (printed pp. 21-24) puts both registers in the same Administration
dialog box: Financial Periods lists the periods a project is cut into, and
Financial Period Calendars names the calendar they are cut along, one marked
Default for the organization, with Ch.14 assigning one to a project. Their DDL
lives in the two repositories' idempotent ``initialize()``, and no recorded
step called either one, so an already-deployed database had neither table: the
window listed an empty register instead of the stored rows and every write
failed on a missing relation. These tests pin that step 35 converges such a
database without replaying any recorded step.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_financial_period_calendars,
    apply_migrations,
)

# Every relation the Calendars and Periods tabs read on their first request.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS p6_financial_period",
    "CREATE TABLE IF NOT EXISTS p6_financial_period_calendar",
    "CREATE TABLE IF NOT EXISTS p6_financial_period_calendar_assignment",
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


def test_the_step_creates_both_registers_and_nothing_else() -> None:
    connection, statements = _recording_connection()

    _initialize_financial_period_calendars(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for relation in _REGISTERS:
        assert relation in sql, relation
    # Schema only: converging a database must not touch a stored period or calendar.
    upper = sql.upper()
    for verb in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP", "TRUNCATE"):
        assert verb not in upper, verb


def test_the_step_is_registered_once_after_the_currencies_step() -> None:
    step = _step_by_name("project-administration-financial-periods")
    assert step.version == 35
    assert step.run is _initialize_financial_period_calendars
    assert step.revision == 1
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_currencies_step_applies_the_registers() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 35
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # The registers are followed by step 37 (the General tab columns), step 38 (the
    # Options-tab document security column), step 39 (the Options-tab Exception Site
    # List), step 40 (the printed Password Policy default), step 41 (the Options-tab
    # Online Help pair), step 42 (the Industry-tab choice), step 43 (the report
    # group and batch registers), step 44 (the account types and the
    # collaboration grant columns), step 45 (the universal AI gateway
    # registry), step 46 (the stored-baseline registers), step 47 (the identity
    # account-type columns), step 48 (the global change registers), step 49 (the
    # tracking-layout register), step 50 (the leveling-log register), step 51 (the
    # OAuth authorization server), step 52 (the proposals idempotency column), step 53 (the
    # external-application dictionary), step 54 (the AI coaching-session register), step 55 (the
    # summarize store registers), step 56 (the Admin Preferences summarization-periods cell) and step 57 (the
    # summary register) and step 58 (the baseline current-project source), and step 59 (the summary baseline register), step 60 (the field-operation register) and step 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register), so a boot recorded
    # through the currency step converges on the whole tail.
    assert [step["version"] for step in report.applied] == [
        35,
        36,
        37,
        38,
        39,
        40,
        41,
        42,
        43,
        44,
        45,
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
    assert sorted(report.already_applied) == list(range(1, 35))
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
    # Nothing is re-run, so an idle boot cannot rewrite a deployed register.
    assert "p6_financial_period" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
