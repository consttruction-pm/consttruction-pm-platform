from __future__ import annotations

"""Fresh persisted-record to immutable schedule-input composition boundary.

This module is deliberately an application adapter: all scheduling semantics
remain in the shared scheduling domain/core. Unsupported date/resource/calendar
semantics fail closed instead of being coerced or silently omitted.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from .activity_master_repository import ActivityMasterRepository
from .backend_p0.models import BackendScope
from .calendar_master_repository import (
    ActivityCalendarAssignmentMaster,
    CalendarMaster,
    CalendarMasterRepository,
    CalendarPersistenceError,
    RelationshipLagCalendarAssignmentMaster,
)
from .calendar_snapshot_repository import CalendarSnapshotRepository
from .constraint_master_repository import ConstraintMasterRepository
from .relationship_master_repository import RelationshipMasterRepository
from .p6_resource_assignment_repository import (
    P6ResourceAssignmentPeriodRepository,
    P6ResourceAssignmentRepository,
)
from .p6_time_periods import P6TimePeriodPolicy, settings_or_defaults
from .project_schedule_settings_repository import (
    ProjectScheduleSettings,
    ProjectScheduleSettingsPersistenceError,
    ProjectScheduleSettingsRepository,
)
from .scheduling.activity import Activity, ActivityStatus, ActivityType
from .scheduling.resource_dependent import (
    ResourceDependentCalculationError,
    ResourceDependentDemandPeriod,
    ResourceDependentDriverFact,
    ResourceDependentDuration,
    derive_resource_dependent_duration,
)
from .scheduling.authoritative_schedule import (
    ActivityCalendarAssignment,
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
    RelationshipLagCalendarAssignment,
)
from .scheduling.calendar_context import CalendarReference
from .scheduling.calendar_system import CalendarSystem
from .scheduling.constraints import ActivityConstraint
from .scheduling.relationships import Relationship
from .scheduling.time_duration import DurationUnit
from .wbs_master_repository import (
    WBSParentKind,
    WBSPersistenceError,
    WBSMasterRepository,
)


class ScheduleInputCompositionError(ValueError):
    """Raised when persisted project records cannot safely form a schedule input."""


class ActivityCalendarAssignments(Protocol):
    def list_activities(self, scope: BackendScope) -> tuple[ActivityCalendarAssignmentMaster, ...]: ...
    def list_relationship_lag(self, scope: BackendScope) -> tuple[RelationshipLagCalendarAssignmentMaster, ...]: ...


class AuthoritativeScheduleInputComposer:
    """Build an immutable scheduler input from fresh, scope-bound repository reads."""

    def __init__(
        self,
        *,
        activity_repository: ActivityMasterRepository,
        relationship_repository: RelationshipMasterRepository,
        constraint_repository: ConstraintMasterRepository,
        calendar_repository: CalendarMasterRepository,
        calendar_assignment_repository: ActivityCalendarAssignments,
        calendar_snapshot_repository: CalendarSnapshotRepository,
        resource_assignment_repository: P6ResourceAssignmentRepository,
        resource_period_repository: P6ResourceAssignmentPeriodRepository,
        project_schedule_settings_repository: ProjectScheduleSettingsRepository,
        time_periods_policy: P6TimePeriodPolicy | None = None,
        wbs_repository: WBSMasterRepository | None = None,
    ) -> None:
        self.activity_repository = activity_repository
        self.relationship_repository = relationship_repository
        self.constraint_repository = constraint_repository
        self.calendar_repository = calendar_repository
        self.calendar_assignment_repository = calendar_assignment_repository
        self.calendar_snapshot_repository = calendar_snapshot_repository
        self.resource_assignment_repository = resource_assignment_repository
        self.resource_period_repository = resource_period_repository
        self.project_schedule_settings_repository = project_schedule_settings_repository
        self.time_periods_policy = time_periods_policy
        self.wbs_repository = wbs_repository

    @staticmethod
    def _date_value(value: date | datetime | None, *, field_name: str, activity_id: str) -> date | None:
        if value is None:
            return None
        if not isinstance(value, date) or isinstance(value, datetime):
            raise ScheduleInputCompositionError(
                f"DATE_BASED_DATETIME_PRECISION_UNSUPPORTED:{activity_id}:{field_name}"
            )
        return value

    @staticmethod
    def _calendar_reference(calendar: CalendarMaster, snapshot: object) -> CalendarReference:
        if calendar.base_calendar_id is not None or calendar.base_calendar_version is not None:
            raise ScheduleInputCompositionError(
                f"CALENDAR_INHERITANCE_NOT_BOUND_TO_SNAPSHOT:{calendar.calendar_id}@{calendar.calendar_version}"
            )
        snapshot_data = getattr(snapshot, "snapshot", None)
        if not isinstance(snapshot_data, dict):
            raise ScheduleInputCompositionError("CALENDAR_SNAPSHOT_NOT_FOUND_OR_INVALID")
        if getattr(snapshot, "kind", None) != calendar.kind:
            raise ScheduleInputCompositionError("CALENDAR_SNAPSHOT_KIND_MISMATCH")
        raw_system = snapshot_data.get("system")
        if not isinstance(raw_system, str):
            raise ScheduleInputCompositionError("CALENDAR_SYSTEM_MISSING_FROM_SNAPSHOT")
        try:
            system = CalendarSystem(raw_system)
            return CalendarReference(
                calendar_id=calendar.calendar_id,
                calendar_version=calendar.calendar_version,
                kind=calendar.kind,
                system=system,
            )
        except (TypeError, ValueError) as exc:
            raise ScheduleInputCompositionError("INVALID_CALENDAR_REFERENCE") from exc

    def _load_calendar_reference(
        self,
        scope: BackendScope,
        calendar_id: str,
        calendar_version: str,
        *,
        expected_kind: str = "working-day",
    ) -> CalendarReference:
        try:
            calendar = self.calendar_repository.get(scope, calendar_id, calendar_version)
        except CalendarPersistenceError as exc:
            raise ScheduleInputCompositionError(str(exc)) from exc
        if calendar is None:
            raise ScheduleInputCompositionError(
                f"CALENDAR_VERSION_NOT_FOUND:{calendar_id}@{calendar_version}"
            )
        if calendar.scope != scope:
            raise ScheduleInputCompositionError("CALENDAR_SCOPE_MISMATCH")
        if calendar.kind != expected_kind:
            raise ScheduleInputCompositionError(
                f"CALENDAR_KIND_MISMATCH:{calendar_id}@{calendar_version}"
            )
        try:
            snapshot = self.calendar_snapshot_repository.get(calendar)
        except CalendarPersistenceError as exc:
            raise ScheduleInputCompositionError(str(exc)) from exc
        if snapshot is None:
            raise ScheduleInputCompositionError(
                f"CALENDAR_SNAPSHOT_NOT_FOUND:{calendar_id}@{calendar_version}"
            )
        if snapshot.scope != scope or snapshot.calendar_id != calendar.calendar_id or snapshot.calendar_version != calendar.calendar_version:
            raise ScheduleInputCompositionError("CALENDAR_SNAPSHOT_IDENTITY_MISMATCH")
        return self._calendar_reference(calendar, snapshot)

    def _load_calendar_hours_per_day(
        self,
        scope: BackendScope,
        calendar_id: str,
        calendar_version: str,
    ) -> Decimal:
        """Return the exact hours-per-day factor of a versioned working calendar.

        A non-daily resource rate is meaningless without this factor: it is the
        bridge between the rate's hours-per-period and a working-day duration.
        The value is read from the same immutable calendar snapshot that backs
        the assignment, never from a process default.
        """
        try:
            calendar = self.calendar_repository.get(
                scope, calendar_id, calendar_version
            )
            if calendar is None:
                raise ScheduleInputCompositionError(
                    f"CALENDAR_VERSION_NOT_FOUND:{calendar_id}@{calendar_version}"
                )
            snapshot = self.calendar_snapshot_repository.get(calendar)
        except CalendarPersistenceError as exc:
            raise ScheduleInputCompositionError(str(exc)) from exc
        data = getattr(snapshot, "snapshot", None)
        if not isinstance(data, dict):
            raise ScheduleInputCompositionError("CALENDAR_SNAPSHOT_NOT_FOUND_OR_INVALID")
        factors = data.get("time_period_factors", {})
        if not isinstance(factors, dict):
            raise ScheduleInputCompositionError("INVALID_CALENDAR_TIME_PERIOD_FACTORS")
        try:
            value = Decimal(str(factors.get("hours_per_day", "8")))
        except (ArithmeticError, TypeError, ValueError) as exc:
            raise ScheduleInputCompositionError("INVALID_CALENDAR_HOURS_PER_DAY") from exc
        if not value.is_finite() or value <= 0:
            raise ScheduleInputCompositionError("INVALID_CALENDAR_HOURS_PER_DAY")
        return value

    def _hours_per_day_for_rate(
        self, scope: BackendScope, assignment: object
    ) -> Decimal | None:
        """The hours-per-day a non-daily assignment rate converts through.

        G57530-01 §4 p. 39 ("Set default workhours") gives the administrator two
        modes on the Time Periods tab, and G57535-02 p. 694 states each as an
        absolute. Marked: P6 "converts and stores units and durations using the Hours
        per Time Period settings defined in each activity's or resource's assigned
        calendar" - which is this class's existing behaviour, including that an
        assignment with no versioned calendar leaves the factor unresolved rather than
        borrowing the tab's number. Cleared: P6 "always use[s] the Hours per Time
        Period settings you specify on this tab" - so the tab answers and the
        calendar is not read at all. Exactly one source is consulted per mode.
        """
        periods = settings_or_defaults(
            self.time_periods_policy, scope.tenant_id, scope.project_id
        )
        if not periods.use_assigned_calendar_hours:
            # The tab answers on its own: the calendar is not consulted, so a
            # calendar-less assignment still converts in this mode.
            return periods.resolve_hours_per_day(None)
        calendar_id = getattr(assignment, "calendar_id", None)
        calendar_version = getattr(assignment, "calendar_version", None)
        if not isinstance(calendar_id, str) or not calendar_id.strip():
            return None
        if not isinstance(calendar_version, str) or not calendar_version.strip():
            return None
        return periods.resolve_hours_per_day(
            self._load_calendar_hours_per_day(
                scope, calendar_id, calendar_version
            )
        )

    def _wbs_ancestry_map(
        self,
        scope: BackendScope,
        persisted_activities: tuple[object, ...],
    ) -> dict[str, tuple[str, ...]]:
        """Return root-to-parent WBS ancestry for every persisted WBS node.

        A WBS Summary must aggregate activities in its own and subordinate WBS
        elements semantics. The immutable snapshot therefore binds the WBS
        hierarchy instead of letting the scheduler read live persistence.
        """
        requires_wbs = any(
            getattr(item.activity_type, "value", item.activity_type)
            == ActivityType.WBS_SUMMARY.value
            for item in persisted_activities
        )
        if self.wbs_repository is None:
            if requires_wbs:
                raise ScheduleInputCompositionError(
                    "WBS_SUMMARY_WBS_REPOSITORY_REQUIRED"
                )
            return {}
        try:
            records = self.wbs_repository.list(scope)
        except WBSPersistenceError as exc:
            raise ScheduleInputCompositionError(str(exc)) from exc
        nodes: dict[str, object] = {}
        for record in records:
            try:
                record.validate()
            except WBSPersistenceError as exc:
                raise ScheduleInputCompositionError(str(exc)) from exc
            if record.scope != scope:
                raise ScheduleInputCompositionError(
                    f"WBS_SCOPE_MISMATCH:{record.wbs_id}"
                )
            if record.wbs_id in nodes:
                raise ScheduleInputCompositionError(
                    f"DUPLICATE_PERSISTED_WBS_ID:{record.wbs_id}"
                )
            nodes[record.wbs_id] = record

        cache: dict[str, tuple[str, ...]] = {}

        def ancestry(wbs_id: str) -> tuple[str, ...]:
            cached = cache.get(wbs_id)
            if cached is not None:
                return cached
            path: list[str] = []
            seen: set[str] = set()
            current = wbs_id
            while True:
                if current in seen:
                    raise ScheduleInputCompositionError(
                        f"WBS_ANCESTRY_CYCLE:{wbs_id}"
                    )
                seen.add(current)
                node = nodes.get(current)
                if node is None:
                    raise ScheduleInputCompositionError(
                        f"WBS_ANCESTRY_INCOMPLETE:{wbs_id}:{current}"
                    )
                if node.parent_kind is WBSParentKind.PROJECT:
                    break
                parent = node.parent_wbs_id
                if parent is None:
                    raise ScheduleInputCompositionError(
                        f"WBS_ANCESTRY_INCOMPLETE:{wbs_id}:{current}"
                    )
                path.append(parent)
                current = parent
            value = tuple(reversed(path))
            cache[wbs_id] = value
            return value

        return {wbs_id: ancestry(wbs_id) for wbs_id in sorted(nodes)}

    def compose(
        self,
        scope: BackendScope,
        *,
        snapshot_id: str,
    ) -> AuthoritativeScheduleInput:
        scope.validate()
        if not isinstance(snapshot_id, str) or not snapshot_id.strip():
            raise ScheduleInputCompositionError("SNAPSHOT_ID_REQUIRED")
        try:
            # Fresh reads intentionally occur at the application boundary.
            # The core receives only the immutable result below.
            persisted_activities = self.activity_repository.list(scope)
            persisted_relationships = self.relationship_repository.list(scope)
            persisted_constraints = self.constraint_repository.list(scope)
            activity_calendar_assignments = self.calendar_assignment_repository.list_activities(scope)
            relationship_lag_assignments = self.calendar_assignment_repository.list_relationship_lag(scope)
            resource_assignments = self.resource_assignment_repository.list(scope)
            resource_periods = self.resource_period_repository.list(scope)
            project_settings = self.project_schedule_settings_repository.get(scope)
        except (ProjectScheduleSettingsPersistenceError, CalendarPersistenceError) as exc:
            raise ScheduleInputCompositionError(str(exc)) from exc
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ScheduleInputCompositionError):
                raise
            raise ScheduleInputCompositionError(f"PERSISTED_INPUT_READ_FAILED:{exc}") from exc

        if project_settings is None:
            raise ScheduleInputCompositionError("PROJECT_SCHEDULE_SETTINGS_NOT_FOUND")
        if project_settings.scope != scope:
            raise ScheduleInputCompositionError("PROJECT_SCHEDULE_SETTINGS_SCOPE_MISMATCH")
        try:
            project_settings.validate()
        except ProjectScheduleSettingsPersistenceError as exc:
            raise ScheduleInputCompositionError(str(exc)) from exc
        if project_settings.mode is not AuthoritativeScheduleMode.DATE_BASED:
            raise ScheduleInputCompositionError("TIME_AWARE_ACTIVITY_MASTER_MAPPING_NOT_IMPLEMENTED")
        if project_settings.schedule_options.data_date is not None and (
            not isinstance(project_settings.schedule_options.data_date, date)
            or isinstance(project_settings.schedule_options.data_date, datetime)
        ):
            raise ScheduleInputCompositionError("DATE_BASED_DATA_DATE_MUST_BE_DATE")
        # Resource leveling is bound by the authoritative Schedule Query's
        # hash-bound companion input. Do not reject valid persisted options here;
        # the query resolver will read exact-version resource/calendar facts and
        # fail closed if those facts are unavailable.
        options = project_settings.schedule_options

        if not persisted_activities:
            raise ScheduleInputCompositionError("SCHEDULE_ACTIVITIES_EMPTY")
        activity_ids = {item.activity_id for item in persisted_activities}
        if len(activity_ids) != len(persisted_activities):
            raise ScheduleInputCompositionError("DUPLICATE_PERSISTED_ACTIVITY_ID")
        wbs_ancestry_map = self._wbs_ancestry_map(scope, persisted_activities)

        # Resource assignments and period values remain in their own immutable,
        # revision-scoped repositories and are bound by the leveler's companion
        # input/hash. Validate the cross-record references here so the snapshot
        # publisher cannot silently bless orphaned or mis-scoped resource data.
        assignments_by_id = {}
        for assignment in resource_assignments:
            if assignment.scope != scope:
                raise ScheduleInputCompositionError(
                    f"RESOURCE_ASSIGNMENT_SCOPE_MISMATCH:{assignment.assignment_id}"
                )
            try:
                assignment.validate()
            except (TypeError, ValueError) as exc:
                raise ScheduleInputCompositionError(
                    f"INVALID_RESOURCE_ASSIGNMENT:{assignment.assignment_id}:{exc}"
                ) from exc
            if assignment.assignment_id in assignments_by_id:
                raise ScheduleInputCompositionError("DUPLICATE_PERSISTED_RESOURCE_ASSIGNMENT_ID")
            if assignment.activity_id not in activity_ids:
                raise ScheduleInputCompositionError(
                    f"RESOURCE_ASSIGNMENT_UNKNOWN_ACTIVITY:{assignment.assignment_id}:{assignment.activity_id}"
                )
            assignments_by_id[assignment.assignment_id] = assignment

        seen_resource_periods = set()
        periods_by_assignment: dict[str, list[ResourceDependentDemandPeriod]] = {}
        for period in resource_periods:
            if period.scope != scope:
                raise ScheduleInputCompositionError(
                    f"RESOURCE_PERIOD_SCOPE_MISMATCH:{period.assignment_id}:{period.period_start}"
                )
            try:
                period.validate()
            except (TypeError, ValueError) as exc:
                raise ScheduleInputCompositionError(
                    f"INVALID_RESOURCE_PERIOD:{period.assignment_id}:{period.period_start}:{exc}"
                ) from exc
            assignment = assignments_by_id.get(period.assignment_id)
            if assignment is None:
                raise ScheduleInputCompositionError(
                    f"RESOURCE_PERIOD_ASSIGNMENT_NOT_FOUND:{period.assignment_id}"
                )
            if (
                period.activity_id != assignment.activity_id
                or period.resource_id != assignment.resource_id
            ):
                raise ScheduleInputCompositionError(
                    f"RESOURCE_PERIOD_ASSIGNMENT_MISMATCH:{period.assignment_id}:{period.period_start}"
                )
            try:
                period_date = date.fromisoformat(period.period_start)
            except (TypeError, ValueError) as exc:
                raise ScheduleInputCompositionError(
                    f"INVALID_RESOURCE_PERIOD_START:{period.assignment_id}:{period.period_start}"
                ) from exc
            period_key = (period.assignment_id, period.period_start)
            if period_key in seen_resource_periods:
                raise ScheduleInputCompositionError("DUPLICATE_PERSISTED_RESOURCE_PERIOD")
            seen_resource_periods.add(period_key)
            periods_by_assignment.setdefault(period.assignment_id, []).append(
                ResourceDependentDemandPeriod(period_date, period.units)
            )

        configured_calendar = project_settings.project_calendar
        project_calendar = self._load_calendar_reference(
            scope,
            configured_calendar.calendar_id,
            configured_calendar.calendar_version,
            expected_kind=configured_calendar.kind,
        )
        if project_calendar != configured_calendar:
            raise ScheduleInputCompositionError("PROJECT_CALENDAR_REFERENCE_MISMATCH")

        activities: list[Activity] = []
        resource_dependent_durations: dict[str, ResourceDependentDuration] = {}
        resource_dependent_assignment_facts: list[ResourceDependentDriverFact] = []
        assignments_by_activity: dict[str, list[object]] = {}
        for assignment in assignments_by_id.values():
            assignments_by_activity.setdefault(assignment.activity_id, []).append(assignment)

        for item in sorted(persisted_activities, key=lambda value: value.activity_id):
            if item.scope != scope:
                raise ScheduleInputCompositionError(f"ACTIVITY_SCOPE_MISMATCH:{item.activity_id}")
            if item.duration_unit is not DurationUnit.WORKING_DAY:
                raise ScheduleInputCompositionError(
                    f"UNSUPPORTED_DURATION_UNIT:{item.activity_id}:{item.duration_unit.value}"
                )

            raw_activity_type = getattr(item.activity_type, "value", item.activity_type)
            if raw_activity_type in (
                ActivityType.START_MILESTONE.value,
                ActivityType.FINISH_MILESTONE.value,
            ):
                # A milestone is a zero-duration event and cannot carry work.
                # Persisted resource assignments (including time-based labour
                # costs) contradict the documented activity type.
                milestone_assignments = assignments_by_activity.get(item.activity_id, [])
                if milestone_assignments:
                    raise ScheduleInputCompositionError(
                        "MILESTONE_RESOURCE_ASSIGNMENT_UNSUPPORTED:"
                        f"{item.activity_id}:{milestone_assignments[0].assignment_id}"
                    )
            if raw_activity_type == ActivityType.WBS_SUMMARY.value:
                # Help Ch.5, "Define activity types", printed page 6 of 68 (PDF page
                # 200): "You cannot assign resources that drive activity dates to WBS
                # summary activities." A WBS Summary's dates are the rollup of its
                # members, so a driving assignment would silently compete with that
                # rollup. A nondriving assignment is allowed through: it never drives
                # dates, and it is ignored by leveling (Ch.6 index 302: "WBS Summary
                # activities are ignored during the leveling process"). A NULL flag is
                # not an assertion that the assignment drives, and the placement core
                # refuses NULL on its own; nothing here coerces it into either value.
                driving_on_summary = [
                    assignment
                    for assignment in assignments_by_activity.get(item.activity_id, [])
                    if assignment.is_driving is True
                ]
                if driving_on_summary:
                    raise ScheduleInputCompositionError(
                        "WBS_SUMMARY_DRIVING_RESOURCE_UNSUPPORTED:"
                        f"{item.activity_id}:{driving_on_summary[0].assignment_id}"
                    )
            activity_wbs_id = item.wbs_id
            activity_wbs_ancestry: tuple[str, ...] = ()
            if activity_wbs_id is not None:
                if (
                    self.wbs_repository is not None
                    and activity_wbs_id not in wbs_ancestry_map
                ):
                    raise ScheduleInputCompositionError(
                        f"ACTIVITY_WBS_NOT_FOUND:{item.activity_id}:{activity_wbs_id}"
                    )
                activity_wbs_ancestry = wbs_ancestry_map.get(activity_wbs_id, ())
            elif raw_activity_type == ActivityType.WBS_SUMMARY.value:
                raise ScheduleInputCompositionError(
                    f"WBS_SUMMARY_REQUIRES_WBS_ASSIGNMENT:{item.activity_id}"
                )
            resource_dependent = raw_activity_type == ActivityType.RESOURCE_DEPENDENT.value
            derived = None
            remaining_duration_value = item.remaining_duration
            if resource_dependent:
                raw_status = getattr(item.status, "value", item.status)
                in_progress = raw_status == ActivityStatus.IN_PROGRESS.value
                completed = (
                    raw_status == ActivityStatus.COMPLETED.value
                    or item.actual_finish is not None
                )
                if completed:
                    # A completed Resource Dependent activity is scheduled from
                    # its actual dates. The planned duration is still derived
                    # from the assignment facts for audit, while the persisted
                    # at-completion duration remains the reported duration.
                    if item.actual_start is None or item.actual_finish is None:
                        raise ScheduleInputCompositionError(
                            "RESOURCE_DEPENDENT_COMPLETED_ACTUAL_DATES_REQUIRED:"
                            f"{item.activity_id}"
                        )
                    if item.actual_finish < item.actual_start:
                        raise ScheduleInputCompositionError(
                            "RESOURCE_DEPENDENT_COMPLETED_ACTUAL_DATES_INVALID:"
                            f"{item.activity_id}"
                        )
                    if remaining_duration_value not in (None, 0):
                        raise ScheduleInputCompositionError(
                            "RESOURCE_DEPENDENT_COMPLETED_REMAINING_DURATION:"
                            f"{item.activity_id}:{remaining_duration_value}"
                        )
                if raw_status not in (
                    ActivityStatus.NOT_STARTED.value,
                    ActivityStatus.IN_PROGRESS.value,
                    ActivityStatus.COMPLETED.value,
                ):
                    raise ScheduleInputCompositionError(
                        f"RESOURCE_DEPENDENT_STATUS_UNSUPPORTED:{item.activity_id}:{raw_status}"
                    )
                if in_progress:
                    if item.actual_start is None:
                        raise ScheduleInputCompositionError(
                            f"RESOURCE_DEPENDENT_IN_PROGRESS_ACTUAL_START_REQUIRED:{item.activity_id}"
                        )
                elif not completed and item.actual_start is not None:
                    raise ScheduleInputCompositionError(
                        f"RESOURCE_DEPENDENT_ACTUAL_START_REQUIRES_IN_PROGRESS:{item.activity_id}"
                    )
                raw_assignments = assignments_by_activity.get(item.activity_id, [])
                for assignment in raw_assignments:
                    if in_progress:
                        # A started Resource Dependent activity must state both
                        # Actual and Remaining Units on every assignment. The
                        # persisted rows are remaining demand, so a missing unit
                        # value would make the derivation silently fall back to
                        # planned work and overstate the schedule.
                        if (
                            assignment.actual_units is None
                            or assignment.remaining_units is None
                        ):
                            raise ScheduleInputCompositionError(
                                "RESOURCE_DEPENDENT_PROGRESS_ASSIGNMENT_UNITS_REQUIRED:"
                                f"{item.activity_id}:{assignment.assignment_id}"
                            )
                        if assignment.units is None:
                            continue
                        if (
                            assignment.actual_units < 0
                            or assignment.remaining_units < 0
                            or assignment.actual_units + assignment.remaining_units
                            != assignment.units
                        ):
                            raise ScheduleInputCompositionError(
                                "RESOURCE_DEPENDENT_PROGRESS_UNITS_MISMATCH:"
                                f"{item.activity_id}:{assignment.assignment_id}"
                            )
                    elif completed:
                        # Completed work has consumed all assigned units. When
                        # progress units are persisted they must reconcile and
                        # leave no remaining demand.
                        if (
                            assignment.actual_units is not None
                            or assignment.remaining_units is not None
                        ):
                            if (
                                assignment.actual_units is None
                                or assignment.remaining_units is None
                            ):
                                raise ScheduleInputCompositionError(
                                    "RESOURCE_DEPENDENT_PROGRESS_ASSIGNMENT_UNITS_REQUIRED:"
                                    f"{item.activity_id}:{assignment.assignment_id}"
                                )
                            if assignment.units is None:
                                continue
                            if (
                                assignment.actual_units < 0
                                or assignment.remaining_units != 0
                                or assignment.actual_units != assignment.units
                            ):
                                raise ScheduleInputCompositionError(
                                    "RESOURCE_DEPENDENT_COMPLETED_UNITS_MISMATCH:"
                                    f"{item.activity_id}:{assignment.assignment_id}"
                                )
                    elif (
                        assignment.remaining_units is not None
                        and assignment.units is not None
                        and assignment.remaining_units != assignment.units
                    ):
                        # A not-started Resource Dependent assignment derives
                        # from Planned Units. A divergent Remaining Units value
                        # makes the time-phased rows ambiguous; do not publish a
                        # snapshot that would silently choose one of them.
                        raise ScheduleInputCompositionError(
                            "RESOURCE_DEPENDENT_REMAINING_UNITS_MISMATCH:"
                            f"{item.activity_id}:{assignment.assignment_id}"
                        )
                facts = tuple(
                    ResourceDependentDriverFact(
                        assignment_id=assignment.assignment_id,
                        activity_id=assignment.activity_id,
                        resource_id=assignment.resource_id,
                        calendar_id=assignment.calendar_id,
                        calendar_version=assignment.calendar_version,
                        unit_of_measure=assignment.unit,
                        planned_units=assignment.units,
                        is_driving=assignment.is_driving,
                        units_per_time=assignment.units_per_time,
                        units_per_time_period=assignment.units_per_time_period,
                        hours_per_units_time_period=assignment.hours_per_units_time_period,
                        demand_periods=tuple(
                            sorted(
                                periods_by_assignment.get(assignment.assignment_id, ()),
                                key=lambda period: period.period_start,
                            )
                        ),
                        actual_units=(
                            assignment.actual_units if in_progress else None
                        ),
                        remaining_units=(
                            assignment.remaining_units if in_progress else None
                        ),
                        calendar_hours_per_day=(
                            self._hours_per_day_for_rate(scope, assignment)
                            if (
                                isinstance(assignment.units_per_time_period, str)
                                and assignment.units_per_time_period.strip().lower()
                                != "day"
                            )
                            else None
                        ),
                    )
                    for assignment in sorted(
                        raw_assignments, key=lambda value: value.assignment_id
                    )
                )
                for fact in facts:
                    if not fact.demand_periods:
                        # Assignment identity, dates, units, and capacity
                        # provenance must all be immutable calculation inputs.
                        # A missing time-phased row cannot be reconstructed
                        # without inventing demand.
                        raise ScheduleInputCompositionError(
                            "RESOURCE_DEPENDENT_ASSIGNMENT_PERIODS_REQUIRED:"
                            f"{item.activity_id}:{fact.assignment_id}"
                        )
                resource_dependent_assignment_facts.extend(facts)
                fallback_duration: int | None = None
                duration_value = item.duration_value
                if (
                    isinstance(duration_value, Decimal)
                    and duration_value.is_finite()
                    and duration_value >= 0
                    and duration_value == duration_value.to_integral_value()
                ):
                    fallback_duration = int(duration_value)
                # An all-nondriving Resource Dependent activity keeps its
                # persisted activity duration/calendar. Never synthesize a
                # driving assignment to force a duration.
                fallback_calendar = project_calendar
                for calendar_assignment in activity_calendar_assignments:
                    if (
                        calendar_assignment.scope == scope
                        and calendar_assignment.activity_id == item.activity_id
                    ):
                        fallback_calendar = self._load_calendar_reference(
                            scope,
                            calendar_assignment.calendar_id,
                            calendar_assignment.calendar_version,
                        )
                        break
                try:
                    derived = derive_resource_dependent_duration(
                        tenant_id=scope.tenant_id,
                        project_id=scope.project_id,
                        project_revision=scope.project_revision,
                        activity_id=item.activity_id,
                        assignments=facts,
                        fallback_duration_working_days=fallback_duration,
                        fallback_calendar_id=fallback_calendar.calendar_id,
                        fallback_calendar_version=fallback_calendar.calendar_version,
                    )
                except ResourceDependentCalculationError as exc:
                    raise ScheduleInputCompositionError(
                        f"{exc}:{item.activity_id}"
                    ) from exc
                resource_dependent_durations[item.activity_id] = derived
                if completed:
                    # The persisted at-completion duration is authoritative for
                    # completed work; the derived value describes the planned
                    # assignment contract and is bound in the input hash.
                    value = item.duration_value
                    if (
                        not isinstance(value, Decimal)
                        or not value.is_finite()
                        or value != value.to_integral_value()
                        or value < 0
                    ):
                        raise ScheduleInputCompositionError(
                            f"NON_INTEGRAL_WORKING_DAY_DURATION:{item.activity_id}"
                        )
                    remaining_duration_value = 0
                else:
                    value = Decimal(derived.duration_working_days)
                    if derived.remaining_duration_working_days is not None:
                        # A progressed activity's Remaining Duration is the
                        # calculation output. Persisted progress is authoritative
                        # only when it agrees with the assignment facts.
                        if (
                            remaining_duration_value is not None
                            and remaining_duration_value
                            != derived.remaining_duration_working_days
                        ):
                            raise ScheduleInputCompositionError(
                                "RESOURCE_DEPENDENT_REMAINING_DURATION_MISMATCH:"
                                f"{item.activity_id}:{remaining_duration_value}:"
                                f"{derived.remaining_duration_working_days}"
                            )
                        remaining_duration_value = (
                            derived.remaining_duration_working_days
                        )
                    elif (
                        remaining_duration_value is not None
                        and remaining_duration_value != derived.duration_working_days
                    ):
                        # A not-started activity has no consumed work, so its
                        # Remaining Duration must equal the derived duration.
                        # Accepting a shorter persisted value would silently
                        # compress the schedule.
                        raise ScheduleInputCompositionError(
                            "RESOURCE_DEPENDENT_REMAINING_DURATION_MISMATCH:"
                            f"{item.activity_id}:{remaining_duration_value}:"
                            f"{derived.duration_working_days}"
                        )
            else:
                raw_status = getattr(item.status, "value", item.status)
                if (
                    raw_status == ActivityStatus.COMPLETED.value
                    and item.actual_finish is None
                ):
                    # Progress state is derived from actual dates, not from
                    # the label. Scheduling a completed label without an
                    # actual finish would silently treat the activity as
                    # outstanding work.
                    raise ScheduleInputCompositionError(
                        f"COMPLETED_STATUS_REQUIRES_ACTUAL_FINISH:{item.activity_id}"
                    )
                if raw_status == ActivityStatus.NOT_STARTED.value and (
                    item.actual_start is not None or item.actual_finish is not None
                ):
                    raise ScheduleInputCompositionError(
                        f"NOT_STARTED_STATUS_CONFLICTS_WITH_ACTUALS:{item.activity_id}"
                    )
                if (
                    raw_status == ActivityStatus.IN_PROGRESS.value
                    and item.actual_start is None
                ):
                    raise ScheduleInputCompositionError(
                        f"IN_PROGRESS_STATUS_REQUIRES_ACTUAL_START:{item.activity_id}"
                    )
                # Level of Effort and WBS Summary dates are derived by the
                # shared scheduler from linked-neighbour spans and WBS
                # descendants; a stored task duration is not used for them.
                value = item.duration_value
                if not isinstance(value, Decimal) or not value.is_finite() or value != value.to_integral_value():
                    raise ScheduleInputCompositionError(f"NON_INTEGRAL_WORKING_DAY_DURATION:{item.activity_id}")

            try:
                activities.append(
                    Activity(
                        id=item.activity_id,
                        duration=int(value),
                        actual_start=self._date_value(item.actual_start, field_name="actual_start", activity_id=item.activity_id),
                        actual_finish=self._date_value(item.actual_finish, field_name="actual_finish", activity_id=item.activity_id),
                        remaining_duration=remaining_duration_value,
                        remaining_start=self._date_value(item.remaining_start, field_name="remaining_start", activity_id=item.activity_id),
                        suspend_date=self._date_value(item.suspend_date, field_name="suspend_date", activity_id=item.activity_id),
                        resume_date=self._date_value(item.resume_date, field_name="resume_date", activity_id=item.activity_id),
                        percent_complete=item.percent_complete,
                        percent_complete_type=item.percent_complete_type,
                        expected_finish=self._date_value(item.expected_finish, field_name="expected_finish", activity_id=item.activity_id),
                        status=item.status,
                        activity_type=item.activity_type,
                        status_code=item.status_code,
                        name=item.name,
                        short_name=item.short_name,
                        original_duration=item.original_duration,
                        planned_finish=self._date_value(item.planned_finish, field_name="planned_finish", activity_id=item.activity_id),
                        leveling_priority=item.leveling_priority,
                        resource_dependent_input_hash=None if derived is None else derived.input_hash,
                        wbs_id=activity_wbs_id,
                        wbs_ancestry=activity_wbs_ancestry,
                    )
                )
            except (TypeError, ValueError, ArithmeticError) as exc:
                raise ScheduleInputCompositionError(
                    f"INVALID_PERSISTED_ACTIVITY:{item.activity_id}:{exc}"
                ) from exc

        relationship_records_by_id = {
            item.relationship_id: item for item in persisted_relationships
        }
        if len(relationship_records_by_id) != len(persisted_relationships):
            raise ScheduleInputCompositionError("DUPLICATE_PERSISTED_RELATIONSHIP_ID")

        relationships: list[Relationship] = []
        for item in sorted(persisted_relationships, key=lambda value: value.relationship_id):
            if item.scope != scope:
                raise ScheduleInputCompositionError(
                    f"RELATIONSHIP_SCOPE_MISMATCH:{item.relationship_id}"
                )
            if item.lag_unit is not DurationUnit.WORKING_DAY:
                raise ScheduleInputCompositionError(
                    f"UNSUPPORTED_RELATIONSHIP_LAG_UNIT:{item.relationship_id}:{item.lag_unit.value}"
                )
            lag = item.lag_value
            if not isinstance(lag, Decimal) or not lag.is_finite() or lag != lag.to_integral_value():
                raise ScheduleInputCompositionError(
                    f"NON_INTEGRAL_WORKING_DAY_LAG:{item.relationship_id}"
                )
            try:
                relationships.append(
                    Relationship(
                        predecessor_id=item.predecessor_id,
                        successor_id=item.successor_id,
                        type=item.relationship_type,
                        lag=int(lag),
                    )
                )
            except (TypeError, ValueError) as exc:
                raise ScheduleInputCompositionError(
                    f"INVALID_PERSISTED_RELATIONSHIP:{item.relationship_id}:{exc}"
                ) from exc

        constraints: list[ActivityConstraint] = []
        for item in sorted(persisted_constraints, key=lambda value: value.constraint_id):
            if item.scope != scope:
                raise ScheduleInputCompositionError(f"CONSTRAINT_SCOPE_MISMATCH:{item.constraint_id}")
            if not isinstance(item.constraint_date, date) or isinstance(item.constraint_date, datetime):
                raise ScheduleInputCompositionError(
                    f"CONSTRAINT_DATE_PRECISION_UNSUPPORTED:{item.constraint_id}"
                )
            try:
                constraints.append(item.to_domain())
            except (TypeError, ValueError) as exc:
                raise ScheduleInputCompositionError(
                    f"INVALID_PERSISTED_CONSTRAINT:{item.constraint_id}:{exc}"
                ) from exc

        activity_type_by_id = {item.id: item.activity_type for item in activities}
        for constraint in constraints:
            if (
                activity_type_by_id.get(constraint.activity_id)
                is ActivityType.LEVEL_OF_EFFORT
            ):
                raise ScheduleInputCompositionError(
                    "LEVEL_OF_EFFORT_CONSTRAINT_UNSUPPORTED:"
                    f"{constraint.activity_id}"
                )
            if (
                activity_type_by_id.get(constraint.activity_id)
                is ActivityType.WBS_SUMMARY
            ):
                # The same sentence of Help Ch.5, "Define activity types", printed page 6
                # of 68 (PDF page 200): "You cannot apply constraints to Level of Effort
                # and WBS Summary activities." p6_constraint_api refuses the write for
                # both types already; this is the snapshot-side net, which is what keeps a
                # summary row persisted before that rule from rolling up a date the
                # reference product says cannot exist.
                raise ScheduleInputCompositionError(
                    "WBS_SUMMARY_CONSTRAINT_UNSUPPORTED:"
                    f"{constraint.activity_id}"
                )

        known_calendar_assignments: dict[str, ActivityCalendarAssignment] = {}
        for assignment in activity_calendar_assignments:
            if assignment.scope != scope:
                raise ScheduleInputCompositionError(
                    f"ACTIVITY_CALENDAR_ASSIGNMENT_SCOPE_MISMATCH:{assignment.activity_id}"
                )
            if assignment.activity_id not in activity_ids:
                raise ScheduleInputCompositionError(
                    f"ACTIVITY_CALENDAR_ASSIGNMENT_UNKNOWN_ACTIVITY:{assignment.activity_id}"
                )
            if assignment.activity_id in known_calendar_assignments:
                raise ScheduleInputCompositionError(
                    f"DUPLICATE_ACTIVITY_CALENDAR_ASSIGNMENT:{assignment.activity_id}"
                )
            reference = self._load_calendar_reference(
                scope, assignment.calendar_id, assignment.calendar_version,
            )
            if reference == project_calendar:
                # Explicitly preserve an explicit assignment even if it is the project calendar.
                known_calendar_assignments[assignment.activity_id] = ActivityCalendarAssignment(
                    assignment.activity_id, reference
                )
            else:
                known_calendar_assignments[assignment.activity_id] = ActivityCalendarAssignment(
                    assignment.activity_id, reference
                )

        # Resource Dependent activities follow their driving resource calendar,
        # pinned to the exact master version used to derive the duration.
        for activity_id, derived in resource_dependent_durations.items():
            reference = self._load_calendar_reference(
                scope, derived.calendar_id, derived.calendar_version,
                expected_kind="working-day",
            )
            known_calendar_assignments[activity_id] = ActivityCalendarAssignment(
                activity_id, reference
            )

        relationship_lag_calendar_items: list[RelationshipLagCalendarAssignment] = []
        for assignment in sorted(
            relationship_lag_assignments, key=lambda item: item.relationship_id
        ):
            assignment.validate()
            if assignment.scope != scope:
                raise ScheduleInputCompositionError(
                    f"RELATIONSHIP_LAG_ASSIGNMENT_SCOPE_MISMATCH:{assignment.relationship_id}"
                )
            relationship = relationship_records_by_id.get(assignment.relationship_id)
            if relationship is None:
                raise ScheduleInputCompositionError(
                    f"RELATIONSHIP_LAG_ASSIGNMENT_UNKNOWN_RELATIONSHIP:{assignment.relationship_id}"
                )
            lag_calendar = None
            if assignment.calendar_id is not None:
                if assignment.calendar_version is None:
                    raise ScheduleInputCompositionError(
                        f"RELATIONSHIP_LAG_CALENDAR_VERSION_REQUIRED:{assignment.relationship_id}"
                    )
                lag_calendar = self._load_calendar_reference(
                    scope,
                    assignment.calendar_id,
                    assignment.calendar_version,
                    expected_kind=(
                        "working-day"
                        if project_settings.mode is AuthoritativeScheduleMode.DATE_BASED
                        else "working-time"
                    ),
                )
            try:
                relationship_lag_calendar_items.append(
                    RelationshipLagCalendarAssignment(
                        relationship_id=assignment.relationship_id,
                        predecessor_id=relationship.predecessor_id,
                        successor_id=relationship.successor_id,
                        option=assignment.option,
                        calendar=lag_calendar,
                    )
                )
            except (TypeError, ValueError) as exc:
                raise ScheduleInputCompositionError(
                    f"INVALID_RELATIONSHIP_LAG_ASSIGNMENT:{assignment.relationship_id}:{exc}"
                ) from exc

        return AuthoritativeScheduleInput(
            snapshot_id=snapshot_id,
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            project_revision=scope.project_revision,
            mode=project_settings.mode,
            project_calendar=project_calendar,
            activities=tuple(activities),
            relationships=tuple(relationships),
            activity_calendar_assignments=tuple(
                known_calendar_assignments[key] for key in sorted(known_calendar_assignments)
            ),
            relationship_lag_calendar_assignments=tuple(relationship_lag_calendar_items),
            resource_dependent_assignment_facts=tuple(
                sorted(
                    resource_dependent_assignment_facts,
                    key=lambda fact: fact.assignment_id,
                )
            ),
            constraints=tuple(constraints),
            schedule_options=project_settings.schedule_options,
            project_start=project_settings.project_start,
            project_finish=project_settings.project_finish,
            project_leveling_priority=project_settings.project_leveling_priority,
        )


__all__ = [
    "AuthoritativeScheduleInputComposer",
    "ScheduleInputCompositionError",
]
