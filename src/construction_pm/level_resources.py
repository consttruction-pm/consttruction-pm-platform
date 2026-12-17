"""Tools > Level Resources (Help G57535-02 Ch.6, printed pages 36-40).

The catalogue the Level Resources dialog reads before it runs. The dialog's
Run is not a second scheduler: it persists the dialog's options through the
project schedule settings contract (``p6-project-schedule-settings-api.v1``,
CAS on ``record_revision``), publishes the snapshot and executes Schedule
Query, the one route that owns resource leveling and writes the immutable
leveling log (SCH-005). This module serves only what the dialog needs to be a
Help-shaped Level Resources dialog: the stored leveling defaults, the
project's resources, and the Leveling Priorities vocabulary with the fields
this engine actually applies.

Help basis (docs/reference/help/engineering-v26/pages.txt, chapter 6): the
dialog controls (Consider Assignments in Other Projects..., Preserve Scheduled
Early and Late Dates, Level All Resources / Select Resources, the Leveling
Priorities table, Level Resources Only Within Activity Total Float, Preserve
Minimum Float When Leveling, Max Percent to Overallocate Resources; printed
pp.36-37) and the table rows (printed p.37). Help's "Log to File" maps to the
leveling-log register (``leveling_log.py``): the register is written by every
leveled run, so the dialog reads the log instead of writing a file. Five of
the thirteen priority rows -- Original or Planned Duration, Planned Finish,
Project Planned Start, Project Priority, Remaining Duration -- cannot be
applied by the persisted leveling slice yet, so they are published with
``engine_applied: false`` and the dialog renders them greyed with a stated
reason instead of offering a run that would fail with
``UNSUPPORTED_LEVELING_PRIORITY``.
"""

from __future__ import annotations

from typing import Any

from construction_pm.application.authorization import AuthorizationContext
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_resource_master_api import P6ResourceAPI
from construction_pm.p6_schedule_snapshot_publication_api import (
    P6ScheduleSnapshotPublicationAPI,
)
from construction_pm.project_schedule_settings_repository import (
    _schedule_options_payload,
)
from construction_pm.scheduling.leveling_boundary import (
    SCHEDULER_LEVELING_PRIORITY_FIELDS,
)
from construction_pm.scheduling.schedule_options import ScheduleOptions

LEVEL_RESOURCES_CONTRACT = "p6-level-resources.v1"
LEVEL_RESOURCES_KIND = "level_resources_catalogue"

# The dialog's slice of ScheduleOptions: exactly the stored controls Help draws
# in the Level Resources dialog. ``priority_list`` entries carry
# {field_name, sort_order}; ``resource_list`` is the Select Resources box.
LEVELING_OPTION_KEYS = (
    "external_project_priority_limit",
    "preserve_scheduled_early_and_late_dates",
    "level_all_resources",
    "resource_list",
    "priority_list",
    "min_float_to_preserve",
    "over_allocation_percentage",
    "level_within_float",
)

SORT_ORDERS = ("ascending", "descending")


def _priority_row(help_name: str, option_value: str) -> dict[str, Any]:
    return {
        "help_name": help_name,
        "option_value": option_value,
        "engine_applied": option_value in SCHEDULER_LEVELING_PRIORITY_FIELDS,
    }


# Help G57535-02 Ch.6, the "Priority / Ascending / Descending" table (printed
# p.37), in the order the dialog renders it. ``option_value`` is the normalized
# field name the Shared Core accepts (leveling_boundary._map_priority_list
# normalizes with strip/lower/underscore too).
HELP_LEVELING_PRIORITIES: tuple[dict[str, Any], ...] = (
    _priority_row("Activity ID", "activity_id"),
    _priority_row("Activity Priority", "activity_priority"),
    _priority_row("Early Finish", "early_finish"),
    _priority_row("Early Start", "early_start"),
    _priority_row("Free Float", "free_float"),
    _priority_row("Late Finish", "late_finish"),
    _priority_row("Late Start", "late_start"),
    _priority_row("Original or Planned Duration", "original_or_planned_duration"),
    _priority_row("Planned Finish", "planned_finish"),
    _priority_row("Project Planned Start", "project_planned_start"),
    _priority_row("Project Priority", "project_priority"),
    _priority_row("Remaining Duration", "remaining_duration"),
    _priority_row("Total Float", "total_float"),
)


def _default_leveling_options() -> dict[str, Any]:
    """The engine's own defaults, read from the ScheduleOptions dataclass."""
    payload = _schedule_options_payload(ScheduleOptions())
    return {key: payload[key] for key in LEVELING_OPTION_KEYS}


def _normalize_field_name(value: Any) -> str:
    return str(value).strip().lower().replace(" ", "_")


def _stored_priority_rows(raw: Any) -> list[dict[str, Any]]:
    """The stored Leveling Priorities rows, each annotated with engine_applied.

    A stored row whose field the engine cannot apply stays in the list (it is
    what the operator saved) but is marked, so the dialog can state the gap
    rather than send a run that fails with ``UNSUPPORTED_LEVELING_PRIORITY``.
    """
    if not isinstance(raw, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        field_name = item.get("field_name")
        rows.append(
            {
                "field_name": field_name,
                "sort_order": item.get("sort_order"),
                "engine_applied": _normalize_field_name(field_name)
                in SCHEDULER_LEVELING_PRIORITY_FIELDS,
            }
        )
    return rows


def build_level_resources_catalogue(
    *,
    scope: BackendScope,
    auth_context: AuthorizationContext,
    settings_api: P6ScheduleSnapshotPublicationAPI,
    resource_api: P6ResourceAPI,
) -> dict[str, Any]:
    """Read what the Level Resources dialog opens with, over the real boundaries.

    Authorization and scope checks are the stored boundaries' own: the settings
    API requires scheduling permission and refuses cross-scope reads, and the
    resource API applies PROJECT_READ plus resource security. This function
    adds no privilege of its own and never writes.
    """
    settings = settings_api.get_settings(scope, auth_context=auth_context)
    if settings is None:
        options = _default_leveling_options()
        options_source = "defaults"
        record_revision: int | None = None
        project_leveling_priority: int | None = None
    else:
        stored = settings.get("schedule_options")
        stored = stored if isinstance(stored, dict) else {}
        options = {key: stored.get(key) for key in LEVELING_OPTION_KEYS}
        options_source = "stored"
        record_revision = settings.get("record_revision")
        project_leveling_priority = settings.get("project_leveling_priority")

    resources = []
    for row in resource_api.list(
        scope.tenant_id,
        scope.project_id,
        scope.project_revision,
        auth_context=auth_context,
    ):
        # The resource API's DTO nests the record under "resource" (p6-resource
        # contract); the catalogue publishes the flat Select Resources row.
        record = row.get("resource") if isinstance(row.get("resource"), dict) else row
        resources.append(
            {
                "resource_id": record.get("resource_id"),
                "name": record.get("name"),
                "resource_type": record.get("resource_type"),
                "parent_resource_id": record.get("parent_resource_id"),
                "is_active": record.get("is_active"),
            }
        )

    return {
        "contract_version": LEVEL_RESOURCES_CONTRACT,
        "kind": LEVEL_RESOURCES_KIND,
        "scope": {
            "tenant_id": scope.tenant_id,
            "project_id": scope.project_id,
            "project_revision": scope.project_revision,
        },
        "record_revision": record_revision,
        "project_leveling_priority": project_leveling_priority,
        "options": options,
        "options_source": options_source,
        "stored_priority_list": _stored_priority_rows(options.get("priority_list")),
        "resources": resources,
        "leveling_priorities": list(HELP_LEVELING_PRIORITIES),
        "sort_orders": list(SORT_ORDERS),
        "leveling_log_base_path": f"/api/projects/{scope.project_id}/p6/leveling-log",
    }
