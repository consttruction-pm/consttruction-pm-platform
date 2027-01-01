import pytest

from construction_pm.scheduling.project_relationships import (
    ExternalProjectRelationshipError,
    resolve_project_relationships,
)
from construction_pm.scheduling.relationships import Relationship


def test_ignore_other_project_relationships_keeps_only_internal_edges():
    internal = Relationship("A", "B")
    external = Relationship("B", "C")
    result = resolve_project_relationships(
        (internal, external),
        activity_project_ids={"A": "P1", "B": "P1", "C": "P2"},
        scheduled_project_id="P1",
        ignore_other_project_relationships=True,
    )
    assert result == (internal,)


def test_external_relationship_is_preserved_when_ignore_is_disabled():
    external = Relationship("B", "C")
    result = resolve_project_relationships(
        (external,),
        activity_project_ids={"B": "P1", "C": "P2"},
        scheduled_project_id="P1",
        ignore_other_project_relationships=False,
    )
    assert result == (external,)


def test_unrelated_project_relationship_is_not_injected_into_current_schedule():
    unrelated = Relationship("C", "D")
    result = resolve_project_relationships(
        (unrelated,),
        activity_project_ids={"C": "P2", "D": "P3"},
        scheduled_project_id="P1",
        ignore_other_project_relationships=False,
    )
    assert result == ()


def test_missing_project_membership_is_rejected_instead_of_guessed():
    with pytest.raises(
        ExternalProjectRelationshipError,
        match="MISSING_PROJECT_ID_FOR_RELATIONSHIP_ENDPOINT",
    ):
        resolve_project_relationships(
            (Relationship("A", "B"),),
            activity_project_ids={"A": "P1"},
            scheduled_project_id="P1",
            ignore_other_project_relationships=False,
        )


# "Ignore Other Project Relationships" is a Project Scheduling Options checkbox the product
# really shows (apps/web/src/schedule-cycle.ts:1109, en and fa) and really persists
# (src/construction_pm/http/project_lifecycle_routes.py:3884-3920, through
# parse_schedule_options_payload). Help G57535-02 ch.13 printed p. 4 of 18
# (docs/reference/help/engineering-v26/pages.txt:27364-27366) says relationships between
# activities in different projects exist and that scheduling works the same in either mode,
# so the checkbox is a routing instruction for the boundary that knows which activities the
# calculation owns -- never a CPM pass. Before this existed, turning it on stopped every
# calculation for that project: schedule() raised UnsupportedScheduleOptionError
# (src/construction_pm/scheduling/schedule.py:1019) on a flag the single-project graph had
# nothing to act on.

from datetime import date

from construction_pm.scheduling.activity import Activity
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.schedule import (
    ScheduleOptions,
    UnsupportedScheduleOptionError,
    schedule,
)
from construction_pm.scheduling.project_relationships import (
    resolve_ignore_other_project_relationships,
)


def _resolver():
    return WorkingTimeResolver(WorkingCalendar())


def test_the_disabled_flag_is_carried_through_untouched():
    options = ScheduleOptions()
    resolved, applied = resolve_ignore_other_project_relationships(
        options,
        activity_ids={"A", "B"},
        relationships=(Relationship("A", "B"),),
    )
    assert resolved is options
    assert applied is False


def test_no_options_is_no_decision():
    assert resolve_ignore_other_project_relationships(
        None, activity_ids={"A"}, relationships=()
    ) == (None, False)


def test_the_ignore_flag_is_resolved_where_project_ownership_is_known():
    options = ScheduleOptions(ignore_other_project_relationships=True)
    resolved, applied = resolve_ignore_other_project_relationships(
        options,
        activity_ids={"A", "B"},
        relationships=(Relationship("A", "B"),),
    )
    assert applied is True
    assert resolved.ignore_other_project_relationships is False
    # The stored setting keeps its own value; only the copy handed to the engine changes.
    assert options.ignore_other_project_relationships is True


def test_an_edge_that_leaves_the_snapshot_is_named_rather_than_quietly_dropped():
    with pytest.raises(
        ExternalProjectRelationshipError,
        match="OTHER_PROJECT_RELATIONSHIP_ENDPOINTS_OUTSIDE_SNAPSHOT:Z9->A",
    ):
        resolve_ignore_other_project_relationships(
            ScheduleOptions(ignore_other_project_relationships=True),
            activity_ids={"A", "B"},
            relationships=(Relationship("A", "B"), Relationship("Z9", "A")),
        )


def test_an_unsupported_options_object_is_refused_not_assumed():
    with pytest.raises(ExternalProjectRelationshipError, match="INVALID_SCHEDULE_OPTIONS"):
        resolve_ignore_other_project_relationships(
            {"ignore_other_project_relationships": True},
            activity_ids={"A"},
            relationships=(),
        )
    with pytest.raises(
        ExternalProjectRelationshipError,
        match="INVALID_ACTIVITY_ID_SET",
    ):
        resolve_ignore_other_project_relationships(
            ScheduleOptions(ignore_other_project_relationships=True),
            activity_ids=None,
            relationships=(),
        )
    mutated = ScheduleOptions()
    object.__setattr__(mutated, "ignore_other_project_relationships", 1)
    with pytest.raises(
        ExternalProjectRelationshipError,
        match="INVALID_IGNORE_OTHER_PROJECT_RELATIONSHIPS",
    ):
        resolve_ignore_other_project_relationships(
            mutated, activity_ids={"A"}, relationships=()
        )


def test_resolving_the_flag_changes_no_date_the_engine_computes():
    activities = [Activity("A", 2), Activity("B", 3)]
    relationships = [Relationship("A", "B")]
    resolved, applied = resolve_ignore_other_project_relationships(
        ScheduleOptions(ignore_other_project_relationships=True),
        activity_ids={activity.id for activity in activities},
        relationships=relationships,
    )
    assert applied is True
    honoured = schedule(
        activities, relationships, date(2027, 1, 3), _resolver(), options=resolved
    )
    plain = schedule(
        activities,
        relationships,
        date(2027, 1, 3),
        _resolver(),
        options=ScheduleOptions(),
    )
    assert {key: (item.start, item.finish) for key, item in honoured.activities.items()} == {
        key: (item.start, item.finish) for key, item in plain.activities.items()
    }
    assert honoured.floats == plain.floats


def test_the_engine_still_refuses_a_flag_it_cannot_act_on():
    # The boundary clears the flag; the engine keeps refusing it. Deleting that guard would let a
    # multi-project graph schedule as though the edges had been honoured, which is the silent
    # fallback this whole design exists to prevent.
    with pytest.raises(
        UnsupportedScheduleOptionError, match="ignore_other_project_relationships"
    ):
        schedule(
            [Activity("A", 1)],
            [],
            date(2027, 1, 3),
            _resolver(),
            options=ScheduleOptions(ignore_other_project_relationships=True),
        )
