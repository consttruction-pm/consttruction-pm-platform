from datetime import date

import pytest

from construction_pm.scheduling.calendar_context import RelationshipLagCalendar
from construction_pm.scheduling.schedule_options import (
    CriticalActivityPathType,
    OutOfSequenceScheduleType,
    PriorityListItem,
    PrioritySortOrder,
    ScheduleMode,
    ScheduleOptions,
    StartToStartLagCalculationType,
    TotalFloatCalculationType,
)


def test_relationship_lag_calendar_defaults_to_successor_per_help_v26():
    """Help v26 (engineering-v26 pages.txt:32043-32048, printed p. 78 of 187):
    "If you do not select a calendar, Successor Activity Calendar is used to
    calculate lag."  calendar_context.py:163 resolves PROJECT_DEFAULT to the project
    calendar, so an unselected field only means Successor when the shipped default
    *is* Successor. The day-based engine used to claim otherwise.
    """
    assert ScheduleOptions().relationship_lag_calendar is RelationshipLagCalendar.SUCCESSOR


@pytest.mark.parametrize("value", list(RelationshipLagCalendar))
def test_relationship_lag_calendar_accepts_all_p6_values(value):
    options = ScheduleOptions(relationship_lag_calendar=value)
    assert options.relationship_lag_calendar is value


def test_relationship_lag_calendar_rejects_untyped_value():
    with pytest.raises(ValueError, match="relationship_lag_calendar"):
        ScheduleOptions(relationship_lag_calendar="SUCCESSOR")


def test_schedule_options_canonical_data_date_remains_typed():
    options = ScheduleOptions(data_date=date(2026, 9, 30))
    assert options.data_date == date(2026, 9, 30)


def test_use_expected_finish_dates_is_typed_and_defaults_off():
    assert ScheduleOptions().use_expected_finish_dates is False
    assert ScheduleOptions(use_expected_finish_dates=True).use_expected_finish_dates is True


def test_use_expected_finish_dates_rejects_non_boolean_values():
    with pytest.raises(ValueError, match="use_expected_finish_dates"):
        ScheduleOptions(use_expected_finish_dates=1)


def test_out_of_sequence_option_is_typed_and_defaults_to_retained_logic():
    assert (
        ScheduleOptions().out_of_sequence_schedule_type
        is OutOfSequenceScheduleType.RETAINED_LOGIC
    )


def test_external_project_priority_limit_defaults_to_disabled_capability_sentinel():
    assert ScheduleOptions().external_project_priority_limit == 0


def test_external_project_priority_limit_accepts_typed_bounds():
    assert ScheduleOptions(external_project_priority_limit=0).external_project_priority_limit == 0
    assert ScheduleOptions(external_project_priority_limit=100).external_project_priority_limit == 100


def test_multi_project_and_resource_leveling_options_are_preserved():
    priority_items = (
        PriorityListItem("P1", PrioritySortOrder.ASCENDING),
        PriorityListItem("P2", PrioritySortOrder.DESCENDING),
    )
    options = ScheduleOptions(
        calculate_float_based_on_finish_date=True,
        ignore_other_project_relationships=True,
        include_external_res_ass=True,
        level_all_resources=True,
        level_within_float=True,
        over_allocation_percentage=12.5,
        resource_list=("R1", "R2"),
        priority_list=priority_items,
        external_project_priority_limit=7,
        preserve_scheduled_early_and_late_dates=True,
        min_float_to_preserve=3,
    )
    assert options.calculate_float_based_on_finish_date is True
    assert options.ignore_other_project_relationships is True
    assert options.include_external_res_ass is True
    assert options.level_all_resources is True
    assert options.level_within_float is True
    assert options.over_allocation_percentage == 12.5
    assert options.resource_list == ("R1", "R2")
    assert options.priority_list == priority_items
    assert options.external_project_priority_limit == 7
    assert options.preserve_scheduled_early_and_late_dates is True
    assert options.min_float_to_preserve == 3


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("calculate_float_based_on_finish_date", 1),
        ("ignore_other_project_relationships", 1),
        ("include_external_res_ass", 1),
        ("level_all_resources", 1),
        ("level_within_float", 1),
        ("preserve_scheduled_early_and_late_dates", 1),
    ],
)
def test_boolean_p6_options_reject_non_boolean_values(field, value):
    with pytest.raises(ValueError, match=field):
        ScheduleOptions(**{field: value})


def test_external_project_priority_limit_rejects_bool():
    with pytest.raises(ValueError, match="external_project_priority_limit"):
        ScheduleOptions(external_project_priority_limit=True)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("min_float_to_preserve", -1),
        ("external_project_priority_limit", -1),
        ("external_project_priority_limit", 101),
        ("over_allocation_percentage", -0.1),
        ("over_allocation_percentage", 100.1),
    ],
)
def test_numeric_p6_options_reject_invalid_ranges(field, value):
    with pytest.raises(ValueError, match=field):
        ScheduleOptions(**{field: value})


def test_resource_list_rejects_blank_values():
    with pytest.raises(ValueError, match="resource_list"):
        ScheduleOptions(resource_list=("R1", ""))



def test_recalculate_resource_costs_matches_p6_option_and_defaults_off():
    assert ScheduleOptions().recalculate_resource_costs is False
    assert ScheduleOptions(recalculate_resource_costs=True).recalculate_resource_costs is True


def test_recalculate_resource_costs_rejects_non_boolean_values():
    with pytest.raises(ValueError, match="recalculate_resource_costs"):
        ScheduleOptions(recalculate_resource_costs=1)


def test_resource_list_preserves_ids_that_contain_commas():
    options = ScheduleOptions(resource_list=("RESOURCE,ZONE", "R2"))
    assert options.resource_list == ("RESOURCE,ZONE", "R2")


@pytest.mark.parametrize("value", [(), ("R1", "R1"), ("R1", "   "), (" R1",), ("R1 ",), ("R1", 2)])
def test_resource_list_rejects_empty_duplicate_or_invalid_members(value):
    with pytest.raises(ValueError, match="resource_list"):
        ScheduleOptions(resource_list=value)


def test_only_the_lag_calendar_default_follows_help_v26():
    """One default moved; the rest of the option surface is untouched."""
    options = ScheduleOptions()
    assert options.mode is ScheduleMode.EARLIEST
    assert options.compute_total_float_type is TotalFloatCalculationType.START_FLOAT
    assert options.critical_activity_path_type is CriticalActivityPathType.CRITICAL_FLOAT
    assert options.out_of_sequence_schedule_type is OutOfSequenceScheduleType.RETAINED_LOGIC
    assert (
        options.start_to_start_lag_calculation_type is StartToStartLagCalculationType.EARLY_START
    )
    assert options.data_date is None


def test_an_explicit_project_default_choice_survives_the_flip():
    """Only the unselected field changed, so Help's four names stay addressable."""
    for value in RelationshipLagCalendar:
        assert ScheduleOptions(relationship_lag_calendar=value).relationship_lag_calendar is value
