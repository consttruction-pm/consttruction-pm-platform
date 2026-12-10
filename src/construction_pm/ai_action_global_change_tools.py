"""AI Action tools for Global Change.

Wraps :class:`GlobalChangeService` to expose three tools through the AI runtime:

- ``global_change.preview``: Evaluate a change plan and return a preview with
  before/after rows and a single-use token (read tool, no approval).
- ``global_change.execute``: Apply a previously previewed change using its token
  (write tool, requires explicit approval).
- ``change.history.read``: Read the audit trail of applied changes, either a
  list of recent runs or a single run with full before/after entries (read tool,
  no approval).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .global_change_api import GlobalChangeError, GlobalChangeService


class GlobalChangeReadDependencies:
    """Dependencies shared by the preview and history read tools."""

    def __init__(self, service: GlobalChangeService) -> None:
        self.service = service


class GlobalChangeExecuteDependencies:
    """Dependencies for the global_change.execute write tool."""

    def __init__(self, service: GlobalChangeService) -> None:
        self.service = service


def _convert_decimals(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _convert_decimals(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_convert_decimals(item) for item in value]
    return value


def build_global_change_preview_tool(
    *,
    global_change_read: GlobalChangeReadDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the global_change.preview AI Action tool."""

    connection = getattr(transaction_manager, "connection", None)
    service_connection = getattr(
        getattr(global_change_read.service, "_activities", None), "connection", None
    )
    if connection is not None and service_connection is not None and connection is not service_connection:
        raise RuntimeError("SPLIT_CONNECTION")

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is None:
            return "payload_required", None
        plan = payload.get("plan")
        if plan is None:
            return "plan_required", None
        if not isinstance(plan, dict):
            return "plan_must_be_object", None
        if plan.get("contract_version") is None:
            return "contract_version_required", None
        if plan.get("subject") is None:
            return "subject_required", None
        if plan.get("filter") is None:
            return "filter_required", None
        if plan.get("action") is None:
            return "action_required", None
        if plan.get("expected_revision") is None:
            return "expected_revision_required", None
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        assert payload is not None
        plan = payload["plan"]
        if "expected_revision" not in plan or plan["expected_revision"] is None:
            plan = {**plan, "expected_revision": scope.project_revision}
        try:
            result = global_change_read.service.preview(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_id=auth_context.user_id,
                plan=plan,
            )
        except GlobalChangeError as exc:
            raise GlobalChangeError(exc.code, exc.status, exc.detail) from exc
        return _convert_decimals(result)

    return {
        "tool_name": "global_change.preview",
        "action": "read",
        "resource_domain": "global_change",
        "requires_human_approval": False,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Evaluate a global change plan against the project's activities and "
            "return the before/after rows it would write, plus the single-use "
            "preview token that global_change.execute needs. Nothing is written: "
            "the plan is matched, arithmetic is run, and the result is a "
            "proposal the user approves. Needs the project read permission."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["plan"],
            "properties": {
                "plan": {"type": "object", "additionalProperties": True},
            },
        },
    }


def build_global_change_execute_tool(
    *,
    global_change_execute: GlobalChangeExecuteDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the global_change.execute AI Action tool."""

    connection = getattr(transaction_manager, "connection", None)
    service_connection = getattr(
        getattr(global_change_execute.service, "_activities", None), "connection", None
    )
    if connection is not None and service_connection is not None and connection is not service_connection:
        raise RuntimeError("SPLIT_CONNECTION")

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is None:
            return "payload_required", None
        if not payload.get("preview_token"):
            return "preview_token_required", None
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        assert payload is not None
        preview_token = payload["preview_token"]
        idempotency_key = payload.get("idempotency_key")
        try:
            result = global_change_execute.service.apply(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_id=auth_context.user_id,
                preview_token=preview_token,
                idempotency_key=idempotency_key,
            )
        except GlobalChangeError as exc:
            raise GlobalChangeError(exc.code, exc.status, exc.detail) from exc
        return _convert_decimals(result)

    return {
        "tool_name": "global_change.execute",
        "action": "write",
        "resource_domain": "global_change",
        "requires_human_approval": True,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Apply a global change that global_change.preview already evaluated, "
            "identified by its single-use preview token. An unknown, expired or "
            "already-consumed token is refused, so nothing can be written that "
            "was not previewed first. Needs the project write permission and "
            "explicit human approval."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["preview_token"],
            "properties": {
                "preview_token": {"type": "string", "minLength": 1},
                "idempotency_key": {"type": "string", "minLength": 1},
            },
        },
    }


def build_change_history_read_tool(
    *,
    global_change_read: GlobalChangeReadDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the change.history.read AI Action tool."""

    connection = getattr(transaction_manager, "connection", None)
    service_connection = getattr(
        getattr(global_change_read.service, "_activities", None), "connection", None
    )
    if connection is not None and service_connection is not None and connection is not service_connection:
        raise RuntimeError("SPLIT_CONNECTION")

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is not None:
            run_id = payload.get("run_id")
            if run_id is not None and not isinstance(run_id, str):
                return "run_id_must_be_string", None
            limit = payload.get("limit")
            if limit is not None:
                if isinstance(limit, bool) or not isinstance(limit, int):
                    return "limit_must_be_integer", None
                if limit < 1 or limit > 200:
                    return "limit_out_of_range", None
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        payload = payload or {}
        run_id = payload.get("run_id")
        if run_id:
            try:
                result = global_change_read.service.read_run(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    run_id=run_id,
                )
            except GlobalChangeError as exc:
                raise GlobalChangeError(exc.code, exc.status, exc.detail) from exc
            return _convert_decimals(result)
        limit = payload.get("limit", 50)
        try:
            runs = global_change_read.service.list_runs(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                limit=limit,
            )
        except GlobalChangeError as exc:
            raise GlobalChangeError(exc.code, exc.status, exc.detail) from exc
        return {
            "contract_version": "p6-global-change-api.v1",
            "kind": "global_change_run_list",
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
            },
            "runs": _convert_decimals(runs),
            "count": len(runs),
        }

    return {
        "tool_name": "change.history.read",
        "action": "read",
        "resource_domain": "change_history",
        "requires_human_approval": False,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Read the audit trail of applied global changes: a list of recent "
            "runs, or one run with its full before/after entries when run_id is "
            "given. Reports only runs the project actually has. Needs the "
            "project read permission."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [],
            "properties": {
                "run_id": {"type": "string", "minLength": 1},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200},
            },
        },
    }


__all__ = [
    "GlobalChangeReadDependencies",
    "GlobalChangeExecuteDependencies",
    "build_global_change_preview_tool",
    "build_global_change_execute_tool",
    "build_change_history_read_tool",
]
