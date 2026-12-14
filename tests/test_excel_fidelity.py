"""Tests for Excel import with cell-level fidelity tracking."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

try:
    from openpyxl import Workbook
except ImportError:
    pytest.skip("openpyxl not available", allow_module_level=True)

from construction_pm.importing.excel_fidelity import (
    detect_sheet_headers,
    extract_sheet_data,
    read_workbook_with_fidelity,
)
from construction_pm.importing.fidelity import CellDataType
from construction_pm.importing.mapping import EntityMapping, MappingEngine


@pytest.fixture
def sample_workbook(tmp_path: Path) -> Path:
    """Create a sample Excel workbook for testing."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Activities"

    # Headers
    ws["A1"] = "Activity ID"
    ws["B1"] = "Activity Name"
    ws["C1"] = "Duration"
    ws["D1"] = "Start Date"
    ws["E1"] = "Progress"
    ws["F1"] = "Budget"

    # Data rows
    ws["A2"] = "A100"
    ws["B2"] = "Foundation"
    ws["C2"] = 5
    ws["D2"] = datetime(2026, 1, 15)
    ws["E2"] = 0.5
    ws["F2"] = 15000.75

    ws["A3"] = "A101"
    ws["B3"] = "Framing"
    ws["C3"] = 10
    ws["D3"] = datetime(2026, 1, 20)
    ws["E3"] = 0.25
    ws["F3"] = 25000.50

    ws["A4"] = "A102"
    ws["B4"] = "Electrical"
    ws["C4"] = 7
    ws["D4"] = datetime(2026, 2, 1)
    ws["E4"] = 0.0
    ws["F4"] = 18500.25

    # Add a formula cell
    ws["G1"] = "Total Budget"
    ws["G2"] = "=SUM(F2:F4)"

    file_path = tmp_path / "test_project.xlsx"
    wb.save(file_path)
    wb.close()

    return file_path


@pytest.fixture
def workbook_with_nulls(tmp_path: Path) -> Path:
    """Create a workbook with null and empty values."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Resources"

    ws["A1"] = "Resource ID"
    ws["B1"] = "Name"
    ws["C1"] = "Units"
    ws["D1"] = "Active"

    # Row with null values
    ws["A2"] = "R100"
    ws["B2"] = "Laborer"
    # C2 is None (null)
    ws["D2"] = True

    # Row with empty string
    ws["A3"] = "R101"
    ws["B3"] = ""  # Empty string
    ws["C3"] = 8.0
    ws["D3"] = False

    # Row with zero
    ws["A4"] = "R102"
    ws["B4"] = "Equipment"
    ws["C4"] = 0
    ws["D4"] = True

    file_path = tmp_path / "test_nulls.xlsx"
    wb.save(file_path)
    wb.close()

    return file_path


class TestReadWorkbookWithFidelity:
    """Test workbook reading with fidelity tracking."""

    def test_read_basic_workbook(self, sample_workbook: Path) -> None:
        """Basic workbook reading tracks all cells."""
        result = read_workbook_with_fidelity(sample_workbook)

        assert result.fidelity_report.source_file == "test_project.xlsx"
        assert result.fidelity_report.source_format == "xlsx"
        assert "Activities" in result.sheets_processed
        assert result.total_rows == 3  # 3 data rows
        assert len(result.errors) == 0

    def test_fidelity_tracks_header_cells(self, sample_workbook: Path) -> None:
        """Fidelity report tracks header row cells."""
        result = read_workbook_with_fidelity(sample_workbook)
        report = result.fidelity_report

        # Check that header cells are tracked
        header_records = [
            r for r in report.records if r.coordinate and r.coordinate.row == 1
        ]
        assert len(header_records) > 0

        # Check first header
        first_header = next(
            r for r in header_records if r.source_field == "Activity ID"
        )
        assert first_header.raw_value == "Activity ID"
        assert first_header.exclusion_reason == "Header row"

    def test_fidelity_tracks_data_cells(self, sample_workbook: Path) -> None:
        """Fidelity report tracks data cells with coordinates."""
        result = read_workbook_with_fidelity(sample_workbook)
        report = result.fidelity_report

        # Find Activity ID cells (excluding header row)
        activity_id_records = [
            r
            for r in report.records
            if r.source_field == "Activity ID" and r.coordinate and r.coordinate.row > 1
        ]
        assert len(activity_id_records) == 3  # 3 data rows

        # Check first data cell
        first_record = activity_id_records[0]
        assert first_record.raw_value == "A100"
        assert first_record.raw_data_type == CellDataType.STRING
        assert first_record.coordinate is not None
        assert first_record.coordinate.row == 2
        assert first_record.coordinate.column_letter == "A"

    def test_fidelity_preserves_decimal_precision(
        self, sample_workbook: Path
    ) -> None:
        """Fidelity tracking preserves decimal precision."""
        result = read_workbook_with_fidelity(sample_workbook)
        report = result.fidelity_report

        # Find Budget cells (excluding header row)
        budget_records = [
            r
            for r in report.records
            if r.source_field == "Budget" and r.coordinate and r.coordinate.row > 1
        ]
        assert len(budget_records) == 3

        # Check decimal precision
        first_budget = budget_records[0]
        assert first_budget.raw_value == Decimal("15000.75")
        assert first_budget.raw_data_type == CellDataType.DECIMAL

        second_budget = budget_records[1]
        assert second_budget.raw_value == Decimal("25000.50")

    def test_fidelity_detects_formula_cells(self, sample_workbook: Path) -> None:
        """Fidelity tracking detects formula cells."""
        result = read_workbook_with_fidelity(sample_workbook)
        report = result.fidelity_report

        # Find formula cell
        formula_records = [
            r
            for r in report.records
            if r.raw_data_type == CellDataType.FORMULA
        ]
        assert len(formula_records) > 0

        formula_record = formula_records[0]
        assert formula_record.source_field == "Total Budget"
        assert formula_record.raw_value == "=SUM(F2:F4)"

    def test_fidelity_detects_datetime(self, sample_workbook: Path) -> None:
        """Fidelity tracking detects datetime values."""
        result = read_workbook_with_fidelity(sample_workbook)
        report = result.fidelity_report

        # Find Start Date cells (excluding header row)
        date_records = [
            r
            for r in report.records
            if r.source_field == "Start Date" and r.coordinate and r.coordinate.row > 1
        ]
        assert len(date_records) == 3

        first_date = date_records[0]
        assert isinstance(first_date.raw_value, datetime)
        assert first_date.raw_data_type == CellDataType.DATETIME

    def test_fidelity_with_mapping_engine(self, sample_workbook: Path) -> None:
        """Fidelity tracking integrates with mapping engine."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activities")
        entity.add_field(source_field="Activity ID", target_field="id", required=True)
        entity.add_field(source_field="Activity Name", target_field="name")
        entity.add_field(source_field="Duration", target_field="duration_days")
        engine.register_entity(entity)

        result = read_workbook_with_fidelity(sample_workbook, mapping_engine=engine)
        report = result.fidelity_report

        # Check that mapping was applied
        activity_id_records = [
            r
            for r in report.records
            if r.source_field == "Activity ID" and r.coordinate and r.coordinate.row > 1
        ]

        for record in activity_id_records:
            assert record.target_field == "id"
            assert record.target_entity == "activities"
            assert record.mapping_rule is not None
            assert not record.has_errors()

    def test_fidelity_report_summary(self, sample_workbook: Path) -> None:
        """Fidelity report generates accurate summary statistics."""
        result = read_workbook_with_fidelity(sample_workbook)
        summary = result.fidelity_report.summary()

        assert summary["source_file"] == "test_project.xlsx"
        assert summary["source_format"] == "xlsx"
        assert summary["total_cells"] > 0
        assert summary["import_started_at"] is not None
        assert summary["import_completed_at"] is not None


class TestWorkbookWithNulls:
    """Test handling of null, empty, and zero values."""

    def test_null_values_tracked(self, workbook_with_nulls: Path) -> None:
        """Null values are tracked with correct data type."""
        result = read_workbook_with_fidelity(workbook_with_nulls)
        report = result.fidelity_report

        # Find Units cell in row 2 (should be null)
        units_records = [
            r
            for r in report.records
            if r.source_field == "Units" and r.coordinate and r.coordinate.row == 2
        ]
        assert len(units_records) == 1
        assert units_records[0].raw_value is None
        assert units_records[0].raw_data_type == CellDataType.NULL

    def test_empty_string_tracked(self, workbook_with_nulls: Path) -> None:
        """Empty cells are tracked as null (Excel behavior)."""
        result = read_workbook_with_fidelity(workbook_with_nulls)
        report = result.fidelity_report

        # Find Name cell in row 3 (Excel treats empty cells as null)
        name_records = [
            r
            for r in report.records
            if r.source_field == "Name" and r.coordinate and r.coordinate.row == 3
        ]
        assert len(name_records) == 1
        # Excel treats empty cells as None/null, not empty string
        assert name_records[0].raw_value is None
        assert name_records[0].raw_data_type == CellDataType.NULL

    def test_zero_values_tracked(self, workbook_with_nulls: Path) -> None:
        """Zero values are tracked correctly."""
        result = read_workbook_with_fidelity(workbook_with_nulls)
        report = result.fidelity_report

        # Find Units cell in row 4 (should be zero)
        units_records = [
            r
            for r in report.records
            if r.source_field == "Units" and r.coordinate and r.coordinate.row == 4
        ]
        assert len(units_records) == 1
        assert units_records[0].raw_value == 0
        assert units_records[0].raw_data_type == CellDataType.INTEGER

    def test_boolean_values_tracked(self, workbook_with_nulls: Path) -> None:
        """Boolean values are tracked correctly."""
        result = read_workbook_with_fidelity(workbook_with_nulls)
        report = result.fidelity_report

        # Find Active cells
        active_records = [
            r
            for r in report.records
            if r.source_field == "Active" and r.coordinate and r.coordinate.row > 1
        ]
        assert len(active_records) == 3

        # Check True value
        assert active_records[0].raw_value is True
        assert active_records[0].raw_data_type == CellDataType.BOOLEAN

        # Check False value
        assert active_records[1].raw_value is False
        assert active_records[1].raw_data_type == CellDataType.BOOLEAN


class TestDetectSheetHeaders:
    """Test header detection."""

    def test_detect_single_sheet(self, sample_workbook: Path) -> None:
        """Detect headers in a single sheet."""
        headers = detect_sheet_headers(sample_workbook, sheet_name="Activities")

        assert len(headers) == 1
        assert headers[0].sheet_name == "Activities"
        assert "Activity ID" in headers[0].column_map
        assert "Activity Name" in headers[0].column_map
        assert headers[0].column_map["Activity ID"] == 1
        assert headers[0].column_letters["Activity ID"] == "A"

    def test_detect_all_sheets(self, sample_workbook: Path) -> None:
        """Detect headers in all sheets."""
        headers = detect_sheet_headers(sample_workbook)

        assert len(headers) >= 1
        assert any(h.sheet_name == "Activities" for h in headers)


class TestExtractSheetData:
    """Test data extraction."""

    def test_extract_basic_data(self, sample_workbook: Path) -> None:
        """Extract data as list of dictionaries."""
        data = extract_sheet_data(sample_workbook, sheet_name="Activities")

        assert len(data) == 3
        assert data[0]["Activity ID"] == "A100"
        assert data[0]["Activity Name"] == "Foundation"
        assert data[0]["Duration"] == 5
        assert isinstance(data[0]["Budget"], Decimal)
        assert data[0]["Budget"] == Decimal("15000.75")

    def test_extract_preserves_types(self, sample_workbook: Path) -> None:
        """Extracted data preserves types."""
        data = extract_sheet_data(sample_workbook, sheet_name="Activities")

        # String
        assert isinstance(data[0]["Activity ID"], str)

        # Integer
        assert isinstance(data[0]["Duration"], int)

        # Decimal
        assert isinstance(data[0]["Budget"], Decimal)

        # Datetime
        assert isinstance(data[0]["Start Date"], datetime)

    def test_extract_nonexistent_sheet_raises(
        self, sample_workbook: Path
    ) -> None:
        """Extracting from nonexistent sheet raises error."""
        with pytest.raises(ValueError, match="not found"):
            extract_sheet_data(sample_workbook, sheet_name="NonExistent")
