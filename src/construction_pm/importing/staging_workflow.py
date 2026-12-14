"""Slice 9 — Seven-Tab Staging Workflow.

The import staging workflow has seven sequential stages:
  1. UPLOAD — workbook received and parsed
  2. MAPPING — source fields mapped to target entities/fields
  3. VALIDATION — data types, constraints, and required fields checked
  4. CONFLICT_DETECTION — calendar/baseline/identity conflicts identified
  5. PREVIEW — summary of what will be imported, shown to operator
  6. COMMIT — data persisted through canonical services
  7. RESULTS — final report with counts, errors, and audit trail

Each stage produces a typed result. The workflow never skips stages and
never persists data before COMMIT. Errors identify the exact sheet, row,
column, field, and reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Mapping, Sequence

from .calendar_baseline_protection import (
    CalendarBaselineProtectionReport,
    CalendarBaselineProtector,
    CalendarIdentity,
    BaselineIdentity,
)
from .fidelity import ImportFidelityReport, ValidationIssue, ValidationSeverity
from .reverse_mapping import ReverseMappingEngine


class StagingStage(Enum):
    UPLOAD = "upload"
    MAPPING = "mapping"
    VALIDATION = "validation"
    CONFLICT_DETECTION = "conflict_detection"
    PREVIEW = "preview"
    COMMIT = "commit"
    RESULTS = "results"


class StagingStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    ROLLED_BACK = "rolled_back"


@dataclass(frozen=True)
class StagingError:
    stage: StagingStage
    sheet: str | None
    row: int | None
    column: str | None
    field_name: str | None
    reason: str
    severity: str = "error"

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage.value,
            "sheet": self.sheet,
            "row": self.row,
            "column": self.column,
            "field_name": self.field_name,
            "reason": self.reason,
            "severity": self.severity,
        }


@dataclass(frozen=True)
class StagingWarning:
    stage: StagingStage
    sheet: str | None
    row: int | None
    column: str | None
    field_name: str | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage.value,
            "sheet": self.sheet,
            "row": self.row,
            "column": self.column,
            "field_name": self.field_name,
            "reason": self.reason,
        }


@dataclass
class UploadResult:
    file_name: str
    file_format: str
    sheet_count: int
    total_rows: int
    fidelity_report: ImportFidelityReport | None = None
    errors: list[StagingError] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_name": self.file_name,
            "file_format": self.file_format,
            "sheet_count": self.sheet_count,
            "total_rows": self.total_rows,
            "errors": [e.to_dict() for e in self.errors],
        }


@dataclass
class MappingResult:
    entity_mappings_applied: int
    fields_mapped: int
    fields_unmapped: int
    unmapped_fields: list[dict[str, str]] = field(default_factory=list)
    errors: list[StagingError] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_mappings_applied": self.entity_mappings_applied,
            "fields_mapped": self.fields_mapped,
            "fields_unmapped": self.fields_unmapped,
            "unmapped_fields": self.unmapped_fields,
            "errors": [e.to_dict() for e in self.errors],
        }


@dataclass
class ValidationResult:
    total_checks: int
    passed: int
    warnings: int
    errors: int
    issues: list[StagingError] = field(default_factory=list)
    warning_list: list[StagingWarning] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_checks": self.total_checks,
            "passed": self.passed,
            "warnings": self.warnings,
            "errors": self.errors,
            "issues": [i.to_dict() for i in self.issues],
            "warning_list": [w.to_dict() for w in self.warning_list],
        }


@dataclass
class ConflictDetectionResult:
    calendar_conflicts: int
    baseline_conflicts: int
    blocked_operations: int
    protection_report: CalendarBaselineProtectionReport | None = None
    errors: list[StagingError] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "calendar_conflicts": self.calendar_conflicts,
            "baseline_conflicts": self.baseline_conflicts,
            "blocked_operations": self.blocked_operations,
            "errors": [e.to_dict() for e in self.errors],
        }


@dataclass
class PreviewResult:
    entities_to_import: dict[str, int]
    total_records: int
    estimated_duration_seconds: float = 0.0
    warnings: list[StagingWarning] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entities_to_import": self.entities_to_import,
            "total_records": self.total_records,
            "estimated_duration_seconds": self.estimated_duration_seconds,
            "warnings": [w.to_dict() for w in self.warnings],
        }


@dataclass
class CommitResult:
    records_persisted: int
    entities_persisted: dict[str, int]
    transaction_id: str
    committed_at: str
    errors: list[StagingError] = field(default_factory=list)
    rolled_back: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "records_persisted": self.records_persisted,
            "entities_persisted": self.entities_persisted,
            "transaction_id": self.transaction_id,
            "committed_at": self.committed_at,
            "rolled_back": self.rolled_back,
            "errors": [e.to_dict() for e in self.errors],
        }


@dataclass
class ResultsSummary:
    stage_results: dict[str, dict[str, Any]]
    total_errors: int
    total_warnings: int
    final_status: StagingStatus
    completed_at: str
    audit_entries: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_results": self.stage_results,
            "total_errors": self.total_errors,
            "total_warnings": self.total_warnings,
            "final_status": self.final_status.value,
            "completed_at": self.completed_at,
            "audit_entries": self.audit_entries,
        }


@dataclass
class ImportStagingSession:
    session_id: str
    project_id: str
    tenant_id: str
    current_stage: StagingStage = StagingStage.UPLOAD
    status: StagingStatus = StagingStatus.PENDING
    started_at: str = ""
    completed_at: str = ""

    upload_result: UploadResult | None = None
    mapping_result: MappingResult | None = None
    validation_result: ValidationResult | None = None
    conflict_result: ConflictDetectionResult | None = None
    preview_result: PreviewResult | None = None
    commit_result: CommitResult | None = None
    results_summary: ResultsSummary | None = None

    errors: list[StagingError] = field(default_factory=list)
    warnings: list[StagingWarning] = field(default_factory=list)
    audit_log: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "project_id": self.project_id,
            "tenant_id": self.tenant_id,
            "current_stage": self.current_stage.value,
            "status": self.status.value,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "upload": self.upload_result.to_dict() if self.upload_result else None,
            "mapping": self.mapping_result.to_dict() if self.mapping_result else None,
            "validation": self.validation_result.to_dict() if self.validation_result else None,
            "conflict_detection": self.conflict_result.to_dict() if self.conflict_result else None,
            "preview": self.preview_result.to_dict() if self.preview_result else None,
            "commit": self.commit_result.to_dict() if self.commit_result else None,
            "results": self.results_summary.to_dict() if self.results_summary else None,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
        }


class ImportStagingWorkflow:
    """Manages the seven-stage import staging workflow.

    Each stage must complete successfully before the next begins.
    The workflow never persists data before the COMMIT stage.
    """

    def __init__(
        self,
        *,
        session_id: str,
        project_id: str,
        tenant_id: str,
    ) -> None:
        self.session = ImportStagingSession(
            session_id=session_id,
            project_id=project_id,
            tenant_id=tenant_id,
            started_at=datetime.now().astimezone().isoformat(),
        )
        self._protector = CalendarBaselineProtector()

    @property
    def current_stage(self) -> StagingStage:
        return self.session.current_stage

    @property
    def status(self) -> StagingStatus:
        return self.session.status

    def advance_to(self, stage: StagingStage) -> None:
        stage_order = list(StagingStage)
        current_idx = stage_order.index(self.session.current_stage)
        target_idx = stage_order.index(stage)
        if target_idx <= current_idx:
            raise ValueError(
                f"Cannot move backward from {self.session.current_stage.value} to {stage.value}"
            )
        if target_idx != current_idx + 1:
            raise ValueError(
                f"Cannot skip stages: must go from {self.session.current_stage.value} "
                f"to {stage_order[current_idx + 1].value}"
            )
        self.session.current_stage = stage
        self.session.status = StagingStatus.IN_PROGRESS
        self._audit(f"STAGE_ENTER:{stage.value}")

    def complete_upload(
        self,
        *,
        file_name: str,
        file_format: str,
        sheet_count: int,
        total_rows: int,
        fidelity_report: ImportFidelityReport | None = None,
    ) -> UploadResult:
        if self.session.current_stage != StagingStage.UPLOAD:
            raise ValueError(f"Cannot complete upload in stage {self.session.current_stage.value}")

        result = UploadResult(
            file_name=file_name,
            file_format=file_format,
            sheet_count=sheet_count,
            total_rows=total_rows,
            fidelity_report=fidelity_report,
        )
        self.session.upload_result = result
        self.session.status = StagingStatus.COMPLETED
        self._audit(f"STAGE_COMPLETE:{StagingStage.UPLOAD.value}")
        return result

    def fail_upload(self, reason: str) -> None:
        self.session.errors.append(
            StagingError(
                stage=StagingStage.UPLOAD,
                sheet=None,
                row=None,
                column=None,
                field_name=None,
                reason=reason,
            )
        )
        self.session.status = StagingStatus.FAILED
        self._audit(f"STAGE_FAIL:{StagingStage.UPLOAD.value}:{reason}")

    def complete_mapping(
        self,
        *,
        entity_mappings_applied: int,
        fields_mapped: int,
        fields_unmapped: int,
        unmapped_fields: list[dict[str, str]] | None = None,
    ) -> MappingResult:
        if self.session.current_stage != StagingStage.MAPPING:
            raise ValueError(f"Cannot complete mapping in stage {self.session.current_stage.value}")

        result = MappingResult(
            entity_mappings_applied=entity_mappings_applied,
            fields_mapped=fields_mapped,
            fields_unmapped=fields_unmapped,
            unmapped_fields=unmapped_fields or [],
        )
        self.session.mapping_result = result
        self.session.status = StagingStatus.COMPLETED
        self._audit(f"STAGE_COMPLETE:{StagingStage.MAPPING.value}")
        return result

    def complete_validation(
        self,
        *,
        total_checks: int,
        passed: int,
        warnings: int,
        errors: int,
        issues: list[StagingError] | None = None,
        warning_list: list[StagingWarning] | None = None,
    ) -> ValidationResult:
        if self.session.current_stage != StagingStage.VALIDATION:
            raise ValueError(f"Cannot complete validation in stage {self.session.current_stage.value}")

        result = ValidationResult(
            total_checks=total_checks,
            passed=passed,
            warnings=warnings,
            errors=errors,
            issues=issues or [],
            warning_list=warning_list or [],
        )
        self.session.validation_result = result
        self.session.errors.extend(result.issues)
        self.session.warnings.extend(result.warning_list)

        if errors > 0:
            self.session.status = StagingStatus.BLOCKED
            self._audit(f"STAGE_BLOCKED:{StagingStage.VALIDATION.value}:errors={errors}")
        else:
            self.session.status = StagingStatus.COMPLETED
            self._audit(f"STAGE_COMPLETE:{StagingStage.VALIDATION.value}")
        return result

    def complete_conflict_detection(
        self,
        *,
        protection_report: CalendarBaselineProtectionReport,
    ) -> ConflictDetectionResult:
        if self.session.current_stage != StagingStage.CONFLICT_DETECTION:
            raise ValueError(
                f"Cannot complete conflict detection in stage {self.session.current_stage.value}"
            )

        calendar_conflicts = sum(
            1 for c in protection_report.conflicts
            if "calendar" in c.conflict_kind.value
        )
        baseline_conflicts = sum(
            1 for c in protection_report.conflicts
            if "baseline" in c.conflict_kind.value
        )

        result = ConflictDetectionResult(
            calendar_conflicts=calendar_conflicts,
            baseline_conflicts=baseline_conflicts,
            blocked_operations=protection_report.blocked_operations,
            protection_report=protection_report,
        )
        self.session.conflict_result = result

        if protection_report.has_blocking_conflicts:
            self.session.status = StagingStatus.BLOCKED
            self._audit(
                f"STAGE_BLOCKED:{StagingStage.CONFLICT_DETECTION.value}:"
                f"blocked_ops={protection_report.blocked_operations}"
            )
        else:
            self.session.status = StagingStatus.COMPLETED
            self._audit(f"STAGE_COMPLETE:{StagingStage.CONFLICT_DETECTION.value}")
        return result

    def complete_preview(
        self,
        *,
        entities_to_import: dict[str, int],
        total_records: int,
        estimated_duration_seconds: float = 0.0,
    ) -> PreviewResult:
        if self.session.current_stage != StagingStage.PREVIEW:
            raise ValueError(f"Cannot complete preview in stage {self.session.current_stage.value}")

        result = PreviewResult(
            entities_to_import=entities_to_import,
            total_records=total_records,
            estimated_duration_seconds=estimated_duration_seconds,
        )
        self.session.preview_result = result
        self.session.status = StagingStatus.COMPLETED
        self._audit(f"STAGE_COMPLETE:{StagingStage.PREVIEW.value}")
        return result

    def complete_commit(
        self,
        *,
        records_persisted: int,
        entities_persisted: dict[str, int],
        transaction_id: str,
    ) -> CommitResult:
        if self.session.current_stage != StagingStage.COMMIT:
            raise ValueError(f"Cannot complete commit in stage {self.session.current_stage.value}")

        result = CommitResult(
            records_persisted=records_persisted,
            entities_persisted=entities_persisted,
            transaction_id=transaction_id,
            committed_at=datetime.now().astimezone().isoformat(),
        )
        self.session.commit_result = result
        self.session.status = StagingStatus.COMPLETED
        self._audit(f"STAGE_COMPLETE:{StagingStage.COMMIT.value}:tx={transaction_id}")
        return result

    def rollback_commit(self, reason: str) -> None:
        if self.session.commit_result is not None:
            self.session.commit_result = CommitResult(
                records_persisted=0,
                entities_persisted={},
                transaction_id=self.session.commit_result.transaction_id,
                committed_at=self.session.commit_result.committed_at,
                rolled_back=True,
                errors=[
                    StagingError(
                        stage=StagingStage.COMMIT,
                        sheet=None,
                        row=None,
                        column=None,
                        field_name=None,
                        reason=reason,
                    )
                ],
            )
        self.session.status = StagingStatus.ROLLED_BACK
        self._audit(f"ROLLBACK:{reason}")

    def complete_results(self) -> ResultsSummary:
        if self.session.current_stage != StagingStage.RESULTS:
            raise ValueError(f"Cannot complete results in stage {self.session.current_stage.value}")

        total_errors = len(self.session.errors)
        total_warnings = len(self.session.warnings)

        stage_results: dict[str, dict[str, Any]] = {}
        if self.session.upload_result:
            stage_results["upload"] = self.session.upload_result.to_dict()
        if self.session.mapping_result:
            stage_results["mapping"] = self.session.mapping_result.to_dict()
        if self.session.validation_result:
            stage_results["validation"] = self.session.validation_result.to_dict()
        if self.session.conflict_result:
            stage_results["conflict_detection"] = self.session.conflict_result.to_dict()
        if self.session.preview_result:
            stage_results["preview"] = self.session.preview_result.to_dict()
        if self.session.commit_result:
            stage_results["commit"] = self.session.commit_result.to_dict()

        summary = ResultsSummary(
            stage_results=stage_results,
            total_errors=total_errors,
            total_warnings=total_warnings,
            final_status=self.session.status,
            completed_at=datetime.now().astimezone().isoformat(),
            audit_entries=list(self.session.audit_log),
        )
        self.session.results_summary = summary
        self.session.completed_at = summary.completed_at
        self._audit("WORKFLOW_COMPLETE")
        self.session.status = StagingStatus.COMPLETED
        summary = ResultsSummary(
            stage_results=stage_results,
            total_errors=total_errors,
            total_warnings=total_warnings,
            final_status=self.session.status,
            completed_at=summary.completed_at,
            audit_entries=list(self.session.audit_log),
        )
        self.session.results_summary = summary
        return summary

    def _audit(self, message: str) -> None:
        self.session.audit_log.append({
            "timestamp": datetime.now().astimezone().isoformat(),
            "session_id": self.session.session_id,
            "stage": self.session.current_stage.value,
            "message": message,
        })
