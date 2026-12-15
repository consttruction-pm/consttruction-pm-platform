"""Tests for Slice 8 — Round-Trip Verification Framework."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from construction_pm.importing.round_trip_verification import (
    MatchClassification,
    RoundTripReport,
    RoundTripVerifier,
)


class TestExactMatch:
    def test_identical_data_is_exact_match(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": "Foundation", "duration": 120}]}
        target = {"activity": [{"id": "A100", "name": "Foundation", "duration": 120}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted
        assert report.unexplained_mismatches == 0
        assert report.exact_matches == 3
        assert report.total_fields_compared == 3

    def test_none_values_match(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": None}]}
        target = {"activity": [{"id": "A100", "name": None}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted
        assert report.exact_matches == 2

    def test_decimal_precision_preserved(self) -> None:
        verifier = RoundTripVerifier()
        source = {"resource": [{"id": "R1", "rate": Decimal("25.50")}]}
        target = {"resource": [{"id": "R1", "rate": Decimal("25.50")}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted
        assert report.exact_matches == 2

    def test_string_whitespace_tolerance(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": "Foundation "}]}
        target = {"activity": [{"id": "A100", "name": "Foundation"}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted


class TestDocumentedTransformations:
    def test_registered_transformation_is_documented(self) -> None:
        verifier = RoundTripVerifier()
        verifier.register_documented_transformation(
            "activity",
            "duration_days",
            source_type="integer_hours",
            target_type="decimal_days",
            description="Hours divided by 8 to produce days",
        )
        source = {"activity": [{"id": "A100", "duration_days": 120}]}
        target = {"activity": [{"id": "A100", "duration_days": 15.0}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted
        assert report.documented_transformations == 1
        assert report.unexplained_mismatches == 0

    def test_unregistered_mismatch_is_unexplained(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "duration": 120}]}
        target = {"activity": [{"id": "A100", "duration": 125}]}
        report = verifier.verify_round_trip(source, target)
        assert not report.is_accepted
        assert report.unexplained_mismatches == 1


class TestUnsupportedFields:
    def test_unsupported_field_is_warning(self) -> None:
        verifier = RoundTripVerifier()
        verifier.register_unsupported_field("activity", "udf_custom")
        source = {"activity": [{"id": "A100", "udf_custom": "value1"}]}
        target = {"activity": [{"id": "A100", "udf_custom": "value2"}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted
        assert report.unsupported_warnings == 1
        assert report.unexplained_mismatches == 0

    def test_unsupported_field_with_same_value_is_warning(self) -> None:
        verifier = RoundTripVerifier()
        verifier.register_unsupported_field("activity", "udf_custom")
        source = {"activity": [{"id": "A100", "udf_custom": "same"}]}
        target = {"activity": [{"id": "A100", "udf_custom": "same"}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted
        assert report.exact_matches == 1
        assert report.unsupported_warnings == 1


class TestUnexplainedMismatch:
    def test_value_change_is_unexplained(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": "Foundation"}]}
        target = {"activity": [{"id": "A100", "name": "Framing"}]}
        report = verifier.verify_round_trip(source, target)
        assert not report.is_accepted
        assert report.unexplained_mismatches == 1
        unexplained = [
            c for c in report.comparisons
            if c.classification == MatchClassification.UNEXPLAINED_MISMATCH
        ]
        assert len(unexplained) == 1
        assert unexplained[0].field_name == "name"

    def test_missing_field_in_target_is_unexplained(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": "Foundation", "cost": 1000}]}
        target = {"activity": [{"id": "A100", "name": "Foundation"}]}
        report = verifier.verify_round_trip(source, target)
        assert not report.is_accepted
        assert report.unexplained_mismatches == 1


class TestMultipleEntities:
    def test_multiple_entities_compared(self) -> None:
        verifier = RoundTripVerifier()
        source = {
            "activity": [{"id": "A100", "name": "Foundation"}],
            "resource": [{"id": "R1", "name": "Laborer"}],
        }
        target = {
            "activity": [{"id": "A100", "name": "Foundation"}],
            "resource": [{"id": "R1", "name": "Laborer"}],
        }
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted
        assert report.total_fields_compared == 4
        assert report.exact_matches == 4

    def test_missing_entity_in_target(self) -> None:
        verifier = RoundTripVerifier()
        source = {
            "activity": [{"id": "A100", "name": "Foundation"}],
            "resource": [{"id": "R1", "name": "Laborer"}],
        }
        target = {
            "activity": [{"id": "A100", "name": "Foundation"}],
        }
        report = verifier.verify_round_trip(source, target)
        assert not report.is_accepted


class TestChecksums:
    def test_checksums_computed(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": "Foundation"}]}
        target = {"activity": [{"id": "A100", "name": "Foundation"}]}
        report = verifier.verify_round_trip(source, target)
        assert len(report.source_checksum) == 64
        assert len(report.export_checksum) == 64
        assert report.source_checksum == report.export_checksum

    def test_different_data_different_checksum(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": "Foundation"}]}
        target = {"activity": [{"id": "A100", "name": "Framing"}]}
        report = verifier.verify_round_trip(source, target)
        assert report.source_checksum != report.export_checksum


class TestBlockedReport:
    def test_blocked_report_not_accepted(self) -> None:
        verifier = RoundTripVerifier()
        report = verifier.create_blocked_report(
            project_id="PROJ-001",
            reason="Database unavailable for round-trip test",
            source_format="xlsx",
        )
        assert report.is_blocked
        assert not report.is_accepted
        assert "Database unavailable" in report.blocked_reason
        assert report.project_id == "PROJ-001"


class TestReportSummary:
    def test_summary_structure(self) -> None:
        verifier = RoundTripVerifier()
        verifier.register_documented_transformation(
            "activity", "duration_days",
            source_type="hours", target_type="days",
            description="Hours / 8",
        )
        verifier.register_unsupported_field("activity", "udf_x")
        source = {
            "activity": [
                {"id": "A100", "name": "Foundation", "duration_days": 120, "udf_x": "a"},
            ]
        }
        target = {
            "activity": [
                {"id": "A100", "name": "Foundation", "duration_days": 15, "udf_x": "b"},
            ]
        }
        report = verifier.verify_round_trip(source, target, project_id="PROJ-001")
        summary = report.summary()
        assert summary["project_id"] == "PROJ-001"
        assert summary["is_accepted"] is True
        assert summary["exact_matches"] == 2
        assert summary["documented_transformations"] == 1
        assert summary["unsupported_warnings"] == 1
        assert summary["unexplained_mismatches"] == 0
        assert len(summary["documented_transforms"]) == 1

    def test_unexplained_details_in_summary(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "name": "Foundation"}]}
        target = {"activity": [{"id": "A100", "name": "Changed"}]}
        report = verifier.verify_round_trip(source, target)
        summary = report.summary()
        assert len(summary["unexplained_details"]) == 1
        assert summary["unexplained_details"][0]["field_name"] == "name"


class TestDateHandling:
    def test_date_objects_equivalent(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "start": date(2026, 1, 20)}]}
        target = {"activity": [{"id": "A100", "start": date(2026, 1, 20)}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted

    def test_datetime_to_string_equivalent(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "start": datetime(2026, 1, 20, 8, 0, 0)}]}
        target = {"activity": [{"id": "A100", "start": "2026-01-20T08:00:00"}]}
        report = verifier.verify_round_trip(source, target)
        assert report.is_accepted

    def test_date_mismatch_unexplained(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "start": date(2026, 1, 20)}]}
        target = {"activity": [{"id": "A100", "start": date(2026, 1, 21)}]}
        report = verifier.verify_round_trip(source, target)
        assert not report.is_accepted
        assert report.unexplained_mismatches == 1


class TestFieldComparisonSerialization:
    def test_comparison_to_dict(self) -> None:
        verifier = RoundTripVerifier()
        source = {"activity": [{"id": "A100", "rate": Decimal("25.50")}]}
        target = {"activity": [{"id": "A100", "rate": Decimal("25.50")}]}
        report = verifier.verify_round_trip(source, target)
        d = report.comparisons[0].to_dict()
        assert d["entity"] == "activity"
        assert d["record_key"] == "A100"
        assert d["classification"] == "exact_match"
