"""Step 61 gives a deployed database the register ``draft_change_request`` writes to.

The roadmap capability drafts a typed claim -- change, variation, notice or claim -- with its
reason, impact assumption and the evidence behind it, and the tool is built over
``ChangeClaimAPI`` (src/construction_pm/ai_action_tool_registry.py). Preview and the stdio
connector could serve it because SQLite owns a real connection; the deployment passed
``change_claims=None``, so the deployed registry simply lacked the capability
(src/construction_pm/deployment/production_runtime.py). ``PostgresChangeClaimRepository`` closes
that, and this step puts its two relations under a version so a boot converges the schema instead
of a store creating it while the WSGI app is still being built.

These tests pin what the deployed ledger does from each recorded state, that the body is
schema-only, and that the direct-API lock belongs to the step rather than to the store. The live
half -- that a drafted claim survives its process on a real PostgreSQL and replays to one record --
is `tests/integration/test_postgres_change_claim_register_live.py`, because that is the path the
``PostgreSQL Integration`` job selects. A row here names a tenant, a project, the actor who raised
the claim and the revision it was drafted against.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    _harden_tables,
    _initialize_change_claim_register,
    apply_migrations,
)
from construction_pm.change_claims import PostgresChangeClaimRepository

_STEP_VERSION = 61
_STEP_NAME = "change-claim-register"

# The relations the register owns. ``change_claim`` is keyed by tenant, project and resource id;
# the audit table's unique idempotency triple is what makes a replayed execution land on one
# draft, so it is part of the contract rather than an optimization.
_TABLES = (
    "CREATE TABLE IF NOT EXISTS change_claim (",
    "CREATE TABLE IF NOT EXISTS change_claim_audit (",
)
_COLUMNS = (
    "PRIMARY KEY (tenant_id, project_id, resource_id)",
    "UNIQUE (tenant_id, project_id, idempotency_key)",
    "payload_json TEXT NOT NULL",
    "evidence_refs_json TEXT NOT NULL",
    "contract_version TEXT NOT NULL",
    "fingerprint TEXT NOT NULL",
    "occurred_at TEXT NOT NULL",
    "recorded_at TIMESTAMPTZ NOT NULL",
)
_HARDENED = ("change_claim", "change_claim_audit")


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

    The ledger row is kept, not swallowed, so ``ledger_version`` can be read back and the test
    can show the new step actually landed.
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

    _initialize_change_claim_register(connection)  # type: ignore[arg-type]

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
    # Schema only: converging a database must not rewrite a drafted claim.
    for line in statements:
        head = line.strip().upper()
        assert not head.startswith(("INSERT INTO change_claim", "UPDATE change_claim"))
        assert not head.startswith(("DELETE", "TRUNCATE", "DROP TABLE"))
    # Statement by statement, psycopg binds ``%s``: no ``executescript``, no PRAGMA, no ``?``.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert not any("?" in line for line in statements), "psycopg binds %s, not ?"


def test_the_hardening_is_the_step_not_only_the_store() -> None:
    # Negative control: the repository's own DDL is schema only, so a step body that merely
    # delegated would leave a tenant's commercial claims readable by the direct-API client roles.
    connection, statements = _recording_connection()

    PostgresChangeClaimRepository(connection).initialize()  # type: ignore[arg-type]

    assert "REVOKE ALL PRIVILEGES" not in "\n".join(statements)
    assert "cubi_block_direct_api_clients" not in "\n".join(statements)
    _harden_tables(connection, _HARDENED)  # type: ignore[arg-type]
    assert "cubi_block_direct_api_clients" in "\n".join(statements)


def test_the_step_holds_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION
    assert step.run is _initialize_change_claim_register
    assert step.revision == 1
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME
    # Steps 62 (the procurement register), 63 (the Project Checker register) and 64 (the
    # drift-settlement register) were appended behind this one under rule 2, so what is pinned here is
    # the slot and the neighbours rather than the tail of the registry.
    assert PRODUCTION_STEPS[-1].version == _STEP_VERSION + 25
    assert PRODUCTION_STEPS[-1].name == "expense-register-cost-columns"
    # The registers it follows, appended under rule 2 rather than as a revision bump on a
    # recorded step: the field register owns step 60 and the baseline summary register 59.
    assert _step_by_name("field-operation-register").version == _STEP_VERSION - 1
    assert _step_by_name("ai-coaching-session-store").version < step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len([entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_a_database_recorded_through_step_60_applies_the_register_once() -> None:
    connection = _LedgerConnection(_recorded_through(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 62 (the procurement register), 63 (the Project Checker register) and 64 (the drift-settlement
    # register) and 65 (the top-down estimation register) and 66 (the status-update register) and 67 (the Job
    # Services register) and 68 (the project website publisher register) and 69 (the Admin earned-value defaults
    # cell) and 70 (the stored notebook-note register) ride the same boot, so the ledger records all eleven.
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
        _STEP_VERSION + 25,
        ]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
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
    assert "REVOKE ALL PRIVILEGES ON TABLE change_claim, change_claim_audit FROM anon" in sql


def test_a_converged_database_replays_neither_relation() -> None:
    connection = _LedgerConnection(_recorded_through(PRODUCTION_STEPS[-1].version))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "CREATE TABLE IF NOT EXISTS change_claim" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
