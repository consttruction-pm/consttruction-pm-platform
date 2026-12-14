"""Tests for Slice 10 — Golden Test Datasets."""

from __future__ import annotations

from decimal import Decimal

import pytest

from construction_pm.importing.golden_datasets import (
    DatasetStatus,
    GoldenDataset,
    GoldenDatasetRegistry,
    build_boundary_dataset,
    build_default_registry,
    build_negative_dataset,
    build_synthetic_activity_dataset,
)


class TestSyntheticDataset:
    def test_has_all_entities(self) -> None:
        data = build_synthetic_activity_dataset()
        assert "activity" in data
        assert "relationship" in data
        assert "resource" in data
        assert "assignment" in data
        assert "calendar" in data
        assert "baseline" in data

    def test_activity_count(self) -> None:
        data = build_synthetic_activity_dataset()
        assert len(data["activity"]) == 3

    def test_relationship_count(self) -> None:
        data = build_synthetic_activity_dataset()
        assert len(data["relationship"]) == 2

    def test_resource_count(self) -> None:
        data = build_synthetic_activity_dataset()
        assert len(data["resource"]) == 2

    def test_decimal_precision_preserved(self) -> None:
        data = build_synthetic_activity_dataset()
        rates = [r["rate"] for r in data["resource"]]
        assert Decimal("25.50") in rates
        assert Decimal("150.00") in rates

    def test_relationship_types_present(self) -> None:
        data = build_synthetic_activity_dataset()
        rel_types = {r["type"] for r in data["relationship"]}
        assert "FS" in rel_types
        assert "SS" in rel_types


class TestBoundaryDataset:
    def test_zero_duration(self) -> None:
        data = build_boundary_dataset()
        zero = [a for a in data["activity"] if a["id"] == "EDGE-001"][0]
        assert zero["duration_hours"] == 0

    def test_null_fields(self) -> None:
        data = build_boundary_dataset()
        null_rec = [a for a in data["activity"] if a["id"] == "EDGE-002"][0]
        assert null_rec["duration_hours"] is None
        assert null_rec["start_date"] is None
        assert null_rec["percent_complete"] is None

    def test_decimal_precision(self) -> None:
        data = build_boundary_dataset()
        precise = [a for a in data["activity"] if a["id"] == "EDGE-003"][0]
        assert precise["duration_hours"] == Decimal("0.001")
        assert precise["percent_complete"] == Decimal("33.333")

    def test_empty_string(self) -> None:
        data = build_boundary_dataset()
        empty = [a for a in data["activity"] if a["id"] == "EDGE-004"][0]
        assert empty["name_suffix"] == ""

    def test_boolean_false(self) -> None:
        data = build_boundary_dataset()
        false_rec = [a for a in data["activity"] if a["id"] == "EDGE-005"][0]
        assert false_rec["is_milestone"] is False


class TestNegativeDataset:
    def test_negative_duration(self) -> None:
        data = build_negative_dataset()
        neg = [a for a in data["activity"] if a["id"] == "NEG-001"][0]
        assert neg["duration_hours"] == -10

    def test_finish_before_start(self) -> None:
        data = build_negative_dataset()
        bad = [a for a in data["activity"] if a["id"] == "NEG-002"][0]
        assert bad["finish_date"] < bad["start_date"]

    def test_over_100_percent(self) -> None:
        data = build_negative_dataset()
        over = [a for a in data["activity"] if a["id"] == "NEG-003"][0]
        assert over["percent_complete"] == 150


class TestRegistry:
    def test_default_registry_has_datasets(self) -> None:
        registry = build_default_registry()
        assert len(registry.datasets) >= 6

    def test_synthetic_datasets_available(self) -> None:
        registry = build_default_registry()
        available = registry.available_datasets()
        names = {d.name for d in available}
        assert "synthetic_activities" in names
        assert "boundary_values" in names
        assert "negative_cases" in names

    def test_reference_projects_blocked(self) -> None:
        registry = build_default_registry()
        ref001 = registry.get("CUBI-REF-001")
        assert ref001 is not None
        assert ref001.status == DatasetStatus.BLOCKED_PENDING_REFERENCE_FILES
        assert "not found" in ref001.blocked_reason

    def test_real_account_blocked(self) -> None:
        registry = build_default_registry()
        real = registry.get("real_account_projects")
        assert real is not None
        assert real.status == DatasetStatus.BLOCKED_DATABASE_UNAVAILABLE
        assert "DATABASE_URL" in real.blocked_reason

    def test_blocked_datasets_list(self) -> None:
        registry = build_default_registry()
        blocked = registry.blocked_datasets()
        assert len(blocked) >= 4
        blocked_names = {d.name for d in blocked}
        assert "CUBI-REF-001" in blocked_names
        assert "CUBI-REF-002" in blocked_names
        assert "CUBI-REF-003" in blocked_names
        assert "real_account_projects" in blocked_names


class TestRegistrySummary:
    def test_summary_structure(self) -> None:
        registry = build_default_registry()
        summary = registry.summary()
        assert summary["total"] >= 6
        assert summary["available"] == 3
        assert summary["blocked"] >= 3
        assert "datasets" in summary

    def test_dataset_serialization(self) -> None:
        registry = build_default_registry()
        d = registry.get("synthetic_activities")
        assert d is not None
        as_dict = d.to_dict()
        assert as_dict["name"] == "synthetic_activities"
        assert as_dict["status"] == "available"
        assert as_dict["format"] == "python_dict"
        assert as_dict["record_counts"]["activity"] == 3

    def test_blocked_dataset_serialization(self) -> None:
        registry = build_default_registry()
        d = registry.get("CUBI-REF-001")
        assert d is not None
        as_dict = d.to_dict()
        assert as_dict["status"] == "blocked_pending_reference_files"
        assert as_dict["blocked_reason"] != ""


class TestRoundTripWithSynthetic:
    def test_synthetic_round_trip_exact(self) -> None:
        from construction_pm.importing.round_trip_verification import RoundTripVerifier
        data = build_synthetic_activity_dataset()
        verifier = RoundTripVerifier()
        report = verifier.verify_round_trip(data, data, project_id="SYNTHETIC-001")
        assert report.is_accepted
        assert report.unexplained_mismatches == 0
        assert report.exact_matches > 0

    def test_boundary_round_trip(self) -> None:
        from construction_pm.importing.round_trip_verification import RoundTripVerifier
        data = build_boundary_dataset()
        verifier = RoundTripVerifier()
        report = verifier.verify_round_trip(data, data, project_id="BOUNDARY-001")
        assert report.is_accepted
        assert report.unexplained_mismatches == 0
