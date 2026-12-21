from __future__ import annotations

import json
import sqlite3
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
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
from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
)
from .backend_p0.idempotency import fingerprint
from .backend_p0.models import BackendScope
from .p6_activity_master_api import (
    P6_ACTIVITY_MASTER_API_VERSION,
    P6ActivityMasterAPI,
)
from .p6_activity_operations import (
    CASCADE_DEPENDENCY_KEYS,
    ActivityOperationStore,
    P6ActivityOperationAPI,
)
from .project_checkout import ProjectCheckoutLease
from .activity_master_repository import (
    ActivityMaster,
    ActivityPersistenceError,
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


ACTIVITY_READ_TOOL_CONTRACT_VERSION = "ai-action-activity-read.v1"
# The Activity Table is not paginated by the assistant's own caprice: the API's ``list``
# returns every activity the caller may see, so an unbounded read would hand the whole
# table to a model that answers one sentence. These bounds belong to this tool.
ACTIVITY_READ_DEFAULT_LIMIT = 25
ACTIVITY_READ_MAX_LIMIT = 100
ACTIVITY_READ_MAX_OFFSET = 5000
ACTIVITY_READ_SEARCH_MAX_CHARS = 120
ACTIVITY_READ_SORTS = (
    "activity_id",
    "name",
    "duration_value",
    "percent_complete",
    "planned_finish",
    "actual_start",
    "remaining_duration",
    "status",
    "wbs_id",
)
ACTIVITY_READ_DIRECTIONS = ("asc", "desc")
# The Help's own Activity Table vocabulary: Status holds the three Activity.Status
# values and Status Code the six Activity.StatusCode values, so a filter names one of
# them or is refused. Chapter 8 "Activity Table", printed page 4 of 37 of G57529-01:
# "Use the Activity Table to view the open project's activity information in table
# format. … You can also filter, sort, and group the Activity Table."
ACTIVITY_READ_STATUSES = ("not started", "in progress", "completed")
ACTIVITY_READ_STATUS_CODES = (
    "planned",
    "active",
    "inactive",
    "what-if",
    "requested",
    "template",
)
# Fields a caller might hand this tool meaning "set this". They belong to
# ``activity.update``; naming them separately keeps a read from quietly looking like a
# write that did nothing.
ACTIVITY_READ_WRITE_FIELDS = frozenset(
    {
        "duration_value",
        "duration_unit",
        "duration_type",
        "actual_start",
        "actual_finish",
        "remaining_duration",
        "remaining_start",
        "percent_complete",
        "percent_complete_type",
        "planned_finish",
        "expected_finish",
        "suspend_date",
        "resume_date",
        "original_duration",
        "leveling_priority",
        "cost_account_id",
        "primary_resource_id",
        "short_name",
        "name",
        "activity_type",
    }
)
ACTIVITY_READ_PAGE_FIELDS = frozenset(
    {"wbs_id", "status", "status_code", "search", "sort", "direction", "limit", "offset"}
)
ACTIVITY_READ_FILTERS = ("wbs_id", "status", "status_code", "search")
ACTIVITY_READ_PAGE_KNOBS = ("sort", "direction", "limit", "offset")
# One table of defaults, so the rule that forgives an untouched knob below cannot drift
# away from the defaults the normaliser actually applies.
ACTIVITY_READ_DEFAULTS: dict[str, object] = {
    "sort": "activity_id",
    "direction": "asc",
    "limit": ACTIVITY_READ_DEFAULT_LIMIT,
    "offset": 0,
}
ACTIVITY_READ_SELECTORS = ("activity_id",) + tuple(sorted(ACTIVITY_READ_PAGE_FIELDS))


def _read_text(value: object, *, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(f"AI_ACTION_ACTIVITY_READ_{field.upper()}_INVALID")
    return value.strip()


def _optional_text(value: object, *, field: str, max_chars: int | None = None) -> str | None:
    if value is None:
        return None
    text = _read_text(value, field=field)
    if max_chars is not None and len(text) > max_chars:
        raise AIActionRuntimeError(f"AI_ACTION_ACTIVITY_READ_{field.upper()}_INVALID")
    return text


def _fold_choice(value: object, *, field: str, allowed: tuple[str, ...]) -> str | None:
    """One of ``allowed``, folded through separators, or ``None`` for "any"."""

    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(f"AI_ACTION_ACTIVITY_READ_{field.upper()}_INVALID")
    exact = value.strip().lower()
    if exact in allowed:
        return exact
    folded = " ".join(exact.replace("_", " ").replace("-", " ").split())
    # The canonical spelling, not the folded one: ``activity_id`` is a sort key and a
    # request that says "activity id" must still reach it, while "what if" must reach the
    # hyphenated ``what-if`` the status-code enum actually spells.
    for candidate in allowed:
        if candidate == folded or candidate.replace("_", " ").replace("-", " ") == folded:
            return candidate
    raise AIActionRuntimeError(f"AI_ACTION_ACTIVITY_READ_{field.upper()}_INVALID")


def _read_choice(value: object, *, field: str, allowed: tuple[str, ...], default: str) -> str:
    if value is None:
        return default
    folded = _fold_choice(value, field=field, allowed=allowed)
    assert folded is not None
    return folded


def _read_index(value: object, *, field: str, default: int, maximum: int, minimum: int = 0) -> int:
    if value is None:
        return default
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not minimum <= value <= maximum
    ):
        raise AIActionRuntimeError(f"AI_ACTION_ACTIVITY_READ_{field.upper()}_INVALID")
    return value


def _normalise_read_payload(payload: Mapping[str, object]) -> dict[str, object]:
    """Validate the request into the flat, JSON-safe shape ``execute`` replays.

    Runs twice on a turn - once in ``validate_payload``, where a bad choice must be refused
    before any store opens, and once in ``execute`` over fields that are already normalised -
    so it answers the same request back rather than re-deciding it.
    """

    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_READ_PAYLOAD_INVALID")
    unknown = sorted(set(payload) - set(ACTIVITY_READ_SELECTORS))
    if unknown:
        write_shaped = sorted(set(unknown) & ACTIVITY_READ_WRITE_FIELDS)
        if write_shaped:
            raise AIActionRuntimeError(
                "AI_ACTION_ACTIVITY_READ_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
            )
        raise AIActionRuntimeError(
            "AI_ACTION_ACTIVITY_READ_PAYLOAD_INVALID:" + ",".join(unknown)
        )
    activity_id = _optional_text(payload.get("activity_id"), field="ACTIVITY_ID")
    if activity_id is None:
        return {
            "activity_id": None,
            "wbs_id": _optional_text(payload.get("wbs_id"), field="WBS_ID"),
            "status": _fold_choice(payload.get("status"), field="STATUS", allowed=ACTIVITY_READ_STATUSES),
            "status_code": _fold_choice(
                payload.get("status_code"), field="STATUS_CODE", allowed=ACTIVITY_READ_STATUS_CODES
            ),
            "search": _optional_text(
                payload.get("search"), field="SEARCH", max_chars=ACTIVITY_READ_SEARCH_MAX_CHARS
            ),
            "sort": _read_choice(
                payload.get("sort"), field="SORT", allowed=ACTIVITY_READ_SORTS, default="activity_id"
            ),
            "direction": _read_choice(
                payload.get("direction"),
                field="DIRECTION",
                allowed=ACTIVITY_READ_DIRECTIONS,
                default="asc",
            ),
            "limit": _read_index(
                payload.get("limit"), field="LIMIT", default=ACTIVITY_READ_DEFAULT_LIMIT,
                maximum=ACTIVITY_READ_MAX_LIMIT, minimum=1,
            ),
            "offset": _read_index(
                payload.get("offset"), field="OFFSET", default=0, maximum=ACTIVITY_READ_MAX_OFFSET
            ),
        }
    # One named activity is the Activity Details window; a filter beside it is a
    # contradiction the assistant should hear stated, not silently narrowed. A page knob
    # left at its own default is not a request, though: the resolver hands a ``sort`` to
    # every activity sentence it can reach, and refusing "read activity A-100" for that
    # would turn a plain lookup into a clarification.
    mixed = [key for key in ACTIVITY_READ_FILTERS if payload.get(key) is not None]
    mixed += [
        key
        for key in ACTIVITY_READ_PAGE_KNOBS
        if payload.get(key) is not None and payload.get(key) != ACTIVITY_READ_DEFAULTS[key]
    ]
    mixed = sorted(mixed)
    if mixed:
        raise AIActionRuntimeError(
            "AI_ACTION_ACTIVITY_READ_SINGLE_ACTIVITY_SELECTORS_CONFLICT:" + ",".join(mixed)
        )
    return {"activity_id": activity_id}


def _row_value(row: Mapping[str, object], field: str) -> object:
    activity = row.get("activity")
    if not isinstance(activity, Mapping):
        raise AssertionError("ACTIVITY_READ_ROW_SHAPE_INVALID")
    return activity.get(field)


def _sort_pair(row: Mapping[str, object], field: str) -> tuple[int, float | str]:
    """``(missing, value)`` over the row's own stored value, numeric where the field is a number."""

    value = _row_value(row, field)
    if value is None:
        return (1, "")
    if field in ("duration_value", "percent_complete", "remaining_duration"):
        try:
            return (0, float(str(value)))
        except ValueError:
            return (1, "")
    return (0, str(value).casefold())


def _ordered_rows(rows: list[dict], *, sort: str, direction: str) -> list[dict]:
    """Deterministic order: ties always fall back to the activity id, blanks always last."""

    rows.sort(key=lambda row: str(_row_value(row, "activity_id") or "").casefold())
    if sort != "activity_id":
        present = [row for row in rows if _sort_pair(row, sort)[0] == 0]
        missing = [row for row in rows if _sort_pair(row, sort)[0] == 1]
        present.sort(
            key=lambda row: _sort_pair(row, sort),
            reverse=direction == "desc",
        )
        return present + missing
    return rows if direction == "asc" else list(reversed(rows))


def _matches_filters(
    row: Mapping[str, object],
    *,
    wbs_id: str | None,
    status: str | None,
    status_code: str | None,
    search: str | None,
) -> bool:
    if wbs_id is not None and str(_row_value(row, "wbs_id") or "") != wbs_id:
        return False
    if status is not None and str(_row_value(row, "status") or "").strip().lower() != status:
        return False
    if (
        status_code is not None
        and str(_row_value(row, "status_code") or "").strip().lower().replace(" ", "-")
        != status_code
    ):
        return False
    if search is not None:
        needle = search.casefold()
        haystack = " ".join(
            str(_row_value(row, field) or "")
            for field in ("activity_id", "name", "short_name")
        ).casefold()
        if needle not in haystack:
            return False
    return True


def _read_revision(context: AIActionRuntimeContext) -> int:
    raw = context.project_revision_id
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_READ_PROJECT_REVISION_INVALID")
    text = str(raw)
    try:
        number = int(text, 10)
    except ValueError as exc:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_READ_PROJECT_REVISION_INVALID") from exc
    # Canonical, not merely parseable: ``07`` and ``+7`` parse as seven and this call
    # selects rows on the revision, so a token that needs padding is not the revision the
    # runtime says the caller holds.
    if number < 0 or str(number) != text:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_READ_PROJECT_REVISION_INVALID")
    return number


def _read_refusal(exc: Exception) -> dict[str, object]:
    if isinstance(exc, AuthorizationError):
        return {
            "category": "authorization",
            "code": "ACTIVITY_TOOL_NOT_AUTHORIZED_BY_SERVICE",
            "service_message": str(exc),
            "retryable": False,
        }
    if isinstance(exc, ActivityPersistenceError):
        # The store's own words: REVISION_CONFLICT on a single read, and the WBS
        # assignment checks on either path.
        return {
            "category": "activity_master",
            "code": str(exc) or "ACTIVITY_MASTER_READ_FAILED",
            "retryable": False,
        }
    # Closed set, as in the progress family: anything else is an infrastructure failure
    # and reaches the runtime, which records the real cause, rather than this tool
    # dressing a driver error up as an empty table.
    raise AssertionError(f"ACTIVITY_READ_REFUSAL_UNCLASSIFIED:{type(exc).__name__}")


def build_activity_read_tool(
    *,
    activity_api: P6ActivityMasterAPI,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
    project_access: object | None = None,
    clock: Callable[[], datetime] | None = None,
) -> AIActionToolDefinition:
    """Build a read tool over the authoritative Activity Master rows of one project.

    The tool delegates to ``P6ActivityMasterAPI.get`` and ``.list`` and to nothing else, so
    the grant those methods enforce - ``project.read`` plus the Limited WBS Read narrowing -
    is the boundary the answer comes from. The API's ``list`` is unbounded, so the page bound
    is this tool's own job.

    ``project_access`` is the membership-row service the session was authenticated against.
    The runtime context carries roles and account type but never the branch the project owner
    selected, and the API narrows only what its ``AuthorizationContext`` says: without this
    hydration an assistant read would answer from every branch while the same account's
    Activity Table in the browser shows one. ``None`` leaves the decision to the role tokens
    alone, which is what a surface with no membership store gets, and the envelope records
    which of the two the answer came from.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(activity_api.repository, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if (
        connection is None
        or repository_connection is not connection
        or idempotency_connection is not connection
    ):
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    read_clock = clock or (lambda: datetime.now(timezone.utc))

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        return _normalise_read_payload(payload)

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # No precondition to check before the read: a project with no activities is an
        # empty table, which is an answer, and the store refuses a revision it cannot
        # honour on its own terms.
        return None

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_SCOPE_MISMATCH")
        request = _normalise_read_payload(payload)
        revision = _read_revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
            account_type=context.account_type,
        )
        # The membership row, not the model, decides which branches this caller may see.
        # ``grant_for`` answers ``None`` for an account with no row, which leaves the
        # role-token authority exactly where the policy already put it.
        grant = (
            None
            if project_access is None
            else project_access.grant_for(
                context.tenant_id, context.project_id, context.subject_id
            )
        )
        if project_access is not None:
            auth = auth.with_grant(grant)
        provenance = {
            "service": "P6ActivityMasterAPI",
            "service_contract": P6_ACTIVITY_MASTER_API_VERSION,
            "tools_contract": ACTIVITY_READ_TOOL_CONTRACT_VERSION,
            "tenant_id": auth.tenant_id,
            "project_id": auth.project_id,
            "actor_id": auth.user_id,
            "caller_project_revision_id": context.project_revision_id,
            # Which boundary the answer actually came from, stated rather than assumed: a
            # surface with no membership service decides on role tokens alone, and the
            # reader of this envelope can see that the branch grant was never applied.
            "membership_grant_available": project_access is not None,
            "wbs_scope_limited": auth.wbs_scope_limited,
            # Measured on the two statements, not assumed: ``list`` selects on the scope's
            # revision (``activity_master_repository.py:632``) while ``get`` selects on the
            # id alone and then compares (same module, line 623). The two therefore say no
            # to a stale revision differently, and the envelope carries the stated revision
            # so a reader can tell an empty page from a conflict.
            "revision_scoped_stores": ["activity_master"],
            "idempotency_key": idempotency_key,
            "read_at": read_clock().isoformat(),
        }
        envelope_base = {
            "contract_version": ACTIVITY_READ_TOOL_CONTRACT_VERSION,
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "stated_project_revision": revision,
            "provenance": provenance,
        }
        try:
            if request["activity_id"] is not None:
                activity_id = str(request["activity_id"])
                row = activity_api.get(scope, activity_id, auth_context=auth)
                found = row is not None
                return {
                    **envelope_base,
                    "kind": "activity_row",
                    "mode": "single",
                    "requested_activity_id": activity_id,
                    "found": found,
                    "rows": [] if row is None else [row],
                    "count": 0 if row is None else 1,
                    # The API cannot tell a missing id from one on a branch this caller
                    # may not see, by design: a read must not become a probe. The tool
                    # says which two things the answer covers instead of guessing.
                    "not_found_reason": (
                        None
                        if found
                        else "no_such_activity_or_hidden_by_limited_wbs_read"
                    ),
                    "refusal": None,
                }
            rows = [dict(row) for row in activity_api.list(scope, auth_context=auth)]
            filtered = [
                row
                for row in rows
                if _matches_filters(
                    row,
                    wbs_id=request["wbs_id"],  # type: ignore[arg-type]
                    status=request["status"],  # type: ignore[arg-type]
                    status_code=request["status_code"],  # type: ignore[arg-type]
                    search=request["search"],  # type: ignore[arg-type]
                )
            ]
            ordered = _ordered_rows(filtered, sort=str(request["sort"]), direction=str(request["direction"]))
            limit = int(str(request["limit"]))
            offset = int(str(request["offset"]))
            page = ordered[offset : offset + limit]
            return {
                **envelope_base,
                "kind": "activity_page",
                "mode": "page",
                "layout": {
                    "sort": request["sort"],
                    "direction": request["direction"],
                    "offset": offset,
                    "limit": limit,
                    "filters": {
                        "wbs_id": request["wbs_id"],
                        "status": request["status"],
                        "status_code": request["status_code"],
                        "search": request["search"],
                    },
                },
                "rows": page,
                "count": len(page),
                # The filter's real population beside the bounded slice, so a short page
                # is never read as the whole table.
                "matched_activity_count": len(ordered),
                "project_activity_count": len(rows),
                "truncated": offset + len(page) < len(ordered),
                "refusal": None,
            }
        except (AuthorizationError, ActivityPersistenceError) as exc:
            return {
                **envelope_base,
                "kind": "activity_row" if request["activity_id"] is not None else "activity_page",
                "mode": "single" if request["activity_id"] is not None else "page",
                "rows": [],
                "count": 0,
                "found": False if request["activity_id"] is not None else None,
                "refusal": _read_refusal(exc),
            }

    return AIActionToolDefinition(
        tool_name="activity.read",
        action="read",
        resource_domain="activities",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project's activities as the Activity Table holds them: one bounded, sorted, "
            "filtered page of Activity Master rows, or one activity's whole row when activity_id is "
            "given. Filters are a WBS id, Status, Status Code and a quick search over id, name and "
            "short name; sorting is over the stored value, blanks last, ties by activity id. "
            "Limited WBS Read applies: a hidden activity is indistinguishable from a missing one. "
            "Needs the project read grant; it never writes and it does not group by WBS."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "activity_id": {"type": "string", "minLength": 1},
                "wbs_id": {"type": "string", "minLength": 1},
                "status": {"type": "string", "enum": list(ACTIVITY_READ_STATUSES)},
                "status_code": {"type": "string", "enum": list(ACTIVITY_READ_STATUS_CODES)},
                "search": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": ACTIVITY_READ_SEARCH_MAX_CHARS,
                },
                "sort": {"type": "string", "enum": list(ACTIVITY_READ_SORTS)},
                "direction": {"type": "string", "enum": list(ACTIVITY_READ_DIRECTIONS)},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": ACTIVITY_READ_MAX_LIMIT,
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": ACTIVITY_READ_MAX_OFFSET,
                },
            },
        },
    )


def build_activity_read_runtime(
    *,
    activity_master_repository: ActivityMasterRepository,
    authorization_policy: AuthorizationPolicy,
    permission_adapter: AIToolPermissionAdapter,
    transaction_manager: object,
    clock: Callable[[], datetime] | None = None,
    checkout_lease: ProjectCheckoutLease | None = None,
    wbs_repository: WBSMasterRepository | None = None,
    project_access: object | None = None,
) -> AIActionRuntime:
    """Compose the activity read over the same Activity Master API the writes use.

    Unlike the create runtime this one accepts a repository whose ``connection`` is not a
    ``sqlite3.Connection``: the read issues no DDL and writes no row, so the storage-adapter
    split that forces the write side onto one engine does not apply to it. That is why the
    deployed Postgres runtime gains ``activity.read`` where it cannot gain ``progress.read``.
    """
    connection = getattr(transaction_manager, "connection", None)
    repository_connection = getattr(activity_master_repository, "connection", None)
    if connection is None or repository_connection is not connection:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_TRANSACTION_CONNECTION_MISMATCH")

    if isinstance(activity_master_repository, SQLiteActivityMasterRepository):
        runtime_store = SQLiteAIActionRuntimeStore(connection)
        idempotency_store = SQLiteAIActionExecutionIdempotencyStore(connection)
    elif isinstance(activity_master_repository, PostgresActivityMasterRepository):
        runtime_store = PostgresAIActionRuntimeStore(connection)
        idempotency_store = PostgresAIActionExecutionIdempotencyStore(connection)
    else:
        raise AIActionRuntimeError("AI_ACTION_ACTIVITY_TOOL_STORAGE_ADAPTER_UNSUPPORTED")

    tool = build_activity_read_tool(
        activity_api=P6ActivityMasterAPI(
            activity_master_repository,
            authorization_policy,
            checkout_lease=checkout_lease,
            wbs_repository=wbs_repository,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
        project_access=project_access,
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
    "ACTIVITY_READ_DEFAULT_LIMIT",
    "ACTIVITY_READ_DEFAULTS",
    "ACTIVITY_READ_MAX_LIMIT",
    "ACTIVITY_READ_MAX_OFFSET",
    "ACTIVITY_READ_SORTS",
    "ACTIVITY_READ_STATUSES",
    "ACTIVITY_READ_STATUS_CODES",
    "ACTIVITY_READ_TOOL_CONTRACT_VERSION",
    "build_activity_create_tool",
    "build_activity_create_runtime",
    "build_activity_update_tool",
    "build_activity_update_runtime",
    "build_activity_delete_tool",
    "build_activity_delete_runtime",
    "build_activity_read_tool",
    "build_activity_read_runtime",
]
