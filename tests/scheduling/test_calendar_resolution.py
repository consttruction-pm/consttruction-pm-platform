from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from construction_pm.scheduling.activity import Activity
from construction_pm.scheduling.authoritative_schedule import (
    ActivityCalendarAssignment,
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
    RelationshipLagCalendarAssignment,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
    Continuous24HourResolver,
    RelationshipLagCalendar,
)
from construction_pm.scheduling.calendar_resolution import (
    resolve_authoritative_activity_calendars,
    resolve_relationship_lag_calendar,
    resolve_relationship_lag_resolvers,
)
from construction_pm.scheduling.relationships import Relationship, RelationshipType
from construction_pm.scheduling.schedule import schedule
from construction_pm.scheduling.schedule_options import CriticalActivityPathType, ScheduleOptions, StartToStartLagCalculationType


def _snapshot(option):
    project = CalendarReference("project", "1")
    predecessor = CalendarReference("pred", "1")
    successor = CalendarReference("succ", "1")
    return AuthoritativeScheduleInput(
        snapshot_id="snap-1",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision=1,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=project,
        activities=(Activity("A", 1), Activity("B", 1)),
        relationships=(Relationship("A", "B", RelationshipType.FS, lag=1),),
        activity_calendar_assignments=(
            ActivityCalendarAssignment("A", predecessor),
            ActivityCalendarAssignment("B", successor),
        ),
        schedule_options=ScheduleOptions(relationship_lag_calendar=option),
        project_start=date(2026, 9, 21),
    )


def test_relationship_lag_calendar_selects_each_authoritative_calendar():
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    predecessor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    successor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 23)}))
    )
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": successor_resolver,
        }
    )
    expected = {
        RelationshipLagCalendar.PROJECT_DEFAULT: project_resolver,
        RelationshipLagCalendar.PREDECESSOR: predecessor_resolver,
        RelationshipLagCalendar.SUCCESSOR: successor_resolver,
    }
    for option, expected_resolver in expected.items():
        actual = resolve_relationship_lag_calendar(
            _snapshot(option), registry, "A", "B", option
        )
        assert actual is expected_resolver


def test_precomputed_activity_calendars_produce_identical_resolution():
    snapshot = _snapshot(RelationshipLagCalendar.PREDECESSOR)
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": WorkingTimeResolver(WorkingCalendar()),
            "pred@1": WorkingTimeResolver(
                WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
            ),
            "succ@1": WorkingTimeResolver(
                WorkingCalendar(holidays=frozenset({date(2026, 9, 23)}))
            ),
        }
    )
    calendars = resolve_authoritative_activity_calendars(snapshot, registry)

    without_cache = resolve_relationship_lag_calendar(
        snapshot, registry, "A", "B", RelationshipLagCalendar.PREDECESSOR
    )
    with_cache = resolve_relationship_lag_calendar(
        snapshot,
        registry,
        "A",
        "B",
        RelationshipLagCalendar.PREDECESSOR,
        calendars=calendars,
    )
    assert without_cache is with_cache
    assert with_cache is registry.resolve(
        CalendarReference("pred", "1")
    )


def test_relationship_lag_calendar_24_hour_returns_continuous_resolver():
    snapshot = _snapshot(RelationshipLagCalendar.TWENTY_FOUR_HOUR)
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": WorkingTimeResolver(WorkingCalendar()),
            "pred@1": WorkingTimeResolver(WorkingCalendar()),
            "succ@1": WorkingTimeResolver(WorkingCalendar()),
        }
    )
    resolver = resolve_relationship_lag_calendar(
        snapshot,
        registry,
        "A",
        "B",
        snapshot.schedule_options.relationship_lag_calendar,
    )
    assert resolver.__class__.__name__ == "Continuous24HourResolver"


def test_continuous_24_hour_resolver_supports_day_arithmetic_contract():
    resolver = Continuous24HourResolver()
    start = date(2026, 9, 21)
    assert resolver.normalize_start(start) == start
    assert resolver.next_working_day(start) == date(2026, 9, 22)
    assert resolver.previous_working_day(date(2026, 9, 22)) == start
    assert resolver.add_working_duration(start, 2) == date(2026, 9, 22)
    assert resolver.subtract_working_duration(date(2026, 9, 22), 2) == start
    assert resolver.calculate_duration(start, date(2026, 9, 23)) == 3


def test_relationship_lag_resolver_map_is_keyed_by_relationship():
    snapshot = _snapshot(RelationshipLagCalendar.PREDECESSOR)
    predecessor_resolver = WorkingTimeResolver(WorkingCalendar())
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": WorkingTimeResolver(WorkingCalendar()),
            "pred@1": predecessor_resolver,
            "succ@1": WorkingTimeResolver(WorkingCalendar()),
        }
    )
    result = resolve_relationship_lag_resolvers(snapshot, registry)
    assert tuple(result) == (("A", "B"),)
    assert result[("A", "B")] is predecessor_resolver


def test_relationship_lag_calendar_fails_if_authoritative_calendar_is_missing():
    snapshot = _snapshot(RelationshipLagCalendar.PREDECESSOR)
    registry = CalendarResolverRegistry(
        day_resolvers={"project@1": WorkingTimeResolver(WorkingCalendar())}
    )
    with pytest.raises(KeyError, match="calendar not registered: pred@1"):
        resolve_relationship_lag_resolvers(snapshot, registry)


def test_authoritative_lag_resolver_map_changes_cpm_relationship_lag():
    snapshot = _snapshot(RelationshipLagCalendar.PREDECESSOR)
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    predecessor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": WorkingTimeResolver(WorkingCalendar()),
        }
    )
    result = schedule(
        snapshot.activities,
        snapshot.relationships,
        snapshot.project_start,
        project_resolver,
        options=snapshot.schedule_options,
        relationship_lag_resolvers=resolve_relationship_lag_resolvers(snapshot, registry),
    )
    assert result.early_activities["A"].start == date(2026, 9, 21)
    assert result.early_activities["B"].start == date(2026, 9, 24)


def test_ss_out_of_sequence_uses_selected_lag_calendar():
    project = CalendarReference("project", "1")
    predecessor = CalendarReference("pred", "1")
    successor = CalendarReference("succ", "1")
    snapshot = AuthoritativeScheduleInput(
        snapshot_id="snap-ss",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision=1,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=project,
        activities=(Activity("A", 1, actual_start=date(2026, 9, 22)), Activity("B", 1)),
        relationships=(Relationship("A", "B", RelationshipType.SS, lag=1),),
        activity_calendar_assignments=(
            ActivityCalendarAssignment("A", predecessor),
            ActivityCalendarAssignment("B", successor),
        ),
        schedule_options=ScheduleOptions(
            relationship_lag_calendar=RelationshipLagCalendar.PREDECESSOR,
            start_to_start_lag_calculation_type=StartToStartLagCalculationType.ACTUAL_START,
        ),
        project_start=date(2026, 9, 21),
    )
    snapshot = replace(snapshot, schedule_options=replace(
        snapshot.schedule_options,
        relationship_lag_calendar=RelationshipLagCalendar.PREDECESSOR,
        start_to_start_lag_calculation_type=StartToStartLagCalculationType.ACTUAL_START,
        data_date=date(2026, 9, 22),
    ))
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    predecessor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 23)}))
    )
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": WorkingTimeResolver(WorkingCalendar()),
        }
    )
    result = schedule(
        snapshot.activities,
        snapshot.relationships,
        snapshot.project_start,
        project_resolver,
        options=snapshot.schedule_options,
        relationship_lag_resolvers=resolve_relationship_lag_resolvers(snapshot, registry),
    )
    assert result.early_activities["B"].start == date(2026, 9, 24)


@pytest.mark.parametrize("relationship_type", list(RelationshipType))
def test_relationship_lag_calendar_matrix_executes_forward_and_backward(relationship_type):
    project = CalendarReference("project", "1")
    predecessor = CalendarReference("pred", "1")
    successor = CalendarReference("succ", "1")
    predecessor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    successor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 23)}))
    )
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": successor_resolver,
        }
    )
    for option in RelationshipLagCalendar:
        snapshot = AuthoritativeScheduleInput(
            snapshot_id=f"matrix-{relationship_type.value}-{option.value}",
            tenant_id="tenant-1",
            project_id="project-1",
            project_revision=1,
            mode=AuthoritativeScheduleMode.DATE_BASED,
            project_calendar=project,
            activities=(Activity("A", 1), Activity("B", 1)),
            relationships=(Relationship("A", "B", relationship_type, lag=1),),
            activity_calendar_assignments=(
                ActivityCalendarAssignment("A", predecessor),
                ActivityCalendarAssignment("B", successor),
            ),
            schedule_options=ScheduleOptions(relationship_lag_calendar=option),
            project_start=date(2026, 9, 21),
        )
        result = schedule(
            snapshot.activities,
            snapshot.relationships,
            snapshot.project_start,
            project_resolver,
            options=snapshot.schedule_options,
            relationship_lag_resolvers=resolve_relationship_lag_resolvers(snapshot, registry),
        )
        assert result.early_activities is not None
        assert result.late_activities is not None
        assert result.early_activities["A"].start <= result.early_activities["B"].finish
        repeat = schedule(
            snapshot.activities,
            snapshot.relationships,
            snapshot.project_start,
            project_resolver,
            options=snapshot.schedule_options,
            relationship_lag_resolvers=resolve_relationship_lag_resolvers(snapshot, registry),
        )
        assert result.early_activities == repeat.early_activities
        assert result.late_activities == repeat.late_activities


def test_backward_sf_uses_selected_relationship_lag_calendar():
    from construction_pm.scheduling.forward_pass import ScheduledActivity
    from construction_pm.scheduling.schedule import _latest_predecessor_start

    project_resolver = WorkingTimeResolver(WorkingCalendar())
    lag_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    successor = ScheduledActivity("B", date(2026, 9, 24), date(2026, 9, 24), 1)
    relationship = Relationship("A", "B", RelationshipType.SF, lag=1)
    actual = _latest_predecessor_start(
        relationship, successor, 1, project_resolver, lag_resolver
    )
    assert actual == date(2026, 9, 21)


def test_backward_relationship_validation_uses_selected_lag_calendar():
    project = CalendarReference("project", "1")
    predecessor = CalendarReference("pred", "1")
    successor = CalendarReference("succ", "1")
    snapshot = AuthoritativeScheduleInput(
        snapshot_id="snap-sf-validation",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision=1,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=project,
        activities=(Activity("A", 1), Activity("B", 1)),
        relationships=(Relationship("A", "B", RelationshipType.SF, lag=1),),
        activity_calendar_assignments=(
            ActivityCalendarAssignment("A", predecessor),
            ActivityCalendarAssignment("B", successor),
        ),
        schedule_options=ScheduleOptions(
            relationship_lag_calendar=RelationshipLagCalendar.PREDECESSOR,
        ),
        project_start=date(2026, 9, 21),
    )
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    predecessor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": WorkingTimeResolver(WorkingCalendar()),
        }
    )
    result = schedule(
        snapshot.activities,
        snapshot.relationships,
        snapshot.project_start,
        project_resolver,
        options=snapshot.schedule_options,
        relationship_lag_resolvers=resolve_relationship_lag_resolvers(snapshot, registry),
    )
    assert result.late_activities["A"].start == date(2026, 9, 18)


def test_free_float_uses_selected_relationship_lag_calendar():
    from construction_pm.scheduling.forward_pass import ScheduledActivity
    from construction_pm.scheduling.schedule import _free_float

    project_resolver = WorkingTimeResolver(WorkingCalendar())
    lag_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    relationship = Relationship("A", "B", RelationshipType.SS, lag=1)
    activity = Activity("A", 1)
    predecessor = ScheduledActivity("A", date(2026, 9, 21), date(2026, 9, 21), 1)
    successor = ScheduledActivity("B", date(2026, 9, 23), date(2026, 9, 23), 1)
    assert _free_float(
        activity,
        predecessor,
        [relationship],
        {"A": predecessor, "B": successor},
        project_resolver,
        {("A", "B"): lag_resolver},
    ) == 1


def test_longest_path_driving_uses_selected_lag_calendar():
    project = CalendarReference("project", "1")
    predecessor = CalendarReference("pred", "1")
    successor = CalendarReference("succ", "1")
    snapshot = AuthoritativeScheduleInput(
        snapshot_id="snap-longest",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision=1,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=project,
        activities=(Activity("A", 1), Activity("B", 1)),
        relationships=(Relationship("A", "B", RelationshipType.SF, lag=1),),
        activity_calendar_assignments=(
            ActivityCalendarAssignment("A", predecessor),
            ActivityCalendarAssignment("B", successor),
        ),
        schedule_options=ScheduleOptions(
            relationship_lag_calendar=RelationshipLagCalendar.PREDECESSOR,
        ),
        project_start=date(2026, 9, 21),
    )
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    predecessor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": WorkingTimeResolver(WorkingCalendar()),
        }
    )
    options = replace(
        snapshot.schedule_options,
        critical_activity_path_type=CriticalActivityPathType.LONGEST_PATH,
    )
    result = schedule(
        snapshot.activities,
        snapshot.relationships,
        snapshot.project_start,
        project_resolver,
        options=options,
        relationship_lag_resolvers=resolve_relationship_lag_resolvers(snapshot, registry),
    )
    assert result.floats["A"].critical is True


def test_resolved_activity_calendars_maps_are_immutable():
    from construction_pm.scheduling.calendar_resolution import (
        resolve_authoritative_activity_calendars,
    )

    snapshot = _snapshot(RelationshipLagCalendar.PROJECT_DEFAULT)
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    predecessor_resolver = WorkingTimeResolver(WorkingCalendar())
    successor_resolver = WorkingTimeResolver(WorkingCalendar())
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": successor_resolver,
        }
    )

    resolved = resolve_authoritative_activity_calendars(snapshot, registry)

    with pytest.raises(TypeError):
        resolved.activities["A"] = project_resolver
    with pytest.raises(TypeError):
        resolved.references["A"] = snapshot.project_calendar
    assert resolved.for_activity("A") is predecessor_resolver
    assert resolved.reference_for("A") == CalendarReference("pred", "1")


def test_registry_applies_local_over_inherited_exception_to_date_resolver():
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import (
        CalendarException,
        CalendarExceptionType,
    )

    target = date(2026, 9, 22)
    reference = CalendarReference("project", "1")
    base = WorkingTimeResolver(WorkingCalendar())
    registry = CalendarResolverRegistry(
        day_resolvers={"project@1": base},
        exception_layers={
            "project@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.TOTAL_WORK_HOURS,
                        total_work_hours=Decimal("4"),
                    ),
                ),
                inherited=(CalendarException(target, CalendarExceptionType.NONWORK),),
            )
        },
    )

    resolved = registry.resolve(reference)
    assert resolved is not base
    assert resolved.is_working_day(target) is True
    assert resolved.is_working_day(date(2026, 9, 23)) is True
    assert resolved.add_working_duration(target, 2) == date(2026, 9, 23)


def test_registry_applies_inherited_nonwork_and_local_reset_to_date_resolver():
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import (
        CalendarException,
        CalendarExceptionType,
    )

    target = date(2026, 9, 22)
    reference = CalendarReference("project", "1")
    registry = CalendarResolverRegistry(
        day_resolvers={"project@1": WorkingTimeResolver(WorkingCalendar())},
        exception_layers={
            "project@1": CalendarExceptionLayers(
                local=(CalendarException(target, CalendarExceptionType.RESET_TO_STANDARD),),
                inherited=(CalendarException(target, CalendarExceptionType.NONWORK),),
            )
        },
    )

    resolved = registry.resolve(reference)
    assert resolved.is_working_day(target) is True


def test_registry_time_resolver_applies_detailed_and_total_hour_overrides():
    from datetime import time
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import (
        CalendarException,
        CalendarExceptionType,
    )
    from construction_pm.scheduling.time_calendar import (
        TimeAwareWorkingTimeResolver,
        WorkingTimeCalendar,
    )

    target = date(2026, 9, 22)
    reference = CalendarReference("site", "1", "working-time")
    base = TimeAwareWorkingTimeResolver(
        WorkingTimeCalendar(
            daily_intervals={
                1: ((time(8, 0), time(12, 0)), (time(13, 0), time(17, 0))),
            }
        )
    )
    registry = CalendarResolverRegistry(
        time_resolvers={"site@1": base},
        exception_layers={
            "site@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.DETAILED_WORK_HOURS,
                        intervals=((time(8, 0), time(10, 0)), (time(14, 0), time(16, 0))),
                    ),
                )
            )
        },
    )

    resolved = registry.resolve(reference)
    assert resolved is not base
    assert resolved.calendar.intervals_for(target) == (
        (time(8, 0), time(10, 0)),
        (time(14, 0), time(16, 0)),
    )
    assert resolved.calculate_working_hours(
        datetime(2026, 9, 22, 8, 0),
        datetime(2026, 9, 22, 16, 0),
    ) == Decimal("4")


def test_registry_time_resolver_materializes_total_hours_without_changing_standard_arithmetic():
    from datetime import time
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import (
        CalendarException,
        CalendarExceptionType,
    )
    from construction_pm.scheduling.time_calendar import (
        TimeAwareWorkingTimeResolver,
        WorkingTimeCalendar,
    )

    target = date(2026, 9, 22)
    reference = CalendarReference("site-total", "1", "working-time")
    base = TimeAwareWorkingTimeResolver(
        WorkingTimeCalendar(
            daily_intervals={
                1: ((time(8, 0), time(12, 0)), (time(13, 0), time(17, 0))),
            }
        )
    )
    registry = CalendarResolverRegistry(
        time_resolvers={"site-total@1": base},
        exception_layers={
            "site-total@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.TOTAL_WORK_HOURS,
                        total_work_hours=Decimal("6"),
                    ),
                )
            )
        },
    )

    resolved = registry.resolve(reference)
    assert resolved.calendar.intervals_for(target) == (
        (time(8, 0), time(12, 0)),
        (time(13, 0), time(15, 0)),
    )


def test_registry_without_exception_layers_preserves_resolver_identity():
    base = WorkingTimeResolver(WorkingCalendar())
    registry = CalendarResolverRegistry(day_resolvers={"project@1": base})
    assert registry.resolve(CalendarReference("project", "1")) is base


def test_registry_exception_overlay_preserves_jalali_input_as_gregorian_arithmetic():
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import (
        CalendarException,
        CalendarExceptionType,
    )
    from construction_pm.scheduling.calendar_system import CalendarSystem, JalaliDate

    target = JalaliDate(1405, 1, 1)
    reference = CalendarReference(
        "jalali-project",
        "1",
        system=CalendarSystem.JALALI,
    )
    base = WorkingTimeResolver(
        WorkingCalendar.from_calendar_dates(
            system=CalendarSystem.JALALI,
            holidays=(),
        )
    )
    registry = CalendarResolverRegistry(
        day_resolvers={"jalali-project@1": base},
        exception_layers={
            "jalali-project@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.NONWORK,
                        calendar_system=CalendarSystem.JALALI,
                    ),
                )
            )
        },
    )

    resolved = registry.resolve(reference)
    assert resolved.is_working_day(target) is False
    assert resolved.is_working_day(target.to_gregorian()) is False


def test_inherited_global_nonwork_is_overridden_by_project_reset_to_standard():
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import CalendarException, CalendarExceptionType

    target = date(2026, 9, 22)
    global_ref = CalendarReference("GLOBAL", "1")
    project_ref = CalendarReference("PROJECT", "1")
    registry = CalendarResolverRegistry(
        day_resolvers={
            "GLOBAL@1": WorkingTimeResolver(WorkingCalendar()),
            "PROJECT@1": WorkingTimeResolver(WorkingCalendar()),
        },
        exception_layers={
            "GLOBAL@1": CalendarExceptionLayers(
                local=(CalendarException(target, CalendarExceptionType.NONWORK),)
            ),
            "PROJECT@1": CalendarExceptionLayers(
                local=(CalendarException(target, CalendarExceptionType.RESET_TO_STANDARD),)
            ),
        },
        base_calendar_references={"PROJECT@1": global_ref},
    )

    assert registry.resolve(project_ref).is_working_day(target) is True
    assert registry.resolve(global_ref).is_working_day(target) is False


def test_project_total_hours_override_takes_precedence_over_inherited_global_detailed_hours():
    from datetime import time
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import CalendarException, CalendarExceptionType
    from construction_pm.scheduling.time_calendar import TimeAwareWorkingTimeResolver, WorkingTimeCalendar

    target = date(2026, 9, 22)
    global_ref = CalendarReference("GLOBAL-TIME", "1", "working-time")
    project_ref = CalendarReference("PROJECT-TIME", "1", "working-time")
    standard = WorkingTimeCalendar(
        daily_intervals={1: ((time(8, 0), time(12, 0)), (time(13, 0), time(17, 0)))}
    )
    registry = CalendarResolverRegistry(
        time_resolvers={
            "GLOBAL-TIME@1": TimeAwareWorkingTimeResolver(standard),
            "PROJECT-TIME@1": TimeAwareWorkingTimeResolver(standard),
        },
        exception_layers={
            "GLOBAL-TIME@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.DETAILED_WORK_HOURS,
                        intervals=((time(9, 0), time(12, 0)), (time(13, 0), time(16, 0))),
                    ),
                )
            ),
            "PROJECT-TIME@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.TOTAL_WORK_HOURS,
                        total_work_hours=Decimal("6"),
                    ),
                )
            ),
        },
        base_calendar_references={"PROJECT-TIME@1": global_ref},
    )

    resolved = registry.resolve(project_ref)
    assert resolved.calendar.intervals_for(target) == (
        (time(8, 0), time(12, 0)),
        (time(13, 0), time(15, 0)),
    )


def test_resource_local_exception_overrides_project_exception_and_global_base():
    from datetime import time
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import CalendarException, CalendarExceptionType
    from construction_pm.scheduling.time_calendar import TimeAwareWorkingTimeResolver, WorkingTimeCalendar

    target = date(2026, 9, 22)
    global_ref = CalendarReference("GLOBAL-RESOURCE", "1", "working-time")
    project_ref = CalendarReference("PROJECT-RESOURCE", "1", "working-time")
    resource_ref = CalendarReference("RESOURCE-1", "1", "working-time")
    standard = WorkingTimeCalendar(
        daily_intervals={1: ((time(8, 0), time(12, 0)), (time(13, 0), time(17, 0)))}
    )
    registry = CalendarResolverRegistry(
        time_resolvers={
            "GLOBAL-RESOURCE@1": TimeAwareWorkingTimeResolver(standard),
            "PROJECT-RESOURCE@1": TimeAwareWorkingTimeResolver(standard),
            "RESOURCE-1@1": TimeAwareWorkingTimeResolver(standard),
        },
        exception_layers={
            "GLOBAL-RESOURCE@1": CalendarExceptionLayers(
                local=(CalendarException(target, CalendarExceptionType.NONWORK),)
            ),
            "PROJECT-RESOURCE@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.TOTAL_WORK_HOURS,
                        total_work_hours=Decimal("4"),
                    ),
                )
            ),
            "RESOURCE-1@1": CalendarExceptionLayers(
                local=(
                    CalendarException(
                        target,
                        CalendarExceptionType.DETAILED_WORK_HOURS,
                        intervals=((time(8, 0), time(10, 0)), (time(14, 0), time(16, 0))),
                    ),
                )
            ),
        },
        base_calendar_references={
            "PROJECT-RESOURCE@1": global_ref,
            "RESOURCE-1@1": project_ref,
        },
    )

    resource = registry.resolve(resource_ref)
    assert resource.calendar.intervals_for(target) == (
        (time(8, 0), time(10, 0)),
        (time(14, 0), time(16, 0)),
    )
    assert registry.resolve(project_ref).calendar.intervals_for(target)
    assert registry.resolve(global_ref).calendar.intervals_for(target) == ()


def test_version_pinned_calendar_inheritance_does_not_change_historical_resolution():
    from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
    from construction_pm.scheduling.calendar_exceptions import CalendarException, CalendarExceptionType

    target = date(2026, 9, 22)
    global_v1 = CalendarReference("GLOBAL-VERSIONED", "1")
    global_v2 = CalendarReference("GLOBAL-VERSIONED", "2")
    project_v1 = CalendarReference("PROJECT-VERSIONED", "1")
    project_v2 = CalendarReference("PROJECT-VERSIONED", "2")
    standard = WorkingCalendar()
    registry = CalendarResolverRegistry(
        day_resolvers={
            "GLOBAL-VERSIONED@1": WorkingTimeResolver(standard),
            "GLOBAL-VERSIONED@2": WorkingTimeResolver(standard),
            "PROJECT-VERSIONED@1": WorkingTimeResolver(standard),
            "PROJECT-VERSIONED@2": WorkingTimeResolver(standard),
        },
        exception_layers={
            "GLOBAL-VERSIONED@1": CalendarExceptionLayers(
                local=(CalendarException(target, CalendarExceptionType.NONWORK),)
            ),
        },
        base_calendar_references={
            "PROJECT-VERSIONED@1": global_v1,
            "PROJECT-VERSIONED@2": global_v2,
        },
    )

    historical = registry.resolve(project_v1)
    revised = registry.resolve(project_v2)
    assert historical.is_working_day(target) is False
    assert revised.is_working_day(target) is True
    assert registry.resolve(project_v1).is_working_day(target) is False


def test_calendar_inheritance_cycle_fails_fast():
    ref_a = CalendarReference("CYCLE-A", "1")
    ref_b = CalendarReference("CYCLE-B", "1")
    registry = CalendarResolverRegistry(
        day_resolvers={
            "CYCLE-A@1": WorkingTimeResolver(WorkingCalendar()),
            "CYCLE-B@1": WorkingTimeResolver(WorkingCalendar()),
        },
        base_calendar_references={
            "CYCLE-A@1": ref_b,
            "CYCLE-B@1": ref_a,
        },
    )

    with pytest.raises(ValueError, match="CALENDAR_INHERITANCE_CYCLE"):
        registry.resolve(ref_a)


def test_persisted_relationship_lag_assignment_overrides_project_default():
    snapshot = replace(
        _snapshot(RelationshipLagCalendar.SUCCESSOR),
        relationship_lag_calendar_assignments=(
            RelationshipLagCalendarAssignment(
                relationship_id="REL-A-B",
                predecessor_id="A",
                successor_id="B",
                option=RelationshipLagCalendar.PREDECESSOR,
            ),
        ),
    )
    project_resolver = WorkingTimeResolver(WorkingCalendar())
    predecessor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 22)}))
    )
    successor_resolver = WorkingTimeResolver(
        WorkingCalendar(holidays=frozenset({date(2026, 9, 23)}))
    )
    registry = CalendarResolverRegistry(
        day_resolvers={
            "project@1": project_resolver,
            "pred@1": predecessor_resolver,
            "succ@1": successor_resolver,
        }
    )

    resolvers = resolve_relationship_lag_resolvers(snapshot, registry)
    assert resolvers[("A", "B")] is predecessor_resolver

    result = schedule(
        snapshot.activities,
        snapshot.relationships,
        snapshot.project_start,
        project_resolver,
        options=snapshot.schedule_options,
        relationship_lag_resolvers=resolvers,
    )
    assert result.early_activities["B"].start == date(2026, 9, 24)


def _lag_snapshot(option=None):
    """A and B on different calendars, with a successor holiday inside the lag.

    Help v26 (engineering-v26 pages.txt:32043-32048, printed p. 78 of 187) makes the unselected field mean the Successor Activity Calendar, so the
    successor calendar's Wednesday has to sit inside the 3-working-day lag for the
    unselected field and an explicit Project Default to disagree by a day.
    """
    project = CalendarReference("project", "1")
    predecessor = CalendarReference("pred", "1")
    successor = CalendarReference("succ", "1")
    options = (
        ScheduleOptions()
        if option is None
        else ScheduleOptions(relationship_lag_calendar=option)
    )
    return AuthoritativeScheduleInput(
        snapshot_id="snap-lag-default",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision=1,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=project,
        activities=(Activity("A", 1), Activity("B", 1)),
        relationships=(Relationship("A", "B", RelationshipType.FS, lag=3),),
        activity_calendar_assignments=(
            ActivityCalendarAssignment("A", predecessor),
            ActivityCalendarAssignment("B", successor),
        ),
        schedule_options=options,
        project_start=date(2026, 9, 21),
    )


def _lag_registry():
    return CalendarResolverRegistry(
        day_resolvers={
            "project@1": WorkingTimeResolver(WorkingCalendar()),
            "pred@1": WorkingTimeResolver(WorkingCalendar()),
            "succ@1": WorkingTimeResolver(
                WorkingCalendar(holidays=frozenset({date(2026, 9, 23)}))
            ),
        }
    )


def test_unselected_lag_calendar_resolves_to_the_successor_activity_calendar():
    registry = _lag_registry()
    resolved = resolve_relationship_lag_resolvers(_lag_snapshot(), registry)
    assert resolved[("A", "B")] is registry.resolve(CalendarReference("succ", "1"))
    assert resolved[("A", "B")] is not registry.resolve(CalendarReference("project", "1"))


def test_unselected_lag_calendar_changes_the_published_successor_start():
    """Numeric witness that the default is a behaviour, not a label.

    Measured on this tree: A works Mon 2026-09-21 for one day on the predecessor
    calendar, B works on the successor calendar that loses Wed 2026-09-23, and the
    FS lag is three working days. Only Successor-based lag conversion skips that
    Wednesday twice over, which is exactly Help's unselected meaning.
    """

    def successor_start(snapshot):
        return schedule(
            snapshot.activities,
            snapshot.relationships,
            snapshot.project_start,
            WorkingTimeResolver(WorkingCalendar()),
            options=snapshot.schedule_options,
            relationship_lag_resolvers=resolve_relationship_lag_resolvers(
                snapshot, _lag_registry()
            ),
        ).early_activities["B"].start

    assert successor_start(_lag_snapshot()) == date(2026, 9, 28)
    assert (
        successor_start(_lag_snapshot(RelationshipLagCalendar.SUCCESSOR))
        == date(2026, 9, 28)
    )
    assert (
        successor_start(_lag_snapshot(RelationshipLagCalendar.PROJECT_DEFAULT))
        == date(2026, 9, 25)
    )
    assert (
        successor_start(_lag_snapshot(RelationshipLagCalendar.PREDECESSOR))
        == date(2026, 9, 25)
    )
    assert (
        successor_start(_lag_snapshot(RelationshipLagCalendar.TWENTY_FOUR_HOUR))
        == date(2026, 9, 25)
    )
