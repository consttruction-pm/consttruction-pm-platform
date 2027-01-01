"""Migration step 63 gives a deployed database the Project Checker register the tools write.

``compliance.rule_set`` and ``compliance.run_checks`` (src/construction_pm/ai_action_compliance_tools.py)
are built over ``ProjectCheckerService``, whose register had one implementation until this unit:
``SQLiteProjectCheckerRunStore`` runs a ``PRAGMA`` from its constructor and DDL plus a commit from
``initialize()``, which on the deployment's request-scoped proxy is the CB-15 failure shape, so
``production_runtime`` passed ``compliance=None`` and the deployed registry lacked the capability while
preview and the stdio connector answered it. ``PostgresProjectCheckerRunStore`` closes the store; this
step closes the relation, so a boot converges the schema instead of a constructor creating it while the
WSGI app is still being assembled.

These tests pin the tail position under rule 2, that the body is schema-only, that the direct-API lock
belongs to the step rather than to the store, and -- the claim the dual-engine parity rests on -- that
the DDL this step emits is the same text both stores build and read. The live half is
``tests/integration/test_postgres_project_checker_live.py``, which the ``PostgreSQL Integration`` job
selects. A row here is one project's whole health report: the options asked with, the counts, the
digest and the findings.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    _harden_tables,
    _initialize_project_checker_register,
    apply_migrations,
)
from construction_pm.project_checker_persistence import (
    PostgresProjectCheckerRunStore,
    SQLiteProjectCheckerRunStore,
)

_STEP_VERSION = 63
_STEP_NAME = "project-checker-register"

# The relations the register owns. ``project_checker_runs`` is keyed by tenant and run, and the child
# table by tenant, run and project -- a run may cover several projects (Help index 453), so "which runs
# touched P1" is an indexed join rather than a scan of every stored payload.
_TABLES = (
    "CREATE TABLE IF NOT EXISTS project_checker_runs (",
    "CREATE TABLE IF NOT EXISTS project_checker_run_projects (",
)
_COLUMNS = (
    "PRIMARY KEY (tenant_id, run_id)",
    "PRIMARY KEY (tenant_id, run_id, project_id)",
    "payload TEXT NOT NULL",
    "digest TEXT NOT NULL",
    "contract_version TEXT NOT NULL",
    "ON project_checker_runs(tenant_id, requested_at, run_id)",
    "ON project_checker_run_projects(tenant_id, project_id, run_id)",
)
_HARDENED = ("project_checker_runs", "project_checker_run_projects")


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs.

    The recorded rows are kept rather than swallowed so ``ledger_version`` can be read back and the
    test can show the new step actually landed.
    """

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
        if statement.startswith("SELECT rolname FROM pg_roles"):
            # A Supabase-shaped deployment has both client roles, so the step must revoke from them
            # rather than silently skipping the lock.
            return _Result([("anon",), ("authenticated",)])
        if statement.startswith(f"INSERT INTO {LEDGER_TABLE}"):
            version, name, checksum, step_revision = params[:4]
            self.recorded.append((version, name, checksum, None, step_revision))
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _recording_connection() -> tuple[object, list[str]]:
    statements: list[str] = []

    class _Connection:
        def execute(self, sql: str, params=()):
            statements.append(sql)
            return _Result([("anon",), ("authenticated",)])

        def commit(self):
            statements.append("COMMIT")

    return _Connection(), statements


def _recorded_through(version: int) -> list[tuple[int, str, str, None, int]]:
    return [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version <= version
    ]


def test_the_step_body_creates_and_locks_both_relations() -> None:
    connection, statements = _recording_connection()

    _initialize_project_checker_register(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for table in _TABLES:
        assert table in sql, table
    for column in _COLUMNS:
        assert column in sql, column
    # One statement covers both relations, which is what ``_harden_tables`` emits.
    combined = ", ".join(_HARDENED)
    for role in ("anon", "authenticated"):
        assert f"REVOKE ALL PRIVILEGES ON TABLE {combined} FROM {role}" in sql, role
    assert "ENABLE ROW LEVEL SECURITY" in sql
    assert "cubi_block_direct_api_clients" in sql
    # Schema only: a report is immutable and a boot must not rewrite one. Nothing here writes a row,
    # and nothing drops a relation a previous boot created.
    for line in statements:
        head = line.strip().upper()
        assert not head.startswith(("INSERT INTO", "UPDATE ", "DELETE FROM", "TRUNCATE"))
        assert not head.startswith("DROP TABLE")
    # The CB-15 discipline: this body runs while a deployed database converges, and the statement forms
    # that only SQLite answers would take the boot down with it.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert "COMMIT" not in statements
    assert not any("?" in line for line in statements), "psycopg binds %s, not ?"


def test_the_step_emits_the_schema_both_stores_read() -> None:
    # A run written on the deployed engine has to read back through ``SQLiteProjectCheckerRunStore`` and
    # the other way round. That only holds while step 63 creates what both stores' ``initialize()``
    # expects, so the shared text is part of the contract rather than an implementation detail.
    step_connection, step_statements = _recording_connection()
    _initialize_project_checker_register(step_connection)  # type: ignore[arg-type]

    postgres_connection, postgres_statements = _recording_connection()
    PostgresProjectCheckerRunStore(postgres_connection).initialize()  # type: ignore[arg-type]

    sqlite_connection, sqlite_statements = _recording_connection()
    SQLiteProjectCheckerRunStore(sqlite_connection).initialize()  # type: ignore[arg-type]

    assert step_statements[: len(postgres_statements)] == postgres_statements
    assert sqlite_statements[1:-1] == postgres_statements, sqlite_statements
    assert sqlite_statements[0].upper().startswith("PRAGMA"), "the SQLite store's own constructor"
    assert sqlite_statements[-1] == "COMMIT", "the SQLite store commits; a deployed boot does not"


def test_the_hardening_is_the_step_not_only_the_store() -> None:
    # Negative control: the store's DDL is schema only, so a step body that merely delegated would
    # leave one tenant's findings readable through the direct-API client roles.
    connection, statements = _recording_connection()

    PostgresProjectCheckerRunStore(connection).initialize()  # type: ignore[arg-type]

    assert "REVOKE ALL PRIVILEGES" not in "\n".join(statements)
    assert "cubi_block_direct_api_clients" not in "\n".join(statements)
    _harden_tables(connection, _HARDENED)  # type: ignore[arg-type]
    assert "cubi_block_direct_api_clients" in "\n".join(statements)


def test_the_step_holds_its_slot_behind_the_drift_settlement_register() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION
    assert step.run is _initialize_project_checker_register
    assert step.revision == 1
    # Step 64 (the drift-settlement register) was appended behind this one under rule 2, so the tail
    # claim moves to that step while this one keeps its own slot.
    assert PRODUCTION_STEPS[-1].version == _STEP_VERSION + 23
    assert PRODUCTION_STEPS[-1].name == "expense-register-cost-columns"
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME
    # The registers it follows, each appended under rule 2 rather than as a revision bump on a recorded
    # step: procurement owns 62, change-claim 61, the field register 60.
    assert _step_by_name("procurement-register").version == _STEP_VERSION - 1
    assert _step_by_name("change-claim-register").version == _STEP_VERSION - 2
    assert _step_by_name("field-operation-register").version == _STEP_VERSION - 3
    assert _step_by_name("ai-coaching-session-store").version < step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len([entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_a_database_recorded_through_step_62_applies_the_register_once() -> None:
    connection = _LedgerConnection(_recorded_through(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # The registers behind this step (64 through 70, down to the stored notebook-note register) arrive on the
    # same boot, so the ledger records all eight; the claim this test carries is that the checker register
    # appears once, ahead of them.
    assert [step["version"] for step in report.applied] == [
        _STEP_VERSION,
        _STEP_VERSION + 1,
        _STEP_VERSION + 2,
        _STEP_VERSION + 3,
        _STEP_VERSION + 4,
        _STEP_VERSION + 5,
        _STEP_VERSION + 6,
        _STEP_VERSION + 7,
        _STEP_VERSION + 8,
        _STEP_VERSION + 9,
        _STEP_VERSION + 10,
        _STEP_VERSION + 11,
        _STEP_VERSION + 12,
        _STEP_VERSION + 13,
        _STEP_VERSION + 14,
        _STEP_VERSION + 15,
        _STEP_VERSION + 16,
        _STEP_VERSION + 17,
        _STEP_VERSION + 18,
        _STEP_VERSION + 19,
        _STEP_VERSION + 20,
        _STEP_VERSION + 21,
        _STEP_VERSION + 22,
        _STEP_VERSION + 23,
        ]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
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
    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    sql = connection.statements()
    for table in _TABLES:
        assert table in sql, table
    assert (
        "REVOKE ALL PRIVILEGES ON TABLE project_checker_runs, project_checker_run_projects FROM anon"
        in sql
    )


def test_a_converged_database_replays_nothing() -> None:
    connection = _LedgerConnection(_recorded_through(PRODUCTION_STEPS[-1].version))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "CREATE TABLE IF NOT EXISTS project_checker_runs" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
