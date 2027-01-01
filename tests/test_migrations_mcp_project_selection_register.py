"""Migration step 73 gives a deployed database the project-selection register the connector writes.

``cubi/project_select`` is answered once and expected to hold. It used to be a dictionary entry on one
``MCPServer`` keyed by the presenting access token's hash (``mcp_authentication.MCPAuthenticatedIdentity
.scope_key``), a key designed to disappear after ``ACCESS_TOKEN_TTL`` and to change on every refresh, in a
deployment where the next request may reach another instance entirely. The durable relation is
``mcp_project_selection`` (``src/construction_pm/mcp_project_selection.py``), keyed by the token
**family** — the grant — so the answer outlives the credential that recorded it.

The connector's own decisions are pinned in ``tests/test_mcp_project_selection_persistence.py``, and the
dialect in ``tests/integration/test_postgres_mcp_project_selection_live.py``. This file pins the *step*:
that it holds the registry tail, that its body is schema-only, that the direct-API lock belongs to the
step rather than to the store, and — the claim that cost a red CI run — that the step body never commits.

The last leg is the reason this file exists. ``_step_scope`` runs every step inside a transaction the boot
owns: a savepoint for an ``autocommit=False`` pool, psycopg's ``transaction()`` block for the autocommit
connections the integration suites use. A body that delegated to the store's ``initialize()`` — which
commits, because the stdio launcher owns its connection and needs the persistence — raised
``ProgrammingError`` on a real server, so the relation was never created and every later write fell over
with ``UndefinedTable``. The committed boot in CI reported
``migration step failed version=72 name=mcp-project-selection-register signature=ProgrammingError:-``
(numbered 72 when that boot was captured; the step sits at the tail as 73 now that main took 72 for
``project-website-report-columns``)
while every in-process leg stayed green. The store's sibling is the precedent:
``PostgresOAuthStore.initialize()`` (step 51, same registry, same live engine) emits DDL and commits
nothing. The schema text is shared between step and store; the transaction ownership is not.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    _harden_tables,
    _initialize_mcp_project_selection,
    apply_migrations,
)
from construction_pm.mcp_project_selection import (
    PostgresMCPProjectSelectionStore,
    SQLiteMCPProjectSelectionStore,
)

_STEP_VERSION = 73
_STEP_NAME = "mcp-project-selection-register"

# One relation, keyed by the triple rather than by a column checked afterwards: that is what makes a
# replayed family id from another account or tenant match nothing. The index serves the other direction
# of the same isolation promise — finding a project's selections when a membership goes away.
_TABLES = ("CREATE TABLE IF NOT EXISTS mcp_project_selection (",)
_COLUMNS = (
    "tenant_id TEXT NOT NULL",
    "user_id TEXT NOT NULL",
    "grant_id TEXT NOT NULL",
    "project_id TEXT NOT NULL",
    "revision_id TEXT",
    "updated_at TEXT NOT NULL DEFAULT ''",
    "PRIMARY KEY (tenant_id, user_id, grant_id)",
    "CREATE INDEX IF NOT EXISTS mcp_project_selection_project ON mcp_project_selection (tenant_id, project_id)",
)
_HARDENED = ("mcp_project_selection",)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    """Collects every statement a body emits, and answers only the role census ``_harden_tables`` runs."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        return _Result([("anon",), ("authenticated",)])

    def commit(self):
        self.statements.append("COMMIT")

    def sql(self) -> str:
        return "\n".join(self.statements)


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs.

    The recorded rows are kept rather than swallowed so ``ledger_version`` can be read back and the test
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
            # A Supabase-shaped deployment has both client roles, so the step must revoke from them
            # rather than silently skipping the lock.
            return _Result([("anon",), ("authenticated",)])
        if statement.startswith(f"INSERT INTO {LEDGER_TABLE}"):
            version, name, checksum, step_revision = params[:4]
            self.recorded.append((version, name, checksum, None, step_revision))
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _recorded_through(version: int) -> list[tuple[int, str, str, None, int]]:
    return [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version <= version
    ]


def test_the_step_body_creates_and_locks_the_relation() -> None:
    connection = _RecordingConnection()

    _initialize_mcp_project_selection(connection)  # type: ignore[arg-type]

    sql = connection.sql()
    for table in _TABLES:
        assert table in sql, table
    for column in _COLUMNS:
        assert column in sql, column
    for role in ("anon", "authenticated"):
        assert f"REVOKE ALL PRIVILEGES ON TABLE mcp_project_selection FROM {role}" in sql, role
    assert "ENABLE ROW LEVEL SECURITY" in sql
    assert "cubi_block_direct_api_clients" in sql
    # Schema only: a selection is written by the connector, never by a boot, and a boot must not rewrite
    # or drop an account's existing answer.
    for line in connection.statements:
        head = line.strip().upper()
        assert not head.startswith(("INSERT INTO", "UPDATE ", "DELETE FROM", "TRUNCATE"))
        assert not head.startswith("DROP TABLE")
    # The CB-15 discipline, and the exact defect this leg exists to keep dead: ``_step_scope`` owns the
    # transaction, so a commit here is a ProgrammingError that takes step 73 — and with it every later
    # write to the relation — down on a real server.
    assert "COMMIT" not in connection.statements, connection.statements
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert not any("?" in line for line in connection.statements), "psycopg binds %s, not ?"


def test_the_step_emits_the_schema_the_stores_read() -> None:
    """Parity, not coincidence: a run written on either engine has to read back on both.

    The step and the stores share one statement pair, so the deployed relation, the stdio launcher's
    file-backed one and the hosted Postgres one cannot drift into shapes the writer cannot read. The
    SQLite store's ``initialize()`` is the same text plus its own commit, which is the transaction
    ownership the step body is not allowed to take.
    """

    step = _RecordingConnection()
    _initialize_mcp_project_selection(step)  # type: ignore[arg-type]

    postgres = _RecordingConnection()
    PostgresMCPProjectSelectionStore(postgres).initialize_schema()  # type: ignore[arg-type]

    sqlite = _RecordingConnection()
    SQLiteMCPProjectSelectionStore(sqlite).initialize()  # type: ignore[arg-type]

    assert postgres.statements == step.statements[: len(postgres.statements)]
    assert sqlite.statements[:-1] == postgres.statements, sqlite.statements
    assert sqlite.statements[-1] == "COMMIT", "the launcher commits; a deployed boot does not"


def test_the_transaction_split_is_the_step_not_only_the_store() -> None:
    """Negative control for the red CI run: the committing variant is a different method.

    Had the step body called ``initialize()`` — the name a reader would reach for first — this leg is the
    one that goes red on a laptop instead of on the deployment's boot.
    """

    committing = _RecordingConnection()
    PostgresMCPProjectSelectionStore(committing).initialize()  # type: ignore[arg-type]
    assert committing.statements[-1] == "COMMIT"

    step = _RecordingConnection()
    _initialize_mcp_project_selection(step)  # type: ignore[arg-type]
    assert "COMMIT" not in step.statements, step.statements
    # The lock belongs to the step rather than to the store: a body that only ran the store's DDL would
    # leave one tenant's project selection readable through the direct-API client roles.
    plain = _RecordingConnection()
    PostgresMCPProjectSelectionStore(plain).initialize_schema()  # type: ignore[arg-type]
    assert "REVOKE ALL PRIVILEGES" not in plain.sql()
    assert "cubi_block_direct_api_clients" not in plain.sql()
    _harden_tables(plain, _HARDENED)  # type: ignore[arg-type]
    assert "cubi_block_direct_api_clients" in plain.sql()


def test_the_step_holds_its_slot_behind_the_website_report_register() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION
    assert step.run is _initialize_mcp_project_selection
    assert step.revision == 1
    # Appended at the tail under rule 2 rather than as a revision bump on a recorded step: the relation
    # it creates did not exist before this line, so nothing recorded can disagree about its shape.
    step = next(entry for entry in PRODUCTION_STEPS if entry.version == _STEP_VERSION)
    assert step.name == _STEP_NAME
    assert PRODUCTION_STEPS[-1].version == 86, "the tail is 86 expense-register-cost-columns now"
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME
    # The relation this one keys into is step 51's ``oauth_token`` — a selection cannot be consulted
    # before the grant table that minted its ``family_id`` exists. The two steps immediately ahead are the
    # website columns that landed on main while this branch was open, so the tail claim moved with them.
    assert _step_by_name("project-website-report-columns").version == _STEP_VERSION - 1
    assert _step_by_name("project-website-graphics-columns").version == _STEP_VERSION - 2
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len([entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_a_database_recorded_through_step_72_applies_the_register_once() -> None:
    connection = _LedgerConnection(_recorded_through(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert [(step["version"], step["name"]) for step in report.applied] == [
        (_STEP_VERSION, _STEP_NAME),
        (_STEP_VERSION + 1, "project-website-scheme-elements"),
        (_STEP_VERSION + 2, "identity-self-registered-account"),
        (_STEP_VERSION + 3, "ai-usage-ledger"),
        (_STEP_VERSION + 4, "ai-credit-pricing"),
        (_STEP_VERSION + 5, "ai-credit-settlement"),
        (_STEP_VERSION + 6, "ai-credit-sharing"),
        (_STEP_VERSION + 7, "portfolio-selection-session-table"),
        (_STEP_VERSION + 8, "scenario-reflection-registers"),
        (_STEP_VERSION + 9, "apply-actuals-registers"),
        (_STEP_VERSION + 10, "update-progress-register"),
        (_STEP_VERSION + 11, "constraint-register"),
        (_STEP_VERSION + 12, "resource-assignment-progress-columns"),
        (_STEP_VERSION + 13, "expense-register-cost-columns"),
    ]
    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    sql = connection.statements()
    for table in _TABLES:
        assert table in sql, table
    assert (
        "REVOKE ALL PRIVILEGES ON TABLE mcp_project_selection FROM anon" in sql
    )
    assert "COMMIT" not in sql


def test_a_converged_database_replays_nothing() -> None:
    connection = _LedgerConnection(_recorded_through(PRODUCTION_STEPS[-1].version))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "CREATE TABLE IF NOT EXISTS mcp_project_selection" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
