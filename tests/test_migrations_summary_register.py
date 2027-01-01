"""Step 57 gives a deployed database the register Tools > Summarize writes to.

Ch. 11 "Summary Service", printed page 9 of 31, makes the save the point of the command: "When
you summarize projects, P6 Professional calculates the summary values for activities and
resources, and then saves the new summary values to the project database, overwriting any
previously calculated summary values." Printed page 10 adds that the same command stores the
resource spreads the Admin Preferences section describes, and that clearing a checkbox leaves the
previously existing spreads standing — a claim that only means something if the spreads are
rows in a database.

``PostgresProjectSummaryStore`` (this unit) carries the three relations, and
``_build_project_summary_store`` hands the composed app that store on a PostgreSQL backend. Before
step 57 the composition answered ``None`` for anything but an ``sqlite3.Connection``, so a
PostgreSQL deployment mounted no register and every click answered
``503 SUMMARIZE_STORE_UNAVAILABLE``: the window could show a rollup in memory and refuse the save
Help's sentence promises. The tables cannot come from composition either, because the deployment
runs no boot-DDL (PR #2362) and a request-time ``CREATE TABLE`` would put a schema change on the
write path of an ordinary click — the same reason the tracking-layout (49), leveling-log (50) and
OAuth (51) registers each got their own step.

These tests pin step 57 to that shape: schema-only, portable to psycopg, ordered after the periods cell, idempotent,
and never re-run once the ledger records it. The live leg reproduces the deployed gap on a real
server — no register at all — and proves the click resolves afterwards.
"""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_summary_register,
    apply_migrations,
)

_STEP_NAME = "project-summary-register"
_STEP_VERSION = 57

# The three relations ch. 11's save needs, per PostgresProjectSummaryStore._PG_SCHEMA.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS project_summary_rollup",
    "CREATE TABLE IF NOT EXISTS project_summarize_state",
    "CREATE TABLE IF NOT EXISTS project_summary_periods",
)

# The lookups the dialog's own reads depend on: the rollup by project and level (the tree is
# rendered in level order) and the spreads by mode and subject (the overwrite is per mode).
_ORDERING = (
    "CREATE INDEX IF NOT EXISTS idx_project_summary_rollup_project",
    "CREATE INDEX IF NOT EXISTS idx_project_summary_periods_project",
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
    """Keeps every statement the step body emits and every transaction boundary it crosses."""

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.events: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        self.events.append("statement")
        return _Result()

    def commit(self) -> None:
        self.events.append("commit")

    @contextmanager
    def transaction(self):
        self.events.append("begin")
        yield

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
        if statement.startswith("SELECT rolname FROM pg_roles"):
            return _Result([])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]


def test_the_step_creates_the_register_and_nothing_else() -> None:
    connection = _RecordingConnection()

    _initialize_summary_register(connection)  # type: ignore[arg-type]

    sql = connection.text()
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation
    # Schema only: converging a deployment must not rewrite a stored rollup or a spread.
    for statement in connection.statements:
        assert " ".join(statement.split()).upper().startswith("CREATE "), statement
    # Money stays text on both registers, so a stored value keeps the spelling it was written with
    # (P6 stores an assignment's cost as text; the rollup adds it as Decimal).
    assert "planned_cost TEXT" in " ".join(sql.split())
    assert "schema_version TEXT" in " ".join(sql.split())


def test_the_step_leaves_the_transaction_to_the_migration() -> None:
    """``initialize()`` must not commit or nest: the step owns the surrounding transaction."""

    connection = _RecordingConnection()

    _initialize_summary_register(connection)  # type: ignore[arg-type]

    assert connection.events == ["statement"] * len(connection.events), connection.events
    assert "commit" not in connection.events and "begin" not in connection.events


def test_the_step_is_portable_to_psycopg() -> None:
    """No ``executescript``, one statement per ``execute``, and ``%s`` binds rather than ``?``."""

    connection = _RecordingConnection()

    _initialize_summary_register(connection)  # type: ignore[arg-type]

    joined = " ".join(connection.text().split()).upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    for statement in connection.statements:
        assert "?" not in statement, statement
        assert not statement.strip().endswith(";"), statement


def test_the_step_is_registered_at_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)

    assert step.version == _STEP_VERSION
    assert step.run is _initialize_summary_register
    assert step.revision == 1
    # Steps 58 (the baseline current-project source), 59 (the summary baseline register) and 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) are what
    # follows this register, so a further step still breaks this assertion instead of sliding past it.
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].version == _STEP_VERSION
    assert [entry.name for entry in PRODUCTION_STEPS[_STEP_VERSION:]] == [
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
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_periods_cell_applies_the_register() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < _STEP_VERSION
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 58 (the baseline current-project source), 59 (the summary baseline register), 60 (the field-operation
    # register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) now follow this register, so a boot recorded through the
    # periods cell applies all twenty-one; the claim here stays
    # specific about which is which.
    assert [step["version"] for step in report.applied] == [
        _STEP_VERSION,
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
    # A red step lands in ``failed`` and not in ``applied``, so the version claim alone can pass
    # while the boot is broken; the body claim proves the register was actually emitted.
    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert [step["name"] for step in report.applied] == [
        _STEP_NAME,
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
    assert sorted(report.already_applied) == list(range(1, _STEP_VERSION))
    sql = connection.statements()
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation


def test_a_converged_database_replays_neither_the_tables_nor_the_indexes() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # An idle boot emits no statement naming the register, so a stored rollup, a ceiling and a
    # spread cannot be disturbed by restarting the deployment.
    assert "project_summary" not in connection.statements()
    assert "project_summarize_state" not in connection.statements()


if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


@_live
def test_a_deployment_without_the_register_starts_answering_a_summarize_run() -> None:
    """The deployed gap, reproduced and retired against a real PostgreSQL.

    The deployed shape is the register absent entirely: a database whose ledger stops at step 56,
    with the three relations dropped. Before the step the composition's store cannot be built at
    all; after it the same click writes the rollup, the ceiling, and the spreads in one revision.
    """

    import psycopg

    from construction_pm.p6_summarize_periods import SummarizePeriods
    from construction_pm.summarize import rollup_periods, summarize_project
    from construction_pm.summarize_postgres import (
        PostgresProjectSummaryStore,
        summarize_register_status,
    )

    schema = f"cubi_step56_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(
        dsn, autocommit=True, options=f"-c search_path={schema}"
    )
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')

        # Boot everything, then roll the deployment back to the state Production was in: ledger
        # through step 56 and no register at all.
        boot = apply_migrations(connection)
        assert not boot.failed, [entry["signature"] for entry in boot.failed]
        assert _STEP_VERSION in [step["version"] for step in boot.applied]
        connection.execute("DELETE FROM cubi_schema_migration WHERE version >= %s", (_STEP_VERSION,))
        for relation in (
            "project_summary_rollup",
            "project_summarize_state",
            "project_summary_periods",
        ):
            connection.execute(f"DROP TABLE IF EXISTS {relation}")

        assert summarize_register_status(connection) == {
            "register": "project_summary_register",
            "relations": {
                "project_summary_rollup": False,
                "project_summarize_state": False,
                "project_summary_periods": False,
            },
            "complete": False,
        }

        report = apply_migrations(connection)

        # Steps 58 to 64 follow this register, so a boot rolled back to the periods cell replays all
        # eight; the claim stays specific about which step emitted which relation.
        assert [step["version"] for step in report.applied] == [
            _STEP_VERSION,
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
        assert not report.failed, [entry["signature"] for entry in report.failed]
        assert report.drift is None, report.drift
        assert summarize_register_status(connection)["complete"] is True

        # The exact write Help's sentence describes, on the deployment's own engine.
        wbs_rows = (
            {"wbs_id": "1", "parent_wbs_id": None, "level": 1},
            {"wbs_id": "1.1", "parent_wbs_id": "1", "level": 2},
        )
        activity_rows = ({"activity_id": "A-1", "wbs_id": "1.1"},)
        assignment_rows = (
            {"assignment": {"assignment_id": "AS-1", "currency": "USD", "activity_id": "A-1"}},
        )
        period_rows = (
            {
                "period": {
                    "assignment_id": "AS-1",
                    "activity_id": "A-1",
                    "resource_id": "R-1",
                    "period_start": "2026-01-05",
                    "units": "8",
                    "cost": "100",
                    "remaining_units": "8",
                    "remaining_cost": "100",
                }
            },
        )
        periods = SummarizePeriods(
            by_calendar=True, by_financial_period=False, wbs_interval="week", resource_interval="month"
        )
        spreads, spread_report = rollup_periods(
            wbs_rows=wbs_rows,
            activity_rows=activity_rows,
            rolled_rows=({"wbs_id": "1", "level": 1}, {"wbs_id": "1.1", "level": 2}),
            period_rows=period_rows,
            summarize_periods=periods,
            assignment_rows=assignment_rows,
        )
        assert spread_report["rows"] == len(spreads) > 0

        store = PostgresProjectSummaryStore(connection)
        result = summarize_project(
            tenant_id="tenant-step56",
            project_id="project-step56",
            project_name="Step 57",
            store=store,
            wbs_rows=wbs_rows,
            activity_rows=activity_rows,
            assignment_rows=assignment_rows,
            summarize_to_wbs_level=2,
            starting_wbs_id=None,
            expected_revision=None,
            summarized_at="2026-12-15T09:30:00+00:00",
            period_rows=period_rows,
            summarize_periods=periods,
        )
        assert result["error"] is None, result
        assert result["record_revision"] == 1
        assert result["spreads_written"] == spread_report["rows"]

        # A second connection reads the same rows: the values really are in the database.
        reader = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
        try:
            second = PostgresProjectSummaryStore(reader)
            assert [
                row["wbs_id"]
                for row in second.list_rows(
                    tenant_id="tenant-step56", project_id="project-step56"
                )
            ] == ["1", "1.1"]
            assert second.get_state(
                tenant_id="tenant-step56", project_id="project-step56"
            )["summarize_to_wbs_level"] == 2
            stored = second.list_periods(
                tenant_id="tenant-step56", project_id="project-step56"
            )
            assert len(stored) == result["spreads_written"]
            assert {(row["mode"], row["subject_kind"]) for row in stored} == {
                ("calendar", "wbs"),
                ("calendar", "resource"),
            }
            # The week field and the month field gave the same day two widths.
            widths = {(row["subject_kind"], row["interval"]) for row in stored}
            assert widths == {("wbs", "week"), ("resource", "month")}, widths
        finally:
            reader.close()

        # The register holds data now, so an idle boot must not touch it again.
        assert apply_migrations(connection).applied == ()
        assert connection.execute(
            "SELECT count(*) FROM project_summary_periods"
        ).fetchone()[0] == result["spreads_written"]
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
