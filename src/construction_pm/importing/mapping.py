"""Deterministic source-to-destination mapping engine.

Maps source cells/fields to target entities/fields using explicit mapping rules.
Never guesses, never silently discards data. Every unmapped or ambiguous field
is reported with an explicit reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from .fidelity import (
    CellCoordinate,
    CellDataType,
    CellFidelityRecord,
    ConversionRecord,
    ImportFidelityReport,
    MappingRule,
    ValidationIssue,
    ValidationSeverity,
)


class MappingError(Exception):
    """Raised when a mapping cannot be performed."""

    def __init__(self, code: str, message: str, coordinate: CellCoordinate | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.coordinate = coordinate


@dataclass(frozen=True)
class FieldMapping:
    """A single field mapping from source to target."""

    source_field: str
    target_entity: str
    target_field: str
    transformation: Callable[[Any], Any] | None = None
    required: bool = False
    nullable: bool = True


@dataclass
class EntityMapping:
    """Mapping configuration for a target entity (e.g., activity, resource)."""

    entity_name: str
    field_mappings: list[FieldMapping] = field(default_factory=list)
    key_fields: list[str] = field(default_factory=list)

    def add_field(
        self,
        source_field: str,
        target_field: str,
        transformation: Callable[[Any], Any] | None = None,
        required: bool = False,
        nullable: bool = True,
    ) -> None:
        """Add a field mapping."""
        self.field_mappings.append(
            FieldMapping(
                source_field=source_field,
                target_entity=self.entity_name,
                target_field=target_field,
                transformation=transformation,
                required=required,
                nullable=nullable,
            )
        )


def detect_data_type(value: Any) -> CellDataType:
    """Detect the exact data type of a value."""
    if value is None:
        return CellDataType.NULL
    if isinstance(value, bool):
        return CellDataType.BOOLEAN
    if isinstance(value, int):
        return CellDataType.INTEGER
    if isinstance(value, float):
        return CellDataType.DECIMAL
    if isinstance(value, Decimal):
        return CellDataType.DECIMAL
    if isinstance(value, datetime):
        return CellDataType.DATETIME
    if isinstance(value, date):
        return CellDataType.DATE
    if isinstance(value, str):
        if value == "":
            return CellDataType.EMPTY_STRING
        if value.startswith("="):
            return CellDataType.FORMULA
        return CellDataType.STRING
    return CellDataType.STRING


def parse_value(
    value: Any,
    target_type: CellDataType | None = None,
    coordinate: CellCoordinate | None = None,
    source_field: str = "",
) -> tuple[Any, CellDataType, list[ConversionRecord]]:
    """Parse a raw value to its target type, preserving precision.

    Returns:
        Tuple of (parsed_value, parsed_data_type, conversions)
    """
    conversions: list[ConversionRecord] = []
    raw_type = detect_data_type(value)

    if target_type is None or target_type == raw_type:
        return value, raw_type, conversions

    # NULL handling
    if raw_type == CellDataType.NULL:
        return None, CellDataType.NULL, conversions

    # EMPTY_STRING handling
    if raw_type == CellDataType.EMPTY_STRING:
        if target_type == CellDataType.STRING:
            return "", CellDataType.STRING, conversions
        return None, CellDataType.NULL, conversions

    # String to numeric
    if raw_type == CellDataType.STRING and target_type in (
        CellDataType.INTEGER,
        CellDataType.DECIMAL,
    ):
        try:
            if target_type == CellDataType.INTEGER:
                parsed = int(value)
                conversions.append(
                    ConversionRecord(
                        conversion_type="string_to_integer",
                        original_value=value,
                        converted_value=parsed,
                        precision_preserved=True,
                    )
                )
                return parsed, CellDataType.INTEGER, conversions
            else:
                parsed = Decimal(value)
                conversions.append(
                    ConversionRecord(
                        conversion_type="string_to_decimal",
                        original_value=value,
                        converted_value=parsed,
                        precision_preserved=True,
                    )
                )
                return parsed, CellDataType.DECIMAL, conversions
        except (ValueError, InvalidOperation) as exc:
            raise MappingError(
                code="MAPPING_VALUE_NOT_NUMERIC",
                message=f"Cannot parse '{value}' as {target_type.value}",
                coordinate=coordinate,
            ) from exc

    # Numeric to numeric
    if raw_type in (CellDataType.INTEGER, CellDataType.DECIMAL) and target_type in (
        CellDataType.INTEGER,
        CellDataType.DECIMAL,
    ):
        if raw_type == CellDataType.INTEGER and target_type == CellDataType.DECIMAL:
            parsed = Decimal(value)
            conversions.append(
                ConversionRecord(
                    conversion_type="integer_to_decimal",
                    original_value=value,
                    converted_value=parsed,
                    precision_preserved=True,
                )
            )
            return parsed, CellDataType.DECIMAL, conversions
        if raw_type == CellDataType.DECIMAL and target_type == CellDataType.INTEGER:
            # Check if conversion loses precision
            decimal_val = value if isinstance(value, Decimal) else Decimal(str(value))
            if decimal_val != Decimal(int(decimal_val)):
                raise MappingError(
                    code="MAPPING_PRECISION_LOSS",
                    message=f"Cannot convert {value} to integer without losing precision",
                    coordinate=coordinate,
                )
            parsed = int(decimal_val)
            conversions.append(
                ConversionRecord(
                    conversion_type="decimal_to_integer",
                    original_value=value,
                    converted_value=parsed,
                    precision_preserved=False,
                    notes="Value had fractional part that was truncated",
                )
            )
            return parsed, CellDataType.INTEGER, conversions
        return value, raw_type, conversions

    # String to boolean
    if raw_type == CellDataType.STRING and target_type == CellDataType.BOOLEAN:
        lower = value.lower()
        if lower in ("true", "yes", "1", "y"):
            parsed = True
            conversions.append(
                ConversionRecord(
                    conversion_type="string_to_boolean",
                    original_value=value,
                    converted_value=parsed,
                    precision_preserved=True,
                )
            )
            return parsed, CellDataType.BOOLEAN, conversions
        if lower in ("false", "no", "0", "n"):
            parsed = False
            conversions.append(
                ConversionRecord(
                    conversion_type="string_to_boolean",
                    original_value=value,
                    converted_value=parsed,
                    precision_preserved=True,
                )
            )
            return parsed, CellDataType.BOOLEAN, conversions
        raise MappingError(
            code="MAPPING_VALUE_NOT_BOOLEAN",
            message=f"Cannot parse '{value}' as boolean",
            coordinate=coordinate,
        )

    # Numeric to boolean
    if raw_type in (CellDataType.INTEGER, CellDataType.DECIMAL) and target_type == CellDataType.BOOLEAN:
        parsed = bool(value)
        conversions.append(
            ConversionRecord(
                conversion_type="numeric_to_boolean",
                original_value=value,
                converted_value=parsed,
                precision_preserved=True,
            )
        )
        return parsed, CellDataType.BOOLEAN, conversions

    # To string
    if target_type == CellDataType.STRING:
        parsed = str(value)
        conversions.append(
            ConversionRecord(
                conversion_type="to_string",
                original_value=value,
                converted_value=parsed,
                precision_preserved=True,
            )
        )
        return parsed, CellDataType.STRING, conversions

    # Unsupported conversion
    raise MappingError(
        code="MAPPING_CONVERSION_NOT_SUPPORTED",
        message=f"Cannot convert {raw_type.value} to {target_type.value}",
        coordinate=coordinate,
    )


class MappingEngine:
    """Deterministic mapping engine with explicit error reporting."""

    def __init__(self) -> None:
        self.entity_mappings: dict[str, EntityMapping] = {}

    def register_entity(self, mapping: EntityMapping) -> None:
        """Register an entity mapping configuration."""
        self.entity_mappings[mapping.entity_name] = mapping

    def map_field(
        self,
        source_value: Any,
        source_field: str,
        entity_name: str,
        coordinate: CellCoordinate | None = None,
    ) -> CellFidelityRecord:
        """Map a single source field to its target field.

        Returns a complete fidelity record tracking the mapping journey.
        """
        record = CellFidelityRecord(
            coordinate=coordinate,
            source_field=source_field,
            raw_value=source_value,
            raw_data_type=detect_data_type(source_value),
            parsed_value=source_value,
            parsed_data_type=detect_data_type(source_value),
            mapping_rule=None,
        )

        # Find entity mapping
        entity_mapping = self.entity_mappings.get(entity_name)
        if entity_mapping is None:
            record.exclusion_reason = f"Entity '{entity_name}' not registered"
            record.add_validation_issue(
                ValidationSeverity.ERROR,
                "MAPPING_ENTITY_NOT_REGISTERED",
                f"Entity '{entity_name}' has no mapping configuration",
                source_field=source_field,
            )
            return record

        # Find field mapping
        field_mapping = next(
            (fm for fm in entity_mapping.field_mappings if fm.source_field == source_field),
            None,
        )

        if field_mapping is None:
            record.exclusion_reason = f"Field '{source_field}' has no mapping for entity '{entity_name}'"
            record.add_validation_issue(
                ValidationSeverity.WARNING,
                "MAPPING_FIELD_NOT_MAPPED",
                f"Source field '{source_field}' is not mapped for entity '{entity_name}'",
                source_field=source_field,
            )
            return record

        # Create mapping rule
        record.mapping_rule = MappingRule(
            rule_id=f"{entity_name}.{source_field}",
            rule_version="1.0",
            source_field=source_field,
            target_entity=entity_name,
            target_field=field_mapping.target_field,
        )
        record.target_entity = entity_name
        record.target_field = field_mapping.target_field

        # Check null handling
        if record.raw_data_type == CellDataType.NULL:
            if not field_mapping.nullable:
                record.add_validation_issue(
                    ValidationSeverity.ERROR,
                    "MAPPING_NULL_NOT_ALLOWED",
                    f"Field '{source_field}' cannot be null",
                    source_field=source_field,
                    target_field=field_mapping.target_field,
                )
            record.parsed_value = None
            record.parsed_data_type = CellDataType.NULL
            return record

        # Apply transformation if present
        if field_mapping.transformation is not None:
            try:
                transformed = field_mapping.transformation(source_value)
                record.add_conversion(
                    conversion_type="custom_transformation",
                    original_value=source_value,
                    converted_value=transformed,
                    precision_preserved=True,
                )
                record.parsed_value = transformed
                record.parsed_data_type = detect_data_type(transformed)
            except Exception as exc:
                record.add_validation_issue(
                    ValidationSeverity.ERROR,
                    "MAPPING_TRANSFORMATION_FAILED",
                    f"Transformation failed: {exc}",
                    source_field=source_field,
                    target_field=field_mapping.target_field,
                )
                return record
        else:
            record.parsed_value = source_value
            record.parsed_data_type = record.raw_data_type

        return record

    def map_record(
        self,
        source_record: dict[str, Any],
        entity_name: str,
        coordinate_prefix: CellCoordinate | None = None,
    ) -> tuple[dict[str, Any], list[CellFidelityRecord]]:
        """Map a complete source record to its target representation.

        Returns:
            Tuple of (target_record, fidelity_records)
        """
        target_record: dict[str, Any] = {}
        fidelity_records: list[CellFidelityRecord] = []

        entity_mapping = self.entity_mappings.get(entity_name)
        if entity_mapping is None:
            # Return empty record with error
            record = CellFidelityRecord(
                coordinate=coordinate_prefix,
                source_field="(record)",
                raw_value=source_record,
                raw_data_type=CellDataType.STRING,
                parsed_value=source_record,
                parsed_data_type=CellDataType.STRING,
                mapping_rule=None,
            )
            record.exclusion_reason = f"Entity '{entity_name}' not registered"
            record.add_validation_issue(
                ValidationSeverity.ERROR,
                "MAPPING_ENTITY_NOT_REGISTERED",
                f"Entity '{entity_name}' has no mapping configuration",
            )
            return {}, [record]

        # Map each field
        for source_field, source_value in source_record.items():
            coordinate = None
            if coordinate_prefix is not None:
                coordinate = CellCoordinate(
                    file_name=coordinate_prefix.file_name,
                    sheet_name=coordinate_prefix.sheet_name,
                    row=coordinate_prefix.row,
                    column=coordinate_prefix.column,
                    column_letter=coordinate_prefix.column_letter,
                )

            fidelity_record = self.map_field(
                source_value=source_value,
                source_field=source_field,
                entity_name=entity_name,
                coordinate=coordinate,
            )
            fidelity_records.append(fidelity_record)

            # Add to target record if mapping succeeded
            if fidelity_record.target_field is not None and not fidelity_record.has_errors():
                target_record[fidelity_record.target_field] = fidelity_record.parsed_value

        # Check required fields
        for field_mapping in entity_mapping.field_mappings:
            if field_mapping.required and field_mapping.target_field not in target_record:
                record = CellFidelityRecord(
                    coordinate=coordinate_prefix,
                    source_field=field_mapping.source_field,
                    raw_value=None,
                    raw_data_type=CellDataType.NULL,
                    parsed_value=None,
                    parsed_data_type=CellDataType.NULL,
                    mapping_rule=MappingRule(
                        rule_id=f"{entity_name}.{field_mapping.source_field}",
                        rule_version="1.0",
                        source_field=field_mapping.source_field,
                        target_entity=entity_name,
                        target_field=field_mapping.target_field,
                    ),
                    target_entity=entity_name,
                    target_field=field_mapping.target_field,
                )
                record.add_validation_issue(
                    ValidationSeverity.BLOCKING,
                    "MAPPING_REQUIRED_FIELD_MISSING",
                    f"Required field '{field_mapping.source_field}' is missing",
                    source_field=field_mapping.source_field,
                    target_field=field_mapping.target_field,
                )
                fidelity_records.append(record)

        return target_record, fidelity_records
