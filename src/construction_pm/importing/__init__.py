"""Reference-project workbook import, source stage.

This package turns the operator's workbook into a validated, canonical dataset.
It deliberately stops before persistence: writing goes through the same project,
activity, relationship and resource services the product uses, so the workbook
can never become a second source of truth or a parallel calculation path.
"""

from .excel_fidelity import (
    ExcelImportResult,
    SheetHeader,
    detect_sheet_headers,
    extract_sheet_data,
    read_workbook_with_fidelity,
)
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
from .mapping import (
    EntityMapping,
    FieldMapping,
    MappingEngine,
    MappingError,
    detect_data_type,
    parse_value,
)
from .msproject_xml_fidelity import (
    MsProjectXmlImportResult,
    extract_msproject_xml_collections,
    read_msproject_xml_with_fidelity,
)
from .p6_xer_fidelity import (
    XerImportResult,
    extract_xer_tables,
    read_xer_with_fidelity,
)
from .p6_xml_fidelity import (
    P6XmlImportResult,
    extract_p6_xml_objects,
    read_p6_xml_with_fidelity,
)
from .reference_projects import (
    CONTRACT_VERSION,
    build_report,
    ImportIssue,
    ImportReport,
    ReferenceDataset,
    Sheet,
    load_dataset,
    read_workbook,
    validate_dataset,
)

from .calendar_baseline_protection import (
    BaselineIdentity,
    CalendarBaselineProtectionReport,
    CalendarBaselineProtector,
    CalendarIdentity,
    ConflictKind,
    ConflictResolution,
    ImportConflict,
)
from .reverse_mapping import (
    ExportReconciler,
    ExportReconciliationReport,
    ReverseMappingEngine,
    TransformationLossKind,
)
from .round_trip_verification import (
    MatchClassification,
    RoundTripReport,
    RoundTripVerifier,
)
from .staging_workflow import (
    ImportStagingSession,
    ImportStagingWorkflow,
    StagingStage,
    StagingStatus,
)

__all__ = [
    "CONTRACT_VERSION",
    "build_report",
    "ImportIssue",
    "ImportReport",
    "ReferenceDataset",
    "Sheet",
    "load_dataset",
    "read_workbook",
    "validate_dataset",
    # Fidelity tracking
    "CellCoordinate",
    "CellDataType",
    "CellFidelityRecord",
    "ConversionRecord",
    "ImportFidelityReport",
    "MappingRule",
    "ValidationIssue",
    "ValidationSeverity",
    # Mapping engine
    "EntityMapping",
    "FieldMapping",
    "MappingEngine",
    "MappingError",
    "detect_data_type",
    "parse_value",
    # Excel fidelity
    "ExcelImportResult",
    "SheetHeader",
    "detect_sheet_headers",
    "extract_sheet_data",
    "read_workbook_with_fidelity",
    # P6 XER fidelity
    "XerImportResult",
    "extract_xer_tables",
    "read_xer_with_fidelity",
    # P6 XML fidelity
    "P6XmlImportResult",
    "extract_p6_xml_objects",
    "read_p6_xml_with_fidelity",
    # MS Project XML fidelity
    "MsProjectXmlImportResult",
    "extract_msproject_xml_collections",
    "read_msproject_xml_with_fidelity",
    # Slice 6: Calendar and Baseline Protection
    "BaselineIdentity",
    "CalendarBaselineProtectionReport",
    "CalendarBaselineProtector",
    "CalendarIdentity",
    "ConflictKind",
    "ConflictResolution",
    "ImportConflict",
    # Slice 7: Reverse Mapping and Export Reconciliation
    "ExportReconciler",
    "ExportReconciliationReport",
    "ReverseMappingEngine",
    "TransformationLossKind",
    # Slice 8: Round-Trip Verification
    "MatchClassification",
    "RoundTripReport",
    "RoundTripVerifier",
    # Slice 9: Seven-Tab Staging Workflow
    "ImportStagingSession",
    "ImportStagingWorkflow",
    "StagingStage",
    "StagingStatus",
]
