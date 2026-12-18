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
schema-only, that the direct-API lock belongs to the step rather than to the store, and -- on a
real PostgreSQL -- that a drafted claim survives its process there and replays to one record. A
row here names a tenant, a project, the actor who raised the claim and the revision it was
drafted against.
"""

from __future__ import annotations

import os
import uuid

import pytest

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
    assert PRODUCTION_STEPS[-1].version == _STEP_VERSION
    assert PRODUCTION_STEPS[-1].name == _STEP_NAME
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME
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

    assert [step["version"] for step in report.applied] == [_STEP_VERSION]
    assert [step["name"] for step in report.applied] == [_STEP_NAME]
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


if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


@_live
def test_a_deployed_database_answers_a_draft_and_replays_it() -> None:
    """The deployed gap, retired on the engine the deployment actually runs.

    The capability is a draft that survives its process: written through the service the tool
    calls, replayed by the same idempotency key to the same record, visible to another connection
    in the same tenant, invisible to a second tenant, and untouched by an idle boot.
    """

    import psycopg

    from construction_pm.change_claims import (
        ChangeClaim,
        ChangeClaimConflict,
        ChangeClaimService,
        ChangeClaimStatus,
        ChangeClaimType,
        PostgresChangeClaimRepository,
    )

    def draft(**overrides) -> ChangeClaim:
        values = {
            "tenant_id": "tenant-step61",
            "project_id": "project-step61",
            "resource_id": "cc-variation-live",
            "revision": 0,
            "resource_type": ChangeClaimType.VARIATION,
            "status": ChangeClaimStatus.DRAFT,
            "actor_id": "u-contract-manager",
            "occurred_at": "2026-12-18T09:15:00+03:30",
            "payload": {
                "reason": "groundwater encountered at level B1",
                "impact_assumption": "14 day extension",
                "estimated_value": "182000 USD",
            },
            "evidence_refs": ("photo-2291", "rfi-77"),
        }
        values.update(overrides)
        return ChangeClaim(**values)

    schema = f"cubi_step61_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        boot = apply_migrations(connection)
        assert not boot.failed, [entry["signature"] for entry in boot.failed]
        assert _STEP_VERSION in [step["version"] for step in boot.applied]
        for relation in ("change_claim", "change_claim_audit"):
            assert (
                connection.execute(
                    "SELECT to_regclass(%s)::text", (relation,)
                ).fetchone()[0]
                == relation
            )

        repository = PostgresChangeClaimRepository(connection)
        service = ChangeClaimService(repository)
        written = service.upsert(draft(), expected_revision=0, idempotency_key="exec-live-61")
        assert written.status is ChangeClaimStatus.DRAFT

        # The same execution replayed returns the same draft and journals it once, which is the
        # guarantee the tool's contract rests on and the reason ``persist`` stays off this class.
        replay = service.upsert(draft(), expected_revision=0, idempotency_key="exec-live-61")
        assert replay == written
        assert connection.execute(
            "SELECT count(*) FROM change_claim_audit WHERE idempotency_key=%s",
            ("exec-live-61",),
        ).fetchone()[0] == 1

        with pytest.raises(ChangeClaimConflict):
            service.upsert(
                draft(payload={"reason": "different cause"}),
                expected_revision=0,
                idempotency_key="exec-live-61",
            )
        with pytest.raises(ChangeClaimConflict):
            service.upsert(
                draft(resource_id="cc-notice-live"), expected_revision=7, idempotency_key="exec-live-62"
            )

        # A second connection reads the same row: the draft really is in the database.
        reader = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
        try:
            read_back = PostgresChangeClaimRepository(reader).get(
                "tenant-step61", "project-step61", "cc-variation-live"
            )
            assert read_back == written
            assert read_back.occurred_at == "2026-12-18T09:15:00+03:30"
            assert read_back.evidence_refs == ("photo-2291", "rfi-77")
            assert (
                PostgresChangeClaimRepository(reader).get(
                    "tenant-step61-other", "project-step61", "cc-variation-live"
                )
                is None
            )
        finally:
            reader.close()

        # The register holds data now, so an idle boot must not touch it again.
        assert apply_migrations(connection).applied == ()
        assert connection.execute("SELECT count(*) FROM change_claim").fetchone()[0] == 1
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
