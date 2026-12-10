"""Stored previews, immutable runs and single-use tokens for Global Change.

The contract this module serves is
``docs/workspace/architecture/p6-global-change-contract-request.md``
(``p6-global-change-api.v1``). Two rules drive the whole schema:

* A preview is a *server-computed* result bound to a canonical plan hash, the
  project revision, the actor and an expiry. Apply may only execute a stored
  preview; the client can never substitute a plan at apply time.
* A run is immutable. It is never updated or deleted, and its per-activity
  before/after entries are the supported restore path (V26 has no bulk undo).

``SQLiteGlobalChangeStore`` deliberately shares one connection with the activity
repository so that apply can write activities and their audit rows inside the
same transaction.

``PostgresGlobalChangeStore`` is that contract on the deployment's request-scoped
connection. It adds no rule of its own: every statement differs from its SQLite
twin only in placeholder style, column type and the way a transaction is entered,
which is what :func:`transaction_scope` exists to express.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterator, Mapping, Protocol


CONTRACT_VERSION = "p6-global-change-api.v1"
DEFAULT_PREVIEW_TTL_SECONDS = 15 * 60


class GlobalChangePersistenceError(ValueError):
    """Raised when a stored preview or run violates its contract."""


class GlobalChangePreviewUnknown(GlobalChangePersistenceError):
    """The presented token was never issued for this scope."""


class GlobalChangePreviewExpired(GlobalChangePersistenceError):
    """The token outlived its expiry; nothing may be applied."""


class GlobalChangePreviewAlreadyApplied(GlobalChangePersistenceError):
    """A single-use token was presented a second time."""


class GlobalChangeIdempotencyReuse(GlobalChangePersistenceError):
    """An idempotency key was reused for different content."""


class GlobalChangeRunUnknown(GlobalChangePersistenceError):
    """No run exists with that identifier in this scope."""


def canonical_json(payload: Mapping[str, Any]) -> str:
    """Stable serialization used for the plan hash a token is bound to."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def plan_fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def new_preview_token() -> str:
    return secrets.token_urlsafe(24)


@dataclass(frozen=True)
class StoredPreview:
    tenant_id: str
    project_id: str
    token: str
    plan_sha256: str
    plan_json: str
    actor_id: str
    project_revision: int
    matched_count: int
    unchanged_count: int
    affected_count: int
    rows_json: str
    truncated: bool
    unsupported_json: str
    created_at: datetime
    expires_at: datetime
    state: str  # open | applied

    def as_dict(self) -> dict[str, object]:
        return {
            "contract_version": CONTRACT_VERSION,
            "token": self.token,
            "plan_sha256": self.plan_sha256,
            "project_revision": self.project_revision,
            "matched_count": self.matched_count,
            "unchanged_count": self.unchanged_count,
            "affected_count": self.affected_count,
            "truncated": self.truncated,
            "expires_at": self.expires_at.isoformat(),
            "state": self.state,
        }


@dataclass(frozen=True)
class GlobalChangeRunEntry:
    activity_id: str
    before: Mapping[str, str | None]
    after: Mapping[str, str | None]
    previous_record_revision: int
    new_record_revision: int

    def as_dict(self) -> dict[str, object]:
        return {
            "activity_id": self.activity_id,
            "before": dict(self.before),
            "after": dict(self.after),
            "previous_record_revision": self.previous_record_revision,
            "new_record_revision": self.new_record_revision,
        }


@dataclass(frozen=True)
class GlobalChangeRun:
    run_id: str
    tenant_id: str
    project_id: str
    status: str  # applied
    actor_id: str
    applied_at: datetime
    project_revision_before: int
    project_revision_after: int
    plan_sha256: str
    plan_json: str
    matched_count: int
    unchanged_count: int
    affected_count: int
    entries: tuple[GlobalChangeRunEntry, ...]
    idempotency_key: str | None

    def as_dict(self) -> dict[str, object]:
        return {
            "contract_version": CONTRACT_VERSION,
            "kind": "global_change_run",
            "run_id": self.run_id,
            "status": self.status,
            "actor": self.actor_id,
            "applied_at": self.applied_at.isoformat(),
            "project_revision_before": self.project_revision_before,
            "project_revision_after": self.project_revision_after,
            "plan_sha256": self.plan_sha256,
            "matched_count": self.matched_count,
            "unchanged_count": self.unchanged_count,
            "affected_count": self.affected_count,
            "entries": [entry.as_dict() for entry in self.entries],
        }


class GlobalChangeStore(Protocol):
    def save_preview(self, preview: StoredPreview) -> StoredPreview: ...

    def get_preview(self, tenant_id: str, project_id: str, token: str) -> StoredPreview: ...

    def mark_preview_applied(self, tenant_id: str, project_id: str, token: str, run_id: str) -> None: ...

    def save_run(self, run: GlobalChangeRun) -> GlobalChangeRun: ...

    def list_runs(self, tenant_id: str, project_id: str, limit: int = 50) -> tuple[GlobalChangeRun, ...]: ...

    def get_run(self, tenant_id: str, project_id: str, run_id: str) -> GlobalChangeRun: ...

    def find_by_idempotency_key(
        self, tenant_id: str, project_id: str, idempotency_key: str
    ) -> tuple[GlobalChangeRun, str] | None: ...

    def project_change_token(self, tenant_id: str, project_id: str) -> tuple[int, str] | None: ...

    def record_project_change_token(
        self, tenant_id: str, project_id: str, revision_after: int, run_id: str
    ) -> None: ...


class ProjectRevisionSource(Protocol):
    """Reads the authoritative project revision a preview must be bound to.

    ``activity_master`` and ``wbs_master`` carry ``project_revision`` per row and
    the per-activity write path does not advance it, so this reader reports the
    revision the stored rows actually hold rather than a synthetic counter.
    """

    def current(self, tenant_id: str, project_id: str) -> int: ...


class ActivityMasterProjectRevisionSource:
    """Project revision as stored on the authoritative Activity Master rows."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def current(self, tenant_id: str, project_id: str) -> int:
        rows = self.connection.execute(
            "SELECT DISTINCT project_revision FROM activity_master "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchall()
        revisions = {int(str(row[0])) for row in rows}
        if not revisions:
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_NO_PROJECT_ROWS")
        if len(revisions) > 1:
            # Mixed revisions mean the register is mid-publish; a bulk change
            # must not guess which one the operator meant to target.
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_PROJECT_REVISION_AMBIGUOUS")
        return revisions.pop()


def _iso(value: datetime) -> str:
    return value.isoformat()


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _bool(value: object) -> bool:
    return bool(value) if isinstance(value, bool) else str(value) in {"1", "true", "True"}


@contextmanager
def transaction_scope(connection: object) -> Iterator[None]:
    """Enter the transaction a write needs, in whichever dialect the connection speaks.

    One guarantee in three cases: a statement issued inside this scope is either
    fully applied or fully absent, and the scope never ends a transaction it did
    not open.

    * ``sqlite3.Connection`` -- the historical behavior, unchanged: if the caller is
      already inside a transaction (``GlobalChangeService.apply`` opened one) the
      scope does nothing; otherwise it opens ``BEGIN IMMEDIATE`` and commits, or
      rolls back and re-raises.
    * a psycopg connection, which includes the deployment's ``RequestConnection``
      proxy (it delegates every attribute to the pooled connection) -- psycopg 3.3
      exposes no ``in_transaction`` attribute, so the SQLite test cannot be reused
      here, and the request boundary already owns the transaction. psycopg's own
      ``transaction()`` is the missing primitive: a real ``BEGIN`` while the
      connection is idle, a ``SAVEPOINT`` when a request transaction is already
      open, so a rejected bulk change is discarded selectively instead of ending
      the request that carried it.
    * anything else is left alone. A connection this module does not understand
      must not be handed a ``BEGIN`` in a dialect it may not speak; the composition
      gate is what refuses such a repository instead.
    """

    if isinstance(connection, sqlite3.Connection):
        if connection.in_transaction:
            yield
            return
        connection.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            raise
        else:
            connection.commit()
        return

    open_transaction = getattr(connection, "transaction", None)
    if callable(open_transaction):
        with open_transaction():
            yield
        return

    yield


_PREVIEW_SELECT = (
    "tenant_id,project_id,token,plan_sha256,plan_json,actor_id,project_revision,"
    "matched_count,unchanged_count,affected_count,rows_json,truncated,unsupported_json,"
    "created_at,expires_at,state"
)


def _preview_from_row(row: tuple[object, ...]) -> StoredPreview:
    return StoredPreview(
        tenant_id=str(row[0]),
        project_id=str(row[1]),
        token=str(row[2]),
        plan_sha256=str(row[3]),
        plan_json=str(row[4]),
        actor_id=str(row[5]),
        project_revision=int(str(row[6])),
        matched_count=int(str(row[7])),
        unchanged_count=int(str(row[8])),
        affected_count=int(str(row[9])),
        rows_json=str(row[10]),
        truncated=_bool(row[11]),
        unsupported_json=str(row[12]),
        created_at=_parse_iso(str(row[13])),
        expires_at=_parse_iso(str(row[14])),
        state=str(row[15]),
    )


class SQLiteGlobalChangeStore:
    """SQLite implementation of :class:`GlobalChangeStore`."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        """Own the transaction only when the caller does not already own one.

        ``save_run``/``mark_preview_applied`` run inside the apply transaction
        opened by GlobalChangeService.apply(); committing there would make the
        "all rows or none" guarantee impossible. Writes issued outside such a
        transaction -- preview storage -- must be durable before returning, or a
        preview token would not survive the request that created it.

        The rule now lives in :func:`transaction_scope` so the PostgreSQL store can
        share it; for a ``sqlite3.Connection`` that function is this body.
        """

        with transaction_scope(self.connection):
            yield

    def initialize(self) -> None:
        schema_was_in_transaction = self.connection.in_transaction
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS global_change_preview (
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
                truncated INTEGER NOT NULL,
                unsupported_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                state TEXT NOT NULL,
                applied_run_id TEXT,
                PRIMARY KEY (tenant_id, project_id, token)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS global_change_run (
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
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS global_change_run_entry (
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
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS global_change_idempotency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                plan_sha256 TEXT NOT NULL,
                run_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, idempotency_key)
            )"""
        )
        # The contract allows an equivalent project-level change token where the
        # per-activity persistence path does not advance a project revision.
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS global_change_project_token (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                revision_after INTEGER NOT NULL,
                run_id TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id)
            )"""
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS global_change_run_order "
            "ON global_change_run (tenant_id, project_id, run_sequence DESC)"
        )
        # Schema setup must not commit a transaction owned by the caller.
        if not schema_was_in_transaction:
            self.connection.commit()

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
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    preview.tenant_id, preview.project_id, preview.token, preview.plan_sha256,
                    preview.plan_json, preview.actor_id, preview.project_revision,
                    preview.matched_count, preview.unchanged_count, preview.affected_count,
                    preview.rows_json, 1 if preview.truncated else 0, preview.unsupported_json,
                    _iso(preview.created_at), _iso(preview.expires_at), preview.state,
                ),
            )
        return preview

    def get_preview(self, tenant_id: str, project_id: str, token: str) -> StoredPreview:
        row = self.connection.execute(
            f"SELECT {_PREVIEW_SELECT} FROM global_change_preview "
            "WHERE tenant_id=? AND project_id=? AND token=?",
            (tenant_id, project_id, token),
        ).fetchone()
        if row is None:
            raise GlobalChangePreviewUnknown("GLOBAL_CHANGE_PREVIEW_UNKNOWN")
        return _preview_from_row(tuple(row))

    def mark_preview_applied(self, tenant_id: str, project_id: str, token: str, run_id: str) -> None:
        with self._transaction():
            cursor = self.connection.execute(
                "UPDATE global_change_preview SET state='applied', applied_run_id=? "
                "WHERE tenant_id=? AND project_id=? AND token=? AND state='open'",
                (run_id, tenant_id, project_id, token),
            )
            if getattr(cursor, "rowcount", 0) != 1:
                raise GlobalChangePreviewAlreadyApplied("GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED")

    # -- runs -------------------------------------------------------------
    def next_run_sequence(self, tenant_id: str, project_id: str) -> int:
        row = self.connection.execute(
            "SELECT COALESCE(MAX(run_sequence),0) FROM global_change_run "
            "WHERE tenant_id=? AND project_id=?",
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
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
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
                    "VALUES (?,?,?,?,?,?,?,?,?)",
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
                    "VALUES (?,?,?,?,?,?)",
                    (
                        stored.tenant_id, stored.project_id, stored.idempotency_key,
                        stored.plan_sha256, stored.run_id, _iso(stored.applied_at),
                    ),
                )
        return stored

    def _run_rows(self, tenant_id: str, project_id: str, where: str, params: tuple[object, ...]):
        return self.connection.execute(
            "SELECT run_id,status,actor_id,applied_at,project_revision_before,"
            f"project_revision_after,plan_sha256,plan_json,matched_count,unchanged_count,"
            f"affected_count,idempotency_key FROM global_change_run "
            f"WHERE tenant_id=? AND project_id=? AND {where} ORDER BY run_sequence DESC",
            (tenant_id, project_id, *params),
        ).fetchall()

    def _hydrate_run(self, tenant_id: str, project_id: str, row: tuple[object, ...]) -> GlobalChangeRun:
        run_id = str(row[0])
        entries: list[GlobalChangeRunEntry] = []
        for entry_row in self.connection.execute(
            "SELECT activity_id,before_json,after_json,previous_record_revision,"
            "new_record_revision FROM global_change_run_entry "
            "WHERE tenant_id=? AND project_id=? AND run_id=? ORDER BY entry_sequence",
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

    def list_runs(self, tenant_id: str, project_id: str, limit: int = 50) -> tuple[GlobalChangeRun, ...]:
        if limit < 1 or limit > 200:
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_RUN_LIMIT_INVALID")
        rows = self._run_rows(tenant_id, project_id, "1=1", ())[:limit]
        return tuple(self._hydrate_run(tenant_id, project_id, tuple(row)) for row in rows)

    def get_run(self, tenant_id: str, project_id: str, run_id: str) -> GlobalChangeRun:
        rows = self._run_rows(tenant_id, project_id, "run_id=?", (run_id,))
        if not rows:
            raise GlobalChangeRunUnknown("GLOBAL_CHANGE_RUN_NOT_FOUND")
        return self._hydrate_run(tenant_id, project_id, tuple(rows[0]))

    def find_by_idempotency_key(
        self, tenant_id: str, project_id: str, idempotency_key: str
    ) -> tuple[GlobalChangeRun, str] | None:
        row = self.connection.execute(
            "SELECT plan_sha256,run_id FROM global_change_idempotency "
            "WHERE tenant_id=? AND project_id=? AND idempotency_key=?",
            (tenant_id, project_id, idempotency_key),
        ).fetchone()
        if row is None:
            return None
        return self.get_run(tenant_id, project_id, str(row[1])), str(row[0])

    # -- project level change token --------------------------------------
    def project_change_token(self, tenant_id: str, project_id: str) -> tuple[int, str] | None:
        row = self.connection.execute(
            "SELECT revision_after,run_id FROM global_change_project_token "
            "WHERE tenant_id=? AND project_id=?",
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
                "(tenant_id,project_id,revision_after,run_id,recorded_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT(tenant_id,project_id) DO UPDATE SET revision_after=excluded.revision_after,"
                "run_id=excluded.run_id,recorded_at=excluded.recorded_at",
                (tenant_id, project_id, revision_after, run_id, _iso(datetime.utcnow())),
            )


class PostgresActivityMasterProjectRevisionSource:
    """The SQLite reader's twin: the revision stored on the authoritative rows.

    Same table, same two guards, ``%s`` instead of ``?``. ``GLOBAL_CHANGE_NO_PROJECT_ROWS``
    and ``GLOBAL_CHANGE_PROJECT_REVISION_AMBIGUOUS`` are the checks that stop a bulk
    change from guessing which half-published register it was meant to apply to, so a
    deployment must not get a weaker version of them.
    """

    def __init__(self, connection: object) -> None:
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


_PG_PREVIEW_INSERT = (
    "INSERT INTO global_change_preview "
    "(tenant_id,project_id,token,plan_sha256,plan_json,actor_id,project_revision,"
    "matched_count,unchanged_count,affected_count,rows_json,truncated,unsupported_json,"
    "created_at,expires_at,state) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
)

_PG_RUN_INSERT = (
    "INSERT INTO global_change_run "
    "(tenant_id,project_id,run_id,run_sequence,status,actor_id,applied_at,"
    "project_revision_before,project_revision_after,plan_sha256,plan_json,"
    "matched_count,unchanged_count,affected_count,idempotency_key) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
)

_PG_RUN_ENTRY_INSERT = (
    "INSERT INTO global_change_run_entry "
    "(tenant_id,project_id,run_id,activity_id,before_json,after_json,"
    "previous_record_revision,new_record_revision,entry_sequence) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"
)

_PG_IDEMPOTENCY_INSERT = (
    "INSERT INTO global_change_idempotency "
    "(tenant_id,project_id,idempotency_key,plan_sha256,run_id,created_at) "
    "VALUES (%s,%s,%s,%s,%s,%s)"
)

_PG_PROJECT_TOKEN_UPSERT = (
    "INSERT INTO global_change_project_token "
    "(tenant_id,project_id,revision_after,run_id,recorded_at) VALUES (%s,%s,%s,%s,%s) "
    "ON CONFLICT(tenant_id,project_id) DO UPDATE SET revision_after=EXCLUDED.revision_after,"
    "run_id=EXCLUDED.run_id,recorded_at=EXCLUDED.recorded_at"
)

# Dates are stored as the ISO-8601 text the contract serializes, in both engines. A
# TIMESTAMP column would make the Postgres reader hand back ``datetime`` objects where
# the SQLite reader hands back text, and ``_parse_iso``/``_bool`` exist precisely so the
# two dialects hydrate to the same ``StoredPreview``.
_PG_SCHEMA: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS global_change_preview (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        token TEXT NOT NULL,
        plan_sha256 TEXT NOT NULL,
        plan_json TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        project_revision BIGINT NOT NULL,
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
    )""",
    """CREATE TABLE IF NOT EXISTS global_change_run (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        run_sequence INTEGER NOT NULL,
        status TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        applied_at TEXT NOT NULL,
        project_revision_before BIGINT NOT NULL,
        project_revision_after BIGINT NOT NULL,
        plan_sha256 TEXT NOT NULL,
        plan_json TEXT NOT NULL,
        matched_count INTEGER NOT NULL,
        unchanged_count INTEGER NOT NULL,
        affected_count INTEGER NOT NULL,
        idempotency_key TEXT,
        PRIMARY KEY (tenant_id, project_id, run_id)
    )""",
    """CREATE TABLE IF NOT EXISTS global_change_run_entry (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        run_id TEXT NOT NULL,
        activity_id TEXT NOT NULL,
        before_json TEXT NOT NULL,
        after_json TEXT NOT NULL,
        previous_record_revision BIGINT NOT NULL,
        new_record_revision BIGINT NOT NULL,
        entry_sequence INTEGER NOT NULL,
        PRIMARY KEY (tenant_id, project_id, run_id, activity_id)
    )""",
    """CREATE TABLE IF NOT EXISTS global_change_idempotency (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        idempotency_key TEXT NOT NULL,
        plan_sha256 TEXT NOT NULL,
        run_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, idempotency_key)
    )""",
    """CREATE TABLE IF NOT EXISTS global_change_project_token (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        revision_after BIGINT NOT NULL,
        run_id TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id)
    )""",
    "CREATE INDEX IF NOT EXISTS global_change_run_order "
    "ON global_change_run (tenant_id, project_id, run_sequence DESC)",
)


class PostgresGlobalChangeStore:
    """PostgreSQL implementation of :class:`GlobalChangeStore`.

    The deployment hands repositories a request-scoped connection whose transaction
    the request boundary owns, so this store never commits or rolls back: it joins
    that transaction through :func:`transaction_scope` and leaves the durable commit
    to the boundary. Schema arrives through ``deployment/migrations.py`` (the step
    that calls :meth:`initialize`), not through route composition, because a boot may
    not issue DDL and the request connection is not even bound at that point.
    """

    def __init__(self, connection: object) -> None:
        self.connection = connection

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with transaction_scope(self.connection):
            yield

    def initialize(self) -> None:
        """Create the register. Statement by statement, idempotent, never ``executescript``.

        The caller owns the transaction: :func:`apply_migrations` says so explicitly,
        and a live connection used inside ``with psycopg.connect(...)`` commits on the
        way out. Issuing DDL here must therefore not end anything.
        """

        for statement in _PG_SCHEMA:
            self.connection.execute(statement)

    # -- previews ---------------------------------------------------------
    def save_preview(self, preview: StoredPreview) -> StoredPreview:
        if preview.state != "open":
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_PREVIEW_STATE_INVALID")
        with self._transaction():
            self.connection.execute(
                _PG_PREVIEW_INSERT,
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

    def mark_preview_applied(self, tenant_id: str, project_id: str, token: str, run_id: str) -> None:
        with self._transaction():
            cursor = self.connection.execute(
                "UPDATE global_change_preview SET state='applied', applied_run_id=%s "
                "WHERE tenant_id=%s AND project_id=%s AND token=%s AND state='open'",
                (run_id, tenant_id, project_id, token),
            )
            if getattr(cursor, "rowcount", 0) != 1:
                raise GlobalChangePreviewAlreadyApplied("GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED")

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
                _PG_RUN_INSERT,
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
                    _PG_RUN_ENTRY_INSERT,
                    (
                        stored.tenant_id, stored.project_id, stored.run_id, entry.activity_id,
                        canonical_json(dict(entry.before)), canonical_json(dict(entry.after)),
                        entry.previous_record_revision, entry.new_record_revision, index,
                    ),
                )
            if stored.idempotency_key:
                self.connection.execute(
                    _PG_IDEMPOTENCY_INSERT,
                    (
                        stored.tenant_id, stored.project_id, stored.idempotency_key,
                        stored.plan_sha256, stored.run_id, _iso(stored.applied_at),
                    ),
                )
        return stored

    def _run_rows(self, tenant_id: str, project_id: str, where: str, params: tuple[object, ...]):
        return self.connection.execute(
            "SELECT run_id,status,actor_id,applied_at,project_revision_before,"
            f"project_revision_after,plan_sha256,plan_json,matched_count,unchanged_count,"
            f"affected_count,idempotency_key FROM global_change_run "
            f"WHERE tenant_id=%s AND project_id=%s AND {where} ORDER BY run_sequence DESC",
            (tenant_id, project_id, *params),
        ).fetchall()

    def _hydrate_run(self, tenant_id: str, project_id: str, row: tuple[object, ...]) -> GlobalChangeRun:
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

    def list_runs(self, tenant_id: str, project_id: str, limit: int = 50) -> tuple[GlobalChangeRun, ...]:
        if limit < 1 or limit > 200:
            raise GlobalChangePersistenceError("GLOBAL_CHANGE_RUN_LIMIT_INVALID")
        rows = self._run_rows(tenant_id, project_id, "1=1", ())[:limit]
        return tuple(self._hydrate_run(tenant_id, project_id, tuple(row)) for row in rows)

    def get_run(self, tenant_id: str, project_id: str, run_id: str) -> GlobalChangeRun:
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
    def project_change_token(self, tenant_id: str, project_id: str) -> tuple[int, str] | None:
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
                _PG_PROJECT_TOKEN_UPSERT,
                (tenant_id, project_id, revision_after, run_id, _iso(datetime.utcnow())),
            )


__all__ = [
    "CONTRACT_VERSION",
    "DEFAULT_PREVIEW_TTL_SECONDS",
    "GlobalChangeIdempotencyReuse",
    "GlobalChangePersistenceError",
    "GlobalChangePreviewAlreadyApplied",
    "GlobalChangePreviewExpired",
    "GlobalChangePreviewUnknown",
    "GlobalChangeRun",
    "GlobalChangeRunEntry",
    "GlobalChangeRunUnknown",
    "GlobalChangeStore",
    "PostgresActivityMasterProjectRevisionSource",
    "PostgresGlobalChangeStore",
    "SQLiteGlobalChangeStore",
    "StoredPreview",
    "ActivityMasterProjectRevisionSource",
    "ProjectRevisionSource",
    "canonical_json",
    "new_preview_token",
    "plan_fingerprint",
    "transaction_scope",
]
