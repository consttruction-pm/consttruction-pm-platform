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
        if not any(
            field in payload
            for field in ("working_weekdays", "holidays", "daily_intervals", "time_period_factors")
        ):
            return "no_changes_specified", None
        # ``_definition_from_payload`` refuses a definition without a working week, so an
        # holidays-only call could never store anything; naming that here turns a 500-class API
        # error into a decidable refusal before the write is attempted.
        if "working_weekdays" not in payload:
            return "working_weekdays_required", None
        revision = payload.get("expected_revision")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            return "expected_revision_required", None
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

        # One payload shape, taken straight from the caller's fields: the calendar definition the
        # platform stores is the canonical snapshot its evaluator consumes, and
        # ``_definition_from_payload`` rejects any field outside
        # ``kind/system/working_weekdays/holidays/daily_intervals/time_period_factors``. Nothing here
        # is rewritten into a second representation, and nothing is invented for a field the caller
        # left out beyond the parser's own defaults.
        definition: dict[str, Any] = {
            "working_weekdays": list(payload["working_weekdays"]),
            "holidays": list(payload.get("holidays", [])),
        }
        for field in ("daily_intervals", "time_period_factors"):
            if field in payload:
                definition[field] = payload[field]

        result = calendar_working_days_update.calendar_api.save_definition(
            scope,
            calendar_id,
            calendar_version,
            definition,
            expected_revision=payload["expected_revision"],
            auth_context=auth_context,
        )

        calendar = result["calendar"]
        return {
            "contract_version": result["contract_version"],
            "kind": "calendar_definition_stored",
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "calendar_id": calendar["calendar_id"],
            "calendar_version": calendar["calendar_version"],
            "record_revision": calendar["record_revision"],
            "schedulable": result["schedulable"],
            "definition": result["definition"],
        }

    return {
        "tool_name": "calendar.working_days.update",
        "action": "write",
        "resource_domain": "calendar",
        "requires_human_approval": True,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Store the working week a project calendar counts: which weekdays are "
            "working days, and which dates are holidays. This seals the calendar's "
            "definition under its record revision. A stored definition is immutable "
            "because published snapshots reference that exact version, so a real "
            "change needs a new calendar version, and repeating the same payload "
            "changes nothing. Day-level exceptions are a separate layer and are not "
            "accepted here. Needs human approval: durations depend on the result."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["calendar_id", "expected_revision", "working_weekdays"],
            "properties": {
                "calendar_id": {"type": "string", "minLength": 1},
                "calendar_version": {"type": "string", "minLength": 1},
                "expected_revision": {"type": "integer", "minimum": 1},
                "working_weekdays": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 7,
                    "uniqueItems": True,
                    "items": {"type": "integer", "minimum": 0, "maximum": 6},
                },
                "holidays": {
                    "type": "array",
                    "maxItems": 3660,
                    "items": {"type": "string", "minLength": 10, "maxLength": 10},
                },
                "daily_intervals": {
                    "type": "array",
                    "maxItems": 240,
                    "items": {"type": "object", "additionalProperties": True},
                },
                "time_period_factors": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "hours_per_day",
                        "hours_per_week",
                        "hours_per_month",
                        "hours_per_year",
                    ],
                    "properties": {
                        # The snapshot stores each factor as the ``str`` of a ``Decimal``, which is
                        # the form ``calendar.working_days`` reads back and must resend unchanged for
                        # an identical re-submit to stay idempotent.
                        "hours_per_day": {"type": "string", "minLength": 1},
                        "hours_per_week": {"type": "string", "minLength": 1},
                        "hours_per_month": {"type": "string", "minLength": 1},
                        "hours_per_year": {"type": "string", "minLength": 1},
                    },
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
