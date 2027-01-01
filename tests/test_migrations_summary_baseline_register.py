"""Step 59 gives a deployed database the register the baseline half of Summarize writes to.

Ch. 11, "Select a baseline for summarization" (printed page 11 of 31, register page 434,
``docs/reference/help/engineering-v26/pages.txt:23527-23532``): "In the Project Baseline field, select
the baseline you want to use to summarize baseline project data. If you want to use the current
project to summarize baseline project data, select the current project." Step 57 mounted the register
for the current-data roll, so on a PostgreSQL deployment the command could save what it rolled from
today's data and had nowhere to save what it rolled against — the baseline column a dialog shows while
no database holds it is the same defect step 57 closed one relation earlier.

The new table carries ``source_kind``/``source_id`` on every row rather than a single project-level
setting, because Help's field accepts two different sources and one project can be re-summarized
against the other at any time. A stored budget rolled from a 2024 snapshot and a budget rolled from the
live project are different facts about the same WBS node; a register that kept only the number would
make them indistinguishable to whoever reads it next.

Step 57 is not edited: a database recorded through it never re-runs it, so a statement added to
``_PG_SCHEMA`` would be a statement the deployment stops emitting. These tests pin step 59 to that
shape — schema-only, portable to psycopg, ordered after the widening, idempotent, and never re-run
once recorded — and pin the PostgreSQL DDL to the SQLite store's own text so the two engines cannot
drift apart. The live leg reproduces the deployed gap on a real server and proves a run resolves it.
"""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_summary_baseline_register,
    _initialize_summary_register,
    apply_migrations,
)
from construction_pm.summarize_persistence import (
    CREATE_PROJECT_BASELINE_ROLLUP,
    CREATE_PROJECT_BASELINE_ROLLUP_PROJECT_INDEX,
)
from construction_pm.summarize_postgres import _PG_SCHEMA

_STEP_NAME = "summary-baseline-register"
_STEP_VERSION = 59

# The relation and the lookup the dialog's ordering depends on. Nothing else: a run that rolls both
# halves writes one transaction, and a step that also touched ``project_summary_rollup`` would put a
# second owner on data step 57 already owns.
_TABLE = "CREATE TABLE IF NOT EXISTS project_baseline_rollup"
_INDEX = "CREATE INDEX IF NOT EXISTS idx_project_baseline_rollup_project"

# The columns ch. 11's baseline roll needs to be readable afterwards, in stored order.
_COLUMNS = (
    "tenant_id",
    "project_id",
    "wbs_id",
    "level",
    "baseline_activity_count",
    "baseline_planned_start",
    "baseline_planned_finish",
    "baseline_budgeted_cost",
    "currency",
    "currency_mixed",
    "source_kind",
    "source_id",
    "summarized_at",
    "schema_version",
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


def _recorded_through(version: int) -> list[tuple]:
    return [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version <= version
    ]


def _column_names(ddl: str) -> list[str]:
    """The column names a ``CREATE TABLE`` declares, ignoring constraints and types."""

    body = ddl[ddl.index("(") + 1 : ddl.rindex("PRIMARY KEY")]
    names = []
    for line in body.splitlines():
        words = line.strip().rstrip(",").split()
        if len(words) >= 2 and words[0].isidentifier() and not words[0].upper().startswith(
            ("CONSTRAINT", "UNIQUE", "CHECK", "FOREIGN")
        ):
            names.append(words[0])
    return names


def test_the_step_creates_the_register_and_nothing_else() -> None:
    connection = _RecordingConnection()

    _initialize_summary_baseline_register(connection)  # type: ignore[arg-type]

    assert len(connection.statements) == 2, connection.statements
    sql = connection.text()
    assert _TABLE in sql and _INDEX in sql, sql
    for statement in connection.statements:
        head = " ".join(statement.split()).upper()
        assert head.startswith("CREATE "), statement
    upper = sql.upper()
    # Data-free by construction: converging a deployment must not rewrite a stored baseline roll.
    for verb in ("DROP", "TRUNCATE", "DELETE FROM", "INSERT INTO", "UPDATE "):
        assert verb not in upper, verb
    # Step 57 owns the other three relations; re-issuing their DDL here would hide a missing parent.
    assert "project_summary_periods" not in sql
    assert "p6_baseline_role_assignment" not in sql


def test_the_step_leaves_the_transaction_to_the_migration() -> None:
    connection = _RecordingConnection()

    _initialize_summary_baseline_register(connection)  # type: ignore[arg-type]

    assert connection.events == ["statement"] * len(connection.events), connection.events
    assert "commit" not in connection.events and "begin" not in connection.events


def test_the_step_is_portable_to_psycopg() -> None:
    connection = _RecordingConnection()

    _initialize_summary_baseline_register(connection)  # type: ignore[arg-type]

    joined = " ".join(connection.text().split()).upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    for statement in connection.statements:
        assert "?" not in statement, statement
        assert not statement.strip().endswith(";"), statement


def test_the_postgres_ddl_matches_the_sqlite_register_it_mirrors() -> None:
    """One shape on both engines: a rollup that stores a column SQLite lacks would silently differ."""

    postgres = _PG_BASELINE_TABLE_TEXT()
    assert _column_names(postgres) == _column_names(CREATE_PROJECT_BASELINE_ROLLUP)
    assert _column_names(postgres) == list(_COLUMNS)
    # Money and dates stay text, the same reason step 57 keeps a cost as text: the roll adds Decimal
    # and a numeric column would round the values the register exists to keep exact.
    assert "baseline_budgeted_cost TEXT" in " ".join(postgres.split())
    assert "baseline_planned_start TEXT" in " ".join(postgres.split())
    assert "source_kind TEXT NOT NULL" in " ".join(postgres.split())
    assert "source_id TEXT" in " ".join(postgres.split())
    assert "PRIMARY KEY (tenant_id, project_id, wbs_id)" in " ".join(postgres.split())


def _PG_BASELINE_TABLE_TEXT() -> str:
    from construction_pm.summarize_postgres import _PG_BASELINE_SCHEMA

    return _PG_BASELINE_SCHEMA[0]


def test_the_step_delegates_to_the_store_that_writes_the_table() -> None:
    """The store owns the DDL; a second copy in the step is how a register and its code drift."""

    body = _initialize_summary_baseline_register.__code__.co_consts
    assert not any(
        isinstance(const, str) and "CREATE TABLE" in const.upper() for const in body
    ), body
    # The attribute the step calls is the store's own method, not an inline copy of the DDL.
    assert "initialize_baseline_register" in _initialize_summary_baseline_register.__code__.co_names
    assert "_PG_BASELINE_SCHEMA" in (_initialize_summary_baseline_register.__doc__ or "")


def test_step_fifty_seven_still_emits_only_its_own_three_relations() -> None:
    """A database recorded through step 57 never re-runs it, so this relation cannot live in its body."""

    connection = _RecordingConnection()

    _initialize_summary_register(connection)  # type: ignore[arg-type]

    assert [s.strip() for s in connection.statements] == [s.strip() for s in _PG_SCHEMA]
    assert len(connection.statements) == 5, connection.statements
    assert "project_baseline_rollup" not in connection.text()


def test_the_step_holds_the_tail_of_a_contiguous_registry() -> None:
    step = _step_by_name(_STEP_NAME)
    assert step.version == _STEP_VERSION
    assert step.run is _initialize_summary_baseline_register
    assert step.revision == 1
    # The order is load-bearing: this step depends on nothing, but the summarize family must land
    # after the register it widens, and rule 2 means a further change arrives behind this one.
    assert PRODUCTION_STEPS[_STEP_VERSION - 1].version == _STEP_VERSION
    assert _step_by_name("project-summary-register").version < step.version
    assert _step_by_name("baseline-current-project-source").version < step.version
    assert [entry.name for entry in PRODUCTION_STEPS[step.version:]] == [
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
    assert len([entry.name for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]) == 1


def test_a_database_recorded_through_the_widening_applies_only_this_register() -> None:
    connection = _LedgerConnection(_recorded_through(_STEP_VERSION - 1))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert [step["version"] for step in report.applied] == [
        _STEP_VERSION,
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
    assert sorted(report.already_applied) == list(range(1, _STEP_VERSION))
    sql = connection.statements()
    assert _TABLE in sql
    assert _INDEX in sql


def test_a_converged_database_replays_neither_the_table_nor_the_index() -> None:
    connection = _LedgerConnection(_recorded_through(PRODUCTION_STEPS[-1].version))

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # An idle boot emits no statement naming the register, so a stored baseline roll cannot be
    # disturbed by restarting the deployment.
    assert "project_baseline_rollup" not in connection.statements()


if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.environ["P6_TEST_POSTGRES_DSN"]

_live = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)


@_live
def test_a_deployment_without_the_baseline_register_starts_answering_a_baseline_run() -> None:
    """The deployed gap, reproduced and retired on a real PostgreSQL.

    The deployed shape is step 57's register present and this one absent — exactly what a database
    recorded through step 58 looks like. Before the step the write fails on a missing relation; after
    it the same click stores one row per node, naming the source it rolled, and an idle boot leaves
    the rows alone.
    """

    import psycopg

    from construction_pm.summarize import BASELINE_SOURCE_CURRENT_PROJECT, rollup_baseline
    from construction_pm.summarize_postgres import PostgresProjectSummaryStore

    schema = f"cubi_step59_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(
        dsn, autocommit=True, options=f"-c search_path={schema}"
    )
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        boot = apply_migrations(connection)
        assert not boot.failed, [entry["signature"] for entry in boot.failed]
        assert _STEP_VERSION in [step["version"] for step in boot.applied]

        # Roll the deployment back to the state a step-58 database is in: ledger through 58, and the
        # relation this step owns dropped.
        connection.execute(
            "DELETE FROM cubi_schema_migration WHERE version >= %s", (_STEP_VERSION,)
        )
        connection.execute("DROP TABLE IF EXISTS project_baseline_rollup")
        assert connection.execute(
            "SELECT to_regclass(%s)", (f"{schema}.project_baseline_rollup",)
        ).fetchone()[0] is None
        store = PostgresProjectSummaryStore(connection)

        # The exact failure the deployment served: with the register absent, both halves of the
        # baseline answer fail on the missing relation. A tolerant read here would let the shipped
        # dialog report "no baseline rows" for a database that never had the table, which is the
        # silence step 59 exists to remove, so the assertion records the raise instead.
        with pytest.raises(psycopg.errors.UndefinedTable):
            store.list_baseline_rows(tenant_id="tenant-step59", project_id="project-step59")
        with pytest.raises(psycopg.errors.UndefinedTable):
            connection.execute(
                "INSERT INTO project_baseline_rollup (tenant_id, project_id, wbs_id, level,"
                " source_kind, summarized_at) VALUES (%s, %s, %s, %s, %s, %s)",
                ("tenant-step59", "project-step59", "1", 1, BASELINE_SOURCE_CURRENT_PROJECT, "x"),
            )

        report = apply_migrations(connection)

        # Steps 60 to 65 follow this register, so a boot rolled back to this version replays all
        # five; the claim stays specific about which step emitted which relation.
        assert [step["version"] for step in report.applied] == [
            _STEP_VERSION,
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

        # The same read now answers: the relation exists, and an untouched register is empty rather
        # than an error.
        assert [
            row[0]
            for row in store.list_baseline_rows(
                tenant_id="tenant-step59", project_id="project-step59"
            )
        ] == []

        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema()"
                " AND table_name = 'project_baseline_rollup'"
                " ORDER BY ordinal_position"
            ).fetchall()
        ]
        assert columns == list(_COLUMNS), columns
        index_defs = {
            row[0]: row[1]
            for row in connection.execute(
                "SELECT indexname, indexdef FROM pg_indexes"
                " WHERE schemaname = current_schema()"
                " AND tablename = 'project_baseline_rollup'"
            ).fetchall()
        }
        assert "idx_project_baseline_rollup_project" in index_defs

        # A real baseline roll, written through the store the deployment composes.
        wbs_rows = (
            {"wbs_id": "1", "parent_wbs_id": None, "level": 1},
            {"wbs_id": "1.1", "parent_wbs_id": "1", "level": 2},
        )
        baseline_rows = (
            {
                "activity_id": "A-1",
                "wbs_id": "1.1",
                "planned_start": "2026-01-05",
                "planned_finish": "2026-01-09",
                "budgeted_cost": "150",
                "currency": "USD",
            },
            {
                "activity_id": "A-2",
                "wbs_id": "1.1",
                "planned_start": "2026-02-01",
                "planned_finish": "2026-02-03",
                "budgeted_cost": "50",
                "currency": "USD",
            },
        )
        rows = rollup_baseline(wbs_rows=wbs_rows, baseline_rows=baseline_rows)
        saved = store.replace_rows(
            tenant_id="tenant-step59",
            project_id="project-step59",
            rows=(),
            summarized_at="2026-12-17T09:30:00+00:00",
            baseline_rows=rows,
            baseline_source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
            baseline_source_id=None,
        )
        assert saved["baseline_rows_written"] == len(rows) == 2

        stored = store.list_baseline_rows(
            tenant_id="tenant-step59", project_id="project-step59"
        )
        assert [row["wbs_id"] for row in stored] == ["1", "1.1"]
        # The parent rolled both activities' cost, and the range spans the whole subtree.
        assert stored[0]["baseline_activity_count"] == 2
        assert stored[0]["baseline_budgeted_cost"] == "200"
        assert stored[0]["baseline_planned_start"] == "2026-01-05"
        assert stored[0]["baseline_planned_finish"] == "2026-02-03"
        assert stored[0]["source_kind"] == BASELINE_SOURCE_CURRENT_PROJECT
        assert stored[0]["source_id"] is None
        assert stored[0]["currency"] == "USD"
        assert {row["summarized_at"] for row in stored} == {"2026-12-17T09:30:00Z"}

        # The register holds data now, so an idle boot must not touch it again.
        assert apply_migrations(connection).applied == ()
        assert connection.execute(
            "SELECT count(*) FROM project_baseline_rollup"
        ).fetchone()[0] == 2
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
