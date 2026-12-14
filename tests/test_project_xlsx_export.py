"""Tests for complete project XLSX export."""

from __future__ import annotations

from decimal import Decimal

import pytest
from openpyxl import load_workbook
from io import BytesIO

from construction_pm.project_xlsx_export import (
    ProjectExportData,
    export_project_xlsx,
    SCHEMA_VERSION,
)


def _make_full_project_data() -> ProjectExportData:
    return ProjectExportData(
        project_metadata={
            "id": "PROJ-001",
            "name": "Test Project",
            "description": "A test project for export",
            "start_date": "2026-01-01",
            "finish_date": "2026-12-31",
            "data_date": "2026-06-15",
            "calendar_id": "CAL-001",
            "status": "Active",
            "business_domain": "Construction",
        },
        wbs=[
            {"id": "WBS-1", "code": "1.0", "name": "Phase 1", "parent_id": None, "sequence_number": 1},
            {"id": "WBS-2", "code": "1.1", "name": "Foundation", "parent_id": "WBS-1", "sequence_number": 1},
        ],
        activities=[
            {
                "id": "ACT-1",
                "activity_id": "A100",
                "name": "Foundation",
                "wbs_id": "WBS-2",
                "status": "In Progress",
                "type": "Task",
                "start_date": "2026-01-20",
                "finish_date": "2026-01-25",
                "duration_hours": 120,
                "percent_complete": 50,
                "constraint_type": "FS",
                "constraint_date": None,
                "calendar_id": "CAL-001",
            },
            {
                "id": "ACT-2",
                "activity_id": "A101",
                "name": "Framing",
                "wbs_id": "WBS-2",
                "status": "Not Started",
                "type": "Task",
                "start_date": "2026-02-01",
                "finish_date": "2026-02-10",
                "duration_hours": 240,
                "percent_complete": 0,
                "constraint_type": "FS",
                "constraint_date": None,
                "calendar_id": "CAL-001",
            },
        ],
        relationships=[
            {"id": "REL-1", "predecessor_id": "ACT-1", "successor_id": "ACT-2", "type": "FS", "lag_hours": 0, "lead_hours": 0},
        ],
        resources=[
            {"id": "RES-1", "code": "LAB-001", "name": "Laborer", "type": "Labor", "unit": "hour", "rate": Decimal("25.50"), "max_units": Decimal("1.0"), "calendar_id": "CAL-001"},
        ],
        roles=[
            {"id": "ROLE-1", "code": "FOREMAN", "name": "Foreman", "parent_id": None, "description": "Site foreman"},
        ],
        assignments=[
            {"id": "ASGN-1", "activity_id": "ACT-1", "resource_id": "RES-1", "role_id": None, "planned_units": Decimal("120"), "actual_units": Decimal("60"), "remaining_units": Decimal("60"), "planned_cost": Decimal("3060.00"), "actual_cost": Decimal("1530.00")},
        ],
        calendars=[
            {"id": "CAL-001", "name": "Standard 5-day", "working_weekdays": "[0,1,2,3,4]", "hours_per_day": "8", "parent_id": None, "holidays": "[\"2026-01-01\",\"2026-12-25\"]"},
        ],
        baselines=[
            {"id": "BL-1", "name": "Project Baseline", "type": "PRIMARY", "source_revision": 0, "created_at": "2026-01-01T00:00:00", "notes": "Initial baseline"},
        ],
        baseline_activities=[
            {"baseline_id": "BL-1", "activity_id": "ACT-1", "start_date": "2026-01-20", "finish_date": "2026-01-25", "duration_hours": 120, "percent_complete": 0},
        ],
        expenses=[
            {"id": "EXP-1", "activity_id": "ACT-1", "name": "Materials", "amount": Decimal("5000.00"), "cost_account": "CA-001", "date": "2026-01-20"},
        ],
        udfs=[
            {"entity_type": "activity", "entity_id": "ACT-1", "field_name": "Priority", "field_type": "text", "value": "High"},
        ],
        activity_codes=[
            {"activity_id": "ACT-1", "code_type": "Phase", "code_value": "Foundation"},
        ],
    )


class TestCompleteProjectExport:
    def test_export_returns_bytes_and_manifest(self) -> None:
        data = _make_full_project_data()
        xlsx_bytes, manifest = export_project_xlsx(data)
        assert isinstance(xlsx_bytes, bytes)
        assert len(xlsx_bytes) > 0
        assert manifest.project_id == "PROJ-001"
        assert manifest.project_name == "Test Project"
        assert manifest.schema_version == SCHEMA_VERSION

    def test_all_sheets_present(self) -> None:
        data = _make_full_project_data()
        xlsx_bytes, manifest = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        expected_sheets = [
            "Project", "WBS", "Activities", "Relationships", "Resources",
            "Roles", "Assignments", "Calendars", "Baselines", "BaselineActivities",
            "Expenses", "UDFs", "ActivityCodes",
        ]
        for sheet in expected_sheets:
            assert sheet in wb.sheetnames, f"Missing sheet: {sheet}"

    def test_manifest_sheet_counts(self) -> None:
        data = _make_full_project_data()
        xlsx_bytes, manifest = export_project_xlsx(data)
        assert manifest.sheets["Project"] == 1
        assert manifest.sheets["WBS"] == 2
        assert manifest.sheets["Activities"] == 2
        assert manifest.sheets["Relationships"] == 1
        assert manifest.sheets["Resources"] == 1
        assert manifest.sheets["Assignments"] == 1
        assert manifest.sheets["Calendars"] == 1
        assert manifest.sheets["Baselines"] == 1
        assert manifest.sheets["BaselineActivities"] == 1
        assert manifest.sheets["Expenses"] == 1
        assert manifest.sheets["UDFs"] == 1
        assert manifest.sheets["ActivityCodes"] == 1

    def test_project_sheet_content(self) -> None:
        data = _make_full_project_data()
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        ws = wb["Project"]
        assert ws["A1"].value == "Schema Version"
        assert ws["B1"].value == SCHEMA_VERSION
        headers = [cell.value for cell in ws[2]]
        assert "id" in headers
        assert "name" in headers
        row3 = [cell.value for cell in ws[3]]
        assert row3[0] == "PROJ-001"
        assert row3[1] == "Test Project"

    def test_activities_sheet_content(self) -> None:
        data = _make_full_project_data()
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        ws = wb["Activities"]
        headers = [cell.value for cell in ws[2]]
        assert "activity_id" in headers
        assert "name" in headers
        assert "duration_hours" in headers
        row3 = [cell.value for cell in ws[3]]
        assert row3[1] == "A100"
        assert row3[2] == "Foundation"
        assert row3[8] == 120  # duration_hours is at index 8

    def test_decimal_precision_preserved(self) -> None:
        data = _make_full_project_data()
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        ws = wb["Resources"]
        row3 = [cell.value for cell in ws[3]]
        assert row3[5] == Decimal("25.50")

    def test_relationships_sheet_content(self) -> None:
        data = _make_full_project_data()
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        ws = wb["Relationships"]
        row3 = [cell.value for cell in ws[3]]
        assert row3[1] == "ACT-1"
        assert row3[2] == "ACT-2"
        assert row3[3] == "FS"

    def test_empty_sections_not_exported(self) -> None:
        data = ProjectExportData(
            project_metadata={"id": "PROJ-002", "name": "Empty Project"},
        )
        xlsx_bytes, manifest = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        assert "Project" in wb.sheetnames
        assert "Activities" not in wb.sheetnames
        assert "Resources" not in wb.sheetnames
        assert manifest.sheets["Project"] == 1
        assert len(manifest.sheets) == 1

    def test_manifest_serialization(self) -> None:
        data = _make_full_project_data()
        _, manifest = export_project_xlsx(data)
        d = manifest.to_dict()
        assert d["project_id"] == "PROJ-001"
        assert d["total_sheets"] == 13
        assert d["total_records"] > 0
        assert "export_timestamp" in d


class TestExportEdgeCases:
    def test_none_values_become_empty(self) -> None:
        data = ProjectExportData(
            project_metadata={"id": "PROJ-003", "name": "Test", "description": None},
            activities=[{"id": "ACT-1", "activity_id": "A1", "name": None, "duration_hours": None}],
        )
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        ws = wb["Activities"]
        row3 = [cell.value for cell in ws[3]]
        assert row3[2] in (None, "")  # name is at index 2, openpyxl reads empty as None
        assert row3[8] in (None, "")  # duration_hours is at index 8

    def test_nested_data_serialized_as_json(self) -> None:
        data = ProjectExportData(
            project_metadata={"id": "PROJ-004", "name": "Test"},
            calendars=[{"id": "CAL-1", "name": "Test", "working_weekdays": [0, 1, 2, 3, 4]}],
        )
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        ws = wb["Calendars"]
        row3 = [cell.value for cell in ws[3]]
        assert "[0, 1, 2, 3, 4]" in str(row3[2]) or "[0,1,2,3,4]" in str(row3[2])
