"""Tests for Slice 7 — Reverse Mapping and Export Reconciliation."""

from __future__ import annotations

from decimal import Decimal

import pytest

from construction_pm.importing.reverse_mapping import (
    ExportReconciler,
    ExportReconciliationReport,
    ReverseMappingEngine,
    TransformationLossKind,
)
from construction_pm.importing.mapping import EntityMapping, MappingEngine


def _make_activity_mapping() -> EntityMapping:
    entity = EntityMapping(entity_name="activity")
    entity.add_field(source_field="ActivityId", target_field="id", required=True)
    entity.add_field(source_field="ActivityName", target_field="name")
    entity.add_field(source_field="Duration", target_field="duration_hours")
    entity.add_field(source_field="StartDate", target_field="start_date")
    return entity


class TestReverseMappingEngine:
    def test_register_and_retrieve(self) -> None:
        engine = ReverseMappingEngine()
        entity = _make_activity_mapping()
        engine.register_forward_mapping(entity)
        reverse = engine.get_reverse_mappings("activity")
        assert len(reverse) == 4
        source_fields = {r.source_field for r in reverse}
        assert "ActivityId" in source_fields
        assert "ActivityName" in source_fields

    def test_unknown_entity_returns_empty(self) -> None:
        engine = ReverseMappingEngine()
        assert engine.get_reverse_mappings("nonexistent") == []

    def test_unsupported_field_tracking(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_unsupported_field("activity", "CustomField1", "No reverse mapping")
        assert not engine.is_field_supported("activity", "CustomField1")
        assert engine.is_field_supported("activity", "id")


class TestExportRecord:
    def test_export_simple_record(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_forward_mapping(_make_activity_mapping())
        persisted = {
            "id": "A100",
            "name": "Foundation",
            "duration_hours": 120,
            "start_date": "2026-01-20",
        }
        exported, report = engine.export_record("activity", persisted)
        assert exported["ActivityId"] == "A100"
        assert exported["ActivityName"] == "Foundation"
        assert exported["Duration"] == 120
        assert report.total_fields_exported == 4
        assert report.total_fields_unsupported == 0

    def test_export_with_unsupported_fields(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_forward_mapping(_make_activity_mapping())
        engine.register_unsupported_field("activity", "UDF_Custom", "No reverse mapping")
        persisted = {
            "id": "A100",
            "name": "Foundation",
            "duration_hours": 120,
            "start_date": "2026-01-20",
            "UDF_Custom": "some_value",
        }
        exported, report = engine.export_record("activity", persisted)
        assert report.total_fields_unsupported == 1
        assert report.has_unsupported
        assert len(report.unsupported_fields) == 1
        assert report.unsupported_fields[0].target_field == "UDF_Custom"

    def test_export_with_transformation_loss(self) -> None:
        def to_decimal(v):
            return Decimal(str(v))
        
        engine = ReverseMappingEngine()
        entity = EntityMapping(entity_name="resource")
        entity.add_field(
            source_field="Rate",
            target_field="rate",
            transformation=to_decimal,
        )
        engine.register_forward_mapping(entity)
        persisted = {"rate": Decimal("25.50")}
        exported, report = engine.export_record("resource", persisted)
        assert report.total_fields_lossy >= 1
        assert report.has_lossy

    def test_export_handles_none_values(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_forward_mapping(_make_activity_mapping())
        persisted = {
            "id": "A100",
            "name": None,
            "duration_hours": None,
            "start_date": None,
        }
        exported, report = engine.export_record("activity", persisted)
        assert exported["ActivityId"] == "A100"
        assert exported["ActivityName"] is None
        assert report.total_fields_exported == 4


class TestExportReconciler:
    def test_reconcile_multiple_records(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_forward_mapping(_make_activity_mapping())
        reconciler = ExportReconciler(engine)
        records = [
            {"id": "A100", "name": "Foundation", "duration_hours": 120, "start_date": "2026-01-20"},
            {"id": "A101", "name": "Framing", "duration_hours": 240, "start_date": "2026-02-01"},
        ]
        report = reconciler.reconcile_export("activity", records)
        assert report.total_fields_exported == 8
        assert len(report.identity_map) == 2

    def test_reconcile_with_original_import_data(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_forward_mapping(_make_activity_mapping())
        reconciler = ExportReconciler(engine)
        persisted = [
            {"id": "A100", "name": "Foundation", "duration_hours": 120, "start_date": "2026-01-20"},
        ]
        original = [
            {"ActivityId": "A100", "ActivityName": "Foundation", "Duration": 120, "StartDate": "2026-01-20"},
        ]
        report = reconciler.reconcile_export(
            "activity", persisted, original_import_data=original
        )
        assert report.entity_name == "activity"
        assert report.total_fields_exported == 4

    def test_reconcile_detects_persisted_vs_import_differences(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_forward_mapping(_make_activity_mapping())
        reconciler = ExportReconciler(engine)
        persisted = [
            {"id": "A100", "name": "Foundation", "duration_hours": 125, "start_date": "2026-01-20"},
        ]
        original = [
            {"ActivityId": "A100", "ActivityName": "Foundation", "Duration": 120, "StartDate": "2026-01-20"},
        ]
        report = reconciler.reconcile_export(
            "activity", persisted, original_import_data=original
        )
        assert report.total_fields_lossy >= 1
        duration_diffs = [
            lt for lt in report.lossy_transforms
            if lt.target_field == "duration_hours"
        ]
        assert len(duration_diffs) >= 1


class TestReportSerialization:
    def test_summary_structure(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_forward_mapping(_make_activity_mapping())
        engine.register_unsupported_field("activity", "UDF_X", "No mapping")
        records = [{"id": "A100", "name": "Test", "duration_hours": 80, "start_date": "2026-01-01"}]
        reconciler = ExportReconciler(engine)
        report = reconciler.reconcile_export("activity", records)
        summary = report.summary()
        assert summary["entity_name"] == "activity"
        assert summary["total_fields_exported"] == 4
        assert summary["total_fields_unsupported"] == 1
        assert "unsupported_fields" in summary

    def test_unsupported_field_serializable(self) -> None:
        engine = ReverseMappingEngine()
        engine.register_unsupported_field("activity", "UDF_X", "No mapping")
        persisted = {"UDF_X": Decimal("42.5")}
        _, report = engine.export_record("activity", persisted)
        d = report.unsupported_fields[0].to_dict()
        assert d["target_field"] == "UDF_X"
        assert d["value"] == "42.5"

    def test_lossy_transform_serializable(self) -> None:
        def to_decimal(v):
            return Decimal(str(v))
        
        engine = ReverseMappingEngine()
        entity = EntityMapping(entity_name="resource")
        entity.add_field(
            source_field="Rate",
            target_field="rate",
            transformation=to_decimal,
        )
        engine.register_forward_mapping(entity)
        persisted = {"rate": Decimal("25.50")}
        _, report = engine.export_record("resource", persisted)
        assert len(report.lossy_transforms) >= 1
        d = report.lossy_transforms[0].to_dict()
        assert "loss_kind" in d
        assert "original_value" in d
