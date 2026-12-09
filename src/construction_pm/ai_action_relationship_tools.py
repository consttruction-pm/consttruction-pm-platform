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
    return _build_relationship_runtime(
        relationship_repository=relationship_repository,
        authorization_policy=authorization_policy,
        permission_adapter=permission_adapter,
        transaction_manager=transaction_manager,
        tool_builder=build_relationship_create_tool,
        clock=clock,
    )


def build_relationship_update_tool(
    *,
    relationship_api: P6RelationshipAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real Relationship Master update tool over the authoritative authenticated API."""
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
            raise ValueError("RELATIONSHIP_UPDATE_PAYLOAD_INVALID")
        if "relationship_id" not in payload:
            raise ValueError("RELATIONSHIP_UPDATE_REQUIRED_FIELD_MISSING")
        if not isinstance(payload.get("relationship_id"), str) or not str(payload.get("relationship_id")).strip():
            raise ValueError("RELATIONSHIP_UPDATE_TEXT_FIELD_INVALID")
        if len(payload) < 2:
            raise ValueError("RELATIONSHIP_UPDATE_NO_CHANGES")

        result: dict[str, object] = {"relationship_id": str(payload["relationship_id"]).strip()}

        if "predecessor_id" in payload:
            if not isinstance(payload["predecessor_id"], str) or not str(payload["predecessor_id"]).strip():
                raise ValueError("RELATIONSHIP_UPDATE_TEXT_FIELD_INVALID")
            result["predecessor_id"] = str(payload["predecessor_id"]).strip()

        if "successor_id" in payload:
            if not isinstance(payload["successor_id"], str) or not str(payload["successor_id"]).strip():
                raise ValueError("RELATIONSHIP_UPDATE_TEXT_FIELD_INVALID")
            result["successor_id"] = str(payload["successor_id"]).strip()

        if "relationship_type" in payload:
            raw_type = str(payload["relationship_type"]).upper()
            try:
                result["relationship_type"] = RelationshipType(raw_type).value
            except ValueError as exc:
                raise ValueError("RELATIONSHIP_UPDATE_TYPE_INVALID") from exc

        if "lag_value" in payload:
            raw_lag = payload.get("lag_value")
            if isinstance(raw_lag, bool):
                raise ValueError("RELATIONSHIP_UPDATE_LAG_INVALID")
            try:
                lag_value = Decimal(str(raw_lag))
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ValueError("RELATIONSHIP_UPDATE_LAG_INVALID") from exc
            if not lag_value.is_finite():
                raise ValueError("RELATIONSHIP_UPDATE_LAG_INVALID")
            result["lag_value"] = str(lag_value)

        if "lag_unit" in payload:
            try:
                result["lag_unit"] = DurationUnit(str(payload["lag_unit"])).value
            except ValueError as exc:
                raise ValueError("RELATIONSHIP_UPDATE_LAG_UNIT_INVALID") from exc

        return result

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID")
        row = connection.execute(
            "SELECT project_revision FROM relationship_master WHERE tenant_id=" + placeholder
            + " AND project_id=" + placeholder + " AND relationship_id=" + placeholder,
            (context.tenant_id, context.project_id, str(payload["relationship_id"])),
        ).fetchone()
        if row is None or int(row[0]) != revision:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_NOT_FOUND")
        for activity_id_key in ("predecessor_id", "successor_id"):
            if activity_id_key not in payload:
                continue
            activity_row = connection.execute(
                "SELECT project_revision FROM activity_master WHERE tenant_id=" + placeholder
                + " AND project_id=" + placeholder + " AND activity_id=" + placeholder,
                (context.tenant_id, context.project_id, str(payload[activity_id_key])),
            ).fetchone()
            if activity_row is None or int(activity_row[0]) != revision:
                raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_ACTIVITY_INVALID")

    def execute(
        payload: Mapping[str, object],
        proposal: Any,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> dict[str, Any]:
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

        scope = BackendScope(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            project_revision=revision,
        )
        existing = relationship_api.repository.get(scope, str(payload["relationship_id"]))
        if existing is None:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_NOT_FOUND")

        predecessor_id = str(payload.get("predecessor_id", existing.predecessor_id))
        successor_id = str(payload.get("successor_id", existing.successor_id))
        if predecessor_id == successor_id:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_SELF_RELATIONSHIP")

        updated = RelationshipMaster(
            scope=scope,
            relationship_id=existing.relationship_id,
            predecessor_id=predecessor_id,
            successor_id=successor_id,
            relationship_type=RelationshipType(
                str(payload.get("relationship_type", existing.relationship_type.value))
            ),
            lag_value=Decimal(str(payload.get("lag_value", existing.lag_value))),
            lag_unit=DurationUnit(str(payload.get("lag_unit", existing.lag_unit.value))),
            record_revision=existing.record_revision,
        )
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        request_fingerprint = fingerprint({
            "operation": "relationship.update",
            "tenant_id": context.tenant_id,
            "project_id": context.project_id,
            "project_revision_id": context.project_revision_id,
            "payload": dict(payload),
        })

        return idempotency_store.execute(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            tool_name=proposal.tool_name,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            mutation=lambda: relationship_api.update(
                updated,
                expected_revision=existing.record_revision,
                auth_context=auth,
            ),
        )

    return AIActionToolDefinition(
        tool_name="relationship.update",
        action="update",
        resource_domain="relationships",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to update an existing activity relationship. The user must "
            "provide the exact relationship ID and at least one field to change "
            "(predecessor, successor, relationship type, lag value, or lag unit)."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["relationship_id"],
            "properties": {
                "relationship_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The exact ID of the relationship to update.",
                },
                "predecessor_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "New predecessor activity ID (must exist in project scope).",
                },
                "successor_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "New successor activity ID (must exist in project scope).",
                },
                "relationship_type": {
                    "type": "string",
                    "enum": ["FS", "SS", "FF", "SF"],
                    "description": "New relationship type.",
                },
                "lag_value": {
                    "type": "number",
                    "description": "New lag value (positive or negative).",
                },
                "lag_unit": {
                    "type": "string",
                    "enum": ["working-day", "working-hour"],
                    "description": "New unit for lag value.",
                },
            },
        },
    )


def build_relationship_delete_tool(
    *,
    relationship_api: P6RelationshipAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real Relationship Master delete tool over the authoritative authenticated API."""
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(relationship_api.repository, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if connection is None or repository_connection is not connection or idempotency_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    placeholder = "?" if isinstance(connection, sqlite3.Connection) else "%s"

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) != {"relationship_id"}:
            raise ValueError("RELATIONSHIP_DELETE_PAYLOAD_INVALID")
        if not isinstance(payload.get("relationship_id"), str) or not str(payload.get("relationship_id")).strip():
            raise ValueError("RELATIONSHIP_DELETE_TEXT_FIELD_INVALID")
        return {"relationship_id": str(payload["relationship_id"]).strip()}

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_PROJECT_REVISION_INVALID")
        row = connection.execute(
            "SELECT project_revision FROM relationship_master WHERE tenant_id=" + placeholder
            + " AND project_id=" + placeholder + " AND relationship_id=" + placeholder,
            (context.tenant_id, context.project_id, str(payload["relationship_id"])),
        ).fetchone()
        if row is None or int(row[0]) != revision:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_NOT_FOUND")

    def execute(
        payload: Mapping[str, object],
        proposal: Any,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> dict[str, Any]:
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

        scope = BackendScope(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            project_revision=revision,
        )
        existing = relationship_api.repository.get(scope, str(payload["relationship_id"]))
        if existing is None:
            raise AIActionRuntimeError("AI_ACTION_RELATIONSHIP_NOT_FOUND")

        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        request_fingerprint = fingerprint({
            "operation": "relationship.delete",
            "tenant_id": context.tenant_id,
            "project_id": context.project_id,
            "project_revision_id": context.project_revision_id,
            "payload": dict(payload),
        })

        return idempotency_store.execute(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            tool_name=proposal.tool_name,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            mutation=lambda: relationship_api.delete(
                scope,
                str(payload["relationship_id"]),
                expected_revision=existing.record_revision,
                auth_context=auth,
            ),
        )

    return AIActionToolDefinition(
        tool_name="relationship.delete",
        action="delete",
        resource_domain="relationships",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to delete an existing activity relationship. The user must "
            "provide the exact relationship ID. This is a destructive operation."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["relationship_id"],
            "properties": {
                "relationship_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The exact ID of the relationship to delete.",
                },
            },
        },
    )


def _build_relationship_runtime(
    *,
    relationship_repository: RelationshipMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    tool_builder: Any,
    clock: Callable[[], datetime] | None,
) -> AIActionRuntime:
    """Shared runtime composition for all relationship tools."""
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

    tool = tool_builder(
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


def build_relationship_update_runtime(
    *,
    relationship_repository: RelationshipMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
) -> AIActionRuntime:
    """Compose a relationship update tool with real dependencies."""
    return _build_relationship_runtime(
        relationship_repository=relationship_repository,
        authorization_policy=authorization_policy,
        permission_adapter=permission_adapter,
        transaction_manager=transaction_manager,
        tool_builder=build_relationship_update_tool,
        clock=clock,
    )


def build_relationship_delete_runtime(
    *,
    relationship_repository: RelationshipMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
) -> AIActionRuntime:
    """Compose a relationship delete tool with real dependencies."""
    return _build_relationship_runtime(
        relationship_repository=relationship_repository,
        authorization_policy=authorization_policy,
        permission_adapter=permission_adapter,
        transaction_manager=transaction_manager,
        tool_builder=build_relationship_delete_tool,
        clock=clock,
    )


__all__ = [
    "AIActionExecutionIdempotencyStore",
    "SQLiteAIActionExecutionIdempotencyStore",
    "PostgresAIActionExecutionIdempotencyStore",
    "build_relationship_create_tool",
    "build_relationship_create_runtime",
    "build_relationship_update_tool",
    "build_relationship_update_runtime",
    "build_relationship_delete_tool",
    "build_relationship_delete_runtime",
]
