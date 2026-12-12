from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

from .activity_suspend_resume import suspend_resume_violation


class PercentCompleteType(str, Enum):
    DURATION = "DURATION"
    UNITS = "UNITS"
    PHYSICAL = "PHYSICAL"
    SCOPE = "SCOPE"


class ActivityStatus(str, Enum):
    """P6 Activity.Status semantic values."""

    NOT_STARTED = "Not Started"
    IN_PROGRESS = "In Progress"
    COMPLETED = "Completed"

    @classmethod
    def from_p6_value(cls, value: str) -> "ActivityStatus":
        try:
            return cls(value)
        except ValueError as exc:
            raise ValueError(f"unsupported P6 Activity.Status value: {value!r}") from exc


class ActivityType(str, Enum):
    """P6 Activity.Type semantic values."""

    TASK_DEPENDENT = "Task Dependent"
    RESOURCE_DEPENDENT = "Resource Dependent"
    LEVEL_OF_EFFORT = "Level of Effort"
    START_MILESTONE = "Start Milestone"
    FINISH_MILESTONE = "Finish Milestone"
    WBS_SUMMARY = "WBS Summary"

    @classmethod
    def from_p6_value(cls, value: str) -> "ActivityType":
        try:
            return cls(value)
        except ValueError as exc:
            raise ValueError(f"unsupported P6 Activity.Type value: {value!r}") from exc


class ActivityDurationType(str, Enum):
    """P6 Activity.DurationType semantic values.

    The stored value is the P6 label; the shared scheduling core owns any
    duration/units/rate recalculation, so this field is never a display-only
    label in the browser.
    """

    FIXED_UNITS_TIME = "Fixed Units/Time"
    FIXED_DURATION_UNITS_TIME = "Fixed Duration & Units/Time"
    FIXED_UNITS = "Fixed Units"
    FIXED_DURATION_UNITS = "Fixed Duration & Units"

    @classmethod
    def from_p6_value(cls, value: str) -> "ActivityDurationType":
        try:
            return cls(value)
        except ValueError as exc:
            raise ValueError(
                f"unsupported P6 Activity.DurationType value: {value!r}"
            ) from exc


class ActivityLevelingPriority(str, Enum):
    """P6's distinct activity resource-leveling priority field."""

    TOP = "Top"
    HIGH = "High"
    NORMAL = "Normal"
    LOW = "Low"
    LOWEST = "Lowest"

    @classmethod
    def from_p6_value(cls, value: str) -> "ActivityLevelingPriority":
        try:
            return cls(value)
        except ValueError as exc:
            raise ValueError(
                f"unsupported P6 Activity.LevelingPriority value: {value!r}"
            ) from exc


class ActivityStatusCode(str, Enum):
    """P6 Activity.StatusCode semantic values."""

    PLANNED = "Planned"
    ACTIVE = "Active"
    INACTIVE = "Inactive"
    WHAT_IF = "What-If"
    REQUESTED = "Requested"
    TEMPLATE = "Template"

    @classmethod
    def from_p6_value(cls, value: str) -> "ActivityStatusCode":
        try:
            return cls(value)
        except ValueError as exc:
            raise ValueError(
                f"unsupported P6 Activity.StatusCode value: {value!r}"
            ) from exc


@dataclass(frozen=True)
class Activity:
    """Portable scheduling activity used by the Shared Scheduling Core."""

    id: str
    duration: int
    actual_start: date | None = None
    actual_finish: date | None = None
    remaining_duration: int | None = None
    remaining_start: date | None = None
    # P6 records an interruption of progress as two whole days on the activity itself. Help's
    # dictionary (printed p.4 of 68) defines them and the Activity Details Status tab (printed p.16 of
    # 61) is where they are entered; the rules are written once in ``activity_suspend_resume``.
    suspend_date: date | None = None
    resume_date: date | None = None
    percent_complete: float | None = None
    percent_complete_type: PercentCompleteType = PercentCompleteType.DURATION
    expected_finish: date | None = None
    status: ActivityStatus = ActivityStatus.NOT_STARTED
    activity_type: ActivityType = ActivityType.TASK_DEPENDENT
    status_code: ActivityStatusCode = ActivityStatusCode.PLANNED
    name: str = ""
    # P6's activity short name. Multiple Float Paths can select its ending
    # activity by this label, so it must be a persisted scheduling input.
    short_name: str | None = None
    original_duration: int | None = None
    planned_finish: date | None = None
    leveling_priority: ActivityLevelingPriority = ActivityLevelingPriority.NORMAL
    # Hash of the exact driving assignments used to derive a Resource Dependent duration.
    resource_dependent_input_hash: str | None = None
    # Snapshot-bound WBS identity. ``wbs_ancestry`` is ordered from the project
    # root down to the direct parent and is what lets a WBS Summary aggregate
    # activities in subordinate WBS elements without reading live persistence.
    wbs_id: str | None = None
    wbs_ancestry: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("activity id must be a non-empty string")
        if isinstance(self.duration, bool) or not isinstance(self.duration, int):
            raise TypeError("duration must be an integer working-day value")
        if self.duration < 0:
            raise ValueError("duration must be non-negative")
        if self.original_duration is not None:
            if isinstance(self.original_duration, bool) or not isinstance(self.original_duration, int):
                raise TypeError("original_duration must be an integer working-day value or None")
            if self.original_duration < 0:
                raise ValueError("original_duration must be non-negative")
        if not isinstance(self.name, str):
            raise TypeError("name must be a string")
        if self.short_name is not None and (
            not isinstance(self.short_name, str) or not self.short_name.strip()
        ):
            raise ValueError("short_name must be a non-empty string or None")
        if self.resource_dependent_input_hash is not None:
            value = self.resource_dependent_input_hash
            if (
                not isinstance(value, str)
                or len(value) != 64
                or any(character not in "0123456789abcdef" for character in value)
            ):
                raise ValueError("resource_dependent_input_hash must be a lowercase SHA-256 hex digest or None")
        if self.actual_start is not None and (not isinstance(self.actual_start, date) or isinstance(self.actual_start, datetime)):
            raise TypeError("actual_start must be a date or None")
        if self.actual_finish is not None and (not isinstance(self.actual_finish, date) or isinstance(self.actual_finish, datetime)):
            raise TypeError("actual_finish must be a date or None")
        if self.actual_start is None and self.actual_finish is not None:
            raise ValueError("actual_finish requires actual_start")
        if self.actual_start is not None and self.actual_finish is not None and self.actual_finish < self.actual_start:
            raise ValueError("actual_finish must not precede actual_start")
        if self.suspend_date is not None and (
            not isinstance(self.suspend_date, date) or isinstance(self.suspend_date, datetime)
        ):
            raise TypeError("suspend_date must be a date or None")
        if self.resume_date is not None and (
            not isinstance(self.resume_date, date) or isinstance(self.resume_date, datetime)
        ):
            raise TypeError("resume_date must be a date or None")
        if self.suspend_date is not None or self.resume_date is not None:
            violation = suspend_resume_violation(
                actual_start=self.actual_start,
                actual_finish=self.actual_finish,
                suspend_date=self.suspend_date,
                resume_date=self.resume_date,
                activity_type=self.activity_type,
            )
            if violation is not None:
                raise ValueError(f"suspend/resume dates break P6 semantics: {violation}")
        if self.remaining_duration is not None:
            if isinstance(self.remaining_duration, bool) or not isinstance(self.remaining_duration, int):
                raise TypeError("remaining_duration must be an integer working-day value or None")
            if self.remaining_duration < 0:
                raise ValueError("remaining_duration must be non-negative")
            if self.actual_finish is not None and self.remaining_duration != 0:
                raise ValueError("completed activities must have zero remaining_duration")
        if self.remaining_start is not None and (not isinstance(self.remaining_start, date) or isinstance(self.remaining_start, datetime)):
            raise TypeError("remaining_start must be a date or None")
        if self.actual_finish is not None and self.remaining_start is not None:
            raise ValueError("completed activities cannot have a remaining_start")
        if self.percent_complete is not None:
            if isinstance(self.percent_complete, bool) or not isinstance(self.percent_complete, (int, float)):
                raise TypeError("percent_complete must be numeric or None")
            if not 0 <= self.percent_complete <= 100:
                raise ValueError("percent_complete must be between 0 and 100")
        if not isinstance(self.percent_complete_type, PercentCompleteType):
            raise TypeError("percent_complete_type must be a PercentCompleteType")
        if not isinstance(self.status, ActivityStatus):
            raise TypeError("status must be an ActivityStatus")
        if not isinstance(self.activity_type, ActivityType):
            raise TypeError("activity_type must be an ActivityType")
        if self.activity_type in (
            ActivityType.START_MILESTONE,
            ActivityType.FINISH_MILESTONE,
        ):
            # A milestone is a zero-duration event. Treating a stored
            # nonzero duration as task work would silently move the
            # milestone and its successors.
            if self.duration != 0:
                raise ValueError("milestones must have zero duration")
            if self.original_duration not in (None, 0):
                raise ValueError("milestones must have zero original_duration")
            if self.remaining_duration not in (None, 0):
                raise ValueError("milestones must have zero remaining_duration")
            if (
                self.actual_start is not None
                and self.actual_finish is not None
                and self.actual_start != self.actual_finish
            ):
                # A milestone is a single event: its actual start and actual
                # finish are the same date, never a spanned work window.
                raise ValueError(
                    "milestone actual_finish must equal actual_start"
                )
        if not isinstance(self.status_code, ActivityStatusCode):
            raise TypeError("status_code must be an ActivityStatusCode")
        if self.expected_finish is not None and (not isinstance(self.expected_finish, date) or isinstance(self.expected_finish, datetime)):
            raise TypeError("expected_finish must be a date or None")
        if self.planned_finish is not None and (
            not isinstance(self.planned_finish, date)
            or isinstance(self.planned_finish, datetime)
        ):
            raise TypeError("planned_finish must be a date or None")
        if not isinstance(self.leveling_priority, ActivityLevelingPriority):
            raise TypeError("leveling_priority must be ActivityLevelingPriority")
        if self.actual_start is not None and self.expected_finish is not None and self.expected_finish < self.actual_start:
            raise ValueError("expected_finish must not precede actual_start")
        if self.actual_finish is not None and self.percent_complete not in (None, 100):
            raise ValueError("completed activities must have 100 percent_complete")
        if self.wbs_id is not None and (
            not isinstance(self.wbs_id, str) or not self.wbs_id.strip()
        ):
            raise ValueError("wbs_id must be a non-empty string or None")
        if not isinstance(self.wbs_ancestry, tuple):
            raise TypeError("wbs_ancestry must be a tuple")
        if self.wbs_ancestry and self.wbs_id is None:
            raise ValueError("wbs_ancestry requires wbs_id")
        if any(
            not isinstance(value, str) or not value.strip()
            for value in self.wbs_ancestry
        ):
            raise ValueError("wbs_ancestry must contain non-empty strings")
        if len(set(self.wbs_ancestry)) != len(self.wbs_ancestry):
            raise ValueError("wbs_ancestry must not repeat a WBS id")
        if self.wbs_id is not None and self.wbs_id in self.wbs_ancestry:
            raise ValueError("wbs_ancestry must not contain the activity's own WBS id")
