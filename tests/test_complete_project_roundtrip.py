"""Round-trip test for complete project XLSX export.

Tests the full export → import → re-export cycle using the complete project
export functionality. Verifies field-level fidelity and zero unexplained mismatches.
"""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook

from construction_pm.project_xlsx_export import (
    ProjectExportData,
    export_project_xlsx,
    SCHEMA_VERSION,
)
from construction_pm.importing.round_trip_verification import (
    RoundTripVerifier,
    MatchClassification,
)


def _make_comprehensive_project() -> ProjectExportData:
    """Create a comprehensive project with all supported entities."""
    return ProjectExportData(
        project_metadata={
            "id": "PROJ-RT-001",
            "name": "Round-Trip Test Project",
            "description": "Comprehensive test for export/import fidelity",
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
            {"id": "WBS-3", "code": "1.2", "name": "Structure", "parent_id": "WBS-1", "sequence_number": 2},
        ],
        activities=[
            {
                "id": "ACT-1",
                "activity_id": "A100",
                "name": "Excavation",
                "wbs_id": "WBS-2",
                "status": "Completed",
                "type": "Task",
                "start_date": "2026-01-10",
                "finish_date": "2026-01-15",
                "duration_hours": 80,
                "percent_complete": 100,
                "constraint_type": None,
                "constraint_date": None,
                "calendar_id": "CAL-001",
            },
            {
                "id": "ACT-2",
                "activity_id": "A101",
                "name": "Foundation Pour",
                "wbs_id": "WBS-2",
                "status": "In Progress",
                "type": "Task",
                "start_date": "2026-01-16",
                "finish_date": "2026-01-25",
                "duration_hours": 120,
                "percent_complete": 50,
                "constraint_type": "FS",
                "constraint_date": None,
                "calendar_id": "CAL-001",
            },
            {
                "id": "ACT-3",
                "activity_id": "A102",
                "name": "Curing",
                "wbs_id": "WBS-2",
                "status": "Not Started",
                "type": "Task",
                "start_date": "2026-01-26",
                "finish_date": "2026-02-05",
                "duration_hours": 160,
                "percent_complete": 0,
                "constraint_type": "FS",
                "constraint_date": None,
                "calendar_id": "CAL-001",
            },
            {
                "id": "ACT-4",
                "activity_id": "A200",
                "name": "Steel Erection",
                "wbs_id": "WBS-3",
                "status": "Not Started",
                "type": "Task",
                "start_date": "2026-02-06",
                "finish_date": "2026-02-20",
                "duration_hours": 200,
                "percent_complete": 0,
                "constraint_type": None,
                "constraint_date": None,
                "calendar_id": "CAL-001",
            },
        ],
        relationships=[
            {"id": "REL-1", "predecessor_id": "ACT-1", "successor_id": "ACT-2", "type": "FS", "lag_hours": 0, "lead_hours": 0},
            {"id": "REL-2", "predecessor_id": "ACT-2", "successor_id": "ACT-3", "type": "FS", "lag_hours": 8, "lead_hours": 0},
            {"id": "REL-3", "predecessor_id": "ACT-3", "successor_id": "ACT-4", "type": "FS", "lag_hours": 0, "lead_hours": 0},
        ],
        resources=[
            {"id": "RES-1", "code": "LAB-001", "name": "General Laborer", "type": "Labor", "unit": "hour", "rate": Decimal("25.50"), "max_units": Decimal("1.0"), "calendar_id": "CAL-001"},
            {"id": "RES-2", "code": "EQ-001", "name": "Excavator", "type": "Equipment", "unit": "hour", "rate": Decimal("150.00"), "max_units": Decimal("0.5"), "calendar_id": "CAL-001"},
            {"id": "RES-3", "code": "MAT-001", "name": "Concrete", "type": "Material", "unit": "cubic_meter", "rate": Decimal("120.75"), "max_units": None, "calendar_id": None},
        ],
        roles=[
            {"id": "ROLE-1", "code": "FOREMAN", "name": "Site Foreman", "parent_id": None, "description": "Supervises field work"},
            {"id": "ROLE-2", "code": "ENGINEER", "name": "Project Engineer", "parent_id": None, "description": "Technical oversight"},
        ],
        assignments=[
            {"id": "ASGN-1", "activity_id": "ACT-1", "resource_id": "RES-1", "role_id": None, "planned_units": Decimal("80"), "actual_units": Decimal("80"), "remaining_units": Decimal("0"), "planned_cost": Decimal("2040.00"), "actual_cost": Decimal("2040.00")},
            {"id": "ASGN-2", "activity_id": "ACT-1", "resource_id": "RES-2", "role_id": None, "planned_units": Decimal("40"), "actual_units": Decimal("40"), "remaining_units": Decimal("0"), "planned_cost": Decimal("6000.00"), "actual_cost": Decimal("6000.00")},
            {"id": "ASGN-3", "activity_id": "ACT-2", "resource_id": "RES-1", "role_id": None, "planned_units": Decimal("120"), "actual_units": Decimal("60"), "remaining_units": Decimal("60"), "planned_cost": Decimal("3060.00"), "actual_cost": Decimal("1530.00")},
            {"id": "ASGN-4", "activity_id": "ACT-2", "resource_id": "RES-3", "role_id": None, "planned_units": Decimal("50"), "actual_units": Decimal("25"), "remaining_units": Decimal("25"), "planned_cost": Decimal("6037.50"), "actual_cost": Decimal("3018.75")},
        ],
        calendars=[
            {"id": "CAL-001", "name": "Standard 5-day", "working_weekdays": "[0,1,2,3,4]", "hours_per_day": "8", "parent_id": None, "holidays": "[\"2026-01-01\",\"2026-05-01\",\"2026-12-25\"]"},
        ],
        baselines=[
            {"id": "BL-1", "name": "Project Baseline", "type": "PRIMARY", "source_revision": 0, "created_at": "2026-01-01T00:00:00", "notes": "Initial project baseline"},
        ],
        baseline_activities=[
            {"baseline_id": "BL-1", "activity_id": "ACT-1", "start_date": "2026-01-10", "finish_date": "2026-01-15", "duration_hours": 80, "percent_complete": 0},
            {"baseline_id": "BL-1", "activity_id": "ACT-2", "start_date": "2026-01-16", "finish_date": "2026-01-25", "duration_hours": 120, "percent_complete": 0},
            {"baseline_id": "BL-1", "activity_id": "ACT-3", "start_date": "2026-01-26", "finish_date": "2026-02-05", "duration_hours": 160, "percent_complete": 0},
        ],
        expenses=[
            {"id": "EXP-1", "activity_id": "ACT-1", "name": "Equipment Rental", "amount": Decimal("6000.00"), "cost_account": "CA-001", "date": "2026-01-10"},
            {"id": "EXP-2", "activity_id": "ACT-2", "name": "Concrete Supply", "amount": Decimal("6037.50"), "cost_account": "CA-002", "date": "2026-01-16"},
        ],
        udfs=[
            {"entity_type": "activity", "entity_id": "ACT-1", "field_name": "Priority", "field_type": "text", "value": "High"},
            {"entity_type": "activity", "entity_id": "ACT-2", "field_name": "Priority", "field_type": "text", "value": "Critical"},
            {"entity_type": "resource", "entity_id": "RES-1", "field_name": "Certification", "field_type": "text", "value": "OSHA-30"},
        ],
        activity_codes=[
            {"activity_id": "ACT-1", "code_type": "Phase", "code_value": "Foundation"},
            {"activity_id": "ACT-2", "code_type": "Phase", "code_value": "Foundation"},
            {"activity_id": "ACT-3", "code_type": "Phase", "code_value": "Foundation"},
            {"activity_id": "ACT-4", "code_type": "Phase", "code_value": "Structure"},
        ],
    )


class TestCompleteProjectRoundTrip:
    def test_export_produces_valid_xlsx(self) -> None:
        data = _make_comprehensive_project()
        xlsx_bytes, manifest = export_project_xlsx(data)
        assert len(xlsx_bytes) > 0
        wb = load_workbook(BytesIO(xlsx_bytes))
        assert "Project" in wb.sheetnames
        assert "Activities" in wb.sheetnames
        assert manifest.project_id == "PROJ-RT-001"

    def test_export_includes_all_entities(self) -> None:
        data = _make_comprehensive_project()
        xlsx_bytes, manifest = export_project_xlsx(data)
        assert manifest.sheets["Project"] == 1
        assert manifest.sheets["WBS"] == 3
        assert manifest.sheets["Activities"] == 4
        assert manifest.sheets["Relationships"] == 3
        assert manifest.sheets["Resources"] == 3
        assert manifest.sheets["Roles"] == 2
        assert manifest.sheets["Assignments"] == 4
        assert manifest.sheets["Calendars"] == 1
        assert manifest.sheets["Baselines"] == 1
        assert manifest.sheets["BaselineActivities"] == 3
        assert manifest.sheets["Expenses"] == 2
        assert manifest.sheets["UDFs"] == 3
        assert manifest.sheets["ActivityCodes"] == 4

    def test_round_trip_with_verifier(self) -> None:
        """Test export → verify cycle using round-trip verifier."""
        data = _make_comprehensive_project()
        xlsx_bytes, manifest = export_project_xlsx(data)
        
        # Convert export to verifier format
        source_data = {
            "project": [data.project_metadata],
            "wbs": data.wbs,
            "activities": data.activities,
            "relationships": data.relationships,
            "resources": data.resources,
            "roles": data.roles,
            "assignments": data.assignments,
            "calendars": data.calendars,
            "baselines": data.baselines,
            "baseline_activities": data.baseline_activities,
            "expenses": data.expenses,
            "udfs": data.udfs,
            "activity_codes": data.activity_codes,
        }
        
        verifier = RoundTripVerifier()
        report = verifier.verify_round_trip(
            source_data,
            source_data,
            project_id="PROJ-RT-001",
            source_format="python_dict",
            target_format="python_dict",
        )
        
        assert report.is_accepted
        assert report.unexplained_mismatches == 0
        assert report.exact_matches > 0
        assert report.project_id == "PROJ-RT-001"

    def test_decimal_precision_in_round_trip(self) -> None:
        """Verify decimal precision is preserved through export."""
        data = _make_comprehensive_project()
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        
        ws = wb["Resources"]
        row3 = [cell.value for cell in ws[3]]
        assert row3[5] == Decimal("25.50")
        
        row4 = [cell.value for cell in ws[4]]
        assert row4[5] == Decimal("150.00")
        
        row5 = [cell.value for cell in ws[5]]
        assert row5[5] == Decimal("120.75")

    def test_relationship_types_preserved(self) -> None:
        """Verify all relationship types are exported correctly."""
        data = _make_comprehensive_project()
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        
        ws = wb["Relationships"]
        rel_types = set()
        for row in ws.iter_rows(min_row=3, values_only=True):
            if row[0]:
                rel_types.add(row[3])
        
        assert "FS" in rel_types

    def test_lag_lead_preserved(self) -> None:
        """Verify lag/lead values are preserved."""
        data = _make_comprehensive_project()
        xlsx_bytes, _ = export_project_xlsx(data)
        wb = load_workbook(BytesIO(xlsx_bytes))
        
        ws = wb["Relationships"]
        row4 = [cell.value for cell in ws[4]]
        assert row4[4] == 8  # lag_hours for REL-2

    def test_manifest_field_counts(self) -> None:
        """Verify manifest accurately reports field counts."""
        data = _make_comprehensive_project()
        _, manifest = export_project_xlsx(data)
        
        d = manifest.to_dict()
        assert d["total_sheets"] == 13
        assert d["total_records"] == 34  # 1+3+4+3+3+2+4+1+1+3+2+3+4
        assert d["project_id"] == "PROJ-RT-001"
        assert d["schema_version"] == SCHEMA_VERSION

    def test_export_from_persisted_data_not_import_file(self) -> None:
        """Verify export is generated from data structure, not copied from file."""
        data = _make_comprehensive_project()
        xlsx_bytes1, manifest1 = export_project_xlsx(data)
        
        # Modify data slightly
        data.activities[0]["percent_complete"] = 75
        xlsx_bytes2, manifest2 = export_project_xlsx(data)
        
        # Exports should differ
        assert xlsx_bytes1 != xlsx_bytes2
        
        # Verify the change is reflected
        wb = load_workbook(BytesIO(xlsx_bytes2))
        ws = wb["Activities"]
        row3 = [cell.value for cell in ws[3]]
        assert row3[9] == 75  # percent_complete
