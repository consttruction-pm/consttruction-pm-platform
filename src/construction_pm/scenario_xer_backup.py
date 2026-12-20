"""XER backup of a source project taken before a reflection merge (DEC-022).

Help's Preview Changes to Project dialog offers, under *Prior to merging*, a
"Create a backup file (.xer)" check box: the backed-up project can be used to
rollback the source after the merge through an XER import. This module builds
that document from the source project's authoritative stores with the
repository's own XER codec, so the check box produces a real file instead of
being refused (DEC-004).

The backup covers the tables the scenario service reads and merges: PROJECT,
PROJWBS, WBSMILESTONE, TASK and TASKPRED. Every value is serialized to the
string form the XER codec writes, and the document round-trips through
:class:`~construction_pm.p6_xer_codec.P6XerCodec` unchanged.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Any

from .backend_p0.models import BackendScope
from .p6_interchange_mapping import P6InterchangeResult
from .p6_xer_codec import P6XerCodec

XER_BACKUP_FORMAT = "XER_PROJECT"
XER_BACKUP_ENCODING = "utf-8"
XER_BACKUP_TABLES = ("PROJECT", "PROJWBS", "WBSMILESTONE", "TASK", "TASKPRED")


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return value
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def _row(table: str, values: dict[str, Any]) -> P6InterchangeResult:
    return P6InterchangeResult(
        values={key: _cell(item) for key, item in values.items()},
        extensions={"p6.xer.table": table},
    )


def xer_backup_name(project_id: str, moment: datetime) -> str:
    """Deterministic backup file name: ``<project>-backup-<UTC stamp>.xer``."""

    stamp = moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{project_id}-backup-{stamp}.xer"


def _rows(
    *,
    source: Any,
    scope: BackendScope,
    wbs: Any,
    activities: Any,
    relationships: Any,
) -> tuple[tuple[P6InterchangeResult, ...], dict[str, int]]:
    results: list[P6InterchangeResult] = []
    counts = {table: 0 for table in XER_BACKUP_TABLES}

    results.append(
        _row(
            "PROJECT",
            {
                "proj_id": source.project_id,
                "proj_short_name": source.project_id,
                "proj_name": source.name,
                "plan_start_date": source.start_date,
                "date_system": source.date_system,
                "primary_calendar_id": source.primary_calendar_id,
                "description": source.description,
                "status": source.status,
                "business_domain": source.business_domain,
                "obs_id": source.obs_id,
                "obs_responsible_manager": source.obs_responsible_manager,
                "website_url": source.website_url,
                "default_activity_type": source.default_activity_type,
                "default_percent_complete_type": source.default_percent_complete_type,
                "default_duration_type": source.default_duration_type,
                "default_cost_account_id": source.default_cost_account_id,
                "activity_id_prefix": source.activity_id_prefix,
                "activity_id_suffix": source.activity_id_suffix,
                "activity_id_increment": source.activity_id_increment,
                "increment_activity_id": source.increment_activity_id,
            },
        )
    )
    counts["PROJECT"] = 1

    wbs_nodes = tuple(wbs.list(scope))
    for node in wbs_nodes:
        results.append(
            _row(
                "PROJWBS",
                {
                    "wbs_id": node.wbs_id,
                    "proj_id": source.project_id,
                    "parent_wbs_id": node.parent_wbs_id,
                    "parent_kind": node.parent_kind,
                    "wbs_code": node.code,
                    "wbs_name": node.name,
                    "seq_num": node.sequence_number,
                    "status": node.status,
                    "percent_complete_technique": node.percent_complete_technique,
                },
            )
        )
        counts["PROJWBS"] += 1
        for milestone in wbs.list_milestones(scope, node.wbs_id):
            results.append(
                _row(
                    "WBSMILESTONE",
                    {
                        "wbs_id": milestone.wbs_id,
                        "proj_id": source.project_id,
                        "milestone_id": milestone.milestone_id,
                        "milestone_name": milestone.name,
                        "weight": milestone.weight,
                        "completed": milestone.completed,
                        "seq_num": milestone.sequence_number,
                    },
                )
            )
            counts["WBSMILESTONE"] += 1

    for activity in activities.list(scope):
        results.append(
            _row(
                "TASK",
                {
                    "task_id": activity.activity_id,
                    "proj_id": source.project_id,
                    "wbs_id": activity.wbs_id,
                    "task_code": activity.activity_id,
                    "task_name": activity.name,
                    "short_name": activity.short_name,
                    "duration_value": activity.duration_value,
                    "duration_unit": activity.duration_unit,
                    "duration_type": activity.duration_type,
                    "actual_start": activity.actual_start,
                    "actual_finish": activity.actual_finish,
                    "remaining_duration": activity.remaining_duration,
                    "remaining_start": activity.remaining_start,
                    "percent_complete": activity.percent_complete,
                    "percent_complete_type": activity.percent_complete_type,
                    "expected_finish": activity.expected_finish,
                    "planned_finish": activity.planned_finish,
                    "leveling_priority": activity.leveling_priority,
                    "original_duration": activity.original_duration,
                    "activity_type": activity.activity_type,
                    "status": activity.status,
                    "status_code": activity.status_code,
                    "cost_account_id": activity.cost_account_id,
                    "suspend_date": activity.suspend_date,
                    "resume_date": activity.resume_date,
                    "primary_resource_id": activity.primary_resource_id,
                },
            )
        )
        counts["TASK"] += 1

    for relationship in relationships.list(scope):
        results.append(
            _row(
                "TASKPRED",
                {
                    "task_pred_id": relationship.relationship_id,
                    "task_id": relationship.successor_id,
                    "pred_task_id": relationship.predecessor_id,
                    "proj_id": source.project_id,
                    "pred_proj_id": source.project_id,
                    "pred_type": relationship.relationship_type,
                    "lag_val": relationship.lag_value,
                    "lag_unit": relationship.lag_unit,
                },
            )
        )
        counts["TASKPRED"] += 1

    return tuple(results), counts


def build_xer_backup(
    *,
    source: Any,
    scope: BackendScope,
    wbs: Any,
    activities: Any,
    relationships: Any,
    moment: datetime,
    include_content: bool = True,
) -> dict[str, Any]:
    """Build the source project's XER backup document from its authoritative stores.

    ``include_content=False`` is the preview shape: it reads and counts the
    tables and names the file without encoding the document for download.
    """

    rows, counts = _rows(
        source=source,
        scope=scope,
        wbs=wbs,
        activities=activities,
        relationships=relationships,
    )
    name = xer_backup_name(source.project_id, moment)
    preview = {
        "requested": True,
        "created": False,
        "would_create": True,
        "name": name,
        "format": XER_BACKUP_FORMAT,
        "encoding": XER_BACKUP_ENCODING,
        "tables": counts,
    }
    if not include_content:
        return preview
    document = P6XerCodec().encode(rows, scope)
    encoded = document.encode(XER_BACKUP_ENCODING)
    return {
        **preview,
        "created": True,
        "would_create": False,
        "bytes": len(encoded),
        "sha256": sha256(encoded).hexdigest(),
        "content": document,
    }


__all__ = [
    "XER_BACKUP_ENCODING",
    "XER_BACKUP_FORMAT",
    "XER_BACKUP_TABLES",
    "build_xer_backup",
    "xer_backup_name",
]
