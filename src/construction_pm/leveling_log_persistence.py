"""The Leveling Log register (SCH-005), on SQLite and on PostgreSQL.

The register holds one immutable row per leveling run. Two properties matter more
than the columns:

* **Idempotent insert.** A leveled schedule is evaluated repeatedly -- the read model
  re-evaluates a snapshot per query, a retried request runs the same calculation
  again. Both must land on *one* log row, so the run's identity
  (``tenant_id, project_id, calculation_run_identity``) is unique and a resubmission
  of byte-identical content is a replay rather than a second record. Different content
  for the same run is refused: ``LEVELING_LOG_RUN_CONFLICT`` means two code paths
  disagree about what one calculation produced, which is a bug worth surfacing, not a
  row worth adding.
* **No mutation path.** There is no ``update`` and no ``delete`` here. P6's log is the
  output of a run (G57535-02 Ch.6, index 301: "record your leveling results in a log
  file"), so rewriting it would destroy the only claim it makes. Rows stay after the
  schedule is re-run -- each run gets its own row, which is what makes the register a
  history.

Like :class:`construction_pm.tracking_layout_persistence.SQLiteTrackingLayoutStore`,
the store borrows the deployment's connection: ``initialize`` is ``IF NOT EXISTS`` so a
restart is a no-op, and :meth:`_transaction` yields when the caller already holds a
transaction so a log write can join the schedule write it belongs to.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from .leveling_log import (
    LEVELING_LOG_CONTRACT,
    LevelingLog,
    LevelingLogError,
    log_from_payload,
)

from .register_transaction import transaction_scope

_SCHEMA = """
CREATE TABLE IF NOT EXISTS leveling_logs (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    log_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL,
    calculation_identity TEXT NOT NULL,
    calculation_run_identity TEXT NOT NULL,
    project_revision INTEGER NOT NULL,
    mode TEXT NOT NULL,
    verdict TEXT NOT NULL,
    conflict_count INTEGER NOT NULL,
    moved_activity_count INTEGER NOT NULL,
    deferred_activity_count INTEGER NOT NULL,
    document_json TEXT NOT NULL,
    canonical_sha256 TEXT NOT NULL,
    logged_by TEXT NOT NULL,
    logged_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, log_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_leveling_logs_run
    ON leveling_logs (tenant_id, project_id, calculation_run_identity);
CREATE INDEX IF NOT EXISTS ix_leveling_logs_recent
    ON leveling_logs (tenant_id, project_id, logged_at, log_id);
CREATE INDEX IF NOT EXISTS ix_leveling_logs_verdict
    ON leveling_logs (tenant_id, project_id, verdict);
"""

DEFAULT_LIST_LIMIT = 50
LIST_LIMIT_MAX = 200


class LevelingLogStore:
    """Storage contract for the register, implemented by :class:`SQLiteLevelingLogStore`."""

    def insert(
        self,
        log: LevelingLog,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        now: datetime,
    ) -> tuple[LevelingLog, bool]: ...

    def get(
        self, *, tenant_id: str, project_id: str, log_id: str
    ) -> tuple[LevelingLog, str]: ...

    def find_by_run(
        self, *, tenant_id: str, project_id: str, calculation_run_identity: str
    ) -> tuple[LevelingLog, str] | None: ...

    def list_logs(
        self,
        *,
        tenant_id: str,
        project_id: str,
        verdict: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[tuple[LevelingLog, str], ...]: ...


class SQLiteLevelingLogStore(LevelingLogStore):
    """One immutable log register per tenant+project, on the deployment's connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        with self._transaction():
            self.connection.executescript(_SCHEMA)

    # -- writes -----------------------------------------------------------
    def insert(
        self,
        log: LevelingLog,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        now: datetime,
    ) -> tuple[LevelingLog, bool]:
        """Record ``log``; returns the stored row and whether it was newly created."""

        log.validate()
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        stamp = now.isoformat()
        document = json.dumps(
            log.as_document(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        digest = _sha(log.canonical())
        with self._transaction():
            existing = self.connection.execute(
                "SELECT document_json, logged_at, canonical_sha256 FROM leveling_logs"
                " WHERE tenant_id = ? AND project_id = ? AND calculation_run_identity = ?",
                (tenant_id, project_id, log.run.calculation_run_identity),
            ).fetchone()
            if existing is not None:
                if str(existing[2]) == digest:
                    # Same run, same content: a replay. The stored row (and its
                    # original timestamp and author) is what the caller reads back.
                    return self._decode(existing[0], existing[1]), False
                raise LevelingLogError(
                    "LEVELING_LOG_RUN_CONFLICT",
                    log.run.calculation_run_identity,
                    status=409,
                )
            clash = self.connection.execute(
                "SELECT canonical_sha256 FROM leveling_logs"
                " WHERE tenant_id = ? AND project_id = ? AND log_id = ?",
                (tenant_id, project_id, log.log_id),
            ).fetchone()
            if clash is not None:
                raise LevelingLogError("LEVELING_LOG_ID_TAKEN", log.log_id, status=409)
            self.connection.execute(
                "INSERT INTO leveling_logs (tenant_id, project_id, log_id, snapshot_id,"
                " calculation_identity, calculation_run_identity, project_revision, mode, verdict,"
                " conflict_count, moved_activity_count, deferred_activity_count, document_json,"
                " canonical_sha256, logged_by, logged_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    tenant_id,
                    project_id,
                    log.log_id,
                    log.run.snapshot_id,
                    log.run.calculation_identity,
                    log.run.calculation_run_identity,
                    log.run.project_revision,
                    log.run.mode,
                    log.feasibility.verdict,
                    log.feasibility.conflict_count,
                    log.feasibility.moved_activity_count,
                    log.feasibility.deferred_activity_count,
                    document,
                    digest,
                    actor_user_id,
                    stamp,
                ),
            )
            return log_from_payload(json.loads(document), log_id=log.log_id, logged_at=stamp), True

    # -- reads ------------------------------------------------------------
    def get(self, *, tenant_id: str, project_id: str, log_id: str) -> tuple[LevelingLog, str]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        row = self.connection.execute(
            "SELECT document_json, logged_at FROM leveling_logs"
            " WHERE tenant_id = ? AND project_id = ? AND log_id = ?",
            (tenant_id, project_id, log_id),
        ).fetchone()
        if row is None:
            raise LevelingLogError("LEVELING_LOG_NOT_FOUND", log_id, status=404)
        return self._decode(row[0], row[1]), str(row[1])

    def find_by_run(
        self, *, tenant_id: str, project_id: str, calculation_run_identity: str
    ) -> tuple[LevelingLog, str] | None:
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        row = self.connection.execute(
            "SELECT document_json, logged_at FROM leveling_logs"
            " WHERE tenant_id = ? AND project_id = ? AND calculation_run_identity = ?",
            (tenant_id, project_id, calculation_run_identity),
        ).fetchone()
        return (self._decode(row[0], row[1]), str(row[1])) if row is not None else None

    def list_logs(
        self,
        *,
        tenant_id: str,
        project_id: str,
        verdict: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[tuple[LevelingLog, str], ...]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise LevelingLogError("LEVELING_LOG_LIMIT", repr(limit))
        if limit > LIST_LIMIT_MAX:
            raise LevelingLogError("LEVELING_LOG_LIMIT", f"{limit}>{LIST_LIMIT_MAX}")
        sql = (
            "SELECT document_json, logged_at FROM leveling_logs"
            " WHERE tenant_id = ? AND project_id = ?"
        )
        params: list[Any] = [tenant_id, project_id]
        if verdict is not None:
            sql += " AND verdict = ?"
            params.append(verdict)
        # Newest first; log_id breaks a tie so two runs in the same microsecond
        # still page deterministically.
        sql += " ORDER BY logged_at DESC, log_id DESC LIMIT ?"
        params.append(limit)
        rows = self.connection.execute(sql, params).fetchall()
        return tuple((self._decode(row[0], row[1]), str(row[1])) for row in rows)

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def _require_scope(*, tenant_id: str, project_id: str) -> None:
        if not tenant_id or not project_id:
            raise LevelingLogError("LEVELING_LOG_SCOPE_REQUIRED", project_id or tenant_id, status=403)

    def _decode(self, document: Any, logged_at: Any) -> LevelingLog:
        # Reads are deliberately positional rather than ``row[:2]``: the deployment
        # connection may carry a row factory (``sqlite3.Row`` refuses to slice), and
        # the log id lives inside the document, which is the form
        # ``log_from_payload`` expects.
        payload = json.loads(str(document))
        return log_from_payload(
            payload,
            log_id=str(payload["log_id"]),
            logged_at=str(logged_at) if logged_at else None,
        )

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        caller_owns: bool = self.connection.in_transaction
        if caller_owns:
            yield
            return
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            if self.connection.in_transaction:
                self.connection.rollback()
            raise
        else:
            self.connection.commit()


_PG_SCHEMA: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS leveling_logs (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        log_id TEXT NOT NULL,
        snapshot_id TEXT NOT NULL,
        calculation_identity TEXT NOT NULL,
        calculation_run_identity TEXT NOT NULL,
        project_revision BIGINT NOT NULL,
        mode TEXT NOT NULL,
        verdict TEXT NOT NULL,
        conflict_count INTEGER NOT NULL,
        moved_activity_count INTEGER NOT NULL,
        deferred_activity_count INTEGER NOT NULL,
        document_json TEXT NOT NULL,
        canonical_sha256 TEXT NOT NULL,
        logged_by TEXT NOT NULL,
        logged_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, log_id)
    )""",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_leveling_logs_run "
    "ON leveling_logs (tenant_id, project_id, calculation_run_identity)",
    "CREATE INDEX IF NOT EXISTS ix_leveling_logs_recent "
    "ON leveling_logs (tenant_id, project_id, logged_at, log_id)",
    "CREATE INDEX IF NOT EXISTS ix_leveling_logs_verdict "
    "ON leveling_logs (tenant_id, project_id, verdict)",
)


class PostgresLevelingLogStore(LevelingLogStore):
    """The immutable leveling register on the deployment's PostgreSQL connection.

    Same rules, same columns, one different engine: the run identity is unique, so a
    resubmitted run replays, different content for one run is refused as
    ``LEVELING_LOG_RUN_CONFLICT``, and there is still no update or delete path --
    G57535-02 Ch.6 makes the log the output of a run, so rewriting it on any engine
    would destroy the claim it makes. Writes join the request transaction through
    :func:`~construction_pm.register_transaction.transaction_scope` rather than
    issuing SQLite's ``BEGIN IMMEDIATE``, and the relations arrive with
    ``deployment/migrations.py`` step 50 instead of from route composition.
    """

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        """Create the register, statement by statement and idempotently."""

        for statement in _PG_SCHEMA:
            self.connection.execute(statement)

    # -- writes -----------------------------------------------------------
    def insert(
        self,
        log: LevelingLog,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        now: datetime,
    ) -> tuple[LevelingLog, bool]:
        log.validate()
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        stamp = now.isoformat()
        document = json.dumps(
            log.as_document(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        digest = _sha(log.canonical())
        with self._transaction():
            existing = self.connection.execute(
                "SELECT document_json, logged_at, canonical_sha256 FROM leveling_logs"
                " WHERE tenant_id = %s AND project_id = %s AND calculation_run_identity = %s",
                (tenant_id, project_id, log.run.calculation_run_identity),
            ).fetchone()
            if existing is not None:
                if str(existing[2]) == digest:
                    return self._decode(existing[0], existing[1]), False
                raise LevelingLogError(
                    "LEVELING_LOG_RUN_CONFLICT",
                    log.run.calculation_run_identity,
                    status=409,
                )
            clash = self.connection.execute(
                "SELECT canonical_sha256 FROM leveling_logs"
                " WHERE tenant_id = %s AND project_id = %s AND log_id = %s",
                (tenant_id, project_id, log.log_id),
            ).fetchone()
            if clash is not None:
                raise LevelingLogError("LEVELING_LOG_ID_TAKEN", log.log_id, status=409)
            self.connection.execute(
                "INSERT INTO leveling_logs (tenant_id, project_id, log_id, snapshot_id,"
                " calculation_identity, calculation_run_identity, project_revision, mode, verdict,"
                " conflict_count, moved_activity_count, deferred_activity_count, document_json,"
                " canonical_sha256, logged_by, logged_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    project_id,
                    log.log_id,
                    log.run.snapshot_id,
                    log.run.calculation_identity,
                    log.run.calculation_run_identity,
                    log.run.project_revision,
                    log.run.mode,
                    log.feasibility.verdict,
                    log.feasibility.conflict_count,
                    log.feasibility.moved_activity_count,
                    log.feasibility.deferred_activity_count,
                    document,
                    digest,
                    actor_user_id,
                    stamp,
                ),
            )
            return log_from_payload(json.loads(document), log_id=log.log_id, logged_at=stamp), True

    # -- reads ------------------------------------------------------------
    def get(self, *, tenant_id: str, project_id: str, log_id: str) -> tuple[LevelingLog, str]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        row = self.connection.execute(
            "SELECT document_json, logged_at FROM leveling_logs"
            " WHERE tenant_id = %s AND project_id = %s AND log_id = %s",
            (tenant_id, project_id, log_id),
        ).fetchone()
        if row is None:
            raise LevelingLogError("LEVELING_LOG_NOT_FOUND", log_id, status=404)
        return self._decode(row[0], row[1]), str(row[1])

    def find_by_run(
        self, *, tenant_id: str, project_id: str, calculation_run_identity: str
    ) -> tuple[LevelingLog, str] | None:
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        row = self.connection.execute(
            "SELECT document_json, logged_at FROM leveling_logs"
            " WHERE tenant_id = %s AND project_id = %s AND calculation_run_identity = %s",
            (tenant_id, project_id, calculation_run_identity),
        ).fetchone()
        return (self._decode(row[0], row[1]), str(row[1])) if row is not None else None

    def list_logs(
        self,
        *,
        tenant_id: str,
        project_id: str,
        verdict: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[tuple[LevelingLog, str], ...]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise LevelingLogError("LEVELING_LOG_LIMIT", repr(limit))
        if limit > LIST_LIMIT_MAX:
            raise LevelingLogError("LEVELING_LOG_LIMIT", f"{limit}>{LIST_LIMIT_MAX}")
        sql = (
            "SELECT document_json, logged_at FROM leveling_logs"
            " WHERE tenant_id = %s AND project_id = %s"
        )
        params: list[Any] = [tenant_id, project_id]
        if verdict is not None:
            sql += " AND verdict = %s"
            params.append(verdict)
        sql += " ORDER BY logged_at DESC, log_id DESC LIMIT %s"
        params.append(limit)
        rows = self.connection.execute(sql, params).fetchall()
        return tuple((self._decode(row[0], row[1]), str(row[1])) for row in rows)

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def _require_scope(*, tenant_id: str, project_id: str) -> None:
        if not tenant_id or not project_id:
            raise LevelingLogError("LEVELING_LOG_SCOPE_REQUIRED", project_id or tenant_id, status=403)

    def _decode(self, document: Any, logged_at: Any) -> LevelingLog:
        payload = json.loads(str(document))
        return log_from_payload(
            payload,
            log_id=str(payload["log_id"]),
            logged_at=str(logged_at) if logged_at else None,
        )

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with transaction_scope(self.connection):
            yield


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


__all__ = [
    "DEFAULT_LIST_LIMIT",
    "LIST_LIMIT_MAX",
    "LEVELING_LOG_CONTRACT",
    "PostgresLevelingLogStore",
    "LevelingLogStore",
    "SQLiteLevelingLogStore",
]
