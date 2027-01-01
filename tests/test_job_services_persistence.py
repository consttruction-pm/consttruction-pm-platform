"""The Job Services register: what a scheduled job has to survive (TOOLS-004).

``test_job_services.py`` measures the rules a row must satisfy and
``test_job_services_routes.py`` the surface the dialog calls. What is proven here is the durability
Help assumes when it prints the window as a dictionary rather than a screen state: "Use the Job
Services dialog box to automatically run any number of jobs on multiple projects/EPS nodes at a
specified time", with rows that report "the last date and time that the job was run" and "the next
scheduled date and time for the job" (G57535-02 Ch.14, printed "Page 93 of 187"). A job added in one
session, and a run status produced by a server tick in another, are the same row.

The register is exercised against the DDL the shipped classes declare — never a hand-copied schema —
and the deployed half is pinned to migration step 67, because a Vercel/Neon deployment runs no boot
DDL: without that step the window lists nothing and every Add answers that the job was never created.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_job_service_register,
)
from construction_pm.job_services import (
    P6_JOB_SERVICE_CONTRACT,
    JobService,
    JobServiceError,
    JobServiceRunResult,
    JobServiceService,
    JobServiceTarget,
)
from construction_pm.job_services_persistence import (
    COLUMNS,
    JOB_SERVICE_TABLES,
    PostgresJobServiceRegister,
    SqliteJobServiceRegister,
    _DDL,
    _SELECT,
    _from_row,
    _values,
)

TODAY = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
MONTHLY_TIME = "23:30"


@pytest.fixture()
def conn() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture()
def register(conn: sqlite3.Connection) -> SqliteJobServiceRegister:
    return SqliteJobServiceRegister(conn)


def stored(**changes) -> JobService:
    """A row that has already passed the service, written straight to the register."""
    fields = {
        "tenant_id": "T1",
        "job_num": 1,
        "job_name": "Weekly schedule",
        "service_type": "schedule",
        "status": "enabled",
        "application_user_login": "batchuser",
        "run_job": "every_week",
        "run_time": "02:00",
        "timezone_name": "UTC",
        "weekday": 0,
        "created_at": TODAY,
        "updated_at": TODAY,
    }
    fields.update(changes)
    return JobService(**fields)


def over(register, **changes) -> JobService:
    register.save(stored(**changes))
    return register.get(changes.get("tenant_id", "T1"), changes.get("job_num", 1))


# -- the one column order --------------------------------------------------


def test_the_column_order_is_one_order_for_every_reader_and_writer() -> None:
    ddl = " ".join(_DDL.split())
    for column in COLUMNS:
        assert f"{column} " in ddl, column
    # The select list is built from the same tuple, so a new field cannot be written and not read.
    assert _SELECT == "SELECT " + ", ".join(COLUMNS) + " FROM p6_job_service WHERE "
    assert len(set(COLUMNS)) == len(COLUMNS)
    assert COLUMNS[0] == "tenant_id" and COLUMNS[1] == "job_num"


def test_the_relation_is_keyed_by_the_tenant_and_the_number_the_dialog_prints() -> None:
    assert "PRIMARY KEY (tenant_id, job_num)" in _DDL
    assert JOB_SERVICE_TABLES == ("p6_job_service",)


def test_a_written_row_comes_back_as_the_same_object(register: SqliteJobServiceRegister) -> None:
    job = stored(
        targets=(JobServiceTarget("project", "p-a"), JobServiceTarget("eps", "eps-1")),
        default_project_id="p-a",
        log_to_file=True,
        log_path="C:/logs/nightly.log",
        log_as_html=True,
        last_run_at=TODAY - __import__("datetime").timedelta(days=1),
        last_run_status="OK",
        last_run_detail="scheduled 3 projects",
        next_run_at=TODAY + __import__("datetime").timedelta(days=2),
        revision=4,
    )
    register.save(job)
    assert register.get("T1", 1) == job, "every column round-trips, including the dates"


def test_the_targets_list_survives_as_the_pair_the_tab_stored(
    register: SqliteJobServiceRegister,
) -> None:
    job = stored(targets=(JobServiceTarget("project", "p-ع"), JobServiceTarget("eps", "eps-1")))
    register.save(job)
    row = conn_row(register.connection)
    assert json.loads(row["targets_json"]) == [["project", "p-ع"], ["eps", "eps-1"]]
    assert register.get("T1", 1).targets == job.targets, "non-ASCII node ids are not escaped away"


def test_the_dates_are_stored_utc_and_come_back_aware(register: SqliteJobServiceRegister) -> None:
    eastern = datetime(2026, 12, 19, 12, 30, tzinfo=timezone.utc)
    register.save(stored(next_run_at=eastern, created_at=eastern))
    raw = register.connection.execute(
        "SELECT next_run_at, created_at FROM p6_job_service WHERE tenant_id='T1'"
    ).fetchone()
    assert raw[0].endswith("+00:00"), raw
    assert register.get("T1", 1).next_run_at.utcoffset() is not None


def test_an_empty_cell_is_not_turned_into_a_date(
    register: SqliteJobServiceRegister,
) -> None:
    register.save(stored(last_run_at=None, next_run_at=None))
    job = register.get("T1", 1)
    assert job.last_run_at is None
    assert job.next_run_at is None
    assert job.last_run_status is None, "no run means no status, not an empty string"


def test_a_row_whose_date_cannot_be_read_is_refused_by_name(
    register: SqliteJobServiceRegister,
) -> None:
    # A hand-edited relation must not answer a comparison that silently never fires: the tick sorts on
    # these dates to decide what is due.
    broken = list(_values(stored(tenant_id="T1", job_num=77, job_name="Broken")))
    broken[COLUMNS.index("last_run_at")] = "not a date"
    register.connection.execute(
        "INSERT INTO p6_job_service ("
        + ", ".join(COLUMNS)
        + ") VALUES ("
        + ", ".join(["?"] * len(COLUMNS))
        + ")",
        tuple(broken),
    )
    with pytest.raises(JobServiceError) as excinfo:
        register.get("T1", 77)
    assert excinfo.value.code == "INVALID_JOB_SERVICE_ROW"
    assert "not a date" in excinfo.value.detail


def test_the_row_decoder_and_the_row_encoder_agree_on_every_field() -> None:
    job = stored(
        service_type="apply_actuals",
        run_job="every_month",
        weekday=None,
        day_of_month=15,
        new_data_date="2026-12-18",
        status="disabled",
    )
    assert _from_row(_values(job)) == job, "the writer and the reader share no drift"


# -- allocation, upsert, delete -------------------------------------------


def test_the_number_the_register_hands_out_is_the_next_one_for_that_tenant_only(
    register: SqliteJobServiceRegister,
) -> None:
    assert register.allocate_job_num("T1") == 1
    register.save(stored(job_num=1))
    register.save(stored(tenant_id="T2", job_num=9))
    assert register.allocate_job_num("T1") == 2
    assert register.allocate_job_num("T2") == 10


def test_deleting_a_row_frees_it_from_the_list_but_not_from_the_counter(
    register: SqliteJobServiceRegister,
) -> None:
    register.save(stored(job_num=3))
    register.save(stored(job_num=4))
    assert register.delete("T1", 3) is True
    assert register.delete("T1", 3) is False, "the second Delete has nothing to remove"
    assert [job.job_num for job in register.list("T1")] == [4]
    assert register.allocate_job_num("T1") == 5, "a retired number is not handed out again"


def test_saving_the_same_row_twice_updates_it_in_place(
    register: SqliteJobServiceRegister,
) -> None:
    register.save(stored(job_name="Before"))
    register.save(stored(job_name="After", revision=2))
    assert [job.job_num for job in register.list("T1")] == [1], "one row, not two"
    assert register.get("T1", 1).job_name == "After"
    assert register.get("T1", 1).revision == 2


def test_a_replacement_does_not_resurrect_a_cleared_cell(
    register: SqliteJobServiceRegister,
) -> None:
    # The upsert sets every mutable column, so an option the operator cleared has to read back empty
    # rather than keeping the value from the run before.
    register.save(stored(batch_report_id="", default_project_id=""))
    register.save(
        stored(service_type="batch_reports", batch_report_id="batch-7", revision=2)
    )
    register.save(stored(service_type="batch_reports", batch_report_id="", revision=3))
    assert register.get("T1", 1).batch_report_id == ""


def test_the_list_is_ordered_by_the_number_the_dialog_sorts_on(
    register: SqliteJobServiceRegister,
) -> None:
    for number in (5, 2, 11):
        register.save(stored(job_num=number))
    register.save(stored(tenant_id="T2", job_num=1))
    assert [job.job_num for job in register.list("T1")] == [2, 5, 11]


def test_the_register_refuses_a_row_the_model_refuses(
    register: SqliteJobServiceRegister,
) -> None:
    with pytest.raises(JobServiceError):
        register.save(stored(service_type="teleport"))
    assert register.list("T1") == []


def test_the_table_survives_reopening_the_same_database(tmp_path) -> None:
    path = tmp_path / "job-services.db"
    connection = sqlite3.connect(path)
    try:
        SqliteJobServiceRegister(connection).save(stored(job_name="Durable"))
    finally:
        connection.close()
    again = SqliteJobServiceRegister(sqlite3.connect(path))
    assert [job.job_name for job in again.list("T1")] == ["Durable"]


def test_a_second_register_on_the_same_connection_does_not_rebuild_the_table(
    conn: sqlite3.Connection,
) -> None:
    first = SqliteJobServiceRegister(conn)
    first.save(stored(job_name="Kept"))
    second = SqliteJobServiceRegister(conn)
    assert [job.job_name for job in second.list("T1")] == ["Kept"], "CREATE IF NOT EXISTS keeps rows"


# -- the service over the stored register ---------------------------------


def test_a_service_running_on_the_sqlite_register_round_trips_every_write(
    register: SqliteJobServiceRegister,
) -> None:
    svc = JobServiceService(
        register,
        clock=lambda: TODAY,
        dispatcher=lambda job, projects, run_as: JobServiceRunResult("ok", f"ran {len(projects)}"),
    )
    row = svc.add("T1", job_name="Weekly", service_type="schedule", run_job="every_week",
                  weekday=0, run_time="02:00", timezone_name="UTC")
    assigned = svc.assign(
        "T1", row.job_num, add=[{"kind": "project", "node_id": "p-a"}], remove=[], revision=1
    )
    svc.edit("T1", row.job_num, {"default_project_id": "p-a"}, assigned.revision)
    svc.run_now("T1", row.job_num)
    fresh = JobServiceService(SqliteJobServiceRegister(register.connection), clock=lambda: TODAY)
    job = fresh.job("T1", row.job_num)
    assert job.last_run_status == "OK"
    assert job.last_run_detail == "ran 1"
    assert job.default_project_id == "p-a"
    assert job.next_run_at is not None and job.next_run_at > TODAY
    assert [t.node_id for t in job.targets] == ["p-a"]


# -- the deployed half ----------------------------------------------------


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self._rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class _RecordingConnection:
    """Enough of a psycopg connection to see the statements a register issues, in order."""

    def __init__(self, rows: dict[str, list] | None = None) -> None:
        self.statements: list[str] = []
        self.params: list = []
        self.events: list[str] = []
        self.rows = rows or {}

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        self.params.append(params)
        for needle, rows in self.rows.items():
            if needle in sql:
                return _Result(rows)
        return _Result([])

    def commit(self) -> None:
        self.events.append("commit")

    def rollback(self) -> None:
        self.events.append("rollback")

    def text(self) -> str:
        return " ; ".join(self.statements)


def test_the_deployed_class_creates_nothing_until_the_migration_asks() -> None:
    # On the production runtime the connection object is the request-scoped proxy; DDL during
    # composition raises REQUEST_CONNECTION_MISSING and takes every route down.
    connection = _RecordingConnection()
    PostgresJobServiceRegister(connection)
    assert connection.statements == []


def test_the_deployed_initialize_serializes_the_cold_start_and_builds_the_relation() -> None:
    connection = _RecordingConnection()
    PostgresJobServiceRegister(connection).initialize()
    joined = " ".join(connection.text().split())
    assert "pg_advisory_xact_lock(hashtextextended" in joined
    assert "CREATE TABLE IF NOT EXISTS p6_job_service" in joined
    assert connection.statements[-1] == _DDL, "the deployed register issues the shared DDL verbatim"


def test_the_deployed_reads_and_writes_use_one_bind_style() -> None:
    connection = _RecordingConnection()
    register = PostgresJobServiceRegister(connection)
    register.save(stored())
    register.list("T1")
    register.get("T1", 1)
    register.delete("T1", 1)
    register.allocate_job_num("T1")
    for statement in connection.statements:
        assert "?" not in statement, statement
        assert "%s" in statement or "p6_job_service" not in statement, statement
    assert "ON CONFLICT(tenant_id, job_num) DO UPDATE" in connection.statements[0]
    assert "ORDER BY job_num" in connection.text()


def test_the_deployed_register_never_commits_the_request_connection() -> None:
    # The migration owns the transaction; a register that commits inside it would end the step early
    # and leave the hardening outside the lock.
    connection = _RecordingConnection()
    register = PostgresJobServiceRegister(connection)
    register.save(stored())
    register.delete("T1", 1)
    register.list("T1")
    assert connection.events == []


def test_the_deployed_register_hands_back_the_row_it_was_asked_for() -> None:
    row = list(_values(stored(job_name="Deployed", revision=3)))
    connection = _RecordingConnection(rows={"FROM p6_job_service WHERE": [tuple(row)]})
    job = PostgresJobServiceRegister(connection).get("T1", 1)
    assert job.job_name == "Deployed"
    assert job.revision == 3
    assert job.last_run_status is None


def test_a_missing_number_reads_as_no_row_rather_than_as_an_empty_one() -> None:
    connection = _RecordingConnection()
    assert PostgresJobServiceRegister(connection).get("T1", 5) is None
    assert PostgresJobServiceRegister(connection).list("T1") == []


def test_the_boolean_cells_are_written_as_integers_for_both_dialects() -> None:
    # psycopg renders True as ``t`` into an INTEGER column, which Postgres rejects; SQLite would
    # accept it and hide the difference until the deployed boot.
    values = _values(stored(log_to_file=True, log_as_html=False))
    payload = dict(zip(COLUMNS, values))
    assert payload["log_to_file"] == 1
    assert payload["log_as_html"] == 0
    assert payload["contract_version"] == P6_JOB_SERVICE_CONTRACT


# -- migration step 67 ----------------------------------------------------


def test_step_67_creates_the_register_and_harden_it_without_touching_rows() -> None:
    connection = _RecordingConnection(rows={"pg_roles": [("anon",), ("authenticated",)]})
    _initialize_job_service_register(connection)
    sql = " ".join(connection.text().split())
    for table in JOB_SERVICE_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql, table
        assert f"ON {table}" in sql or f"'{table}'" in sql, "the hardening names this table"
    assert "pg_advisory_xact_lock" in sql
    assert "REVOKE ALL PRIVILEGES ON TABLE p6_job_service FROM anon" in sql
    assert "REVOKE ALL PRIVILEGES ON TABLE p6_job_service FROM authenticated" in sql
    for statement in connection.statements:
        head = " ".join(statement.split()).upper()
        assert head.startswith("CREATE ") or head.startswith("SELECT ") or head.startswith("DO ") \
            or head.startswith("REVOKE ") or head.startswith("ALTER TABLE ") or "COMMENT ON" in head, (
            statement
        )
    assert "DELETE FROM" not in sql.upper()
    assert "UPDATE p6_job_service" not in sql


def test_step_67_leaves_the_transaction_to_the_migration() -> None:
    connection = _RecordingConnection(rows={"pg_roles": [("anon",), ("authenticated",)]})
    _initialize_job_service_register(connection)
    assert "commit" not in connection.events and "begin" not in connection.events


def test_step_67_is_portable_to_psycopg() -> None:
    connection = _RecordingConnection(rows={"pg_roles": [("anon",), ("authenticated",)]})
    _initialize_job_service_register(connection)
    joined = " ".join(connection.text().split()).upper()
    assert "EXECUTESCRIPT" not in joined and "PRAGMA" not in joined
    for statement in connection.statements:
        assert "?" not in statement, statement


def test_step_67_holds_the_tail_slot_and_the_list_stays_contiguous() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == "job-service-register"]
    assert len(matches) == 1, "one step owns this relation"
    step = matches[0]
    assert step.version == 67
    assert step.revision == 1
    assert step.run is _initialize_job_service_register
    assert PRODUCTION_STEPS[-1].name == "resource-assignment-progress-columns"
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    names = [entry.name for entry in PRODUCTION_STEPS]
    assert len(names) == len(set(names)), "a renamed step would silently re-run or never run"


def test_the_deployed_class_and_the_preview_class_share_one_relation_text(
    register: SqliteJobServiceRegister,
) -> None:
    # Two dialects drift; one DDL text cannot. The Postgres register issues the same table the SQLite
    # register creates in ``__init__``.
    declared = register.connection.execute(
        "SELECT sql FROM sqlite_master WHERE name='p6_job_service'"
    ).fetchone()[0]
    assert "tenant_id TEXT NOT NULL" in " ".join(declared.split())
    assert "PRIMARY KEY (tenant_id, job_num)" in " ".join(declared.split())
    assert "contract_version TEXT NOT NULL" in " ".join(declared.split())
    # SQLite rewrites the stored text only by dropping the guard clause, so anything else about the
    # table the deployed register recreates in step 67 is the same table the preview builds.
    assert " ".join(declared.split()) == " ".join(
        _DDL.replace("IF NOT EXISTS ", "").split()
    ), "one DDL text for both registers"


# -- the live deployed database -------------------------------------------


@pytest.fixture()
def postgres_dsn() -> str:
    dsn = os.getenv("P6_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("P6_TEST_POSTGRES_DSN is not configured")
    return dsn


@pytest.fixture()
def pg_connection(postgres_dsn):
    psycopg = pytest.importorskip("psycopg")
    connection = psycopg.connect(postgres_dsn)
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


def test_a_live_postgres_database_holds_the_row_the_service_wrote(pg_connection) -> None:
    suffix = uuid.uuid4().hex[:10]
    tenant = f"job-t{suffix}"
    register = PostgresJobServiceRegister(pg_connection)
    register.initialize()
    svc = JobServiceService(
        register,
        clock=lambda: TODAY,
        dispatcher=lambda job, projects, run_as: JobServiceRunResult("ok", f"ran {len(projects)}"),
    )
    row = svc.add(
        tenant, job_name="Live weekly", service_type="schedule", run_job="every_week",
        weekday=0, run_time="02:00", timezone_name="UTC",
    )
    assigned = svc.assign(
        tenant, row.job_num, add=[{"kind": "project", "node_id": "p-live"}], remove=[], revision=1
    )
    svc.run_now(tenant, row.job_num)
    # Read through a second register instance: the row is the database's, not the object's.
    fresh = PostgresJobServiceRegister(pg_connection)
    job = fresh.get(tenant, assigned.job_num)
    assert job.job_name == "Live weekly"
    assert job.last_run_status == "OK"
    assert job.last_run_detail == "ran 1"
    assert [t.node_id for t in job.targets] == ["p-live"]
    assert job.next_run_at > TODAY
    assert [item.job_num for item in fresh.list(tenant)] == [row.job_num]


def conn_row(connection: sqlite3.Connection) -> dict:
    cursor = connection.execute("SELECT * FROM p6_job_service")
    names = [column[0] for column in cursor.description]
    return dict(zip(names, cursor.fetchone()))
