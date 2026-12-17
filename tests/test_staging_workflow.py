"""Tests for Slice 9 — Seven-Tab Staging Workflow."""

from __future__ import annotations

import pytest

from construction_pm.importing.staging_workflow import (
    ImportStagingWorkflow,
    StagingStage,
    StagingStatus,
)
from construction_pm.importing.calendar_baseline_protection import (
    CalendarBaselineProtectionReport,
)


def _make_workflow() -> ImportStagingWorkflow:
    return ImportStagingWorkflow(
        session_id="SESSION-001",
        project_id="PROJ-001",
        tenant_id="TENANT-001",
    )


class TestStageProgression:
    def test_starts_at_upload(self) -> None:
        wf = _make_workflow()
        assert wf.current_stage == StagingStage.UPLOAD
        assert wf.status == StagingStatus.PENDING

    def test_advance_to_next_stage(self) -> None:
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        assert wf.current_stage == StagingStage.MAPPING
        assert wf.status == StagingStatus.IN_PROGRESS

    def test_cannot_skip_stages(self) -> None:
        wf = _make_workflow()
        with pytest.raises(ValueError, match="Cannot skip stages"):
            wf.advance_to(StagingStage.VALIDATION)

    def test_cannot_go_backward(self) -> None:
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        with pytest.raises(ValueError, match="Cannot move backward"):
            wf.advance_to(StagingStage.UPLOAD)

    def test_full_progression(self) -> None:
        wf = _make_workflow()
        stages = [
            StagingStage.MAPPING,
            StagingStage.VALIDATION,
            StagingStage.CONFLICT_DETECTION,
            StagingStage.PREVIEW,
            StagingStage.COMMIT,
            StagingStage.RESULTS,
        ]
        for stage in stages:
            wf.advance_to(stage)
            assert wf.current_stage == stage


class TestUploadStage:
    def test_complete_upload(self) -> None:
        wf = _make_workflow()
        result = wf.complete_upload(
            file_name="project.xlsx",
            file_format="xlsx",
            sheet_count=5,
            total_rows=100,
        )
        assert result.file_name == "project.xlsx"
        assert result.sheet_count == 5
        assert result.total_rows == 100
        assert wf.status == StagingStatus.COMPLETED

    def test_fail_upload(self) -> None:
        wf = _make_workflow()
        wf.fail_upload("File format not supported")
        assert wf.status == StagingStatus.FAILED
        assert len(wf.session.errors) == 1
        assert "not supported" in wf.session.errors[0].reason

    def test_cannot_complete_upload_in_wrong_stage(self) -> None:
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        with pytest.raises(ValueError):
            wf.complete_upload(file_name="x.xlsx", file_format="xlsx", sheet_count=1, total_rows=1)


class TestMappingStage:
    def test_complete_mapping(self) -> None:
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        result = wf.complete_mapping(
            entity_mappings_applied=3,
            fields_mapped=15,
            fields_unmapped=2,
            unmapped_fields=[{"entity": "activity", "field": "udf_x"}],
        )
        assert result.entity_mappings_applied == 3
        assert result.fields_mapped == 15
        assert result.fields_unmapped == 2
        assert wf.status == StagingStatus.COMPLETED


class TestValidationStage:
    def test_validation_passes(self) -> None:
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        result = wf.complete_validation(total_checks=50, passed=50, warnings=0, errors=0)
        assert result.passed == 50
        assert result.errors == 0
        assert wf.status == StagingStatus.COMPLETED

    def test_validation_blocks_on_errors(self) -> None:
        from construction_pm.importing.staging_workflow import StagingError
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        issue = StagingError(
            stage=StagingStage.VALIDATION,
            sheet="Activities",
            row=5,
            column="C",
            field_name="Duration",
            reason="Duration must be positive",
        )
        result = wf.complete_validation(
            total_checks=50, passed=49, warnings=0, errors=1, issues=[issue]
        )
        assert result.errors == 1
        assert wf.status == StagingStatus.BLOCKED


class TestConflictDetectionStage:
    def test_no_conflicts(self) -> None:
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        wf.complete_validation(total_checks=10, passed=10, warnings=0, errors=0)
        wf.advance_to(StagingStage.CONFLICT_DETECTION)
        protection_report = CalendarBaselineProtectionReport()
        result = wf.complete_conflict_detection(protection_report=protection_report)
        assert result.calendar_conflicts == 0
        assert result.baseline_conflicts == 0
        assert wf.status == StagingStatus.COMPLETED

    def test_blocking_conflicts(self) -> None:
        from construction_pm.importing.calendar_baseline_protection import (
            ImportConflict,
            ConflictKind,
            ConflictResolution,
        )
        wf = _make_workflow()
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        wf.complete_validation(total_checks=10, passed=10, warnings=0, errors=0)
        wf.advance_to(StagingStage.CONFLICT_DETECTION)
        protection_report = CalendarBaselineProtectionReport()
        protection_report.conflicts.append(
            ImportConflict(
                conflict_kind=ConflictKind.CALENDAR_REASSIGN,
                existing_id="CAL-001",
                existing_fingerprint="fp1",
                incoming_fingerprint="fp2",
                resolution=ConflictResolution.BLOCKED,
                detail="Calendar name change blocked",
            )
        )
        protection_report.blocked_operations = 1
        result = wf.complete_conflict_detection(protection_report=protection_report)
        assert result.calendar_conflicts == 1
        assert result.blocked_operations == 1
        assert wf.status == StagingStatus.BLOCKED


class TestPreviewAndCommit:
    def test_complete_preview(self) -> None:
        wf = _make_workflow()
        wf.complete_upload(file_name="test.xlsx", file_format="xlsx", sheet_count=1, total_rows=10)
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        wf.complete_validation(total_checks=10, passed=10, warnings=0, errors=0)
        wf.advance_to(StagingStage.CONFLICT_DETECTION)
        wf.complete_conflict_detection(protection_report=CalendarBaselineProtectionReport())
        wf.advance_to(StagingStage.PREVIEW)
        result = wf.complete_preview(
            entities_to_import={"activity": 50, "resource": 10},
            total_records=60,
        )
        assert result.total_records == 60
        assert wf.status == StagingStatus.COMPLETED

    def test_complete_commit(self) -> None:
        wf = _make_workflow()
        wf.complete_upload(file_name="test.xlsx", file_format="xlsx", sheet_count=1, total_rows=10)
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        wf.complete_validation(total_checks=10, passed=10, warnings=0, errors=0)
        wf.advance_to(StagingStage.CONFLICT_DETECTION)
        wf.complete_conflict_detection(protection_report=CalendarBaselineProtectionReport())
        wf.advance_to(StagingStage.PREVIEW)
        wf.complete_preview(entities_to_import={"activity": 50}, total_records=50)
        wf.advance_to(StagingStage.COMMIT)
        result = wf.complete_commit(
            records_persisted=50,
            entities_persisted={"activity": 50},
            transaction_id="TX-001",
        )
        assert result.records_persisted == 50
        assert result.transaction_id == "TX-001"
        assert not result.rolled_back
        assert wf.status == StagingStatus.COMPLETED

    def test_rollback_commit(self) -> None:
        wf = _make_workflow()
        wf.complete_upload(file_name="test.xlsx", file_format="xlsx", sheet_count=1, total_rows=10)
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        wf.complete_validation(total_checks=10, passed=10, warnings=0, errors=0)
        wf.advance_to(StagingStage.CONFLICT_DETECTION)
        wf.complete_conflict_detection(protection_report=CalendarBaselineProtectionReport())
        wf.advance_to(StagingStage.PREVIEW)
        wf.complete_preview(entities_to_import={"activity": 50}, total_records=50)
        wf.advance_to(StagingStage.COMMIT)
        wf.complete_commit(records_persisted=50, entities_persisted={"activity": 50}, transaction_id="TX-001")
        wf.rollback_commit("Database constraint violation")
        assert wf.status == StagingStatus.ROLLED_BACK
        assert wf.session.commit_result.rolled_back is True


class TestResultsStage:
    def test_complete_results(self) -> None:
        wf = _make_workflow()
        wf.complete_upload(file_name="test.xlsx", file_format="xlsx", sheet_count=3, total_rows=50)
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=2, fields_mapped=10, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        wf.complete_validation(total_checks=20, passed=20, warnings=0, errors=0)
        wf.advance_to(StagingStage.CONFLICT_DETECTION)
        wf.complete_conflict_detection(protection_report=CalendarBaselineProtectionReport())
        wf.advance_to(StagingStage.PREVIEW)
        wf.complete_preview(entities_to_import={"activity": 30}, total_records=30)
        wf.advance_to(StagingStage.COMMIT)
        wf.complete_commit(records_persisted=30, entities_persisted={"activity": 30}, transaction_id="TX-001")
        wf.advance_to(StagingStage.RESULTS)
        summary = wf.complete_results()
        assert summary.total_errors == 0
        assert summary.final_status == StagingStatus.COMPLETED
        assert "upload" in summary.stage_results
        assert "commit" in summary.stage_results
        assert len(summary.audit_entries) > 0


class TestSessionSerialization:
    def test_session_to_dict(self) -> None:
        wf = _make_workflow()
        wf.complete_upload(file_name="test.xlsx", file_format="xlsx", sheet_count=1, total_rows=10)
        d = wf.session.to_dict()
        assert d["session_id"] == "SESSION-001"
        assert d["project_id"] == "PROJ-001"
        assert d["current_stage"] == "upload"
        assert d["status"] == "completed"
        assert d["upload"]["file_name"] == "test.xlsx"

    def test_error_to_dict(self) -> None:
        from construction_pm.importing.staging_workflow import StagingError
        err = StagingError(
            stage=StagingStage.VALIDATION,
            sheet="Activities",
            row=10,
            column="D",
            field_name="Duration",
            reason="Must be positive",
        )
        d = err.to_dict()
        assert d["stage"] == "validation"
        assert d["sheet"] == "Activities"
        assert d["row"] == 10
        assert d["column"] == "D"
        assert d["field_name"] == "Duration"


class TestAuditTrail:
    def test_audit_entries_recorded(self) -> None:
        wf = _make_workflow()
        wf.complete_upload(file_name="test.xlsx", file_format="xlsx", sheet_count=1, total_rows=10)
        assert len(wf.session.audit_log) >= 1
        assert any("STAGE_COMPLETE" in e["message"] for e in wf.session.audit_log)

    def test_full_workflow_audit(self) -> None:
        wf = _make_workflow()
        wf.complete_upload(file_name="test.xlsx", file_format="xlsx", sheet_count=1, total_rows=10)
        wf.advance_to(StagingStage.MAPPING)
        wf.complete_mapping(entity_mappings_applied=1, fields_mapped=5, fields_unmapped=0)
        wf.advance_to(StagingStage.VALIDATION)
        wf.complete_validation(total_checks=10, passed=10, warnings=0, errors=0)
        wf.advance_to(StagingStage.CONFLICT_DETECTION)
        wf.complete_conflict_detection(protection_report=CalendarBaselineProtectionReport())
        wf.advance_to(StagingStage.PREVIEW)
        wf.complete_preview(entities_to_import={"activity": 10}, total_records=10)
        wf.advance_to(StagingStage.COMMIT)
        wf.complete_commit(records_persisted=10, entities_persisted={"activity": 10}, transaction_id="TX-001")
        wf.advance_to(StagingStage.RESULTS)
        wf.complete_results()
        messages = [e["message"] for e in wf.session.audit_log]
        assert "WORKFLOW_COMPLETE" in messages
