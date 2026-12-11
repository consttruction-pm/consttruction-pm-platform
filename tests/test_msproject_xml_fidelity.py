"""Tests for MS Project XML import with cell-level fidelity tracking."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.importing.msproject_xml_fidelity import (
    extract_msproject_xml_collections,
    read_msproject_xml_with_fidelity,
)
from construction_pm.importing.fidelity import CellDataType
from construction_pm.importing.mapping import EntityMapping, MappingEngine


@pytest.fixture
def sample_msproject_xml_file(tmp_path: Path) -> Path:
    """Create a sample MS Project XML file for testing."""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project/2007">
  <Tasks>
    <Task>
      <ID>1</ID>
      <Name>Foundation</Name>
      <Duration>PT120H0M0S</Duration>
      <Start>2026-01-20T08:00:00</Start>
      <Finish>2026-01-25T17:00:00</Finish>
      <PercentComplete>50</PercentComplete>
    </Task>
    <Task>
      <ID>2</ID>
      <Name>Framing</Name>
      <Duration>PT240H0M0S</Duration>
      <Start>2026-02-01T08:00:00</Start>
      <Finish>2026-02-10T17:00:00</Finish>
      <PercentComplete>25</PercentComplete>
    </Task>
  </Tasks>
  <Resources>
    <Resource>
      <ID>1</ID>
      <Name>Laborer</Name>
      <Type>1</Type>
      <MaxUnits>1.0</MaxUnits>
    </Resource>
    <Resource>
      <ID>2</ID>
      <Name>Equipment</Name>
      <Type>2</Type>
      <MaxUnits>0.5</MaxUnits>
    </Resource>
  </Resources>
</Project>
"""
    file_path = tmp_path / "test_msproject.xml"
    file_path.write_text(xml_content, encoding="utf-8")
    return file_path


@pytest.fixture
def msproject_xml_with_numeric_values(tmp_path: Path) -> Path:
    """Create an MS Project XML file with various numeric values."""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project/2007">
  <Resources>
    <Resource>
      <ID>1</ID>
      <Name>Laborer</Name>
      <StandardRate>25.50</StandardRate>
      <OvertimeRate>38.25</OvertimeRate>
      <MaxUnits>1.0</MaxUnits>
      <Available>40.00</Available>
    </Resource>
    <Resource>
      <ID>2</ID>
      <Name>Equipment</Name>
      <StandardRate>150.75</StandardRate>
      <OvertimeRate>226.125</OvertimeRate>
      <MaxUnits>0.5</MaxUnits>
      <Available>8.5</Available>
    </Resource>
  </Resources>
</Project>
"""
    file_path = tmp_path / "test_msproject_resources.xml"
    file_path.write_text(xml_content, encoding="utf-8")
    return file_path


class TestReadMsProjectXmlWithFidelity:
    """Test MS Project XML reading with fidelity tracking."""

    def test_read_basic_msproject_xml(
        self, sample_msproject_xml_file: Path
    ) -> None:
        """Basic MS Project XML reading tracks all fields."""
        result = read_msproject_xml_with_fidelity(sample_msproject_xml_file)

        assert result.fidelity_report.source_file == "test_msproject.xml"
        assert result.fidelity_report.source_format == "msproject_xml"
        assert "Tasks" in result.collections_processed
        assert "Resources" in result.collections_processed
        assert result.total_records == 4  # 2 tasks + 2 resources
        assert len(result.errors) == 0

    def test_fidelity_tracks_all_fields(
        self, sample_msproject_xml_file: Path
    ) -> None:
        """Fidelity report tracks all fields in all records."""
        result = read_msproject_xml_with_fidelity(sample_msproject_xml_file)
        report = result.fidelity_report

        # Check Tasks collection fields
        task_records = [
            r for r in report.records if r.coordinate and r.coordinate.sheet_name == "Tasks"
        ]
        assert len(task_records) > 0

        # Check that ID fields are tracked
        id_records = [r for r in task_records if r.source_field == "ID"]
        assert len(id_records) == 2  # 2 task records

        # Check first task ID
        first_id = id_records[0]
        assert first_id.raw_value == "1"
        # XML stores as string, but we detect numeric strings as integers
        assert first_id.raw_data_type == CellDataType.INTEGER

    def test_fidelity_detects_numeric_types(
        self, msproject_xml_with_numeric_values: Path
    ) -> None:
        """Fidelity tracking detects numeric types in MS Project XML."""
        result = read_msproject_xml_with_fidelity(msproject_xml_with_numeric_values)
        report = result.fidelity_report

        # Find StandardRate fields
        rate_records = [
            r for r in report.records if r.source_field == "StandardRate"
        ]
        assert len(rate_records) == 2

        # Check decimal detection
        first_rate = rate_records[0]
        assert first_rate.raw_value == "25.50"
        assert first_rate.raw_data_type == CellDataType.DECIMAL
        assert first_rate.parsed_value == Decimal("25.50")

        second_rate = rate_records[1]
        assert second_rate.raw_value == "150.75"
        assert second_rate.raw_data_type == CellDataType.DECIMAL

    def test_fidelity_detects_datetime_types(
        self, sample_msproject_xml_file: Path
    ) -> None:
        """Fidelity tracking detects datetime types in MS Project XML."""
        result = read_msproject_xml_with_fidelity(sample_msproject_xml_file)
        report = result.fidelity_report

        # Find Start fields
        date_records = [
            r for r in report.records if r.source_field == "Start"
        ]
        assert len(date_records) == 2

        first_date = date_records[0]
        assert first_date.raw_value == "2026-01-20T08:00:00"
        assert first_date.raw_data_type == CellDataType.DATETIME
        assert isinstance(first_date.parsed_value, datetime)

    def test_fidelity_with_mapping_engine(
        self, sample_msproject_xml_file: Path
    ) -> None:
        """Fidelity tracking integrates with mapping engine."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="tasks")
        entity.add_field(source_field="ID", target_field="id", required=True)
        entity.add_field(source_field="Name", target_field="name")
        entity.add_field(source_field="PercentComplete", target_field="percent_complete")
        engine.register_entity(entity)

        result = read_msproject_xml_with_fidelity(
            sample_msproject_xml_file, mapping_engine=engine
        )
        report = result.fidelity_report

        # Check that mapping was applied to Tasks collection
        task_records = [
            r
            for r in report.records
            if r.coordinate and r.coordinate.sheet_name == "Tasks"
        ]

        id_records = [r for r in task_records if r.source_field == "ID"]
        assert len(id_records) == 2

        for record in id_records:
            assert record.target_field == "id"
            assert record.target_entity == "tasks"
            assert record.mapping_rule is not None

    def test_fidelity_report_summary(
        self, sample_msproject_xml_file: Path
    ) -> None:
        """Fidelity report generates accurate summary statistics."""
        result = read_msproject_xml_with_fidelity(sample_msproject_xml_file)
        summary = result.fidelity_report.summary()

        assert summary["source_file"] == "test_msproject.xml"
        assert summary["source_format"] == "msproject_xml"
        assert summary["total_cells"] > 0
        assert summary["import_started_at"] is not None
        assert summary["import_completed_at"] is not None


class TestExtractMsProjectXmlCollections:
    """Test MS Project XML collection extraction."""

    def test_extract_basic_collections(
        self, sample_msproject_xml_file: Path
    ) -> None:
        """Extract collections as dictionaries."""
        collections = extract_msproject_xml_collections(sample_msproject_xml_file)

        assert "Tasks" in collections
        assert "Resources" in collections

        assert len(collections["Tasks"]) == 2
        assert len(collections["Resources"]) == 2

    def test_extract_preserves_string_values(
        self, sample_msproject_xml_file: Path
    ) -> None:
        """Extracted data preserves string values."""
        collections = extract_msproject_xml_collections(sample_msproject_xml_file)

        # Check Tasks collection
        first_task = collections["Tasks"][0]
        assert first_task["ID"] == "1"
        assert first_task["Name"] == "Foundation"

    def test_extract_numeric_values_as_strings(
        self, msproject_xml_with_numeric_values: Path
    ) -> None:
        """Extracted data keeps numeric values as strings (XML format)."""
        collections = extract_msproject_xml_collections(
            msproject_xml_with_numeric_values
        )

        first_resource = collections["Resources"][0]
        # XML stores everything as strings
        assert first_resource["StandardRate"] == "25.50"
        assert first_resource["MaxUnits"] == "1.0"


class TestMsProjectXmlErrorHandling:
    """Test MS Project XML error handling."""

    def test_invalid_xml_file(self, tmp_path: Path) -> None:
        """Invalid XML file produces errors."""
        file_path = tmp_path / "invalid.xml"
        file_path.write_text("<Invalid>XML</Unclosed>", encoding="utf-8")

        result = read_msproject_xml_with_fidelity(file_path)

        assert len(result.errors) > 0
        assert "parsing error" in result.errors[0].lower() or "XML" in result.errors[0]

    def test_nonexistent_file(self, tmp_path: Path) -> None:
        """Nonexistent file produces errors."""
        file_path = tmp_path / "nonexistent.xml"

        result = read_msproject_xml_with_fidelity(file_path)

        assert len(result.errors) > 0
        assert "Failed to read" in result.errors[0]

    def test_wrong_root_element(self, tmp_path: Path) -> None:
        """Wrong root element produces errors."""
        file_path = tmp_path / "wrong_root.xml"
        file_path.write_text("<WrongRoot></WrongRoot>", encoding="utf-8")

        result = read_msproject_xml_with_fidelity(file_path)

        assert len(result.errors) > 0
