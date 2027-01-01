"""Step 58 widens the summary-role registers so a slot can name the live project.

Ch. 11, "Select a baseline for summarization" (printed page 11 of 31, register page 434), gives the
Project Baseline field two choices: "select the baseline you want to use to summarize baseline
project data. If you want to use the current project to summarize baseline project data, select the
current project." The second choice has no snapshot to point at, and the table migration step 46
created declared ``baseline_id TEXT NOT NULL`` with no source column, so on a deployed database the
only way to record that choice was to invent a baseline id.

Step 46 cannot simply be edited. Rule 2 of the registry says a later change arrives as a new
version: a database already recorded through step 46 never re-runs it, and rewriting its body would
change what a checksummed step means. This step therefore carries only the widening, in the
repository's own ``widen_current_project_source()``, so the DDL cannot drift from the code that
reads it — and step 46's own statement census stays schema-only, exactly as
``test_migrations_baseline_registers.py`` proves it.
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_baseline_current_project_source,
    _initialize_baseline_registers,
    apply_migrations,
)

_STEP_NAME = "baseline-current-project-source"
_STEP_VERSION = 58

# The whole widening, in order. Two registers gain the same three things: a source kind that
# defaults to the meaning the row already had, the previous source kind the audit trail needs, and
# the nullable snapshot id that makes a current-project row storable.
_WIDENING = (
    "ALTER TABLE p6_baseline_role_assignment ADD COLUMN IF NOT EXISTS "
    "source_kind TEXT NOT NULL DEFAULT 'BASELINE'",
    "ALTER TABLE p6_baseline_role_assignment ADD COLUMN IF NOT EXISTS previous_source_kind TEXT",
    "ALTER TABLE p6_baseline_role_assignment ALTER COLUMN baseline_id DROP NOT NULL",
    "ALTER TABLE p6_baseline_role_assignment_history ADD COLUMN IF NOT EXISTS "
    "source_kind TEXT NOT NULL DEFAULT 'BASELINE'",
    "ALTER TABLE p6_baseline_role_assignment_history ADD COLUMN IF NOT EXISTS "
    "previous_source_kind TEXT",
    "ALTER TABLE p6_baseline_role_assignment_history ALTER COLUMN baseline_id DROP NOT NULL",
)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []
        self.events: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        self.events.append("statement")
        return _Result()

    def commit(self) -> None:
        self.events.append("commit")

    @contextmanager
    def transaction(self):
        self.events.append("begin")
        yield

    def text(self) -> str:
        return "\n".join(self.statements)


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs."""

    def __init__(self, recorded: list[tuple]) -> None:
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
        if statement.startswith("SELECT rolname FROM pg_roles"):
            return _Result([])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]


def _recorded_through(version: int) -> list[tuple]:
    return [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version <= version
    ]


def test_the_step_holds_its_slot_in_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION
    assert step.run is _initialize_baseline_current_project_source
    assert step.revision == 1
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].version == _STEP_VERSION
    # Step 59 (the summary baseline register) was appended behind this widening, so the claim here is
    # that step 58 keeps its own slot and its own body, not that the registry stops at it. A further
    # step breaks the named-successor assertion rather than sliding past it unnoticed.
    assert [entry.name for entry in PRODUCTION_STEPS[_STEP_VERSION:]] == [
        "summary-baseline-register",
        "field-operation-register",
        "change-claim-register",
        "procurement-register",
        "project-checker-register",
        "drift-settlement-register",
        "top-down-estimation-register",
        "status-update-register",
        "job-service-register",
        "project-website-publisher",
        "admin-earned-value-defaults",
        "notebook-note-store",
        "project-website-graphics-columns",
        "project-website-report-columns",
        "mcp-project-selection-register",
        "project-website-scheme-elements",
        "identity-self-registered-account",
        "ai-usage-ledger",
        "ai-credit-pricing",
        "ai-credit-settlement",
        "ai-credit-sharing",
        "portfolio-selection-session-table",
        "scenario-reflection-registers",
        "apply-actuals-registers",
        "update-progress-register",
        "constraint-register",
        "resource-assignment-progress-columns",
        "expense-register-cost-columns",
        ]
    # Step 46 creates the registers this step widens, so the order is load-bearing: an ALTER
    # against a relation no earlier step made would fail the whole converge on a fresh database.
    assert _step_by_name("baseline-registers").version < step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len([entry.name for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_the_body_emits_the_widening_and_nothing_else() -> None:
    connection = _RecordingConnection()

    _initialize_baseline_current_project_source(connection)  # type: ignore[arg-type]

    assert connection.statements == list(_WIDENING)
    sql = connection.text()
    upper = sql.upper()
    # The registers themselves belong to step 46; re-issuing their DDL here would hide a missing
    # parent step behind a second owner.
    assert "CREATE TABLE" not in upper
    assert "DROP TABLE" not in upper and "DROP COLUMN" not in upper and "DROP CONSTRAINT" not in upper
    # The one DROP is the NOT NULL that makes a current-project row storable. Nothing writes data.
    assert upper.count("DROP NOT NULL") == 2
    for verb in ("INSERT INTO", "UPDATE ", "DELETE FROM", "TRUNCATE"):
        assert verb not in upper, verb


def test_the_body_is_portable_and_carries_no_sqlite_only_statement() -> None:
    connection = _RecordingConnection()

    _initialize_baseline_current_project_source(connection)  # type: ignore[arg-type]

    joined = connection.text()
    assert "PRAGMA" not in joined.upper()
    assert "?" not in joined
    for statement in connection.statements:
        assert not statement.strip().endswith(";"), statement


def test_widening_lives_in_the_repository_not_in_the_step_body() -> None:
    """The step delegates: a second copy of the DDL is how a register and its code drift apart."""
    from construction_pm.p6_baseline_assignment import (
        PostgresP6BaselineRoleAssignmentRepository,
    )

    recorder = _RecordingConnection()
    PostgresP6BaselineRoleAssignmentRepository(recorder).widen_current_project_source()
    assert recorder.statements == list(_WIDENING)

    step_source = _initialize_baseline_current_project_source.__doc__ or ""
    assert "widen_current_project_source" in step_source  # documented, not duplicated
    body = _initialize_baseline_current_project_source.__code__.co_consts
    assert not any(
        isinstance(item, str) and item.startswith("ALTER TABLE") for item in body
    ), body


def test_step_46_still_creates_the_widened_registers_for_a_fresh_database() -> None:
    """A deployment that never had the old shape is served by step 46's own DDL."""
    connection = _RecordingConnection()

    _initialize_baseline_registers(connection)  # type: ignore[arg-type]

    sql = connection.text()
    assert "CREATE TABLE IF NOT EXISTS p6_baseline_role_assignment (" in sql
    assert "baseline_id TEXT, " in sql
    assert "source_kind TEXT NOT NULL DEFAULT 'BASELINE'" in sql
    assert "previous_source_kind TEXT" in sql
    # Step 46 stays schema-only: no ALTER, and no object of any kind dropped.
    assert "ALTER TABLE" not in sql.upper()
    assert "DROP" not in sql.upper()


def test_a_database_recorded_through_the_summary_register_applies_the_widening_and_what_follows() -> None:
    connection = _LedgerConnection(_recorded_through(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # 58 is this unit's widening, 59 the summary baseline register, 60 the field-operation register and 61 the
    # change-claim register, 62 the procurement register and 63 the Project Checker register and 64 the drift-settlement register and 65 the top-down estimation register and 66 the status-update register; all twenty
    # are pending on a boot
    # recorded through step 57, and the order is the point — step 59's table needs nothing from 58,
    # but a boot that skipped either would leave the summarize command half-mounted.
    assert [step["version"] for step in report.applied] == [
        _STEP_VERSION,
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
    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert report.drift is None, report.drift
    sql = connection.statements()
    for statement in _WIDENING:
        assert statement in sql, statement
    assert "CREATE TABLE IF NOT EXISTS project_baseline_rollup" in sql


def test_an_applied_step_is_never_re_run() -> None:
    connection = _LedgerConnection(_recorded_through(PRODUCTION_STEPS[-1].version))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert "ALTER TABLE p6_baseline_role_assignment" not in connection.statements()


def test_the_steps_after_the_summary_register_are_named() -> None:
    """Names, not counts: the seven entries after step 57 are this widening, the baseline register, the
    field-operation register, the change-claim register, the procurement register, the Project Checker
    register and the drift-settlement register."""
    tail = [entry.name for entry in PRODUCTION_STEPS if entry.version > 57]
    assert tail == [
        _STEP_NAME,
        "summary-baseline-register",
        "field-operation-register",
        "change-claim-register",
        "procurement-register",
        "project-checker-register",
        "drift-settlement-register",
        "top-down-estimation-register",
        "status-update-register",
        "job-service-register",
        "project-website-publisher",
        "admin-earned-value-defaults",
        "notebook-note-store",
        "project-website-graphics-columns",
        "project-website-report-columns",
        "mcp-project-selection-register",
        "project-website-scheme-elements",
        "identity-self-registered-account",
        "ai-usage-ledger",
        "ai-credit-pricing",
        "ai-credit-settlement",
        "ai-credit-sharing",
        "portfolio-selection-session-table",
        "scenario-reflection-registers",
        "apply-actuals-registers",
        "update-progress-register",
        "constraint-register",
        "resource-assignment-progress-columns",
        "expense-register-cost-columns",
        ]


@pytest.mark.parametrize(
    "table", ("p6_baseline_role_assignment", "p6_baseline_role_assignment_history")
)
def test_each_register_gets_both_source_columns_and_a_nullable_id(table: str) -> None:
    connection = _RecordingConnection()

    _initialize_baseline_current_project_source(connection)  # type: ignore[arg-type]

    sql = connection.text()
    assert f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS source_kind" in sql
    assert f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS previous_source_kind" in sql
    assert f"ALTER TABLE {table} ALTER COLUMN baseline_id DROP NOT NULL" in sql
