"""AI Action tools for Calendar Working Days Configuration.

Reads calendar definitions and updates working days, holidays, and exceptions.
The calendar system controls how durations are calculated and which days are
working days for scheduling.

Tools:
- ``calendar.read``: Read a calendar definition (read tool, no approval)
- ``calendar.working_days.update``: Update calendar working days (write tool, requires approval)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
)
from .backend_p0.models import BackendScope
from .calendar_master_repository import CalendarMasterRepository
from .p6_calendar_api import P6CalendarAPI


class CalendarReadDependencies:
    """Dependencies for the calendar.read tool."""

    def __init__(
        self,
        calendar_api: P6CalendarAPI,
    ) -> None:
        self.calendar_api = calendar_api


class CalendarWorkingDaysUpdateDependencies:
    """Dependencies for the calendar.working_days.update tool."""

    def __init__(
        self,
        calendar_api: P6CalendarAPI,
    ) -> None:
        self.calendar_api = calendar_api


def build_calendar_read_tool(
    *,
    calendar_read: CalendarReadDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the calendar.read AI Action tool."""

    connection = getattr(transaction_manager, "connection", None)
    api_connection = None
    if calendar_read.calendar_api is not None:
        api_connection = getattr(
            calendar_read.calendar_api.calendar_repository,
            "connection",
            None,
        )
    if connection is not None and api_connection is not None and connection is not api_connection:
        raise RuntimeError("SPLIT_CONNECTION")

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is None:
            return "payload_required", None
        if "calendar_id" not in payload:
            return "calendar_id_required", None
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        assert payload is not None
        calendar_id = payload["calendar_id"]
        calendar_version = payload.get("calendar_version", "1")

        calendar = calendar_read.calendar_api.get(
            scope,
            calendar_id=calendar_id,
            calendar_version=calendar_version,
            auth_context=auth_context,
        )

        if calendar is None:
            return {
                "contract_version": "calendar-api.v1",
                "kind": "calendar",
                "scope": {
                    "tenant_id": scope.tenant_id,
                    "project_id": scope.project_id,
                    "project_revision": scope.project_revision,
                },
                "calendar_id": calendar_id,
                "calendar_version": calendar_version,
                "found": False,
            }

        return {
            "contract_version": "calendar-api.v1",
            "kind": "calendar",
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "calendar_id": calendar["calendar_id"],
            "calendar_version": calendar["calendar_version"],
            "kind": calendar["kind"],
            "name": calendar["name"],
            "base_calendar_id": calendar.get("base_calendar_id"),
            "base_calendar_version": calendar.get("base_calendar_version"),
            "calendar_type": calendar.get("calendar_type", "project"),
            "record_revision": calendar.get("record_revision", 0),
            "found": True,
        }

    return {
        "tool_name": "calendar.read",
        "action": "read",
        "resource_domain": "calendar",
        "requires_human_approval": False,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Read one calendar definition of the project: its kind, name, base "
            "calendar, calendar type and record revision. Answers "
            "``found: false`` when the identifier and version do not exist, so a "
            "missing calendar is reported instead of invented. Needs the "
            "project read permission."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["calendar_id"],
            "properties": {
                "calendar_id": {"type": "string", "minLength": 1},
                "calendar_version": {"type": "string", "minLength": 1},
            },
        },
    }


def build_calendar_working_days_update_tool(
    *,
    calendar_working_days_update: CalendarWorkingDaysUpdateDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the calendar.working_days.update AI Action tool."""

    connection = getattr(transaction_manager, "connection", None)
    api_connection = None
    if calendar_working_days_update.calendar_api is not None:
        api_connection = getattr(
            calendar_working_days_update.calendar_api.calendar_repository,
            "connection",
            None,
        )
    if connection is not None and api_connection is not None and connection is not api_connection:
        raise RuntimeError("SPLIT_CONNECTION")

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is None:
            return "payload_required", None
        if "calendar_id" not in payload:
            return "calendar_id_required", None
        if "working_weekdays" not in payload and "holidays" not in payload and "exceptions" not in payload:
            return "no_changes_specified", None
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        assert payload is not None
        calendar_id = payload["calendar_id"]
        calendar_version = payload.get("calendar_version", "1")
        expected_revision = payload.get("expected_revision", 0)

        # Get current calendar
        calendar = calendar_working_days_update.calendar_api.get(
            scope,
            calendar_id=calendar_id,
            calendar_version=calendar_version,
            auth_context=auth_context,
        )

        if calendar is None:
            from .calendar_master_repository import CalendarPersistenceError
            raise CalendarPersistenceError("CALENDAR_NOT_FOUND", calendar_id, status=404)

        # Build update payload with only the changed fields
        update_payload: dict[str, Any] = {
            "calendar_id": calendar_id,
            "calendar_version": calendar_version,
        }

        if "working_weekdays" in payload:
            update_payload["working_weekdays"] = payload["working_weekdays"]
        if "holidays" in payload:
            update_payload["holidays"] = payload["holidays"]
        if "exceptions" in payload:
            update_payload["exceptions"] = payload["exceptions"]
        if "daily_intervals" in payload:
            update_payload["daily_intervals"] = payload["daily_intervals"]
        if "time_period_factors" in payload:
            update_payload["time_period_factors"] = payload["time_period_factors"]

        result = calendar_working_days_update.calendar_api.update_definition(
            scope,
            definition=update_payload,
            expected_revision=expected_revision,
            auth_context=auth_context,
        )

        return {
            "contract_version": "calendar-api.v1",
            "kind": "calendar_updated",
            "scope": {
                "tenant_id": result["scope"]["tenant_id"],
                "project_id": result["scope"]["project_id"],
                "project_revision": result["scope"]["project_revision"],
            },
            "calendar_id": result["calendar_id"],
            "calendar_version": result["calendar_version"],
            "record_revision": result["record_revision"],
        }

    return {
        "tool_name": "calendar.working_days.update",
        "action": "write",
        "resource_domain": "calendar",
        "requires_human_approval": True,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Change which days a project calendar counts as working: the weekday "
            "pattern, holidays and single-day exceptions. At least one of "
            "working_weekdays, holidays or exceptions must be given, and only "
            "the listed fields are rewritten. Guarded by the calendar record "
            "revision and the project write permission, and it needs human "
            "approval because durations depend on the result."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["calendar_id"],
            "properties": {
                "calendar_id": {"type": "string", "minLength": 1},
                "calendar_version": {"type": "string", "minLength": 1},
                "expected_revision": {"type": "integer", "minimum": 0},
                "working_weekdays": {
                    "type": "array",
                    "minItems": 0,
                    "maxItems": 7,
                    "items": {"type": "integer", "minimum": 0, "maximum": 6},
                },
                "holidays": {
                    "type": "array",
                    "maxItems": 3660,
                    "items": {"type": "string", "minLength": 10, "maxLength": 10},
                },
                "exceptions": {
                    "type": "array",
                    "maxItems": 3660,
                    "items": {"type": "object", "additionalProperties": True},
                },
                "daily_intervals": {
                    "type": "array",
                    "maxItems": 240,
                    "items": {"type": "object", "additionalProperties": True},
                },
                "time_period_factors": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"type": "object", "additionalProperties": True},
                },
            },
        },
    }


__all__ = [
    "CalendarReadDependencies",
    "CalendarWorkingDaysUpdateDependencies",
    "build_calendar_read_tool",
    "build_calendar_working_days_update_tool",
]
