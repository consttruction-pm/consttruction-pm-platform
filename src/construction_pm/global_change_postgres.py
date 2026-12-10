"""PostgreSQL implementation of the Global Change store.

Mirrors :class:`SQLiteGlobalChangeStore` behaviour on PostgreSQL: preview tokens
bound to a plan hash and project revision, single-use apply, immutable run
entries, and idempotency-key replay protection. The business rules live in
:class:`GlobalChangeService`; this module supplies only the PostgreSQL-specific
DDL and parameter binding.

Usage::

    store = PostgresGlobalChangeStore(connection)
    store.initialize()

The caller-owned ``psycopg`` connection is never closed by the store.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from .global_change_persistence import (
    CONTRACT_VERSION,
    GlobalChangePersistenceError,
    GlobalChangePreviewAlreadyApplied,
    GlobalChangePreviewUnknown,
    GlobalChangeRun,
    GlobalChangeRunEntry,
    GlobalChangeRunUnknown,
    GlobalChangeStore,
    ProjectRevisionSource,
    StoredPreview,
    _bool,
    _iso,
    _parse_iso,
    _preview_from_row,
    canonical_json,
)

try:  # pragma: no cover - exercised only when the driver is absent
    import psycopg
except ModuleNotFoundError:  # pragma: no cover
    psycopg = None  # type: ignore[assignment]


_PG_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS global_change_preview (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        token TEXT NOT NULL,
        plan_sha256 TEXT NOT NULL,
        plan_json TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        project_revision INTEGER NOT NULL,
        matched_count INTEGER NOT NULL,
        unchanged_count INTEGER NOT NULL,
        affected_count INTEGER NOT NULL,
        rows_json TEXT NOT NULL,
        truncated BOOLEAN NOT NULL,
        unsupported_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        state TEXT NOT NULL,
        applied_run_id TEXT,
        PRIMARY KEY (tenant_id, project_id, token)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS global_change_run (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        run_sequence INTEGER NOT NULL,
        status TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        applied_at TEXT NOT NULL,
        project_revision_before INTEGER NOT NULL,
        project_revision_after INTEGER NOT NULL,
        plan_sha256 TEXT NOT NULL,
        plan_json TEXT NOT NULL,
        matched_count INTEGER NOT NULL,
        unchanged_count INTEGER NOT NULL,
        affected_count INTEGER NOT NULL,
        idempotency_key TEXT,
        PRIMARY KEY (tenant_id, project_id, run_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS global_change_run_entry (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        activity_id TEXT NOT NULL,
        before_json TEXT NOT NULL,
        after_json TEXT NOT NULL,
        previous_record_revision INTEGER NOT NULL,
        new_record_revision INTEGER NOT NULL,
        entry_sequence INTEGER NOT NULL,
        PRIMARY KEY (tenant_id, project_id, run_id, activity_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS global_change_idempotency (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        idempotency_key TEXT NOT NULL,
        plan_sha256 TEXT NOT NULL,
        run_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, idempotency_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS global_change_project_token (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        revision_after INTEGER NOT NULL,
        run_id TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS global_change_run_order
        ON global_change_run (tenant_id, project_id, run_sequence DESC)
    """,
)


_PREVIEW_SELECT = (
    "tenant_id,project_id,token,plan_sha256,plan_json,actor_id,project_revision,"
    "matched_count,unchanged_count,affected_count,rows_json,truncated,unsupported_json,"
    "created_at,expires_at,state"
)


class PostgresGlobalChangeStore:
    """PostgreSQL-backed preview/run register for Global Change."""

    def __init__(self, connection: Any) -> None:
        if psycopg is None:
            raise GlobalChangePersistenceError("POSTGRES_DRIVER_UNAVAILABLE")
        self.connection = connection

    def initialize(self) -> None:
        with self._transaction():
            for statement in _PG_SCHEMA:
                self.connection.execute(statement)

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        caller_owns: bool = (
            self.connection.info.transaction_status != 0
            if hasattr(self.connection, "info")
            else False
        )
        if caller_owns:
            yield
            return
        with self.connection.transaction():
            yield

    # -- previews ---------------------------------------------------------
    def save_preview(self, preview: StoredPreview) -> StoredPreview:
        if preview.state != "open":
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_PREVIEW_STATE_INVALID")
        with self._transaction():
            self.connection.execute(
                "INSERT INTO global_change_preview "
                "(tenant_id,project_id,token,plan_sha256,plan_json,actor_id,project_revision,"
                "matched_count,unchanged_count,affected_count,rows_json,truncated,unsupported_json,"
                "created_at,expires_at,state) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    preview.tenant_id, preview.project_id, preview.token, preview.plan_sha256,
                    preview.plan_json, preview.actor_id, preview.project_revision,
                    preview.matched_count, preview.unchanged_count, preview.affected_count,
                    preview.rows_json, preview.truncated, preview.unsupported_json,
                    _iso(preview.created_at), _iso(preview.expires_at), preview.state,
                ),
            )
        return preview

    def get_preview(self, tenant_id: str, project_id: str, token: str) -> StoredPreview:
        row = self.connection.execute(
            f"SELECT {_PREVIEW_SELECT} FROM global_change_preview "
            "WHERE tenant_id=%s AND project_id=%s AND token=%s",
            (tenant_id, project_id, token),
        ).fetchone()
        if row is None:
            raise GlobalChangePreviewUnknown("GLOBAL_CHANGE_PREVIEW_UNKNOWN")
        return _preview_from_row(tuple(row))

    def mark_preview_applied(
        self, tenant_id: str, project_id: str, token: str, run_id: str
    ) -> None:
        with self._transaction():
            cursor = self.connection.execute(
                "UPDATE global_change_preview SET state='applied', applied_run_id=%s "
                "WHERE tenant_id=%s AND project_id=%s AND token=%s AND state='open'",
                (run_id, tenant_id, project_id, token),
            )
            if getattr(cursor, "rowcount", 0) != 1:
                raise GlobalChangePreviewAlreadyApplied(
                    "GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED"
                )

    # -- runs -------------------------------------------------------------
    def next_run_sequence(self, tenant_id: str, project_id: str) -> int:
        row = self.connection.execute(
            "SELECT COALESCE(MAX(run_sequence),0) FROM global_change_run "
            "WHERE tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        ).fetchone()
        return int(str(row[0])) + 1

    def save_run(self, run: GlobalChangeRun) -> GlobalChangeRun:
        sequence = self.next_run_sequence(run.tenant_id, run.project_id)
        stored = GlobalChangeRun(
            run_id=run.run_id if run.run_id else f"GCH-{sequence}",
            tenant_id=run.tenant_id,
            project_id=run.project_id,
            status=run.status,
            actor_id=run.actor_id,
            applied_at=run.applied_at,
            project_revision_before=run.project_revision_before,
            project_revision_after=run.project_revision_after,
            plan_sha256=run.plan_sha256,
            plan_json=run.plan_json,
            matched_count=run.matched_count,
            unchanged_count=run.unchanged_count,
            affected_count=run.affected_count,
            entries=run.entries,
            idempotency_key=run.idempotency_key,
        )
        with self._transaction():
            self.connection.execute(
                "INSERT INTO global_change_run "
                "(tenant_id,project_id,run_id,run_sequence,status,actor_id,applied_at,"
                "project_revision_before,project_revision_after,plan_sha256,plan_json,"
                "matched_count,unchanged_count,affected_count,idempotency_key) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    stored.tenant_id, stored.project_id, stored.run_id, sequence, stored.status,
                    stored.actor_id, _iso(stored.applied_at), stored.project_revision_before,
                    stored.project_revision_after, stored.plan_sha256, stored.plan_json,
                    stored.matched_count, stored.unchanged_count, stored.affected_count,
                    stored.idempotency_key,
                ),
            )
            for index, entry in enumerate(stored.entries):
                self.connection.execute(
                    "INSERT INTO global_change_run_entry "
                    "(tenant_id,project_id,run_id,activity_id,before_json,after_json,"
                    "previous_record_revision,new_record_revision,entry_sequence) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        stored.tenant_id, stored.project_id, stored.run_id, entry.activity_id,
                        canonical_json(dict(entry.before)), canonical_json(dict(entry.after)),
                        entry.previous_record_revision, entry.new_record_revision, index,
                    ),
                )
            if stored.idempotency_key:
                self.connection.execute(
                    "INSERT INTO global_change_idempotency "
                    "(tenant_id,project_id,idempotency_key,plan_sha256,run_id,created_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s)",
                    (
                        stored.tenant_id, stored.project_id, stored.idempotency_key,
                        stored.plan_sha256, stored.run_id, _iso(stored.applied_at),
                    ),
                )
        return stored

    def _run_rows(
        self, tenant_id: str, project_id: str, where: str, params: tuple[object, ...]
    ):
        return self.connection.execute(
            "SELECT run_id,status,actor_id,applied_at,project_revision_before,"
            "project_revision_after,plan_sha256,plan_json,matched_count,unchanged_count,"
            "affected_count,idempotency_key FROM global_change_run "
            f"WHERE tenant_id=%s AND project_id=%s AND {where} ORDER BY run_sequence DESC",
            (tenant_id, project_id, *params),
        ).fetchall()

    def _hydrate_run(
        self, tenant_id: str, project_id: str, row: tuple[object, ...]
    ) -> GlobalChangeRun:
        run_id = str(row[0])
        entries: list[GlobalChangeRunEntry] = []
        for entry_row in self.connection.execute(
            "SELECT activity_id,before_json,after_json,previous_record_revision,"
            "new_record_revision FROM global_change_run_entry "
            "WHERE tenant_id=%s AND project_id=%s AND run_id=%s ORDER BY entry_sequence",
            (tenant_id, project_id, run_id),
        ).fetchall():
            entries.append(
                GlobalChangeRunEntry(
                    activity_id=str(entry_row[0]),
                    before=json.loads(str(entry_row[1])),
                    after=json.loads(str(entry_row[2])),
                    previous_record_revision=int(str(entry_row[3])),
                    new_record_revision=int(str(entry_row[4])),
                )
            )
        idem = row[11]
        return GlobalChangeRun(
            run_id=run_id,
            tenant_id=tenant_id,
            project_id=project_id,
            status=str(row[1]),
            actor_id=str(row[2]),
            applied_at=_parse_iso(str(row[3])),
            project_revision_before=int(str(row[4])),
            project_revision_after=int(str(row[5])),
            plan_sha256=str(row[6]),
            plan_json=str(row[7]),
            matched_count=int(str(row[8])),
            unchanged_count=int(str(row[9])),
            affected_count=int(str(row[10])),
            entries=tuple(entries),
            idempotency_key=None if idem is None else str(idem),
        )

    def list_runs(
        self, tenant_id: str, project_id: str, limit: int = 50
    ) -> tuple[GlobalChangeRun, ...]:
        if limit < 1 or limit > 200:
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_RUN_LIMIT_INVALID")
        rows = self._run_rows(tenant_id, project_id, "1=1", ())[:limit]
        return tuple(
            self._hydrate_run(tenant_id, project_id, tuple(row)) for row in rows
        )

    def get_run(
        self, tenant_id: str, project_id: str, run_id: str
    ) -> GlobalChangeRun:
        rows = self._run_rows(tenant_id, project_id, "run_id=%s", (run_id,))
        if not rows:
            raise GlobalChangeRunUnknown("GLOBAL_CHANGE_RUN_NOT_FOUND")
        return self._hydrate_run(tenant_id, project_id, tuple(rows[0]))

    def find_by_idempotency_key(
        self, tenant_id: str, project_id: str, idempotency_key: str
    ) -> tuple[GlobalChangeRun, str] | None:
        row = self.connection.execute(
            "SELECT plan_sha256,run_id FROM global_change_idempotency "
            "WHERE tenant_id=%s AND project_id=%s AND idempotency_key=%s",
            (tenant_id, project_id, idempotency_key),
        ).fetchone()
        if row is None:
            return None
        return self.get_run(tenant_id, project_id, str(row[1])), str(row[0])

    # -- project level change token --------------------------------------
    def project_change_token(
        self, tenant_id: str, project_id: str
    ) -> tuple[int, str] | None:
        row = self.connection.execute(
            "SELECT revision_after,run_id FROM global_change_project_token "
            "WHERE tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return None
        return int(str(row[0])), str(row[1])

    def record_project_change_token(
        self, tenant_id: str, project_id: str, revision_after: int, run_id: str
    ) -> None:
        with self._transaction():
            self.connection.execute(
                "INSERT INTO global_change_project_token "
                "(tenant_id,project_id,revision_after,run_id,recorded_at) "
                "VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT(tenant_id,project_id) DO UPDATE SET "
                "revision_after=EXCLUDED.revision_after,"
                "run_id=EXCLUDED.run_id,recorded_at=EXCLUDED.recorded_at",
                (tenant_id, project_id, revision_after, run_id, _iso(datetime.utcnow())),
            )


class PostgresActivityMasterProjectRevisionSource:
    """Project revision as stored on the authoritative Activity Master rows (PostgreSQL)."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def current(self, tenant_id: str, project_id: str) -> int:
        rows = self.connection.execute(
            "SELECT DISTINCT project_revision FROM activity_master "
            "WHERE tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        ).fetchall()
        revisions = {int(str(row[0])) for row in rows}
        if not revisions:
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_NO_PROJECT_ROWS")
        if len(revisions) > 1:
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_PROJECT_REVISION_AMBIGUOUS")
        return revisions.pop()


__all__ = [
    "PostgresActivityMasterProjectRevisionSource",
    "PostgresGlobalChangeStore",
]
