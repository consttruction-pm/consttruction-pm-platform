"""Tests for Slice 6 — Calendar and Baseline Protection during import."""

from __future__ import annotations

import pytest

from construction_pm.importing.calendar_baseline_protection import (
    BaselineIdentity,
    CalendarBaselineProtectionReport,
    CalendarBaselineProtector,
    CalendarIdentity,
    ConflictKind,
    ConflictResolution,
)


def _cal(
    cal_id: str = "CAL-001",
    name: str = "Standard 5-day",
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4),
    holidays: int = 10,
    hours_per_day: str = "8",
    parent: str | None = None,
) -> CalendarIdentity:
    return CalendarIdentity(
        calendar_id=cal_id,
        name=name,
        working_weekdays=weekdays,
        holiday_count=holidays,
        hours_per_day=hours_per_day,
        parent_calendar_id=parent,
    )


def _bl(
    bl_id: str = "BL-001",
    name: str = "Project Baseline",
    bl_type: str = "PRIMARY",
    source_rev: int = 0,
) -> BaselineIdentity:
    return BaselineIdentity(
        baseline_id=bl_id,
        name=name,
        baseline_type=bl_type,
        source_revision=source_rev,
    )


class TestCalendarConflictDetection:
    def test_no_conflict_for_new_calendar(self) -> None:
        protector = CalendarBaselineProtector()
        conflict = protector.inspect_calendar(_cal())
        assert conflict is None

    def test_no_conflict_for_identical_calendar(self) -> None:
        existing = _cal()
        protector = CalendarBaselineProtector(existing_calendars={"CAL-001": existing})
        conflict = protector.inspect_calendar(_cal())
        assert conflict is None

    def test_overwrite_detected_when_working_days_differ(self) -> None:
        existing = _cal()
        protector = CalendarBaselineProtector(existing_calendars={"CAL-001": existing})
        incoming = _cal(weekdays=(0, 1, 2, 3, 4, 5))
        conflict = protector.inspect_calendar(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.CALENDAR_OVERWRITE
        assert conflict.resolution == ConflictResolution.REQUIRES_AUTHORIZATION

    def test_overwrite_detected_when_hours_differ(self) -> None:
        existing = _cal()
        protector = CalendarBaselineProtector(existing_calendars={"CAL-001": existing})
        incoming = _cal(hours_per_day="10")
        conflict = protector.inspect_calendar(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.CALENDAR_OVERWRITE

    def test_overwrite_detected_when_holidays_differ(self) -> None:
        existing = _cal()
        protector = CalendarBaselineProtector(existing_calendars={"CAL-001": existing})
        incoming = _cal(holidays=15)
        conflict = protector.inspect_calendar(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.CALENDAR_OVERWRITE

    def test_reassign_detected_when_name_changes(self) -> None:
        existing = _cal()
        protector = CalendarBaselineProtector(existing_calendars={"CAL-001": existing})
        incoming = _cal(name="Renamed Calendar")
        conflict = protector.inspect_calendar(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.CALENDAR_REASSIGN
        assert conflict.resolution == ConflictResolution.BLOCKED

    def test_reassign_detected_when_parent_changes(self) -> None:
        existing = _cal()
        protector = CalendarBaselineProtector(existing_calendars={"CAL-001": existing})
        incoming = _cal(parent="CAL-PARENT")
        conflict = protector.inspect_calendar(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.CALENDAR_REASSIGN
        assert conflict.resolution == ConflictResolution.BLOCKED

    def test_authorized_overwrite_allowed(self) -> None:
        existing = _cal()
        protector = CalendarBaselineProtector(existing_calendars={"CAL-001": existing})
        incoming = _cal(hours_per_day="10")
        conflict = protector.inspect_calendar(incoming, authorized_overwrites=["CAL-001"])
        assert conflict is not None
        assert conflict.resolution == ConflictResolution.ALLOWED


class TestBaselineConflictDetection:
    def test_no_conflict_for_new_baseline(self) -> None:
        protector = CalendarBaselineProtector()
        conflict = protector.inspect_baseline(_bl())
        assert conflict is None

    def test_no_conflict_for_identical_baseline(self) -> None:
        existing = _bl()
        protector = CalendarBaselineProtector(existing_baselines={"BL-001": existing})
        conflict = protector.inspect_baseline(_bl())
        assert conflict is None

    def test_overwrite_detected_when_source_revision_differs(self) -> None:
        existing = _bl()
        protector = CalendarBaselineProtector(existing_baselines={"BL-001": existing})
        incoming = _bl(source_rev=5)
        conflict = protector.inspect_baseline(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.BASELINE_OVERWRITE
        assert conflict.resolution == ConflictResolution.REQUIRES_AUTHORIZATION

    def test_identity_change_blocked_when_type_changes(self) -> None:
        existing = _bl()
        protector = CalendarBaselineProtector(existing_baselines={"BL-001": existing})
        incoming = _bl(bl_type="SECONDARY")
        conflict = protector.inspect_baseline(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.BASELINE_IDENTITY_CHANGE
        assert conflict.resolution == ConflictResolution.BLOCKED

    def test_reassign_blocked_when_name_changes(self) -> None:
        existing = _bl()
        protector = CalendarBaselineProtector(existing_baselines={"BL-001": existing})
        incoming = _bl(name="Renamed Baseline")
        conflict = protector.inspect_baseline(incoming)
        assert conflict is not None
        assert conflict.conflict_kind == ConflictKind.BASELINE_REASSIGN
        assert conflict.resolution == ConflictResolution.BLOCKED

    def test_authorized_overwrite_allowed(self) -> None:
        existing = _bl()
        protector = CalendarBaselineProtector(existing_baselines={"BL-001": existing})
        incoming = _bl(source_rev=5)
        conflict = protector.inspect_baseline(incoming, authorized_overwrites=["BL-001"])
        assert conflict is not None
        assert conflict.resolution == ConflictResolution.ALLOWED


class TestFullCheck:
    def test_full_check_no_conflicts(self) -> None:
        protector = CalendarBaselineProtector()
        report = protector.run_full_check([_cal()], [_bl()])
        assert report.calendars_inspected == 1
        assert report.baselines_inspected == 1
        assert len(report.conflicts) == 0
        assert not report.has_blocking_conflicts

    def test_full_check_with_conflicts(self) -> None:
        existing_cal = _cal()
        existing_bl = _bl()
        protector = CalendarBaselineProtector(
            existing_calendars={"CAL-001": existing_cal},
            existing_baselines={"BL-001": existing_bl},
        )
        report = protector.run_full_check(
            [_cal(hours_per_day="10")],
            [_bl(bl_type="SECONDARY")],
        )
        assert len(report.conflicts) == 2
        assert report.has_blocking_conflicts
        assert report.blocked_operations == 1
        assert report.authorized_operations == 0

    def test_full_check_with_authorizations(self) -> None:
        existing_cal = _cal()
        existing_bl = _bl()
        protector = CalendarBaselineProtector(
            existing_calendars={"CAL-001": existing_cal},
            existing_baselines={"BL-001": existing_bl},
        )
        report = protector.run_full_check(
            [_cal(hours_per_day="10")],
            [_bl(source_rev=5)],
            authorized_calendar_overwrites=["CAL-001"],
            authorized_baseline_overwrites=["BL-001"],
        )
        assert len(report.conflicts) == 2
        assert not report.has_blocking_conflicts
        assert report.authorized_operations == 2


class TestAuditTrail:
    def test_audit_entry_recorded(self) -> None:
        report = CalendarBaselineProtectionReport()
        protector = CalendarBaselineProtector()
        protector.record_audit(
            report,
            action="CALENDAR_OVERWRITE_AUTHORIZED",
            target_kind="calendar",
            target_id="CAL-001",
            authorized_by="global_admin",
            detail="Working hours changed from 8 to 10",
        )
        assert len(report.audit_log) == 1
        entry = report.audit_log[0]
        assert entry.action == "CALENDAR_OVERWRITE_AUTHORIZED"
        assert entry.target_id == "CAL-001"
        assert entry.authorized_by == "global_admin"
        assert "T" in entry.timestamp

    def test_audit_entry_serializable(self) -> None:
        report = CalendarBaselineProtectionReport()
        protector = CalendarBaselineProtector()
        protector.record_audit(
            report,
            action="BASELINE_OVERWRITE_AUTHORIZED",
            target_kind="baseline",
            target_id="BL-001",
            authorized_by="project_manager",
        )
        d = report.audit_log[0].to_dict()
        assert d["action"] == "BASELINE_OVERWRITE_AUTHORIZED"
        assert d["target_kind"] == "baseline"
        assert "timestamp" in d


class TestReportSummary:
    def test_summary_structure(self) -> None:
        protector = CalendarBaselineProtector(
            existing_calendars={"CAL-001": _cal()},
        )
        report = protector.run_full_check(
            [_cal(hours_per_day="10"), _cal(cal_id="CAL-002")],
            [],
        )
        summary = report.summary()
        assert summary["calendars_inspected"] == 2
        assert summary["total_conflicts"] == 1
        assert summary["has_blocking_conflicts"] is True
        assert len(summary["conflicts"]) == 1
        assert summary["conflicts"][0]["conflict_kind"] == "calendar_overwrite"


class TestIdentityFingerprints:
    def test_calendar_fingerprint_deterministic(self) -> None:
        cal = _cal()
        assert cal.fingerprint() == cal.fingerprint()

    def test_calendar_fingerprint_changes_with_data(self) -> None:
        cal1 = _cal()
        cal2 = _cal(hours_per_day="10")
        assert cal1.fingerprint() != cal2.fingerprint()

    def test_baseline_fingerprint_deterministic(self) -> None:
        bl = _bl()
        assert bl.fingerprint() == bl.fingerprint()

    def test_baseline_fingerprint_changes_with_data(self) -> None:
        bl1 = _bl()
        bl2 = _bl(source_rev=5)
        assert bl1.fingerprint() != bl2.fingerprint()
