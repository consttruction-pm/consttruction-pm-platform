"""Tests for cell-level fidelity tracking and mapping engine.

Verifies that every source cell is tracked with exact coordinates, raw values,
parsed values, data types, mapping rules, conversions and validation results.
No silent data loss, no silent substitution, no silent rounding.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from construction_pm.importing.fidelity import (
    CellCoordinate,
    CellDataType,
    CellFidelityRecord,
    ImportFidelityReport,
    MappingRule,
    ValidationSeverity,
)
from construction_pm.importing.mapping import (
    EntityMapping,
    MappingEngine,
    MappingError,
    detect_data_type,
    parse_value,
)


class TestCellCoordinate:
    """Test cell coordinate tracking."""

    def test_coordinate_with_column_letter(self) -> None:
        """Cell coordinate includes file, sheet, column letter and row."""
        coord = CellCoordinate(
            file_name="project.xlsx",
            sheet_name="Activities",
            row=5,
            column=3,
            column_letter="C",
        )
        assert str(coord) == "project.xlsx!Activities!C5"
        assert coord.file_name == "project.xlsx"
        assert coord.sheet_name == "Activities"
        assert coord.row == 5
        assert coord.column == 3
        assert coord.column_letter == "C"

    def test_coordinate_without_column_letter(self) -> None:
        """Cell coordinate uses COL{N} when column letter is not provided."""
        coord = CellCoordinate(
            file_name="project.xlsx",
            sheet_name="Activities",
            row=10,
            column=7,
        )
        assert str(coord) == "project.xlsx!Activities!COL710"


class TestCellDataType:
    """Test data type detection."""

    def test_detect_null(self) -> None:
        """None is detected as NULL."""
        assert detect_data_type(None) == CellDataType.NULL

    def test_detect_boolean(self) -> None:
        """Boolean values are detected correctly."""
        assert detect_data_type(True) == CellDataType.BOOLEAN
        assert detect_data_type(False) == CellDataType.BOOLEAN

    def test_detect_integer(self) -> None:
        """Integer values are detected correctly."""
        assert detect_data_type(42) == CellDataType.INTEGER
        assert detect_data_type(0) == CellDataType.INTEGER
        assert detect_data_type(-10) == CellDataType.INTEGER

    def test_detect_decimal(self) -> None:
        """Float and Decimal values are detected as DECIMAL."""
        assert detect_data_type(3.14) == CellDataType.DECIMAL
        assert detect_data_type(Decimal("99.99")) == CellDataType.DECIMAL

    def test_detect_datetime(self) -> None:
        """Datetime values are detected correctly."""
        assert detect_data_type(datetime(2026, 12, 11, 10, 30)) == CellDataType.DATETIME

    def test_detect_date(self) -> None:
        """Date values are detected correctly."""
        assert detect_data_type(date(2026, 12, 11)) == CellDataType.DATE

    def test_detect_empty_string(self) -> None:
        """Empty string is detected separately from NULL."""
        assert detect_data_type("") == CellDataType.EMPTY_STRING

    def test_detect_formula(self) -> None:
        """Strings starting with '=' are detected as FORMULA."""
        assert detect_data_type("=SUM(A1:A10)") == CellDataType.FORMULA

    def test_detect_string(self) -> None:
        """Regular strings are detected correctly."""
        assert detect_data_type("Activity 1") == CellDataType.STRING


class TestParseValue:
    """Test value parsing with precision preservation."""

    def test_parse_string_to_integer(self) -> None:
        """String integers are parsed without precision loss."""
        value, data_type, conversions = parse_value("42", CellDataType.INTEGER)
        assert value == 42
        assert data_type == CellDataType.INTEGER
        assert len(conversions) == 1
        assert conversions[0].conversion_type == "string_to_integer"
        assert conversions[0].precision_preserved is True

    def test_parse_string_to_decimal(self) -> None:
        """String decimals are parsed with full precision."""
        value, data_type, conversions = parse_value("99.99", CellDataType.DECIMAL)
        assert value == Decimal("99.99")
        assert data_type == CellDataType.DECIMAL
        assert len(conversions) == 1
        assert conversions[0].conversion_type == "string_to_decimal"
        assert conversions[0].precision_preserved is True

    def test_parse_invalid_string_to_integer_raises(self) -> None:
        """Non-numeric strings cannot be parsed as integers."""
        with pytest.raises(MappingError) as exc_info:
            parse_value("not a number", CellDataType.INTEGER)
        assert exc_info.value.code == "MAPPING_VALUE_NOT_NUMERIC"

    def test_parse_decimal_to_integer_with_precision_loss_raises(self) -> None:
        """Decimal values with fractional parts cannot be converted to integer."""
        with pytest.raises(MappingError) as exc_info:
            parse_value(3.14, CellDataType.INTEGER)
        assert exc_info.value.code == "MAPPING_PRECISION_LOSS"

    def test_parse_decimal_to_integer_without_precision_loss(self) -> None:
        """Decimal values without fractional parts can be converted to integer."""
        value, data_type, conversions = parse_value(Decimal("42.0"), CellDataType.INTEGER)
        assert value == 42
        assert data_type == CellDataType.INTEGER
        assert len(conversions) == 1
        assert conversions[0].precision_preserved is False

    def test_parse_string_to_boolean_true(self) -> None:
        """Various string representations of true are parsed correctly."""
        for true_value in ["true", "True", "TRUE", "yes", "Yes", "1", "y", "Y"]:
            value, data_type, conversions = parse_value(true_value, CellDataType.BOOLEAN)
            assert value is True
            assert data_type == CellDataType.BOOLEAN

    def test_parse_string_to_boolean_false(self) -> None:
        """Various string representations of false are parsed correctly."""
        for false_value in ["false", "False", "FALSE", "no", "No", "0", "n", "N"]:
            value, data_type, conversions = parse_value(false_value, CellDataType.BOOLEAN)
            assert value is False
            assert data_type == CellDataType.BOOLEAN

    def test_parse_invalid_string_to_boolean_raises(self) -> None:
        """Non-boolean strings cannot be parsed as boolean."""
        with pytest.raises(MappingError) as exc_info:
            parse_value("maybe", CellDataType.BOOLEAN)
        assert exc_info.value.code == "MAPPING_VALUE_NOT_BOOLEAN"

    def test_parse_null_returns_null(self) -> None:
        """NULL values remain NULL regardless of target type."""
        value, data_type, conversions = parse_value(None, CellDataType.INTEGER)
        assert value is None
        assert data_type == CellDataType.NULL
        assert len(conversions) == 0

    def test_parse_empty_string_to_string(self) -> None:
        """Empty strings remain empty strings when target is STRING."""
        value, data_type, conversions = parse_value("", CellDataType.STRING)
        assert value == ""
        assert data_type == CellDataType.STRING

    def test_parse_empty_string_to_numeric_returns_null(self) -> None:
        """Empty strings become NULL when target is numeric."""
        value, data_type, conversions = parse_value("", CellDataType.INTEGER)
        assert value is None
        assert data_type == CellDataType.NULL

    def test_parse_unsupported_conversion_raises(self) -> None:
        """Unsupported conversions raise MappingError."""
        with pytest.raises(MappingError) as exc_info:
            parse_value(datetime.now(), CellDataType.INTEGER)
        assert exc_info.value.code == "MAPPING_CONVERSION_NOT_SUPPORTED"


class TestMappingEngine:
    """Test deterministic mapping engine."""

    def test_map_field_with_simple_mapping(self) -> None:
        """Simple field mapping tracks source and target correctly."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activity")
        entity.add_field(source_field="activity_id", target_field="id")
        engine.register_entity(entity)

        coord = CellCoordinate("test.xlsx", "Sheet1", 1, 1, "A")
        record = engine.map_field("A100", "activity_id", "activity", coord)

        assert record.source_field == "activity_id"
        assert record.raw_value == "A100"
        assert record.parsed_value == "A100"
        assert record.target_entity == "activity"
        assert record.target_field == "id"
        assert record.mapping_rule is not None
        assert record.mapping_rule.source_field == "activity_id"
        assert record.mapping_rule.target_field == "id"
        assert not record.has_errors()

    def test_map_field_with_transformation(self) -> None:
        """Field mapping with transformation records the conversion."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activity")
        entity.add_field(
            source_field="duration_days",
            target_field="duration",
            transformation=lambda x: x * 8,  # days to hours
        )
        engine.register_entity(entity)

        record = engine.map_field(5, "duration_days", "activity")

        assert record.parsed_value == 40
        assert len(record.conversions) == 1
        assert record.conversions[0].conversion_type == "custom_transformation"
        assert record.conversions[0].original_value == 5
        assert record.conversions[0].converted_value == 40

    def test_map_field_unregistered_entity(self) -> None:
        """Mapping an unregistered entity produces an error."""
        engine = MappingEngine()
        record = engine.map_field("value", "field", "unknown_entity")

        assert record.exclusion_reason is not None
        assert "not registered" in record.exclusion_reason
        assert record.has_errors()
        assert any(
            issue.code == "MAPPING_ENTITY_NOT_REGISTERED"
            for issue in record.validation_issues
        )

    def test_map_field_unmapped_field(self) -> None:
        """Mapping an unmapped field produces a warning."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activity")
        entity.add_field(source_field="activity_id", target_field="id")
        engine.register_entity(entity)

        record = engine.map_field("value", "unknown_field", "activity")

        assert record.exclusion_reason is not None
        assert "no mapping" in record.exclusion_reason
        assert not record.has_errors()
        assert any(
            issue.code == "MAPPING_FIELD_NOT_MAPPED"
            and issue.severity == ValidationSeverity.WARNING
            for issue in record.validation_issues
        )

    def test_map_field_null_not_allowed(self) -> None:
        """NULL value in non-nullable field produces an error."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activity")
        entity.add_field(source_field="activity_id", target_field="id", nullable=False)
        engine.register_entity(entity)

        record = engine.map_field(None, "activity_id", "activity")

        assert record.has_errors()
        assert any(
            issue.code == "MAPPING_NULL_NOT_ALLOWED"
            for issue in record.validation_issues
        )

    def test_map_record_success(self) -> None:
        """Complete record mapping produces target record and fidelity records."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activity")
        entity.add_field(source_field="activity_id", target_field="id", required=True)
        entity.add_field(source_field="activity_name", target_field="name")
        entity.add_field(source_field="duration", target_field="duration_days")
        engine.register_entity(entity)

        source_record = {
            "activity_id": "A100",
            "activity_name": "Foundation",
            "duration": 5,
        }

        target_record, fidelity_records = engine.map_record(source_record, "activity")

        assert target_record == {
            "id": "A100",
            "name": "Foundation",
            "duration_days": 5,
        }
        assert len(fidelity_records) == 3
        assert all(not r.has_errors() for r in fidelity_records)

    def test_map_record_missing_required_field(self) -> None:
        """Missing required field produces a blocking error."""
        engine = MappingEngine()
        entity = EntityMapping(entity_name="activity")
        entity.add_field(source_field="activity_id", target_field="id", required=True)
        entity.add_field(source_field="activity_name", target_field="name")
        engine.register_entity(entity)

        source_record = {"activity_name": "Foundation"}

        target_record, fidelity_records = engine.map_record(source_record, "activity")

        assert target_record == {"name": "Foundation"}
        assert len(fidelity_records) == 2  # One for name, one for missing id
        assert any(
            r.has_blocking_issues()
            and any(
                issue.code == "MAPPING_REQUIRED_FIELD_MISSING"
                for issue in r.validation_issues
            )
            for r in fidelity_records
        )


class TestImportFidelityReport:
    """Test import fidelity report generation."""

    def test_report_summary_statistics(self) -> None:
        """Report generates accurate summary statistics."""
        report = ImportFidelityReport(source_file="test.xlsx", source_format="xlsx")

        # Add successful mapping
        record1 = CellFidelityRecord(
            coordinate=CellCoordinate("test.xlsx", "Sheet1", 1, 1, "A"),
            source_field="activity_id",
            raw_value="A100",
            raw_data_type=CellDataType.STRING,
            parsed_value="A100",
            parsed_data_type=CellDataType.STRING,
            mapping_rule=MappingRule(
                rule_id="activity.activity_id",
                rule_version="1.0",
                source_field="activity_id",
                target_entity="activity",
                target_field="id",
            ),
            target_entity="activity",
            target_field="id",
        )
        report.add_record(record1)

        # Add excluded field
        record2 = CellFidelityRecord(
            coordinate=CellCoordinate("test.xlsx", "Sheet1", 1, 2, "B"),
            source_field="unknown_field",
            raw_value="value",
            raw_data_type=CellDataType.STRING,
            parsed_value="value",
            parsed_data_type=CellDataType.STRING,
            mapping_rule=None,
            exclusion_reason="Field not mapped",
        )
        report.add_record(record2)

        # Add field with error
        record3 = CellFidelityRecord(
            coordinate=CellCoordinate("test.xlsx", "Sheet1", 1, 3, "C"),
            source_field="duration",
            raw_value="not a number",
            raw_data_type=CellDataType.STRING,
            parsed_value="not a number",
            parsed_data_type=CellDataType.STRING,
            mapping_rule=MappingRule(
                rule_id="activity.duration",
                rule_version="1.0",
                source_field="duration",
                target_entity="activity",
                target_field="duration_days",
            ),
            target_entity="activity",
            target_field="duration_days",
        )
        record3.add_validation_issue(
            ValidationSeverity.ERROR,
            "MAPPING_VALUE_NOT_NUMERIC",
            "Cannot parse as number",
        )
        report.add_record(record3)

        summary = report.summary()

        assert summary["total_cells"] == 3
        assert summary["mapped_cells"] == 2  # record1 and record3 have target_field
        assert summary["excluded_cells"] == 1  # record2 has exclusion_reason
        assert summary["cells_with_errors"] == 1  # record3 has error
        assert summary["source_file"] == "test.xlsx"
        assert summary["source_format"] == "xlsx"

    def test_report_serialization(self) -> None:
        """Report can be serialized to dictionary for audit trail."""
        report = ImportFidelityReport(source_file="test.xlsx", source_format="xlsx")
        record = CellFidelityRecord(
            coordinate=CellCoordinate("test.xlsx", "Sheet1", 1, 1, "A"),
            source_field="activity_id",
            raw_value="A100",
            raw_data_type=CellDataType.STRING,
            parsed_value="A100",
            parsed_data_type=CellDataType.STRING,
            mapping_rule=MappingRule(
                rule_id="activity.activity_id",
                rule_version="1.0",
                source_field="activity_id",
                target_entity="activity",
                target_field="id",
            ),
            target_entity="activity",
            target_field="id",
        )
        report.add_record(record)

        report_dict = report.to_dict()

        assert "summary" in report_dict
        assert "records" in report_dict
        assert len(report_dict["records"]) == 1
        assert report_dict["records"][0]["source_field"] == "activity_id"
        assert report_dict["records"][0]["target_field"] == "id"
