"""Append-only SQLite sink for Universal AI Gateway audit events.

``PostgresAIGatewayStore`` is the only durable audit sink in the platform, so a
Gateway started against SQLite previously had either an in-memory sink (events
lost with the process) or none at all. §12 requires every capability invocation
to be attributable after the fact, and §18 requires a read-back of that audit, so
the STDIO and Preview paths need a durable store that works on the same SQLite
file as the rest of the local platform.

The table has the same name and columns as the Postgres one, so a deployment moves
between the two without a schema translation. Writes are inserts only, and SQLite
triggers refuse UPDATE and DELETE: an operator with the file cannot quietly rewrite
what the Gateway recorded about them.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import uuid4

from .ai_gateway import GatewayAuditSink, GatewayPrincipal, AIGatewayError


AUDIT_TABLE = "ai_gateway_audit_event"

_DDL = (
    f"""
    CREATE TABLE IF NOT EXISTS {AUDIT_TABLE} (
        audit_id TEXT PRIMARY KEY,
        happened_at TEXT NOT NULL,
        tenant_id TEXT NOT NULL,
        organization_id TEXT,
        workspace_id TEXT,
        project_id TEXT,
        object_id TEXT,
        revision_id TEXT,
        subject_id TEXT NOT NULL,
        capability_id TEXT NOT NULL,
        version TEXT NOT NULL,
        event_type TEXT NOT NULL,
        metadata_json TEXT NOT NULL
    )
    """,
    f"""
    CREATE INDEX IF NOT EXISTS ai_gateway_audit_scope_idx
        ON {AUDIT_TABLE} (tenant_id, subject_id, capability_id, project_id, happened_at)
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS {AUDIT_TABLE}_no_update
        BEFORE UPDATE ON {AUDIT_TABLE}
    BEGIN SELECT RAISE(ABORT, 'ai_gateway_audit_event is append-only'); END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS {AUDIT_TABLE}_no_delete
        BEFORE DELETE ON {AUDIT_TABLE}
    BEGIN SELECT RAISE(ABORT, 'ai_gateway_audit_event is append-only'); END
    """,
)


class SQLiteGatewayAuditSink(GatewayAuditSink):
    """Durable, append-only gateway audit on a SQLite connection."""

    placeholder = "?"

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        for statement in _DDL:
            self.connection.execute(statement)
        self.connection.commit()

    def record(
        self,
        *,
        principal: GatewayPrincipal,
        capability_id: str,
        version: str,
        event_type: str,
        metadata: Mapping[str, object],
    ) -> None:
        principal.validate()
        if not isinstance(event_type, str) or not event_type.strip():
            raise AIGatewayError("GATEWAY_AUDIT_EVENT_INVALID")
        if not isinstance(metadata, Mapping):
            raise AIGatewayError("GATEWAY_AUDIT_METADATA_INVALID")
        try:
            # ``allow_nan`` off is the platform-wide convention: an audit row must
            # stay parseable by a strict JSON reader, so a non-finite number is
            # refused here rather than written as a token no other tool accepts.
            payload = json.dumps(
                dict(metadata), ensure_ascii=False, sort_keys=True,
                allow_nan=False, default=str,
            )
        except (TypeError, ValueError) as exc:
            raise AIGatewayError("GATEWAY_AUDIT_METADATA_INVALID") from exc
        self.connection.execute(
            f"""
            INSERT INTO {AUDIT_TABLE}
                (audit_id,happened_at,tenant_id,organization_id,workspace_id,project_id,
                 object_id,revision_id,subject_id,capability_id,version,event_type,metadata_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                f"gateway-audit-{uuid4().hex}",
                datetime.now(timezone.utc).isoformat(),
                principal.tenant_id,
                principal.organization_id,
                principal.workspace_id,
                principal.project_id,
                principal.object_id,
                principal.revision_id,
                principal.subject_id,
                capability_id,
                version,
                event_type,
                payload,
            ),
        )
        self.connection.commit()

    def read_audit(
        self,
        *,
        tenant_id: str,
        organization_id: str | None,
        subject_id: str,
        capability_id: str,
        project_id: str | None = None,
        limit: int = 100,
    ) -> tuple[dict[str, Any], ...]:
        """Read the recorded events back for one exact scope, oldest first.

        The signature and the null-safe scope match
        :meth:`construction_pm.ai_gateway_persistence.PostgresAIGatewayStore.read_audit`,
        so a deployment that moves between the two backends asks the same question
        and gets the same rows. ``organization_id=None`` therefore means "an event
        recorded outside any organization", not "any organization".
        """

        for name, value in (
            ("tenant_id", tenant_id),
            ("subject_id", subject_id),
            ("capability_id", capability_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise AIGatewayError("GATEWAY_AUDIT_SCOPE_INVALID")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AIGatewayError("GATEWAY_AUDIT_LIMIT_INVALID")
        rows = self.connection.execute(
            f"""
            SELECT audit_id,happened_at,version,event_type,metadata_json
            FROM {AUDIT_TABLE}
            WHERE tenant_id=? AND subject_id=? AND capability_id=?
              AND project_id IS NOT DISTINCT FROM ?
              AND organization_id IS NOT DISTINCT FROM ?
            ORDER BY happened_at, audit_id LIMIT ?
            """,
            (tenant_id, subject_id, capability_id, project_id, organization_id, limit),
        ).fetchall()
        return tuple(
            {
                "audit_id": str(row[0]),
                "happened_at": str(row[1]),
                "version": str(row[2]),
                "event_type": str(row[3]),
                "metadata": json.loads(row[4]),
            }
            for row in rows
        )


__all__ = ["AUDIT_TABLE", "SQLiteGatewayAuditSink"]
