"""Primavera P6 XML import with cell-level fidelity tracking.

Reads P6 XML files and produces a complete fidelity report tracking every
source field's journey from raw value to parsed value to target field mapping.
P6 XML is an XML-based format with object elements and field children.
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
from ..p6_primavera_xml_codec import P6PrimaveraXmlCodec, P6PrimaveraXmlCodecError
from ..backend_p0.models import BackendScope


@dataclass
class P6XmlImportResult:
    """Result of importing a P6 XML file with fidelity tracking."""

    fidelity_report: ImportFidelityReport
    objects_processed: list[str]
    total_records: int
    errors: list[str]


def _detect_xml_field_type(value: str) -> CellDataType:
    """Detect the data type of an XML field value.
    
    XML stores all values as text, so we need to infer the type.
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
    
    # Check for date/datetime (ISO format)
    try:
        if "T" in value:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            return CellDataType.DATETIME
        else:
            datetime.fromisoformat(value)
            return CellDataType.DATE
    except (ValueError, TypeError):
        pass
    
    # Default to string
    return CellDataType.STRING


def _parse_xml_value(value: str, target_type: CellDataType) -> Any:
    """Parse an XML field value to its target type."""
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
    
    if target_type == CellDataType.DATE:
        try:
            return datetime.fromisoformat(value).date()
        except (ValueError, TypeError):
            return value
    
    if target_type == CellDataType.DATETIME:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return value
    
    return value


def read_p6_xml_with_fidelity(
    file_path: str | Path,
    mapping_engine: MappingEngine | None = None,
    scope: BackendScope | None = None,
) -> P6XmlImportResult:
    """Read a P6 XML file with complete field-level fidelity tracking.
    
    Args:
        file_path: Path to the P6 XML file
        mapping_engine: Optional mapping engine for field-to-field mapping
        scope: Optional backend scope (defaults to a test scope)
    
    Returns:
        P6XmlImportResult with complete fidelity report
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
        source_format="p6_xml",
        import_started_at=datetime.now(),
    )
    
    objects_processed: list[str] = []
    total_records = 0
    errors: list[str] = []
    
    # Read XML file
    try:
        xml_content = file_path.read_text(encoding="utf-8-sig")
    except Exception as exc:
        errors.append(f"Failed to read P6 XML file: {exc}")
        report.import_completed_at = datetime.now()
        return P6XmlImportResult(
            fidelity_report=report,
            objects_processed=objects_processed,
            total_records=total_records,
            errors=errors,
        )
    
    # Parse XML using existing codec
    codec = P6PrimaveraXmlCodec()
    try:
        rows = codec.decode(xml_content, scope)
    except P6PrimaveraXmlCodecError as exc:
        errors.append(f"P6 XML parsing error: {exc}")
        report.import_completed_at = datetime.now()
        return P6XmlImportResult(
            fidelity_report=report,
            objects_processed=objects_processed,
            total_records=total_records,
            errors=errors,
        )
    
    # Track each row with fidelity
    record_counter = 0
    
    for row in rows:
        object_name = row.extensions.get("p6.primavera.xml.object", "UNKNOWN")
        
        if object_name not in objects_processed:
            objects_processed.append(object_name)
        
        record_counter += 1
        total_records += 1
        
        # Track each field in the row
        for field_name, field_value in row.values.items():
            # Create coordinate (XML doesn't have real coordinates, so we use object/record/field)
            coord = CellCoordinate(
                file_name=file_name,
                sheet_name=object_name,  # Use object name as "sheet"
                row=record_counter,
                column=0,  # XML doesn't have column numbers
                column_letter=None,
            )
            
            raw_data_type = _detect_xml_field_type(field_value)
            parsed_value = _parse_xml_value(field_value, raw_data_type)
            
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
                    entity_name=object_name.lower(),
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
    
    return P6XmlImportResult(
        fidelity_report=report,
        objects_processed=objects_processed,
        total_records=total_records,
        errors=errors,
    )


def extract_p6_xml_objects(file_path: str | Path) -> dict[str, list[dict[str, str]]]:
    """Extract all objects from a P6 XML file as dictionaries.
    
    Args:
        file_path: Path to the P6 XML file
    
    Returns:
        Dictionary mapping object names to lists of field dictionaries
    """
    file_path = Path(file_path)
    xml_content = file_path.read_text(encoding="utf-8-sig")
    
    codec = P6PrimaveraXmlCodec()
    scope = BackendScope(
        tenant_id="import",
        project_id="import",
        project_revision=0,
    )
    rows = codec.decode(xml_content, scope)
    
    objects: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        object_name = row.extensions.get("p6.primavera.xml.object", "UNKNOWN")
        if object_name not in objects:
            objects[object_name] = []
        objects[object_name].append(dict(row.values))
    
    return objects
