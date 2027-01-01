"""Step 55 puts the two out-of-registry summarize registers under a version.

The version is 55. Main claimed 53 with ``external-application-dictionary`` (TOOLS-003,
#2485, commit 8029bf5d5) at 00:10Z on 2026-12-16 and 54 with ``ai-coaching-session-store``
(#2493, commit e4fdeb522) at 12:15Z the same day, both after this unit measured a
zero-overlap merge against main ``45438e72a``. Rule 2 asks for the next free version, and
that number is a shared ledger position, not a private constant, so this file moves with
the registry instead of asserting an older one.

Tools > Summarize keeps its rollup and its run state in ``project_summary_rollup`` and
``project_summarize_state``. Those two tables reached the production database on
2026-12-14 through an owner-authorized DDL session of six statements, not through the
registry: ``@migration-ddl-1797215148.json`` records 154 -> 156 public tables with
``results`` naming ``project_summary_rollup``, ``project_summarize_state`` and
``idx_project_summary_rollup_project`` as CREATE TABLE / CREATE INDEX, and the same
artifact states the remedy it deliberately did not take - "the durable fix is
migrations.py rule 2 - a NEW migration step with the next free version - which is a
repository write outside this task's scope". Nothing in ``PRODUCTION_STEPS`` created
them because their DDL lives with the sqlite store (``summarize_persistence.py:48-83``,
executed by ``SQLiteProjectSummaryStore.initialize()`` at ``:177-181``) and the deployed
composition builds that store only when it finds a sqlite connection
(``http/production_composition.py:485-491``). So the deployed database carried two
registers that no recorded version owned - the condition whose code/shape disagreement
took the deployment down the same day - and every cold boot of the registry alone
produced a schema the deployment does not have.

These tests pin the step to the shape that remedy has to keep: it holds its own version in
a contiguous registry, its body is the store's own three statements executed
unchanged and in dependency order, every one of them additive, applied exactly once on a
database recorded through the step before it, never re-run once recorded, and - against a real
PostgreSQL - converging the registers *without* changing the structural fingerprint the
out-of-registry DDL had already produced. Each static assertion is paired with a control
that planted breakage must trip, so a green run means the comparator actually looked.
"""

from __future__ import annotations

import os
import uuid

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    MigrationStep,
    _initialize_summarize_store_registers,
    _validate_registry,
    apply_migrations,
    schema_fingerprint,
)
from construction_pm.summarize_persistence import (
    CREATE_PROJECT_SUMMARIZE_STATE,
    CREATE_PROJECT_SUMMARY_ROLLUP,
    CREATE_PROJECT_SUMMARY_ROLLUP_PROJECT_INDEX,
)

_STEP = _STEP_VERSION = 55
_STEP_NAME = "summarize-store-registers"
_ROLLUP_COLUMNS = (
    "tenant_id", "project_id", "wbs_id", "level", "units", "actual_units",
    "remaining_units", "planned_cost", "actual_cost", "remaining_cost", "currency",
    "currency_mixed", "descendant_activity_count", "summarized_at", "schema_version",
)
_STATE_COLUMNS = (
    "tenant_id", "project_id", "summarize_to_wbs_level", "last_summarized_at",
    "record_revision", "schema_version",
)
_STORE_STATEMENTS = (
    CREATE_PROJECT_SUMMARY_ROLLUP,
    CREATE_PROJECT_SUMMARIZE_STATE,
    CREATE_PROJECT_SUMMARY_ROLLUP_PROJECT_INDEX,
)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    """Keeps every statement the step body emits, verbatim and in order."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        return _Result()

    def text(self) -> str:
        return "\n".join(self.statements)


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs."""

    def __init__(self, recorded: list[tuple]) -> None:
        self.recorded = recorded
        self.calls: list[str] = []

    def execute(self, sql: str, params=()):
        self.calls.append(sql)
        statement = " ".join(sql.split())
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision "
            "FROM cubi_schema_migration"
        ):
            return _Result(list(self.recorded))
        if statement.startswith("SELECT version, body_hash FROM cubi_schema_migration"):
            return _Result([(row[0], None) for row in self.recorded])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Result([])
        if statement.startswith("SELECT to_regclass"):
            return _Result([])
        if statement.startswith("SELECT rolname FROM pg_roles"):
            return _Result([])
        return _Result()

    def statements(self) -> str:
        return "\n".join(self.calls)


def _recorded(through: int) -> list[tuple]:
    """The deployed ledger, as it would read with every step through ``through``."""

    return [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version <= through
    ]


def _step_by_name(name: str) -> MigrationStep:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]


# ---------------------------------------------------------------------------
# the registry entry itself
# ---------------------------------------------------------------------------


def test_the_registry_gains_exactly_one_new_version_at_its_own_slot() -> None:
    step = _step_by_name(_STEP_NAME)
    # TOOLS-005's summarization-periods cell (56) and summary register (57) were appended behind
    # this step when #2481 took slot 55, so the claim here is that the register holds its own slot
    # in a contiguous registry, not that the registry stops at it. Renamed from
    # test_the_registry_gains_exactly_one_new_newest_version, which is what this asserted while 55
    # was the tail.
    assert step.version == _STEP_VERSION
    assert step.version < PRODUCTION_STEPS[-1].version
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].name == _STEP_NAME
    assert step.revision == 1
    assert step.run is _initialize_summarize_store_registers
    # Rule 2 is only honoured if the change arrives as a fresh version: the version
    # space stays contiguous and no recorded step's identity moved.
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert _validate_registry(PRODUCTION_STEPS) == PRODUCTION_STEPS
    previous = _validate_registry(PRODUCTION_STEPS[:-1])
    assert [(e.version, e.checksum) for e in previous] == [
        (e.version, e.checksum) for e in PRODUCTION_STEPS[:-1]
    ]


def test_the_body_runs_the_stores_own_statements_unchanged_and_in_order() -> None:
    connection = _RecordingConnection()

    _initialize_summarize_store_registers(connection)  # type: ignore[arg-type]

    # Identity with the store's constants, not a paraphrase: if the register's DDL
    # changes, this step changes with it instead of drifting from it.
    assert connection.statements == list(_STORE_STATEMENTS)
    joined = connection.text()
    for fragment in ("project_summary_rollup", "project_summarize_state",
                     "idx_project_summary_rollup_project"):
        assert fragment in joined, fragment
    assert joined.index("CREATE TABLE IF NOT EXISTS project_summary_rollup") < (
        joined.index("CREATE INDEX IF NOT EXISTS idx_project_summary_rollup_project")
    )


def test_the_step_is_additive_and_carries_no_bind_marker() -> None:
    """Rule 3: this module may never destroy, so the body is checked by text."""

    connection = _RecordingConnection()

    _initialize_summarize_store_registers(connection)  # type: ignore[arg-type]

    upper = " ".join(connection.text().split()).upper()
    for verb in (
        "DROP TABLE", "DROP COLUMN", "DROP INDEX", "TRUNCATE", "DELETE FROM",
        "INSERT INTO", "UPDATE ", "ALTER TABLE",
    ):
        assert verb not in upper, verb
    for line in connection.statements:
        assert "?" not in line, line
        head = line.strip().upper()
        assert not head.startswith(("DROP", "TRUNCATE", "DELETE", "INSERT", "UPDATE"))
        assert "IF NOT EXISTS" in head, line[:70]


def test_a_planted_breakage_trips_every_comparator_above() -> None:
    """Controls: the equalities are load-bearing, not vacuous."""

    connection = _RecordingConnection()
    _initialize_summarize_store_registers(connection)  # type: ignore[arg-type]

    reversed_statements = list(reversed(_STORE_STATEMENTS))
    assert connection.statements != reversed_statements
    assert connection.statements != [s.replace("project_summary_rollup", "cubi_rollup")
                                     for s in _STORE_STATEMENTS]
    assert connection.statements != [s + "\n; DROP TABLE project_summary_rollup"
                                     for s in _STORE_STATEMENTS]
    # A body that differs only in whitespace still moves the step's body hash.
    def _drifted(conn) -> None:
        conn.execute(CREATE_PROJECT_SUMMARY_ROLLUP.rstrip() + " ")

    assert MigrationStep(
        _STEP_VERSION, _STEP_NAME, 1, _drifted
    ).body_hash != _step_by_name(_STEP_NAME).body_hash
    with pytest.raises(AssertionError):
        assert _validate_registry(PRODUCTION_STEPS[:-1])[-1].version == _STEP_VERSION


# ---------------------------------------------------------------------------
# execution semantics
# ---------------------------------------------------------------------------


def test_a_database_recorded_through_the_previous_step_applies_the_store_registers_first() -> None:
    # This is the deployed ledger: every step through 54 recorded. Steps 56 (the summarization-
    # periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) were appended behind this one, and 67 (the job-service register), 68 (the project-website publisher) and 69 (the Earned Value tab's cell) behind those, so a boot from
    # that state applies the store registers first and the steps that follow, in version
    # order. Renamed from ..._applies_exactly_55.
    connection = _LedgerConnection(_recorded(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert [step["version"] for step in report.applied] == [
        _STEP_VERSION,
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
    assert report.failed == ()
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, _STEP_VERSION))
    # The double answers the ledger read from its fixed fixture, so it still reports the
    # recorded maximum; the row the boot wrote is asserted on the real database instead.
    assert report.ledger_version == _STEP_VERSION - 1
    sql = connection.statements()
    assert "CREATE TABLE IF NOT EXISTS project_summary_rollup" in sql
    assert "CREATE TABLE IF NOT EXISTS project_summarize_state" in sql


def test_a_recorded_step_55_is_never_re_run() -> None:
    # The idle state is a ledger with nothing pending on it. Two steps were appended behind this
    # one, so recording through 55 alone now leaves work on the boot; the ledger is recorded
    # through the newest step, and the claim stays exactly what it was: 55 is never re-run and an
    # idle boot emits no summarize statement.
    connection = _LedgerConnection(_recorded(len(PRODUCTION_STEPS)))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.failed == ()
    assert _STEP_VERSION in report.already_applied
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # An idle boot emits no summarize statement at all, which is the property whose
    # violation took the deployment down on 2026-12-14.
    assert "project_summary_rollup" not in connection.statements()


# ---------------------------------------------------------------------------
# the same properties on a real PostgreSQL
# ---------------------------------------------------------------------------

if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


def _connect(schema: str):
    import psycopg

    admin = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    admin.execute(f'CREATE SCHEMA "{schema}"')
    return admin, psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options=f"-c search_path={schema}",
    )


def _tables(connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT table_name FROM information_schema.tables"
            " WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'"
        ).fetchall()
    }


def _columns(connection, table: str) -> list[str]:
    return [
        str(row[0])
        for row in connection.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND table_name = %s"
            " ORDER BY ordinal_position",
            (table,),
        ).fetchall()
    ]


def _indexes(connection, table: str) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
            " AND tablename = %s",
            (table,),
        ).fetchall()
    }


@_live
def test_a_cold_boot_creates_both_registers_exactly_as_the_store_describes_them() -> None:
    """The registry alone now produces the deployed shape, on a real database."""

    schema = f"cubi_step55_boot_{uuid.uuid4().hex[:10]}"
    admin, connection = _connect(schema)
    try:
        report = apply_migrations(connection)
        assert report.failed == (), report.failed
        assert [step["version"] for step in report.applied] == [
            entry.version for entry in PRODUCTION_STEPS
        ]
        assert report.drift is None, report.drift
        tables = _tables(connection)
        assert {"project_summary_rollup", "project_summarize_state"} <= tables
        assert _columns(connection, "project_summary_rollup") == list(_ROLLUP_COLUMNS)
        assert _columns(connection, "project_summarize_state") == list(_STATE_COLUMNS)
        assert "idx_project_summary_rollup_project" in _indexes(
            connection, "project_summary_rollup"
        )
        # The fingerprint the boot records is the shape it created.
        digest, table_count = schema_fingerprint(connection)
        assert table_count == report.table_count == len(tables)
        assert digest == report.schema_hash
        replay = apply_migrations(connection)
        assert replay.applied == ()
        assert replay.drift is None, replay.drift
        assert replay.schema_hash == digest
    finally:
        connection.close()
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()


@_live
def test_the_step_converges_the_out_of_registry_shape_without_moving_it() -> None:
    """The deployment's own history, replayed: hand-applied DDL, then the new step.

    Steps 1..54 on an empty database do not create the two registers - that is the
    deployed gap. Issuing the store's statements by hand reproduces exactly what the
    2026-12-14 session did, and the next boot has to converge them onto a version
    without changing one column of what the deployment already has. A further idle
    boot must report no drift: the structural finding the DDL artifact predicted as
    its known side effect is closed by the step, not by re-baselining a hash.
    """

    schema = f"cubi_step55_conv_{uuid.uuid4().hex[:10]}"
    admin, connection = _connect(schema)
    try:
        before = apply_migrations(connection, steps=PRODUCTION_STEPS[:_STEP_VERSION - 1])
        assert before.failed == (), before.failed
        assert [step["version"] for step in before.applied] == list(
            range(1, _STEP_VERSION)
        )
        gap = _tables(connection)
        assert not {"project_summary_rollup", "project_summarize_state"} & gap
        assert "activity_master" in gap
        pre_hash, pre_tables = schema_fingerprint(connection)

        for statement in _STORE_STATEMENTS:
            connection.execute(statement)
        hand_hash, hand_tables = schema_fingerprint(connection)
        assert hand_hash != pre_hash
        assert hand_tables == pre_tables + 2

        # Merge 5 put two steps behind this one. An unbounded boot no longer answers with [55], it
        # answers with [55, 56, 57] and re-cuts the fingerprint this test exists to preserve, so the
        # convergence boot is bounded to this step's own slot. Bounded, every assertion below is the
        # assertion main wrote, for the reason main wrote it.
        report = apply_migrations(connection, steps=PRODUCTION_STEPS[:_STEP_VERSION])
        assert [step["version"] for step in report.applied] == [_STEP_VERSION]
        assert report.failed == (), report.failed
        assert report.drift is None, report.drift
        # Converged, not re-cut: the fingerprint the boot sees equals the one the
        # out-of-registry DDL had already produced.
        assert report.schema_hash == hand_hash
        assert report.table_count == hand_tables

        # "Idle" now has two meanings — nothing left at this slot, nothing left in the ledger — and
        # merge 5 made them different statements. This one is about the slot.
        idle = apply_migrations(connection, steps=PRODUCTION_STEPS[:_STEP_VERSION])
        assert idle.applied == ()
        assert idle.drift is None, idle.drift
        rows = connection.execute(
            "SELECT version, name, body_hash IS NOT NULL, structure_hash IS NOT NULL"
            " FROM cubi_schema_migration WHERE version = 55"
        ).fetchall()
        assert len(rows) == 1 and rows[0][1] == _STEP_NAME
        assert rows[0][2] is True  # the ledger records the step's own body hash
        assert rows[0][3] is True  # the boot that applied it re-baselines the fingerprint
        last = connection.execute(
            "SELECT version, structure_hash FROM cubi_schema_migration"
            " WHERE structure_hash IS NOT NULL ORDER BY version DESC LIMIT 1"
        ).fetchone()
        assert int(last[0]) == _STEP_VERSION

        # What this branch's own steps do to the shape above, since they now exist behind it: a full
        # boot finds nothing to undo here and leaves both registers standing. Asserted rather than
        # assumed — before merge 5 there was nothing after 55 to test.
        rest = apply_migrations(connection)
        assert [step["version"] for step in rest.applied] == list(
            range(_STEP_VERSION + 1, len(PRODUCTION_STEPS) + 1)
        ), rest.applied
        assert rest.failed == (), rest.failed
        after = _tables(connection)
        assert {"project_summary_rollup", "project_summarize_state"} <= after, sorted(after)
        kept = connection.execute(
            f"SELECT name FROM cubi_schema_migration WHERE version = {_STEP_VERSION}"
        ).fetchone()
        assert kept[0] == _STEP_NAME, kept
    finally:
        connection.close()
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()
