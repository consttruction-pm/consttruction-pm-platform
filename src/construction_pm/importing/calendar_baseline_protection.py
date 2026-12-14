"""Slice 6 — Calendar and Baseline Protection during import.

Imported workbooks may reference calendars and baselines by name or identifier.
This module detects conflicts before persistence and refuses to silently
overwrite, reassign, or delete existing calendars or baselines. Every destructive
operation requires explicit authorization and is audit-logged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Mapping, Sequence


class ConflictKind(Enum):
    CALENDAR_OVERWRITE = "calendar_overwrite"
    CALENDAR_REASSIGN = "calendar_reassign"
    CALENDAR_DELETE = "calendar_delete"
    BASELINE_OVERWRITE = "baseline_overwrite"
    BASELINE_REASSIGN = "baseline_reassign"
    BASELINE_DELETE = "baseline_delete"
    BASELINE_IDENTITY_CHANGE = "baseline_identity_change"


class ConflictResolution(Enum):
    BLOCKED = "blocked"
    REQUIRES_AUTHORIZATION = "requires_authorization"
    ALLOWED = "allowed"


@dataclass(frozen=True)
class CalendarIdentity:
    calendar_id: str
    name: str
    working_weekdays: tuple[int, ...]
    holiday_count: int
    hours_per_day: str
    parent_calendar_id: str | None = None
    scope_tenant: str = ""
    scope_project: str = ""

    def fingerprint(self) -> str:
        return (
            f"{self.calendar_id}|{self.name}|"
            f"{','.join(str(d) for d in self.working_weekdays)}|"
            f"{self.holiday_count}|{self.hours_per_day}|"
            f"{self.parent_calendar_id or '-'}"
        )


@dataclass(frozen=True)
class BaselineIdentity:
    baseline_id: str
    name: str
    baseline_type: str
    source_revision: int
    scope_tenant: str = ""
    scope_project: str = ""

    def fingerprint(self) -> str:
        return (
            f"{self.baseline_id}|{self.name}|{self.baseline_type}|"
            f"{self.source_revision}"
        )


@dataclass(frozen=True)
class ImportConflict:
    conflict_kind: ConflictKind
    existing_id: str
    existing_fingerprint: str
    incoming_fingerprint: str
    resolution: ConflictResolution
    detail: str
    coordinate: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict_kind": self.conflict_kind.value,
            "existing_id": self.existing_id,
            "existing_fingerprint": self.existing_fingerprint,
            "incoming_fingerprint": self.incoming_fingerprint,
            "resolution": self.resolution.value,
            "detail": self.detail,
            "coordinate": self.coordinate,
        }


@dataclass(frozen=True)
class AuditEntry:
    timestamp: str
    action: str
    target_kind: str
    target_id: str
    authorized_by: str
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "action": self.action,
            "target_kind": self.target_kind,
            "target_id": self.target_id,
            "authorized_by": self.authorized_by,
            "detail": self.detail,
        }


@dataclass
class CalendarBaselineProtectionReport:
    conflicts: list[ImportConflict] = field(default_factory=list)
    audit_log: list[AuditEntry] = field(default_factory=list)
    calendars_inspected: int = 0
    baselines_inspected: int = 0
    blocked_operations: int = 0
    authorized_operations: int = 0

    @property
    def has_blocking_conflicts(self) -> bool:
        return any(
            c.resolution in (ConflictResolution.BLOCKED, ConflictResolution.REQUIRES_AUTHORIZATION)
            for c in self.conflicts
        )

    def summary(self) -> dict[str, Any]:
        return {
            "calendars_inspected": self.calendars_inspected,
            "baselines_inspected": self.baselines_inspected,
            "total_conflicts": len(self.conflicts),
            "blocked_operations": self.blocked_operations,
            "authorized_operations": self.authorized_operations,
            "has_blocking_conflicts": self.has_blocking_conflicts,
            "conflicts": [c.to_dict() for c in self.conflicts],
            "audit_log": [e.to_dict() for e in self.audit_log],
        }


class CalendarBaselineProtector:
    """Detect and gate calendar/baseline conflicts during import.

    The protector never mutates state itself. It inspects incoming data against
    existing records and produces a report of conflicts. The caller decides
    whether to authorize operations and persists the audit trail.
    """

    def __init__(
        self,
        *,
        existing_calendars: Mapping[str, CalendarIdentity] | None = None,
        existing_baselines: Mapping[str, BaselineIdentity] | None = None,
    ) -> None:
        self._existing_calendars: dict[str, CalendarIdentity] = dict(existing_calendars or {})
        self._existing_baselines: dict[str, BaselineIdentity] = dict(existing_baselines or {})

    def inspect_calendar(
        self,
        incoming: CalendarIdentity,
        *,
        authorized_overwrites: Sequence[str] = (),
        coordinate: str | None = None,
    ) -> ImportConflict | None:
        existing = self._existing_calendars.get(incoming.calendar_id)
        if existing is None:
            return None

        if existing.fingerprint() == incoming.fingerprint():
            return None

        conflict_kind = self._classify_calendar_conflict(existing, incoming)
        authorized = set(authorized_overwrites)
        if incoming.calendar_id in authorized:
            resolution = ConflictResolution.ALLOWED
        elif conflict_kind in (ConflictKind.CALENDAR_DELETE, ConflictKind.CALENDAR_REASSIGN):
            resolution = ConflictResolution.BLOCKED
        else:
            resolution = ConflictResolution.REQUIRES_AUTHORIZATION

        return ImportConflict(
            conflict_kind=conflict_kind,
            existing_id=existing.calendar_id,
            existing_fingerprint=existing.fingerprint(),
            incoming_fingerprint=incoming.fingerprint(),
            resolution=resolution,
            detail=f"Calendar '{existing.name}' ({existing.calendar_id}) would be modified by import",
            coordinate=coordinate,
        )

    def inspect_baseline(
        self,
        incoming: BaselineIdentity,
        *,
        authorized_overwrites: Sequence[str] = (),
        coordinate: str | None = None,
    ) -> ImportConflict | None:
        existing = self._existing_baselines.get(incoming.baseline_id)
        if existing is None:
            return None

        if existing.fingerprint() == incoming.fingerprint():
            return None

        conflict_kind = self._classify_baseline_conflict(existing, incoming)
        authorized = set(authorized_overwrites)
        if incoming.baseline_id in authorized:
            resolution = ConflictResolution.ALLOWED
        elif conflict_kind in (
            ConflictKind.BASELINE_DELETE,
            ConflictKind.BASELINE_REASSIGN,
            ConflictKind.BASELINE_IDENTITY_CHANGE,
        ):
            resolution = ConflictResolution.BLOCKED
        else:
            resolution = ConflictResolution.REQUIRES_AUTHORIZATION

        return ImportConflict(
            conflict_kind=conflict_kind,
            existing_id=existing.baseline_id,
            existing_fingerprint=existing.fingerprint(),
            incoming_fingerprint=incoming.fingerprint(),
            resolution=resolution,
            detail=f"Baseline '{existing.name}' ({existing.baseline_id}) would be modified by import",
            coordinate=coordinate,
        )

    def run_full_check(
        self,
        incoming_calendars: Sequence[CalendarIdentity],
        incoming_baselines: Sequence[BaselineIdentity],
        *,
        authorized_calendar_overwrites: Sequence[str] = (),
        authorized_baseline_overwrites: Sequence[str] = (),
    ) -> CalendarBaselineProtectionReport:
        report = CalendarBaselineProtectionReport()
        report.calendars_inspected = len(incoming_calendars)
        report.baselines_inspected = len(incoming_baselines)

        for cal in incoming_calendars:
            conflict = self.inspect_calendar(
                cal,
                authorized_overwrites=authorized_calendar_overwrites,
            )
            if conflict is not None:
                report.conflicts.append(conflict)
                if conflict.resolution == ConflictResolution.BLOCKED:
                    report.blocked_operations += 1
                elif conflict.resolution == ConflictResolution.ALLOWED:
                    report.authorized_operations += 1

        for bl in incoming_baselines:
            conflict = self.inspect_baseline(
                bl,
                authorized_overwrites=authorized_baseline_overwrites,
            )
            if conflict is not None:
                report.conflicts.append(conflict)
                if conflict.resolution == ConflictResolution.BLOCKED:
                    report.blocked_operations += 1
                elif conflict.resolution == ConflictResolution.ALLOWED:
                    report.authorized_operations += 1

        return report

    def record_audit(
        self,
        report: CalendarBaselineProtectionReport,
        *,
        action: str,
        target_kind: str,
        target_id: str,
        authorized_by: str,
        detail: str = "",
    ) -> None:
        entry = AuditEntry(
            timestamp=datetime.now().astimezone().isoformat(),
            action=action,
            target_kind=target_kind,
            target_id=target_id,
            authorized_by=authorized_by,
            detail=detail,
        )
        report.audit_log.append(entry)

    @staticmethod
    def _classify_calendar_conflict(
        existing: CalendarIdentity, incoming: CalendarIdentity
    ) -> ConflictKind:
        if existing.name != incoming.name:
            return ConflictKind.CALENDAR_REASSIGN
        if existing.working_weekdays != incoming.working_weekdays:
            return ConflictKind.CALENDAR_OVERWRITE
        if existing.hours_per_day != incoming.hours_per_day:
            return ConflictKind.CALENDAR_OVERWRITE
        if existing.holiday_count != incoming.holiday_count:
            return ConflictKind.CALENDAR_OVERWRITE
        if existing.parent_calendar_id != incoming.parent_calendar_id:
            return ConflictKind.CALENDAR_REASSIGN
        return ConflictKind.CALENDAR_OVERWRITE

    @staticmethod
    def _classify_baseline_conflict(
        existing: BaselineIdentity, incoming: BaselineIdentity
    ) -> ConflictKind:
        if existing.baseline_type != incoming.baseline_type:
            return ConflictKind.BASELINE_IDENTITY_CHANGE
        if existing.source_revision != incoming.source_revision:
            return ConflictKind.BASELINE_OVERWRITE
        if existing.name != incoming.name:
            return ConflictKind.BASELINE_REASSIGN
        return ConflictKind.BASELINE_OVERWRITE
