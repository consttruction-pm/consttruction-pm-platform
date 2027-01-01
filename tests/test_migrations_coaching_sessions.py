"""Step 54 gives a deployed database the AI coaching-session register.

The Roadmap's own boundary for ``start_training_session`` separates the two kinds of data it
touches: "Read-only against reference data; session progress may be persisted separately"
(docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:44). The reference projects stay
immutable -- no step, including this one, writes to the reference bundle tables -- and what this
step creates is the coach's memory: which lesson a person reached, at what readiness the session
started, and when. Without a relation, a deploy restart forgets the lesson mid-course, and the
stateful coaching the Roadmap asks for degrades into a page that resets on every request.

The SQLite-backed preview already gets the table from ``SQLiteCoachingSessionStore.initialize()``,
so the surface was testable locally while a deployment would refuse every append. These tests pin
that step 54 converges such a database, that it is schema-only, and that the register carries the
same direct-API lock every post-step-16 table receives -- necessary here because a row names a
tenant, an actor and a project and records what that person was taught.
"""

from __future__ import annotations

from construction_pm.coaching_persistence import PostgresCoachingSessionStore
from construction_pm.deployment.migrations import (
    LEDGER_TABLE,
    PRODUCTION_STEPS,
    _harden_tables,
    _initialize_coaching_session_store,
    apply_migrations,
)

_STEP_NAME = "ai-coaching-session-store"
_TABLE = "ai_coaching_session_records"

# The one relation the store binds to. Append-only, so there is no second table for a mutation
# trail: every version of a session is its own row.
_REGISTERS = (f"CREATE TABLE IF NOT EXISTS {_TABLE}",)

# The lookups an answer depends on, not merely speeds up: the unique index is what makes a
# replayed idempotency key land on the same row instead of a second one, and the resume path
# reads the newest version for one actor and project.
_ORDERING = (
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_ai_coaching_session_idempotency",
    "CREATE INDEX IF NOT EXISTS ix_ai_coaching_session_actor",
    "CREATE INDEX IF NOT EXISTS ix_ai_coaching_session_recent",
)

# Columns whose absence would silently corrupt a journal rather than raise: the version is the
# optimistic-concurrency token, the digest distinguishes a replay from a conflict, and
# payload_json is the record itself.
_COLUMNS = (
    "session_version INTEGER NOT NULL",
    "request_digest TEXT NOT NULL",
    "readiness_digest TEXT NOT NULL",
    "payload_json TEXT NOT NULL",
    "PRIMARY KEY (tenant_id, session_id, session_version)",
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
    """Answers the ledger and catalog reads ``apply_migrations`` performs.

    Unlike the sibling fakes this one keeps what a boot records: ``ledger_version`` is read back
    from the ledger, so a connection that forgot the row it was told to insert could not show that
    the new step actually landed.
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
            # A Supabase-shaped deployment has both client roles, so the step must
            # revoke from them rather than silently skipping the lock.
            return _Result([("anon",), ("authenticated",)])
        if statement.startswith(f"INSERT INTO {LEDGER_TABLE}"):
            version, name, checksum, step_revision = params[:4]
            self.recorded.append((version, name, checksum, None, step_revision))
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


def test_the_step_creates_the_register_and_locks_it() -> None:
    connection, statements = _recording_connection()

    _initialize_coaching_session_store(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation
    for column in _COLUMNS:
        assert column in sql, column
    # Journaling, not mutable state: the store has no update or delete path, so the register must
    # not be created with a shape that invites one.
    assert "ON UPDATE" not in sql.upper()
    # Coaching progress is personal data about a named person, so the direct-API clients get the
    # same restrictive policy every table created after step 16 carries.
    assert f"REVOKE ALL PRIVILEGES ON TABLE {_TABLE} FROM anon" in sql
    assert f"REVOKE ALL PRIVILEGES ON TABLE {_TABLE} FROM authenticated" in sql
    assert "cubi_block_direct_api_clients" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql
    # Schema only: converging a database must not touch a stored session.
    for line in statements:
        head = line.strip().upper()
        assert not head.startswith(("INSERT", "UPDATE", "DELETE", "TRUNCATE", "DROP"))
    # Statement by statement: psycopg has no ``executescript`` and SQLite's PRAGMA is not
    # portable; a ``?`` bind would fail the whole step on the deployment.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    assert not any("?" in line for line in statements), "psycopg binds %s, not ?"


def test_the_hardening_is_the_step_not_only_the_store() -> None:
    # Negative control for the assertion above: the store's own DDL is schema only, so a step
    # body that merely delegated would leave the register readable by the client roles. The lock
    # has to be attributed to ``_initialize_coaching_session_store``, not assumed from context.
    connection, statements = _recording_connection()

    PostgresCoachingSessionStore(connection).initialize()

    assert "REVOKE ALL PRIVILEGES" not in "\n".join(statements)
    assert "cubi_block_direct_api_clients" not in "\n".join(statements)
    # And the hardening helper is what supplies it when the step calls it.
    _harden_tables(connection, (_TABLE,))  # type: ignore[arg-type]
    assert "cubi_block_direct_api_clients" in "\n".join(statements)


def test_the_step_is_registered_at_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == 54
    assert step.run is _initialize_coaching_session_store
    assert step.revision == 1
    # Step 53 (the external-application dictionary) precedes this one, and steps 55 (#2481's summarize
    # store registers), 56 (the Admin Preferences summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register)
    # were appended behind it when this register took slot 54, so the claim here is that this register holds
    # its own slot in the tail region, not that the registry stops at some number.
    assert PRODUCTION_STEPS[-1].version > step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    # A recorded step is never re-run, so the relation can only arrive as a new version.
    assert len([entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_a_database_recorded_through_step_53_applies_the_coaching_step_and_what_follows() -> None:
    # This is the deployed ledger: every step up to the external-application dictionary recorded.
    # Steps 55 to 64 were appended behind this register, so a boot from that state applies the coaching
    # register and the eight steps that follow it, in version order.
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 54
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 55 (#2481's summarize store registers), 56 and 57 (this unit's periods cell and summary
    # register), and 58 (the baseline current-project source), and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) are pending on the same boot, so the claim here is that the coaching register arrives first
    # and arrives once.
    assert [step["version"] for step in report.applied] == [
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
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
        "summarize-store-registers",
        "project-administration-summarize-periods",
        "project-summary-register",
        "baseline-current-project-source",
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
    assert not report.failed
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, 54))
    assert report.ledger_version == len(PRODUCTION_STEPS)
    sql = connection.statements()
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation
    assert f"REVOKE ALL PRIVILEGES ON TABLE {_TABLE}" in sql


def test_a_converged_database_does_not_replay_the_register() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # Nothing is re-run, so an idle boot cannot disturb a stored session journal.
    assert _TABLE not in connection.statements()


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]
