from __future__ import annotations

"""Materialize immutable schedule snapshots into Shared Scheduling Core models."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from .schedule_input_snapshot_repository import ScheduleInputSnapshot
from .scheduling.activity import (
    Activity,
    ActivityLevelingPriority,
    ActivityStatus,
    ActivityType,
    ActivityStatusCode,
    PercentCompleteType,
)
from .scheduling.activity_suspend_resume import suspend_resume_violation
from .scheduling.authoritative_schedule import (
    ActivityCalendarAssignment,
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
    RelationshipLagCalendarAssignment,
)
from .scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
    RelationshipLagCalendar,
    SchedulingCalendarContext,
)
from .scheduling.constraints import ActivityConstraint, ConstraintType
from .scheduling.calendar_system import CalendarSystem
from .scheduling.relationships import Relationship, RelationshipType
from .scheduling.resource_dependent import (
    ResourceDependentDemandPeriod,
    ResourceDependentDriverFact,
)
from .scheduling.schedule import (
    CriticalActivityPathType,
    ScheduleMode,
    ScheduleOptions,
    TotalFloatCalculationType,
)
from .scheduling.schedule_options import (
    OutOfSequenceScheduleType,
    PriorityListItem,
    PrioritySortOrder,
    StartToStartLagCalculationType,
)
from .scheduling.time_constraints import TimeActivityConstraint, TimeConstraintType
from .scheduling.time_duration import DurationUnit, LagQuantity, TimeQuantity
from .scheduling.time_forward_pass import TimeActivity, TimeRelationship


class SnapshotMaterializationError(ValueError):
    """Raised when an immutable snapshot cannot be safely materialized."""


@dataclass(frozen=True)
class MaterializedScheduleInput:
    """Calculation-ready schedule input plus the resolver registry it references."""

    schedule_input: AuthoritativeScheduleInput
    calendar_registry: CalendarResolverRegistry


def materialize_schedule_snapshot(
    snapshot: ScheduleInputSnapshot,
    calendar_registry: CalendarResolverRegistry,
) -> MaterializedScheduleInput:
    _validate_snapshot_integrity(snapshot)
    try:
        payload = json.loads(snapshot.canonical_payload)
    except json.JSONDecodeError as exc:
        raise SnapshotMaterializationError("INVALID_SNAPSHOT_JSON") from exc
    if not isinstance(payload, dict):
        raise SnapshotMaterializationError("INVALID_SNAPSHOT_PAYLOAD")

    if payload.get("snapshot_id") != snapshot.snapshot_id:
        raise SnapshotMaterializationError("SNAPSHOT_ID_MISMATCH")
    if payload.get("tenant_id") != snapshot.scope.tenant_id or payload.get("project_id") != snapshot.scope.project_id:
        raise SnapshotMaterializationError("SNAPSHOT_SCOPE_MISMATCH")
    project_revision = payload.get("project_revision")
    if isinstance(project_revision, bool) or not isinstance(project_revision, int):
        raise SnapshotMaterializationError("INVALID_PROJECT_REVISION")
    if project_revision != snapshot.scope.project_revision:
        raise SnapshotMaterializationError("SNAPSHOT_REVISION_MISMATCH")

    try:
        result = _materialize_payload(payload, snapshot, calendar_registry)
    except SnapshotMaterializationError:
        raise
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        raise SnapshotMaterializationError("SNAPSHOT_MATERIALIZATION_FAILED") from exc
    return MaterializedScheduleInput(result, calendar_registry)


def _validate_snapshot_integrity(snapshot: ScheduleInputSnapshot) -> None:
    snapshot.validate()
    actual = hashlib.sha256(snapshot.canonical_payload.encode("utf-8")).hexdigest()
    if actual != snapshot.snapshot_hash:
        raise SnapshotMaterializationError("SNAPSHOT_HASH_MISMATCH")


def _required(payload: dict[str, Any], key: str) -> Any:
    if key not in payload:
        raise SnapshotMaterializationError(f"MISSING_SNAPSHOT_FIELD:{key}")
    return payload[key]


def _required_string(payload: dict[str, Any], key: str, error_code: str | None = None) -> str:
    value = _required(payload, key)
    if not isinstance(value, str) or not value.strip():
        raise SnapshotMaterializationError(error_code or f"INVALID_SNAPSHOT_FIELD:{key}")
    return value

def _calendar(value: Any) -> CalendarReference:
    if not isinstance(value, dict):
        raise SnapshotMaterializationError("INVALID_CALENDAR_REFERENCE")
    raw_system = value.get("system", CalendarSystem.GREGORIAN.value)
    if not isinstance(raw_system, str):
        raise SnapshotMaterializationError("INVALID_CALENDAR_SYSTEM")
    try:
        system = CalendarSystem(raw_system)
    except ValueError as exc:
        raise SnapshotMaterializationError("INVALID_CALENDAR_SYSTEM") from exc
    raw_kind = value.get("kind", "working-day")
    if not isinstance(raw_kind, str):
        raise SnapshotMaterializationError("INVALID_CALENDAR_REFERENCE")
    return CalendarReference(
        _required_string(value, "calendar_id", "INVALID_CALENDAR_REFERENCE"),
        _required_string(value, "calendar_version", "INVALID_CALENDAR_REFERENCE"),
        raw_kind,
        system,
    )


def _decimal(value: Any) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise SnapshotMaterializationError("INVALID_DECIMAL") from exc
    if not result.is_finite():
        raise SnapshotMaterializationError("INVALID_DECIMAL")
    return result


def _date(value: Any) -> date:
    if not isinstance(value, str):
        raise SnapshotMaterializationError("INVALID_DATE")
    try:
        result = date.fromisoformat(value)
    except ValueError as exc:
        raise SnapshotMaterializationError("INVALID_DATE") from exc
    return result


def _datetime(value: Any) -> datetime:
    if not isinstance(value, str):
        raise SnapshotMaterializationError("INVALID_DATETIME")
    try:
        result = datetime.fromisoformat(value)
    except ValueError as exc:
        raise SnapshotMaterializationError("INVALID_DATETIME") from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise SnapshotMaterializationError("DATETIME_MUST_BE_TIMEZONE_AWARE")
    return result


def _duration_unit(value: Any) -> DurationUnit:
    if not isinstance(value, str):
        raise SnapshotMaterializationError("INVALID_DURATION_UNIT")
    try:
        return DurationUnit(value)
    except ValueError as exc:
        raise SnapshotMaterializationError("INVALID_DURATION_UNIT") from exc


def _finite_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotMaterializationError(f"INVALID_SCHEDULE_OPTION:{field_name}")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SnapshotMaterializationError(f"INVALID_SCHEDULE_OPTION:{field_name}") from exc
    if not result == result or result in (float("inf"), float("-inf")):
        raise SnapshotMaterializationError(f"INVALID_SCHEDULE_OPTION:{field_name}")
    return result


def _strict_integer(value: Any, error_code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SnapshotMaterializationError(error_code)
    return value


def _finite_percent_complete(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotMaterializationError("INVALID_ACTIVITY_PERCENT_COMPLETE")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SnapshotMaterializationError("INVALID_ACTIVITY_PERCENT_COMPLETE") from exc
    if not result == result or result in (float("inf"), float("-inf")):
        raise SnapshotMaterializationError("INVALID_ACTIVITY_PERCENT_COMPLETE")
    if not 0 <= result <= 100:
        raise SnapshotMaterializationError("INVALID_ACTIVITY_PERCENT_COMPLETE")
    return result


def _resource_list(raw: Any) -> tuple[str, ...] | None:
    """Decode canonical resource-ID arrays while accepting legacy comma strings.

    Legacy strings are converted only at this interchange boundary. New
    snapshots serialize the domain tuple as a JSON array and never split IDs
    that legitimately contain commas.
    """
    if raw is None:
        return None
    if isinstance(raw, str):
        if not raw.strip():
            raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:resource_list")
        items = [item.strip() for item in raw.split(",")]
        if any(not item for item in items):
            raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:resource_list")
        raw = items
    if not isinstance(raw, list) or not raw:
        raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:resource_list")
    if any(not isinstance(item, str) or not item.strip() or item != item.strip() for item in raw):
        raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:resource_list")
    items = tuple(raw)
    if len(set(items)) != len(items):
        raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:resource_list")
    return items


def parse_schedule_options_payload(value: Any) -> ScheduleOptions:
    """Parse explicit JSON ScheduleOptions using the canonical snapshot contract."""
    return _schedule_options(value)


def _schedule_options(value: Any) -> ScheduleOptions:
    if not isinstance(value, dict):
        raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTIONS")

    def _bool(name: str, default: bool = False) -> bool:
        raw = value.get(name, default)
        if not isinstance(raw, bool):
            raise SnapshotMaterializationError(f"INVALID_SCHEDULE_OPTION:{name}")
        return raw

    def _int(name: str, default: int) -> int:
        raw = value.get(name, default)
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise SnapshotMaterializationError(f"INVALID_SCHEDULE_OPTION:{name}")
        return raw

    def _priority_sort_order(item: dict[str, Any]) -> PrioritySortOrder:
        raw = item.get("sort_order", PrioritySortOrder.ASCENDING.value)
        if not isinstance(raw, str):
            raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:priority_list")
        try:
            return PrioritySortOrder(raw)
        except ValueError as exc:
            raise SnapshotMaterializationError(
                "INVALID_SCHEDULE_OPTION:priority_list"
            ) from exc

    try:
        priority_payload = value.get("priority_list")
        if priority_payload is None:
            priority_list = None
        else:
            if not isinstance(priority_payload, list) or not priority_payload:
                raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:priority_list")
            priority_list = tuple(
                PriorityListItem(
                    field_name=_required_string(
                        item, "field_name", "INVALID_SCHEDULE_OPTION:priority_list"
                    ),
                    sort_order=_priority_sort_order(item),
                )
                for item in priority_payload
                if isinstance(item, dict)
            )
            if len(priority_list) != len(priority_payload):
                raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:priority_list")

        raw_mode = value.get("mode", ScheduleMode.EARLIEST.value)
        if not isinstance(raw_mode, str):
            raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTION:mode")
        return ScheduleOptions(
            mode=ScheduleMode(raw_mode),
            compute_total_float_type=TotalFloatCalculationType(
                _required_string(
                    value,
                    "compute_total_float_type",
                    "INVALID_SCHEDULE_OPTION:compute_total_float_type",
                )
                if "compute_total_float_type" in value
                else TotalFloatCalculationType.START_FLOAT.value
            ),
            critical_activity_float_threshold=_finite_float(value.get("critical_activity_float_threshold", 0), "critical_activity_float_threshold"),
            critical_activity_path_type=CriticalActivityPathType(
                _required_string(
                    value,
                    "critical_activity_path_type",
                    "INVALID_SCHEDULE_OPTION:critical_activity_path_type",
                )
                if "critical_activity_path_type" in value
                else CriticalActivityPathType.CRITICAL_FLOAT.value
            ),
            make_open_ended_activities_critical=_bool("make_open_ended_activities_critical"),
            multiple_float_paths_enabled=_bool("multiple_float_paths_enabled"),
            maximum_multiple_float_paths=_int("maximum_multiple_float_paths", 0),
            multiple_float_paths_ending_activity_object_id=value.get(
                "multiple_float_paths_ending_activity_object_id"
            ),
            multiple_float_paths_ending_activity_short_name=value.get(
                "multiple_float_paths_ending_activity_short_name"
            ),
            multiple_float_paths_use_total_float=_bool("multiple_float_paths_use_total_float", True),
            min_float_to_preserve=_int("min_float_to_preserve", 0),
            out_of_sequence_schedule_type=OutOfSequenceScheduleType(
                _required_string(
                    value,
                    "out_of_sequence_schedule_type",
                    "INVALID_SCHEDULE_OPTION:out_of_sequence_schedule_type",
                )
                if "out_of_sequence_schedule_type" in value
                else OutOfSequenceScheduleType.RETAINED_LOGIC.value
            ),
            start_to_start_lag_calculation_type=StartToStartLagCalculationType(
                _required_string(
                    value,
                    "start_to_start_lag_calculation_type",
                    "INVALID_SCHEDULE_OPTION:start_to_start_lag_calculation_type",
                )
                if "start_to_start_lag_calculation_type" in value
                else StartToStartLagCalculationType.EARLY_START.value
            ),
            relationship_lag_calendar=RelationshipLagCalendar(
                _required_string(
                    value,
                    "relationship_lag_calendar",
                    "INVALID_SCHEDULE_OPTION:relationship_lag_calendar",
                )
                if "relationship_lag_calendar" in value
                else RelationshipLagCalendar.SUCCESSOR.value  # Help v26: unselected field
            ),
            use_expected_finish_dates=_bool("use_expected_finish_dates"),
            recalculate_resource_costs=_bool("recalculate_resource_costs"),
            calculate_float_based_on_finish_date=_bool("calculate_float_based_on_finish_date"),
            ignore_other_project_relationships=_bool("ignore_other_project_relationships"),
            include_external_res_ass=_bool("include_external_res_ass"),
            level_all_resources=_bool("level_all_resources"),
            level_within_float=_bool("level_within_float"),
            over_allocation_percentage=_finite_float(value.get("over_allocation_percentage", 0.0), "over_allocation_percentage"),
            resource_list=_resource_list(value.get("resource_list")),
            priority_list=priority_list,
            external_project_priority_limit=_int("external_project_priority_limit", 0),
            preserve_scheduled_early_and_late_dates=_bool("preserve_scheduled_early_and_late_dates"),
            data_date=_date(value["data_date"]) if value.get("data_date") is not None else None,
        )
    except SnapshotMaterializationError:
        raise
    except (TypeError, ValueError) as exc:
        raise SnapshotMaterializationError("INVALID_SCHEDULE_OPTIONS") from exc

def _materialize_payload(
    payload: dict[str, Any],
    snapshot: ScheduleInputSnapshot,
    registry: CalendarResolverRegistry,
) -> AuthoritativeScheduleInput:
    mode = AuthoritativeScheduleMode(
        _required_string(payload, "mode", "INVALID_SNAPSHOT_FIELD:mode")
    )
    project_calendar = _calendar(_required(payload, "project_calendar"))
    assignments_payload = _required(payload, "activity_calendar_assignments")
    assignment_refs: dict[str, CalendarReference] = {}
    for item in assignments_payload:
        if not isinstance(item, dict):
            raise SnapshotMaterializationError("INVALID_ACTIVITY_CALENDAR_ASSIGNMENT")
        activity_id = _required_string(item, "activity_id", "INVALID_ACTIVITY_CALENDAR_ASSIGNMENT")
        if activity_id in assignment_refs:
            raise SnapshotMaterializationError("DUPLICATE_ACTIVITY_CALENDAR_ASSIGNMENT")
        assignment_refs[activity_id] = _calendar(_required(item, "calendar"))

    activities: list[Activity | TimeActivity] = []
    for item in _required(payload, "activities"):
        if not isinstance(item, dict):
            raise SnapshotMaterializationError("INVALID_ACTIVITY")
        activity_id = _required_string(item, "id", "INVALID_ACTIVITY")
        duration_payload = item.get("duration", 0)
        if mode is AuthoritativeScheduleMode.DATE_BASED:
            if isinstance(duration_payload, bool) or not isinstance(duration_payload, int):
                raise SnapshotMaterializationError("INVALID_ACTIVITY_DURATION")
            unit = _duration_unit(item.get("duration_unit", "working-day"))
            if unit is not DurationUnit.WORKING_DAY:
                raise SnapshotMaterializationError("DATE_BASED_DURATION_MUST_BE_WORKING_DAYS")
            duration_value = Decimal(duration_payload)
        elif isinstance(duration_payload, dict):
            duration_value = _decimal(_required(duration_payload, "value"))
            unit = _duration_unit(_required(duration_payload, "unit"))
        else:
            unit = _duration_unit(item.get("duration_unit", "working-day"))
            duration_value = _decimal(duration_payload)
        actual = item.get("actual_start")
        if mode is AuthoritativeScheduleMode.DATE_BASED:
            if unit is not DurationUnit.WORKING_DAY:
                raise SnapshotMaterializationError("DATE_BASED_DURATION_MUST_BE_WORKING_DAYS")
            try:
                status = ActivityStatus(
                    item.get("status", ActivityStatus.NOT_STARTED.value)
                    if isinstance(item.get("status", ActivityStatus.NOT_STARTED.value), str)
                    else (_ for _ in ()).throw(SnapshotMaterializationError("INVALID_ACTIVITY_ENUM"))
                )
                activity_type = ActivityType(
                    item.get("activity_type", ActivityType.TASK_DEPENDENT.value)
                    if isinstance(item.get("activity_type", ActivityType.TASK_DEPENDENT.value), str)
                    else (_ for _ in ()).throw(SnapshotMaterializationError("INVALID_ACTIVITY_ENUM"))
                )
                status_code = ActivityStatusCode(
                    item.get("status_code", ActivityStatusCode.PLANNED.value)
                    if isinstance(item.get("status_code", ActivityStatusCode.PLANNED.value), str)
                    else (_ for _ in ()).throw(SnapshotMaterializationError("INVALID_ACTIVITY_ENUM"))
                )
                percent_complete_type = PercentCompleteType(
                    item.get("percent_complete_type", PercentCompleteType.DURATION.value)
                    if isinstance(item.get("percent_complete_type", PercentCompleteType.DURATION.value), str)
                    else (_ for _ in ()).throw(SnapshotMaterializationError("INVALID_ACTIVITY_ENUM"))
                )
            except ValueError as exc:
                raise SnapshotMaterializationError("INVALID_ACTIVITY_ENUM") from exc

            raw_name = item.get("name", "")
            if not isinstance(raw_name, str):
                raise SnapshotMaterializationError("INVALID_ACTIVITY_NAME")
            raw_short_name = item.get("short_name")
            if raw_short_name is not None and (
                not isinstance(raw_short_name, str) or not raw_short_name.strip()
            ):
                raise SnapshotMaterializationError("INVALID_ACTIVITY_SHORT_NAME")
            raw_original_duration = item.get("original_duration")
            original_duration = (
                _strict_integer(raw_original_duration, "INVALID_ACTIVITY_ORIGINAL_DURATION")
                if raw_original_duration is not None
                else None
            )
            if original_duration is not None and original_duration < 0:
                raise SnapshotMaterializationError("INVALID_ACTIVITY_ORIGINAL_DURATION")
            raw_planned_finish = item.get("planned_finish")
            planned_finish = _date(raw_planned_finish) if raw_planned_finish is not None else None
            raw_leveling_priority = item.get(
                "leveling_priority", ActivityLevelingPriority.NORMAL.value
            )
            if not isinstance(raw_leveling_priority, str):
                raise SnapshotMaterializationError("INVALID_ACTIVITY_LEVELING_PRIORITY")
            try:
                leveling_priority = ActivityLevelingPriority(raw_leveling_priority)
            except ValueError as exc:
                raise SnapshotMaterializationError(
                    "INVALID_ACTIVITY_LEVELING_PRIORITY"
                ) from exc
            raw_resource_dependent_hash = item.get("resource_dependent_input_hash")
            if raw_resource_dependent_hash is not None and (
                not isinstance(raw_resource_dependent_hash, str)
                or len(raw_resource_dependent_hash) != 64
                or any(character not in "0123456789abcdef" for character in raw_resource_dependent_hash)
            ):
                raise SnapshotMaterializationError("INVALID_RESOURCE_DEPENDENT_INPUT_HASH")
            raw_wbs_id = item.get("wbs_id")
            if raw_wbs_id is not None and (
                not isinstance(raw_wbs_id, str) or not raw_wbs_id.strip()
            ):
                raise SnapshotMaterializationError("INVALID_ACTIVITY_WBS_ID")
            raw_wbs_ancestry = item.get("wbs_ancestry", ())
            if not isinstance(raw_wbs_ancestry, (list, tuple)):
                raise SnapshotMaterializationError("INVALID_ACTIVITY_WBS_ANCESTRY")
            wbs_ancestry_values: list[str] = []
            for value in raw_wbs_ancestry:
                if (
                    not isinstance(value, str)
                    or not value.strip()
                    or value in wbs_ancestry_values
                ):
                    raise SnapshotMaterializationError("INVALID_ACTIVITY_WBS_ANCESTRY")
                wbs_ancestry_values.append(value)
            if raw_wbs_id is not None and raw_wbs_id in wbs_ancestry_values:
                raise SnapshotMaterializationError("INVALID_ACTIVITY_WBS_ANCESTRY")

            # The interruption days belong to the schedule input, not only to the record. Help's
            # Manually Planning Future Period Assignments FAQ (printed p.45 of 68) states that "any
            # work that is planned to occur during the suspend time is pushed out to the resume
            # date", and the forward pass can only do that when the two days survive publication:
            # a snapshot that dropped them would place the remaining work straight through the
            # window. A snapshot published before these days existed has neither key and keeps its
            # unsplit placement byte for byte.
            actual_start_value = _date(actual) if actual is not None else None
            actual_finish_value = (
                _date(item["actual_finish"]) if item.get("actual_finish") is not None else None
            )
            raw_suspend = item.get("suspend_date")
            suspend_value = _date(raw_suspend) if raw_suspend is not None else None
            raw_resume = item.get("resume_date")
            resume_value = _date(raw_resume) if raw_resume is not None else None
            if suspend_value is not None or resume_value is not None:
                # ``Activity.__post_init__`` applies the same canonical rules; checking them here is
                # what lets a corrupt snapshot answer with its own code instead of a bare ValueError.
                violation = suspend_resume_violation(
                    actual_start=actual_start_value,
                    actual_finish=actual_finish_value,
                    suspend_date=suspend_value,
                    resume_date=resume_value,
                    activity_type=activity_type,
                )
                if violation is not None:
                    raise SnapshotMaterializationError(
                        f"INVALID_ACTIVITY_SUSPEND_RESUME:{violation}"
                    )

            activities.append(
                Activity(
                    id=activity_id,
                    duration=int(duration_value),
                    actual_start=actual_start_value,
                    actual_finish=actual_finish_value,
                    suspend_date=suspend_value,
                    resume_date=resume_value,
                    remaining_duration=_strict_integer(item["remaining_duration"], "INVALID_ACTIVITY_REMAINING_DURATION") if item.get("remaining_duration") is not None else None,
                    remaining_start=_date(item["remaining_start"]) if item.get("remaining_start") is not None else None,
                    percent_complete=_finite_percent_complete(item["percent_complete"]) if item.get("percent_complete") is not None else None,
                    percent_complete_type=percent_complete_type,
                    expected_finish=_date(item["expected_finish"]) if item.get("expected_finish") is not None else None,
                    status=status,
                    activity_type=activity_type,
                    status_code=status_code,
                    name=raw_name,
                    short_name=raw_short_name,
                    original_duration=original_duration,
                    planned_finish=planned_finish,
                    leveling_priority=leveling_priority,
                    resource_dependent_input_hash=raw_resource_dependent_hash,
                    wbs_id=raw_wbs_id,
                    wbs_ancestry=tuple(wbs_ancestry_values),
                )
            )
        else:
            if unit is not DurationUnit.WORKING_HOUR:
                raise SnapshotMaterializationError("TIME_AWARE_DURATION_MUST_BE_WORKING_HOURS")
            stored_context = item.get("calendar_context")
            if stored_context is not None and not isinstance(stored_context, dict):
                raise SnapshotMaterializationError("INVALID_ACTIVITY_CALENDAR_CONTEXT")
            activity_ref = assignment_refs.get(activity_id, project_calendar)
            if isinstance(stored_context, dict) and stored_context.get("activity") is not None:
                stored_activity_ref = _calendar(stored_context["activity"])
                if activity_id in assignment_refs and stored_activity_ref != activity_ref:
                    raise SnapshotMaterializationError(
                        "CONFLICTING_ACTIVITY_CALENDAR_ASSIGNMENT"
                    )
                activity_ref = stored_activity_ref
            context = SchedulingCalendarContext(
                project=project_calendar,
                activity=activity_ref,
                relationship_lag=(
                    _calendar(stored_context["relationship_lag"])
                    if isinstance(stored_context, dict) and stored_context.get("relationship_lag") is not None
                    else None
                ),
            )
            activities.append(
                TimeActivity(
                    activity_id,
                    TimeQuantity(duration_value, unit),
                    context,
                    _datetime(actual) if actual is not None else None,
                )
            )

    relationships: list[Relationship | TimeRelationship] = []
    for item in _required(payload, "relationships"):
        if not isinstance(item, dict):
            raise SnapshotMaterializationError("INVALID_RELATIONSHIP")
        try:
            raw_type = item.get("type", RelationshipType.FS.value)
            if not isinstance(raw_type, str):
                raise SnapshotMaterializationError("INVALID_RELATIONSHIP")
            rel_type = RelationshipType(raw_type)
        except ValueError as exc:
            raise SnapshotMaterializationError("INVALID_RELATIONSHIP") from exc
        lag_payload = item.get("lag", 0)
        if mode is AuthoritativeScheduleMode.DATE_BASED:
            if isinstance(lag_payload, bool) or not isinstance(lag_payload, int):
                raise SnapshotMaterializationError("INVALID_RELATIONSHIP_LAG")
            unit = _duration_unit(item.get("lag_unit", "working-day"))
            if unit is not DurationUnit.WORKING_DAY:
                raise SnapshotMaterializationError("DATE_BASED_LAG_MUST_BE_WORKING_DAYS")
            lag_value = Decimal(lag_payload)
        elif isinstance(lag_payload, dict):
            lag_value = _decimal(_required(lag_payload, "value"))
            unit = _duration_unit(_required(lag_payload, "unit"))
        else:
            unit = _duration_unit(item.get("lag_unit", "working-day"))
            lag_value = _decimal(lag_payload)
        predecessor_id = _required_string(item, "predecessor_id", "INVALID_RELATIONSHIP")
        successor_id = _required_string(item, "successor_id", "INVALID_RELATIONSHIP")
        if mode is AuthoritativeScheduleMode.DATE_BASED:
            if unit is not DurationUnit.WORKING_DAY:
                raise SnapshotMaterializationError("DATE_BASED_LAG_MUST_BE_WORKING_DAYS")
            if lag_value != lag_value.to_integral_value():
                raise SnapshotMaterializationError("INVALID_RELATIONSHIP_LAG")
            relationships.append(
                Relationship(predecessor_id, successor_id, rel_type, int(lag_value))
            )
        else:
            relationships.append(
                TimeRelationship(
                    predecessor_id,
                    successor_id,
                    rel_type,
                    LagQuantity(lag_value, unit),
                )
            )

    if mode is AuthoritativeScheduleMode.DATE_BASED:
        constraint_items = _required(payload, "constraints")
        constraints_list: list[ActivityConstraint] = []
        for item in constraint_items:
            if not isinstance(item, dict):
                raise SnapshotMaterializationError("INVALID_CONSTRAINT")
            try:
                raw_type = _required(item, "type")
                if not isinstance(raw_type, str):
                    raise SnapshotMaterializationError("INVALID_CONSTRAINT")
                constraint_type = ConstraintType(raw_type)
            except ValueError as exc:
                raise SnapshotMaterializationError("INVALID_CONSTRAINT") from exc
            constraints_list.append(
                ActivityConstraint(
                    _required_string(item, "activity_id", "INVALID_CONSTRAINT"),
                    constraint_type,
                    _date(_required(item, "date")),
                )
            )
        constraints = tuple(constraints_list)
    else:
        constraint_items = _required(payload, "constraints")
        constraints_list: list[TimeActivityConstraint] = []
        for item in constraint_items:
            if not isinstance(item, dict):
                raise SnapshotMaterializationError("INVALID_CONSTRAINT")
            try:
                raw_type = _required(item, "type")
                if not isinstance(raw_type, str):
                    raise SnapshotMaterializationError("INVALID_CONSTRAINT")
                constraint_type = TimeConstraintType(raw_type)
            except ValueError as exc:
                raise SnapshotMaterializationError("INVALID_CONSTRAINT") from exc
            constraints_list.append(
                TimeActivityConstraint(
                    _required_string(item, "activity_id", "INVALID_CONSTRAINT"),
                    constraint_type,
                    _datetime(_required(item, "target")),
                )
            )
        constraints = tuple(constraints_list)

    relationships_tuple = tuple(relationships)
    activities_tuple = tuple(activities)
    assignments = tuple(
        ActivityCalendarAssignment(activity_id, reference)
        for activity_id, reference in sorted(assignment_refs.items())
    )

    raw_relationship_lag_assignments = payload.get("relationship_lag_calendar_assignments", [])
    if not isinstance(raw_relationship_lag_assignments, list):
        raise SnapshotMaterializationError("INVALID_RELATIONSHIP_LAG_CALENDAR_ASSIGNMENTS")
    relationship_lag_assignments: list[RelationshipLagCalendarAssignment] = []
    for item in raw_relationship_lag_assignments:
        if not isinstance(item, dict):
            raise SnapshotMaterializationError("INVALID_RELATIONSHIP_LAG_ASSIGNMENT")
        try:
            raw_option = _required_string(item, "option", "INVALID_RELATIONSHIP_LAG_ASSIGNMENT")
            option = RelationshipLagCalendar(raw_option)
            raw_calendar = item.get("calendar")
            calendar = None if raw_calendar is None else _calendar(raw_calendar)
            relationship_lag_assignments.append(
                RelationshipLagCalendarAssignment(
                    relationship_id=_required_string(
                        item, "relationship_id", "INVALID_RELATIONSHIP_LAG_ASSIGNMENT"
                    ),
                    predecessor_id=_required_string(
                        item, "predecessor_id", "INVALID_RELATIONSHIP_LAG_ASSIGNMENT"
                    ),
                    successor_id=_required_string(
                        item, "successor_id", "INVALID_RELATIONSHIP_LAG_ASSIGNMENT"
                    ),
                    option=option,
                    calendar=calendar,
                )
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, SnapshotMaterializationError):
                raise
            raise SnapshotMaterializationError("INVALID_RELATIONSHIP_LAG_ASSIGNMENT") from exc

    raw_resource_facts = payload.get("resource_dependent_assignment_facts", [])
    if not isinstance(raw_resource_facts, list):
        raise SnapshotMaterializationError("INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACTS")
    resource_facts: list[ResourceDependentDriverFact] = []
    resource_fact_ids: set[str] = set()
    activities_by_id = {activity.id: activity for activity in activities_tuple}
    for item in raw_resource_facts:
        if not isinstance(item, dict):
            raise SnapshotMaterializationError("INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACT")
        assignment_id = _required_string(
            item, "assignment_id", "INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACT"
        )
        activity_id = _required_string(
            item, "activity_id", "INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACT"
        )
        resource_id = _required_string(
            item, "resource_id", "INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACT"
        )
        if any(
            value != value.strip()
            for value in (assignment_id, activity_id, resource_id)
        ):
            raise SnapshotMaterializationError(
                "INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACT"
            )
        if assignment_id in resource_fact_ids:
            raise SnapshotMaterializationError(
                "DUPLICATE_RESOURCE_DEPENDENT_ASSIGNMENT_FACT"
            )
        resource_fact_ids.add(assignment_id)
        driving = item.get("is_driving")
        if driving is not None and not isinstance(driving, bool):
            raise SnapshotMaterializationError(
                "INVALID_RESOURCE_DEPENDENT_DRIVING_FLAG"
            )
        for field_name in (
            "calendar_id",
            "calendar_version",
            "unit_of_measure",
            "units_per_time_period",
        ):
            field_value = item.get(field_name)
            if field_value is not None and (
                not isinstance(field_value, str)
                or not field_value.strip()
                or field_value != field_value.strip()
            ):
                raise SnapshotMaterializationError(
                    "INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACT"
                )
        activity = activities_by_id.get(activity_id)
        if activity is None:
            raise SnapshotMaterializationError(
                "resource dependent assignment fact references unknown activity"
            )
        if activity.activity_type is not ActivityType.RESOURCE_DEPENDENT:
            raise SnapshotMaterializationError(
                "resource dependent assignment facts require Resource Dependent activity type"
            )
        raw_demands = item.get("demand_periods", [])
        if not isinstance(raw_demands, list):
            raise SnapshotMaterializationError(
                "INVALID_RESOURCE_DEPENDENT_DEMAND_PERIOD"
            )
        demand_periods: list[ResourceDependentDemandPeriod] = []
        demand_dates: set[date] = set()
        for demand in raw_demands:
            if not isinstance(demand, dict):
                raise SnapshotMaterializationError(
                    "INVALID_RESOURCE_DEPENDENT_DEMAND_PERIOD"
                )
            demand_date = _date(_required(demand, "period_start"))
            if demand_date in demand_dates:
                raise SnapshotMaterializationError(
                    "DUPLICATE_RESOURCE_DEPENDENT_DEMAND_PERIOD"
                )
            demand_dates.add(demand_date)
            demand_periods.append(
                ResourceDependentDemandPeriod(
                    demand_date,
                    _decimal(_required(demand, "units")),
                )
            )
        try:
            resource_facts.append(
                ResourceDependentDriverFact(
                    assignment_id=assignment_id,
                    activity_id=activity_id,
                    resource_id=resource_id,
                    calendar_id=item.get("calendar_id"),
                    calendar_version=item.get("calendar_version"),
                    unit_of_measure=item.get("unit_of_measure"),
                    planned_units=(
                        None
                        if item.get("planned_units") is None
                        else _decimal(item["planned_units"])
                    ),
                    is_driving=driving,
                    units_per_time=(
                        None
                        if item.get("units_per_time") is None
                        else _decimal(item["units_per_time"])
                    ),
                    units_per_time_period=item.get("units_per_time_period"),
                    hours_per_units_time_period=(
                        None
                        if item.get("hours_per_units_time_period") is None
                        else _decimal(item["hours_per_units_time_period"])
                    ),
                    demand_periods=tuple(
                        sorted(demand_periods, key=lambda period: period.period_start)
                    ),
                    actual_units=(
                        None
                        if item.get("actual_units") is None
                        else _decimal(item["actual_units"])
                    ),
                    remaining_units=(
                        None
                        if item.get("remaining_units") is None
                        else _decimal(item["remaining_units"])
                    ),
                    calendar_hours_per_day=(
                        None
                        if item.get("calendar_hours_per_day") is None
                        else _decimal(item["calendar_hours_per_day"])
                    ),
                )
            )
        except (TypeError, ValueError, InvalidOperation) as exc:
            raise SnapshotMaterializationError(
                "INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACT"
            ) from exc

    project_start_value = _required(payload, "project_start")
    project_finish_value = payload.get("project_finish")
    raw_project_leveling_priority = payload.get("project_leveling_priority", 10)
    if (isinstance(raw_project_leveling_priority, bool) or not isinstance(raw_project_leveling_priority, int) or not 1 <= raw_project_leveling_priority <= 100):
        raise SnapshotMaterializationError("INVALID_PROJECT_LEVELING_PRIORITY")
    return AuthoritativeScheduleInput(
        snapshot_id=snapshot.snapshot_id,
        tenant_id=snapshot.scope.tenant_id,
        project_id=snapshot.scope.project_id,
        project_revision=snapshot.scope.project_revision,
        mode=mode,
        project_calendar=project_calendar,
        activities=activities_tuple,
        relationships=relationships_tuple,
        activity_calendar_assignments=assignments,
        relationship_lag_calendar_assignments=tuple(relationship_lag_assignments),
        resource_dependent_assignment_facts=tuple(
            sorted(resource_facts, key=lambda fact: fact.assignment_id)
        ),
        constraints=constraints,
        schedule_options=_schedule_options(_required(payload, "schedule_options")),
        project_start=(
            _datetime(project_start_value)
            if mode is AuthoritativeScheduleMode.TIME_AWARE
            else _date(project_start_value)
        ),
        project_finish=(
            _datetime(project_finish_value)
            if project_finish_value is not None and mode is AuthoritativeScheduleMode.TIME_AWARE
            else _date(project_finish_value)
            if project_finish_value is not None
            else None
        ),
        project_leveling_priority=raw_project_leveling_priority,
    )
