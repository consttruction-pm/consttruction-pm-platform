"""Where a job service survives its request (TOOLS-004).

The Job Services dialog is a dictionary the reference product keeps on the database side, not a
screen state: "Use the Job Services dialog box to automatically run any number of jobs on multiple
projects/EPS nodes at a specified time" (G57535-02 Ch.14, printed "Page 93 of 187"), and its rows
report dates that outlive the session that set them — "Last Run: Displays the last date and time
that the job was run", "Next Run: Displays the next scheduled date and time for the job". A job
added in one session and a run status produced by a server are therefore stored facts, and the
deployed half needs a migration step the way PCT-001's review queue did: without it a Vercel/Neon
deployment lists nothing and every Add answers that the job was never created.

One relation holds a job. Nothing in Ch.11 or Ch.14 shows a list of past runs — the dialog names
only the last one and the next one — so this module does not invent a run-history table beside the
five services it schedules. The DDL text is shared between SQLite and Postgres (TEXT, INTEGER and
BIGINT are valid in both) so the preview and the deployed table cannot drift into two dialects.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

from .job_services import (
    P6_JOB_SERVICE_CONTRACT,
    InMemoryJobServiceRegister,
    JobService,
    JobServiceError,
    JobServiceTarget,
)

JOB_SERVICE_TABLES = ("p6_job_service",)

COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "job_num",
    "job_name",
    "service_type",
    "status",
    "application_user_login",
    "run_job",
    "run_time",
    "timezone_name",
    "weekday",
    "day_of_month",
    "after_job_num",
    "log_to_file",
    "log_path",
    "log_as_html",
    "targets_json",
    "default_project_id",
    "new_data_date",
    "batch_report_id",
    "send_report_to",
    "export_to",
    "last_run_at",
    "next_run_at",
    "last_run_status",
    "last_run_detail",
    "revision",
    "created_at",
    "updated_at",
    "contract_version",
)

_DDL = """CREATE TABLE IF NOT EXISTS p6_job_service (
    tenant_id TEXT NOT NULL,
    job_num INTEGER NOT NULL,
    job_name TEXT NOT NULL,
    service_type TEXT NOT NULL,
    status TEXT NOT NULL,
    application_user_login TEXT NOT NULL DEFAULT '',
    run_job TEXT NOT NULL,
    run_time TEXT NOT NULL,
    timezone_name TEXT NOT NULL,
    weekday INTEGER,
    day_of_month INTEGER,
    after_job_num INTEGER,
    log_to_file INTEGER NOT NULL DEFAULT 0,
    log_path TEXT NOT NULL DEFAULT '',
    log_as_html INTEGER NOT NULL DEFAULT 0,
    targets_json TEXT NOT NULL DEFAULT '[]',
    default_project_id TEXT NOT NULL DEFAULT '',
    new_data_date TEXT NOT NULL DEFAULT '',
    batch_report_id TEXT NOT NULL DEFAULT '',
    send_report_to TEXT NOT NULL DEFAULT '',
    export_to TEXT NOT NULL DEFAULT '',
    last_run_at TEXT,
    next_run_at TEXT,
    last_run_status TEXT,
    last_run_detail TEXT NOT NULL DEFAULT '',
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT,
    updated_at TEXT,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, job_num)
)"""

_SELECT = "SELECT " + ", ".join(COLUMNS) + " FROM p6_job_service WHERE "


def _insert_sql(placeholder: str) -> str:
    mutable = COLUMNS[2:]
    set_clause = ", ".join(f"{column}=excluded.{column}" for column in mutable)
    return (
        f"INSERT INTO p6_job_service ({', '.join(COLUMNS)}) VALUES "
        f"({', '.join([placeholder] * len(COLUMNS))}) "
        f"ON CONFLICT(tenant_id, job_num) DO UPDATE SET {set_clause}"
    )


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.astimezone(timezone.utc).isoformat()


def _parse(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError as exc:
        raise JobServiceError("INVALID_JOB_SERVICE_ROW", str(value)) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    return int(value)


def _bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes"}


def _targets_json(targets: Iterable[JobServiceTarget]) -> str:
    return json.dumps(
        [[target.kind, target.node_id] for target in targets], ensure_ascii=False
    )


def _targets(raw: Any) -> tuple[JobServiceTarget, ...]:
    if raw in (None, ""):
        return ()
    parsed = json.loads(raw) if isinstance(raw, str) else raw
    return tuple(JobServiceTarget(str(kind), str(node)) for kind, node in parsed)


def _values(job: JobService) -> tuple[Any, ...]:
    return (
        job.tenant_id,
        job.job_num,
        job.job_name,
        job.service_type,
        job.status,
        job.application_user_login,
        job.run_job,
        job.run_time,
        job.timezone_name,
        job.weekday,
        job.day_of_month,
        job.after_job_num,
        1 if job.log_to_file else 0,
        job.log_path,
        1 if job.log_as_html else 0,
        _targets_json(job.targets),
        job.default_project_id,
        job.new_data_date,
        job.batch_report_id,
        job.send_report_to,
        job.export_to,
        _iso(job.last_run_at),
        _iso(job.next_run_at),
        job.last_run_status,
        job.last_run_detail,
        job.revision,
        _iso(job.created_at),
        _iso(job.updated_at),
        P6_JOB_SERVICE_CONTRACT,
    )


def _from_row(row: Sequence[Any]) -> JobService:
    data = dict(zip(COLUMNS, row))
    return JobService(
        tenant_id=str(data["tenant_id"]),
        job_num=int(data["job_num"]),
        job_name=str(data["job_name"]),
        service_type=str(data["service_type"]),
        status=str(data["status"]),
        application_user_login=str(data["application_user_login"] or ""),
        run_job=str(data["run_job"]),
        run_time=str(data["run_time"]),
        timezone_name=str(data["timezone_name"]),
        weekday=_int(data["weekday"]),
        day_of_month=_int(data["day_of_month"]),
        after_job_num=_int(data["after_job_num"]),
        log_to_file=_bool(data["log_to_file"]),
        log_path=str(data["log_path"] or ""),
        log_as_html=_bool(data["log_as_html"]),
        targets=_targets(data["targets_json"]),
        default_project_id=str(data["default_project_id"] or ""),
        new_data_date=str(data["new_data_date"] or ""),
        batch_report_id=str(data["batch_report_id"] or ""),
        send_report_to=str(data["send_report_to"] or ""),
        export_to=str(data["export_to"] or ""),
        last_run_at=_parse(data["last_run_at"]),
        next_run_at=_parse(data["next_run_at"]),
        last_run_status=None if data["last_run_status"] in (None, "") else str(data["last_run_status"]),
        last_run_detail=str(data["last_run_detail"] or ""),
        revision=int(data["revision"]),
        created_at=_parse(data["created_at"]),
        updated_at=_parse(data["updated_at"]),
    )


class SqliteJobServiceRegister:
    """The dictionary over one SQLite connection (preview runtime, tests, stdio connector)."""

    _KEY_SQL = "SELECT COALESCE(MAX(job_num), 0) + 1 FROM p6_job_service WHERE tenant_id=?"

    def __init__(self, connection: Any) -> None:
        self.connection = connection
        self.connection.execute(_DDL)
        if isinstance(connection, sqlite3.Connection):
            connection.commit()

    def list(self, tenant_id: str) -> list[JobService]:
        rows = self.connection.execute(
            _SELECT + "tenant_id=? ORDER BY job_num", (tenant_id,)
        ).fetchall()
        return [_from_row(row) for row in rows]

    def get(self, tenant_id: str, job_num: int) -> JobService | None:
        row = self.connection.execute(
            _SELECT + "tenant_id=? AND job_num=?", (tenant_id, int(job_num))
        ).fetchone()
        return None if row is None else _from_row(row)

    def save(self, job: JobService) -> JobService:
        job.validate()
        self.connection.execute(_insert_sql("?"), _values(job))
        if isinstance(self.connection, sqlite3.Connection):
            self.connection.commit()
        return job

    def delete(self, tenant_id: str, job_num: int) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM p6_job_service WHERE tenant_id=? AND job_num=?",
            (tenant_id, int(job_num)),
        )
        if isinstance(self.connection, sqlite3.Connection):
            self.connection.commit()
        return bool(getattr(cursor, "rowcount", 0))

    def allocate_job_num(self, tenant_id: str) -> int:
        row = self.connection.execute(self._KEY_SQL, (tenant_id,)).fetchone()
        return int((row[0] if row else 1) or 1)


class PostgresJobServiceRegister:
    """The same relation on a deployed Postgres database.

    ``__init__`` holds only the connection: on the production runtime that object is the
    request-scoped proxy, so issuing DDL while the WSGI app is still being composed raises
    ``REQUEST_CONNECTION_MISSING`` and takes every route down. Migration step 67 calls
    :meth:`initialize`.
    """

    _SCHEMA_LOCK = "cubi-job-service-schema-v1"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        # Two instances booting against an empty schema can both reach CREATE TABLE IF NOT
        # EXISTS and one receives a duplicate-object error, so the cold start is serialized.
        self.connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (self._SCHEMA_LOCK,)
        )
        self.connection.execute(_DDL)

    def list(self, tenant_id: str) -> list[JobService]:
        rows = self.connection.execute(
            _SELECT + "tenant_id=%s ORDER BY job_num", (tenant_id,)
        ).fetchall()
        return [_from_row(row) for row in rows]

    def get(self, tenant_id: str, job_num: int) -> JobService | None:
        row = self.connection.execute(
            _SELECT + "tenant_id=%s AND job_num=%s", (tenant_id, int(job_num))
        ).fetchone()
        return None if row is None else _from_row(row)

    def save(self, job: JobService) -> JobService:
        job.validate()
        self.connection.execute(_insert_sql("%s"), _values(job))
        return job

    def delete(self, tenant_id: str, job_num: int) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM p6_job_service WHERE tenant_id=%s AND job_num=%s",
            (tenant_id, int(job_num)),
        )
        return bool(getattr(cursor, "rowcount", 0))

    def allocate_job_num(self, tenant_id: str) -> int:
        row = self.connection.execute(
            "SELECT COALESCE(MAX(job_num), 0) + 1 FROM p6_job_service WHERE tenant_id=%s",
            (tenant_id,),
        ).fetchone()
        return int((row[0] if row else 1) or 1)


__all__ = [
    "COLUMNS",
    "InMemoryJobServiceRegister",
    "JOB_SERVICE_TABLES",
    "PostgresJobServiceRegister",
    "SqliteJobServiceRegister",
]
