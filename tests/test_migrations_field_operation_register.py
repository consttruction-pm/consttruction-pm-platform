"""Step 60 gives a deployed database the register ``log_field_event`` writes to.

The roadmap capability records a field event -- daily log, issue, observation, inspection,
quality, safety, punch, photo -- through the canonical field-operations service, and the tool
is built and tested against ``FieldOperationAPI`` (src/construction_pm/ai_action_field_tools.py).
Preview and the stdio connector could serve it because SQLite owns a real connection; the
deployment passed ``field_operations=None``, so the deployed registry simply lacked the
capability (src/construction_pm/deployment/production_runtime.py). ``PostgresFieldOperationRepository``
closes that, and this step puts its two relations under a version so a boot converges the
schema instead of a store creating it while the WSGI app is still being built.

These tests pin what the deployed ledger does from each recorded state, that the body is
schema-only, and that the direct-API lock belongs to the step rather than to the store --
a row here names a tenant, a project and an actor and carries what happened on site.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    _harden_tables,
    _initialize_field_operation_register,
    apply_migrations,
)
from construction_pm.field_operations import PostgresFieldOperationRepository

_STEP_VERSION = 60
_STEP_NAME = "field-operation-register"

# The relations the register owns. ``field_operation`` is keyed by tenant, project and
# operation id; the audit table's unique idempotency triple is what makes a replayed
# execution land on one record, so it is part of the contract, not an optimization.
_TABLES = (
    "CREATE TABLE IF NOT EXISTS field_operation (",
    "CREATE TABLE IF NOT EXISTS field_operation_audit (",
)
_COLUMNS = (
    "PRIMARY KEY (tenant_id, project_id, operation_id)",
    "UNIQUE (tenant_id, project_id, idempotency_key)",
    "payload_json TEXT NOT NULL",
    "fingerprint TEXT NOT NULL",
    "recorded_at TIMESTAMPTZ NOT NULL",
)
_HARDENED = ("field_operation", "field_operation_audit")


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

    The ledger row is kept, not swallowed, so ``ledger_version`` can be read back and the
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
            # A Supabase-shaped deployment has both client roles, so the step must revoke
            # from them rather than silently skipping the lock.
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

    return _Connection(), statements


def _recorded_through(version: int) -> list[tuple[int, str, str, None, int]]:
    return [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version <= version
    ]


def test_the_step_body_creates_and_locks_both_relations() -> None:
    connection, statements = _recording_connection()

    _initialize_field_operation_register(connection)  # type: ignore[arg-type]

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
    # Schema only: converging a database must not rewrite a logged event.
    for line in statements:
        head = line.strip().upper()
        assert not head.startswith(("INSERT INTO field_operation", "UPDATE field_operation"))
        assert not head.startswith(("DELETE", "TRUNCATE", "DROP TABLE"))
    # Statement by statement, psycopg binds ``%s``: no ``executescript``, no PRAGMA, no ``?``.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert not any("?" in line for line in statements), "psycopg binds %s, not ?"


def test_the_hardening_is_the_step_not_only_the_store() -> None:
    # Negative control: the repository's own DDL is schema only, so a step body that merely
    # delegated would leave a tenant's field events readable by the direct-API client roles.
    connection, statements = _recording_connection()

    PostgresFieldOperationRepository(connection).initialize()  # type: ignore[arg-type]

    assert "REVOKE ALL PRIVILEGES" not in "\n".join(statements)
    assert "cubi_block_direct_api_clients" not in "\n".join(statements)
    _harden_tables(connection, _HARDENED)  # type: ignore[arg-type]
    assert "cubi_block_direct_api_clients" in "\n".join(statements)


def test_the_step_holds_its_slot_behind_the_change_claim_register() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION
    assert step.run is _initialize_field_operation_register
    assert step.revision == 1
    # Steps 61 (the change-claim register), 62 (the procurement register), 63 (the Project Checker
    # register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) were appended behind this one, so the
    # claim here is this step's own slot, not that the registry stops at it.
    assert PRODUCTION_STEPS[-1].name == "expense-register-cost-columns"
    assert PRODUCTION_STEPS[-1].version == _STEP_VERSION + 26
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME
    # The register it follows: step 59's summary baseline register and step 54's coaching
    # journal are unrelated tables, so nothing here depends on their order beyond rule 2 --
    # a new version is appended, never a revision bump on a recorded step.
    assert _step_by_name("ai-coaching-session-store").version < step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len([entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_a_database_recorded_through_step_59_applies_the_register_once() -> None:
    connection = _LedgerConnection(_recorded_through(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # The change-claim, procurement, Project Checker and drift-settlement registers follow on the same boot;
    # the claim is that this one arrives exactly once, ahead of them.
    assert [step["version"] for step in report.applied] == [_STEP_VERSION, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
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
    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    sql = connection.statements()
    for table in _TABLES:
        assert table in sql, table
    assert "REVOKE ALL PRIVILEGES ON TABLE field_operation, field_operation_audit FROM anon" in sql


def test_a_converged_database_replays_neither_relation() -> None:
    connection = _LedgerConnection(_recorded_through(PRODUCTION_STEPS[-1].version))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "CREATE TABLE IF NOT EXISTS field_operation" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
