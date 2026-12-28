"""PostgreSQL persistence for the internal AI capability gateway.

The gateway receives a connection owned by the application composition. It never
opens a connection or talks to Supabase directly. Callers own transactions; a
write-capability idempotency claim and its proposal result must be committed in
the same transaction as the canonical AIActionRuntime proposal creation.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping
from uuid import uuid4

from .ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    CapabilityExecutor,
    GatewayAuditSink,
    GatewayPrincipal,
)


def _json_value(value: object, code: str) -> object:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise AIGatewayError(code) from exc


def _json_object(value: object, code: str) -> dict[str, object]:
    result = _json_value(value, code)
    if not isinstance(result, dict):
        raise AIGatewayError(code)
    return result


def _decode_json(value: object, code: str) -> dict[str, object]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise AIGatewayError(code) from exc
    return _json_object(value, code)


def _contract_data(contract: CapabilityContract) -> dict[str, object]:
    contract.validate()
    return {
        "capability_id": contract.capability_id,
        "version": contract.version,
        "title": contract.title,
        "description": contract.description,
        "permission": contract.permission,
        "scope": contract.scope,
        "service_binding": contract.service_binding,
        "side_effect": contract.side_effect,
        "approval_mode": contract.approval_mode,
        "idempotent": contract.idempotent,
        "revision_required": contract.revision_required,
        "input_schema": _json_object(contract.input_schema, "GATEWAY_INPUT_SCHEMA_INVALID"),
        "output_schema": (
            None
            if contract.output_schema is None
            else _json_object(contract.output_schema, "GATEWAY_OUTPUT_SCHEMA_INVALID")
        ),
        "supported_hosts": list(contract.supported_hosts),
        "units": None if contract.units is None else _json_object(contract.units, "GATEWAY_UNITS_INVALID"),
        "date_semantics": contract.date_semantics,
    }


def _scope_fingerprint(principal: GatewayPrincipal) -> str:
    scope = {
        "tenant_id": principal.tenant_id,
        "organization_id": principal.organization_id,
        "workspace_id": principal.workspace_id,
        "project_id": principal.project_id,
        "object_id": principal.object_id,
        "revision_id": principal.revision_id,
    }
    encoded = json.dumps(scope, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


class PostgresAIGatewayStore(GatewayAuditSink):
    """Durable capability catalogue, invocation idempotency and append-only audit."""

    placeholder = "%s"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        statements = (
            """
            CREATE TABLE IF NOT EXISTS ai_gateway_capability_registry (
                capability_id TEXT NOT NULL,
                version TEXT NOT NULL,
                contract_json JSONB NOT NULL,
                enabled BOOLEAN NOT NULL DEFAULT TRUE,
                published_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL,
                PRIMARY KEY (capability_id, version),
                CHECK (jsonb_typeof(contract_json) = 'object')
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS ai_gateway_invocation_idempotency (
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
                response_json JSONB,
                created_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL,
                PRIMARY KEY (tenant_id, subject_id, capability_id, version, scope_sha256, idempotency_key),
                CHECK ((status = 'started' AND response_json IS NULL) OR
                       (status = 'succeeded' AND response_json IS NOT NULL))
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS ai_gateway_audit_event (
                audit_id TEXT PRIMARY KEY,
                happened_at TIMESTAMPTZ NOT NULL,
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
                metadata_json JSONB NOT NULL,
                CHECK (jsonb_typeof(metadata_json) = 'object')
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS ai_gateway_audit_scope_idx
            ON ai_gateway_audit_event
                (tenant_id, organization_id, project_id, subject_id, capability_id, happened_at DESC)
            """,
        )
        for statement in statements:
            self.connection.execute(statement)
        self.connection.execute(
            """
            CREATE OR REPLACE FUNCTION cubi_ai_gateway_audit_immutable()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'AI_GATEWAY_AUDIT_APPEND_ONLY';
            END;
            $$
            """
        )
        self.connection.execute(
            "DROP TRIGGER IF EXISTS ai_gateway_audit_immutable ON ai_gateway_audit_event"
        )
        self.connection.execute(
            """
            CREATE TRIGGER ai_gateway_audit_immutable
            BEFORE UPDATE OR DELETE ON ai_gateway_audit_event
            FOR EACH ROW EXECUTE FUNCTION cubi_ai_gateway_audit_immutable()
            """
        )

    def publish(
        self, contract: CapabilityContract, *, occurred_at: datetime | None = None,
    ) -> CapabilityContract:
        contract.validate()
        when = occurred_at or datetime.now(timezone.utc)
        if when.tzinfo is None or when.utcoffset() is None:
            raise AIGatewayError("GATEWAY_TIMESTAMP_MUST_BE_AWARE")
        data = _contract_data(contract)
        encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        self.connection.execute(
            """
            INSERT INTO ai_gateway_capability_registry
                (capability_id, version, contract_json, enabled, published_at, updated_at)
            VALUES (%s, %s, %s::jsonb, %s, %s, %s)
            ON CONFLICT (capability_id, version) DO NOTHING
            """,
            (contract.capability_id, contract.version, encoded, contract.enabled, when, when),
        )
        row = self.connection.execute(
            """
            SELECT contract_json, enabled FROM ai_gateway_capability_registry
            WHERE capability_id=%s AND version=%s
            """,
            (contract.capability_id, contract.version),
        ).fetchone()
        if row is None:
            raise AIGatewayError("GATEWAY_REGISTRY_PUBLISH_READBACK_FAILED")
        stored = _decode_json(row[0], "GATEWAY_STORED_CONTRACT_INVALID")
        if stored != data:
            raise AIGatewayError("GATEWAY_CAPABILITY_VERSION_IMMUTABLE")
        return contract

    @staticmethod
    def _contract_from_row(raw: object, enabled: object) -> CapabilityContract:
        data = _decode_json(raw, "GATEWAY_STORED_CONTRACT_INVALID")
        data["enabled"] = bool(enabled)
        data["supported_hosts"] = tuple(data.get("supported_hosts", ()))
        return CapabilityContract(**data)

    def get_contract(self, capability_id: str, version: str) -> CapabilityContract:
        row = self.connection.execute(
            """
            SELECT contract_json, enabled FROM ai_gateway_capability_registry
            WHERE capability_id=%s AND version=%s
            """,
            (capability_id, version),
        ).fetchone()
        if row is None:
            raise AIGatewayError("GATEWAY_CAPABILITY_NOT_FOUND")
        return self._contract_from_row(row[0], row[1])

    def list_enabled(self, *, host: str | None = None) -> tuple[CapabilityContract, ...]:
        if host is not None and (
            not isinstance(host, str) or not host or len(host) > 32
        ):
            raise AIGatewayError("GATEWAY_HOST_INVALID")
        rows = self.connection.execute(
            """
            SELECT contract_json, enabled FROM ai_gateway_capability_registry
            WHERE enabled=TRUE ORDER BY capability_id, version
            """
        ).fetchall()
        contracts = []
        for raw, enabled in rows:
            contract = self._contract_from_row(raw, enabled)
            if host is None or host in contract.supported_hosts:
                contracts.append(contract)
        return tuple(contracts)

    def set_enabled(
        self, capability_id: str, version: str, enabled: bool, *,
        occurred_at: datetime | None = None,
    ) -> bool:
        if not isinstance(enabled, bool):
            raise AIGatewayError("GATEWAY_CAPABILITY_STATE_INVALID")
        when = occurred_at or datetime.now(timezone.utc)
        if when.tzinfo is None or when.utcoffset() is None:
            raise AIGatewayError("GATEWAY_TIMESTAMP_MUST_BE_AWARE")
        cursor = self.connection.execute(
            """
            UPDATE ai_gateway_capability_registry
            SET enabled=%s, updated_at=%s
            WHERE capability_id=%s AND version=%s
            """,
            (enabled, when, capability_id, version),
        )
        return cursor.rowcount == 1

    def begin_invocation(
        self, principal: GatewayPrincipal, contract: CapabilityContract, *,
        idempotency_key: str, payload: Mapping[str, object],
        occurred_at: datetime | None = None,
    ) -> dict[str, object] | None:
        """Claim a write invocation; caller must complete it in the same DB transaction.

        None means this transaction owns a new claim. A dict is a verified replay
        result. An unfinished committed claim is never executed again.
        """
        principal.validate()
        if contract.side_effect == "none":
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_NOT_REQUIRED_FOR_READ")
        if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 200:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_INVALID")
        clean_payload = _json_object(payload, "GATEWAY_INPUT_INVALID")
        fingerprint = hashlib.sha256(
            json.dumps(clean_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest()
        scope_fingerprint = _scope_fingerprint(principal)
        when = occurred_at or datetime.now(timezone.utc)
        if when.tzinfo is None or when.utcoffset() is None:
            raise AIGatewayError("GATEWAY_TIMESTAMP_MUST_BE_AWARE")
        insert_cursor = self.connection.execute(
            """
            INSERT INTO ai_gateway_invocation_idempotency
                (tenant_id, organization_id, workspace_id, project_id, object_id, revision_id,
                 subject_id, capability_id, version, scope_sha256, idempotency_key,
                 request_sha256, status, response_json, created_at, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'started',NULL,%s,%s)
            ON CONFLICT (tenant_id, subject_id, capability_id, version, scope_sha256, idempotency_key)
            DO NOTHING
            """,
            (principal.tenant_id, principal.organization_id, principal.workspace_id,
             principal.project_id, principal.object_id, principal.revision_id,
             principal.subject_id, contract.capability_id, contract.version,
             scope_fingerprint, idempotency_key, fingerprint, when, when),
        )
        row = self.connection.execute(
            """
            SELECT request_sha256, status, response_json
            FROM ai_gateway_invocation_idempotency
            WHERE tenant_id=%s AND subject_id=%s AND capability_id=%s
              AND version=%s AND scope_sha256=%s AND idempotency_key=%s
            FOR UPDATE
            """,
            (principal.tenant_id, principal.subject_id, contract.capability_id,
             contract.version, scope_fingerprint, idempotency_key),
        ).fetchone()
        if row is None:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_READBACK_FAILED")
        if str(row[0]) != fingerprint:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_INPUT")
        if str(row[1]) == "succeeded":
            return _decode_json(row[2], "GATEWAY_IDEMPOTENCY_RESULT_INVALID")
        if str(row[1]) == "started" and insert_cursor.rowcount == 1:
            return None
        if str(row[1]) == "started":
            raise AIGatewayError("GATEWAY_INVOCATION_IN_PROGRESS")
        raise AIGatewayError("GATEWAY_INVOCATION_STATE_INVALID")

    def complete_invocation(
        self, principal: GatewayPrincipal, contract: CapabilityContract, *,
        idempotency_key: str, response: Mapping[str, object],
        occurred_at: datetime | None = None,
    ) -> dict[str, object]:
        principal.validate()
        contract.validate()
        if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 200:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_INVALID")
        clean_response = _json_object(response, "GATEWAY_OUTPUT_INVALID")
        when = occurred_at or datetime.now(timezone.utc)
        if when.tzinfo is None or when.utcoffset() is None:
            raise AIGatewayError("GATEWAY_TIMESTAMP_MUST_BE_AWARE")
        encoded = json.dumps(clean_response, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        cursor = self.connection.execute(
            """
            UPDATE ai_gateway_invocation_idempotency
            SET status='succeeded', response_json=%s::jsonb, updated_at=%s
            WHERE tenant_id=%s AND subject_id=%s AND capability_id=%s
              AND version=%s AND scope_sha256=%s AND idempotency_key=%s AND status='started'
            """,
            (encoded, when, principal.tenant_id, principal.subject_id,
             contract.capability_id, contract.version,
             _scope_fingerprint(principal),
             idempotency_key),
        )
        if cursor.rowcount != 1:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_COMPLETION_CONFLICT")
        row = self.connection.execute(
            """
            SELECT response_json FROM ai_gateway_invocation_idempotency
            WHERE tenant_id=%s AND subject_id=%s AND capability_id=%s
              AND version=%s AND scope_sha256=%s AND idempotency_key=%s AND status='succeeded'
            """,
            (principal.tenant_id, principal.subject_id, contract.capability_id,
             contract.version,
             _scope_fingerprint(principal),
             idempotency_key),
        ).fetchone()
        if row is None or _decode_json(row[0], "GATEWAY_IDEMPOTENCY_RESULT_INVALID") != clean_response:
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_READBACK_FAILED")
        return clean_response

    def record(
        self, *, principal: GatewayPrincipal, capability_id: str, version: str,
        event_type: str, metadata: Mapping[str, object],
    ) -> None:
        principal.validate()
        if not isinstance(event_type, str) or not event_type.strip():
            raise AIGatewayError("GATEWAY_AUDIT_EVENT_INVALID")
        clean_metadata = _json_object(metadata, "GATEWAY_AUDIT_METADATA_INVALID")
        self.connection.execute(
            """
            INSERT INTO ai_gateway_audit_event
                (audit_id,happened_at,tenant_id,organization_id,workspace_id,project_id,
                 object_id,revision_id,subject_id,capability_id,version,event_type,metadata_json)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
            """,
            (f"gateway-audit-{uuid4().hex}", datetime.now(timezone.utc),
             principal.tenant_id, principal.organization_id, principal.workspace_id,
             principal.project_id, principal.object_id, principal.revision_id,
             principal.subject_id, capability_id, version, event_type,
             json.dumps(clean_metadata, ensure_ascii=False, sort_keys=True)),
        )

    def read_audit(
        self, *, tenant_id: str, organization_id: str | None, subject_id: str,
        capability_id: str, project_id: str | None = None, limit: int = 100,
    ) -> tuple[dict[str, object], ...]:
        for name, value in (("tenant_id", tenant_id), ("subject_id", subject_id), ("capability_id", capability_id)):
            if not isinstance(value, str) or not value.strip():
                raise AIGatewayError("GATEWAY_AUDIT_SCOPE_INVALID")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise AIGatewayError("GATEWAY_AUDIT_LIMIT_INVALID")
        rows = self.connection.execute(
            """
            SELECT audit_id,happened_at,version,event_type,metadata_json
            FROM ai_gateway_audit_event
            WHERE tenant_id=%s AND organization_id IS NOT DISTINCT FROM %s
              AND subject_id=%s AND capability_id=%s
              AND project_id IS NOT DISTINCT FROM %s
            ORDER BY happened_at,audit_id LIMIT %s
            """,
            (tenant_id, organization_id, subject_id, capability_id, project_id, limit),
        ).fetchall()
        return tuple({
            "audit_id": str(row[0]),
            "happened_at": row[1].isoformat() if hasattr(row[1], "isoformat") else str(row[1]),
            "version": str(row[2]),
            "event_type": str(row[3]),
            "metadata": _decode_json(row[4], "GATEWAY_AUDIT_METADATA_INVALID"),
        } for row in rows)



class PostgresCapabilityRegistry:
    """Persistent contract registry with process-local canonical service handlers.

    Contract publication and discovery are durable. Executable handlers remain
    code-owned and are resolved only by an exact canonical service binding; a
    database row can never introduce or execute arbitrary code.
    """

    def __init__(
        self,
        store: PostgresAIGatewayStore,
        *,
        executors: Mapping[str, CapabilityExecutor] | None = None,
    ) -> None:
        self.store = store
        self._executors: dict[str, CapabilityExecutor] = dict(executors or {})

    def register(self, contract: CapabilityContract, executor: CapabilityExecutor) -> None:
        if not callable(executor):
            raise AIGatewayError("GATEWAY_EXECUTOR_REQUIRED")
        self.store.publish(contract)
        self._executors[contract.service_binding] = executor

    def snapshot(self) -> tuple[CapabilityContract, ...]:
        # A persisted contract without a code-owned executor is not an available
        # capability and must not be advertised to any host.
        return tuple(
            contract for contract in self.store.list_enabled()
            if contract.service_binding in self._executors
        )

    def get(self, capability_id: str, version: str) -> CapabilityContract:
        return self.store.get_contract(capability_id, version)

    def executor(self, key: tuple[str, str]) -> CapabilityExecutor:
        contract = self.get(*key)
        executor = self._executors.get(contract.service_binding)
        if executor is None:
            raise AIGatewayError("GATEWAY_EXECUTOR_NOT_FOUND")
        return executor
