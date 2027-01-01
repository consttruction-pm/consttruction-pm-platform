"""Step 52 gives a deployed proposals register the idempotency column the store binds.

The AI action runtime deduplicates a repeated tool call through a stored key:
``AIActionRuntime.propose`` refuses to write a second proposal whose
``idempotency_key`` already exists for that tenant and project, and the register that
makes this survive a restart is ``ai_action_proposals.idempotency_key`` plus the unique
partial index over it. ``PostgresAIActionRuntimeStore.initialize()`` has created both
since the column was added to the store's DDL, but the table on a deployed database came
from step 12, which is recorded and therefore never re-runs. Production measured on
2026-12-14 read eleven columns with ``idempotency_key`` absent and
``idx_ai_action_idempotency`` missing, on zero stored proposals (``@ai-store-gap-scan``
output: ``columns_read: {"ai_action_proposals": 11}``, both gap lists naming exactly those
two objects, with the comparator's own controls run to prove it can see a dropped column).

So the code and the deployed shape disagreed on every proposal path: ``create()`` binds
the column and ``get()`` and ``find_by_idempotency_key()`` read it, which on the old
shape is an ``UndefinedColumn:42703`` -- and ``create`` wraps storage failures as
``AIActionRuntimeError``, so the deployment answered a masked 500 rather than a schema
error. These tests pin step 52 to the fix: additive, idempotent, ordered so the column
exists before the index that names it, and never re-run once recorded.
"""

from __future__ import annotations

import os
import uuid

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_ai_action_idempotency_column,
    apply_migrations,
)

_STEP_NAME = "ai-action-idempotency-column"
# Steps 53 to 66 were appended after this one, so a boot from the deployed ledger reports
# all fifteen in version order.
_PENDING_NAMES = [
    _STEP_NAME,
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
_LEGACY_COLUMNS = 11  # what production answered for ai_action_proposals


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    """Keeps every statement the step body emits and answers the catalog reads."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        statement = " ".join(sql.split())
        if statement.startswith("SELECT rolname FROM pg_roles"):
            return _Result([])
        return _Result()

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
        if statement.startswith("SELECT to_regclass"):
            return _Result([("public.ai_action_proposals",)])
        if statement.startswith("SELECT rolname FROM pg_roles"):
            return _Result([])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]


def test_the_step_adds_the_column_before_the_index_that_names_it() -> None:
    connection = _RecordingConnection()

    _initialize_ai_action_idempotency_column(connection)  # type: ignore[arg-type]

    sql = " ".join(connection.text().split())
    assert (
        "ALTER TABLE IF EXISTS ai_action_proposals ADD COLUMN IF NOT EXISTS "
        "idempotency_key TEXT" in sql
    ), sql
    # The store's own converge statements run after the ALTER, because its
    # CREATE UNIQUE INDEX names idempotency_key and would abort on a legacy table.
    alter = next(
        index
        for index, line in enumerate(connection.statements)
        if line.strip().upper().startswith("ALTER TABLE")
    )
    index_statements = [
        index
        for index, line in enumerate(connection.statements)
        if "idx_ai_action_idempotency" in line
    ]
    assert index_statements, connection.statements
    assert all(alter < position for position in index_statements)
    assert "CREATE TABLE IF NOT EXISTS ai_action_proposals" in sql
    assert "WHERE idempotency_key IS NOT NULL" in sql


def test_the_step_is_additive_and_carries_no_bind_marker() -> None:
    connection = _RecordingConnection()

    _initialize_ai_action_idempotency_column(connection)  # type: ignore[arg-type]

    upper = " ".join(connection.text().split()).upper()
    for verb in (
        "DROP TABLE", "DROP COLUMN", "DROP INDEX", "TRUNCATE", "DELETE FROM",
        "INSERT INTO", "UPDATE ",
    ):
        assert verb not in upper, verb
    for line in connection.statements:
        # psycopg binds %s; a SQLite ``?`` would fail the step on the deployment.
        assert "?" not in line, line
        head = line.strip().upper()
        assert not head.startswith(("DROP", "TRUNCATE", "DELETE", "INSERT", "UPDATE"))


def test_the_step_is_registered_at_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == 52
    assert step.run is _initialize_ai_action_idempotency_column
    assert step.revision == 1
    # Steps 53 (the external-application dictionary, TOOLS-003), 54 (the AI coaching-session
    # register, #2493), 55 (the summarize store registers, #2481), 56 (the Admin Preferences
    # summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) were appended after this one, so the claim
    # here is that this register holds its own slot, not that it is the last entry.
    # Rule 2 says a later change arrives as a new version, which is exactly why this step keeps
    # version 52 rather than being renumbered or re-run.
    assert PRODUCTION_STEPS[51].version == step.version
    assert PRODUCTION_STEPS[-1].version > step.version
    assert PRODUCTION_STEPS[-1].name == "expense-register-cost-columns"
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_step_51_applies_the_steps_after_it() -> None:
    # This is the deployed ledger: fifty-one recorded steps. Steps 53 (the external-application
    # dictionary), 54 (the AI coaching-session register), 55 (the summarize store registers), 56 (the Admin
    # Preferences summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) were appended after this one, so
    # a boot from the deployed state applies all twenty-six pending steps, in version order.
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 52
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # 53 is the external-application dictionary, 54 the AI coaching-session register, 55 the summarize
    # store registers, 56 the summarization-periods cell then 57 the summary register, 58 the baseline
    # current-project source, 59 the summary baseline register, 60 the field-operation register and 61
    # the change-claim register, 62 the procurement register and 63 the Project Checker register and 64 the drift-settlement register and 65 the top-down estimation register; all
    # twenty-six are pending
    # here for the same reason 52 is.
    assert [step["version"] for step in report.applied] == [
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
    assert [step["name"] for step in report.applied] == _PENDING_NAMES
    assert not report.failed
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, 52))
    # The recorded rows carry no body hash in this fixture, so the boot baselines all
    # fifty-one of them rather than re-executing any of them.
    assert report.body_baseline == tuple(range(1, 52))
    sql = connection.statements()
    assert "ALTER TABLE IF EXISTS ai_action_proposals" in sql
    assert "idx_ai_action_idempotency" in sql


def test_a_converged_database_replays_neither_the_column_nor_the_index() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert not report.failed
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # An idle boot emits no proposals statement at all, which is the property whose
    # absence took the deployment down: a recorded step is not re-executed.
    assert "ai_action_proposals" not in connection.statements()


if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


def _proposal(store_connection, suffix: str, *, key: str | None, proposal_suffix: str = ""):
    from construction_pm.ai_action_boundary import AIActionProposal
    from construction_pm.ai_action_runtime import AIActionStoredProposal

    proposal = AIActionProposal(
        tenant_id=f"tenant-{suffix}",
        project_id=f"project-{suffix}",
        proposal_id=f"proposal-{suffix}{proposal_suffix}",
        tool_name="activity.create",
        action="create",
        requires_human_approval=True,
        requested_by="user-step52",
        evidence_refs=("source-row-1",),
        project_revision_id="revision-step52",
        resource_domain="activities",
    )
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    return AIActionStoredProposal(
        proposal=proposal,
        payload={"name": "Excavation"},
        status="proposed",
        created_at=now,
        updated_at=now,
        idempotency_key=key,
    )


@_live
def test_a_production_shaped_database_starts_answering_proposal_writes() -> None:
    """The deployed gap, reproduced and retired against a real PostgreSQL.

    The legacy shape is the one measured on production: the proposals table the store
    creates today, minus ``idempotency_key`` and minus its unique index, on a ledger
    recorded through step 51. Before the step the exact call the runtime makes raises
    ``UndefinedColumn``; after it the same call stores the row, the dedupe lookup finds
    it, and the unique partial index behaves like the constraint the runtime assumes.
    """

    import psycopg

    from construction_pm.ai_action_runtime import (
        AIActionRuntimeError,
        PostgresAIActionRuntimeStore,
    )

    schema = f"cubi_step52_{uuid.uuid4().hex[:12]}"
    connection = psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options=f"-c search_path={schema}",
    )
    admin = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')

        # Boot once so every relation exists, then roll the ledger back to the deployed
        # state (recorded through step 51) and re-shape the register the way production
        # actually had it.
        boot = apply_migrations(connection)
        assert not boot.failed
        assert 52 in [step["version"] for step in boot.applied]
        connection.execute("DELETE FROM cubi_schema_migration WHERE version >= 52")
        connection.execute("DROP INDEX IF EXISTS idx_ai_action_idempotency")
        connection.execute(
            "ALTER TABLE ai_action_proposals DROP COLUMN idempotency_key"
        )

        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema()"
                " AND table_name = 'ai_action_proposals'"
            ).fetchall()
        ]
        assert len(columns) == _LEGACY_COLUMNS, columns
        assert "idempotency_key" not in columns
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
                " AND tablename = 'ai_action_proposals'"
            ).fetchall()
        }
        assert "idx_ai_action_idempotency" not in indexes
        assert "idx_ai_action_scope_status" in indexes

        store = PostgresAIActionRuntimeStore(connection, initialize=False)
        suffix = uuid.uuid4().hex[:8]
        # create() swallows the storage failure into its own error name, so the
        # UndefinedColumn has to be read off the cause -- which is the 500 shape the
        # deployment would have served on a proposal write.
        with pytest.raises(AIActionRuntimeError) as raised:
            store.create(_proposal(connection, suffix, key="step52-key"))
        assert isinstance(raised.value.__cause__, psycopg.errors.UndefinedColumn)

        report = apply_migrations(connection)

        assert [step["version"] for step in report.applied] == [52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86]
        assert [step["name"] for step in report.applied] == _PENDING_NAMES
        assert not report.failed
        # Nothing about the recorded steps changed, so the boot that repairs the gap
        # reports no drift of any category.
        assert report.drift is None, report.drift
        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema()"
                " AND table_name = 'ai_action_proposals'"
            ).fetchall()
        ]
        assert len(columns) == _LEGACY_COLUMNS + 1
        assert "idempotency_key" in columns
        index_defs = {
            row[0]: row[1]
            for row in connection.execute(
                "SELECT indexname, indexdef FROM pg_indexes"
                " WHERE schemaname = current_schema()"
                " AND tablename = 'ai_action_proposals'"
            ).fetchall()
        }
        assert "idx_ai_action_idempotency" in index_defs
        assert "UNIQUE" in index_defs["idx_ai_action_idempotency"]
        assert "idempotency_key IS NOT NULL" in index_defs["idx_ai_action_idempotency"]

        # The write that failed now resolves, and the dedupe lookup reads it back.
        record = _proposal(connection, suffix, key="step52-key")
        store.create(record)
        found = store.find_by_idempotency_key(
            record.proposal.tenant_id, record.proposal.project_id, "step52-key"
        )
        assert found is not None
        assert found.proposal == record.proposal
        assert found.idempotency_key == "step52-key"
        assert store.get(
            record.proposal.proposal_id,
            tenant_id=record.proposal.tenant_id,
            project_id=record.proposal.project_id,
        ) is not None

        # A second call under the same key inside the same tenant and project is
        # refused by the index, not silently stored: that is the whole reason the
        # column exists, and the runtime's dedupe lookup depends on it.
        clash = _proposal(connection, suffix, key="step52-key", proposal_suffix="b")
        assert clash.proposal.project_id == record.proposal.project_id
        assert clash.proposal.proposal_id != record.proposal.proposal_id
        with pytest.raises(AIActionRuntimeError) as dup:
            store.create(clash)
        assert isinstance(dup.value.__cause__, psycopg.errors.UniqueViolation)
        # And the index is partial: unkeyed proposals stay unlimited.
        store.create(_proposal(connection, suffix + "c", key=None))
        store.create(_proposal(connection, suffix + "d", key=None))
        assert connection.execute(
            "SELECT count(*) FROM ai_action_proposals"
            " WHERE idempotency_key IS NULL"
        ).fetchone()[0] == 2

        # The register holds data now, so an idle boot must not touch it again.
        assert apply_migrations(connection).applied == ()
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
