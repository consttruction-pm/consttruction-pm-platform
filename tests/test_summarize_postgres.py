"""The PostgreSQL twin of the Tools > Summarize register, pinned statement by statement.

Help ch. 11 printed p. 9 of 31 states the outcome in one sentence — the command "saves the new
summary values to the project database, overwriting any previously calculated summary values" —
and that sentence is what makes a second implementation worth testing rather than duplicating:
the deployment's database is PostgreSQL, so on a deployment the promise needs a PostgreSQL
register. The business rules are shared with the SQLite store through
``summarize_persistence.bind_period_rows``/``write_period_rows``, so what this file pins is the
transport half that could only be wrong here:

* psycopg has no ``executescript`` and binds ``%s``, never ``?`` — one statement per ``execute``,
  as every other post-step-16 register in this repository does.
* ``initialize()`` must not commit or nest a transaction, because migration step 57 owns the
  surrounding transaction (``migrations._initialize_summary_register``).
* a spread bucket is bound *before* the write transaction opens, so a malformed row cannot leave
  the rollup half-replaced on a database where the caller may already be inside a transaction.
* one click is one ``record_revision`` bump, the same rule the SQLite register's tests pin, since
  ch. 11 describes a single save.

The live half runs against the Test database only (own schema per run, dropped afterwards) and
skips with no DSN, which is how ``test_threshold_postgres_store.py`` and the step-47/52 migration
tests in this repository behave.
"""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest

from construction_pm.p6_summarize_periods import (
    SUMMARIZE_PERIOD_MODE_CALENDAR,
    SUMMARIZE_PERIOD_MODE_FINANCIAL,
    SummarizePeriods,
)
from construction_pm.summarize import rollup_periods
from construction_pm.summarize_persistence import (
    SQLiteProjectSummaryStore,
    ProjectSummaryError,
)
from construction_pm.summarize_postgres import (
    _PG_SCHEMA,
    SUMMARIZE_REGISTER,
    PostgresProjectSummaryStore,
    summarize_register_status,
)

psycopg = pytest.importorskip("psycopg")

TENANT = "T-1"
PROJECT = "P-1"
MOMENT = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)

# The shape the engine hands the register, reused so this file tests transport and not math.
WBS_ROWS = (
    {"wbs_id": "1", "parent_wbs_id": None, "level": 1},
    {"wbs_id": "1.1", "parent_wbs_id": "1", "level": 2},
)
ACTIVITY_ROWS = ({"activity_id": "A-1", "wbs_id": "1.1"},)
ROLLED_ROWS = ({"wbs_id": "1", "level": 1}, {"wbs_id": "1.1", "level": 2})
PERIOD_ROWS = (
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
ASSIGNMENT_ROWS = ({"assignment": {"assignment_id": "AS-1", "currency": "USD"}},)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Connection:
    """Records every statement and every transaction boundary the store crosses.

    ``events`` is the proof of ordering: the tests read it to see whether a bind happened before
    the ``BEGIN``, which the return values alone cannot show.
    """

    def __init__(self, *results: _Result) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self.events: list[str] = []
        self.results = list(results)

    def execute(self, sql: str, params=()):
        self.calls.append((sql, tuple(params)))
        self.events.append("statement")
        if self.results:
            return self.results.pop(0)
        return _Result()

    def commit(self) -> None:
        self.events.append("commit")

    def rollback(self) -> None:
        self.events.append("rollback")

    @contextmanager
    def transaction(self):
        """Models ``psycopg.Connection.transaction()``: commit on exit, rollback on failure."""

        self.events.append("begin")
        try:
            yield
        except BaseException:
            self.events.append("rollback")
            raise
        self.events.append("commit")

    def statements(self) -> list[str]:
        return [sql for sql, _ in self.calls]

    def joined(self) -> str:
        return "\n".join(self.statements())


class _IdleConnection(_Connection):
    """A connection the caller already holds inside a transaction."""

    class _Info:
        transaction_status = 4  # psycopg.transaction_status.INTRANS

    def __init__(self, *results: _Result) -> None:
        super().__init__(*results)
        self.info = self._Info()

    @contextmanager
    def transaction(self):  # pragma: no cover - must not be entered
        self.events.append("nested-begin")
        yield


def _spread_rows(modes):
    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,
        summarize_periods=SummarizePeriods(
            by_calendar=SUMMARIZE_PERIOD_MODE_CALENDAR in modes,
            by_financial_period=SUMMARIZE_PERIOD_MODE_FINANCIAL in modes,
            wbs_interval="month",
            resource_interval="month",
        ),
        financial_periods=(
            (
                {
                    "financial_period": {
                        "period_id": "FP-1",
                        "name": "FP-1",
                        "start_date": "2026-01-01",
                        "end_date": "2026-01-31",
                        "status": "open",
                    }
                },
            )
            if SUMMARIZE_PERIOD_MODE_FINANCIAL in modes
            else ()
        ),
        assignment_rows=ASSIGNMENT_ROWS,
    )
    # Every test below needs a real bucket set; an empty fixture would make a refusal claim vacuous.
    assert rows, report
    return rows, report["modes_selected"]


# --------------------------------------------------------------------- the DDL (step 57's body)
def test_initialize_emits_the_register_statement_by_statement() -> None:
    connection = _Connection()

    PostgresProjectSummaryStore(connection).initialize()  # type: ignore[arg-type]

    assert [s.strip() for s in connection.statements()] == [s.strip() for s in _PG_SCHEMA]
    sql = connection.joined()
    for relation in (
        "CREATE TABLE IF NOT EXISTS project_summary_rollup",
        "CREATE TABLE IF NOT EXISTS project_summarize_state",
        "CREATE TABLE IF NOT EXISTS project_summary_periods",
        "CREATE INDEX IF NOT EXISTS idx_project_summary_rollup_project",
        "CREATE INDEX IF NOT EXISTS idx_project_summary_periods_project",
    ):
        assert relation in sql, relation
    assert len(connection.statements()) == len(_PG_SCHEMA)


def test_initialize_is_idempotent_portable_and_leaves_the_transaction_to_the_step() -> None:
    connection = _Connection()

    PostgresProjectSummaryStore(connection).initialize()  # type: ignore[arg-type]

    for statement in connection.statements():
        head = " ".join(statement.split()).upper()
        assert head.startswith("CREATE "), statement
        # psycopg has no executescript and a multi-statement execute aborts the step's transaction.
        assert ";" not in statement.strip(), statement
        assert "?" not in statement, statement
        assert "PRAGMA" not in statement.upper(), statement
    # Step 57 owns the transaction, so the store must neither commit nor open one of its own.
    assert connection.events == ["statement"] * len(_PG_SCHEMA), connection.events


def test_the_store_is_refused_without_the_driver_rather_than_half_wired() -> None:
    import construction_pm.summarize_postgres as module

    if not module._driver_available():  # pragma: no cover - the driver is installed on this host
        with pytest.raises(ProjectSummaryError) as raised:
            PostgresProjectSummaryStore(object())  # type: ignore[arg-type]
        assert raised.value.code == "POSTGRES_DRIVER_UNAVAILABLE"
    else:
        assert PostgresProjectSummaryStore(_Connection()) is not None  # type: ignore[arg-type]


# ------------------------------------------------------------------------- the write half
def test_replace_rows_binds_every_bucket_before_the_transaction_opens() -> None:
    """A malformed bucket must not leave a half-replaced register inside a caller's transaction."""

    connection = _Connection(_Result([]))  # no state row yet
    rows, modes = _spread_rows([SUMMARIZE_PERIOD_MODE_CALENDAR])
    broken = list(rows)
    broken[0] = {**broken[0], "metric": "not_a_metric"}

    with pytest.raises(ProjectSummaryError) as raised:
        PostgresProjectSummaryStore(connection).replace_rows(  # type: ignore[arg-type]
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=({"wbs_id": "1", "level": 1},),
            summarized_at=MOMENT,
            period_modes=modes,
            period_rows=broken,
        )

    assert raised.value.code == "INVALID_PERIOD_METRIC", raised.value.code
    # Nothing was written, because the refusal happened before BEGIN.
    assert connection.events == [], connection.events
    assert connection.calls == []


def test_replace_rows_writes_the_rollup_and_the_spreads_as_one_revision() -> None:
    connection = _Connection(_Result([]))
    rows, modes = _spread_rows([SUMMARIZE_PERIOD_MODE_CALENDAR])

    result = PostgresProjectSummaryStore(connection).replace_rows(  # type: ignore[arg-type]
        tenant_id=TENANT,
        project_id=PROJECT,
        rows=({"wbs_id": "1", "level": 1}, {"wbs_id": "1.1", "level": 2}),
        summarized_at=MOMENT,
        period_modes=modes,
        period_rows=rows,
    )

    assert result["record_revision"] == 1
    assert result["rows_written"] == 2
    assert result["spreads_written"] == len(rows)
    assert result["period_modes_replaced"] == [SUMMARIZE_PERIOD_MODE_CALENDAR]
    sql = connection.joined()
    # One state write for the click: an INSERT of the new row, and never the save_state UPDATE.
    assert sql.count("INSERT INTO project_summarize_state") == 1
    assert "UPDATE project_summarize_state" not in sql
    assert not [
        statement
        for statement in connection.statements()
        if statement.strip().upper().startswith("UPDATE project_summarize_state SET summarize_to_wbs_level")
    ], "replace_rows must not delegate the ceiling to a second save_state write"
    # The spread delete is scoped to the run's own mode and precedes every spread insert.
    verbs = [statement.strip().upper() for statement in connection.statements()]
    deletes = [
        index
        for index, statement in enumerate(verbs)
        if statement.startswith("DELETE FROM PROJECT_SUMMARY_PERIODS")
    ]
    inserts = [
        index
        for index, statement in enumerate(verbs)
        if statement.startswith("INSERT INTO PROJECT_SUMMARY_PERIODS")
    ]
    assert len(deletes) == 1, deletes
    assert len(inserts) == len(rows)
    assert all(deletes[0] < index for index in inserts)
    deleted = connection.calls[deletes[0]]
    assert "mode=%s" in deleted[0], deleted[0]
    assert deleted[1] == (TENANT, PROJECT, SUMMARIZE_PERIOD_MODE_CALENDAR)
    assert all("%s" in statement for statement in connection.statements())
    assert not [statement for statement in connection.statements() if "?" in statement]
    # One transaction for the whole click, committed once by the helper on the way out.
    assert connection.events.count("begin") == 1 and connection.events.count("commit") == 1
    assert connection.events[0] == "begin", connection.events


def test_an_unmarked_mode_is_refused_before_any_statement_runs() -> None:
    """The shared binder is what keeps ch. 11 printed p. 10's rule true on both engines."""

    connection = _Connection()
    rows, _ = _spread_rows([SUMMARIZE_PERIOD_MODE_FINANCIAL])

    with pytest.raises(ProjectSummaryError) as raised:
        PostgresProjectSummaryStore(connection).replace_rows(  # type: ignore[arg-type]
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=({"wbs_id": "1", "level": 1},),
            summarized_at=MOMENT,
            period_modes=[SUMMARIZE_PERIOD_MODE_CALENDAR],
            period_rows=rows,
        )

    assert raised.value.code == "PERIOD_MODE_NOT_SELECTED"
    assert connection.calls == [] and connection.events == []


def test_a_caller_inside_a_transaction_is_not_nested_and_not_committed() -> None:
    connection = _IdleConnection(_Result([(1, 2)]))  # existing state row, revision 1

    result = PostgresProjectSummaryStore(connection).replace_rows(  # type: ignore[arg-type]
        tenant_id=TENANT,
        project_id=PROJECT,
        rows=({"wbs_id": "1", "level": 1},),
        summarized_at=MOMENT,
        expected_revision=1,
    )

    assert result["record_revision"] == 2
    assert "nested-begin" not in connection.events, connection.events
    assert "begin" not in connection.events, connection.events
    assert "commit" not in connection.events, connection.events
    assert "UPDATE project_summarize_state" in connection.joined()


def test_a_stale_expected_revision_refuses_before_the_register_changes() -> None:
    connection = _Connection(_Result([(3, None)]))

    with pytest.raises(ProjectSummaryError) as raised:
        PostgresProjectSummaryStore(connection).replace_rows(  # type: ignore[arg-type]
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=({"wbs_id": "1", "level": 1},),
            summarized_at=MOMENT,
            expected_revision=2,
        )

    assert raised.value.code == "SUMMARIZE_REVISION_CONFLICT"
    joined = connection.joined()
    assert "DELETE FROM project_summary_rollup" not in joined
    assert "INSERT INTO project_summary_rollup" not in joined
    # Only the state read runs inside the transaction, and the transaction is rolled back.
    assert connection.events == ["begin", "statement", "rollback"], connection.events


# ------------------------------------------------------------------------------------ reads
def test_the_reads_project_the_columns_the_store_names() -> None:
    connection = _Connection(
        _Result([(2, "2026-12-15T09:30:00+00:00", 4)]),
        _Result([("1", 1, "8", None, "8", "100", None, "100", "USD", 0, 1, "x")]),
        _Result([("calendar", "wbs", "1", "2026-01-01", "month", "a", "b", "units", "8", "USD", "c")]),
    )
    store = PostgresProjectSummaryStore(connection)  # type: ignore[arg-type]

    state = store.get_state(tenant_id=TENANT, project_id=PROJECT)
    rows = store.list_rows(tenant_id=TENANT, project_id=PROJECT)
    periods = store.list_periods(
        tenant_id=TENANT, project_id=PROJECT, mode="calendar", subject_kind="wbs"
    )

    assert state == {
        "summarize_to_wbs_level": 2,
        "last_summarized_on": "2026-12-15T09:30:00+00:00",
        "record_revision": 4,
    }
    assert rows[0]["currency_mixed"] is False and rows[0]["level"] == 1
    assert periods[0]["metric"] == "units" and periods[0]["mode"] == "calendar"
    scoped = connection.calls[2][0]
    assert "mode = %s" in scoped and "subject_kind = %s" in scoped
    assert connection.calls[2][1][:4] == (TENANT, PROJECT, "calendar", "wbs")


def test_the_view_limit_is_bound_as_a_number_and_a_bad_one_is_refused() -> None:
    connection = _Connection(_Result([]))
    store = PostgresProjectSummaryStore(connection)  # type: ignore[arg-type]

    with pytest.raises(ProjectSummaryError) as raised:
        store.list_periods(tenant_id=TENANT, project_id=PROJECT, limit=0)
    assert raised.value.code == "INVALID_PERIOD_LIMIT"

    store.list_periods(tenant_id=TENANT, project_id=PROJECT, limit=7)
    assert connection.calls[-1][0].endswith("LIMIT %s")
    assert connection.calls[-1][1][-1] == 7


def test_the_register_status_names_the_three_relations() -> None:
    class _Missing:
        def __init__(self) -> None:
            self.seen: list[str] = []

        def execute(self, sql: str, params=()):
            self.seen.append(params[0])
            # Only two of the three landed, which is what step 57 must be able to report.
            return _Result([("public.project_summary_rollup",) if len(self.seen) < 3 else None])

    probe = _Missing()

    status = summarize_register_status(probe)  # type: ignore[arg-type]

    assert status["register"] == SUMMARIZE_REGISTER
    assert status["relations"] == {
        "project_summary_rollup": True,
        "project_summarize_state": True,
        "project_summary_periods": False,
    }
    assert status["complete"] is False


# ------------------------------------------------------------- the mount decision
class _RequestConnection:
    """Stands in for the deployment's request-scoped psycopg proxy."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str, params=()) -> _Result:
        self.statements.append(sql)
        return _Result()

    def transaction(self):  # pragma: no cover - composition must not open one
        raise AssertionError("composition may not open a transaction")

    def joined(self) -> str:
        return "\n".join(self.statements)


class _SQLiteShim:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection


def test_the_deployment_gets_a_store_and_no_table_is_created_at_composition() -> None:
    """Boot stays DDL-free (PR #2362): step 57 owns the relations, not the request path."""

    from construction_pm.activity_master_repository import PostgresActivityMasterRepository
    from construction_pm.http.production_composition import _build_project_summary_store

    connection = _RequestConnection()
    activities = PostgresActivityMasterRepository(connection)

    store = _build_project_summary_store(activities=activities, wbs=None)

    assert isinstance(store, PostgresProjectSummaryStore)
    assert store.connection is connection
    assert connection.statements == [], connection.statements


def test_the_sqlite_slice_keeps_its_own_store_and_still_creates_it_locally() -> None:
    from construction_pm.http.production_composition import _build_project_summary_store

    connection = sqlite3.connect(":memory:")
    store = _build_project_summary_store(activities=_SQLiteShim(connection), wbs=None)

    assert isinstance(store, SQLiteProjectSummaryStore)
    # The preview slice has always owned its own schema; only the deployment defers to a step.
    assert [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'project_summ%'"
        ).fetchall()
    ] == ["project_summary_rollup", "project_summarize_state", "project_summary_periods"]


def test_no_backend_mounts_no_store_rather_than_a_half_one() -> None:
    from construction_pm.http.production_composition import _build_project_summary_store

    assert _build_project_summary_store(activities=None, wbs=None) is None


def test_both_stores_expose_the_surface_the_route_calls() -> None:
    """A route may not reach a method only one engine implements."""

    import inspect

    from construction_pm.summarize_persistence import ProjectSummaryStore

    required = {
        name
        for name in dir(ProjectSummaryStore)
        if not name.startswith("_") and callable(getattr(ProjectSummaryStore, name, None))
    }
    assert {"replace_rows", "list_rows", "list_periods", "replace_periods"} <= required
    postgres = PostgresProjectSummaryStore(_Connection())  # type: ignore[arg-type]
    sqlite_store = SQLiteProjectSummaryStore(sqlite3.connect(":memory:"))
    for name in required | {"get_state", "save_state"}:
        assert hasattr(postgres, name), name
        assert hasattr(sqlite_store, name), name
    for name in required:
        left = inspect.signature(getattr(postgres, name))
        right = inspect.signature(getattr(sqlite_store, name))
        assert list(left.parameters) == list(right.parameters), (name, left, right)


# --------------------------------------------------------------------- live PostgreSQL legs
def _dsn() -> str:
    value = os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") or os.getenv("P6_TEST_POSTGRES_DSN")
    if not value:
        pytest.skip("CONSTRUCTION_PM_POSTGRES_DSN is not configured")
    return value


@contextmanager
def _fresh_schema():
    from construction_pm.deployment.migrations import apply_migrations

    dsn = _dsn()
    schema = f"cubi_sum_pg_{uuid.uuid4().hex[:12]}"
    admin = psycopg.connect(dsn, autocommit=True)
    connection = psycopg.connect(
        dsn, autocommit=True, options=f"-c search_path={schema}"
    )
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        boot = apply_migrations(connection)
        assert not boot.failed, [step["signature"] for step in boot.failed]
        yield connection
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()


def test_step_fifty_four_lands_the_register_and_a_boot_replays_nothing() -> None:
    """The deployed gap this store exists to close, measured on a real server."""

    from construction_pm.deployment.migrations import apply_migrations

    with _fresh_schema() as connection:
        relations = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables"
                " WHERE table_schema = current_schema()"
                " AND table_name IN ('project_summary_rollup','project_summarize_state',"
                " 'project_summary_periods')"
            ).fetchall()
        }
        assert relations == {
            "project_summary_rollup",
            "project_summarize_state",
            "project_summary_periods",
        }, relations
        assert summarize_register_status(connection)["complete"] is True
        # Money and the schema marker stay text, so a stored value keeps its exact spelling.
        types = dict(
            connection.execute(
                "SELECT column_name, data_type FROM information_schema.columns"
                " WHERE table_schema = current_schema()"
                " AND table_name = 'project_summary_rollup'"
            ).fetchall()
        )
        assert types["planned_cost"] == "text" and types["schema_version"] == "text"

        # An idle boot must not touch a register that holds data.
        connection.execute(
            "INSERT INTO project_summarize_state (tenant_id, project_id, record_revision)"
            " VALUES (%s, %s, 7)",
            (TENANT, PROJECT),
        )
        assert apply_migrations(connection).applied == ()
        assert connection.execute(
            "SELECT record_revision FROM project_summarize_state"
            " WHERE tenant_id = %s AND project_id = %s",
            (TENANT, PROJECT),
        ).fetchone()[0] == 7


def test_the_postgres_store_round_trips_a_run_and_survives_a_second_connection() -> None:
    with _fresh_schema() as connection:
        store = PostgresProjectSummaryStore(connection)
        rows, modes = _spread_rows(
            [SUMMARIZE_PERIOD_MODE_CALENDAR, SUMMARIZE_PERIOD_MODE_FINANCIAL]
        )

        result = store.replace_rows(
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=({"wbs_id": "1", "level": 1}, {"wbs_id": "1.1", "level": 2}),
            summarized_at=MOMENT,
            summarize_to_wbs_level=2,
            period_modes=modes,
            period_rows=rows,
        )
        assert result["record_revision"] == 1
        assert result["spreads_written"] == len(rows)

        # A brand-new connection reads the same rows: this is the durability the SQLite
        # deployment's in-process database never had to prove.
        dsn = _dsn()
        schema = connection.execute("SELECT current_schema()").fetchone()[0]
        reader = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
        try:
            second = PostgresProjectSummaryStore(reader)
            assert [row["wbs_id"] for row in second.list_rows(tenant_id=TENANT, project_id=PROJECT)] == [
                "1",
                "1.1",
            ]
            assert second.get_state(tenant_id=TENANT, project_id=PROJECT)[
                "summarize_to_wbs_level"
            ] == 2
            stored = second.list_periods(tenant_id=TENANT, project_id=PROJECT)
            assert len(stored) == len(rows)
            assert {row["mode"] for row in stored} == {
                SUMMARIZE_PERIOD_MODE_CALENDAR,
                SUMMARIZE_PERIOD_MODE_FINANCIAL,
            }
            # A second click that marks only By calendar bumps the revision once, overwrites its
            # own mode, and leaves the financial spreads standing (ch. 11 printed p. 10). The
            # binder refuses a row outside the marked modes, which is pinned above, so this run
            # hands only its own rows.
            calendar_rows = [
                row for row in rows if row["mode"] == SUMMARIZE_PERIOD_MODE_CALENDAR
            ]
            assert calendar_rows and len(calendar_rows) < len(rows)
            again = second.replace_rows(
                tenant_id=TENANT,
                project_id=PROJECT,
                rows=({"wbs_id": "1", "level": 1},),
                summarized_at=MOMENT,
                expected_revision=1,
                period_modes=[SUMMARIZE_PERIOD_MODE_CALENDAR],
                period_rows=calendar_rows,
            )
            assert again["record_revision"] == 2
            assert again["spreads_written"] == len(calendar_rows)
            after = second.list_periods(tenant_id=TENANT, project_id=PROJECT)
            assert {row["mode"] for row in after} == {
                SUMMARIZE_PERIOD_MODE_CALENDAR,
                SUMMARIZE_PERIOD_MODE_FINANCIAL,
            }
            assert len([row for row in after if row["mode"] == "financial"]) == len(rows) - len(
                calendar_rows
            )
            # The rollup half was replaced by the same click: only node 1 stands now.
            assert [
                row["wbs_id"] for row in second.list_rows(tenant_id=TENANT, project_id=PROJECT)
            ] == ["1"]
        finally:
            reader.close()


def test_the_two_engines_answer_the_same_rows_for_the_same_run() -> None:
    """Parity: one engine cannot be right about page 10's rules while the other is wrong."""

    rows, modes = _spread_rows(
        [SUMMARIZE_PERIOD_MODE_CALENDAR, SUMMARIZE_PERIOD_MODE_FINANCIAL]
    )
    rollup = ({"wbs_id": "1", "level": 1}, {"wbs_id": "1.1", "level": 2})

    with _fresh_schema() as connection:
        postgres = PostgresProjectSummaryStore(connection).replace_rows(
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=rollup,
            summarized_at=MOMENT,
            period_modes=modes,
            period_rows=rows,
        )
        sqlite_store = SQLiteProjectSummaryStore(sqlite3.connect(":memory:"))
        sqlite_store.initialize()
        sqlite = sqlite_store.replace_rows(
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=rollup,
            summarized_at=MOMENT,
            period_modes=modes,
            period_rows=rows,
        )

    assert postgres["rows_written"] == sqlite["rows_written"]
    assert postgres["spreads_written"] == sqlite["spreads_written"]
    assert postgres["period_modes_replaced"] == sqlite["period_modes_replaced"]
    assert postgres["record_revision"] == sqlite["record_revision"]

    with _fresh_schema() as connection:
        PostgresProjectSummaryStore(connection).replace_rows(
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=rollup,
            summarized_at=MOMENT,
            period_modes=modes,
            period_rows=rows,
        )
        pg_periods = PostgresProjectSummaryStore(connection).list_periods(
            tenant_id=TENANT, project_id=PROJECT
        )
    sqlite_store = SQLiteProjectSummaryStore(sqlite3.connect(":memory:"))
    sqlite_store.initialize()
    sqlite_store.replace_rows(
        tenant_id=TENANT,
        project_id=PROJECT,
        rows=rollup,
        summarized_at=MOMENT,
        period_modes=modes,
        period_rows=rows,
    )
    sq_periods = sqlite_store.list_periods(tenant_id=TENANT, project_id=PROJECT)
    assert [tuple(sorted(row.items())) for row in pg_periods] == [
        tuple(sorted(row.items())) for row in sq_periods
    ]

def test_a_missing_driver_refuses_the_store_before_it_is_half_wired(monkeypatch) -> None:
    """The refusal the module-scope import used to make possible, now pinned on a host that has the driver.

    ``_driver_available`` replaced ``import psycopg`` at module scope, so the ``POSTGRES_DRIVER_UNAVAILABLE``
    branch below it was only reachable on a machine without the library -- and every leg in this file runs on
    one that has it. Forcing the answer is what makes the branch a test rather than a comment: the store
    refuses the connection it would have held, so no caller can be left holding a half-wired register.
    """

    import construction_pm.summarize_postgres as module

    monkeypatch.setattr(module, "_driver_available", lambda: False)

    with pytest.raises(ProjectSummaryError) as raised:
        PostgresProjectSummaryStore(_Connection())  # type: ignore[arg-type]

    assert raised.value.code == "POSTGRES_DRIVER_UNAVAILABLE"
