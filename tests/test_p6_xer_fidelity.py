"""Tests for P6 XER import with cell-level fidelity tracking."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.importing.p6_xer_fidelity import (
    extract_xer_tables,
    read_xer_with_fidelity,
)
from construction_pm.importing.fidelity import CellDataType
from construction_pm.importing.mapping import EntityMapping, MappingEngine


@pytest.fixture
def sample_xer_file(tmp_path: Path) -> Path:
    """Create a sample P6 XER file for testing."""
    xer_content = """%T\tPROJECT
%F\tproj_id\tproj_short_name\tproj_long_name\tstatus_code
%R\t1001\tPROJ001\tTest Project One\tActive
%R\t1002\tPROJ002\tTest Project Two\tOnHold
%T\tTASK
%F\ttask_id\ttask_name\tduration_type\ttarget_drtn_hr_cnt
%R\tA100\tFoundation\tDT_FixedDur\t120
%R\tA101\tFraming\tDT_FixedDur\t240
%R\tA102\tElectrical\tDT_FixedDur\t168
%T\tTASKPRED
%F\ttask_pred_id\tpred_task_id\tsucc_task_id\tlag_hr_cnt
%R\t5001\tA100\tA101\t0
%R\t5002\tA101\tA102\t24
%E
"""
    file_path = tmp_path / "test_project.xer"
    file_path.write_text(xer_content, encoding="utf-8")
    return file_path


@pytest.fixture
def xer_with_numeric_values(tmp_path: Path) -> Path:
    """Create an XER file with various numeric values."""
    xer_content = """%T\tRESOURCE
%F\trsrc_id\trshort_name\tmax_qty_hr\tstd_cost_hr_cnt
%R\tR100\tLaborer\t40.00\t25.50
%R\tR101\tEquipment\t8.5\t150.75
%R\tR102\tSupervisor\t0\t0
%E
"""
    file_path = tmp_path / "test_resources.xer"
    file_path.write_text(xer_content, encoding="utf-8")
    return file_path


class TestReadXerWithFidelity:
    """Test XER reading with fidelity tracking."""

    def test_read_basic_xer(self, sample_xer_file: Path) -> None:
        """Basic XER reading tracks all fields."""
        result = read_xer_with_fidelity(sample_xer_file)

        assert result.fidelity_report.source_file == "test_project.xer"
        assert result.fidelity_report.source_format == "xer"
        assert "PROJECT" in result.tables_processed
        assert "TASK" in result.tables_processed
        assert "TASKPRED" in result.tables_processed
        assert result.total_records == 7  # 2 projects + 3 tasks + 2 preds
        assert len(result.errors) == 0

    def test_fidelity_tracks_all_fields(self, sample_xer_file: Path) -> None:
        """Fidelity report tracks all fields in all records."""
        result = read_xer_with_fidelity(sample_xer_file)
        report = result.fidelity_report

        # Check PROJECT table fields
        proj_records = [
            r for r in report.records if r.coordinate and r.coordinate.sheet_name == "PROJECT"
        ]
        assert len(proj_records) > 0

        # Check that proj_id fields are tracked
        proj_id_records = [r for r in proj_records if r.source_field == "proj_id"]
        assert len(proj_id_records) == 2  # 2 project records

        # Check first project ID
        first_proj_id = proj_id_records[0]
        assert first_proj_id.raw_value == "1001"
        # XER stores as string, but we detect numeric strings as integers
        assert first_proj_id.raw_data_type == CellDataType.INTEGER

    def test_fidelity_detects_numeric_types(
        self, xer_with_numeric_values: Path
    ) -> None:
        """Fidelity tracking detects numeric types in XER."""
        result = read_xer_with_fidelity(xer_with_numeric_values)
        report = result.fidelity_report

        # Find max_qty_hr fields
        qty_records = [
            r for r in report.records if r.source_field == "max_qty_hr"
        ]
        assert len(qty_records) == 3

        # Check decimal detection
        first_qty = qty_records[0]
        assert first_qty.raw_value == "40.00"
        assert first_qty.raw_data_type == CellDataType.DECIMAL
        assert first_qty.parsed_value == Decimal("40.00")

        second_qty = qty_records[1]
        assert second_qty.raw_value == "8.5"
        assert second_qty.raw_data_type == CellDataType.DECIMAL

    def test_fidelity_detects_integer_types(
        self, sample_xer_file: Path
    ) -> None:
        """Fidelity tracking detects integer types in XER."""
        result = read_xer_with_fidelity(sample_xer_file)
        report = result.fidelity_report

        # Find task_id fields (should be strings in XER, but let's check proj_id)
        proj_id_records = [
            r
            for r in report.records
            if r.source_field == "proj_id" and r.coordinate and r.coordinate.sheet_name == "PROJECT"
        ]

        # proj_id values are "1001", "1002" - should be detected as integers
        first_proj_id = proj_id_records[0]
        assert first_proj_id.raw_value == "1001"
        # XER stores as string, but we detect as integer
        assert first_proj_id.raw_data_type == CellDataType.INTEGER
        assert first_proj_id.parsed_value == 1001

    def test_fidelity_with_mapping_engine(self, sample_xer_file: Path) -> None:
        """Fidelity tracking integrates with mapping engine."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="task")
        entity.add_field(source_field="task_id", target_field="id", required=True)
        entity.add_field(source_field="task_name", target_field="name")
        entity.add_field(source_field="target_drtn_hr_cnt", target_field="duration_hours")
        engine.register_entity(entity)

        result = read_xer_with_fidelity(sample_xer_file, mapping_engine=engine)
        report = result.fidelity_report

        # Check that mapping was applied to TASK table
        task_records = [
            r
            for r in report.records
            if r.coordinate and r.coordinate.sheet_name == "TASK"
        ]

        task_id_records = [r for r in task_records if r.source_field == "task_id"]
        assert len(task_id_records) == 3

        for record in task_id_records:
            assert record.target_field == "id"
            assert record.target_entity == "task"
            assert record.mapping_rule is not None

    def test_fidelity_report_summary(self, sample_xer_file: Path) -> None:
        """Fidelity report generates accurate summary statistics."""
        result = read_xer_with_fidelity(sample_xer_file)
        summary = result.fidelity_report.summary()

        assert summary["source_file"] == "test_project.xer"
        assert summary["source_format"] == "xer"
        assert summary["total_cells"] > 0
        assert summary["import_started_at"] is not None
        assert summary["import_completed_at"] is not None


class TestExtractXerTables:
    """Test XER table extraction."""

    def test_extract_basic_tables(self, sample_xer_file: Path) -> None:
        """Extract tables as dictionaries."""
        tables = extract_xer_tables(sample_xer_file)

        assert "PROJECT" in tables
        assert "TASK" in tables
        assert "TASKPRED" in tables

        assert len(tables["PROJECT"]) == 2
        assert len(tables["TASK"]) == 3
        assert len(tables["TASKPRED"]) == 2  # Only 2 predecessor records

    def test_extract_preserves_string_values(
        self, sample_xer_file: Path
    ) -> None:
        """Extracted data preserves string values."""
        tables = extract_xer_tables(sample_xer_file)

        # Check PROJECT table
        first_project = tables["PROJECT"][0]
        assert first_project["proj_id"] == "1001"
        assert first_project["proj_short_name"] == "PROJ001"
        assert first_project["proj_long_name"] == "Test Project One"

    def test_extract_numeric_values_as_strings(
        self, xer_with_numeric_values: Path
    ) -> None:
        """Extracted data keeps numeric values as strings (XER format)."""
        tables = extract_xer_tables(xer_with_numeric_values)

        first_resource = tables["RESOURCE"][0]
        # XER stores everything as strings
        assert first_resource["max_qty_hr"] == "40.00"
        assert first_resource["std_cost_hr_cnt"] == "25.50"


class TestXerErrorHandling:
    """Test XER error handling."""

    def test_invalid_xer_file(self, tmp_path: Path) -> None:
        """Invalid XER file produces errors."""
        file_path = tmp_path / "invalid.xer"
        file_path.write_text("Invalid content", encoding="utf-8")

        result = read_xer_with_fidelity(file_path)

        assert len(result.errors) > 0
        assert "parsing error" in result.errors[0].lower() or "XER" in result.errors[0]

    def test_nonexistent_file(self, tmp_path: Path) -> None:
        """Nonexistent file produces errors."""
        file_path = tmp_path / "nonexistent.xer"

        result = read_xer_with_fidelity(file_path)

        assert len(result.errors) > 0
        assert "Failed to read" in result.errors[0]
