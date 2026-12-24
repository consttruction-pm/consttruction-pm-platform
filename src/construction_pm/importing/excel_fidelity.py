"""Excel XLSX/XLS import with cell-level fidelity tracking.

Reads Excel workbooks and produces a complete fidelity report tracking every
source cell's journey from raw value to parsed value to target field mapping.
No silent data loss, no silent substitution, no silent rounding.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover - the annotations are strings under ``from __future__``
    from openpyxl.cell.cell import Cell


def _load_workbook(*args: Any, **kwargs: Any) -> Any:
    """``openpyxl.load_workbook`` reached on first use instead of at import.

    The package root re-exports this module (``importing/__init__.py:9``), and the connector catalog walks
    that package, so an import-time openpyxl put the library's 3.01 s onto every first ``tools/list`` -- a
    listing that reads no workbook. Same contract as the block it replaces, just asked when a workbook is
    actually opened: without the library the caller still gets the install hint. ``Cell`` above stays
    readable in the annotations below; ``Worksheet`` was never used at all.
    """

    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ImportError(
            "openpyxl is required for Excel import. Install with: pip install openpyxl"
        ) from exc
    return load_workbook(*args, **kwargs)

from .fidelity import (
    CellCoordinate,
    CellDataType,
    CellFidelityRecord,
    ImportFidelityReport,
    MappingRule,
    ValidationSeverity,
)
from .mapping import MappingEngine, detect_data_type


@dataclass
class SheetHeader:
    """Header row information for a worksheet."""

    sheet_name: str
    column_map: dict[str, int]  # field_name -> column_index (1-based)
    column_letters: dict[str, str]  # field_name -> column_letter
    header_row: int = 1


@dataclass
class ExcelImportResult:
    """Result of importing an Excel workbook with fidelity tracking."""

    fidelity_report: ImportFidelityReport
    sheets_processed: list[str]
    total_rows: int
    errors: list[str]


def _column_letter_to_index(letter: str) -> int:
    """Convert Excel column letter to 1-based index."""
    result = 0
    for char in letter.upper():
        result = result * 26 + (ord(char) - ord("A") + 1)
    return result


def _index_to_column_letter(index: int) -> str:
    """Convert 1-based column index to Excel column letter."""
    result = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _detect_cell_data_type(cell: Cell) -> CellDataType:
    """Detect the exact data type of an Excel cell."""
    if cell.value is None:
        return CellDataType.NULL

    # Check for formula
    if cell.data_type == "f" or (isinstance(cell.value, str) and cell.value.startswith("=")):
        return CellDataType.FORMULA

    # Check data type from openpyxl
    if cell.data_type == "n":  # numeric
        value = cell.value
        if isinstance(value, bool):
            return CellDataType.BOOLEAN
        if isinstance(value, int):
            return CellDataType.INTEGER
        if isinstance(value, float):
            return CellDataType.DECIMAL
        if isinstance(value, Decimal):
            return CellDataType.DECIMAL

    if cell.data_type == "s":  # string
        value = cell.value
        if value == "":
            return CellDataType.EMPTY_STRING
        return CellDataType.STRING

    if cell.data_type == "b":  # boolean
        return CellDataType.BOOLEAN

    if cell.data_type == "d":  # date
        # Check if it's a datetime or just a date
        if isinstance(cell.value, datetime):
            return CellDataType.DATETIME
        if isinstance(cell.value, date):
            return CellDataType.DATE

    if cell.data_type == "e":  # error
        return CellDataType.ERROR

    # Fallback to generic detection
    return detect_data_type(cell.value)


def _extract_cell_value(cell: Cell) -> Any:
    """Extract the value from an Excel cell, preserving precision."""
    value = cell.value

    if value is None:
        return None

    # Preserve Decimal for numeric values
    if isinstance(value, float):
        # Convert float to Decimal for precision
        return Decimal(str(value))

    if isinstance(value, int):
        return value

    if isinstance(value, bool):
        return value

    if isinstance(value, datetime):
        return value

    if isinstance(value, date):
        return value

    if isinstance(value, str):
        return value

    return value


def read_workbook_with_fidelity(
    file_path: str | Path,
    mapping_engine: MappingEngine | None = None,
) -> ExcelImportResult:
    """Read an Excel workbook with complete cell-level fidelity tracking.

    Args:
        file_path: Path to the Excel file
        mapping_engine: Optional mapping engine for field-to-field mapping

    Returns:
        ExcelImportResult with complete fidelity report
    """
    file_path = Path(file_path)
    file_name = file_path.name

    report = ImportFidelityReport(
        source_file=file_name,
        source_format="xlsx",
        import_started_at=datetime.now(),
    )

    sheets_processed: list[str] = []
    total_rows = 0
    errors: list[str] = []

    try:
        wb = _load_workbook(file_path, data_only=False)
    except Exception as exc:
        errors.append(f"Failed to open workbook: {exc}")
        report.import_completed_at = datetime.now()
        return ExcelImportResult(
            fidelity_report=report,
            sheets_processed=sheets_processed,
            total_rows=total_rows,
            errors=errors,
        )

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        sheets_processed.append(sheet_name)

        # Track header row
        header_row = 1
        headers: dict[str, int] = {}
        header_letters: dict[str, str] = {}

        # Read header row
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=header_row, column=col_idx)
            if cell.value is not None:
                header_name = str(cell.value).strip()
                if header_name:
                    headers[header_name] = col_idx
                    header_letters[header_name] = _index_to_column_letter(col_idx)

                    # Track header cell
                    coord = CellCoordinate(
                        file_name=file_name,
                        sheet_name=sheet_name,
                        row=header_row,
                        column=col_idx,
                        column_letter=_index_to_column_letter(col_idx),
                    )
                    header_record = CellFidelityRecord(
                        coordinate=coord,
                        source_field=header_name,
                        raw_value=cell.value,
                        raw_data_type=_detect_cell_data_type(cell),
                        parsed_value=header_name,
                        parsed_data_type=CellDataType.STRING,
                        mapping_rule=None,
                    )
                    header_record.exclusion_reason = "Header row"
                    report.add_record(header_record)

        # Read data rows
        for row_idx in range(header_row + 1, ws.max_row + 1):
            total_rows += 1

            for header_name, col_idx in headers.items():
                cell = ws.cell(row=row_idx, column=col_idx)
                col_letter = _index_to_column_letter(col_idx)

                coord = CellCoordinate(
                    file_name=file_name,
                    sheet_name=sheet_name,
                    row=row_idx,
                    column=col_idx,
                    column_letter=col_letter,
                )

                raw_value = _extract_cell_value(cell)
                raw_data_type = _detect_cell_data_type(cell)

                # Create fidelity record
                record = CellFidelityRecord(
                    coordinate=coord,
                    source_field=header_name,
                    raw_value=raw_value,
                    raw_data_type=raw_data_type,
                    parsed_value=raw_value,
                    parsed_data_type=raw_data_type,
                    mapping_rule=None,
                )

                # Apply mapping if engine provided
                if mapping_engine is not None:
                    mapped_record = mapping_engine.map_field(
                        source_value=raw_value,
                        source_field=header_name,
                        entity_name=sheet_name.lower(),
                        coordinate=coord,
                    )
                    # Merge mapping results into record
                    record.mapping_rule = mapped_record.mapping_rule
                    record.target_entity = mapped_record.target_entity
                    record.target_field = mapped_record.target_field
                    record.conversions = mapped_record.conversions
                    record.validation_issues = mapped_record.validation_issues
                    record.parsed_value = mapped_record.parsed_value
                    record.parsed_data_type = mapped_record.parsed_data_type
                    record.exclusion_reason = mapped_record.exclusion_reason

                report.add_record(record)

    wb.close()

    report.import_completed_at = datetime.now()

    return ExcelImportResult(
        fidelity_report=report,
        sheets_processed=sheets_processed,
        total_rows=total_rows,
        errors=errors,
    )


def detect_sheet_headers(
    file_path: str | Path,
    sheet_name: str | None = None,
) -> list[SheetHeader]:
    """Detect headers in Excel worksheets.

    Args:
        file_path: Path to the Excel file
        sheet_name: Optional specific sheet to analyze

    Returns:
        List of SheetHeader objects
    """
    file_path = Path(file_path)
    wb = _load_workbook(file_path, read_only=True, data_only=True)

    results: list[SheetHeader] = []

    sheets_to_check = [sheet_name] if sheet_name else wb.sheetnames

    for name in sheets_to_check:
        if name not in wb.sheetnames:
            continue

        ws = wb[name]
        column_map: dict[str, int] = {}
        column_letters: dict[str, str] = {}

        # Read first row as headers
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=1, column=col_idx)
            if cell.value is not None:
                header_name = str(cell.value).strip()
                if header_name:
                    column_map[header_name] = col_idx
                    column_letters[header_name] = _index_to_column_letter(col_idx)

        if column_map:
            results.append(
                SheetHeader(
                    sheet_name=name,
                    column_map=column_map,
                    column_letters=column_letters,
                    header_row=1,
                )
            )

    wb.close()
    return results


def extract_sheet_data(
    file_path: str | Path,
    sheet_name: str,
    header_row: int = 1,
) -> list[dict[str, Any]]:
    """Extract data from an Excel sheet as a list of dictionaries.

    Args:
        file_path: Path to the Excel file
        sheet_name: Name of the sheet to extract
        header_row: Row number containing headers (1-based)

    Returns:
        List of dictionaries, one per row
    """
    file_path = Path(file_path)
    wb = _load_workbook(file_path, data_only=True)

    if sheet_name not in wb.sheetnames:
        wb.close()
        raise ValueError(f"Sheet '{sheet_name}' not found in workbook")

    ws = wb[sheet_name]

    # Read headers
    headers: list[str] = []
    for col_idx in range(1, ws.max_column + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        if cell.value is not None:
            headers.append(str(cell.value).strip())
        else:
            headers.append(f"COL{col_idx}")

    # Read data rows
    data: list[dict[str, Any]] = []
    for row_idx in range(header_row + 1, ws.max_row + 1):
        row_data: dict[str, Any] = {}
        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=row_idx, column=col_idx)
            row_data[header] = _extract_cell_value(cell)
        data.append(row_data)

    wb.close()
    return data
