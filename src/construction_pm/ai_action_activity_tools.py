from __future__ import annotations

import json
import sqlite3
from decimal import Decimal, InvalidOperation
from datetime import datetime
from typing import Callable, Mapping

from .ai_action_boundary import AIActionProposal, AIToolPermissionAdapter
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
from .p6_activity_master_api import P6ActivityMasterAPI
from .p6_activity_operations import (
    CASCADE_DEPENDENCY_KEYS,
    ActivityOperationStore,
    P6ActivityOperationAPI,
)
from .project_checkout import ProjectCheckoutLease
from .activity_master_repository import (
    ActivityMaster,
    ActivityMasterRepository,
    PostgresActivityMasterRepository,
    SQLiteActivityMasterRepository,
)
from .wbs_master_repository import WBSMasterRepository
from .scheduling.activity import (
    ActivityLevelingPriority,
    ActivityStatus,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)
from .scheduling.time_duration import DurationUnit


class AIActionExecutionIdempotencyStore:
    """Durable idempotency records that participate in the same DB transaction as the mutation.

    The store deliberately does not commit or roll back. Its caller must use the same
    connection and application-owned transaction as the authoritative use case.
    """

    def __init__(
        self, connection: object, *, placeholder: str, initialize: bool = True
    ) -> None:
        if placeholder not in {"?", "%s"}:
            raise ValueError("UNSUPPORTED_SQL_PLACEHOLDER")
        self.connection = connection
        self.placeholder = placeholder
        if not initialize:
            # The schema migration registry already created this table.
            return
        was_in_transaction = bool(getattr(connection, "in_transaction", False))
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS ai_action_tool_idempotency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                result_json TEXT,
                PRIMARY KEY (tenant_id, project_id, tool_name, idempotency_key)
            )"""
        )
        # SQLite DDL/setup may be committed when this repository owns setup. Never
        # commit an already active application transaction. PostgreSQL setup follows
        # the application's transaction lifecycle.
        if isinstance(connection, sqlite3.Connection) and not was_in_transaction:
            connection.commit()

    def execute(
        self,
        *,
        tenant_id: str,
        project_id: str,
        tool_name: str,
        idempotency_key: str,
        request_fingerprint: str,
        mutation: Callable[[], Mapping[str, object]],
    ) -> Mapping[str, object]:
        for name, value in (
            ("tenant_id", tenant_id),
            ("project_id", project_id),
            ("tool_name", tool_name),
            ("idempotency_key", idempotency_key),
            ("fingerprint", request_fingerprint),
        ):
            if not isinstance(value, str) or not value.strip():
                raise AIActionRuntimeError(f"AI_ACTION_IDEMPOTENCY_{name.upper()}_REQUIRED")

        p = self.placeholder
        cursor = self.connection.execute(
            "INSERT INTO ai_action_tool_idempotency "
            "(tenant_id, project_id, tool_name, idempotency_key, fingerprint, result_json) "
            f"VALUES ({p},{p},{p},{p},{p},NULL) "
            "ON CONFLICT (tenant_id, project_id, tool_name, idempotency_key) DO NOTHING",
            (tenant_id, project_id, tool_name, idempotency_key, request_fingerprint),
        )
        if cursor.rowcount == 1:
            result = mutation()
            if not isinstance(result, Mapping):
                raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_RESULT_INVALID")
            try:
                encoded = json.dumps(dict(result), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            except (TypeError, ValueError) as exc:
                raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_RESULT_INVALID") from exc
            updated = self.connection.execute(
                "UPDATE ai_action_tool_idempotency SET result_json=" + p
                + " WHERE tenant_id=" + p + " AND project_id=" + p
                + " AND tool_name=" + p + " AND idempotency_key=" + p
                + " AND fingerprint=" + p + " AND result_json IS NULL",
                (encoded, tenant_id, project_id, tool_name, idempotency_key, request_fingerprint),
            )
            if updated.rowcount != 1:
                raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_RESULT_NOT_PERSISTED")
            return dict(result)

        row = self.connection.execute(
            "SELECT fingerprint, result_json FROM ai_action_tool_idempotency "
            "WHERE tenant_id=" + p + " AND project_id=" + p
            + " AND tool_name=" + p + " AND idempotency_key=" + p,
            (tenant_id, project_id, tool_name, idempotency_key),
        ).fetchone()
        if row is None:
            raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_RESULT_NOT_PERSISTED")
        if str(row[0]) != request_fingerprint:
            raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_KEY_REUSE")
        if row[1] is None:
            raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_RESULT_NOT_PERSISTED")
        try:
            replay = json.loads(str(row[1]))
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_RESULT_INVALID") from exc
        if not isinstance(replay, dict):
            raise AIActionRuntimeError("AI_ACTION_IDEMPOTENCY_RESULT_INVALID")
        return replay


class SQLiteAIActionExecutionIdempotencyStore(AIActionExecutionIdempotencyStore):
    def __init__(self, connection: sqlite3.Connection) -> None:
        super().__init__(connection, placeholder="?")


class PostgresAIActionExecutionIdempotencyStore(AIActionExecutionIdempotencyStore):
    def __init__(self, connection: object) -> None:
        super().__init__(connection, placeholder="%s")


def build_activity_create_runtime(
    *,
    activity_master_repository: ActivityMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
    checkout_lease: ProjectCheckoutLease | None = None,
) -> AIActionRuntime:
    """Compose the first production typed tool only when real dependencies are supplied.

    There is intentionally no default grant adapter and no in-memory fallback. The
    activity repository, action proposal/audit tables, tool idempotency table and
    transaction manager are all bound to one supported SQLite or PostgreSQL connection.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(activity_master_repository, "connection", None)
    if connection is None or repository_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    if isinstance(activity_master_repository, SQLiteActivityMasterRepository):
        if not isinstance(connection, sqlite3.Connection):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_MISMATCH")
        runtime_store = SQLiteAIActionRuntimeStore(connection)
        idempotency_store = SQLiteAIActionExecutionIdempotencyStore(connection)
    elif isinstance(activity_master_repository, PostgresActivityMasterRepository):
        runtime_store = PostgresAIActionRuntimeStore(connection)
        idempotency_store = PostgresAIActionExecutionIdempotencyStore(connection)
    else:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_UNSUPPORTED")

    tool = build_activity_create_tool(
        activity_api=P6ActivityMasterAPI(
            activity_master_repository,
            authorization_policy,
            checkout_lease=checkout_lease,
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


def build_activity_create_tool(
    *,
    activity_api: P6ActivityMasterAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real Activity Master create tool over the authoritative authenticated API.

    The activity repository, idempotency store, AI proposal/audit store and transaction
    manager must share one connection. This factory rejects split-connection wiring
    instead of silently offering a false atomicity guarantee.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(activity_api.repository, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if connection is None or repository_connection is not connection or idempotency_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    placeholder = "?" if isinstance(connection, sqlite3.Connection) else "%s"

    allowed_keys = {
        "activity_id", "name", "duration_value", "duration_unit", "wbs_id",
        "activity_type", "status", "status_code",
        "percent_complete_type", "leveling_priority",
    }

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or not set(payload).issubset(allowed_keys):
            raise ValueError("ACTIVITY_CREATE_PAYLOAD_INVALID")
        required = ("activity_id", "name", "duration_value", "duration_unit", "wbs_id")
        if any(key not in payload for key in required):
            raise ValueError("ACTIVITY_CREATE_REQUIRED_FIELD_MISSING")
        if any(not isinstance(payload.get(key), str) or not str(payload.get(key)).strip()
               for key in ("activity_id", "name", "duration_unit", "wbs_id")):
            raise ValueError("ACTIVITY_CREATE_TEXT_FIELD_INVALID")
        raw_duration = payload.get("duration_value")
        if isinstance(raw_duration, bool):
            raise ValueError("ACTIVITY_CREATE_DURATION_INVALID")
        try:
            duration = Decimal(str(raw_duration))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("ACTIVITY_CREATE_DURATION_INVALID") from exc
        if not duration.is_finite() or duration < 0:
            raise ValueError("ACTIVITY_CREATE_DURATION_INVALID")

        duration_unit = DurationUnit(str(payload["duration_unit"]))
        activity_type = ActivityType.from_p6_value(
            str(payload.get("activity_type", ActivityType.TASK_DEPENDENT.value))
        )
        status = ActivityStatus.from_p6_value(
            str(payload.get("status", ActivityStatus.NOT_STARTED.value))
        )
        status_code = ActivityStatusCode.from_p6_value(
            str(payload.get("status_code", ActivityStatusCode.PLANNED.value))
        )
        percent_type = PercentCompleteType(
            str(payload.get("percent_complete_type", PercentCompleteType.DURATION.value))
        )
        leveling_priority = ActivityLevelingPriority.from_p6_value(
            str(payload.get("leveling_priority", ActivityLevelingPriority.NORMAL.value))
        )
        return {
            "activity_id": str(payload["activity_id"]).strip(),
            "name": str(payload["name"]).strip(),
            "duration_value": str(duration),
            "duration_unit": duration_unit.value,
            "wbs_id": str(payload["wbs_id"]).strip(),
            "activity_type": activity_type.value,
            "status": status.value,
            "status_code": status_code.value,
            "percent_complete_type": percent_type.value,
            "leveling_priority": leveling_priority.value,
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        """Reject a WBS reference that is missing or belongs to another scope.

        Every activity write must name a canonical WBS node in the same tenant,
        project and revision. The repository re-checks the same invariant when it
        saves, so this guard only turns an invalid proposal into an explicit
        rejection instead of a post-approval failure.
        """
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID")
        row = connection.execute(
            "SELECT project_revision FROM wbs_master WHERE tenant_id=" + placeholder
            + " AND project_id=" + placeholder + " AND wbs_id=" + placeholder,
            (context.tenant_id, context.project_id, str(payload["wbs_id"])),
        ).fetchone()
        if row is None or int(row[0]) != revision:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_WBS_INVALID")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        # Scope, actor, and roles come only from the authenticated request context.
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID")
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        activity = ActivityMaster(
            scope=scope,
            activity_id=str(payload["activity_id"]),
            duration_value=Decimal(str(payload["duration_value"])),
            duration_unit=DurationUnit(str(payload["duration_unit"])),
            name=str(payload["name"]),
            wbs_id=str(payload["wbs_id"]),
            activity_type=ActivityType.from_p6_value(str(payload["activity_type"])),
            status=ActivityStatus.from_p6_value(str(payload["status"])),
            status_code=ActivityStatusCode.from_p6_value(str(payload["status_code"])),
            percent_complete_type=PercentCompleteType(str(payload["percent_complete_type"])),
            leveling_priority=ActivityLevelingPriority.from_p6_value(str(payload["leveling_priority"])),
        )
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        request_fingerprint = fingerprint({
            "operation": "activity.create",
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
            mutation=lambda: activity_api.create(activity, auth_context=auth),
        )

    return AIActionToolDefinition(
        tool_name="activity.create",
        action="create",
        resource_domain="activities",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to create one activity inside an existing WBS node. The user must "
            "provide an activity ID, activity name, duration value, duration unit, and the exact "
            "WBS ID the activity belongs to; never invent missing project values."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["activity_id", "name", "duration_value", "duration_unit", "wbs_id"],
            "properties": {
                "activity_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The exact activity ID supplied or confirmed by the user.",
                },
                "name": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The activity name supplied or confirmed by the user.",
                },
                "duration_value": {
                    "type": "number",
                    "minimum": 0,
                    "description": "The non-negative duration explicitly supplied or confirmed by the user.",
                },
                "duration_unit": {
                    "type": "string",
                    "enum": ["working-day", "working-hour"],
                    "description": "The duration unit explicitly supplied or confirmed by the user.",
                },
                "wbs_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "The exact WBS node ID from this project's persisted WBS tree that will "
                        "own the activity. The server rejects a missing or foreign WBS."
                    ),
                },
            },
        },
    )


def build_activity_update_tool(
    *,
    activity_api: P6ActivityMasterAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real Activity Master update tool over the authoritative authenticated API.

    The activity repository, idempotency store, AI proposal/audit store and transaction
    manager must share one connection. This factory rejects split-connection wiring
    instead of silently offering a false atomicity guarantee.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(activity_api.repository, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if connection is None or repository_connection is not connection or idempotency_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    placeholder = "?" if isinstance(connection, sqlite3.Connection) else "%s"

    allowed_keys = {
        "activity_id", "name", "duration_value", "duration_unit", "wbs_id",
        "activity_type", "status", "status_code",
        "percent_complete_type", "leveling_priority",
    }

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or not set(payload).issubset(allowed_keys):
            raise ValueError("ACTIVITY_UPDATE_PAYLOAD_INVALID")
        if "activity_id" not in payload:
            raise ValueError("ACTIVITY_UPDATE_REQUIRED_FIELD_MISSING")
        if not isinstance(payload.get("activity_id"), str) or not str(payload.get("activity_id")).strip():
            raise ValueError("ACTIVITY_UPDATE_TEXT_FIELD_INVALID")
        if len(payload) < 2:
            raise ValueError("ACTIVITY_UPDATE_NO_CHANGES")

        result: dict[str, object] = {"activity_id": str(payload["activity_id"]).strip()}

        if "name" in payload:
            if not isinstance(payload["name"], str) or not str(payload["name"]).strip():
                raise ValueError("ACTIVITY_UPDATE_TEXT_FIELD_INVALID")
            result["name"] = str(payload["name"]).strip()

        if "duration_value" in payload:
            raw_duration = payload.get("duration_value")
            if isinstance(raw_duration, bool):
                raise ValueError("ACTIVITY_UPDATE_DURATION_INVALID")
            try:
                duration = Decimal(str(raw_duration))
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ValueError("ACTIVITY_UPDATE_DURATION_INVALID") from exc
            if not duration.is_finite() or duration < 0:
                raise ValueError("ACTIVITY_UPDATE_DURATION_INVALID")
            result["duration_value"] = str(duration)

        if "duration_unit" in payload:
            result["duration_unit"] = DurationUnit(str(payload["duration_unit"])).value

        if "wbs_id" in payload:
            if not isinstance(payload["wbs_id"], str) or not str(payload["wbs_id"]).strip():
                raise ValueError("ACTIVITY_UPDATE_TEXT_FIELD_INVALID")
            result["wbs_id"] = str(payload["wbs_id"]).strip()

        if "activity_type" in payload:
            result["activity_type"] = ActivityType.from_p6_value(str(payload["activity_type"])).value

        if "status" in payload:
            result["status"] = ActivityStatus.from_p6_value(str(payload["status"])).value

        if "status_code" in payload:
            result["status_code"] = ActivityStatusCode.from_p6_value(str(payload["status_code"])).value

        if "percent_complete_type" in payload:
            result["percent_complete_type"] = PercentCompleteType(
                str(payload["percent_complete_type"])
            ).value

        if "leveling_priority" in payload:
            result["leveling_priority"] = ActivityLevelingPriority.from_p6_value(
                str(payload["leveling_priority"])
            ).value

        return result

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        """Reject an activity reference that is missing or belongs to another scope."""
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID")
        row = connection.execute(
            "SELECT project_revision FROM activity_master WHERE tenant_id=" + placeholder
            + " AND project_id=" + placeholder + " AND activity_id=" + placeholder,
            (context.tenant_id, context.project_id, str(payload["activity_id"])),
        ).fetchone()
        if row is None or int(row[0]) != revision:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_NOT_FOUND")
        if "wbs_id" in payload:
            wbs_row = connection.execute(
                "SELECT project_revision FROM wbs_master WHERE tenant_id=" + placeholder
                + " AND project_id=" + placeholder + " AND wbs_id=" + placeholder,
                (context.tenant_id, context.project_id, str(payload["wbs_id"])),
            ).fetchone()
            if wbs_row is None or int(wbs_row[0]) != revision:
                raise AIActionRuntimeError("AI_ACTION_ACTIVITY_WBS_INVALID")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID")
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        existing = activity_api.repository.get(scope, str(payload["activity_id"]))
        if existing is None:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_NOT_FOUND")

        updated = ActivityMaster(
            scope=scope,
            activity_id=existing.activity_id,
            duration_value=Decimal(str(payload.get("duration_value", existing.duration_value))),
            duration_unit=DurationUnit(str(payload.get("duration_unit", existing.duration_unit.value))),
            name=str(payload.get("name", existing.name)),
            wbs_id=str(payload.get("wbs_id", existing.wbs_id or "")),
            activity_type=ActivityType.from_p6_value(
                str(payload.get("activity_type", existing.activity_type.value))
            ),
            status=ActivityStatus.from_p6_value(str(payload.get("status", existing.status.value))),
            status_code=ActivityStatusCode.from_p6_value(
                str(payload.get("status_code", existing.status_code.value))
            ),
            percent_complete_type=PercentCompleteType(
                str(payload.get("percent_complete_type", existing.percent_complete_type.value))
            ),
            leveling_priority=ActivityLevelingPriority.from_p6_value(
                str(payload.get("leveling_priority", existing.leveling_priority.value))
            ),
            actual_start=existing.actual_start,
            record_revision=existing.record_revision,
            expected_finish=existing.expected_finish,
            actual_finish=existing.actual_finish,
            remaining_duration=existing.remaining_duration,
            remaining_start=existing.remaining_start,
            # The tool edits the fields it was given; an interruption of progress it was never asked
            # about stays on the record instead of being wiped by the rewrite.
            suspend_date=existing.suspend_date,
            resume_date=existing.resume_date,
            percent_complete=existing.percent_complete,
            planned_finish=existing.planned_finish,
            original_duration=existing.original_duration,
            short_name=existing.short_name,
            duration_type=existing.duration_type,
            cost_account_id=existing.cost_account_id,
        )
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        request_fingerprint = fingerprint({
            "operation": "activity.update",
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
            mutation=lambda: activity_api.update(
                updated,
                expected_revision=existing.record_revision,
                auth_context=auth,
            ),
        )

    return AIActionToolDefinition(
        tool_name="activity.update",
        action="update",
        resource_domain="activities",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to update an existing activity. The user must provide the "
            "exact activity ID and at least one field to change (name, duration, duration "
            "unit, WBS, activity type, status, status code, percent complete type, or "
            "leveling priority). Never invent missing project values."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["activity_id"],
            "properties": {
                "activity_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The exact ID of the activity to update.",
                },
                "name": {
                    "type": "string",
                    "minLength": 1,
                    "description": "New activity name.",
                },
                "duration_value": {
                    "type": "number",
                    "minimum": 0,
                    "description": "New non-negative duration value.",
                },
                "duration_unit": {
                    "type": "string",
                    "enum": ["working-day", "working-hour"],
                    "description": "New duration unit.",
                },
                "wbs_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "New WBS node ID from this project's persisted WBS tree. "
                        "The server rejects a missing or foreign WBS."
                    ),
                },
                "activity_type": {
                    "type": "string",
                    "description": "New activity type.",
                },
                "status": {
                    "type": "string",
                    "description": "New activity status.",
                },
                "status_code": {
                    "type": "string",
                    "description": "New activity status code.",
                },
                "percent_complete_type": {
                    "type": "string",
                    "description": "New percent complete type.",
                },
                "leveling_priority": {
                    "type": "string",
                    "description": "New leveling priority.",
                },
            },
        },
    )


def build_activity_update_runtime(
    *,
    activity_master_repository: ActivityMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
    checkout_lease: ProjectCheckoutLease | None = None,
) -> AIActionRuntime:
    """Compose the activity update tool only when real dependencies are supplied."""
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(activity_master_repository, "connection", None)
    if connection is None or repository_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    if isinstance(activity_master_repository, SQLiteActivityMasterRepository):
        if not isinstance(connection, sqlite3.Connection):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_MISMATCH")
        runtime_store = SQLiteAIActionRuntimeStore(connection)
        idempotency_store = SQLiteAIActionExecutionIdempotencyStore(connection)
    elif isinstance(activity_master_repository, PostgresActivityMasterRepository):
        runtime_store = PostgresAIActionRuntimeStore(connection)
        idempotency_store = PostgresAIActionExecutionIdempotencyStore(connection)
    else:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_UNSUPPORTED")

    tool = build_activity_update_tool(
        activity_api=P6ActivityMasterAPI(
            activity_master_repository,
            authorization_policy,
            checkout_lease=checkout_lease,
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


def build_activity_delete_tool(
    *,
    operation_api: P6ActivityOperationAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a real Activity delete tool over the authoritative cut/copy/paste/delete boundary.

    Deleting an activity is never a single-row delete. Relationships, assignments,
    constraints, calendars, steps, period actuals and progress events are removed
    with it once the caller confirms that cascade, while baseline, issue and
    expense rows block the delete outright. Those refusals run in
    ``validate_scope`` so a proposal that must not be executed is rejected before
    the executor starts instead of leaving an uncertain execution outcome.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(operation_api.activity_repository, "connection", None)
    store_connection = getattr(operation_api.store, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or repository_connection is not connection
        or store_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    allowed_keys = {"activity_id", "confirm_dependencies"}

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or not set(payload).issubset(allowed_keys):
            raise ValueError("ACTIVITY_DELETE_PAYLOAD_INVALID")
        if "activity_id" not in payload:
            raise ValueError("ACTIVITY_DELETE_REQUIRED_FIELD_MISSING")
        if not isinstance(payload.get("activity_id"), str) or not str(payload.get("activity_id")).strip():
            raise ValueError("ACTIVITY_DELETE_TEXT_FIELD_INVALID")
        confirm_dependencies = payload.get("confirm_dependencies", False)
        # The cascade confirmation is a security boundary: only a real boolean
        # may confirm it, never a truthy string or number.
        if not isinstance(confirm_dependencies, bool):
            raise ValueError("ACTIVITY_DELETE_CONFIRM_DEPENDENCIES_INVALID")
        return {
            "activity_id": str(payload["activity_id"]).strip(),
            "confirm_dependencies": confirm_dependencies,
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        """Refuse a delete that the authoritative boundary would refuse anyway."""
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID")
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        activity_id = str(payload["activity_id"])
        if operation_api.activity_repository.get(scope, activity_id) is None:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_NOT_FOUND")
        counts = operation_api.store.dependency_counts(scope, (activity_id,))
        if any(value for key, value in counts.items() if key.startswith("blocking_")):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES")
        # Fail closed on an unknown counter: a missing key must never read as
        # "nothing to cascade".
        cascading = sum(counts[key] for key in CASCADE_DEPENDENCY_KEYS)
        if cascading and not payload.get("confirm_dependencies", False):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_DELETE_CONFIRMATION_REQUIRED")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        try:
            revision = int(context.project_revision_id, 10)
        except (TypeError, ValueError) as exc:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID") from exc
        if revision < 0 or str(revision) != context.project_revision_id:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_PROJECT_REVISION_INVALID")
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_SCOPE_MISMATCH")

        scope = BackendScope(context.tenant_id, context.project_id, revision)
        activity_id = str(payload["activity_id"])
        existing = operation_api.activity_repository.get(scope, activity_id)
        if existing is None:
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_NOT_FOUND")

        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
        )
        request_fingerprint = fingerprint({
            "operation": "activity.delete",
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
            mutation=lambda: operation_api.execute(
                scope,
                "delete",
                (activity_id,),
                auth_context=auth,
                idempotency_key=idempotency_key,
                confirm_dependencies=bool(payload.get("confirm_dependencies", False)),
                expected_revisions={activity_id: existing.record_revision},
            ),
        )

    return AIActionToolDefinition(
        tool_name="activity.delete",
        action="delete",
        resource_domain="activities",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to delete an existing activity. The user must provide the "
            "exact activity ID. Related rows (relationships, resource assignments, "
            "constraints, calendar assignments, steps, period actuals and progress events) "
            "are removed with the activity only when the user explicitly confirmed that "
            "cascade; an activity referenced by a baseline, issue or expense is refused."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["activity_id"],
            "properties": {
                "activity_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "The exact ID of the activity to delete.",
                },
                "confirm_dependencies": {
                    "type": "boolean",
                    "description": (
                        "True only when the user explicitly confirmed that the activity's "
                        "relationships, assignments, constraints, calendars, steps, period "
                        "actuals and progress events may be deleted with it."
                    ),
                },
            },
        },
    )


def build_activity_delete_runtime(
    *,
    activity_master_repository: ActivityMasterRepository,
    wbs_repository: WBSMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
    checkout_lease: ProjectCheckoutLease | None = None,
) -> AIActionRuntime:
    """Compose the activity delete tool only when real dependencies are supplied."""
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(activity_master_repository, "connection", None)
    if connection is None or repository_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    if isinstance(activity_master_repository, SQLiteActivityMasterRepository):
        if not isinstance(connection, sqlite3.Connection):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_MISMATCH")
        runtime_store = SQLiteAIActionRuntimeStore(connection)
        idempotency_store = SQLiteAIActionExecutionIdempotencyStore(connection)
        operation_store = ActivityOperationStore(connection, placeholder="?")
    elif isinstance(activity_master_repository, PostgresActivityMasterRepository):
        runtime_store = PostgresAIActionRuntimeStore(connection)
        idempotency_store = PostgresAIActionExecutionIdempotencyStore(connection)
        operation_store = ActivityOperationStore(connection, placeholder="%s")
    else:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_UNSUPPORTED")

    operation_store.initialize(commit=False)
    tool = build_activity_delete_tool(
        operation_api=P6ActivityOperationAPI(
            activity_repository=activity_master_repository,
            wbs_repository=wbs_repository,
            store=operation_store,
            authorization_policy=authorization_policy,
            checkout_lease=checkout_lease,
            # The AI runtime owns the execution transaction; a second boundary
            # here would nest inside it instead of extending it.
            transaction_manager=None,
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
    "build_activity_create_tool",
    "build_activity_create_runtime",
    "build_activity_update_tool",
    "build_activity_update_runtime",
    "build_activity_delete_tool",
    "build_activity_delete_runtime",
]
