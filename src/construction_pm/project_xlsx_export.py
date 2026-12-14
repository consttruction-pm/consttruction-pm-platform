"""Complete Engineering project XLSX export.

Exports all supported project data categories to a structured Excel workbook
with separate worksheets for each entity type. Generates from persisted canonical
data, not from import files.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any, Mapping, Sequence

from openpyxl import Workbook


SCHEMA_VERSION = "2.0"
EXPORT_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S%z"


@dataclass
class ExportManifest:
    project_id: str
    project_name: str
    export_timestamp: str
    schema_version: str
    sheets: dict[str, int] = field(default_factory=dict)
    unsupported_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "project_name": self.project_name,
            "export_timestamp": self.export_timestamp,
            "schema_version": self.schema_version,
            "sheets": self.sheets,
            "unsupported_fields": self.unsupported_fields,
            "warnings": self.warnings,
            "total_sheets": len(self.sheets),
            "total_records": sum(self.sheets.values()),
        }


@dataclass
class ProjectExportData:
    project_metadata: dict[str, Any]
    wbs: list[dict[str, Any]] = field(default_factory=list)
    activities: list[dict[str, Any]] = field(default_factory=list)
    relationships: list[dict[str, Any]] = field(default_factory=list)
    resources: list[dict[str, Any]] = field(default_factory=list)
    roles: list[dict[str, Any]] = field(default_factory=list)
    assignments: list[dict[str, Any]] = field(default_factory=list)
    calendars: list[dict[str, Any]] = field(default_factory=list)
    baselines: list[dict[str, Any]] = field(default_factory=list)
    baseline_activities: list[dict[str, Any]] = field(default_factory=list)
    expenses: list[dict[str, Any]] = field(default_factory=list)
    udfs: list[dict[str, Any]] = field(default_factory=list)
    activity_codes: list[dict[str, Any]] = field(default_factory=list)


def _safe_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float, Decimal)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (list, dict)):
        import json
        return json.dumps(value)
    return str(value)


def _write_sheet(wb: Workbook, name: str, headers: list[str], rows: list[list[Any]]) -> int:
    if name == "Project":
        ws = wb.active
    else:
        ws = wb.create_sheet(name)
    ws.append(["Schema Version", SCHEMA_VERSION])
    ws.append(headers)
    for row in rows:
        ws.append([_safe_value(v) for v in row])
    return len(rows)


def export_project_xlsx(data: ProjectExportData) -> tuple[bytes, ExportManifest]:
    wb = Workbook()
    wb.active.title = "Project"
    
    manifest = ExportManifest(
        project_id=data.project_metadata.get("id", ""),
        project_name=data.project_metadata.get("name", ""),
        export_timestamp=datetime.now().astimezone().strftime(EXPORT_TIMESTAMP_FORMAT),
        schema_version=SCHEMA_VERSION,
    )
    
    project_headers = ["id", "name", "description", "start_date", "finish_date", 
                       "data_date", "calendar_id", "status", "business_domain"]
    project_row = [[
        data.project_metadata.get("id"),
        data.project_metadata.get("name"),
        data.project_metadata.get("description"),
        data.project_metadata.get("start_date"),
        data.project_metadata.get("finish_date"),
        data.project_metadata.get("data_date"),
        data.project_metadata.get("calendar_id"),
        data.project_metadata.get("status"),
        data.project_metadata.get("business_domain"),
    ]]
    manifest.sheets["Project"] = _write_sheet(wb, "Project", project_headers, project_row)
    
    if data.wbs:
        wbs_headers = ["id", "code", "name", "parent_id", "sequence_number"]
        wbs_rows = [[w.get(h) for h in wbs_headers] for w in data.wbs]
        manifest.sheets["WBS"] = _write_sheet(wb, "WBS", wbs_headers, wbs_rows)
    
    if data.activities:
        act_headers = ["id", "activity_id", "name", "wbs_id", "status", "type",
                       "start_date", "finish_date", "duration_hours", "percent_complete",
                       "constraint_type", "constraint_date", "calendar_id"]
        act_rows = [[a.get(h) for h in act_headers] for a in data.activities]
        manifest.sheets["Activities"] = _write_sheet(wb, "Activities", act_headers, act_rows)
    
    if data.relationships:
        rel_headers = ["id", "predecessor_id", "successor_id", "type", "lag_hours", "lead_hours"]
        rel_rows = [[r.get(h) for h in rel_headers] for r in data.relationships]
        manifest.sheets["Relationships"] = _write_sheet(wb, "Relationships", rel_headers, rel_rows)
    
    if data.resources:
        res_headers = ["id", "code", "name", "type", "unit", "rate", "max_units", "calendar_id"]
        res_rows = [[r.get(h) for h in res_headers] for r in data.resources]
        manifest.sheets["Resources"] = _write_sheet(wb, "Resources", res_headers, res_rows)
    
    if data.roles:
        role_headers = ["id", "code", "name", "parent_id", "description"]
        role_rows = [[r.get(h) for h in role_headers] for r in data.roles]
        manifest.sheets["Roles"] = _write_sheet(wb, "Roles", role_headers, role_rows)
    
    if data.assignments:
        asgn_headers = ["id", "activity_id", "resource_id", "role_id", "planned_units",
                        "actual_units", "remaining_units", "planned_cost", "actual_cost"]
        asgn_rows = [[a.get(h) for h in asgn_headers] for a in data.assignments]
        manifest.sheets["Assignments"] = _write_sheet(wb, "Assignments", asgn_headers, asgn_rows)
    
    if data.calendars:
        cal_headers = ["id", "name", "working_weekdays", "hours_per_day", "parent_id", "holidays"]
        cal_rows = [[c.get(h) for h in cal_headers] for c in data.calendars]
        manifest.sheets["Calendars"] = _write_sheet(wb, "Calendars", cal_headers, cal_rows)
    
    if data.baselines:
        bl_headers = ["id", "name", "type", "source_revision", "created_at", "notes"]
        bl_rows = [[b.get(h) for h in bl_headers] for b in data.baselines]
        manifest.sheets["Baselines"] = _write_sheet(wb, "Baselines", bl_headers, bl_rows)
    
    if data.baseline_activities:
        bla_headers = ["baseline_id", "activity_id", "start_date", "finish_date", 
                       "duration_hours", "percent_complete"]
        bla_rows = [[b.get(h) for h in bla_headers] for b in data.baseline_activities]
        manifest.sheets["BaselineActivities"] = _write_sheet(wb, "BaselineActivities", bla_headers, bla_rows)
    
    if data.expenses:
        exp_headers = ["id", "activity_id", "name", "amount", "cost_account", "date"]
        exp_rows = [[e.get(h) for h in exp_headers] for e in data.expenses]
        manifest.sheets["Expenses"] = _write_sheet(wb, "Expenses", exp_headers, exp_rows)
    
    if data.udfs:
        udf_headers = ["entity_type", "entity_id", "field_name", "field_type", "value"]
        udf_rows = [[u.get(h) for h in udf_headers] for u in data.udfs]
        manifest.sheets["UDFs"] = _write_sheet(wb, "UDFs", udf_headers, udf_rows)
    
    if data.activity_codes:
        ac_headers = ["activity_id", "code_type", "code_value"]
        ac_rows = [[a.get(h) for h in ac_headers] for a in data.activity_codes]
        manifest.sheets["ActivityCodes"] = _write_sheet(wb, "ActivityCodes", ac_headers, ac_rows)
    
    output = BytesIO()
    wb.save(output)
    return output.getvalue(), manifest
