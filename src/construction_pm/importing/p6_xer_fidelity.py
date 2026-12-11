"""Primavera P6 XER import with cell-level fidelity tracking.

Reads P6 XER files and produces a complete fidelity report tracking every
source field's journey from raw value to parsed value to target field mapping.
XER is a tab-delimited format with table/field/record markers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .fidelity import (
    CellCoordinate,
    CellDataType,
    CellFidelityRecord,
    ImportFidelityReport,
    MappingRule,
    ValidationSeverity,
)
from .mapping import MappingEngine, detect_data_type
from ..p6_xer_codec import P6XerCodec, P6XerCodecError
from ..backend_p0.models import BackendScope


@dataclass
class XerImportResult:
    """Result of importing a P6 XER file with fidelity tracking."""

    fidelity_report: ImportFidelityReport
    tables_processed: list[str]
    total_records: int
    errors: list[str]


def _detect_xer_field_type(value: str) -> CellDataType:
    """Detect the data type of an XER field value.
    
    XER stores all values as strings, so we need to infer the type.
    """
    if value is None or value == "":
        return CellDataType.NULL
    
    # Check for boolean
    if value.lower() in ("true", "false", "yes", "no", "y", "n"):
        return CellDataType.BOOLEAN
    
    # Check for integer
    try:
        int(value)
        return CellDataType.INTEGER
    except ValueError:
        pass
    
    # Check for decimal
    try:
        Decimal(value)
        return CellDataType.DECIMAL
    except (InvalidOperation, ValueError):
        pass
    
    # Default to string
    return CellDataType.STRING


def _parse_xer_value(value: str, target_type: CellDataType) -> Any:
    """Parse an XER field value to its target type."""
    if value is None or value == "":
        return None
    
    if target_type == CellDataType.BOOLEAN:
        return value.lower() in ("true", "yes", "y", "1")
    
    if target_type == CellDataType.INTEGER:
        try:
            return int(value)
        except ValueError:
            return value
    
    if target_type == CellDataType.DECIMAL:
        try:
            return Decimal(value)
        except (InvalidOperation, ValueError):
            return value
    
    return value


def read_xer_with_fidelity(
    file_path: str | Path,
    mapping_engine: MappingEngine | None = None,
    scope: BackendScope | None = None,
) -> XerImportResult:
    """Read a P6 XER file with complete field-level fidelity tracking.
    
    Args:
        file_path: Path to the XER file
        mapping_engine: Optional mapping engine for field-to-field mapping
        scope: Optional backend scope (defaults to a test scope)
    
    Returns:
        XerImportResult with complete fidelity report
    """
    file_path = Path(file_path)
    file_name = file_path.name
    
    if scope is None:
        # Create a default test scope for import
        scope = BackendScope(
            tenant_id="import",
            project_id="import",
            project_revision=0,
        )
    
    report = ImportFidelityReport(
        source_file=file_name,
        source_format="xer",
        import_started_at=datetime.now(),
    )
    
    tables_processed: list[str] = []
    total_records = 0
    errors: list[str] = []
    
    # Read XER file
    try:
        xer_content = file_path.read_text(encoding="utf-8-sig")
    except Exception as exc:
        errors.append(f"Failed to read XER file: {exc}")
        report.import_completed_at = datetime.now()
        return XerImportResult(
            fidelity_report=report,
            tables_processed=tables_processed,
            total_records=total_records,
            errors=errors,
        )
    
    # Parse XER using existing codec
    codec = P6XerCodec()
    try:
        rows = codec.decode(xer_content, scope)
    except P6XerCodecError as exc:
        errors.append(f"XER parsing error: {exc}")
        report.import_completed_at = datetime.now()
        return XerImportResult(
            fidelity_report=report,
            tables_processed=tables_processed,
            total_records=total_records,
            errors=errors,
        )
    
    # Track each row with fidelity
    current_table: str | None = None
    record_counter = 0
    
    for row in rows:
        table_name = row.extensions.get("p6.xer.table", "UNKNOWN")
        
        if table_name != current_table:
            current_table = table_name
            if table_name not in tables_processed:
                tables_processed.append(table_name)
        
        record_counter += 1
        total_records += 1
        
        # Track each field in the row
        for field_name, field_value in row.values.items():
            # Create coordinate (XER doesn't have real coordinates, so we use table/record/field)
            coord = CellCoordinate(
                file_name=file_name,
                sheet_name=table_name,  # Use table name as "sheet"
                row=record_counter,
                column=0,  # XER doesn't have column numbers
                column_letter=None,
            )
            
            raw_data_type = _detect_xer_field_type(field_value)
            parsed_value = _parse_xer_value(field_value, raw_data_type)
            
            # Create fidelity record
            record = CellFidelityRecord(
                coordinate=coord,
                source_field=field_name,
                raw_value=field_value,
                raw_data_type=raw_data_type,
                parsed_value=parsed_value,
                parsed_data_type=raw_data_type,
                mapping_rule=None,
            )
            
            # Apply mapping if engine provided
            if mapping_engine is not None:
                mapped_record = mapping_engine.map_field(
                    source_value=parsed_value,
                    source_field=field_name,
                    entity_name=table_name.lower(),
                    coordinate=coord,
                )
                # Merge mapping results
                record.mapping_rule = mapped_record.mapping_rule
                record.target_entity = mapped_record.target_entity
                record.target_field = mapped_record.target_field
                record.conversions = mapped_record.conversions
                record.validation_issues = mapped_record.validation_issues
                record.parsed_value = mapped_record.parsed_value
                record.parsed_data_type = mapped_record.parsed_data_type
                record.exclusion_reason = mapped_record.exclusion_reason
            
            report.add_record(record)
    
    report.import_completed_at = datetime.now()
    
    return XerImportResult(
        fidelity_report=report,
        tables_processed=tables_processed,
        total_records=total_records,
        errors=errors,
    )


def extract_xer_tables(file_path: str | Path) -> dict[str, list[dict[str, str]]]:
    """Extract all tables from a XER file as dictionaries.
    
    Args:
        file_path: Path to the XER file
    
    Returns:
        Dictionary mapping table names to lists of row dictionaries
    """
    file_path = Path(file_path)
    xer_content = file_path.read_text(encoding="utf-8-sig")
    
    codec = P6XerCodec()
    scope = BackendScope(
        tenant_id="import",
        project_id="import",
        project_revision=0,
    )
    rows = codec.decode(xer_content, scope)
    
    tables: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        table_name = row.extensions.get("p6.xer.table", "UNKNOWN")
        if table_name not in tables:
            tables[table_name] = []
        tables[table_name].append(dict(row.values))
    
    return tables
