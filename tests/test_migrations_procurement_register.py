"""Step 62 gives a deployed database the procurement register the bid tools read.

The roadmap's ``compare_contractor_bids`` line is served by three tools --
``procurement.bid_read``, ``procurement.bid_compare`` and ``procurement.bid_policy_read`` -- built
over ``BidToolDependencies`` (src/construction_pm/ai_action_bid_tools.py), whose ``repository`` is
the canonical ``BackendP0Repository`` the P0 HTTP boundary also serves. Preview and the stdio
connector could answer them because SQLite owns a real connection; the deployment passed ``bids=None``
(src/construction_pm/deployment/production_runtime.py) because ``SQLiteBackendP0Repository.__init__``
runs ``executescript`` plus a commit, which on the request-scoped proxy is the CB-15 failure shape,
and because ``backend_p0_records`` had no migration step at all. ``PostgresBackendP0Repository``
closes the first; this step closes the second, so a boot converges the schema instead of a store
creating it while the WSGI app is still being built.

These tests pin what the deployed ledger does from each recorded state, that the body is schema-only,
and that the direct-API lock belongs to the step rather than to the store. The live half -- that a
quote written on one connection is readable on the next and that the register survives an idle boot
-- is `tests/integration/test_postgres_backend_p0_register_live.py`, because that is the path the
``PostgreSQL Integration`` job selects. A row here names a tenant, a project, a record type and the
record's own id, and carries the commercial payload behind a purchase decision.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    _harden_tables,
    _initialize_procurement_register,
    apply_migrations,
)
from construction_pm.backend_p0.persistence import PostgresBackendP0Repository

_STEP_VERSION = 62
_STEP_NAME = "procurement-register"

# The relations the register owns. ``backend_p0_records`` is keyed by tenant, project, record type and
# record id, which is why one supplier's quote and one RFQ can coexist; the project prefix index is
# what a bid read walks, so it is part of the contract rather than an optimization.
_TABLES = (
    "CREATE TABLE IF NOT EXISTS backend_p0_schema_version (",
    "CREATE TABLE IF NOT EXISTS backend_p0_records (",
)
_COLUMNS = (
    "PRIMARY KEY (tenant_id, project_id, record_type, record_id)",
    "id INTEGER PRIMARY KEY CHECK (id = 1)",
    "payload_json TEXT NOT NULL",
    "contract_version TEXT NOT NULL",
    "project_revision INTEGER NOT NULL",
    "record_revision INTEGER NOT NULL",
    "ON backend_p0_records (tenant_id, project_id, record_type, project_revision)",
)
_HARDENED = ("backend_p0_schema_version", "backend_p0_records")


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

    The ledger row is kept, not swallowed, so ``ledger_version`` can be read back and the test can
    show the new step actually landed.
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
            # A Supabase-shaped deployment has both client roles, so the step must revoke from
            # them rather than silently skipping the lock.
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

    _initialize_procurement_register(connection)  # type: ignore[arg-type]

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
    # Schema only: converging a database must not rewrite a stored procurement record. The schema
    # version stamp is the one write the register owns, and it targets the version table.
    for line in statements:
        head = line.strip().upper()
        assert not head.startswith(("INSERT INTO backend_p0_records", "UPDATE backend_p0_records"))
        assert not head.startswith(("DELETE", "TRUNCATE", "DROP TABLE"))
    assert "INSERT INTO backend_p0_schema_version" in sql
    # Statement by statement, psycopg binds ``%s``: no ``executescript``, no PRAGMA, no ``?``.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert not any("?" in line for line in statements), "psycopg binds %s, not ?"


def test_the_hardening_is_the_step_not_only_the_store() -> None:
    # Negative control: the repository's own DDL is schema only, so a step body that merely delegated
    # would leave one tenant's commercial figures readable by the direct-API client roles.
    connection, statements = _recording_connection()

    PostgresBackendP0Repository(connection).initialize()  # type: ignore[arg-type]

    assert "REVOKE ALL PRIVILEGES" not in "\n".join(statements)
    assert "cubi_block_direct_api_clients" not in "\n".join(statements)
    _harden_tables(connection, _HARDENED)  # type: ignore[arg-type]
    assert "cubi_block_direct_api_clients" in "\n".join(statements)


def test_the_step_holds_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION
    assert step.run is _initialize_procurement_register
    assert step.revision == 1
    # Steps 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) were appended
    # behind this one under rule 2, so the tail claim moves to the new step while this one keeps its
    # own slot.
    assert PRODUCTION_STEPS[-1].version == _STEP_VERSION + 24
    assert PRODUCTION_STEPS[-1].name == "expense-register-cost-columns"
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME
    # The registers it follows, appended under rule 2 rather than as a revision bump on a recorded
    # step: the change-claim register owns step 61 and the field register 60.
    assert _step_by_name("change-claim-register").version == _STEP_VERSION - 1
    assert _step_by_name("field-operation-register").version == _STEP_VERSION - 2
    assert _step_by_name("ai-coaching-session-store").version < step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len([entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_a_database_recorded_through_step_61_applies_the_register_once() -> None:
    connection = _LedgerConnection(_recorded_through(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # The Project Checker and drift-settlement registers, the top-down, status-update, Job Services, project
    # website, Admin earned-value and stored notebook-note steps (63 through 70) arrive on the same boot, so the
    # ledger records all nine.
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
        _STEP_VERSION + 24,
        ]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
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
    assert (
        "REVOKE ALL PRIVILEGES ON TABLE backend_p0_schema_version, backend_p0_records FROM anon"
        in sql
    )


def test_a_converged_database_replays_neither_relation() -> None:
    connection = _LedgerConnection(_recorded_through(PRODUCTION_STEPS[-1].version))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "CREATE TABLE IF NOT EXISTS backend_p0_records" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
