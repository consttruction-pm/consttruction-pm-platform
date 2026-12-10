"""Cell-level fidelity tracking for engineering data import/export.

Every source cell and field carries its exact coordinate, raw value, parsed value,
data type, mapping rule, conversion record and validation result. No silent data
loss, no silent substitution, no silent rounding.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any


class CellDataType(Enum):
    """Exact data type of a source cell or field value."""

    STRING = "string"
    INTEGER = "integer"
    DECIMAL = "decimal"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    FORMULA = "formula"
    CACHED_VALUE = "cached_value"
    NULL = "null"
    EMPTY_STRING = "empty_string"
    ERROR = "error"


class ValidationSeverity(Enum):
    """Severity of a validation issue."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    BLOCKING = "blocking"


@dataclass(frozen=True)
class CellCoordinate:
    """Exact location of a source cell."""

    file_name: str
    sheet_name: str
    row: int
    column: int
    column_letter: str | None = None

    def __str__(self) -> str:
        col = self.column_letter or f"COL{self.column}"
        return f"{self.file_name}!{self.sheet_name}!{col}{self.row}"


@dataclass(frozen=True)
class MappingRule:
    """Rule that maps a source field/cell to a target field."""

    rule_id: str
    rule_version: str
    source_field: str
    target_entity: str
    target_field: str
    transformation: str | None = None
    conversion_notes: str | None = None


@dataclass(frozen=True)
class ConversionRecord:
    """Record of any value transformation applied during mapping."""

    conversion_type: str
    original_value: Any
    converted_value: Any
    precision_preserved: bool
    notes: str | None = None


@dataclass(frozen=True)
class ValidationIssue:
    """A validation issue discovered during mapping or import."""

    severity: ValidationSeverity
    code: str
    message: str
    coordinate: CellCoordinate | None = None
    source_field: str | None = None
    target_field: str | None = None


@dataclass
class CellFidelityRecord:
    """Complete fidelity record for one source cell or field.

    Tracks the exact journey from source cell to persisted target field,
    including raw value, parsed value, data type, mapping rule, conversions,
    validation results and final persisted value.
    """

    coordinate: CellCoordinate | None
    source_field: str
    raw_value: Any
    raw_data_type: CellDataType
    parsed_value: Any
    parsed_data_type: CellDataType
    mapping_rule: MappingRule | None
    conversions: list[ConversionRecord] = field(default_factory=list)
    validation_issues: list[ValidationIssue] = field(default_factory=list)
    target_entity: str | None = None
    target_field: str | None = None
    target_record_id: str | None = None
    persisted_value: Any = None
    export_value: Any = None
    exclusion_reason: str | None = None

    def add_conversion(
        self,
        conversion_type: str,
        original_value: Any,
        converted_value: Any,
        precision_preserved: bool,
        notes: str | None = None,
    ) -> None:
        """Record a value transformation."""
        self.conversions.append(
            ConversionRecord(
                conversion_type=conversion_type,
                original_value=original_value,
                converted_value=converted_value,
                precision_preserved=precision_preserved,
                notes=notes,
            )
        )

    def add_validation_issue(
        self,
        severity: ValidationSeverity,
        code: str,
        message: str,
        source_field: str | None = None,
        target_field: str | None = None,
    ) -> None:
        """Record a validation issue."""
        self.validation_issues.append(
            ValidationIssue(
                severity=severity,
                code=code,
                message=message,
                coordinate=self.coordinate,
                source_field=source_field or self.source_field,
                target_field=target_field or self.target_field,
            )
        )

    def has_blocking_issues(self) -> bool:
        """True if any validation issue is blocking."""
        return any(issue.severity == ValidationSeverity.BLOCKING for issue in self.validation_issues)

    def has_errors(self) -> bool:
        """True if any validation issue is an error or blocking."""
        return any(
            issue.severity in (ValidationSeverity.ERROR, ValidationSeverity.BLOCKING)
            for issue in self.validation_issues
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for audit trail."""
        return {
            "coordinate": str(self.coordinate) if self.coordinate else None,
            "source_field": self.source_field,
            "raw_value": self.raw_value,
            "raw_data_type": self.raw_data_type.value,
            "parsed_value": self.parsed_value,
            "parsed_data_type": self.parsed_data_type.value,
            "mapping_rule": {
                "rule_id": self.mapping_rule.rule_id,
                "rule_version": self.mapping_rule.rule_version,
                "source_field": self.mapping_rule.source_field,
                "target_entity": self.mapping_rule.target_entity,
                "target_field": self.mapping_rule.target_field,
                "transformation": self.mapping_rule.transformation,
            }
            if self.mapping_rule
            else None,
            "conversions": [
                {
                    "conversion_type": c.conversion_type,
                    "original_value": c.original_value,
                    "converted_value": c.converted_value,
                    "precision_preserved": c.precision_preserved,
                    "notes": c.notes,
                }
                for c in self.conversions
            ],
            "validation_issues": [
                {
                    "severity": v.severity.value,
                    "code": v.code,
                    "message": v.message,
                    "coordinate": str(v.coordinate) if v.coordinate else None,
                    "source_field": v.source_field,
                    "target_field": v.target_field,
                }
                for v in self.validation_issues
            ],
            "target_entity": self.target_entity,
            "target_field": self.target_field,
            "target_record_id": self.target_record_id,
            "persisted_value": self.persisted_value,
            "export_value": self.export_value,
            "exclusion_reason": self.exclusion_reason,
        }


@dataclass
class ImportFidelityReport:
    """Complete fidelity report for an import operation.

    Contains every cell/field fidelity record, summary statistics and
    reconciliation results.
    """

    records: list[CellFidelityRecord] = field(default_factory=list)
    source_file: str | None = None
    source_format: str | None = None
    import_started_at: datetime | None = None
    import_completed_at: datetime | None = None

    def add_record(self, record: CellFidelityRecord) -> None:
        """Add a fidelity record to the report."""
        self.records.append(record)

    def total_cells(self) -> int:
        """Total number of source cells/fields processed."""
        return len(self.records)

    def mapped_cells(self) -> int:
        """Number of cells successfully mapped to target fields."""
        return sum(1 for r in self.records if r.target_field is not None)

    def excluded_cells(self) -> int:
        """Number of cells explicitly excluded with a reason."""
        return sum(1 for r in self.records if r.exclusion_reason is not None)

    def cells_with_errors(self) -> int:
        """Number of cells with error or blocking validation issues."""
        return sum(1 for r in self.records if r.has_errors())

    def cells_with_warnings(self) -> int:
        """Number of cells with warning validation issues."""
        return sum(
            1
            for r in self.records
            if any(v.severity == ValidationSeverity.WARNING for v in r.validation_issues)
        )

    def unmapped_cells(self) -> int:
        """Number of cells with no mapping rule and no exclusion reason."""
        return sum(
            1
            for r in self.records
            if r.target_field is None and r.exclusion_reason is None
        )

    def precision_losses(self) -> int:
        """Number of conversions that did not preserve precision."""
        return sum(
            1
            for r in self.records
            for c in r.conversions
            if not c.precision_preserved
        )

    def summary(self) -> dict[str, Any]:
        """Generate summary statistics."""
        return {
            "source_file": self.source_file,
            "source_format": self.source_format,
            "total_cells": self.total_cells(),
            "mapped_cells": self.mapped_cells(),
            "excluded_cells": self.excluded_cells(),
            "unmapped_cells": self.unmapped_cells(),
            "cells_with_errors": self.cells_with_errors(),
            "cells_with_warnings": self.cells_with_warnings(),
            "precision_losses": self.precision_losses(),
            "import_started_at": self.import_started_at.isoformat() if self.import_started_at else None,
            "import_completed_at": self.import_completed_at.isoformat() if self.import_completed_at else None,
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize full report to dictionary."""
        return {
            "summary": self.summary(),
            "records": [r.to_dict() for r in self.records],
        }
