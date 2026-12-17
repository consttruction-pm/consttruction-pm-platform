"""Append-only central audit log for durable project mutations.

Before this module the only write that recorded an event was the per-activity
progress history; project creation, activity create/update/delete and baseline
capture left no central trail. ``CentralAuditStore`` is a single immutable
register (``cubi_audit_event``) that the deployed runtime writes best-effort from
those mutations and exposes through ``GET /api/projects/{id}/audit`` (project
scope) and ``GET /api/audit`` (tenant-wide, platform owner only).

Audit recording is deliberately decoupled from the mutation transaction: a
recording failure is logged and never rolls back or fails the write it observes.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope


class CentralAuditError(ValueError):
    """Raised when the central audit register cannot be read or written."""


@dataclass(frozen=True)
class CentralAuditEvent:
    tenant_id: str
    actor_user_id: str
    action: str
    entity_kind: str
    project_id: str | None = None
    entity_id: str | None = None
    detail: Mapping[str, Any] = field(default_factory=dict)
    occurred_at: datetime | None = None
    audit_id: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "audit_id": self.audit_id,
            "tenant_id": self.tenant_id,
            "project_id": self.project_id,
            "actor_user_id": self.actor_user_id,
            "action": self.action,
            "entity_kind": self.entity_kind,
            "entity_id": self.entity_id,
            "detail": dict(self.detail),
            "occurred_at": (
                None if self.occurred_at is None else self.occurred_at.isoformat()
            ),
        }


class CentralAuditStore(Protocol):
    def initialize(self) -> None: ...
    def append(self, event: CentralAuditEvent) -> CentralAuditEvent: ...
    def list_events(
        self,
        tenant_id: str,
        *,
        project_id: str | None = None,
        limit: int = 50,
    ) -> tuple[CentralAuditEvent, ...]: ...


def _normalize_limit(limit: int) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int):
        return 50
    return max(1, min(500, limit))


_POSTGRES_DDL = (
    """CREATE TABLE IF NOT EXISTS cubi_audit_event (
        audit_id BIGSERIAL PRIMARY KEY,
        tenant_id TEXT NOT NULL,
        project_id TEXT,
        actor_user_id TEXT NOT NULL,
        action TEXT NOT NULL,
        entity_kind TEXT NOT NULL,
        entity_id TEXT,
        detail_json TEXT NOT NULL,
        occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )""",
    "CREATE INDEX IF NOT EXISTS idx_cubi_audit_tenant_time "
    "ON cubi_audit_event (tenant_id, occurred_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_cubi_audit_project_time "
    "ON cubi_audit_event (tenant_id, project_id, occurred_at DESC)",
    """CREATE OR REPLACE FUNCTION cubi_audit_event_reject_mutation()
    RETURNS trigger LANGUAGE plpgsql AS $cubi_audit$
    BEGIN
      RAISE EXCEPTION 'cubi_audit_event is append-only';
    END;
    $cubi_audit$""",
    "DROP TRIGGER IF EXISTS cubi_audit_event_append_only ON cubi_audit_event",
    """CREATE TRIGGER cubi_audit_event_append_only
    BEFORE UPDATE OR DELETE ON cubi_audit_event
    FOR EACH ROW EXECUTE FUNCTION cubi_audit_event_reject_mutation()""",
)


class PostgresCentralAuditStore:
    """PostgreSQL append-only central audit register."""

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        for statement in _POSTGRES_DDL:
            self.connection.execute(statement)

    def append(self, event: CentralAuditEvent) -> CentralAuditEvent:
        occurred_at = event.occurred_at or datetime.now(timezone.utc)
        # The recorder is best-effort: a failed insert must not poison the
        # request transaction that the observed mutation shares. A savepoint
        # keeps a failed audit statement from aborting the whole transaction.
        self.connection.execute("SAVEPOINT cubi_audit_append")
        try:
            row = self.connection.execute(
                "INSERT INTO cubi_audit_event "
                "(tenant_id, project_id, actor_user_id, action, entity_kind, "
                "entity_id, detail_json, occurred_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING audit_id",
                (
                    event.tenant_id,
                    event.project_id,
                    event.actor_user_id,
                    event.action,
                    event.entity_kind,
                    event.entity_id,
                    json.dumps(dict(event.detail), sort_keys=True, default=str),
                    occurred_at,
                ),
            ).fetchone()
        except Exception:
            self.connection.execute("ROLLBACK TO SAVEPOINT cubi_audit_append")
            raise
        else:
            self.connection.execute("RELEASE SAVEPOINT cubi_audit_append")
        audit_id = None if row is None else int(row[0])
        return CentralAuditEvent(
            tenant_id=event.tenant_id,
            actor_user_id=event.actor_user_id,
            action=event.action,
            entity_kind=event.entity_kind,
            project_id=event.project_id,
            entity_id=event.entity_id,
            detail=dict(event.detail),
            occurred_at=occurred_at,
            audit_id=audit_id,
        )

    def list_events(
        self,
        tenant_id: str,
        *,
        project_id: str | None = None,
        limit: int = 50,
    ) -> tuple[CentralAuditEvent, ...]:
        query = (
            "SELECT audit_id, tenant_id, project_id, actor_user_id, action, "
            "entity_kind, entity_id, detail_json, occurred_at FROM cubi_audit_event "
            "WHERE tenant_id=%s"
        )
        params: list[object] = [tenant_id]
        if project_id is not None:
            query += " AND project_id=%s"
            params.append(project_id)
        query += " ORDER BY occurred_at DESC, audit_id DESC LIMIT %s"
        params.append(_normalize_limit(limit))
        rows = self.connection.execute(query, tuple(params)).fetchall()
        return tuple(_event_from_row(row) for row in rows)


class SQLiteCentralAuditStore:
    """SQLite twin for focused tests and the local preview graph."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS cubi_audit_event (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                project_id TEXT,
                actor_user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_kind TEXT NOT NULL,
                entity_id TEXT,
                detail_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )"""
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_cubi_audit_tenant_time "
            "ON cubi_audit_event (tenant_id, occurred_at DESC)"
        )
        self.connection.commit()

    def initialize(self) -> None:  # schema is created on construction
        return None

    def append(self, event: CentralAuditEvent) -> CentralAuditEvent:
        occurred_at = event.occurred_at or datetime.now(timezone.utc)
        cursor = self.connection.execute(
            "INSERT INTO cubi_audit_event "
            "(tenant_id, project_id, actor_user_id, action, entity_kind, "
            "entity_id, detail_json, occurred_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                event.tenant_id,
                event.project_id,
                event.actor_user_id,
                event.action,
                event.entity_kind,
                event.entity_id,
                json.dumps(dict(event.detail), sort_keys=True, default=str),
                occurred_at.isoformat(),
            ),
        )
        self.connection.commit()
        return CentralAuditEvent(
            tenant_id=event.tenant_id,
            actor_user_id=event.actor_user_id,
            action=event.action,
            entity_kind=event.entity_kind,
            project_id=event.project_id,
            entity_id=event.entity_id,
            detail=dict(event.detail),
            occurred_at=occurred_at,
            audit_id=int(cursor.lastrowid),
        )

    def list_events(
        self,
        tenant_id: str,
        *,
        project_id: str | None = None,
        limit: int = 50,
    ) -> tuple[CentralAuditEvent, ...]:
        query = (
            "SELECT audit_id, tenant_id, project_id, actor_user_id, action, "
            "entity_kind, entity_id, detail_json, occurred_at FROM cubi_audit_event "
            "WHERE tenant_id=?"
        )
        params: list[object] = [tenant_id]
        if project_id is not None:
            query += " AND project_id=?"
            params.append(project_id)
        query += " ORDER BY occurred_at DESC, audit_id DESC LIMIT ?"
        params.append(_normalize_limit(limit))
        rows = self.connection.execute(query, tuple(params)).fetchall()
        return tuple(_event_from_row(row, sqlite=True) for row in rows)


class CentralAuditRecorder:
    """Best-effort writer: an audit failure never fails the observed mutation."""

    def __init__(self, store: CentralAuditStore) -> None:
        self._store = store

    def record(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_kind: str,
        entity_id: str | None = None,
        detail: Mapping[str, Any] | None = None,
    ) -> None:
        if not tenant_id or not actor_user_id or not action or not entity_kind:
            return
        try:
            self._store.append(
                CentralAuditEvent(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    actor_user_id=actor_user_id,
                    action=action,
                    entity_kind=entity_kind,
                    entity_id=entity_id,
                    detail=dict(detail or {}),
                )
            )
        except Exception as error:  # noqa: BLE001 - auditing must not break writes
            print(
                f"cubi: central audit write failed ({type(error).__name__})",
                file=sys.stderr,
            )


class CentralAuditAPI:
    """Read boundary over the central audit register."""

    def __init__(
        self,
        store: CentralAuditStore,
        authorization_policy: AuthorizationPolicy,
    ) -> None:
        self._store = store
        self._policy = authorization_policy

    def list_project(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
        limit: int = 50,
    ) -> tuple[dict[str, Any], ...]:
        scope.validate()
        auth_context.validate()
        if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
            raise AuthorizationError("CROSS_SCOPE_ACCESS")
        if not self._policy.is_allowed(auth_context, Permission.PROJECT_READ):
            raise AuthorizationError(
                f"authorization denied for permission={Permission.PROJECT_READ.value}"
            )
        return tuple(
            event.as_dict()
            for event in self._store.list_events(
                scope.tenant_id, project_id=scope.project_id, limit=limit
            )
        )

    def list_tenant(
        self, tenant_id: str, *, limit: int = 50
    ) -> tuple[dict[str, Any], ...]:
        if not tenant_id:
            raise CentralAuditError("TENANT_ID_REQUIRED")
        return tuple(
            event.as_dict()
            for event in self._store.list_events(tenant_id, limit=limit)
        )


def _event_from_row(row: Any, *, sqlite: bool = False) -> CentralAuditEvent:
    occurred_raw = row[8]
    if sqlite:
        try:
            occurred_at = datetime.fromisoformat(str(occurred_raw))
        except ValueError as exc:
            raise CentralAuditError("INVALID_AUDIT_TIMESTAMP") from exc
    else:
        occurred_at = occurred_raw
    try:
        detail = json.loads(str(row[7]))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise CentralAuditError("INVALID_AUDIT_DETAIL") from exc
    return CentralAuditEvent(
        audit_id=int(row[0]),
        tenant_id=str(row[1]),
        project_id=None if row[2] is None else str(row[2]),
        actor_user_id=str(row[3]),
        action=str(row[4]),
        entity_kind=str(row[5]),
        entity_id=None if row[6] is None else str(row[6]),
        detail=detail if isinstance(detail, dict) else {},
        occurred_at=occurred_at,
    )


__all__ = [
    "CentralAuditAPI",
    "CentralAuditError",
    "CentralAuditEvent",
    "CentralAuditRecorder",
    "CentralAuditStore",
    "PostgresCentralAuditStore",
    "SQLiteCentralAuditStore",
]
