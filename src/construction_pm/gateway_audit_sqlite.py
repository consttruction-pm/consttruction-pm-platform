"""The SQLite twin of ``PostgresAIGatewayStore``: audit trail and write journal.

``PostgresAIGatewayStore`` was the only durable audit sink in the platform, so a
Gateway started against SQLite previously had either an in-memory sink (events
lost with the process) or none at all. It was also the only
:class:`~construction_pm.ai_gateway.GatewayInvocationJournal`, which is the other
half of what the STDIO connector was missing: without a journal the Gateway
refuses every capability whose contract carries a side effect, so a connector
session could list the form tools and then never run one.

The tables have the same names and columns as the Postgres ones, so a deployment
moves between the two without a schema translation. Audit writes are inserts
only, and SQLite triggers refuse UPDATE and DELETE: an operator with the file
cannot quietly rewrite what the Gateway recorded about them.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import uuid4

from .ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    GatewayAuditSink,
    GatewayPrincipal,
)
from .ai_gateway_persistence import _decode_json, _json_object, _scope_fingerprint


AUDIT_TABLE = "ai_gateway_audit_event"
IDEMPOTENCY_TABLE = "ai_gateway_invocation_idempotency"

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
    # Same name, columns and primary key as the Postgres journal, so one
    # journalling rule reads the same off either database.
    f"""
    CREATE TABLE IF NOT EXISTS {IDEMPOTENCY_TABLE} (
        tenant_id TEXT NOT NULL,
        organization_id TEXT,
        workspace_id TEXT,
        project_id TEXT,
        object_id TEXT,
        revision_id TEXT,
        subject_id TEXT NOT NULL,
        capability_id TEXT NOT NULL,
        version TEXT NOT NULL,
        idempotency_key TEXT NOT NULL,
        scope_sha256 TEXT NOT NULL,
        request_sha256 TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('started','succeeded')),
        response_json TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, subject_id, capability_id, version, scope_sha256, idempotency_key),
        CHECK ((status = 'started' AND response_json IS NULL) OR
               (status = 'succeeded' AND response_json IS NOT NULL))
    )
    """,
)


class SQLiteGatewayAuditSink(GatewayAuditSink):
    """Durable gateway audit and write-idempotency journal on a SQLite connection."""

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

        ``rowid`` breaks a timestamp tie because it is the one column that records what actually
        happened: the table is append-only (the ``_no_update`` and ``_no_delete`` triggers refuse
        either), so rowid order *is* insertion order, and two events written inside one clock tick come
        back in the order they were written. ``audit_id`` cannot promise that -- it carries a
        :func:`uuid.uuid4` hex, so a tie used to be resolved by luck. The tie is not rare: the clock
        behind :meth:`record` is coarse enough on Windows that a journal's
        ``invocation_started``/``invocation_succeeded``/``invocation_replayed`` trio can share one
        ``happened_at``, and a caller reading its own write back then saw the replay first.

        The signature and the null-safe scope match
        :meth:`construction_pm.ai_gateway_persistence.PostgresAIGatewayStore.read_audit`,
        so a deployment that moves between the two backends asks the same question
        and gets the same rows. ``organization_id=None`` therefore means "an event
        recorded outside any organization", not "any organization". The Postgres twin
        still tie-breaks on ``audit_id``: there is no serial column in that table to
        order by, and adding one is a migration rather than a contract fix.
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
            ORDER BY happened_at, rowid LIMIT ?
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

    # -- write idempotency journal ----------------------------------------
    def begin_invocation(
        self,
        principal: GatewayPrincipal,
        contract: CapabilityContract,
        *,
        idempotency_key: str,
        payload: Mapping[str, object],
        occurred_at: datetime | None = None,
    ) -> dict[str, object] | None:
        """Claim a write invocation, answering exactly as the Postgres journal does.

        ``None`` means this caller owns a fresh claim, a dict is a verified replay
        of a completed one, and a claim left ``started`` by a crashed call is never
        executed a second time. Nothing here commits: a write capability's claim and
        its canonical effect belong in the caller's transaction.
        """

        principal.validate()
        if contract.side_effect == "none":
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_NOT_REQUIRED_FOR_READ")
        if (
            not isinstance(idempotency_key, str)
            or not idempotency_key.strip()
            or len(idempotency_key) > 200
        ):
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_INVALID")
        clean_payload = _json_object(payload, "GATEWAY_INPUT_INVALID")
        fingerprint = hashlib.sha256(
            json.dumps(
                clean_payload, ensure_ascii=False, sort_keys=True,
                separators=(",", ":"), allow_nan=False,
            ).encode("utf-8")
        ).hexdigest()
        scope = _scope_fingerprint(principal)
        when = _aware(occurred_at)
        claim = self.connection.execute(
            f"""
            INSERT INTO {IDEMPOTENCY_TABLE}
                (tenant_id,organization_id,workspace_id,project_id,object_id,revision_id,
                 subject_id,capability_id,version,idempotency_key,scope_sha256,
                 request_sha256,status,response_json,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'started',NULL,?,?)
            ON CONFLICT (tenant_id, subject_id, capability_id, version, scope_sha256,
                         idempotency_key) DO NOTHING
            """,
            (
                principal.tenant_id,
                principal.organization_id,
                principal.workspace_id,
                principal.project_id,
                principal.object_id,
                principal.revision_id,
                principal.subject_id,
                contract.capability_id,
                contract.version,
                idempotency_key,
                scope,
                fingerprint,
                when,
                when,
            ),
        )
        row = self._claim_row(principal, contract, scope=scope, idempotency_key=idempotency_key)
        if row is None:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_READBACK_FAILED")
        if str(row[0]) != fingerprint:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_INPUT")
        if str(row[1]) == "succeeded":
            return _decode_json(row[2], "GATEWAY_IDEMPOTENCY_RESULT_INVALID")
        if str(row[1]) == "started":
            if claim.rowcount == 1:
                return None
            raise AIGatewayError("GATEWAY_INVOCATION_IN_PROGRESS")
        raise AIGatewayError("GATEWAY_INVOCATION_STATE_INVALID")

    def complete_invocation(
        self,
        principal: GatewayPrincipal,
        contract: CapabilityContract,
        *,
        idempotency_key: str,
        response: Mapping[str, object],
        occurred_at: datetime | None = None,
    ) -> dict[str, object]:
        principal.validate()
        contract.validate()
        if (
            not isinstance(idempotency_key, str)
            or not idempotency_key.strip()
            or len(idempotency_key) > 200
        ):
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_INVALID")
        clean_response = _json_object(response, "GATEWAY_OUTPUT_INVALID")
        when = _aware(occurred_at)
        encoded = json.dumps(
            clean_response, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        scope = _scope_fingerprint(principal)
        updated = self.connection.execute(
            f"""
            UPDATE {IDEMPOTENCY_TABLE}
            SET status='succeeded', response_json=?, updated_at=?
            WHERE tenant_id=? AND subject_id=? AND capability_id=? AND version=?
              AND scope_sha256=? AND idempotency_key=? AND status='started'
            """,
            (
                encoded,
                when,
                principal.tenant_id,
                principal.subject_id,
                contract.capability_id,
                contract.version,
                scope,
                idempotency_key,
            ),
        )
        if updated.rowcount != 1:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_COMPLETION_CONFLICT")
        row = self._claim_row(principal, contract, scope=scope, idempotency_key=idempotency_key)
        if row is None or str(row[1]) != "succeeded":
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_READBACK_FAILED")
        return _decode_json(row[2], "GATEWAY_IDEMPOTENCY_RESULT_INVALID")

    def _claim_row(
        self,
        principal: GatewayPrincipal,
        contract: CapabilityContract,
        *,
        scope: str,
        idempotency_key: str,
    ):
        return self.connection.execute(
            f"""
            SELECT request_sha256, status, response_json FROM {IDEMPOTENCY_TABLE}
            WHERE tenant_id=? AND subject_id=? AND capability_id=? AND version=?
              AND scope_sha256=? AND idempotency_key=?
            """,
            (
                principal.tenant_id,
                principal.subject_id,
                contract.capability_id,
                contract.version,
                scope,
                idempotency_key,
            ),
        ).fetchone()


def _aware(occurred_at: datetime | None) -> str:
    """The journal stores an aware instant, or it stores nothing."""

    when = occurred_at or datetime.now(timezone.utc)
    if when.tzinfo is None or when.utcoffset() is None:
        raise AIGatewayError("GATEWAY_TIMESTAMP_MUST_BE_AWARE")
    return when.astimezone(timezone.utc).isoformat()


__all__ = ["AUDIT_TABLE", "IDEMPOTENCY_TABLE", "SQLiteGatewayAuditSink"]
