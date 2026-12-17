"""Difference runs for a reflection: the Preview Changes to Project grid.

Every case here is asserted against the real SQLite stack — the same
repositories the preview runtime wires together — because the contract of this
module is that a difference run is *evidence* (CMP-01 §27, §167): the same input
must reproduce the same run, a run must never edit either side, and a saved run
must reopen as the rows that were captured then.

Authority: Help G57535-02 *Printing a reflection difference report* / *Preview
changes to be merged* (printed p.20-21 of 61, “The Preview Changes to Project dialog box
provides a print function that allows you to print a report that lists the differences
between the reflection and the source project.”), the *Preview Changes to Project dialog
box* reference (printed p.113 of 187, “Subject Area: Shows all changes made to the project
by table (activity, codes, documents, issues, etc).”) and its FAQ (printed p.25, “Why is
the Merge Reflection into Source Project disabled?”).
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import ActivityMaster
from construction_pm.backend_p0.models import BackendScope
from construction_pm.preview.storage import PREVIEW_TENANT_ID
from construction_pm.relationship_master_repository import RelationshipMaster
from construction_pm.scenario_api import ScenarioError
from construction_pm.scenario_diff import (
    CLASS_AMBIGUOUS,
    CLASS_CHANGED,
    CLASS_MOVED,
    CLASS_REMOVED,
    CLASS_RENAMED,
    COMPARED_DOMAINS,
    DIFF_SERVICE_VERSION,
    DOMAIN_ACTIVITIES,
    DOMAIN_MILESTONES,
    DOMAIN_PROJECT,
    DOMAIN_RELATIONSHIPS,
    DOMAIN_WBS,
    GROUP_BY_ACTIVITY,
    GROUP_BY_SUBJECT_AREA,
    HELP_STATUS_LABEL,
    NOT_COMPARED_DOMAINS,
    STATUS_ADDED,
    STATUS_DUPLICATE_RECORD,
    STATUS_NOT_IN_REFLECTION,
    STATUS_UPDATED,
    ScenarioDifferenceService,
)
from construction_pm.scenario_repository import (
    RUN_DIFFERENCE,
    ScenarioRecord,
    ScenarioRun,
    payload_digest,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import WBSMilestone

from test_scenario_service import NOW, SOURCE, Harness, _seed_source


@pytest.fixture
def stack() -> Harness:
    harness = Harness()
    try:
        yield harness
    finally:
        harness.close()


def _service(harness: Harness) -> ScenarioDifferenceService:
    return ScenarioDifferenceService(
        scenarios=harness.scenarios,
        lifecycle=harness.lifecycle,
        wbs=harness.repositories.wbs,
        activities=harness.repositories.activities,
        relationships=harness.repositories.relationships,
        clock=harness.clock,
        audit=harness.audit,
    )


def _prepared(harness: Harness) -> tuple[str, str, ScenarioDifferenceService]:
    """A signed-in author, a seeded source and a reflection of it."""

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    created = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())
    return session_id, created["scenario"]["project_id"], _service(harness)


def _rows(result: dict) -> list[dict]:
    return list(result["result"]["differences"])


def _row(result: dict, entity_id: str) -> dict:
    return next(item for item in _rows(result) if item["entity_id"] == entity_id)


def _field(row: dict, name: str) -> dict:
    return next(item for item in row["fields"] if item["field"] == name)


def _bump_activity(harness: Harness, reflection_id: str, activity_id: str, **changes) -> None:
    """Edit one copied activity of the reflection through the real repository."""

    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    current = harness.activities.get(scope, activity_id)
    assert current is not None
    harness.activities.save(
        replace(current, **changes), expected_revision=current.record_revision
    )


# --------------------------------------------------------------------- baseline


def test_a_fresh_reflection_reports_no_changes(stack: Harness) -> None:
    """Copy fidelity, which is what makes the grid usable at all.

    If creating a reflection already produced rows, a user could not tell their
    own edits from the copy's noise — and the Project band is where that noise
    would appear first, because a reflection is named after its source and owns
    its own default calendar row.
    """

    session_id, reflection_id, service = _prepared(stack)

    result = service.compare(session_id, reflection_id, now=stack.clock())

    assert result["contract_version"] == DIFF_SERVICE_VERSION
    assert result["kind"] == "scenario_difference"
    assert result["result"]["summary"]["rows"] == 0, _rows(result)
    assert result["result"]["differences"] == ()
    assert result["result"]["groups"] == ()


def test_the_run_is_persisted_and_reusable(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)

    first = service.compare(session_id, reflection_id, now=stack.clock())
    run_id = first["run"]["run_id"]
    # The same input at the same moment is idempotent, not a second row.
    again = service.compare(session_id, reflection_id, now=stack.clock())

    assert again["run"]["run_id"] == run_id
    assert again["run"]["result_hash"] == first["run"]["result_hash"]
    runs = stack.scenarios.list_runs(PREVIEW_TENANT_ID, reflection_id)
    assert [item.run_id for item in runs] == [run_id]
    assert runs[0].kind == RUN_DIFFERENCE
    assert runs[0].base_project_id == SOURCE
    assert runs[0].created_by == "author-1"
    # The stored payload is JSON, so tuples come back as lists; what must survive
    # is the content, which is exactly what the hash covers.
    assert payload_digest(runs[0].payload) == runs[0].result_hash == again["run"]["result_hash"]


def test_an_unpersisted_compare_writes_nothing(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)
    audit_before = len(stack.audit.events)

    result = service.compare(
        session_id, reflection_id, persist=False, now=stack.clock()
    )

    assert stack.scenarios.list_runs(PREVIEW_TENANT_ID, reflection_id) == ()
    assert len(stack.audit.events) == audit_before
    # The caller still gets the identity it would need to store the run itself.
    assert result["run"]["run_id"].startswith(f"diff-{PREVIEW_TENANT_ID}-{reflection_id}-")
    assert result["run"]["result_hash"] == payload_digest(result["result"])


def test_a_difference_run_is_audited(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)
    stack.audit.events.clear()

    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))
    result = service.compare(session_id, reflection_id, now=stack.clock())

    event = stack.audit.events[-1]
    assert event["action"] == "scenario.difference.compute"
    assert event["entity_kind"] == "scenario_difference"
    assert event["project_id"] == reflection_id
    assert event["actor_user_id"] == "author-1"
    assert event["detail"]["run_id"] == result["run"]["run_id"]
    assert event["detail"]["result_hash"] == result["run"]["result_hash"]
    assert event["detail"]["changed_activities"] == 1


# ------------------------------------------------------- determinism / read-only


def test_repeated_comparison_of_the_same_state_is_deterministic(
    stack: Harness,
) -> None:
    """CMP-01 §27: identical inputs, byte-identical result."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))

    payloads = []
    for minute in range(3):
        moment = datetime(2026, 12, 7, 10 + minute, 0, tzinfo=timezone.utc)
        payloads.append(service.compare(session_id, reflection_id, now=moment)["result"])

    # The evidence is the difference set. Capture time is provenance, so it is the
    # only part that may differ between runs over one unchanged state — and each
    # such run stays separately addressable (CMP-01 §64).
    content = [{key: value for key, value in item.items() if key != "provenance"} for item in payloads]
    assert len({payload_digest(item) for item in content}) == 1
    assert len({item["provenance"]["captured_at"] for item in payloads}) == 3
    assert len(stack.scenarios.list_runs(PREVIEW_TENANT_ID, reflection_id)) == 3


def test_a_difference_run_changes_neither_side(stack: Harness) -> None:
    """CMP-01 §217: comparison is read-only; the run row is the only write."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))

    def snapshot(project_id: str) -> dict:
        scope = BackendScope(PREVIEW_TENANT_ID, project_id, 0)
        summary = stack.store.get_for_tenant(PREVIEW_TENANT_ID, project_id)
        assert summary is not None
        return {
            "revision": summary.revision,
            "settings_revision": summary.settings_revision,
            "status": summary.status,
            "wbs": stack.wbs.list(scope),
            "milestones": {
                node.wbs_id: stack.wbs.list_milestones(scope, node.wbs_id)
                for node in stack.wbs.list(scope)
            },
            "activities": stack.activities.list(scope),
            "relationships": stack.relationships.list(scope),
        }

    before = {name: snapshot(name) for name in (SOURCE, reflection_id)}
    service.compare(session_id, reflection_id, now=stack.clock())
    service.compare(session_id, reflection_id, group_by=GROUP_BY_SUBJECT_AREA)

    assert {name: snapshot(name) for name in (SOURCE, reflection_id)} == before


# ------------------------------------------------------------------- the grid


def test_an_edited_activity_is_an_updated_row_with_typed_values(
    stack: Harness,
) -> None:
    """Help p.113: Status, Field, Value before merging, Value after merging."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(
        stack,
        reflection_id,
        "A100",
        duration_value=Decimal("30"),
        actual_finish=date(2026, 12, 20),
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, "A100")
    assert row["domain"] == DOMAIN_ACTIVITIES
    assert row["subject_area"] == "Activities"
    assert row["status"] == STATUS_UPDATED
    assert row["help_status"] == "Updated"
    assert row["classification"] == CLASS_CHANGED
    assert row["activity_id"] == "A100"
    assert row["title"] == "Excavation"
    assert row["wbs_code"] == "1.1", "the band labels the element it sits under"

    duration = _field(row, "duration_value")
    assert duration["label"] == "Duration"
    assert duration["value_before_merging"] == "10"
    assert duration["value_after_merging"] == "30"
    assert duration["before"] == Decimal("10"), "typed, not pre-stringified (CMP-01 §123)"
    assert duration["after"] == Decimal("30")
    assert duration["shown"] is True

    finish = _field(row, "actual_finish")
    assert finish["value_before_merging"] == ""
    assert finish["value_after_merging"] == "2026-12-20"
    assert finish["before"] is None and finish["after"] == date(2026, 12, 20)

    summary = result["result"]["summary"]
    assert summary["rows"] == 1
    assert summary["by_status"] == {STATUS_UPDATED: 1}
    assert summary["by_domain"] == {DOMAIN_ACTIVITIES: 1}
    assert summary["changed_activities"] == 1


def test_scheduling_date_fields_are_recorded_but_not_shown(
    stack: Harness,
) -> None:
    """Help p.25: scheduling-related dates are hidden from the preview."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(
        stack,
        reflection_id,
        "A100",
        planned_finish=date(2026, 12, 5),
        remaining_duration=4,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, "A100")
    planned = _field(row, "planned_finish")
    remaining = _field(row, "remaining_duration")
    assert planned["shown"] is False and remaining["shown"] is False
    assert "not shown in the preview" in planned["note"]
    assert "G57535-02 p.25" in planned["note"]
    # Recorded, so the merge step can still apply them (p.25: "may be updated
    # upon merging"), and counted so the UI can say why a band looks short.
    assert planned["before"] is None and planned["value_before_merging"] == ""
    assert planned["after"] == date(2026, 12, 5)
    assert remaining["after"] == 4
    assert result["result"]["summary"]["hidden_scheduling_fields"] == 2


def test_added_and_removed_records_carry_their_own_status(stack: Harness) -> None:
    """Activity added to the reflection, relationship deleted from it.

    A reflection cannot delete an activity in this codebase (the activity
    repository exposes no delete), so the removed case is shown through the
    relationship surface, which does — and the note has to say which of Help's
    two causes it is.
    """

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))
    stack.activities.save(
        ActivityMaster(
            scope=BackendScope(PREVIEW_TENANT_ID, reflection_id, 0),
            activity_id="A120",
            name="Steel erection",
            duration_value=Decimal("7"),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id="WBS-STRUCT",
        ),
        expected_revision=0,
    )
    rel = stack.relationships.get(
        BackendScope(PREVIEW_TENANT_ID, reflection_id, 0), "REL-1"
    )
    assert rel is not None
    assert stack.relationships.delete(
        BackendScope(PREVIEW_TENANT_ID, reflection_id, 0),
        "REL-1",
        expected_revision=rel.record_revision,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    added = _row(result, "A120")
    assert added["status"] == STATUS_ADDED
    assert added["help_status"] == "Added"
    assert added["classification"] == "added"
    assert added["fields"] == (), "an added record has no before/after values"
    assert added["wbs_code"] == "1.1"

    removed = _row(result, "REL-1")
    assert removed["status"] == STATUS_NOT_IN_REFLECTION
    assert removed["help_status"] == "Not in Reflection"
    assert removed["classification"] == CLASS_REMOVED
    assert "either the reflection deleted it, or the source gained it" in removed["note"]
    assert removed["activity_id"] == "A100", "a logic change bands under its predecessor"

    # Merge selection works on activities, so a relationship row rides along.
    assert result["result"]["selection"]["marked_activity_ids"] == ("A100", "A120")
    assert result["result"]["summary"]["by_status"] == {
        STATUS_UPDATED: 1,
        STATUS_ADDED: 1,
        STATUS_NOT_IN_REFLECTION: 1,
    }


def test_a_record_added_to_the_source_afterwards_is_not_in_reflection(
    stack: Harness,
) -> None:
    """Help p.113 gives two causes; the pinned revision decides which one is said.

    The link stores the source revision the copy came from, so drift proves the
    row was added to the source rather than deleted from the reflection, and the
    grid must not claim the wrong one.
    """

    session_id, reflection_id, service = _prepared(stack)
    stack.activities.save(
        ActivityMaster(
            scope=BackendScope(PREVIEW_TENANT_ID, SOURCE, 0),
            activity_id="A900",
            name="Added to the source later",
            duration_value=Decimal("2"),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id="WBS-STRUCT",
        ),
        expected_revision=0,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, "A900")
    assert row["status"] == STATUS_NOT_IN_REFLECTION
    assert "either the reflection deleted it, or the source gained it" in row["note"]
    assert "G57535-02 p.113" in row["note"]
    # Pinned limitation, not a desired behaviour: a schedule write in this store
    # moves no project revision (``preview_project.revision`` is only bumped by
    # nothing today, see the note in scenario_diff), so the engine cannot claim to
    # know which of Help's two causes applies. The row therefore states both.
    assert result["result"]["provenance"]["source_moved_after_reflection"] is False


def test_a_moved_activity_is_classified_as_moved(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    current = stack.activities.get(scope, "A110")
    assert current is not None
    stack.activities.save(
        replace(current, wbs_id="WBS-STRUCT"),
        expected_revision=current.record_revision,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, "A110")
    assert row["status"] == STATUS_UPDATED
    assert row["classification"] == CLASS_MOVED
    moved = _field(row, "wbs_id")
    assert moved["classification"] == CLASS_MOVED
    # Codes, not internal ids, because the report is printed.
    assert moved["before"] != moved["after"]
    assert moved["after"] == "1.1"


def test_a_renamed_element_is_classified_as_renamed(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    node = next(
        item for item in stack.wbs.list(scope) if item.wbs_id == "WBS-STRUCT"
    )
    stack.wbs.save(
        replace(node, code="1.1", name="Core structure"),
        expected_revision=node.record_revision,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, "WBS-STRUCT")
    assert row["domain"] == DOMAIN_WBS
    assert row["status"] == STATUS_UPDATED
    assert row["classification"] == CLASS_RENAMED
    renamed = _field(row, "name")
    assert renamed["classification"] == CLASS_RENAMED
    assert renamed["value_before_merging"] == "Structure"
    assert renamed["value_after_merging"] == "Core structure"


def test_a_milestone_weight_change_is_a_row_of_its_own(stack: Harness) -> None:
    """WBS Milestones is a separate subject area band in the dialog."""

    session_id, reflection_id, service = _prepared(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    milestones = stack.wbs.list_milestones(scope, "WBS-STRUCT")
    assert [item.milestone_id for item in milestones] == ["MS-1", "MS-2"]
    node = next(item for item in stack.wbs.list(scope) if item.wbs_id == "WBS-STRUCT")
    stack.wbs.replace_milestones(
        scope,
        "WBS-STRUCT",
        tuple(
            replace(item, weight=9.0, completed=False) if item.milestone_id == "MS-1" else item
            for item in milestones
        ),
        expected_revision=node.record_revision,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, "WBS-STRUCT/MS-1")
    assert row["domain"] == DOMAIN_MILESTONES
    assert row["subject_area"] == "WBS Milestones"
    assert row["status"] == STATUS_UPDATED
    assert row["wbs_id"] == "WBS-STRUCT"
    assert _field(row, "weight")["after"] == 9.0
    completed = _field(row, "completed")
    assert completed["value_before_merging"] == "Yes"
    assert completed["value_after_merging"] == "No"
    assert row["title"] == "Foundation complete"


def test_a_duplicate_record_is_reported_as_ambiguous(stack: Harness) -> None:
    """Help p.113: Duplicate Record appears when two rows carry the same identity.

    The engine does not pick a winner (CMP-01 §77), so the pair is reported and
    classified as ambiguous rather than merged into an invented single row.
    """

    session_id, reflection_id, service = _prepared(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    stack.relationships.save(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-2",
            predecessor_id="A100",
            successor_id="A110",
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = next(
        item for item in _rows(result) if item["status"] == STATUS_DUPLICATE_RECORD
    )
    assert row["help_status"] == "Duplicate Record"
    assert row["classification"] == CLASS_AMBIGUOUS
    assert row["domain"] == DOMAIN_RELATIONSHIPS
    assert "resolve before merging" in row["note"]
    # The collision is additional to the changed row, never instead of it.
    assert _row(result, "REL-2")["status"] == STATUS_ADDED


def test_a_logic_change_is_an_updated_relationship_row(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    rel = stack.relationships.get(scope, "REL-1")
    assert rel is not None
    stack.relationships.save(
        replace(rel, lag_value=Decimal("5"), relationship_type=RelationshipType.FF),
        expected_revision=rel.record_revision,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, "REL-1")
    assert row["status"] == STATUS_UPDATED
    assert row["title"] == "A100 -> A110"
    assert _field(row, "lag_value")["label"] == "Lag"
    assert _field(row, "lag_value")["before"] == Decimal("2")
    assert _field(row, "lag_value")["after"] == Decimal("5")
    assert _field(row, "relationship_type")["after"] == "FF"


def test_project_metadata_changes_show_in_a_project_band(stack: Harness) -> None:
    """Help p.113 of 187 (corpus 33852-33854): project changes appear
    in their own banding.

    The row is identified by the source project id, because that is the project a
    merge would write to; the reflection is only the other side of the pair.
    """

    session_id, reflection_id, service = _prepared(stack)
    summary = stack.store.get_for_tenant(PREVIEW_TENANT_ID, reflection_id)
    assert summary is not None
    stack.lifecycle.update_project(
        session_id,
        reflection_id,
        name=summary.name,
        description="Fast-track study",
        start_date="2026-12-01",
        expected_revision=summary.settings_revision,
        now=stack.clock(),
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    row = _row(result, SOURCE)
    assert row["domain"] == DOMAIN_PROJECT
    assert row["subject_area"] == "Project"
    assert row["status"] == STATUS_UPDATED
    assert row["activity_id"] is None, "a project change is not merge-selectable"
    assert row["merge_selectable"] is False
    description = _field(row, "description")
    # The source was created without a description and the reflection copied that
    # blank, so only the reflection side carries text here.
    assert description["before"] == ""
    assert description["after"] == "Fast-track study"
    # ``ProjectSummary.start_date`` is stored as an ISO string by the project
    # surface, so the difference carries that same type instead of the engine
    # inventing a date object the model does not hold.
    assert _field(row, "start_date")["after"] == "2026-12-01"
    assert _field(row, "start_date")["before"] in ("", None)
    bands = {band["band"]: band for band in result["result"]["groups"]}
    assert bands[f"[{DOMAIN_PROJECT}]"]["merge_selectable"] is False


def test_the_derived_reflection_name_is_not_reported_as_a_change(
    stack: Harness,
) -> None:
    """The reflection is named "<source> - Reflection 1" by construction.

    Reporting it would make every clean reflection look edited, and a merge that
    honoured it would rename the source project.
    """

    session_id, reflection_id, service = _prepared(stack)

    result = service.compare(session_id, reflection_id, now=stack.clock())

    assert stack.store.get_for_tenant(PREVIEW_TENANT_ID, reflection_id).name != (
        stack.store.get_for_tenant(PREVIEW_TENANT_ID, SOURCE).name
    )
    assert _rows(result) == []


# -------------------------------------------------------------------- grouping


def test_both_groupings_come_from_one_difference_set(stack: Harness) -> None:
    """Select All / Clear All act on the Merge column, which only the activity
    grouping has (Help p.21 of 61, p.113 of 187), so the subject-area view
    must not recompute."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))
    _bump_activity(stack, reflection_id, "A110", name="Pour slab B")
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    rel = stack.relationships.get(scope, "REL-1")
    stack.relationships.save(
        replace(rel, lag_value=Decimal("1")), expected_revision=rel.record_revision
    )
    node = next(item for item in stack.wbs.list(scope) if item.wbs_id == "WBS-STRUCT")
    stack.wbs.save(
        replace(node, name="Structure revised"),
        expected_revision=node.record_revision,
    )

    activities = service.compare(
        session_id, reflection_id, group_by=GROUP_BY_ACTIVITY, now=stack.clock()
    )
    subjects = service.compare(
        session_id, reflection_id, group_by=GROUP_BY_SUBJECT_AREA, now=stack.clock()
    )

    assert activities["result"]["differences"] == subjects["result"]["differences"]

    activity_bands = activities["result"]["groups"]
    # An activity band holds that activity's own rows plus the logic hanging off
    # it; the WBS rename keeps its own band (Help p.113 of 187), and a
    # milestone change
    # would band under its element too.
    assert [band["band"] for band in activity_bands] == ["A100", "A110", "WBS-STRUCT"]
    a100 = next(band for band in activity_bands if band["band"] == "A100")
    assert [row["entity_id"] for row in a100["rows"]] == ["A100", "REL-1"]
    assert [band["merge_selectable"] for band in activity_bands] == [True, True, False]
    assert a100["band_label"] == "A100"
    assert next(band for band in activity_bands if band["band"] == "WBS-STRUCT")[
        "band_label"
    ] == "1.1"

    subject_bands = subjects["result"]["groups"]
    assert [band["band"] for band in subject_bands] == [
        "Activities",
        "Relationships",
        "WBS",
    ]
    assert all(band["merge_selectable"] is False for band in subject_bands)
    assert all(band["group_by"] == GROUP_BY_SUBJECT_AREA for band in subject_bands)
    # An activity id legitimately appears under several subject areas.
    changed = [
        band
        for band in subject_bands
        for row in band["rows"]
        if row["entity_id"] == "A100"
    ]
    assert len(changed) == 1


def test_the_selection_defaults_to_every_changed_activity(stack: Harness) -> None:
    """Help p.22 of 61: "By default, if there are any activities with changes, all
    activity check boxes will be marked"; the dialog reference words the same state
    as "Since all check boxes are selected by default" (printed p.113 of 187)."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))
    _bump_activity(stack, reflection_id, "A110", duration_value=Decimal("9"))
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    node = next(item for item in stack.wbs.list(scope) if item.wbs_id == "WBS-STRUCT")
    stack.wbs.save(replace(node, name="Structure"), expected_revision=node.record_revision)

    result = service.compare(session_id, reflection_id, now=stack.clock())

    selection = result["result"]["selection"]
    assert selection["mode"] == GROUP_BY_ACTIVITY
    assert selection["default_all_marked"] is True
    assert selection["marked_activity_ids"] == ("A100", "A110")
    assert result["result"]["summary"]["by_domain"].get(DOMAIN_WBS, 0) == 0


# ------------------------------------------------------------------ saved state


def test_reopening_a_saved_run_does_not_recompute(stack: Harness) -> None:
    """CMP-01 §167: a saved run shows the results it captured, not today's data."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))
    stored = service.compare(session_id, reflection_id, now=stack.clock())
    stored_hash = stored["run"]["result_hash"]

    _bump_activity(stack, reflection_id, "A110", duration_value=Decimal("9"))
    replay = service.latest_difference(session_id, reflection_id, now=stack.clock())
    fresh = service.compare(session_id, reflection_id, now=stack.clock())

    assert replay["kind"] == "scenario_difference_replay"
    assert replay["run"]["result_hash"] == stored_hash
    assert replay["run"]["run_id"] == stored["run"]["run_id"]
    assert [row["entity_id"] for row in replay["result"]["differences"]] == ["A100"]
    assert fresh["run"]["result_hash"] != stored_hash
    assert sorted(
        row["entity_id"] for row in fresh["result"]["differences"]
    ) == ["A100", "A110"]
    # Replaying is read-only: no third run.
    assert len(stack.scenarios.list_runs(PREVIEW_TENANT_ID, reflection_id)) == 2


def test_latest_difference_is_absent_before_the_first_run(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)

    assert service.latest_difference(session_id, reflection_id, now=stack.clock()) is None


def test_a_replay_keeps_typed_values(stack: Harness) -> None:
    """The stored payload is JSON, so a Decimal must come back marked as one."""

    session_id, reflection_id, service = _prepared(stack)
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))
    stored = service.compare(session_id, reflection_id, now=stack.clock())
    raw = stack.connection.execute(
        "SELECT payload_json FROM scenario_run WHERE tenant_id=? AND run_id=?",
        (PREVIEW_TENANT_ID, stored["run"]["run_id"]),
    ).fetchone()
    assert raw is not None
    # A Decimal reaching the row as a bare number would silently become a float on
    # read, so the stored form keeps its type marker.
    assert '"decimal"' in raw[0]

    replay = service.latest_difference(session_id, reflection_id, now=stack.clock())
    duration = _field(_row({"result": replay["result"]}, "A100"), "duration_value")
    assert duration["before"] == {"type": "decimal", "value": "10"}
    assert duration["after"] == {"type": "decimal", "value": "30"}
    assert duration["value_before_merging"] == "10"


def test_a_payload_with_tuples_survives_an_identical_reinsert(stack: Harness) -> None:
    """The repository defect behind the service-level idempotency check.

    A run's payload lives as Python structure in memory and as JSON in the row, so
    re-inserting the same run reads back lists where tuples were written. Dataclass
    equality called that a rewrite of immutable evidence and raised
    SCENARIO_RUN_IMMUTABLE, which made a second Preview Differences over an
    unchanged project fail instead of reopening the same run.
    """

    run = ScenarioRun(
        run_id="run-tuple",
        tenant_id="t1",
        scenario_project_id="r1",
        kind=RUN_DIFFERENCE,
        base_project_id="p1",
        base_revision=1,
        target_revision=1,
        created_by="u1",
        created_at=NOW,
        payload={"rows": [{"fields": ("duration_value", "name")}], "groups": ()},
    )

    first = stack.scenarios.insert_run(run)
    again = stack.scenarios.insert_run(run)

    assert first == again
    assert [item.run_id for item in stack.scenarios.list_runs("t1", "r1")] == ["run-tuple"]

    # A genuinely different result over the same id is still refused.
    with pytest.raises(Exception) as refused:
        stack.scenarios.insert_run(replace(run, payload={"rows": []}))
    assert refused.value.args[0] == "SCENARIO_RUN_IMMUTABLE"


# --------------------------------------------------------------- coverage terms


def test_coverage_names_the_domains_that_are_not_compared(stack: Harness) -> None:
    """CMP-01 §29: an unsupported area has to be said, not left blank.

    A missing band must never read as "no changes", so the contract carries the
    list of what this release does not look at and why.
    """

    session_id, reflection_id, service = _prepared(stack)

    coverage = service.compare(session_id, reflection_id, now=stack.clock())["result"][
        "coverage"
    ]

    assert coverage["compared_domains"] == COMPARED_DOMAINS
    assert set(coverage["not_compared"]) == set(NOT_COMPARED_DOMAINS)
    assert coverage["not_compared"]["resources"]
    assert coverage["incomparable"] == ()
    assert set(HELP_STATUS_LABEL) == {
        STATUS_ADDED,
        STATUS_UPDATED,
        STATUS_NOT_IN_REFLECTION,
        STATUS_DUPLICATE_RECORD,
    }


def test_the_risk_note_carries_printed_p23_and_both_halves(stack: Harness) -> None:
    """G57535-02 printed p.23 answers two questions in the same bullet.

    "Mark the Keep reflection checkbox if you want to keep a record of Risk data.
    Otherwise, Risk data for the Reflection project will be lost since Risks data is not
    merged (the source project's Risk data remains unchanged)." The page is the one the
    footer that closes the sheet names (corpus line 15610 reads `Page 23 of 61`) with the
    bullet at 15563-15566; the Keep/Delete check boxes themselves are p.22 (15542, 15544),
    which is the page this note used to cite.
    """

    session_id, reflection_id, service = _prepared(stack)

    coverage = service.compare(session_id, reflection_id, now=stack.clock())["result"][
        "coverage"
    ]
    note = coverage["not_compared"]["risks"]

    assert "p.23" in note
    assert "p.22" not in note
    assert "not merged" in note
    assert "kept" in note


def test_unresolved_relationship_endpoints_are_incomparable(
    stack: Harness,
) -> None:
    """CMP-01 §6.4: a row that cannot be matched is reported, not guessed."""

    session_id, reflection_id, service = _prepared(stack)
    stack.relationships.save(
        RelationshipMaster(
            scope=BackendScope(PREVIEW_TENANT_ID, SOURCE, 0),
            relationship_id="REL-ORPHAN",
            predecessor_id="A100",
            successor_id="A-GHOST",
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    entry = next(
        item
        for item in result["result"]["coverage"]["incomparable"]
        if item["entity_id"] == "REL-ORPHAN"
    )
    assert entry["domain"] == DOMAIN_RELATIONSHIPS
    assert "not an activity of the source" in entry["reason"]
    assert result["result"]["summary"]["incomparable"] == 1
    assert all(row["entity_id"] != "REL-ORPHAN" for row in _rows(result))


def test_an_unknown_grouping_is_refused(stack: Harness) -> None:
    session_id, reflection_id, service = _prepared(stack)

    with pytest.raises(ScenarioError) as refused:
        service.compare(session_id, reflection_id, group_by="resource", now=stack.clock())

    assert refused.value.code == "SCENARIO_GROUP_BY_UNKNOWN"
    assert refused.value.detail["expected"] == (GROUP_BY_ACTIVITY, GROUP_BY_SUBJECT_AREA)


# ------------------------------------------------------------- authorization


def test_an_ordinary_project_is_not_a_reflection(stack: Harness) -> None:
    session_id, _reflection_id, service = _prepared(stack)

    with pytest.raises(ScenarioError) as refused:
        service.compare(session_id, SOURCE, now=stack.clock())

    assert refused.value.code == "SCENARIO_NOT_A_REFLECTION"


def test_a_session_that_cannot_read_the_reflection_cannot_diff_it(
    stack: Harness,
) -> None:
    author = stack.sign_in("author-1", ("project_admin",))
    _seed_source(stack, author)
    created = stack.service.create_reflection(author, SOURCE, now=stack.clock())
    reflection_id = created["scenario"]["project_id"]
    stranger = stack.sign_in("planner-2", ("planner",))

    with pytest.raises(ScenarioError) as refused:
        _service(stack).compare(stranger, reflection_id, now=stack.clock())

    assert refused.value.code == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"


def test_reading_a_difference_needs_read_access_not_add_projects(
    stack: Harness,
) -> None:
    """Comparison writes no schedule data, so the Add Projects gate must not apply.

    Help p.20 puts the *Preview Changes to Project* dialog in the same workflow as
    creating a reflection — “The Preview Changes to Project dialog box provides a print
    function that allows you to print a report that lists the differences between the
    reflection and the source project.” — the printing procedure at corpus 15431-15436
    opens it through Merge Reflection into Source Project, but a viewer who can see both
    projects must still be able to see what would change.
    """

    author = stack.sign_in("author-1", ("project_admin",))
    _seed_source(stack, author)
    created = stack.service.create_reflection(author, SOURCE, now=stack.clock())
    reflection_id = created["scenario"]["project_id"]
    stack.store.add_members(PREVIEW_TENANT_ID, SOURCE, ("viewer-1",))
    stack.store.add_members(PREVIEW_TENANT_ID, reflection_id, ("viewer-1",))
    viewer = stack.sign_in("viewer-1", ("viewer",))

    result = _service(stack).compare(viewer, reflection_id, now=stack.clock())

    assert result["result"]["summary"]["rows"] == 0
    run = stack.scenarios.latest_run(PREVIEW_TENANT_ID, reflection_id, kind=RUN_DIFFERENCE)
    assert run is not None and run.created_by == "viewer-1"


def test_the_platform_owner_can_diff_a_reflection_they_do_not_own(
    stack: Harness,
) -> None:
    """Invariant 1: the unified model must not narrow the owner's access."""

    author = stack.sign_in("author-1", ("project_admin",))
    _seed_source(stack, author)
    created = stack.service.create_reflection(author, SOURCE, now=stack.clock())
    reflection_id = created["scenario"]["project_id"]
    _bump_activity(stack, reflection_id, "A100", duration_value=Decimal("30"))
    owner = stack.sign_in("owner-1", ("global_admin",))

    result = _service(stack).compare(owner, reflection_id, now=stack.clock())

    assert [row["entity_id"] for row in _rows(result)] == ["A100"]


def test_a_link_across_tenants_is_denied(stack: Harness) -> None:
    """CMP-01 §211: cross-tenant comparison is refused by default."""

    session_id, reflection_id, service = _prepared(stack)
    stack.connection.execute(
        "UPDATE scenario_reflection SET source_tenant_id=? "
        "WHERE tenant_id=? AND project_id=?",
        ("other-tenant", PREVIEW_TENANT_ID, reflection_id),
    )
    stack.connection.commit()

    with pytest.raises(ScenarioError) as refused:
        service.compare(session_id, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_CROSS_TENANT_LINK"
    assert refused.value.detail["source_tenant_id"] == "other-tenant"


def test_a_stale_link_is_compared_against_the_current_source_revision(
    stack: Harness,
) -> None:
    """The link's pinned revision is provenance; the read uses today's revision."""

    session_id, reflection_id, service = _prepared(stack)
    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert isinstance(record, ScenarioRecord)
    assert record.source_revision == 0

    result = service.compare(session_id, reflection_id, now=stack.clock())

    sources = result["result"]["sources"]
    assert sources["reference"]["project_id"] == SOURCE
    assert sources["reference"]["revision"] == stack.scope(SOURCE).project_revision
    assert sources["compared"]["revision"] == stack.scope(reflection_id).project_revision
    assert sources["reference"]["role"] == "source"
    assert sources["compared"]["role"] == "reflection"
    assert result["run"]["base_revision"] == sources["reference"]["revision"]
    assert result["result"]["provenance"]["source_revision_at_creation"] == 0


def test_a_run_write_failure_is_reported_without_losing_the_result(
    stack: Harness,
) -> None:
    """The comparison exists; only the evidence record failed."""

    session_id, reflection_id, service = _prepared(stack)
    stack.audit.events.clear()

    def explode(*args: object, **kwargs: object) -> None:
        raise sqlite3.OperationalError("no such table: scenario_run")

    stack.scenarios.insert_run = explode  # type: ignore[method-assign]

    with pytest.raises(ScenarioError) as failed:
        service.compare(session_id, reflection_id, now=stack.clock())

    assert failed.value.code == "SCENARIO_RUN_WRITE_FAILED"
    assert failed.value.detail["run_id"].startswith(
        f"diff-{PREVIEW_TENANT_ID}-{reflection_id}-"
    )
    assert failed.value.detail["reason"] == "no such table: scenario_run"
    assert stack.audit.events == []


def test_a_milestone_row_survives_on_both_sides_of_a_renamed_element(
    stack: Harness,
) -> None:
    """A WBS element renamed in the reflection keeps its milestones matched.

    Matching is on the element id, so the rename must not turn every child row
    into an added plus a removed record.
    """

    session_id, reflection_id, service = _prepared(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    element = next(item for item in stack.wbs.list(scope) if item.wbs_id == "WBS-STRUCT")
    stack.wbs.replace_milestones(
        scope,
        "WBS-STRUCT",
        (
            WBSMilestone(
                scope=scope,
                wbs_id="WBS-STRUCT",
                milestone_id="MS-1",
                name="Foundation complete",
                weight=2.0,
                completed=True,
                sequence_number=0,
            ),
            WBSMilestone(
                scope=scope,
                wbs_id="WBS-STRUCT",
                milestone_id="MS-3",
                name="Cladding signed off",
                weight=1.0,
                completed=False,
                sequence_number=2,
            ),
        ),
        expected_revision=element.record_revision,
    )
    node = next(item for item in stack.wbs.list(scope) if item.wbs_id == "WBS-STRUCT")
    stack.wbs.save(
        replace(node, code="1.1", name="Core structure"),
        expected_revision=node.record_revision,
    )

    result = service.compare(session_id, reflection_id, now=stack.clock())

    assert _row(result, "WBS-STRUCT/MS-3")["status"] == STATUS_ADDED
    assert _row(result, "WBS-STRUCT/MS-2")["status"] == STATUS_NOT_IN_REFLECTION
    assert all(
        row["status"] != STATUS_DUPLICATE_RECORD for row in _rows(result)
    ), "matched ids must not be mistaken for duplicates"
    assert _row(result, "WBS-STRUCT")["classification"] == CLASS_RENAMED
