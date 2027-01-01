"""Step 47 gives a deployed database the account-type columns the session path reads.

Version 26 requires the sign-in itself, not a column: G57530-01 ch.8 "Managing User
Security (P6 Professional Only)" (printed pp. 1-3 of 21) makes an account exist so a
person can sign in and says "a user account alone isn't sufficient", with login names
of 1-255 characters and Admin Superusers as the only accounts that may manage
superusers; G57535-02 ch.12 "Setting up user security" (printed p. 25 of 49) and ch.14
"Login to Primavera P6 Professional dialog box" (printed p. 97 of 187) add that the
login name and password are entered at every sign-in and are case-sensitive. The
``account_type`` columns are the technical shape the product's own decision takes
(``docs/audits/ACCOUNT_TYPES_PROJECT_COLLABORATION_2026-12-08.md``: "``SessionUser.account_type`` +
ستون ``identity_sessions.account_type``"), and the registry is the schema authority
(``docs/architecture/CUBI_CANONICAL_DATABASE.md``).

On Production neither column existed: ``identity_sessions`` was created by
``PostgresIdentityStore.initialize()`` before the registry, no recorded step ever
touched that table, and step 44's classification is guarded by
``if {"account_type", "roles_json"} <= columns:`` so it recorded success while doing
nothing. ``load_session`` then raised ``column "account_type" does not exist`` and
every authenticated call answered 500 while readiness reported ``ready``. These tests
pin step 47 to the shape that fixes it - additive, idempotent, and never rewriting a
value an owner already set.
"""

from __future__ import annotations

import os
import uuid

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_identity_account_columns,
    apply_migrations,
)

_STEP_NAME = "identity-account-type-columns"

# The live database's identity shape, minus the column the code reads. Production
# carried exactly these columns when the 500 started.
_LEGACY_IDENTITY_USERS = """
CREATE TABLE IF NOT EXISTS identity_users (
    user_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    email TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    roles_json TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    locked_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ,
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    password_changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_test_user BOOLEAN NOT NULL DEFAULT FALSE,
    locale TEXT NOT NULL DEFAULT 'fa',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    role_keys_json TEXT NOT NULL DEFAULT '[]',
    username TEXT
)
"""
_LEGACY_IDENTITY_SESSIONS = """
CREATE TABLE IF NOT EXISTS identity_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    roles_json TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ
)
"""


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    """Answers only what step 47 asks, and keeps every statement it was given."""

    def __init__(self, *, present: bool = True) -> None:
        self.statements: list[str] = []
        self.present = present

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        statement = " ".join(sql.split())
        if statement.startswith("SELECT to_regclass"):
            return _Result([("schema.table",)] if self.present else [])
        if statement.startswith("SELECT rolname FROM pg_roles"):
            return _Result([])
        if statement.startswith("SELECT version, name, checksum, structure_hash"):
            return _Result([])
        return _Result()

    def text(self) -> str:
        return "\n".join(self.statements)


def _ledger_connection(recorded: list[tuple[int, str, str, None]]) -> _FakeLedger:
    return _FakeLedger(recorded)


class _FakeLedger:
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
        if statement.startswith("SELECT to_regclass"):
            # The identity tables are present in the deployed case this stands in for.
            return _Result([("schema.table",)])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]


def test_the_step_lands_only_the_account_type_columns() -> None:
    connection = _RecordingConnection()

    _initialize_identity_account_columns(connection)  # type: ignore[arg-type]

    sql = " ".join(connection.text().split())
    assert (
        "ALTER TABLE IF EXISTS identity_users ADD COLUMN IF NOT EXISTS account_type "
        "TEXT NOT NULL DEFAULT ''" in sql
    )
    assert "CREATE TABLE IF NOT EXISTS identity_sessions (" in sql
    assert (
        "ALTER TABLE IF EXISTS identity_sessions ADD COLUMN IF NOT EXISTS account_type "
        "TEXT NOT NULL DEFAULT ''" in sql
    )
    assert "CREATE INDEX IF NOT EXISTS identity_sessions_user" in sql
    assert "CREATE INDEX IF NOT EXISTS identity_sessions_expiry" in sql
    # The new register must not be reachable through the direct client API.
    assert "REVOKE" in sql or "ROW LEVEL SECURITY" in sql


def test_the_step_is_additive_and_never_rewrites_an_existing_classification() -> None:
    connection = _RecordingConnection()

    _initialize_identity_account_columns(connection)  # type: ignore[arg-type]

    sql = " ".join(connection.text().split())
    upper = sql.upper()
    for verb in ("DROP TABLE", "DROP COLUMN", "TRUNCATE", "DELETE FROM", "INSERT INTO"):
        assert verb not in upper, verb
    # Every classification sweep is limited to rows that carry no account type yet.
    assert upper.count("ACCOUNT_TYPE IS NULL OR ACCOUNT_TYPE = ''") >= 2
    for statement in connection.statements:
        if statement.strip().upper().startswith("UPDATE"):
            assert "account_type IS NULL OR account_type = ''" in statement, statement
    # And to rows that actually hold a role token, so an empty roles_json stays "".
    assert "length(btrim(coalesce(roles_json, ''))) > 2" in sql


def test_absent_identity_tables_are_skipped_not_broken() -> None:
    # A database where the identity foundation was never provisioned must still
    # converge: the ALTERs are IF EXISTS and no UPDATE is issued for a missing
    # relation, because one would abort the whole migration transaction.
    connection = _RecordingConnection(present=False)

    _initialize_identity_account_columns(connection)  # type: ignore[arg-type]

    sql = " ".join(connection.text().split())
    assert "ALTER TABLE IF EXISTS identity_users" in sql
    assert "UPDATE identity_users" not in sql
    # identity_sessions is created by the step itself, so its sweep does run.
    assert "UPDATE identity_sessions" in sql


def test_the_step_is_registered_near_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == 47
    assert step.run is _initialize_identity_account_columns
    assert step.revision == 1
    # Steps 48 to 50 (the global change, tracking-layout and leveling-log registers) were
    # appended after this one, so the claim here is that nothing precedes step 47 out of
    # order and its own position is fixed, not that it is the last entry.
    assert PRODUCTION_STEPS[-1].version > step.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_baseline_step_applies_the_columns() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 47
    ]
    connection = _ledger_connection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 48 to 64 (the global change, tracking-layout, leveling-log, OAuth
    # authorization server and proposals-idempotency registers, the external-application dictionary, the
    # AI coaching-session register, the summarize store registers, the summarization-periods cell and the
    # summary register) are pending on the same boot, and the registry runs in version order.
    assert [step["version"] for step in report.applied] == [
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
    assert sorted(report.already_applied) == list(range(1, 47))
    sql = connection.statements()
    assert "ALTER TABLE IF EXISTS identity_sessions ADD COLUMN IF NOT EXISTS account_type" in sql


def test_a_converged_database_does_not_replay_the_columns() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _ledger_connection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "identity_sessions" not in connection.statements()


if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


@_live
def test_a_production_shaped_database_starts_answering_session_reads() -> None:
    """The deployed failure, reproduced and retired against a real PostgreSQL.

    A legacy identity shape (no ``account_type`` anywhere) plus the rows Production
    had, then the whole registry. Afterwards the exact call that raised
    ``UndefinedColumn`` - ``PostgresIdentityStore.load_session`` - resolves the row.
    """

    import psycopg

    from construction_pm.identity_session import PostgresIdentityStore, StoredSession

    schema = f"cubi_step47_{uuid.uuid4().hex[:12]}"
    connection = psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options=f"-c search_path={schema}",
    )
    admin = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')

        # Step 1..46 already recorded on Production, so only the identity tables are
        # seeded here and the registry is asked to apply the tail: boot the whole
        # registry, then roll the ledger back to step 46 and re-shape the identity
        # tables the way the deployed database actually had them.
        apply_migrations(connection)
        connection.execute("DELETE FROM cubi_schema_migration WHERE version >= 47")
        connection.execute("DROP TABLE identity_sessions")
        connection.execute(_LEGACY_IDENTITY_SESSIONS)
        connection.execute("ALTER TABLE identity_users DROP COLUMN account_type")
        connection.execute(
            "INSERT INTO identity_users (user_id, tenant_id, email, display_name,"
            " roles_json, password_hash, username) VALUES"
            " ('user-step47', 'tenant-step47', 'step47@example.test', 'Step 47',"
            " '[\"global_admin\"]', 'x$argon2id$stub', 'step47')"
        )
        connection.execute(
            "INSERT INTO identity_sessions (token_hash, user_id, tenant_id, roles_json,"
            " created_at, last_seen_at, expires_at) VALUES"
            " ('hash-admin', 'user-step47', 'tenant-step47', '[\"global_admin\"]',"
            " now(), now(), now() + interval '12 hours'),"
            " ('hash-empty', 'user-step47', 'tenant-step47', '[]',"
            " now(), now(), now() + interval '12 hours')"
        )

        # This is the statement that raised UndefinedColumn on Production.
        store = PostgresIdentityStore(connection)
        with pytest.raises(psycopg.errors.UndefinedColumn):
            store.load_session("hash-admin", now=_now())

        report = apply_migrations(connection)

        assert [step["version"] for step in report.applied] == [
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
        assert [step["name"] for step in report.applied] == [
            _STEP_NAME,
            "global-change-registers",
            "tracking-layout-register",
            "leveling-log-register",
            "oauth-authorization-server",
            "ai-action-idempotency-column",
            # Steps 53 (the external-application dictionary), 54 (the AI coaching-session
            # store), 55 (the summarize-store registers), 56 (the summarization-periods cell)
            # then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) also follow.
            "external-application-dictionary",
            "ai-coaching-session-store",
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
        assert report.drift is None, report.drift
        columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema()"
                " AND table_name IN ('identity_users','identity_sessions')"
            ).fetchall()
        }
        assert "account_type" in columns
        rows = {
            row[0]: row[1]
            for row in connection.execute(
                "SELECT token_hash, account_type FROM identity_sessions"
                " ORDER BY token_hash"
            ).fetchall()
        }
        # Classified where a role token exists; left unclassified where it does not.
        assert rows == {"hash-admin": "global_admin", "hash-empty": ""}
        user_type = connection.execute(
            "SELECT account_type FROM identity_users WHERE user_id='user-step47'"
        ).fetchone()[0]
        assert user_type == "global_admin"

        # The read path that was 500 now returns the stored session.
        session = store.load_session("hash-admin", now=_now())
        assert session is not None
        assert session.user_id == "user-step47"
        assert session.tenant_id == "tenant-step47"
        assert session.account_type == "global_admin"
        assert sorted(session.roles) == ["global_admin"]

        # And a brand-new session can be written, which is what sign-in does.
        store.save_session(
            StoredSession(
                token_hash="hash-write",
                user_id="user-step47",
                tenant_id="tenant-step47",
                roles=frozenset({"global_admin"}),
                created_at=_now(),
                last_seen_at=_now(),
                expires_at=_now(),
                account_type="global_admin",
            )
        )
        assert store.load_session("hash-write", now=_now()) is not None

        # Re-running the step cannot change a classification the owner set by hand.
        connection.execute(
            "UPDATE identity_users SET account_type='free_user'"
            " WHERE user_id='user-step47'"
        )
        _initialize_identity_account_columns(connection)
        assert connection.execute(
            "SELECT account_type FROM identity_users WHERE user_id='user-step47'"
        ).fetchone()[0] == "free_user"
        assert apply_migrations(connection).applied == ()
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()


def _now():
    from datetime import datetime, timezone

    return datetime(2026, 12, 9, 4, 0, 0, tzinfo=timezone.utc)
