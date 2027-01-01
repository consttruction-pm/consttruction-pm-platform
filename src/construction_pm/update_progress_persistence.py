"""The Update Progress register (PRO-001): append-only, hashed, queryable.

One row per Apply, holding the plan the dialog showed, the ids it wrote, the progress-event
ids those writes produced, and the hash that ties them together. There is deliberately no
update and no delete: the answer to "what did Update Progress do to this project on that day"
has to survive the next run, the same way ``apply_actuals_runs`` does for Apply Actuals.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any, Protocol

from .apply_actuals import content_sha256
from .backend_p0.models import BackendScope

DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 200

UPDATE_PROGRESS_RUNS_TABLE = "update_progress_runs"


class UpdateProgressPersistenceError(ValueError):
    """The register refused a write, or could not reproduce one it already holds."""

    def __init__(self, code: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail or {}


_CREATE_SQLITE = f"""
CREATE TABLE IF NOT EXISTS {UPDATE_PROGRESS_RUNS_TABLE} (
  run_id TEXT NOT NULL,
  tenant_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  project_revision INTEGER NOT NULL,
  actor_user_id TEXT NOT NULL,
  requested_at TEXT NOT NULL,
  scope_mode TEXT NOT NULL,
  recalculate_mode TEXT NOT NULL,
  previous_data_date TEXT,
  new_data_date TEXT NOT NULL,
  settings_revision INTEGER NOT NULL,
  considered_count INTEGER NOT NULL,
  changed_count INTEGER NOT NULL,
  refused_count INTEGER NOT NULL,
  updated_activity_ids TEXT NOT NULL,
  progress_event_ids TEXT NOT NULL,
  totals TEXT NOT NULL,
  plan_payload TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  recorded_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, project_id, run_id)
)
"""

_CREATE_INDEX = f"""
CREATE INDEX IF NOT EXISTS idx_update_progress_runs_recent
  ON {UPDATE_PROGRESS_RUNS_TABLE} (tenant_id, project_id, requested_at DESC)
"""


def _digest_subset(payload: dict[str, Any]) -> dict[str, Any]:
    """The fact set the hash covers, rebuilt from a stored row.

    A receipt that lost one of these fields cannot be verified, which is the point: the hash
    is what lets a witness dispute a row the register claims was written.
    """

    return {
        "run_id": payload["run_id"],
        "scope": payload["scope"],
        "actor_user_id": payload["actor_user_id"],
        "requested_at": payload["requested_at"],
        "scope_mode": payload["scope_mode"],
        "recalculate_mode": payload["recalculate_mode"],
        "previous_data_date": payload["previous_data_date"],
        "new_data_date": payload["new_data_date"],
        "settings_revision": payload["settings_revision"],
        "updated_activity_ids": list(payload["updated_activity_ids"]),
        "progress_event_ids": list(payload["progress_event_ids"]),
        "totals": payload["totals"],
        "plan": payload["plan"],
    }


class UpdateProgressRunStore(Protocol):
    def insert(self, payload: dict[str, Any]) -> dict[str, Any]: ...

    def get(self, scope: BackendScope, run_id: str) -> dict[str, Any] | None: ...

    def list_rows(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class _SummaryColumns:
    """The columns a list row shows; the plan payload stays out of the listing."""

    names: tuple[str, ...] = (
        "run_id",
        "requested_at",
        "scope_mode",
        "recalculate_mode",
        "previous_data_date",
        "new_data_date",
        "settings_revision",
        "considered_count",
        "changed_count",
        "refused_count",
        "content_sha256",
        "actor_user_id",
    )


SUMMARY_COLUMNS = _SummaryColumns()

#: Every column of the register, in the order ``get`` selects them. A read-back is assembled by
#: zipping these names, exactly the way ``apply_actuals_persistence`` does it, so the register never
#: has to change the *shared* connection's ``row_factory``: the deployment hands one SQLite
#: connection to every P6 family, and the families that read plain tuples would start receiving
#: ``sqlite3.Row`` objects the moment this store was constructed.
PAYLOAD_COLUMNS: tuple[str, ...] = (
    "run_id",
    "tenant_id",
    "project_id",
    "project_revision",
    "actor_user_id",
    "requested_at",
    "scope_mode",
    "recalculate_mode",
    "previous_data_date",
    "new_data_date",
    "settings_revision",
    "considered_count",
    "changed_count",
    "refused_count",
    "updated_activity_ids",
    "progress_event_ids",
    "totals",
    "plan_payload",
    "content_sha256",
    "recorded_at",
)


def _row_to_summary(row: sqlite3.Row | tuple[Any, ...]) -> dict[str, Any]:
    values = dict(zip(SUMMARY_COLUMNS.names, tuple(row)))
    return values


class SQLiteUpdateProgressRunStore:
    """The register on the deployment's own SQLite connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")

    def initialize(self) -> None:
        self.connection.execute(_CREATE_SQLITE)
        self.connection.execute(_CREATE_INDEX)
        self.connection.commit()

    def insert(self, payload: dict[str, Any]) -> dict[str, Any]:
        digest = content_sha256(_digest_subset(payload))
        if digest != payload.get("content_sha256"):
            raise UpdateProgressPersistenceError(
                "UPDATE_PROGRESS_RUN_HASH_MISMATCH",
                {"run_id": payload.get("run_id"), "expected": payload.get("content_sha256")},
            )
        plan = payload["plan"]
        try:
            self.connection.execute(
                "INSERT INTO "
                f"{UPDATE_PROGRESS_RUNS_TABLE} (run_id, tenant_id, project_id, project_revision,"
                " actor_user_id, requested_at, scope_mode, recalculate_mode, previous_data_date,"
                " new_data_date, settings_revision, considered_count, changed_count, refused_count,"
                " updated_activity_ids, progress_event_ids, totals, plan_payload, content_sha256,"
                " recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    payload["run_id"],
                    payload["scope"]["tenant_id"],
                    payload["scope"]["project_id"],
                    payload["scope"]["project_revision"],
                    payload["actor_user_id"],
                    payload["requested_at"],
                    payload["scope_mode"],
                    payload["recalculate_mode"],
                    payload["previous_data_date"],
                    payload["new_data_date"],
                    payload["settings_revision"],
                    int(plan["counts"]["considered"]),
                    int(plan["counts"]["changed"]),
                    int(plan["counts"]["refused"]),
                    json.dumps(list(payload["updated_activity_ids"])),
                    json.dumps(list(payload["progress_event_ids"])),
                    json.dumps(payload["totals"], sort_keys=True),
                    json.dumps(plan, sort_keys=True),
                    digest,
                    payload.get("recorded_at") or payload["requested_at"],
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise UpdateProgressPersistenceError(
                "UPDATE_PROGRESS_RUN_DUPLICATE", {"run_id": payload["run_id"]}
            ) from exc
        return payload

    def get(self, scope: BackendScope, run_id: str) -> dict[str, Any] | None:
        columns = ", ".join(PAYLOAD_COLUMNS)
        row = self.connection.execute(
            f"SELECT {columns} FROM " + UPDATE_PROGRESS_RUNS_TABLE
            + " WHERE tenant_id = ? AND project_id = ? AND run_id = ?",
            (scope.tenant_id, scope.project_id, run_id),
        ).fetchone()
        if row is None:
            return None
        payload = dict(zip(PAYLOAD_COLUMNS, tuple(row)))
        payload["scope"] = {
            "tenant_id": payload.pop("tenant_id"),
            "project_id": payload.pop("project_id"),
            "project_revision": payload.pop("project_revision"),
        }
        payload["plan"] = json.loads(payload["plan_payload"])
        payload["updated_activity_ids"] = json.loads(payload["updated_activity_ids"])
        payload["progress_event_ids"] = json.loads(payload["progress_event_ids"])
        payload["totals"] = json.loads(payload["totals"])
        payload["verified"] = content_sha256(_digest_subset(payload)) == payload["content_sha256"]
        return payload

    def list_rows(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[dict[str, Any]]:
        columns = ", ".join(SUMMARY_COLUMNS.names)
        cursor = self.connection.execute(
            f"SELECT {columns} FROM {UPDATE_PROGRESS_RUNS_TABLE}"
            " WHERE tenant_id = ? AND project_id = ? ORDER BY requested_at DESC LIMIT ?",
            (scope.tenant_id, scope.project_id, int(limit)),
        )
        return [_row_to_summary(row) for row in cursor.fetchall()]


class PostgresUpdateProgressRunStore:
    """The same register on the deployment's PostgreSQL connection.

    ``initialize_schema()`` is the migration step's entry point: the DDL and nothing else, because
    the step's transaction owns the commit -- a step body that commits is the CB-15 failure shape.
    ``initialize()`` adds the commit for a caller that owns its own connection, exactly as the SQLite
    twin's ``initialize`` does. No constructor runs DDL, so a store built while the WSGI app is being
    assembled cannot fail the boot.

    The write belongs to the transaction that carried it and not to this store, the way the other
    run registers hold it: one row per Apply, and a request that fails afterwards must not leave a
    run the dialog never showed. Duplicate detection is therefore a read before the insert rather
    than a driver-specific exception, so the same refusal code comes out of either engine.
    """

    placeholder = "%s"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def _sql(self, statement: str) -> str:
        return statement.replace("?", self.placeholder)

    def initialize_schema(self) -> None:
        self.connection.execute(_CREATE_SQLITE)
        self.connection.execute(_CREATE_INDEX)

    def initialize(self) -> None:
        self.initialize_schema()
        commit = getattr(self.connection, "commit", None)
        if callable(commit):
            commit()

    def insert(self, payload: dict[str, Any]) -> dict[str, Any]:
        digest = content_sha256(_digest_subset(payload))
        if digest != payload.get("content_sha256"):
            raise UpdateProgressPersistenceError(
                "UPDATE_PROGRESS_RUN_HASH_MISMATCH",
                {"run_id": payload.get("run_id"), "expected": payload.get("content_sha256")},
            )
        run_id = payload["run_id"]
        scope = payload["scope"]
        existing = self.connection.execute(
            self._sql(
                "SELECT run_id FROM " + UPDATE_PROGRESS_RUNS_TABLE
                + " WHERE tenant_id = ? AND project_id = ? AND run_id = ?"
            ),
            (scope["tenant_id"], scope["project_id"], run_id),
        ).fetchone()
        if existing is not None:
            raise UpdateProgressPersistenceError(
                "UPDATE_PROGRESS_RUN_DUPLICATE", {"run_id": run_id}
            )
        plan = payload["plan"]
        self.connection.execute(
            self._sql(
                "INSERT INTO "
                + UPDATE_PROGRESS_RUNS_TABLE
                + " (run_id, tenant_id, project_id, project_revision, actor_user_id,"
                " requested_at, scope_mode, recalculate_mode, previous_data_date, new_data_date,"
                " settings_revision, considered_count, changed_count, refused_count,"
                " updated_activity_ids, progress_event_ids, totals, plan_payload, content_sha256,"
                " recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
            ),
            (
                run_id,
                scope["tenant_id"],
                scope["project_id"],
                scope["project_revision"],
                payload["actor_user_id"],
                payload["requested_at"],
                payload["scope_mode"],
                payload["recalculate_mode"],
                payload["previous_data_date"],
                payload["new_data_date"],
                payload["settings_revision"],
                int(plan["counts"]["considered"]),
                int(plan["counts"]["changed"]),
                int(plan["counts"]["refused"]),
                json.dumps(list(payload["updated_activity_ids"])),
                json.dumps(list(payload["progress_event_ids"])),
                json.dumps(payload["totals"], sort_keys=True),
                json.dumps(plan, sort_keys=True),
                digest,
                payload.get("recorded_at") or payload["requested_at"],
            ),
        )
        return payload

    def get(self, scope: BackendScope, run_id: str) -> dict[str, Any] | None:
        columns = ", ".join(PAYLOAD_COLUMNS)
        row = self.connection.execute(
            self._sql(
                f"SELECT {columns} FROM " + UPDATE_PROGRESS_RUNS_TABLE
                + " WHERE tenant_id = ? AND project_id = ? AND run_id = ?"
            ),
            (scope.tenant_id, scope.project_id, run_id),
        ).fetchone()
        if row is None:
            return None
        payload = dict(zip(PAYLOAD_COLUMNS, tuple(row)))
        payload["scope"] = {
            "tenant_id": payload.pop("tenant_id"),
            "project_id": payload.pop("project_id"),
            "project_revision": payload.pop("project_revision"),
        }
        payload["plan"] = json.loads(payload["plan_payload"])
        payload["updated_activity_ids"] = json.loads(payload["updated_activity_ids"])
        payload["progress_event_ids"] = json.loads(payload["progress_event_ids"])
        payload["totals"] = json.loads(payload["totals"])
        payload["verified"] = content_sha256(_digest_subset(payload)) == payload["content_sha256"]
        return payload

    def list_rows(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[dict[str, Any]]:
        columns = ", ".join(SUMMARY_COLUMNS.names)
        cursor = self.connection.execute(
            self._sql(
                f"SELECT {columns} FROM {UPDATE_PROGRESS_RUNS_TABLE}"
                " WHERE tenant_id = ? AND project_id = ? ORDER BY requested_at DESC LIMIT ?"
            ),
            (scope.tenant_id, scope.project_id, int(limit)),
        )
        return [_row_to_summary(row) for row in cursor.fetchall()]


__all__ = [
    "DEFAULT_LIST_LIMIT",
    "MAX_LIST_LIMIT",
    "PostgresUpdateProgressRunStore",
    "SQLiteUpdateProgressRunStore",
    "SUMMARY_COLUMNS",
    "UPDATE_PROGRESS_RUNS_TABLE",
    "UpdateProgressPersistenceError",
    "UpdateProgressRunStore",
    "content_sha256",
]
