"""Tests for P6 XML import with cell-level fidelity tracking."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.importing.p6_xml_fidelity import (
    extract_p6_xml_objects,
    read_p6_xml_with_fidelity,
)
from construction_pm.importing.fidelity import CellDataType
from construction_pm.importing.mapping import EntityMapping, MappingEngine


@pytest.fixture
def sample_p6_xml_file(tmp_path: Path) -> Path:
    """Create a sample P6 XML file for testing."""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<APIBusinessObjects xmlns="http://xmlns.oracle.com/Primavera/P6/API/BusinessObjects">
  <Project>
    <ProjectId>1001</ProjectId>
    <ProjectShortName>PROJ001</ProjectShortName>
    <ProjectLongName>Test Project One</ProjectLongName>
    <StatusCode>Active</StatusCode>
    <DataDate>2026-01-15</DataDate>
  </Project>
  <Project>
    <ProjectId>1002</ProjectId>
    <ProjectShortName>PROJ002</ProjectShortName>
    <ProjectLongName>Test Project Two</ProjectLongName>
    <StatusCode>OnHold</StatusCode>
    <DataDate>2026-02-01</DataDate>
  </Project>
  <Activity>
    <ActivityId>A100</ActivityId>
    <ActivityName>Foundation</ActivityName>
    <DurationType>DT_FixedDur</DurationType>
    <TargetDrtnHrCnt>120</TargetDrtnHrCnt>
    <StartDate>2026-01-20T08:00:00</StartDate>
  </Activity>
  <Activity>
    <ActivityId>A101</ActivityId>
    <ActivityName>Framing</ActivityName>
    <DurationType>DT_FixedDur</DurationType>
    <TargetDrtnHrCnt>240</TargetDrtnHrCnt>
    <StartDate>2026-02-01T08:00:00</StartDate>
  </Activity>
</APIBusinessObjects>
"""
    file_path = tmp_path / "test_project.xml"
    file_path.write_text(xml_content, encoding="utf-8")
    return file_path


@pytest.fixture
def p6_xml_with_numeric_values(tmp_path: Path) -> Path:
    """Create a P6 XML file with various numeric values."""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<APIBusinessObjects xmlns="http://xmlns.oracle.com/Primavera/P6/API/BusinessObjects">
  <Resource>
    <ResourceId>R100</ResourceId>
    <ResourceShortName>Laborer</ResourceShortName>
    <MaxQtyHr>40.00</MaxQtyHr>
    <StdCostPerHr>25.50</StdCostPerHr>
    <IsActive>true</IsActive>
  </Resource>
  <Resource>
    <ResourceId>R101</ResourceId>
    <ResourceShortName>Equipment</ResourceShortName>
    <MaxQtyHr>8.5</MaxQtyHr>
    <StdCostPerHr>150.75</StdCostPerHr>
    <IsActive>false</IsActive>
  </Resource>
</APIBusinessObjects>
"""
    file_path = tmp_path / "test_resources.xml"
    file_path.write_text(xml_content, encoding="utf-8")
    return file_path


class TestReadP6XmlWithFidelity:
    """Test P6 XML reading with fidelity tracking."""

    def test_read_basic_p6_xml(self, sample_p6_xml_file: Path) -> None:
        """Basic P6 XML reading tracks all fields."""
        result = read_p6_xml_with_fidelity(sample_p6_xml_file)

        assert result.fidelity_report.source_file == "test_project.xml"
        assert result.fidelity_report.source_format == "p6_xml"
        assert "Project" in result.objects_processed
        assert "Activity" in result.objects_processed
        assert result.total_records == 4  # 2 projects + 2 activities
        assert len(result.errors) == 0

    def test_fidelity_tracks_all_fields(self, sample_p6_xml_file: Path) -> None:
        """Fidelity report tracks all fields in all records."""
        result = read_p6_xml_with_fidelity(sample_p6_xml_file)
        report = result.fidelity_report

        # Check Project object fields
        proj_records = [
            r for r in report.records if r.coordinate and r.coordinate.sheet_name == "Project"
        ]
        assert len(proj_records) > 0

        # Check that ProjectId fields are tracked
        proj_id_records = [r for r in proj_records if r.source_field == "ProjectId"]
        assert len(proj_id_records) == 2  # 2 project records

        # Check first project ID
        first_proj_id = proj_id_records[0]
        assert first_proj_id.raw_value == "1001"
        # XML stores as string, but we detect numeric strings as integers
        assert first_proj_id.raw_data_type == CellDataType.INTEGER

    def test_fidelity_detects_numeric_types(
        self, p6_xml_with_numeric_values: Path
    ) -> None:
        """Fidelity tracking detects numeric types in P6 XML."""
        result = read_p6_xml_with_fidelity(p6_xml_with_numeric_values)
        report = result.fidelity_report

        # Find MaxQtyHr fields
        qty_records = [
            r for r in report.records if r.source_field == "MaxQtyHr"
        ]
        assert len(qty_records) == 2

        # Check decimal detection
        first_qty = qty_records[0]
        assert first_qty.raw_value == "40.00"
        assert first_qty.raw_data_type == CellDataType.DECIMAL
        assert first_qty.parsed_value == Decimal("40.00")

        second_qty = qty_records[1]
        assert second_qty.raw_value == "8.5"
        assert second_qty.raw_data_type == CellDataType.DECIMAL

    def test_fidelity_detects_datetime_types(
        self, sample_p6_xml_file: Path
    ) -> None:
        """Fidelity tracking detects datetime types in P6 XML."""
        result = read_p6_xml_with_fidelity(sample_p6_xml_file)
        report = result.fidelity_report

        # Find StartDate fields
        date_records = [
            r for r in report.records if r.source_field == "StartDate"
        ]
        assert len(date_records) == 2

        first_date = date_records[0]
        assert first_date.raw_value == "2026-01-20T08:00:00"
        assert first_date.raw_data_type == CellDataType.DATETIME
        assert isinstance(first_date.parsed_value, datetime)

    def test_fidelity_detects_boolean_types(
        self, p6_xml_with_numeric_values: Path
    ) -> None:
        """Fidelity tracking detects boolean types in P6 XML."""
        result = read_p6_xml_with_fidelity(p6_xml_with_numeric_values)
        report = result.fidelity_report

        # Find IsActive fields
        bool_records = [
            r for r in report.records if r.source_field == "IsActive"
        ]
        assert len(bool_records) == 2

        first_bool = bool_records[0]
        assert first_bool.raw_value == "true"
        assert first_bool.raw_data_type == CellDataType.BOOLEAN
        assert first_bool.parsed_value is True

        second_bool = bool_records[1]
        assert second_bool.raw_value == "false"
        assert second_bool.raw_data_type == CellDataType.BOOLEAN
        assert second_bool.parsed_value is False

    def test_fidelity_with_mapping_engine(self, sample_p6_xml_file: Path) -> None:
        """Fidelity tracking integrates with mapping engine."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activity")
        entity.add_field(source_field="ActivityId", target_field="id", required=True)
        entity.add_field(source_field="ActivityName", target_field="name")
        entity.add_field(source_field="TargetDrtnHrCnt", target_field="duration_hours")
        engine.register_entity(entity)

        result = read_p6_xml_with_fidelity(sample_p6_xml_file, mapping_engine=engine)
        report = result.fidelity_report

        # Check that mapping was applied to Activity objects
        activity_records = [
            r
            for r in report.records
            if r.coordinate and r.coordinate.sheet_name == "Activity"
        ]

        activity_id_records = [r for r in activity_records if r.source_field == "ActivityId"]
        assert len(activity_id_records) == 2

        for record in activity_id_records:
            assert record.target_field == "id"
            assert record.target_entity == "activity"
            assert record.mapping_rule is not None

    def test_fidelity_report_summary(self, sample_p6_xml_file: Path) -> None:
        """Fidelity report generates accurate summary statistics."""
        result = read_p6_xml_with_fidelity(sample_p6_xml_file)
        summary = result.fidelity_report.summary()

        assert summary["source_file"] == "test_project.xml"
        assert summary["source_format"] == "p6_xml"
        assert summary["total_cells"] > 0
        assert summary["import_started_at"] is not None
        assert summary["import_completed_at"] is not None


class TestExtractP6XmlObjects:
    """Test P6 XML object extraction."""

    def test_extract_basic_objects(self, sample_p6_xml_file: Path) -> None:
        """Extract objects as dictionaries."""
        objects = extract_p6_xml_objects(sample_p6_xml_file)

        assert "Project" in objects
        assert "Activity" in objects

        assert len(objects["Project"]) == 2
        assert len(objects["Activity"]) == 2

    def test_extract_preserves_string_values(
        self, sample_p6_xml_file: Path
    ) -> None:
        """Extracted data preserves string values."""
        objects = extract_p6_xml_objects(sample_p6_xml_file)

        # Check Project object
        first_project = objects["Project"][0]
        assert first_project["ProjectId"] == "1001"
        assert first_project["ProjectShortName"] == "PROJ001"
        assert first_project["ProjectLongName"] == "Test Project One"

    def test_extract_numeric_values_as_strings(
        self, p6_xml_with_numeric_values: Path
    ) -> None:
        """Extracted data keeps numeric values as strings (XML format)."""
        objects = extract_p6_xml_objects(p6_xml_with_numeric_values)

        first_resource = objects["Resource"][0]
        # XML stores everything as strings
        assert first_resource["MaxQtyHr"] == "40.00"
        assert first_resource["StdCostPerHr"] == "25.50"


class TestP6XmlErrorHandling:
    """Test P6 XML error handling."""

    def test_invalid_xml_file(self, tmp_path: Path) -> None:
        """Invalid XML file produces errors."""
        file_path = tmp_path / "invalid.xml"
        file_path.write_text("<Invalid>XML</Unclosed>", encoding="utf-8")

        result = read_p6_xml_with_fidelity(file_path)

        assert len(result.errors) > 0
        assert "parsing error" in result.errors[0].lower() or "XML" in result.errors[0]

    def test_nonexistent_file(self, tmp_path: Path) -> None:
        """Nonexistent file produces errors."""
        file_path = tmp_path / "nonexistent.xml"

        result = read_p6_xml_with_fidelity(file_path)

        assert len(result.errors) > 0
        assert "Failed to read" in result.errors[0]

    def test_wrong_root_element(self, tmp_path: Path) -> None:
        """Wrong root element produces errors."""
        file_path = tmp_path / "wrong_root.xml"
        file_path.write_text("<WrongRoot></WrongRoot>", encoding="utf-8")

        result = read_p6_xml_with_fidelity(file_path)

        assert len(result.errors) > 0
