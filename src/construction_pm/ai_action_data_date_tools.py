"""AI Action tools for Data Date Management.

Reads the current data date from project schedule settings and updates it while
preserving all other settings. The data date is the point in time through which
actual progress has been recorded; changing it triggers a schedule recalculation.

Tools:
- ``project.data_date.read``: Read the current data date (read tool, no approval)
- ``project.data_date.update``: Update the data date (write tool, requires approval)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_schedule_snapshot_publication_api import P6ScheduleSnapshotPublicationAPI
from .project_schedule_settings_repository import (
    ProjectScheduleSettings,
    ProjectScheduleSettingsPersistenceError,
)


class DataDateReadDependencies:
    """Dependencies for the project.data_date.read tool."""

    def __init__(
        self,
        schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    ) -> None:
        self.schedule_publication_api = schedule_publication_api


class DataDateUpdateDependencies:
    """Dependencies for the project.data_date.update tool."""

    def __init__(
        self,
        schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    ) -> None:
        self.schedule_publication_api = schedule_publication_api


def build_project_data_date_read_tool(
    *,
    data_date_read: DataDateReadDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the project.data_date.read AI Action tool."""

    connection = getattr(transaction_manager, "connection", None)
    api_connection = None
    if data_date_read.schedule_publication_api is not None:
        api_connection = getattr(
            data_date_read.schedule_publication_api.project_schedule_settings_repository,
            "connection",
            None,
        )
    if connection is not None and api_connection is not None and connection is not api_connection:
        raise RuntimeError("SPLIT_CONNECTION")

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        settings = data_date_read.schedule_publication_api.get_settings(
            scope,
            auth_context=auth_context,
        )
        if settings is None:
            return {
                "contract_version": "project-data-date-api.v1",
                "kind": "project_data_date",
                "scope": {
                    "tenant_id": scope.tenant_id,
                    "project_id": scope.project_id,
                    "project_revision": scope.project_revision,
                },
                "data_date": None,
                "has_settings": False,
            }
        schedule_options = settings.get("schedule_options", {})
        data_date = schedule_options.get("data_date")
        return {
            "contract_version": "project-data-date-api.v1",
            "kind": "project_data_date",
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "data_date": data_date,
            "has_settings": True,
        }

    return {
        "tool_name": "project.data_date.read",
        "action": "read",
        "resource_domain": "project",
        "requires_human_approval": False,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Read the project's current data date - the point in time through "
            "which actual progress is recorded - from its schedule settings. "
            "Reports ``has_settings: false`` when the project has no schedule "
            "settings row yet."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [],
            "properties": {},
        },
    }


def build_project_data_date_update_tool(
    *,
    data_date_update: DataDateUpdateDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the project.data_date.update AI Action tool."""

    connection = getattr(transaction_manager, "connection", None)
    api_connection = None
    if data_date_update.schedule_publication_api is not None:
        api_connection = getattr(
            data_date_update.schedule_publication_api.project_schedule_settings_repository,
            "connection",
            None,
        )
    if connection is not None and api_connection is not None and connection is not api_connection:
        raise RuntimeError("SPLIT_CONNECTION")

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is None:
            return "payload_required", None
        data_date_str = payload.get("data_date")
        if data_date_str is None:
            return "data_date_required", None
        try:
            date.fromisoformat(data_date_str)
        except (ValueError, TypeError):
            return "invalid_data_date_format", None
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        assert payload is not None
        data_date_str = payload["data_date"]
        new_data_date = date.fromisoformat(data_date_str)

        settings = data_date_update.schedule_publication_api.get_settings(
            scope,
            auth_context=auth_context,
        )
        if settings is None:
            raise ProjectScheduleSettingsPersistenceError("SETTINGS_NOT_FOUND")

        from .scheduling.schedule_options import (
            ScheduleOptions,
            ScheduleMode,
            CriticalActivityPathType,
            TotalFloatCalculationType,
            OutOfSequenceScheduleType,
            StartToStartLagCalculationType,
        )
        from .scheduling.calendar_context import CalendarReference, RelationshipLagCalendar
        from .scheduling.calendar_system import CalendarSystem
        from .scheduling.authoritative_schedule import AuthoritativeScheduleMode

        current_options = settings.get("schedule_options", {})

        # Build updated options preserving all existing values except data_date
        updated_options = ScheduleOptions(
            mode=ScheduleMode(current_options.get("mode", ScheduleMode.EARLIEST.value)),
            compute_total_float_type=TotalFloatCalculationType(
                current_options.get(
                    "compute_total_float_type", TotalFloatCalculationType.START_FLOAT.value
                )
            ),
            critical_activity_float_threshold=current_options.get("critical_activity_float_threshold", 0.0),
            critical_activity_path_type=CriticalActivityPathType(
                current_options.get(
                    "critical_activity_path_type", CriticalActivityPathType.CRITICAL_FLOAT.value
                )
            ),
            make_open_ended_activities_critical=current_options.get("make_open_ended_activities_critical", False),
            multiple_float_paths_enabled=current_options.get("multiple_float_paths_enabled", False),
            maximum_multiple_float_paths=current_options.get("maximum_multiple_float_paths", 0),
            multiple_float_paths_ending_activity_object_id=current_options.get("multiple_float_paths_ending_activity_object_id"),
            multiple_float_paths_ending_activity_short_name=current_options.get("multiple_float_paths_ending_activity_short_name"),
            multiple_float_paths_use_total_float=current_options.get("multiple_float_paths_use_total_float", True),
            min_float_to_preserve=current_options.get("min_float_to_preserve", 0),
            out_of_sequence_schedule_type=OutOfSequenceScheduleType(
                current_options.get(
                    "out_of_sequence_schedule_type", OutOfSequenceScheduleType.RETAINED_LOGIC.value
                )
            ),
            start_to_start_lag_calculation_type=StartToStartLagCalculationType(
                current_options.get(
                    "start_to_start_lag_calculation_type",
                    StartToStartLagCalculationType.EARLY_START.value,
                )
            ),
            # Help v26 "Calendar for scheduling Relationship Lag" (engineering-v26 pages.txt:32043-32048, printed p. 78 of 187): "If you do not select a calendar, Successor Activity Calendar is used to calculate lag."
            relationship_lag_calendar=RelationshipLagCalendar(
                current_options.get(
                    "relationship_lag_calendar", RelationshipLagCalendar.SUCCESSOR.value
                )
            ),
            use_expected_finish_dates=current_options.get("use_expected_finish_dates", False),
            recalculate_resource_costs=current_options.get("recalculate_resource_costs", False),
            calculate_float_based_on_finish_date=current_options.get("calculate_float_based_on_finish_date", False),
            ignore_other_project_relationships=current_options.get("ignore_other_project_relationships", False),
            include_external_res_ass=current_options.get("include_external_res_ass", False),
            level_all_resources=current_options.get("level_all_resources", False),
            level_within_float=current_options.get("level_within_float", False),
            over_allocation_percentage=current_options.get("over_allocation_percentage", 0.0),
            resource_list=tuple(current_options["resource_list"]) if current_options.get("resource_list") else None,
            priority_list=tuple(current_options["priority_list"]) if current_options.get("priority_list") else None,
            external_project_priority_limit=current_options.get("external_project_priority_limit", 0),
            preserve_scheduled_early_and_late_dates=current_options.get("preserve_scheduled_early_and_late_dates", False),
            data_date=new_data_date,
        )

        updated_settings = ProjectScheduleSettings(
            scope=scope,
            mode=AuthoritativeScheduleMode(
                settings.get("mode", AuthoritativeScheduleMode.DATE_BASED.value)
            ),
            project_calendar=CalendarReference(
                calendar_id=settings["project_calendar"]["calendar_id"],
                calendar_version=settings["project_calendar"]["calendar_version"],
                kind=settings["project_calendar"]["kind"],
                system=CalendarSystem(settings["project_calendar"]["system"]),
            ),
            project_start=date.fromisoformat(settings["project_start"]),
            project_finish=(
                date.fromisoformat(settings["project_finish"])
                if settings.get("project_finish")
                else None
            ),
            schedule_options=updated_options,
            project_leveling_priority=settings.get("project_leveling_priority", 50),
            record_revision=settings.get("record_revision", 0),
        )

        result = data_date_update.schedule_publication_api.save_settings(
            scope,
            settings=updated_settings,
            expected_revision=settings.get("record_revision", 0),
            auth_context=auth_context,
        )

        return {
            "contract_version": "project-data-date-api.v1",
            "kind": "project_data_date_updated",
            "scope": {
                "tenant_id": result["scope"]["tenant_id"],
                "project_id": result["scope"]["project_id"],
                "project_revision": result["scope"]["project_revision"],
            },
            "record_revision": result["record_revision"],
            "data_date": new_data_date.isoformat(),
        }

    return {
        "tool_name": "project.data_date.update",
        "action": "write",
        "resource_domain": "project",
        "requires_human_approval": True,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Move the project's data date to an ISO calendar date, preserving "
            "every other schedule option. Changing the data date triggers a "
            "schedule recalculation and requires the project's schedule "
            "permission plus human approval."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["data_date"],
            "properties": {
                "data_date": {"type": "string", "minLength": 10, "maxLength": 10},
            },
        },
    }


__all__ = [
    "DataDateReadDependencies",
    "DataDateUpdateDependencies",
    "build_project_data_date_read_tool",
    "build_project_data_date_update_tool",
]
