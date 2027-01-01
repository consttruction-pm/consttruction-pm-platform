"""Step 49 gives a deployed database the OAuth 2.1 grant relations.

§9 makes CUBI the authority for the Qoder connection: a connector may only reach a
CUBI account through an authorization code the account owner approved and a token
CUBI issued. Those are durable facts. If they lived only in process memory, a
deploy restart would re-issue a code that was already spent, ``revoke`` would stop
taking effect for a token the old process minted, and the recorded consent the
owner gave on the CUBI page would vanish -- which is exactly the "no anonymous or
shared access" rule the decision is written to enforce.

The relations already have an idempotent ``PostgresOAuthStore.initialize()``, and
only the SQLite-backed tests called it, so a Postgres deployment had none of them.
These tests pin that step 49 converges such a database, that it is schema-only, and
that it carries the same direct-API lock every post-step-16 table receives --
necessary here because these rows hold token and secret hashes.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_oauth_authorization_server,
    apply_migrations,
)

# The four relations the authorization server reads on its first request.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS oauth_clients",
    "CREATE TABLE IF NOT EXISTS oauth_authorization_code",
    "CREATE TABLE IF NOT EXISTS oauth_token",
    "CREATE TABLE IF NOT EXISTS oauth_client_consent",
)

# The lookups a correct answer depends on, not merely speeds up: a spent code must
# be found by its session so a family can be killed, and a replay check reads a
# token by kind and family.
_ORDERING = (
    "CREATE INDEX IF NOT EXISTS oauth_code_session",
    "CREATE INDEX IF NOT EXISTS oauth_token_lookup",
    "CREATE INDEX IF NOT EXISTS oauth_token_grant",
    "CREATE INDEX IF NOT EXISTS oauth_token_session",
)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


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
        if statement.startswith("SELECT rolname FROM pg_roles"):
            # A Supabase-shaped deployment has both client roles, so the step must
            # revoke from them rather than silently skipping the lock.
            return _Result([("anon",), ("authenticated",)])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _recording_connection() -> tuple[object, list[str]]:
    """A connection that records every statement the step body emits."""

    statements: list[str] = []

    class _Connection:
        def execute(self, sql: str, params=()):
            statements.append(sql)
            return _Result([("anon",), ("authenticated",)])

    return _Connection(), statements


def test_the_step_creates_the_grant_relations_and_locks_them() -> None:
    connection, statements = _recording_connection()

    _initialize_oauth_authorization_server(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation
    # Credential material: the direct-API clients get the same restrictive lock as
    # every table created after step 16, or a read of oauth_token would be a grant.
    assert "REVOKE ALL PRIVILEGES ON TABLE oauth_clients, oauth_authorization_code, oauth_token, oauth_client_consent FROM anon" in sql
    assert "REVOKE ALL PRIVILEGES ON TABLE oauth_clients, oauth_authorization_code, oauth_token, oauth_client_consent FROM authenticated" in sql
    assert "cubi_block_direct_api_clients" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql
    # Schema only: converging a database must not touch a stored grant.
    for line in statements:
        head = line.strip().upper()
        assert not head.startswith(("INSERT", "UPDATE", "DELETE", "TRUNCATE", "DROP"))
    # Statement by statement: psycopg has no ``executescript`` and SQLite's PRAGMA is
    # not portable; a ``?`` bind would fail the whole step on the deployment.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert not any("?" in line for line in statements), "psycopg binds %s, not ?"


def test_the_step_is_registered_at_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name("oauth-authorization-server")
    assert step.version == 51
    assert step.run is _initialize_oauth_authorization_server
    assert step.revision == 1
    # Steps 49 (the tracking-layout register) and 50 (the leveling-log register) precede
    # this one, and 52 (the proposals idempotency column), 53 (the external
    # application dictionary) and 54 (the ai coaching-session register) follow it, so the claim here
    # is that this register holds its own slot, not that it is the last entry.
    assert PRODUCTION_STEPS[-1].version > step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_global_change_step_applies_the_grants() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 49
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),
    # 51 (the OAuth authorization server), 52 (the proposals idempotency column) and 53
    # (the external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) and 67 (the Job Services register) all
    # follow the global change step, and the registry runs in version order.
    assert [step["version"] for step in report.applied] == [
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
    assert sorted(report.already_applied) == list(range(1, 49))
    sql = connection.statements()
    for relation in _REGISTERS:
        assert relation in sql, relation
    assert "REVOKE ALL PRIVILEGES ON TABLE oauth_clients" in sql


def test_a_converged_database_does_not_replay_the_grant_relations() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # Nothing is re-run, so an idle boot cannot disturb an issued token or consent.
    assert "oauth_" not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
