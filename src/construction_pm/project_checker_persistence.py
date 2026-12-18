"""Persistence for the Project Checker register (TOOLS-001).

A Project Checker run changes nothing -- Help index 452 says the tool exists "to assess the
health of the data that constitutes projects" -- but the answer it gives is only useful if it
stays answerable. Once a finding has been cleaned up the same checks report nothing, so
"what did the checker say about this project on 2026-12-10" needs its own document, kept the
way SCH-005 keeps a leveling log and PRO-002 keeps an Apply Actuals receipt: one immutable row
per run, a content digest over the findings, and no update or delete anywhere in this module.

``project_checker_runs``
    one run: the options it was asked with, the counts its document reported, the digest of the
    findings, and the full document as canonical JSON so the overview grid, every per-check SQL
    statement and every finding can be read back without re-running anything.
``project_checker_run_projects``
    one row per project the run covered. A run may cover several projects (Help index 453:
    "Select at least one project from the list of available projects"), so the projects are a
    child table rather than a column, and "which runs touched P1" is an indexed join.

The register has two stores, one per engine the deployment can run on. ``SQLiteProjectCheckerRunStore``
owns the table in preview and the MCP connector, where the same connection also holds the project;
``PostgresProjectCheckerRunStore`` serves the deployed runtime, where the relation arrives from
migration step 63 instead of a constructor that would run DDL on a request-scoped proxy. Neither one
is a summary of the other: the columns, the digest verification and the returned summaries are shared
so a report written by either store reads back identically through the other.

Help index 453's gate divergence -- SQLite as the backend where any user may run the checker,
Oracle/MS SQL/Cloud Connect as the Admin-Superuser case -- is about the *dialog's* permission model and
is recorded in the unit audit; it is not a reason for the register to exist on one engine only.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Mapping, Protocol, Sequence

from .project_checker import CONTRACT_VERSION, digest_of

DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 200


class ProjectCheckerPersistenceError(ValueError):
    """Raised when a report is unverifiable, duplicated, or missing its identity."""

    def __init__(self, code: str, detail: Mapping[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = dict(detail or {})


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))


class ProjectCheckerRunStore(Protocol):
    """What :mod:`construction_pm.project_checker_api` needs; one implementation per engine."""

    def insert(self, document: Mapping[str, Any], *, actor_user_id: str = "") -> dict[str, Any]: ...

    def get(self, tenant_id: str, run_id: str) -> dict[str, Any] | None: ...

    def list(
        self,
        tenant_id: str,
        *,
        project_id: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[dict[str, Any], ...]: ...


_CREATE_RUNS = """
CREATE TABLE IF NOT EXISTS project_checker_runs (
  tenant_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  actor_user_id TEXT NOT NULL,
  requested_at TEXT NOT NULL,
  contract_version TEXT NOT NULL,
  groups TEXT NOT NULL,
  group_by_options INTEGER NOT NULL,
  priority_only INTEGER NOT NULL,
  errors_only INTEGER NOT NULL,
  overwrite_existing INTEGER NOT NULL,
  report_file_name TEXT NOT NULL,
  checks_selected INTEGER NOT NULL,
  checks_run INTEGER NOT NULL,
  checks_not_run INTEGER NOT NULL,
  checks_skipped INTEGER NOT NULL,
  violations INTEGER NOT NULL,
  activities_scanned INTEGER NOT NULL,
  digest TEXT NOT NULL,
  payload TEXT NOT NULL,
  PRIMARY KEY (tenant_id, run_id)
)
"""

_CREATE_PROJECTS = """
CREATE TABLE IF NOT EXISTS project_checker_run_projects (
  tenant_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  PRIMARY KEY (tenant_id, run_id, project_id)
)
"""

_CREATE_INDEX = """
CREATE INDEX IF NOT EXISTS idx_project_checker_runs_recent
  ON project_checker_runs(tenant_id, requested_at, run_id)
"""

_CREATE_PROJECT_INDEX = """
CREATE INDEX IF NOT EXISTS idx_project_checker_run_projects_project
  ON project_checker_run_projects(tenant_id, project_id, run_id)
"""

#: Columns a summary row is built from. The payload is deliberately absent: a list of runs is a
#: register index, and one stored report can carry every finding for every check.
_SUMMARY_COLUMNS = (
    "run_id",
    "actor_user_id",
    "requested_at",
    "contract_version",
    "groups",
    "group_by_options",
    "priority_only",
    "errors_only",
    "overwrite_existing",
    "report_file_name",
    "checks_selected",
    "checks_run",
    "checks_not_run",
    "checks_skipped",
    "violations",
    "activities_scanned",
    "digest",
)


def _rows(cursor: Any) -> list[dict[str, Any]]:
    """Map a cursor's own column names onto dicts, without a shared ``row_factory``."""

    names = [column[0] for column in cursor.description or ()]
    return [dict(zip(names, tuple(record))) for record in cursor.fetchall()]


def _summary(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "run_id": str(row["run_id"]),
        "actor_user_id": str(row["actor_user_id"]),
        "requested_at": str(row["requested_at"]),
        "contract": str(row["contract_version"]),
        "groups": tuple(str(row["groups"]).split(",")),
        "options": {
            "group_by_options": bool(row["group_by_options"]),
            "priority_only": bool(row["priority_only"]),
            "errors_only": bool(row["errors_only"]),
            "overwrite_existing": bool(row["overwrite_existing"]),
        },
        "report_file_name": str(row["report_file_name"]),
        "projects": (),
        "totals": {
            "checks_selected": int(row["checks_selected"]),
            "checks_run": int(row["checks_run"]),
            "checks_not_run": int(row["checks_not_run"]),
            "checks_skipped": int(row["checks_skipped"]),
            "violations": int(row["violations"]),
            "activities_scanned": int(row["activities_scanned"]),
        },
        "digest": str(row["digest"]),
    }


#: The columns a report occupies, in bind order. Both registers build their INSERT from this tuple so
#: the two statements cannot drift a column, which is what lets a run written by either engine be
#: read back by the other.
_RUN_COLUMNS = (
    "tenant_id",
    "run_id",
    "actor_user_id",
    "requested_at",
    "contract_version",
    "groups",
    "group_by_options",
    "priority_only",
    "errors_only",
    "overwrite_existing",
    "report_file_name",
    "checks_selected",
    "checks_run",
    "checks_not_run",
    "checks_skipped",
    "violations",
    "activities_scanned",
    "digest",
    "payload",
)


def _run_identity(document: Mapping[str, Any]) -> tuple[str, str, str]:
    """The tenant, run id and re-verified digest one insert is keyed by.

    A stored report is a citation the assistant repeats, so a document that does not add up to its own
    digest is refused by both registers rather than written and read back later as fact.
    """

    tenant_id = str(document.get("tenant_id") or "")
    run_id = str(document.get("run_id") or "")
    if not tenant_id:
        raise ProjectCheckerPersistenceError("PROJECT_CHECKER_TENANT_REQUIRED")
    if not run_id.strip():
        raise ProjectCheckerPersistenceError("PROJECT_CHECKER_RUN_ID_REQUIRED")
    if str(document.get("contract") or "") != CONTRACT_VERSION:
        raise ProjectCheckerPersistenceError(
            "PROJECT_CHECKER_CONTRACT_MISMATCH", {"contract": document.get("contract")}
        )
    expected = str(document.get("digest") or "")
    if not expected:
        raise ProjectCheckerPersistenceError("PROJECT_CHECKER_DIGEST_REQUIRED")
    if digest_of(document) != expected:
        raise ProjectCheckerPersistenceError(
            "PROJECT_CHECKER_DIGEST_MISMATCH", {"run_id": run_id}
        )
    return tenant_id, run_id, expected


def _run_row(document: Mapping[str, Any], actor_user_id: str, expected: str) -> tuple[Any, ...]:
    """The bind values for :data:`_RUN_COLUMNS`, in that order."""

    options = document["options"]
    totals = document["totals"]
    return (
        str(document["tenant_id"]),
        str(document["run_id"]),
        actor_user_id,
        str(document["generated_at"]),
        CONTRACT_VERSION,
        ",".join(options["groups"]),
        int(bool(options["group_by_options"])),
        int(bool(options["priority_only"])),
        int(bool(options["errors_only"])),
        int(bool(document["overwrite_existing"])),
        str(document["report_file_name"]),
        int(totals["checks_selected"]),
        int(totals["checks_run"]),
        int(totals["checks_not_run"]),
        int(totals["checks_skipped"]),
        int(totals["violations"]),
        int(totals["activities_scanned"]),
        expected,
        canonical_json(document),
    )


def _insert_sql(placeholder: str) -> str:
    return (
        "INSERT INTO project_checker_runs ("
        + ", ".join(_RUN_COLUMNS)
        + ") VALUES ("
        + ", ".join([placeholder] * len(_RUN_COLUMNS))
        + ")"
    )


class SQLiteProjectCheckerRunStore:
    """The register on the deployment's own SQLite connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        # Neither ``row_factory`` nor ``foreign_keys`` is touched: this is the deployment's
        # shared connection, and a register that reads its own rows by column name cannot
        # change what another family's repository sees when it reads the same one.
        self.connection.execute("PRAGMA busy_timeout = 5000")

    def initialize(self) -> None:
        self.connection.execute(_CREATE_RUNS)
        self.connection.execute(_CREATE_PROJECTS)
        self.connection.execute(_CREATE_INDEX)
        self.connection.execute(_CREATE_PROJECT_INDEX)
        self.connection.commit()

    def insert(self, document: Mapping[str, Any], *, actor_user_id: str = "") -> dict[str, Any]:
        """Store one report and return the summary the register lists for it.

        Re-inserting the identical document under the same run id is a no-op (a retried request
        must not double the register); re-using a run id for different findings is refused,
        because the two reports would be indistinguishable from the list.
        """

        tenant_id, run_id, expected = _run_identity(document)
        projects = [str(project) for project in document["projects"]]
        existing = _rows(
            self.connection.execute(
                "SELECT digest FROM project_checker_runs WHERE tenant_id=? AND run_id=?",
                (tenant_id, run_id),
            )
        )
        if existing:
            if str(existing[0]["digest"]) == expected:
                return self.summary(tenant_id, run_id) or _summary_row(run_id, document)
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_ID_CONFLICT", {"run_id": run_id}
            )
        try:
            self.connection.execute(
                _insert_sql("?"), _run_row(document, actor_user_id, expected)
            )
            for project_id in projects:
                self.connection.execute(
                    "INSERT INTO project_checker_run_projects (tenant_id, run_id, project_id)"
                    " VALUES (?, ?, ?)",
                    (tenant_id, run_id, project_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_ID_CONFLICT", {"detail": str(exc)}
            ) from exc
        self.connection.commit()
        stored = self.summary(tenant_id, run_id)
        if stored is None:  # pragma: no cover - insert committed, so the row is there
            raise ProjectCheckerPersistenceError("PROJECT_CHECKER_RUN_UNREADABLE", {"run_id": run_id})
        return stored

    def summary(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        columns = ", ".join(_SUMMARY_COLUMNS)
        found = _rows(
            self.connection.execute(
                "SELECT " + columns + " FROM project_checker_runs WHERE tenant_id=? AND run_id=?",
                (tenant_id, run_id),
            )
        )
        if not found:
            return None
        summary = _summary(found[0])
        summary["projects"] = tuple(self._projects_for(tenant_id, run_id))
        return summary

    def _projects_for(self, tenant_id: str, run_id: str) -> Sequence[str]:
        rows = _rows(
            self.connection.execute(
                "SELECT project_id FROM project_checker_run_projects"
                " WHERE tenant_id=? AND run_id=? ORDER BY project_id",
                (tenant_id, run_id),
            )
        )
        return [str(row["project_id"]) for row in rows]

    def get(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        """The stored document, verified against the digest stored beside it.

        A payload whose findings no longer add up to its digest is reported rather than served:
        a register that silently returns a tampered or truncated report is worse than no register.
        """

        if not str(run_id or "").strip():
            raise ProjectCheckerPersistenceError("PROJECT_CHECKER_RUN_ID_REQUIRED")
        found = _rows(
            self.connection.execute(
                "SELECT payload, digest FROM project_checker_runs WHERE tenant_id=? AND run_id=?",
                (tenant_id, str(run_id)),
            )
        )
        if not found:
            return None
        row = found[0]
        try:
            document = json.loads(str(row["payload"]))
        except json.JSONDecodeError as exc:
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_UNREADABLE", {"run_id": str(run_id)}
            ) from exc
        if not isinstance(document, dict):
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_UNREADABLE", {"run_id": str(run_id)}
            )
        if digest_of(document) != str(row["digest"]):
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_DIGEST_MISMATCH", {"run_id": str(run_id)}
            )
        return document

    def list(
        self,
        tenant_id: str,
        *,
        project_id: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[dict[str, Any], ...]:
        if limit < 1 or limit > MAX_LIST_LIMIT:
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_LIMIT_OUT_OF_RANGE", {"limit": limit, "max": MAX_LIST_LIMIT}
            )
        columns = ", ".join(_SUMMARY_COLUMNS)
        if project_id is None:
            rows = _rows(
                self.connection.execute(
                    "SELECT " + columns + " FROM project_checker_runs WHERE tenant_id=?"
                    " ORDER BY requested_at DESC, run_id DESC LIMIT ?",
                    (tenant_id, limit),
                )
            )
        else:
            rows = _rows(
                self.connection.execute(
                    "SELECT " + columns + " FROM project_checker_runs WHERE tenant_id=?"
                    " AND run_id IN (SELECT run_id FROM project_checker_run_projects"
                    " WHERE tenant_id=? AND project_id=?)"
                    " ORDER BY requested_at DESC, run_id DESC LIMIT ?",
                    (tenant_id, tenant_id, project_id, limit),
                )
            )
        out: list[dict[str, Any]] = []
        for row in rows:
            summary = _summary(row)
            summary["projects"] = tuple(self._projects_for(tenant_id, str(row["run_id"])))
            out.append(summary)
        return tuple(out)

    def find(self, tenant_id: str, digest: str) -> dict[str, Any] | None:
        """The most recent run whose findings have exactly this digest.

        Help index 454 lets a reader open the report file for a finished run; the web register
        uses this to answer "has this state already been checked?" with the stored run instead of
        running the checks a second time.
        """

        found = _rows(
            self.connection.execute(
                "SELECT " + ", ".join(_SUMMARY_COLUMNS) + " FROM project_checker_runs"
                " WHERE tenant_id=? AND digest=? ORDER BY requested_at DESC, run_id DESC LIMIT 1",
                (tenant_id, digest),
            )
        )
        return None if not found else self.summary(tenant_id, str(found[0]["run_id"]))


class PostgresProjectCheckerRunStore:
    """The register on the deployed PostgreSQL connection.

    ``initialize()`` is available to migration step 63 and to the offline tests and is deliberately
    not called from ``__init__``: a store that built its own table while the WSGI app was being
    assembled is the CB-15 failure shape -- the whole deployment fails to boot because one register
    ran DDL against a connection that is only resolved per request. It issues no ``commit`` either.
    ``build_compliance_tools`` refuses a checker whose connection differs from the execution
    transaction's precisely so a cited report and its register row land together, so the write
    belongs to that transaction and not to this store.
    """

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        # The four statements are portable SQL, not a Postgres dialect of them: one schema definition
        # is what makes a row written here readable by ``SQLiteProjectCheckerRunStore`` and back.
        for statement in (
            _CREATE_RUNS,
            _CREATE_PROJECTS,
            _CREATE_INDEX,
            _CREATE_PROJECT_INDEX,
        ):
            self.connection.execute(statement)

    def insert(self, document: Mapping[str, Any], *, actor_user_id: str = "") -> dict[str, Any]:
        tenant_id, run_id, expected = _run_identity(document)
        projects = [str(project) for project in document["projects"]]
        existing = _rows(
            self.connection.execute(
                "SELECT digest FROM project_checker_runs WHERE tenant_id = %s AND run_id = %s",
                (tenant_id, run_id),
            )
        )
        if existing:
            if str(existing[0]["digest"]) == expected:
                return self.summary(tenant_id, run_id) or _summary_row(run_id, document)
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_ID_CONFLICT", {"run_id": run_id}
            )
        try:
            self.connection.execute(
                _insert_sql("%s"), _run_row(document, actor_user_id, expected)
            )
            for project_id in projects:
                self.connection.execute(
                    "INSERT INTO project_checker_run_projects (tenant_id, run_id, project_id)"
                    " VALUES (%s, %s, %s)",
                    (tenant_id, run_id, project_id),
                )
        except Exception as exc:  # noqa: BLE001 - only the unique violation is a conflict
            # A concurrent retry of the same run reaches here instead of the digest read above.
            if str(getattr(exc, "sqlstate", "")) != "23505":
                raise
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_ID_CONFLICT", {"detail": str(exc)}
            ) from exc
        stored = self.summary(tenant_id, run_id)
        if stored is None:  # pragma: no cover - the row is written inside this transaction
            raise ProjectCheckerPersistenceError("PROJECT_CHECKER_RUN_UNREADABLE", {"run_id": run_id})
        return stored

    def summary(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        found = _rows(
            self.connection.execute(
                "SELECT " + ", ".join(_SUMMARY_COLUMNS) + " FROM project_checker_runs"
                " WHERE tenant_id = %s AND run_id = %s",
                (tenant_id, run_id),
            )
        )
        if not found:
            return None
        result = _summary(found[0])
        result["projects"] = tuple(self._projects_for(tenant_id, run_id))
        return result

    def _projects_for(self, tenant_id: str, run_id: str) -> Sequence[str]:
        rows = _rows(
            self.connection.execute(
                "SELECT project_id FROM project_checker_run_projects"
                " WHERE tenant_id = %s AND run_id = %s ORDER BY project_id",
                (tenant_id, run_id),
            )
        )
        return [str(row["project_id"]) for row in rows]

    def get(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        """The stored document, verified against the digest stored beside it."""

        if not str(run_id or "").strip():
            raise ProjectCheckerPersistenceError("PROJECT_CHECKER_RUN_ID_REQUIRED")
        found = _rows(
            self.connection.execute(
                "SELECT payload, digest FROM project_checker_runs"
                " WHERE tenant_id = %s AND run_id = %s",
                (tenant_id, str(run_id)),
            )
        )
        if not found:
            return None
        row = found[0]
        try:
            document = json.loads(str(row["payload"]))
        except json.JSONDecodeError as exc:
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_UNREADABLE", {"run_id": str(run_id)}
            ) from exc
        if not isinstance(document, dict):
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_RUN_UNREADABLE", {"run_id": str(run_id)}
            )
        if digest_of(document) != str(row["digest"]):
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_DIGEST_MISMATCH", {"run_id": str(run_id)}
            )
        return document

    def list(
        self,
        tenant_id: str,
        *,
        project_id: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[dict[str, Any], ...]:
        if limit < 1 or limit > MAX_LIST_LIMIT:
            raise ProjectCheckerPersistenceError(
                "PROJECT_CHECKER_LIMIT_OUT_OF_RANGE", {"limit": limit, "max": MAX_LIST_LIMIT}
            )
        columns = ", ".join(_SUMMARY_COLUMNS)
        if project_id is None:
            rows = _rows(
                self.connection.execute(
                    "SELECT " + columns + " FROM project_checker_runs WHERE tenant_id = %s"
                    " ORDER BY requested_at DESC, run_id DESC LIMIT %s",
                    (tenant_id, limit),
                )
            )
        else:
            rows = _rows(
                self.connection.execute(
                    "SELECT " + columns + " FROM project_checker_runs WHERE tenant_id = %s"
                    " AND run_id IN (SELECT run_id FROM project_checker_run_projects"
                    " WHERE tenant_id = %s AND project_id = %s)"
                    " ORDER BY requested_at DESC, run_id DESC LIMIT %s",
                    (tenant_id, tenant_id, project_id, limit),
                )
            )
        out: list[dict[str, Any]] = []
        for row in rows:
            summary = _summary(row)
            summary["projects"] = tuple(self._projects_for(tenant_id, str(row["run_id"])))
            out.append(summary)
        return tuple(out)

    def find(self, tenant_id: str, digest: str) -> dict[str, Any] | None:
        found = _rows(
            self.connection.execute(
                "SELECT " + ", ".join(_SUMMARY_COLUMNS) + " FROM project_checker_runs"
                " WHERE tenant_id = %s AND digest = %s ORDER BY requested_at DESC, run_id DESC"
                " LIMIT %s",
                (tenant_id, digest, 1),
            )
        )
        return None if not found else self.summary(tenant_id, str(found[0]["run_id"]))


def _summary_row(run_id: str, document: Mapping[str, Any]) -> dict[str, Any]:
    """Fallback summary for the idempotent-retry path, built from the document itself."""

    totals = document["totals"]
    options = document["options"]
    return {
        "run_id": run_id,
        "actor_user_id": "",
        "requested_at": str(document["generated_at"]),
        "contract": CONTRACT_VERSION,
        "groups": tuple(options["groups"]),
        "options": {
            "group_by_options": bool(options["group_by_options"]),
            "priority_only": bool(options["priority_only"]),
            "errors_only": bool(options["errors_only"]),
            "overwrite_existing": bool(document["overwrite_existing"]),
        },
        "report_file_name": str(document["report_file_name"]),
        "projects": tuple(str(project) for project in document["projects"]),
        "totals": {
            "checks_selected": int(totals["checks_selected"]),
            "checks_run": int(totals["checks_run"]),
            "checks_not_run": int(totals["checks_not_run"]),
            "checks_skipped": int(totals["checks_skipped"]),
            "violations": int(totals["violations"]),
            "activities_scanned": int(totals["activities_scanned"]),
        },
        "digest": str(document["digest"]),
    }
