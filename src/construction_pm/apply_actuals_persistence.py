"""Persistence for the Apply Actuals register (PRO-002).

One run is one immutable document, kept for the same reason SCH-005 keeps a leveling log:
the reference product's Apply Actuals *changes* the project (activity dates and the data
date), so "what did the tool actually do on 2026-12-09" has to be answerable long after the
activity rows moved on. Two tables:

``apply_actuals_runs``
    the receipt, its content hash, and the canonical digest input that hash was taken over.
``apply_actuals_periods``
    one row per (tenant, project, period) the run consumed. The unique key *is* the
    double-application guard: a financial period is applied once, because the second time
    the data date already reflects it.

There is no update and no delete anywhere in this module. A correction is a new run, which
is what the activity rows themselves already do through ``expected_revision``.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Protocol

from .apply_actuals import (
    P6_APPLY_ACTUALS_CONTRACT,
    ApplyActualsRun,
    canonical_json,
    content_sha256,
)
from .backend_p0.models import BackendScope

DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 200


class ApplyActualsPersistenceError(ValueError):
    """Raised when a stored run is invalid, duplicated, or does not match its hash."""

    def __init__(self, code: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = dict(detail or {})

def _digest_of(digest_input: str) -> str:
    try:
        payload = json.loads(digest_input)
    except json.JSONDecodeError as exc:
        raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_UNREADABLE") from exc
    return content_sha256(payload)


class ApplyActualsRunStore(Protocol):
    def insert(self, run: ApplyActualsRun) -> ApplyActualsRun: ...

    def get(
        self, scope: BackendScope, run_id: str, *, project_revision: int | None = None
    ) -> dict[str, Any] | None: ...

    def list(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> tuple[dict[str, Any], ...]: ...

    def applied_periods(self, scope: BackendScope) -> frozenset[str]: ...


_CREATE_RUNS_SQLITE = """
CREATE TABLE IF NOT EXISTS apply_actuals_runs (
  tenant_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  project_revision INTEGER NOT NULL,
  run_id TEXT NOT NULL,
  actor_user_id TEXT NOT NULL,
  requested_at TEXT NOT NULL,
  contract_version TEXT NOT NULL,
  recalculate_mode TEXT NOT NULL,
  data_date_mode TEXT NOT NULL,
  previous_data_date TEXT,
  new_data_date TEXT NOT NULL,
  settings_revision INTEGER NOT NULL,
  activities_changed INTEGER NOT NULL,
  actual_units TEXT,
  actual_cost TEXT,
  content_sha256 TEXT NOT NULL,
  digest_input TEXT NOT NULL,
  payload TEXT NOT NULL,
  PRIMARY KEY (tenant_id, project_id, run_id)
)
"""

_CREATE_PERIODS_SQLITE = """
CREATE TABLE IF NOT EXISTS apply_actuals_periods (
  tenant_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  period_id TEXT NOT NULL,
  run_id TEXT NOT NULL,
  applied_at TEXT NOT NULL,
  PRIMARY KEY (tenant_id, project_id, period_id)
)
"""

_CREATE_INDEX_SQLITE = """
CREATE INDEX IF NOT EXISTS idx_apply_actuals_runs_recent
  ON apply_actuals_runs(tenant_id, project_id, requested_at, run_id)
"""


def _digest_subset(payload: dict[str, Any]) -> dict[str, Any]:
    """The hashed fact set, rebuilt from a stored payload.

    Mirrors :func:`construction_pm.apply_actuals.build_run` exactly; a receipt whose
    payload lost one of these fields cannot be verified, which is the point.
    """

    plan = payload["plan"]
    return {
        "run_id": payload["run_id"],
        "scope": payload["scope"],
        "actor_user_id": payload["actor_user_id"],
        "requested_at": payload["requested_at"],
        "data_date_mode": payload["data_date_mode"],
        "recalculate_mode": payload["recalculate_mode"],
        "previous_data_date": payload["previous_data_date"],
        "new_data_date": payload["new_data_date"],
        "settings_revision": payload["settings_revision"],
        "applied_period_ids": list(payload["applied_period_ids"]),
        "updated_activity_ids": list(payload["updated_activity_ids"]),
        "totals": payload["totals"],
        "activities": list(plan["activities"]),
    }


class SQLiteApplyActualsRunStore:
    """The register on the deployment's own SQLite connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")

    def initialize(self) -> None:
        self.connection.execute(_CREATE_RUNS_SQLITE)
        self.connection.execute(_CREATE_PERIODS_SQLITE)
        self.connection.execute(_CREATE_INDEX_SQLITE)
        self.connection.commit()

    def insert(self, run: ApplyActualsRun) -> ApplyActualsRun:
        run.scope.validate()
        totals = run.plan.totals()
        digest_input = canonical_json(
            {
                "run_id": run.run_id,
                "scope": {
                    "tenant_id": run.scope.tenant_id,
                    "project_id": run.scope.project_id,
                    "project_revision": run.scope.project_revision,
                },
                "actor_user_id": run.actor_user_id,
                "requested_at": run.requested_at,
                "data_date_mode": run.data_date_mode,
                "recalculate_mode": run.plan.mode,
                "previous_data_date": (
                    None if run.previous_data_date is None else run.previous_data_date.isoformat()
                ),
                "new_data_date": run.new_data_date.isoformat(),
                "settings_revision": run.settings_revision,
                "applied_period_ids": list(run.applied_period_ids),
                "updated_activity_ids": list(run.updated_activity_ids),
                "totals": totals,
                "activities": [target.to_payload() for target in run.plan.targets],
            }
        )
        if _digest_of(digest_input) != run.content_sha256_value:
            # The receipt the caller handed over does not match its own digest: refuse
            # before a single row exists rather than store an unverifiable document.
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_DIGEST_MISMATCH")
        existing = self.connection.execute(
            "SELECT content_sha256 FROM apply_actuals_runs "
            "WHERE tenant_id=? AND project_id=? AND run_id=?",
            (run.scope.tenant_id, run.scope.project_id, run.run_id),
        ).fetchone()
        if existing is not None:
            if str(existing[0]) == run.content_sha256_value:
                return run
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_ID_CONFLICT")
        for period_id in run.applied_period_ids:
            owner = self.connection.execute(
                "SELECT run_id FROM apply_actuals_periods "
                "WHERE tenant_id=? AND project_id=? AND period_id=?",
                (run.scope.tenant_id, run.scope.project_id, period_id),
            ).fetchone()
            if owner is not None:
                raise ApplyActualsPersistenceError(
                    "APPLY_ACTUALS_PERIOD_ALREADY_APPLIED",
                    {"period_id": period_id, "run_id": str(owner[0])},
                )
        try:
            self.connection.execute(
                "INSERT INTO apply_actuals_runs (tenant_id,project_id,project_revision,run_id,"
                "actor_user_id,requested_at,contract_version,recalculate_mode,data_date_mode,"
                "previous_data_date,new_data_date,settings_revision,activities_changed,actual_units,"
                "actual_cost,content_sha256,digest_input,payload) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    run.scope.tenant_id,
                    run.scope.project_id,
                    run.scope.project_revision,
                    run.run_id,
                    run.actor_user_id,
                    run.requested_at,
                    P6_APPLY_ACTUALS_CONTRACT,
                    run.plan.mode,
                    run.data_date_mode,
                    None if run.previous_data_date is None else run.previous_data_date.isoformat(),
                    run.new_data_date.isoformat(),
                    run.settings_revision,
                    int(totals["activities_changed"]),
                    totals["applied_actual_units"],
                    totals["applied_actual_cost"],
                    run.content_sha256_value,
                    digest_input,
                    canonical_json(run.to_payload()),
                ),
            )
            for period_id in run.applied_period_ids:
                self.connection.execute(
                    "INSERT INTO apply_actuals_periods "
                    "(tenant_id,project_id,period_id,run_id,applied_at) VALUES (?,?,?,?,?)",
                    (
                        run.scope.tenant_id,
                        run.scope.project_id,
                        period_id,
                        run.run_id,
                        run.requested_at,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ApplyActualsPersistenceError(
                "APPLY_ACTUALS_PERIOD_ALREADY_APPLIED", {"detail": str(exc)}
            ) from exc
        return run

    def get(
        self, scope: BackendScope, run_id: str, *, project_revision: int | None = None
    ) -> dict[str, Any] | None:
        scope.validate()
        if not isinstance(run_id, str) or not run_id.strip():
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_ID_REQUIRED")
        row = self.connection.execute(
            "SELECT project_revision, payload, content_sha256, digest_input "
            "FROM apply_actuals_runs WHERE tenant_id=? AND project_id=? AND run_id=?",
            (scope.tenant_id, scope.project_id, run_id),
        ).fetchone()
        if row is None:
            return None
        if project_revision is not None and int(row[0]) != project_revision:
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_REVISION_CONFLICT")
        return self._verify(row[1], row[2], row[3])

    def list(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> tuple[dict[str, Any], ...]:
        scope.validate()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_LIMIT_INVALID")
        rows = self.connection.execute(
            "SELECT payload, content_sha256, digest_input FROM apply_actuals_runs "
            "WHERE tenant_id=? AND project_id=? "
            "ORDER BY requested_at DESC, run_id DESC LIMIT ?",
            (scope.tenant_id, scope.project_id, min(limit, MAX_LIST_LIMIT)),
        ).fetchall()
        return tuple(self._verify(row[0], row[1], row[2]) for row in rows)

    def list_rows(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> tuple[dict[str, Any], ...]:
        """The register table's rows: the stored list columns, newest first.

        Read straight from the columns instead of re-parsing every payload, because the
        Tools window lists runs for a project with no need for the per-activity detail.
        """

        scope.validate()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_LIMIT_INVALID")
        rows = self.connection.execute(
            "SELECT run_id, actor_user_id, requested_at, recalculate_mode, data_date_mode, "
            "previous_data_date, new_data_date, settings_revision, activities_changed, "
            "actual_units, actual_cost, content_sha256 FROM apply_actuals_runs "
            "WHERE tenant_id=? AND project_id=? "
            "ORDER BY requested_at DESC, run_id DESC LIMIT ?",
            (scope.tenant_id, scope.project_id, min(limit, MAX_LIST_LIMIT)),
        ).fetchall()
        return tuple(
            {
                "run_id": row[0],
                "actor_user_id": row[1],
                "requested_at": row[2],
                "recalculate_mode": row[3],
                "data_date_mode": row[4],
                "previous_data_date": row[5],
                "new_data_date": row[6],
                "settings_revision": int(row[7]),
                "activities_changed": int(row[8]),
                "applied_actual_units": row[9],
                "applied_actual_cost": row[10],
                "content_sha256": row[11],
            }
            for row in rows
        )

    def applied_periods(self, scope: BackendScope) -> frozenset[str]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT period_id FROM apply_actuals_periods WHERE tenant_id=? AND project_id=?",
            (scope.tenant_id, scope.project_id),
        ).fetchall()
        return frozenset(str(row[0]) for row in rows)

    @staticmethod
    def _verify(raw_payload: object, stored_hash: object, digest_input: object) -> dict[str, Any]:
        """Return the stored document only if it still matches the hash it was written with.

        The check re-derives the digest from the payload itself, not from the side column:
        a register that hashes a copy of its own facts proves nothing about the document a
        reader gets back. The side column is compared too, so an edit to either one fails.
        """

        payload = json.loads(str(raw_payload))
        if not isinstance(payload, dict):
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_UNREADABLE")
        try:
            subset = _digest_subset(payload)
        except (KeyError, TypeError) as exc:
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_UNREADABLE") from exc
        digest = content_sha256(subset)
        if digest != str(stored_hash) or _digest_of(str(digest_input)) != str(stored_hash):
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_TAMPERED")
        return payload


class PostgresApplyActualsRunStore:
    """The same register on the deployment's Postgres connection."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS apply_actuals_runs (
              tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision BIGINT NOT NULL,
              run_id TEXT NOT NULL, actor_user_id TEXT NOT NULL, requested_at TEXT NOT NULL,
              contract_version TEXT NOT NULL, recalculate_mode TEXT NOT NULL,
              data_date_mode TEXT NOT NULL, previous_data_date TEXT, new_data_date TEXT NOT NULL,
              settings_revision BIGINT NOT NULL, activities_changed INTEGER NOT NULL,
              actual_units TEXT, actual_cost TEXT, content_sha256 TEXT NOT NULL,
              digest_input TEXT NOT NULL, payload TEXT NOT NULL,
              PRIMARY KEY (tenant_id, project_id, run_id))"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS apply_actuals_periods (
              tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, period_id TEXT NOT NULL,
              run_id TEXT NOT NULL, applied_at TEXT NOT NULL,
              PRIMARY KEY (tenant_id, project_id, period_id))"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS idx_apply_actuals_runs_recent
              ON apply_actuals_runs(tenant_id, project_id, requested_at, run_id)"""
        )

    def insert(self, run: ApplyActualsRun) -> ApplyActualsRun:
        run.scope.validate()
        totals = run.plan.totals()
        digest_input = canonical_json(
            {
                "run_id": run.run_id,
                "scope": {
                    "tenant_id": run.scope.tenant_id,
                    "project_id": run.scope.project_id,
                    "project_revision": run.scope.project_revision,
                },
                "actor_user_id": run.actor_user_id,
                "requested_at": run.requested_at,
                "data_date_mode": run.data_date_mode,
                "recalculate_mode": run.plan.mode,
                "previous_data_date": (
                    None if run.previous_data_date is None else run.previous_data_date.isoformat()
                ),
                "new_data_date": run.new_data_date.isoformat(),
                "settings_revision": run.settings_revision,
                "applied_period_ids": list(run.applied_period_ids),
                "updated_activity_ids": list(run.updated_activity_ids),
                "totals": totals,
                "activities": [target.to_payload() for target in run.plan.targets],
            }
        )
        if _digest_of(digest_input) != run.content_sha256_value:
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_DIGEST_MISMATCH")
        row = self.connection.execute(
            "SELECT content_sha256 FROM apply_actuals_runs "
            "WHERE tenant_id=%s AND project_id=%s AND run_id=%s",
            (run.scope.tenant_id, run.scope.project_id, run.run_id),
        ).fetchone()
        if row is not None:
            if str(row[0]) == run.content_sha256_value:
                return run
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_ID_CONFLICT")
        try:
            for period_id in run.applied_period_ids:
                self.connection.execute(
                    "INSERT INTO apply_actuals_periods "
                    "(tenant_id,project_id,period_id,run_id,applied_at) VALUES (%s,%s,%s,%s,%s)",
                    (
                        run.scope.tenant_id,
                        run.scope.project_id,
                        period_id,
                        run.run_id,
                        run.requested_at,
                    ),
                )
            self.connection.execute(
                "INSERT INTO apply_actuals_runs (tenant_id,project_id,project_revision,run_id,"
                "actor_user_id,requested_at,contract_version,recalculate_mode,data_date_mode,"
                "previous_data_date,new_data_date,settings_revision,activities_changed,actual_units,"
                "actual_cost,content_sha256,digest_input,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    run.scope.tenant_id,
                    run.scope.project_id,
                    run.scope.project_revision,
                    run.run_id,
                    run.actor_user_id,
                    run.requested_at,
                    P6_APPLY_ACTUALS_CONTRACT,
                    run.plan.mode,
                    run.data_date_mode,
                    None if run.previous_data_date is None else run.previous_data_date.isoformat(),
                    run.new_data_date.isoformat(),
                    run.settings_revision,
                    int(totals["activities_changed"]),
                    totals["applied_actual_units"],
                    totals["applied_actual_cost"],
                    run.content_sha256_value,
                    digest_input,
                    canonical_json(run.to_payload()),
                ),
            )
        except Exception as exc:  # unique violation on the period table
            if "duplicate key" not in str(exc).lower():
                raise
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_PERIOD_ALREADY_APPLIED") from exc
        return run

    def get(
        self, scope: BackendScope, run_id: str, *, project_revision: int | None = None
    ) -> dict[str, Any] | None:
        scope.validate()
        if not isinstance(run_id, str) or not run_id.strip():
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_RUN_ID_REQUIRED")
        row = self.connection.execute(
            "SELECT project_revision, payload, content_sha256, digest_input "
            "FROM apply_actuals_runs WHERE tenant_id=%s AND project_id=%s AND run_id=%s",
            (scope.tenant_id, scope.project_id, run_id),
        ).fetchone()
        if row is None:
            return None
        if project_revision is not None and int(row[0]) != project_revision:
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_REVISION_CONFLICT")
        return SQLiteApplyActualsRunStore._verify(row[1], row[2], row[3])

    def list(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> tuple[dict[str, Any], ...]:
        scope.validate()
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ApplyActualsPersistenceError("APPLY_ACTUALS_LIMIT_INVALID")
        rows = self.connection.execute(
            "SELECT payload, content_sha256, digest_input FROM apply_actuals_runs "
            "WHERE tenant_id=%s AND project_id=%s "
            "ORDER BY requested_at DESC, run_id DESC LIMIT %s",
            (scope.tenant_id, scope.project_id, min(limit, MAX_LIST_LIMIT)),
        ).fetchall()
        return tuple(
            SQLiteApplyActualsRunStore._verify(row[0], row[1], row[2]) for row in rows
        )

    def list_rows(
        self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT
    ) -> tuple[dict[str, Any], ...]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT run_id, actor_user_id, requested_at, recalculate_mode, data_date_mode, "
            "previous_data_date, new_data_date, settings_revision, activities_changed, "
            "actual_units, actual_cost, content_sha256 FROM apply_actuals_runs "
            "WHERE tenant_id=%s AND project_id=%s "
            "ORDER BY requested_at DESC, run_id DESC LIMIT %s",
            (scope.tenant_id, scope.project_id, min(limit, MAX_LIST_LIMIT)),
        ).fetchall()
        return tuple(
            {
                "run_id": row[0],
                "actor_user_id": row[1],
                "requested_at": row[2],
                "recalculate_mode": row[3],
                "data_date_mode": row[4],
                "previous_data_date": row[5],
                "new_data_date": row[6],
                "settings_revision": int(row[7]),
                "activities_changed": int(row[8]),
                "applied_actual_units": row[9],
                "applied_actual_cost": row[10],
                "content_sha256": row[11],
            }
            for row in rows
        )

    def applied_periods(self, scope: BackendScope) -> frozenset[str]:
        scope.validate()
        rows = self.connection.execute(
            "SELECT period_id FROM apply_actuals_periods WHERE tenant_id=%s AND project_id=%s",
            (scope.tenant_id, scope.project_id),
        ).fetchall()
        return frozenset(str(row[0]) for row in rows)


__all__ = [
    "DEFAULT_LIST_LIMIT",
    "MAX_LIST_LIMIT",
    "ApplyActualsPersistenceError",
    "ApplyActualsRunStore",
    "PostgresApplyActualsRunStore",
    "SQLiteApplyActualsRunStore",
]
