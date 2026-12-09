"""AI action tool definitions for P6 relationship operations.

This module provides tool builders for creating and managing activity relationships
(FS/SS/FF/SF) through the AI assistant with proper authorization, idempotency, and audit.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Mapping

from .ai_action_boundary import AIToolPermissionAdapter
from .ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
    PostgresAIActionRuntimeStore,
    SQLiteAIActionRuntimeStore,
)
from .application.authorization import AuthorizationContext, AuthorizationPolicy
from .backend_p0.idempotency import fingerprint
from .backend_p0.models import BackendScope
from .p6_relationship_api import P6RelationshipAPI
from .relationship_master_repository import (
    RelationshipMaster,
    RelationshipMasterRepository,
    SQLiteRelationshipMasterRepository,
    PostgresRelationshipMasterRepository,
)
from .scheduling.relationships import RelationshipType
from .scheduling.time_duration import DurationUnit


class AIActionExecutionIdempotencyStore:
    """Durable idempotency records that participate in the same DB transaction as the mutation."""

    def __init__(
        self, connection: object, *, placeholder: str, initialize: bool = True
    ) -> None:
        self.connection = connection
        self.placeholder = placeholder
        if initialize:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS ai_action_execution_idempotency ("
                + "tenant_id TEXT NOT NULL"
                + ", project_id TEXT NOT NULL"
                + ", tool_name TEXT NOT NULL"
                + ", idempotency_key TEXT NOT NULL"
                + ", fingerprint TEXT NOT NULL"
                + ", result_json TEXT NOT NULL"
                + ", PRIMARY KEY (tenant_id, project_id, tool_name, idempotency_key)"
                + ")"
            )

    def execute(
        self,
        *,
        tenant_id: str,
        project_id: str,
        tool_name: str,
        idempotency_key: str,
        request_fingerprint: str,
        mutation: Any,
    ) -> dict[str, Any]:
        p = self.placeholder
        existing = self.connection.execute(
            "SELECT fingerprint, result_json FROM ai_action_execution_idempotency WHERE "
            + "tenant_id=" + p + " AND project_id=" + p + " AND tool_name=" + p
            + " AND idempotency_key=" + p,
            (tenant_id, project_id, tool_name, idempotency_key),
        ).fetchone()
        if existing is not None:
            stored_fingerprint, stored_result = existing
            if stored_fingerprint != request_fingerprint:
                raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_KEY_CONFLICT")
            import json
            return dict(stored_result) if isinstance(stored_result, dict) else json.loads(stored_result)

        result = mutation()
        import json
        encoded = json.dumps(result, ensure_ascii=False, sort_keys=True)
        self.connection.execute(
            "INSERT INTO ai_action_execution_idempotency "
            + "(tenant_id, project_id, tool_name, idempotency_key, fingerprint, result_json) VALUES ("
            + p + ", " + p + ", " + p + ", " + p + ", " + p + ", " + p + ")",
            (tenant_id, project_id, tool_name, idempotency_key, request_fingerprint, encoded),
        )
        return result


def build_relationship_create_tool(
    *,
    relationship_api: P6RelationshipAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real Relationship Master create tool over the authoritative authenticated API.

    The relationship repository, idempotency store, AI proposal/audit store and transaction
    manager must share one connection. This factory rejects split-connection wiring
    instead of silently offering a false atomicity guarantee.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(relationship_api.repository, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if connection is None or repository_connection is not connection or idempotency_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    placeholder = "?" if isinstance(connection, sqlite3.Connection) else "%s"

    allowed_keys = {
        "relationship_id", "predecessor_id", "successor_id",
        "relationship_type", "lag_value", "lag_unit",
    }

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or not set(payload).issubset(allowed_keys):
            raise ValueError("RELATIONSHIP_CREATE_PAYLOAD_INVALID")
        required = ("relationship_id", "predecessor_id", "successor_id")
        if any(key not in payload for key in required):
            raise ValueError("RELATIONSHIP_CREATE_REQUIRED_FIELD_MISSING")
        if any(not isinstance(payload.get(key), str) or not str(payload.get(key)).strip()
               for key in ("relationship_id", "predecessor_id", "successor_id")):
            raise ValueError("RELATIONSHIP_CREATE_TEXT_FIELD_INVALID")

        predecessor_id = str(payload["predecessor_id"]).strip()
        successor_id = str(payload["successor_id"]).strip()
        if predecessor_id == successor_id:
            raise ValueError("RELATIONSHIP_CREATE_SELF_RELATIONSHIP")

        raw_type = str(payload.get("relationship_type", RelationshipType.FS.value)).upper()
        try:
            relationship_type = RelationshipType(raw_type)
        except ValueError as exc:
            raise ValueError("RELATIONSHIP_CREATE_TYPE_INVALID") from exc

        raw_lag = payload.get("lag_value", "0")
        if isinstance(raw_lag, bool):
            raise ValueError("RELATIONSHIP_CREATE_LAG_INVALID")
        try:
            lag_value = Decimal(str(raw_lag))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("RELATIONSHIP_CREATE_LAG_INVALID") from exc
        if not lag_value.is_finite():
            raise ValueError("RELATIONSHIP_CREATE_LAG_INVALID")

        raw_unit = str(payload.get("lag_unit", DurationUnit.WORKING_DAY.value))
        try:
            lag_unit = DurationUnit(raw_unit)
        except ValueError as exc:
            raise ValueError("RELATIONSHIP_CREATE_LAG_UNIT_INVALID") from exc

        return {
            "relationship_id": str(payload["relationship_id"]).strip(),
            "predecessor_id": predecessor_id,
            "successor_id": successor_id,
            "relationship_type": relationship_type.value,
            "lag_value": str(lag_value),
            "lag_unit": lag_unit.value,
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        """Verify predecessor and successor activities exist in the same scope."""
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID")

        for activity_id_key in ("predecessor_id", "successor_id"):
            activity_id = str(payload[activity_id_key])
            row = connection.execute(
                "SELECT project_revision FROM activity_master WHERE tenant_id=" + placeholder
                + " AND project_id=" + placeholder + " AND activity_id=" + placeholder,
                (context.tenant_id, context.project_id, activity_id),
            ).fetchone()
            if row is None or int(row[0]) != revision:
                raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_ACTIVITY_INVALID")

    def execute(
        payload: Mapping[str, object],
        proposal: Any,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> dict[str, Any]:
        validated = validate_payload(payload)

        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID")
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_TOOL_SCOPE_MISMATCH")

        request_fingerprint = fingerprint({
            "operation": "relationship.create",
            "tenant_id": context.tenant_id,
            "project_id": context.project_id,
            "project_revision_id": context.project_revision_id,
            "payload": dict(payload),
        })

        scope = BackendScope(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            project_revision=revision,
        )
        relationship = RelationshipMaster(
            scope=scope,
            relationship_id=validated["relationship_id"],
            predecessor_id=validated["predecessor_id"],
            successor_id=validated["successor_id"],
            relationship_type=RelationshipType(validated["relationship_type"]),
            lag_value=Decimal(validated["lag_value"]),
            lag_unit=DurationUnit(validated["lag_unit"]),
        )
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )

        return idempotency_store.execute(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            tool_name=proposal.tool_name,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            mutation=lambda: relationship_api.create(
                relationship,
                auth_context=auth,
                expected_revision=None,
            ),
        )

    return AIActionToolDefinition(
        tool_name="relationship.create",
        action="create",
        resource_domain="relationships",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to create a new activity relationship (FS/SS/FF/SF) between "
            "two existing activities. The user must provide predecessor and successor activity IDs "
            "that exist in the same project scope; optionally specify relationship type and lag."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["relationship_id", "predecessor_id", "successor_id"],
            "properties": {
                "relationship_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Unique relationship identifier.",
                },
                "predecessor_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Predecessor activity ID (must exist in project scope).",
                },
                "successor_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Successor activity ID (must exist in project scope).",
                },
                "relationship_type": {
                    "type": "string",
                    "enum": ["FS", "SS", "FF", "SF"],
                    "description": "Relationship type: FS (Finish-to-Start), SS, FF, or SF.",
                    "default": "FS",
                },
                "lag_value": {
                    "type": "number",
                    "description": "Lag value (positive or negative). Default is 0.",
                    "default": 0,
                },
                "lag_unit": {
                    "type": "string",
                    "enum": ["working-day", "working-hour"],
                    "description": "Unit for lag value.",
                    "default": "working-day",
                },
            },
        },
    )


class SQLiteAIActionExecutionIdempotencyStore(AIActionExecutionIdempotencyStore):
    """SQLite-backed idempotency store."""

    def __init__(self, connection: sqlite3.Connection, *, initialize: bool = True) -> None:
        super().__init__(connection, placeholder="?", initialize=initialize)


class PostgresAIActionExecutionIdempotencyStore(AIActionExecutionIdempotencyStore):
    """PostgreSQL-backed idempotency store."""

    def __init__(self, connection: object, *, initialize: bool = True) -> None:
        super().__init__(connection, placeholder="%s", initialize=initialize)


def build_relationship_create_runtime(
    *,
    relationship_repository: RelationshipMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
) -> AIActionRuntime:
    """Compose a relationship create tool with real dependencies.

    The relationship repository, action proposal/audit tables, tool idempotency table and
    transaction manager are all bound to one supported SQLite or PostgreSQL connection.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(relationship_repository, "connection", None)
    if connection is None or repository_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    if isinstance(relationship_repository, SQLiteRelationshipMasterRepository):
        if not isinstance(connection, sqlite3.Connection):
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_TOOL_STORAGE_ADAPTER_MISMATCH")
        runtime_store = SQLiteAIActionRuntimeStore(connection)
        idempotency_store = SQLiteAIActionExecutionIdempotencyStore(connection)
    elif isinstance(relationship_repository, PostgresRelationshipMasterRepository):
        runtime_store = PostgresAIActionRuntimeStore(connection)
        idempotency_store = PostgresAIActionExecutionIdempotencyStore(connection)
    else:
        raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_TOOL_STORAGE_ADAPTER_UNSUPPORTED")

    tool = build_relationship_create_tool(
        relationship_api=P6RelationshipAPI(
            relationship_repository,
            authorization_policy,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    return AIActionRuntime(
        store=runtime_store,
        permission_adapter=permission_adapter,
        audit_sink=runtime_store,
        tools=(tool,),
        clock=clock,
        transaction_manager=transaction_manager,
    )


__all__ = [
    "AIActionExecutionIdempotencyStore",
    "SQLiteAIActionExecutionIdempotencyStore",
    "PostgresAIActionExecutionIdempotencyStore",
    "build_relationship_create_tool",
    "build_relationship_create_runtime",
]
