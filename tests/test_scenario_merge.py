"""Merging a reflection into its source: the Merge Changes button of Help p.21-22.

These cases run on the real SQLite stack (the same repositories the preview runtime
wires), with the merge expressed the way the dialog expresses it — marked activity
bands, a Prior-to-merging baseline, an After-merging outcome. Every assertion is
anchored in Help G57535-02: printed p.21-22 of 61, “If there are any changes to merge, the
system responds by displaying the Preview Changes to Project dialog box.” (the procedure and
its notes); printed p.25 of 61, “Why is the Merge Reflection into Source Project disabled?”
(the reflection FAQ); and printed p.112-114 of 187, “Use the Preview Changes to Project dialog
box to choose which changes made to a reflection should be merged into the source project.”
(the dialog reference). Where the Help cannot be honoured at all the test asserts the
*refusal*, never a substitute behaviour.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from construction_pm.activity_master_repository import ActivityMaster
from construction_pm.application.project_lifecycle import ProjectLifecycleError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_baseline_capture import P6BaselineCaptureError
from construction_pm.p6_baseline_capture_api import P6BaselineCaptureAPI
from construction_pm.p6_baseline_repository import P6Baseline
from construction_pm.p6_xer_codec import P6XerCodec
from construction_pm.preview.storage import PREVIEW_TENANT_ID
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    RelationshipPersistenceError,
)
from construction_pm.scenario_api import ScenarioError
from construction_pm.scenario_diff import (
    DOMAIN_PROJECT,
    DOMAIN_RELATIONSHIPS,
    DOMAIN_WBS,
    STATUS_UPDATED,
)
from construction_pm.scenario_merge import (
    AFTER_DELETE,
    AFTER_KEEP,
    AFTER_REPLACE,
    BAND_WITHOUT_CHECKBOX_REASON,
    MANUAL_DELETION_REASON,
    MANUAL_DELETION_WARNING,
    MENU_CREATE_DENIED_PRIVILEGE,
    MENU_MERGE_HIDDEN_NOT_REFLECTION,
    MENU_MERGE_HIDDEN_SOURCE_WITHOUT_WHAT_IF,
    MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE,
    MENU_STATE_CONTRACT_VERSION,
    MERGE_FAILURE_LOG_NAME,
    MERGE_SERVICE_VERSION,
    NO_PRIOR_BASELINE_WARNING,
    RELATIONSHIP_REMOVAL_WARNING,
    SCHEDULING_FIELDS_WARNING,
    ScenarioMergeService,
)
from construction_pm.scenario_repository import RUN_DIFFERENCE, SCENARIO_MERGED, SCENARIO_OPEN
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit
from test_scenario_service import NOW, SOURCE, Harness, _seed_source


@pytest.fixture
def stack() -> Harness:
    harness = Harness()
    try:
        yield harness
    finally:
        harness.close()


@pytest.fixture
def other_stack() -> Harness:
    """A second preview stack, for a test that has to compare two merges.

    ``Harness`` opens its own in-memory SQLite, so a second instance is a second world: same
    fixture source project, same clock, none of the same rows. That is what a comparison needs.
    Asking one stack to hold two source projects is not a comparison, it is a second seed of the
    same id, and ``_seed_source`` refuses it the way the product does; and merging the first
    reflection would have changed the very source the second merge is measured against. The
    concurrency suite builds its racing stacks the same way, for the same reason.
    """

    harness = Harness()
    try:
        yield harness
    finally:
        harness.close()


# --------------------------------------------------------------------- test doubles


class _Lease:
    """A checkout lease that reports a chosen holder per project."""

    def __init__(self, holders: dict[str, str]) -> None:
        self.holders = holders

    def checked_out_by(self, scope: BackendScope) -> str | None:
        return self.holders.get(scope.project_id)


class _CaptureService:
    """Stands in for ``P6BaselineCaptureService`` and stores a real baseline row.

    The full capture service needs a published schedule source plus assignment and
    expense repositories; what the merge depends on is the *boundary* contract — coarse
    permission, scope match, revision guard, baseline type — so this stub runs the
    request through ``P6BaselineCaptureRequest.validate`` and writes the baseline
    metadata that the Help's ``- Bx`` increment has to read back. Every other part of
    the capture (the rows, the snapshot) belongs to the baseline package, not here.
    """

    def __init__(self, harness: Harness) -> None:
        self.harness = harness
        self.requests: list[tuple[BackendScope, object, object]] = []

    def capture(self, scope: BackendScope, request, *, auth_context=None):
        request.validate()
        self.requests.append((scope, request, auth_context))
        baseline = P6Baseline(
            scope=scope,
            baseline_id=request.baseline_id,
            name=request.name,
            baseline_type=request.baseline_type,
            source_revision=scope.project_revision,
            created_at=NOW.isoformat(),
            notes=request.notes,
        )
        self.harness.repositories.baselines.upsert(baseline)
        return SimpleNamespace(
            baseline=baseline,
            rows=(),
            schedule=SimpleNamespace(
                snapshot_id="SNAP-MERGE",
                calculation_run_identity="run-merge",
                project_finish=date(2026, 12, 31),
                activities=(),
            ),
            currency="USD",
            excluded_activity_ids=(),
            unattributed_expense_ids=(),
            replayed=False,
            budgeted_cost_total=lambda: Decimal("0"),
        )


class _RecordingActivityAPI:
    """Wraps the real boundary to prove the merge delegates its writes."""

    def __init__(self, harness: Harness) -> None:
        self.inner = P6ActivityMasterAPI(
            repository=harness.repositories.activities,
            authorization_policy=harness.policy,
        )
        self.calls: list[tuple[str, str]] = []

    def create(self, activity, *, auth_context):
        self.calls.append(("activity.create", activity.activity_id))
        return self.inner.create(activity, auth_context=auth_context)

    def update(self, activity, *, expected_revision, auth_context):
        self.calls.append(("activity.update", activity.activity_id))
        return self.inner.update(
            activity, expected_revision=expected_revision, auth_context=auth_context
        )


class _FailingRelationshipAPI:
    """Refuses one relationship write mid-merge, as a lock conflict would."""

    def __init__(self, harness: Harness) -> None:
        self.repository = harness.repositories.relationships

    def create(self, relationship, *, auth_context):
        return {"relationship": self.repository.save(relationship, expected_revision=0)}

    def update(self, relationship, *, expected_revision, auth_context):
        raise RelationshipPersistenceError("REVISION_CONFLICT")

    def delete(self, scope, relationship_id, *, expected_revision, auth_context):
        return {
            "deleted": self.repository.delete(
                scope, relationship_id, expected_revision=expected_revision
            )
        }


# -------------------------------------------------------------------------- helpers


def _merge_service(harness: Harness, **overrides) -> ScenarioMergeService:
    from test_scenario_diff import _service

    kwargs: dict = {
        "lifecycle": harness.lifecycle,
        "scenarios": harness.scenarios,
        "differences": _service(harness),
        "activities": harness.repositories.activities,
        "relationships": harness.repositories.relationships,
        "wbs": harness.repositories.wbs,
        "baselines": harness.repositories.baselines,
        "transactions": harness.repositories.transaction_manager,
        "policy": harness.policy,
        "clock": harness.clock,
        "audit": harness.audit,
    }
    kwargs.update(overrides)
    return ScenarioMergeService(**kwargs)


def _baseline_api(harness: Harness) -> tuple[P6BaselineCaptureAPI, _CaptureService]:
    stub = _CaptureService(harness)
    return P6BaselineCaptureAPI(stub, harness.policy), stub


def _plain_reflection(stack: Harness) -> tuple[str, str]:
    """A signed-in author, a seeded source and a reflection nobody has edited yet."""

    session_id = stack.sign_in("author-1", ("project_admin",))
    _seed_source(stack, session_id)
    created = stack.service.create_reflection(session_id, SOURCE, now=stack.clock())
    return session_id, created["scenario"]["project_id"]


def _edited(stack: Harness, *edits: tuple[str, dict]) -> tuple[str, str]:
    """A reflection whose activities were edited, plus the authoring session."""

    session_id, reflection_id = _plain_reflection(stack)
    for activity_id, changes in edits or (("A100", {"duration_value": Decimal("8")}),):
        _bump(stack, reflection_id, activity_id, **changes)
    return session_id, reflection_id


def _bump(stack: Harness, reflection_id: str, activity_id: str, **changes) -> None:
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    current = stack.activities.get(scope, activity_id)
    assert current is not None
    stack.activities.save(replace(current, **changes), expected_revision=current.record_revision)


def _delete_activity(stack: Harness, reflection_id: str, activity_id: str) -> None:
    """Remove a copied activity from the reflection.

    The Activity Master surface has no delete route in this release, so the row is
    removed the way a reflection-side deletion would already have happened; the merge
    then only sees the resulting "Not in Reflection" band.
    """

    stack.activities.connection.execute(
        "DELETE FROM activity_master WHERE tenant_id=? AND project_id=? AND activity_id=?",
        (PREVIEW_TENANT_ID, reflection_id, activity_id),
    )


def _drop_relationship(stack: Harness, reflection_id: str, relationship_id: str) -> None:
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    relationship = stack.relationships.get(scope, relationship_id)
    assert relationship is not None
    stack.relationships.delete(scope, relationship_id, expected_revision=relationship.record_revision)


def _activity(stack: Harness, project_id: str, activity_id: str) -> ActivityMaster | None:
    return stack.activities.get(BackendScope(PREVIEW_TENANT_ID, project_id, 0), activity_id)


def _relationship_ids(stack: Harness, project_id: str) -> list[str]:
    return [
        item.relationship_id
        for item in stack.relationships.list(BackendScope(PREVIEW_TENANT_ID, project_id, 0))
    ]


def _journal(stack: Harness, reflection_id: str):
    return stack.scenarios.list_merges(PREVIEW_TENANT_ID, reflection_id)


def _added_activity(stack: Harness, reflection_id: str, activity_id: str, **changes) -> None:
    stack.activities.save(
        ActivityMaster(
            scope=BackendScope(PREVIEW_TENANT_ID, reflection_id, 0),
            activity_id=activity_id,
            duration_value=Decimal("4"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Cure slab",
            wbs_id="WBS-STRUCT",
            **changes,
        ),
        expected_revision=0,
    )


# ------------------------------------------------------------- selection (p.21-22)


def test_a_default_merge_applies_every_changed_activity(stack: Harness) -> None:
    """p.22 of 61: "By default, if there are any activities with changes, all activity
    check boxes will be marked" (corpus 15508-15509, sheet footer `Page 22 of 61`
    at 15554), and Merge Changes writes them into the source project."""

    session_id, reflection_id = _edited(stack)
    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert result["contract_version"] == MERGE_SERVICE_VERSION
    assert result["kind"] == "scenario_merge"
    assert result["outcome"] == "applied"
    assert result["selection"] == {
        "selection_mode": "default",
        "marked_activity_ids": ["A100"],
        "operations": ["activity.update"],
        "not_applied": [],
        "manual_deletion_required": [],
    }
    merged = _activity(stack, SOURCE, "A100")
    assert merged is not None and merged.duration_value == Decimal("8")
    assert result["atomic"] is True


def test_marking_a_subset_leaves_the_other_band_alone(stack: Harness) -> None:
    session_id, reflection_id = _edited(
        stack, ("A100", {"duration_value": Decimal("7")}), ("A110", {"duration_value": Decimal("12")})
    )

    result = _merge_service(stack).merge(
        session_id, reflection_id, selection={"activity_ids": ["A100"]}, now=stack.clock()
    )

    assert result["selection"]["marked_activity_ids"] == ["A100"]
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("7")
    assert _activity(stack, SOURCE, "A110").duration_value == Decimal("5")
    cleared = [item for item in result["not_applied"] if item["activity_id"] == "A110"]
    assert cleared and "cleared" in cleared[0]["reason"]


def test_select_all_marks_the_same_bands_as_the_default(stack: Harness) -> None:
    session_id, reflection_id = _edited(
        stack, ("A100", {"duration_value": Decimal("7")}), ("A110", {"duration_value": Decimal("12")})
    )

    result = _merge_service(stack).merge(
        session_id, reflection_id, selection={"mode": "all"}, now=stack.clock()
    )

    assert result["selection"]["selection_mode"] == "all"
    assert result["selection"]["marked_activity_ids"] == ["A100", "A110"]
    assert result["counts"]["activities_updated"] == 2


def test_clear_all_leaves_the_source_project_alone(stack: Harness) -> None:
    """p.113 keeps Clear All to mark a few boxes afterwards. A merge with nothing
    marked has no documented action, so the service refuses instead of pretending."""

    session_id, reflection_id = _edited(stack)
    before = _activity(stack, SOURCE, "A100")

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(
            session_id, reflection_id, selection={"mode": "none"}, now=stack.clock()
        )

    assert refused.value.code == "SCENARIO_SELECTION_EMPTY"
    assert refused.value.detail["mergeable"] == ("A100",)
    assert _activity(stack, SOURCE, "A100") == before


def test_an_id_the_grid_cannot_mark_is_refused(stack: Harness) -> None:
    session_id, reflection_id = _edited(stack)

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(session_id, reflection_id, selection=["A900"], now=stack.clock())

    assert refused.value.code == "SCENARIO_SELECTION_UNKNOWN_ACTIVITY"
    assert refused.value.detail["requested"] == ("A900",)
    assert refused.value.detail["mergeable"] == ("A100",)
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("10")


def test_a_wbs_only_reflection_cannot_be_merged(stack: Harness) -> None:
    """p.21 gives check boxes to activity rows only, so a reflection whose only edit is
    a WBS rename has nothing the merge is allowed to apply."""

    session_id = stack.sign_in("author-1", ("project_admin",))
    _seed_source(stack, session_id)
    reflection_id = stack.service.create_reflection(
        session_id, SOURCE, now=stack.clock()
    )["scenario"]["project_id"]
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    node = stack.wbs.get(scope, "WBS-STRUCT")
    assert node is not None
    stack.wbs.save(replace(node, name="Structure phase 2"), expected_revision=node.record_revision)

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_SELECTION_EMPTY"
    assert "merge-selectable" in refused.value.detail["reason"]
    assert stack.store.get_for_tenant(PREVIEW_TENANT_ID, SOURCE) is not None


def test_a_marked_band_holding_only_a_protected_deletion_is_refused(stack: Harness) -> None:
    """The refusal must not become a silent success: a merge that can only report a
    manual deletion applied nothing, and saying so is the honest answer."""

    session_id, reflection_id = _edited(stack)
    _drop_relationship(stack, reflection_id, "REL-1")
    _delete_activity(stack, reflection_id, "A110")

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(
            session_id, reflection_id, selection={"activity_ids": ["A110"]}, now=stack.clock()
        )

    assert refused.value.code == "SCENARIO_NOTHING_TO_APPLY"
    assert refused.value.detail["manual_deletion_required"][0]["entity_id"] == "A110"


# ------------------------------------------------------- refusal states (p.21, p.25)


def test_a_fresh_reflection_has_nothing_to_merge(stack: Harness) -> None:
    """p.21: the dialog only appears "if there are any changes to merge"."""

    session_id, reflection_id = _edited(stack)
    _bump(stack, reflection_id, "A100", duration_value=Decimal("10"))

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_NOTHING_TO_MERGE"


def test_a_merged_reflection_is_not_merged_a_second_time(stack: Harness) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)
    service.merge(session_id, reflection_id, now=stack.clock())
    _bump(stack, reflection_id, "A100", duration_value=Decimal("9"))

    with pytest.raises(ScenarioError) as refused:
        service.merge(session_id, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_ALREADY_MERGED"
    assert refused.value.detail["status"] == SCENARIO_MERGED
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("8")


def test_a_non_reflection_project_is_refused(stack: Harness) -> None:
    session_id, _ = _edited(stack)

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(session_id, SOURCE, now=stack.clock())

    assert refused.value.code == "SCENARIO_NOT_A_REFLECTION"


def test_a_planner_without_project_superuser_is_refused(stack: Harness) -> None:
    """p.21: "You will also need superuser access to the source project"; p.25 disables
    the menu when the user lacks it for either side."""

    session_id, reflection_id = _edited(stack)
    stack.store.add_members(PREVIEW_TENANT_ID, SOURCE, ("planner-1",))
    stack.store.add_members(PREVIEW_TENANT_ID, reflection_id, ("planner-1",))
    planner = stack.sign_in("planner-1", ("planner",))
    stack.audit.events.clear()

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(planner, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_SUPERUSER_REQUIRED"
    assert refused.value.detail["missing_on"] == ("source", "reflection")
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("10")
    refusal = [item for item in stack.audit.events if item["action"] == "scenario.merge.refused"]
    assert refusal and refusal[0]["detail"]["reason"] == "SCENARIO_SUPERUSER_REQUIRED"


def test_the_platform_owner_may_merge_a_reflection_they_do_not_author(
    stack: Harness,
) -> None:
    """Invariant 1: the unified model must never narrow ``global_admin``."""

    session_id, reflection_id = _edited(stack)
    owner = stack.sign_in("owner-1", ("global_admin",))

    result = _merge_service(stack).merge(owner, reflection_id, now=stack.clock())

    assert result["outcome"] == "applied"
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("8")
    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert record is not None and record.merged_by == "owner-1"


def test_a_checked_out_source_blocks_the_merge_even_for_its_holder(stack: Harness) -> None:
    """p.25 lists "The source project has been checked out" without the "by another
    user" qualifier, so this is stricter than the ordinary write-ownership rule."""

    session_id, reflection_id = _edited(stack)
    before = _activity(stack, SOURCE, "A100")
    service = _merge_service(stack, checkout_lease=_Lease({SOURCE: "author-1"}))

    with pytest.raises(ScenarioError) as refused:
        service.merge(session_id, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_SOURCE_CHECKED_OUT"
    assert refused.value.detail["holders"] == {"source": "author-1"}
    assert _activity(stack, SOURCE, "A100") == before
    assert stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id).status == SCENARIO_OPEN


def test_a_reflection_held_by_another_user_blocks_and_the_actors_own_does_not(
    stack: Harness,
) -> None:
    session_id, reflection_id = _edited(stack)

    other = _merge_service(stack, checkout_lease=_Lease({reflection_id: "someone-else"}))
    with pytest.raises(ScenarioError) as refused:
        other.merge(session_id, reflection_id, now=stack.clock())
    assert refused.value.code == "SCENARIO_SOURCE_CHECKED_OUT"
    assert refused.value.detail["holders"] == {"reflection": "someone-else"}

    own = _merge_service(stack, checkout_lease=_Lease({reflection_id: "author-1"}))
    assert own.merge(session_id, reflection_id, now=stack.clock())["outcome"] == "applied"


# --------------------------------------------------- what a merge does and does not do


def test_an_added_activity_and_relationship_are_created_in_the_source(stack: Harness) -> None:
    """The reflection's own work has to reach the source, logic included."""

    session_id, reflection_id = _edited(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    _added_activity(stack, reflection_id, "A120")
    stack.relationships.save(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-2",
            predecessor_id="A110",
            successor_id="A120",
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert result["counts"]["activities_created"] == 1
    assert result["counts"]["activities_updated"] == 1
    assert result["counts"]["relationships_created"] == 1
    assert _activity(stack, SOURCE, "A120").name == "Cure slab"
    assert set(_relationship_ids(stack, SOURCE)) == {"REL-1", "REL-2"}
    # Activities are written before the logic that points at them.
    assert [item["kind"] for item in result["records"]] == [
        "activity.create",
        "activity.update",
        "relationship.create",
    ]


def test_a_relationship_removed_in_the_reflection_is_removed_from_the_source(
    stack: Harness,
) -> None:
    """p.113 protects activities, WBS elements and the other named elements from a merge
    deletion; logic links are not on that list, so their removal is applied — and the
    journal says so loudly because the cause is not observable (DEC-001)."""

    session_id, reflection_id = _edited(stack)
    _drop_relationship(stack, reflection_id, "REL-1")

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert result["counts"]["relationships_deleted"] == 1
    assert _relationship_ids(stack, SOURCE) == []
    assert any("DEC-001" in note for note in result["warnings"])


def test_an_activity_deleted_in_the_reflection_survives_in_the_source(stack: Harness) -> None:
    """p.113: "merging will not necessarily remove items from the source project ... you
    will have to manually delete them from the source project"."""

    session_id, reflection_id = _edited(stack)
    _drop_relationship(stack, reflection_id, "REL-1")
    _delete_activity(stack, reflection_id, "A110")

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert _activity(stack, SOURCE, "A110") is not None, "a merge must not delete activities"
    protected = result["manual_deletion_required"]
    assert [item["entity_id"] for item in protected] == ["A110"]
    assert protected[0]["reason"] == MANUAL_DELETION_REASON
    assert any("manually" in note for note in result["next_actions"])


def test_a_wbs_rename_is_reported_but_not_applied(stack: Harness) -> None:
    session_id = stack.sign_in("author-1", ("project_admin",))
    _seed_source(stack, session_id)
    reflection_id = stack.service.create_reflection(
        session_id, SOURCE, now=stack.clock()
    )["scenario"]["project_id"]
    reflection_scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    node = stack.wbs.get(reflection_scope, "WBS-STRUCT")
    assert node is not None
    stack.wbs.save(replace(node, name="Structure phase 2"), expected_revision=node.record_revision)
    # A WBS-only edit is refused outright, so give the merge an activity band to apply.
    _bump(stack, reflection_id, "A100", duration_value=Decimal("6"))

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    source_node = stack.wbs.get(BackendScope(PREVIEW_TENANT_ID, SOURCE, 0), "WBS-STRUCT")
    assert source_node is not None and source_node.name == "Structure"
    wbs_rows = [item for item in result["not_applied"] if item["domain"] == DOMAIN_WBS]
    assert wbs_rows and wbs_rows[0]["reason"] == BAND_WITHOUT_CHECKBOX_REASON
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("6")


def test_a_project_band_change_is_not_applied(stack: Harness) -> None:
    session_id, reflection_id = _edited(stack)
    summary = stack.store.get_for_tenant(PREVIEW_TENANT_ID, reflection_id)
    assert summary is not None
    stack.lifecycle.update_project(
        session_id,
        reflection_id,
        name=summary.name,
        description="Fast-track study",
        expected_revision=summary.settings_revision,
        now=stack.clock(),
    )

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    source = stack.store.get_for_tenant(PREVIEW_TENANT_ID, SOURCE)
    assert source is not None and source.description != "Fast-track study"
    project_rows = [item for item in result["not_applied"] if item["domain"] == DOMAIN_PROJECT]
    assert project_rows and project_rows[0]["status"] == STATUS_UPDATED


def test_a_renamed_activity_id_becomes_a_new_source_record(stack: Harness) -> None:
    """p.21: after changing A1000 to A1005 in the reflection, "the source project now
    contains two activities, A1000 and A1005, which are identical except for the
    Activity ID"."""

    session_id, reflection_id = _plain_reflection(stack)
    _drop_relationship(stack, reflection_id, "REL-1")
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    original = stack.activities.get(scope, "A100")
    assert original is not None
    stack.activities.save(replace(original, activity_id="A105"), expected_revision=0)
    _delete_activity(stack, reflection_id, "A100")

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    kept = _activity(stack, SOURCE, "A100")
    added = _activity(stack, SOURCE, "A105")
    assert kept is not None and added is not None
    assert added.name == kept.name
    assert added.duration_value == kept.duration_value
    assert added.wbs_id == kept.wbs_id
    assert added.activity_id != kept.activity_id
    assert [item["entity_id"] for item in result["manual_deletion_required"]] == ["A100"]


def test_scheduling_dates_hidden_from_the_grid_are_applied_and_recorded(
    stack: Harness,
) -> None:
    """p.25: "Scheduling related date fields are not shown in the preview but may be
    updated upon merging changes" — so the merge applies them and the journal lists them
    instead of staying silent about an invisible write."""

    session_id, reflection_id = _edited(stack, ("A100", {"planned_finish": date(2026, 12, 20)}))

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert result["scheduling_fields_applied"] == ["A100.planned_finish"]
    assert _activity(stack, SOURCE, "A100").planned_finish == date(2026, 12, 20)
    assert any("Scheduling related date fields" in note for note in result["warnings"])
    assert "A100.planned_finish" in _journal(stack, reflection_id)[0].detail[
        "scheduling_fields_applied"
    ]


def test_a_reflection_activity_on_a_reflection_only_wbs_is_refused(stack: Harness) -> None:
    """A new activity under a WBS element only the reflection has cannot be merged: WBS
    changes have no check box (p.21), so the refusal names what to create."""

    session_id, reflection_id = _edited(stack)
    reflection_scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    node = stack.wbs.get(reflection_scope, "WBS-STRUCT")
    assert node is not None
    stack.wbs.save(
        replace(node, wbs_id="WBS-EXTRA", code="1.9", name="Extra", record_revision=0),
        expected_revision=0,
    )
    stack.activities.save(
        ActivityMaster(
            scope=reflection_scope,
            activity_id="A130",
            duration_value=Decimal("3"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Survey",
            wbs_id="WBS-EXTRA",
        ),
        expected_revision=0,
    )

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_MERGE_WBS_REFERENCE_MISSING"
    assert refused.value.detail["activity_id"] == "A130"
    assert _activity(stack, SOURCE, "A130") is None


def test_a_relationship_to_an_unmarked_activity_is_refused(stack: Harness) -> None:
    """Marking the logic band but not the new activity would leave the source with a
    relationship pointing at nothing, so the whole merge is refused."""

    session_id, reflection_id = _edited(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    _added_activity(stack, reflection_id, "A120")
    stack.relationships.save(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-2",
            predecessor_id="A110",
            successor_id="A120",
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )
    service = _merge_service(stack)

    with pytest.raises(ScenarioError) as refused:
        service.merge(
            session_id, reflection_id, selection={"activity_ids": ["A110"]}, now=stack.clock()
        )

    assert refused.value.code == "SCENARIO_MERGE_ENDPOINT_MISSING"
    assert refused.value.detail["missing_activity_ids"] == ("A120",)
    assert _relationship_ids(stack, SOURCE) == ["REL-1"]
    # Marking both bands is what the refusal tells the user to do.
    assert "coverage" in service.merge(session_id, reflection_id, now=stack.clock())


# --------------------------------------------------- prior to / after merging (p.22)


def test_the_prior_to_merge_baseline_is_named_project_name_dash_bx(stack: Harness) -> None:
    """p.22: the copy is "a baseline in the source project with the name of the project
    with - Bx appended to it, where x is an incremented number"."""

    session_id, reflection_id = _edited(stack)
    baseline_api, stub = _baseline_api(stack)
    service = _merge_service(stack, baseline_capture=baseline_api)

    result = service.merge(
        session_id, reflection_id, options={"baseline_copy": True}, now=stack.clock()
    )

    assert result["baseline"] == {
        "requested": True,
        "created": True,
        "baseline_id": "B1",
        "name": "Tower Block A - B1",
        "currency": "USD",
        "activities": 0,
        "replayed": False,
        "excluded_activity_ids": [],
    }
    scope, request, auth = stub.requests[0]
    assert scope.project_id == SOURCE, "the rollback copy belongs to the source project"
    assert request.name == "Tower Block A - B1"
    # No currency was offered, so the capture is left to detect one from the source's own
    # cost rows, which is what its boundary does (DEC-012).
    assert request.currency is None
    assert auth.project_id == SOURCE

    # A second reflection of the same source increments x over what the source holds.
    second_id = stack.service.create_reflection(session_id, SOURCE, now=stack.clock())[
        "scenario"
    ]["project_id"]
    _bump(stack, second_id, "A110", duration_value=Decimal("20"))

    again = service.merge(session_id, second_id, options={"baseline_copy": True}, now=stack.clock())

    assert again["baseline"]["name"] == "Tower Block A - B2"
    stored = stack.repositories.baselines.list(BackendScope(PREVIEW_TENANT_ID, SOURCE, 0))
    assert [item.name for item in stored] == ["Tower Block A - B1", "Tower Block A - B2"]


def test_a_baseline_currency_override_reaches_the_capture(stack: Harness) -> None:
    """DEC-012: the caller may state what the capture's own page lets it state.

    The merge never invents a currency: an explicit one is forwarded to the boundary and
    reported back, and a malformed one is refused as an invalid option before any write.
    """

    session_id, reflection_id = _edited(stack)
    baseline_api, stub = _baseline_api(stack)
    service = _merge_service(stack, baseline_capture=baseline_api)

    result = service.merge(
        session_id,
        reflection_id,
        options={"baseline_copy": True, "baseline_currency": "EUR"},
        now=stack.clock(),
    )

    assert stub.requests[0][1].currency == "EUR"
    assert result["baseline"]["currency"] == "USD", "what the capture stored is reported"

    for received in ("usd", "UU", "", 7, "USDD"):
        # A fresh reflection each time: the merge's own state gate runs first, so an
        # already-merged reflection would answer with that refusal instead.
        other_id = stack.service.create_reflection(session_id, SOURCE, now=stack.clock())[
            "scenario"
        ]["project_id"]
        _bump(stack, other_id, "A110", duration_value=Decimal("20"))
        with pytest.raises(ScenarioError) as refused:
            service.merge(
                session_id,
                other_id,
                options={"baseline_copy": True, "baseline_currency": received},
                now=stack.clock(),
            )
        assert refused.value.code == "SCENARIO_OPTION_INVALID", received
        assert refused.value.detail["option"] == "baseline_currency", received
    assert len(stub.requests) == 1, "a refused option must not reach the capture"


def test_a_documented_capture_refusal_is_not_reported_as_a_failed_write(
    stack: Harness,
) -> None:
    """The preview promised a rollback copy the source cannot provide.

    A project with no cost currency is a precondition the user can act on (add cost data,
    state a currency, or clear the box), so it surfaces as a refusal with the capture's
    own code — not as the 500-class "the write failed" that an unexpected error is.
    """

    class _NoCurrencyService(_CaptureService):
        def capture(self, scope, request, *, auth_context=None):
            raise P6BaselineCaptureError("BASELINE_CAPTURE_CURRENCY_REQUIRED")

    session_id, reflection_id = _edited(stack)
    before = _activity(stack, SOURCE, "A100")
    service = _merge_service(
        stack, baseline_capture=P6BaselineCaptureAPI(_NoCurrencyService(stack), stack.policy)
    )

    with pytest.raises(ScenarioError) as refused:
        service.merge(
            session_id, reflection_id, options={"baseline_copy": True}, now=stack.clock()
        )

    assert refused.value.code == "SCENARIO_BASELINE_COPY_REFUSED"
    assert refused.value.detail["capture_code"] == "BASELINE_CAPTURE_CURRENCY_REQUIRED"
    assert refused.value.detail["baseline_name"] == "Tower Block A - B1"
    assert _activity(stack, SOURCE, "A100").record_revision == before.record_revision
    assert stack.scenarios.list_merges(PREVIEW_TENANT_ID, reflection_id) == ()


def test_a_requested_baseline_without_the_surface_refuses_the_merge(stack: Harness) -> None:
    """Proceeding without the rollback copy the user asked for would be the worst
    available answer, so the merge is refused and the source stays untouched."""

    session_id, reflection_id = _edited(stack)
    before = _activity(stack, SOURCE, "A100")

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(
            session_id, reflection_id, options={"baseline_copy": True}, now=stack.clock()
        )

    assert refused.value.code == "SCENARIO_BASELINE_SURFACE_UNAVAILABLE"
    assert _activity(stack, SOURCE, "A100") == before


def test_the_legacy_after_merging_flags_are_refused(stack: Harness) -> None:
    """The dialog's After merging radio carries Delete and Replace as after_merging
    values, so the old delete_reflection/replace_reflection flags name those routes."""

    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)
    expected = {
        "delete_reflection": "after_merging='delete'",
        "replace_reflection": "after_merging='replace'",
    }
    for option, marker in expected.items():
        with pytest.raises(ScenarioError) as refused:
            service.merge(session_id, reflection_id, options={option: True}, now=stack.clock())
        assert refused.value.code == "SCENARIO_OPTION_UNSUPPORTED"
        assert marker in refused.value.detail["reason"]

    with pytest.raises(ScenarioError) as unknown:
        service.merge(session_id, reflection_id, options={"copy_risks": True}, now=stack.clock())
    assert unknown.value.code == "SCENARIO_OPTION_UNKNOWN"
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("10")


def test_the_post_merge_instruction_cites_printed_p23_and_carries_a_key(stack: Harness) -> None:
    """G57535-02 printed p.23 of 61, the first Note under "Merge the changes".

    "We suggest opening and scheduling the source project after merging changes into
    it" (corpus 15576-15577, sheet footer `Page 23 of 61` at 15610). Two things are
    pinned because the interface needs both: the sentence names the page it comes from
    -- it cited p.22 until this was measured, and p.22's body is the After-merging
    check boxes (15540-15547, footer at 15554) -- and it arrives beside a stable id,
    so a Persian operator reads the advice instead of the journalled English.
    """

    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    preview = service.merge(session_id, reflection_id, dry_run=True, now=stack.clock())
    applied = service.merge(
        session_id, reflection_id, run_id=preview["run_id"], now=stack.clock()
    )

    assert preview["next_action_keys"] == ["open_and_schedule_source"], preview
    assert applied["next_action_keys"] == ["open_and_schedule_source"], applied
    for label, result in (("preview", preview), ("apply", applied)):
        sentences = result["next_actions"]
        keys = result["next_action_keys"]
        assert len(sentences) == len(keys), (label, sentences, keys)
        assert sentences[0].startswith("Open and schedule the source project"), (label, sentences)
        assert "G57535-02 p.23" in sentences[0], (label, sentences)
        assert all("p.22" not in note for note in sentences), (label, sentences)

    # The journal row keeps the same pair, so the merge log and the answer the operator
    # was shown cannot drift apart afterwards.
    logged = service.merge_history(session_id, reflection_id, now=stack.clock())["merges"][0]
    assert logged["detail"]["next_action_keys"] == applied["next_action_keys"], logged
    assert logged["detail"]["next_actions"] == applied["next_actions"], logged


def test_a_manual_deletion_extends_the_instruction_pair_in_order(stack: Harness) -> None:
    """The second instruction joins both lists together, or neither.

    p.113's "you will have to manually delete them from the source project" is only an
    instruction when a merge actually left a record behind. Whether one applies is the
    service's decision; the interface reads the ids it sends (DEC-014), so the order and
    the membership of the two lists are the contract.
    """

    session_id, reflection_id = _edited(stack)
    _delete_activity(stack, reflection_id, "A110")

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert [item["entity_id"] for item in result["manual_deletion_required"]] == ["A110"], result
    assert result["next_action_keys"] == [
        "open_and_schedule_source",
        "delete_listed_records_manually",
    ], result
    assert len(result["next_actions"]) == 2, result
    assert "manually" in result["next_actions"][1], result
    assert "p.113" in result["next_actions"][1], result


def test_merge_warnings_are_answered_with_their_ids_in_the_order_said(
    stack: Harness,
) -> None:
    """Every note the merge says is a note the dialog can name.

    The sentences come from four places and one engine limit: DEC-001's indistinguishable
    relationship removal; the records a merge leaves behind, p.113 of 187, corpus 33852-33854; the
    baseline the dialog is told to offer ("Mark the Create a copy of the source project as a
    baseline if you would like to create a baseline in the source project with the name of the
    project with - Bx appended to it", p.22 of 61, corpus 15534-15536, footer at 15554); and the
    dates the preview hides ("Scheduling related date fields are not shown in the preview but may
    be updated upon merging changes", p.25 of 61, corpus 15698-15699, footer at 15718). Each page
    address is written beside the corpus band that proves it, because the checker pairs a cite with
    the band on its own line and reads a band wrapped to the next line against the neighbouring
    sentence. The interface translates from the id and never from the English it is paired with
    (DEC-008), so the pairing itself is the contract: same length, same order, no id that is not one
    of the four, and no note the id list has swallowed.
    """

    session_id, reflection_id = _edited(stack, ("A100", {"planned_finish": date(2026, 12, 20)}))
    _drop_relationship(stack, reflection_id, "REL-1")
    _delete_activity(stack, reflection_id, "A110")

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    keys, notes = result["warning_keys"], result["warnings"]
    assert len(keys) == len(notes), (keys, notes)
    canonical = [
        RELATIONSHIP_REMOVAL_WARNING,
        MANUAL_DELETION_WARNING,
        NO_PRIOR_BASELINE_WARNING,
        SCHEDULING_FIELDS_WARNING,
    ]
    assert [key for key in canonical if key in keys] == keys, (keys, canonical)
    # All four are owed here: a relationship removed with no baseline to undo it, a record the
    # merge leaves in the source, the missing rollback copy, and the date the preview hides — the
    # planned-finish edit, which the same answer lists under `scheduling_fields_applied`.
    assert keys == canonical, keys
    assert result["scheduling_fields_applied"] == ["A100.planned_finish"], result
    paired = dict(zip(keys, notes))
    assert "DEC-001" in paired[RELATIONSHIP_REMOVAL_WARNING], paired
    assert "manual_deletion_required" in paired[MANUAL_DELETION_WARNING], paired
    assert "prior-to-merge baseline" in paired[NO_PRIOR_BASELINE_WARNING], paired
    assert paired[SCHEDULING_FIELDS_WARNING].endswith(
        ", ".join(result["scheduling_fields_applied"])
    ), (paired[SCHEDULING_FIELDS_WARNING], result["scheduling_fields_applied"])


def test_the_warning_ids_keep_the_preview_tense_and_reach_the_journal(
    stack: Harness,
) -> None:
    """A preview warns about what *would* happen; the apply about what did — same ids.

    The sentences differ only in tense, which is exactly what the ids are for: the dialog
    cannot re-derive whether it is looking at a preview, and the journal row has to carry the
    same pair the operator was shown so the two surfaces cannot drift after the write
    (DEC-014).
    """

    session_id, reflection_id = _edited(
        stack, ("A100", {"planned_finish": date(2026, 12, 20)})
    )
    service = _merge_service(stack)

    preview = service.merge(session_id, reflection_id, dry_run=True, now=stack.clock())
    applied = service.merge(
        session_id, reflection_id, run_id=preview["run_id"], now=stack.clock()
    )

    assert preview["warning_keys"] == applied["warning_keys"], (preview, applied)
    pre = dict(zip(preview["warning_keys"], preview["warnings"]))
    post = dict(zip(applied["warning_keys"], applied["warnings"]))
    assert "would be updated" in pre[SCHEDULING_FIELDS_WARNING], pre
    assert "were updated" in post[SCHEDULING_FIELDS_WARNING], post
    assert "would have no" in pre[NO_PRIOR_BASELINE_WARNING], pre
    assert "has no" in post[NO_PRIOR_BASELINE_WARNING], post

    logged = _journal(stack, reflection_id)[0].detail
    assert logged["warning_keys"] == applied["warning_keys"], logged
    assert logged["warnings"] == applied["warnings"], logged


def test_marking_the_prior_baseline_retires_exactly_the_notes_that_ask_for_it(
    stack: Harness,
    other_stack: Harness,
) -> None:
    """An id is sent because a sentence was said, never the other way round.

    "Mark the Create a copy of the source project as a baseline if you would like to create a
    baseline in the source project with the name of the project with - Bx appended to it" (corpus
    15534-15536, sheet footer `Page 22 of 61` at 15554) names the box the rollback note points at,
    so a marked box retires that note and the removal note whose only remedy it is. The date the
    preview hides is owed regardless, and the id list has to follow the sentences rather than lead
    them: an entry with no sentence of its own would make the dialog translate a note the service
    never wrote.

    The two halves run on two stacks because they have to be two worlds: the marked merge must
    start from the same untouched source the unmarked one started from, not from the source the
    unmarked merge had already written into. Both compositions carry the baseline capture stub, so
    the only difference between them is the box.
    """

    unmarked_session, unmarked_id = _edited(stack, ("A100", {"planned_finish": date(2026, 12, 20)}))
    marked_session, marked_id = _edited(
        other_stack, ("A100", {"planned_finish": date(2026, 12, 20)})
    )
    _drop_relationship(stack, unmarked_id, "REL-1")
    _drop_relationship(other_stack, marked_id, "REL-1")

    unmarked_capture, _unmarked_stub = _baseline_api(stack)
    marked_capture, _marked_stub = _baseline_api(other_stack)

    unmarked = _merge_service(stack, baseline_capture=unmarked_capture).merge(
        unmarked_session, unmarked_id, now=stack.clock()
    )
    marked = _merge_service(other_stack, baseline_capture=marked_capture).merge(
        marked_session, marked_id, options={"baseline_copy": True}, now=other_stack.clock()
    )

    for label, result in (("unmarked", unmarked), ("marked", marked)):
        assert len(result["warning_keys"]) == len(result["warnings"]), (label, result)

    assert [RELATIONSHIP_REMOVAL_WARNING, NO_PRIOR_BASELINE_WARNING] == [
        key for key in unmarked["warning_keys"]
        if key in (RELATIONSHIP_REMOVAL_WARNING, NO_PRIOR_BASELINE_WARNING)
    ], unmarked["warning_keys"]
    assert RELATIONSHIP_REMOVAL_WARNING not in marked["warning_keys"], marked["warning_keys"]
    assert NO_PRIOR_BASELINE_WARNING not in marked["warning_keys"], marked["warning_keys"]
    # The hidden dates are not the baseline's business: the box retires two notes, not the third.
    assert SCHEDULING_FIELDS_WARNING in marked["warning_keys"], marked["warning_keys"]
    assert set(marked["warning_keys"]) < set(unmarked["warning_keys"]), (
        unmarked["warning_keys"], marked["warning_keys"],
    )
    assert marked["warnings"], marked


def test_a_successful_merge_keeps_the_reflection_and_journals_the_choice(
    stack: Harness,
) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    result = service.merge(session_id, reflection_id, now=stack.clock())

    assert result["after_merging"] == {
        "requested": AFTER_KEEP,
        "applied": AFTER_KEEP,
    }
    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert record is not None
    assert record.status == SCENARIO_MERGED
    assert record.merged_at == NOW
    history = service.merge_history(session_id, reflection_id, now=stack.clock())
    assert [item["outcome"] for item in history["merges"]] == ["applied"]
    detail = history["merges"][0]["detail"]
    assert detail["selection"]["marked_activity_ids"] == ["A100"]
    assert detail["counts"]["activities_updated"] == 1
    assert detail["atomic"] is True
    assert detail["next_actions"][0].startswith("Open and schedule the source project")


def test_replace_reflection_refreshes_the_reflection_from_the_post_merge_source(
    stack: Harness,
) -> None:
    """Help's Replace reflection outcome (DEC-021) leaves an updated reflection based on
    the current source data after the merge, keeping the original reflection's baselines."""

    session_id, reflection_id = _edited(
        stack,
        ("A100", {"duration_value": Decimal("8")}),
        ("A110", {"duration_value": Decimal("7")}),
    )
    _added_activity(stack, reflection_id, "A999")
    reflection_scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    stack.repositories.baselines.upsert(
        P6Baseline(
            scope=reflection_scope,
            baseline_id="B-REFL",
            name="Reflection original baseline",
            baseline_type="PRIMARY",
            source_revision=0,
            created_at=NOW.isoformat(),
        )
    )
    service = _merge_service(stack)

    # Only A100 is marked: A110's reflection edit and the added A999 are not merged,
    # so the refreshed reflection has to come back as the source now is, not as it was.
    result = service.merge(
        session_id,
        reflection_id,
        selection={"activity_ids": ["A100"]},
        options={"after_merging": AFTER_REPLACE},
        now=stack.clock(),
    )

    assert result["after_merging"]["requested"] == AFTER_REPLACE
    assert result["after_merging"]["applied"] == AFTER_REPLACE
    refresh = result["after_merging"]["reflection_refresh"]
    assert refresh["activities_removed"] == 3
    assert refresh["activities_copied"] == 2
    assert refresh["relationships_removed"] == 1
    assert refresh["relationships_copied"] == 1
    assert refresh["wbs_elements_removed"] == 1
    assert refresh["wbs_elements_copied"] == 1
    assert refresh["milestones_copied"] == 2
    assert refresh["baselines_preserved"] == 1

    # The merge reached the source for the marked row only.
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("8")
    assert _activity(stack, SOURCE, "A110").duration_value == Decimal("5")
    assert _activity(stack, SOURCE, "A999") is None
    # The reflection now mirrors the source post-merge: the unmarked A110 edit and the
    # reflection-only A999 are gone, and the copied logic link is back.
    assert _activity(stack, reflection_id, "A100").duration_value == Decimal("8")
    assert _activity(stack, reflection_id, "A110").duration_value == Decimal("5")
    assert _activity(stack, reflection_id, "A999") is None
    assert _relationship_ids(stack, reflection_id) == ["REL-1"]
    reflection_wbs_ids = [item.wbs_id for item in stack.wbs.list(reflection_scope)]
    assert len(reflection_wbs_ids) == 2
    assert "WBS-STRUCT" in reflection_wbs_ids
    milestones = stack.wbs.list_milestones(reflection_scope, "WBS-STRUCT")
    assert [item.milestone_id for item in milestones] == ["MS-1", "MS-2"]
    # Baselines stay exactly the reflection's own (the Replace reflection note).
    assert [item.baseline_id for item in stack.repositories.baselines.list(reflection_scope)] == [
        "B-REFL"
    ]

    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert record is not None
    assert record.status == SCENARIO_OPEN
    assert record.merged_at is None and record.merged_by is None
    history = service.merge_history(session_id, reflection_id, now=stack.clock())
    assert [item["outcome"] for item in history["merges"]] == ["applied"]
    detail = history["merges"][0]["detail"]
    assert detail["after_merging"]["requested"] == AFTER_REPLACE
    assert detail["after_merging"]["applied"] == AFTER_REPLACE
    assert detail["after_merging"]["reflection_refresh"] == refresh

    # A refreshed reflection equals its source, so a fresh preview has nothing to merge.
    with pytest.raises(ScenarioError) as nothing:
        service.merge(session_id, reflection_id, dry_run=True, now=stack.clock())
    assert nothing.value.code == "SCENARIO_NOTHING_TO_MERGE"


def test_replace_reflection_is_a_preview_no_op_until_applied(stack: Harness) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)
    before_source = _activity(stack, SOURCE, "A100")

    preview = service.merge(
        session_id,
        reflection_id,
        options={"after_merging": AFTER_REPLACE},
        dry_run=True,
        now=stack.clock(),
    )

    assert preview["dry_run"] is True
    assert preview["after_merging"] == {"requested": AFTER_REPLACE, "applied": "none"}
    assert _activity(stack, SOURCE, "A100") == before_source
    assert _activity(stack, reflection_id, "A100").duration_value == Decimal("8")
    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert record is not None and record.status == SCENARIO_OPEN


def test_a_failed_reflection_refresh_rolls_the_merge_back(stack: Harness) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    def _boom(**_: object) -> dict:
        raise RuntimeError("refresh exploded")

    service._refresh_reflection = _boom  # type: ignore[method-assign]
    with pytest.raises(ScenarioError) as failed:
        service.merge(
            session_id,
            reflection_id,
            options={"after_merging": AFTER_REPLACE},
            now=stack.clock(),
        )

    assert failed.value.code == "SCENARIO_MERGE_APPLY_FAILED"
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("10")
    assert _activity(stack, reflection_id, "A100").duration_value == Decimal("8")
    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert record is not None and record.status == SCENARIO_OPEN
    assert [item.outcome for item in stack.scenarios.list_merges(PREVIEW_TENANT_ID, reflection_id)] == [
        "failed"
    ]


def test_xer_backup_is_taken_before_the_merge_and_round_trips_through_the_xer_codec(
    stack: Harness,
) -> None:
    """The Prior to merging .xer backup captures the source before the merge writes."""

    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    result = service.merge(
        session_id, reflection_id, options={"xer_backup": True}, now=stack.clock()
    )

    backup = result["xer_backup"]
    assert backup["requested"] is True
    assert backup["created"] is True
    assert backup["would_create"] is False
    assert backup["format"] == "XER_PROJECT"
    assert backup["encoding"] == "utf-8"
    assert backup["name"].startswith(f"{SOURCE}-backup-")
    assert backup["name"].endswith(".xer")
    assert backup["bytes"] == len(backup["content"].encode("utf-8"))
    assert len(backup["sha256"]) == 64
    assert backup["tables"] == {
        "PROJECT": 1,
        "PROJWBS": 2,
        "WBSMILESTONE": 2,
        "TASK": 2,
        "TASKPRED": 1,
    }

    rows = P6XerCodec().decode(backup["content"], stack.scope(SOURCE))
    tables: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        tables.setdefault(str(row.extensions["p6.xer.table"]), []).append(dict(row.values))
    assert tables["PROJECT"][0]["proj_id"] == SOURCE
    tasks = {str(row["task_id"]): row for row in tables["TASK"]}
    assert tasks["A100"]["task_code"] == "A100"
    assert tasks["A100"]["duration_value"] == "10", "the backup is the pre-merge source"
    assert tasks["A110"]["duration_value"] == "5"
    pred = tables["TASKPRED"][0]
    assert pred["task_pred_id"] == "REL-1"
    assert pred["pred_task_id"] == "A100"
    assert pred["task_id"] == "A110"
    assert +Decimal(str(pred["lag_val"])) == Decimal("2")

    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("8")
    journal = _journal(stack, reflection_id)
    assert len(journal) == 1
    detail = journal[0].detail
    assert "content" not in detail["xer_backup"]
    assert detail["xer_backup"]["sha256"] == backup["sha256"]
    assert detail["xer_backup"]["name"] == backup["name"]


def test_xer_backup_preview_names_the_file_without_encoding_or_writing(
    stack: Harness,
) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    preview = service.merge(
        session_id,
        reflection_id,
        dry_run=True,
        options={"xer_backup": True},
        now=stack.clock(),
    )

    backup = preview["xer_backup"]
    assert backup["requested"] is True
    assert backup["created"] is False
    assert backup["would_create"] is True
    assert backup["name"].endswith(".xer")
    assert "content" not in backup
    assert "sha256" not in backup
    assert backup["tables"]["TASK"] == 2
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("10")


def test_a_failed_xer_backup_prevents_the_merge(stack: Harness, monkeypatch) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    def _boom(**_: object) -> dict:
        raise RuntimeError("backup exploded")

    monkeypatch.setattr("construction_pm.scenario_merge.build_xer_backup", _boom)
    with pytest.raises(ScenarioError) as failed:
        service.merge(
            session_id,
            reflection_id,
            options={"xer_backup": True},
            now=stack.clock(),
        )

    assert failed.value.code == "SCENARIO_XER_BACKUP_FAILED"
    assert failed.value.detail["reason"] == "backup exploded"
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("10")
    assert _journal(stack, reflection_id) == ()


def test_delete_reflection_removes_the_merged_reflection_project_and_its_rows(
    stack: Harness,
) -> None:
    """DEC-023: Delete reflection removes the merged reflection from the register and
    every project-scoped store row it owns, inside the merge transaction."""

    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    result = service.merge(
        session_id, reflection_id, options={"after_merging": AFTER_DELETE}, now=stack.clock()
    )

    assert result["after_merging"]["requested"] == AFTER_DELETE
    assert result["after_merging"]["applied"] == AFTER_DELETE
    deletion = result["after_merging"]["reflection_deletion"]
    assert deletion["deleted"] is True
    assert deletion["project_id"] == reflection_id
    removed = deletion["removed"]
    assert removed.get("preview_project") == 1
    assert removed.get("activity_master", 0) >= 2
    assert removed.get("wbs_master", 0) >= 2
    assert removed.get("scenario_reflection") == 1
    assert result["scenario"]["status"] == "merged"

    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("8")
    assert _activity(stack, reflection_id, "A100") is None
    with pytest.raises(ProjectLifecycleError) as missing:
        stack.lifecycle.get_project(session_id, reflection_id, now=stack.clock())
    assert str(missing.value) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
    assert stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id) is None
    listed = stack.service.list_for_source(session_id, SOURCE, now=stack.clock())
    assert listed["reflections"] == ()

    leftover: dict[str, int] = {}
    tables = [
        str(row[0])
        for row in stack.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    ]
    for table in tables:
        if table == "scenario_merge":
            # The append-only merge journal survives the deleted reflection (DEC-008).
            continue
        columns = {
            str(row[1])
            for row in stack.connection.execute(f'PRAGMA table_info("{table}")').fetchall()
        }
        if "tenant_id" not in columns:
            continue
        for column in ("project_id", "scenario_project_id"):
            if column not in columns:
                continue
            count = int(
                stack.connection.execute(
                    f'SELECT COUNT(*) FROM "{table}" WHERE tenant_id=? AND "{column}"=?',
                    (PREVIEW_TENANT_ID, reflection_id),
                ).fetchone()[0]
            )
            if count:
                leftover[table] = count
    assert leftover == {}, leftover
    journal = _journal(stack, reflection_id)
    assert [item.outcome for item in journal] == ["applied"]
    assert journal[0].detail["after_merging"]["applied"] == AFTER_DELETE


def test_delete_reflection_is_a_preview_no_op_until_applied(stack: Harness) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)
    before_source = _activity(stack, SOURCE, "A100")

    preview = service.merge(
        session_id,
        reflection_id,
        options={"after_merging": AFTER_DELETE},
        dry_run=True,
        now=stack.clock(),
    )

    assert preview["dry_run"] is True
    assert preview["after_merging"] == {"requested": AFTER_DELETE, "applied": "none"}
    assert _activity(stack, SOURCE, "A100") == before_source
    assert _activity(stack, reflection_id, "A100").duration_value == Decimal("8")
    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert record is not None and record.status == SCENARIO_OPEN


def test_a_failed_reflection_delete_rolls_the_merge_back(stack: Harness, monkeypatch) -> None:
    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)

    def _boom(*_: object, **__: object) -> dict:
        raise RuntimeError("delete exploded")

    monkeypatch.setattr(stack.lifecycle, "delete_project", _boom)
    with pytest.raises(ScenarioError) as failed:
        service.merge(
            session_id,
            reflection_id,
            options={"after_merging": AFTER_DELETE},
            now=stack.clock(),
        )

    assert failed.value.code == "SCENARIO_MERGE_APPLY_FAILED"
    assert _activity(stack, SOURCE, "A100").duration_value == Decimal("10")
    assert _activity(stack, reflection_id, "A100").duration_value == Decimal("8")
    record = stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id)
    assert record is not None and record.status == SCENARIO_OPEN
    assert [item.outcome for item in stack.scenarios.list_merges(PREVIEW_TENANT_ID, reflection_id)] == [
        "failed"
    ]


# ------------------------------------------------------------- atomicity and evidence


def test_a_failed_write_leaves_no_partial_change_and_journals_the_attempt(
    stack: Harness,
) -> None:
    """p.25 answers a failed merge with "the merge process failed" plus a log, not a
    half-applied project: the transaction rolls back and the attempt is recorded."""

    session_id, reflection_id = _edited(stack)
    reflection_scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    relationship = stack.relationships.get(reflection_scope, "REL-1")
    assert relationship is not None
    stack.relationships.save(
        replace(relationship, lag_value=Decimal("5")), expected_revision=relationship.record_revision
    )
    before_activity = _activity(stack, SOURCE, "A100")
    service = _merge_service(stack, relationship_api=_FailingRelationshipAPI(stack))
    stack.audit.events.clear()

    with pytest.raises(ScenarioError) as refused:
        service.merge(session_id, reflection_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_MERGE_APPLY_FAILED"
    assert refused.value.detail["failure"]["code"] == "SCENARIO_MERGE_RELATIONSHIP_WRITE_REJECTED"
    assert _activity(stack, SOURCE, "A100") == before_activity, "the activity write rolled back"
    assert stack.relationships.get(
        BackendScope(PREVIEW_TENANT_ID, SOURCE, 0), "REL-1"
    ).lag_value == Decimal("2")
    assert stack.scenarios.get(PREVIEW_TENANT_ID, reflection_id).status == SCENARIO_OPEN
    journals = _journal(stack, reflection_id)
    assert [item.outcome for item in journals] == ["failed"]
    assert journals[0].detail["source_changed"] is False
    assert journals[0].detail["planned_operations"] == ["activity.update", "relationship.update"]
    assert any(event["action"] == "scenario.merge.failed" for event in stack.audit.events)


def test_the_merge_writes_through_the_p6_boundaries(stack: Harness) -> None:
    """No repository write from this service: the same application boundary the browser
    uses, so its permission, checkout and validation rules still apply."""

    session_id, reflection_id = _edited(stack)
    source_record = _activity(stack, SOURCE, "A100")
    assert source_record is not None
    recorder = _RecordingActivityAPI(stack)

    result = _merge_service(stack, activity_api=recorder).merge(
        session_id, reflection_id, now=stack.clock()
    )

    assert recorder.calls == [("activity.update", "A100")]
    assert result["records"][0]["record_revision_before"] == source_record.record_revision
    assert result["records"][0]["record_revision_after"] == source_record.record_revision + 1
    assert _activity(stack, SOURCE, "A100").record_revision == source_record.record_revision + 1


def test_the_journal_records_the_run_and_the_revisions_it_guarded(stack: Harness) -> None:
    """CMP-01 §64: the merge is its own identified event, and DEC-001 says a schedule
    write does not move the source revision — the journal records the read, not an
    assumption."""

    session_id, reflection_id = _edited(stack)
    assert stack.scenarios.latest_run(PREVIEW_TENANT_ID, reflection_id, kind=RUN_DIFFERENCE) is None
    service = _merge_service(stack)

    result = service.merge(session_id, reflection_id, now=stack.clock())

    stored = stack.scenarios.get_run(PREVIEW_TENANT_ID, result["run_id"])
    assert stored is not None and stored.kind == RUN_DIFFERENCE
    journal = _journal(stack, reflection_id)[0]
    assert journal.run_id == result["run_id"]
    assert journal.source_revision_before == 0
    assert journal.source_revision_after == 0, "schedule writes do not move the revision"
    assert journal.reflection_revision == 0
    assert journal.actor_user_id == "author-1"


def test_a_stale_difference_run_is_refused_and_names_the_recomputed_one(stack: Harness) -> None:
    """CMP-01 §167: a saved run must not be re-executed against data that has moved. The
    merge answers with the run it actually computed."""

    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)
    marked = service._differences.compare(session_id, reflection_id, now=stack.clock())
    run_id = marked["run"]["run_id"]
    _bump(stack, reflection_id, "A110", duration_value=Decimal("14"))

    with pytest.raises(ScenarioError) as refused:
        service.merge(session_id, reflection_id, run_id=run_id, now=stack.clock())

    assert refused.value.code == "SCENARIO_RUN_STALE"
    assert "the difference grid itself is no longer the stored one" in refused.value.detail["reasons"]
    recomputed = refused.value.detail["recomputed_run_id"]
    assert recomputed != run_id

    result = service.merge(session_id, reflection_id, run_id=recomputed, now=stack.clock())
    assert result["run_id"] == recomputed
    assert _activity(stack, SOURCE, "A110").duration_value == Decimal("14")


def test_an_unknown_run_id_is_refused(stack: Harness) -> None:
    session_id, reflection_id = _edited(stack)

    with pytest.raises(ScenarioError) as refused:
        _merge_service(stack).merge(session_id, reflection_id, run_id="diff-nope", now=stack.clock())

    assert refused.value.code == "SCENARIO_RUN_NOT_FOUND"


def test_the_journal_reports_what_the_difference_run_did_not_look_at(stack: Harness) -> None:
    """CMP-01 §29: a merge must say what it did not compare, in the same terms as the
    difference run it came from."""

    session_id, reflection_id = _edited(stack)

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    coverage = result["coverage"]
    assert DOMAIN_RELATIONSHIPS in coverage["compared_domains"]
    assert "risks" in coverage["not_compared"]
    journal = _journal(stack, reflection_id)[0]
    # The journal stores canonical JSON, so a tuple comes back as a list.
    stored = journal.detail["coverage"]
    assert list(stored["compared_domains"]) == list(coverage["compared_domains"])
    assert stored["not_compared"] == coverage["not_compared"]


# ------------------------------------- whole-record rows in the grid (p.113 of 187)


def test_an_added_activity_gets_a_grid_line_of_its_own(stack: Harness) -> None:
    """p.113: the Status column can say *Added* — “Added: Indicates the field and its
    corresponding value is present in the reflection, but not in the source project.” An
    added activity carries no field differences, so the record itself has to be the line --
    and it has to offer the box the plan will honour, because ``mergeRequest`` sends exactly
    the ids the grid offered."""

    session_id, reflection_id = _edited(stack)
    _added_activity(stack, reflection_id, "A900")

    result = _merge_service(stack).merge(
        session_id, reflection_id, dry_run=True, now=stack.clock()
    )

    added = [line for line in result["grid"] if line["status"] == "Added"]
    assert [line["entity_id"] for line in added] == ["A900"], result["grid"]
    line = added[0]
    assert line["field"] == "record", line
    assert line["value_before_merging"] == "", line
    assert line["value_after_merging"] == "Cure slab", line
    assert line["merge_selectable"] is True and line["marked"] is True, line
    assert line["will_apply"] is True and line["operation"] == "activity.create", line
    assert line["not_applied_reason"] == "", line


def test_a_record_the_reflection_dropped_shows_not_in_reflection(stack: Harness) -> None:
    """p.113's third status, and the reason it cannot be applied: the merge leaves the source
    record in place, so the line carries the manual-deletion sentence instead of a write."""

    session_id, reflection_id = _edited(stack)
    _delete_activity(stack, reflection_id, "A110")

    result = _merge_service(stack).merge(
        session_id, reflection_id, dry_run=True, now=stack.clock()
    )

    removed = [line for line in result["grid"] if line["status"] == "Not in Reflection"]
    assert [line["entity_id"] for line in removed] == ["A110"], result["grid"]
    line = removed[0]
    assert line["value_before_merging"] and line["value_after_merging"] == "", line
    assert line["will_apply"] is False and line["operation"] == "", line
    assert "deleted from the source by hand" in line["not_applied_reason"], line


def test_a_duplicate_record_reaches_the_grid(stack: Harness) -> None:
    """DEC-005's promise, on screen rather than only in the report: the collision is an extra
    line that names the pair, refuses a checkbox, is never applied, and says why."""

    session_id, reflection_id = _edited(stack)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    template = list(stack.relationships.list(scope))[0]
    stack.relationships.save(
        RelationshipMaster(
            scope=scope,
            relationship_id="DUP-GRID",
            predecessor_id=template.predecessor_id,
            successor_id=template.successor_id,
            relationship_type=template.relationship_type,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )

    result = _merge_service(stack).merge(
        session_id, reflection_id, dry_run=True, now=stack.clock()
    )

    duplicates = [line for line in result["grid"] if line["status"] == "Duplicate Record"]
    assert len(duplicates) == 1, result["grid"]
    line = duplicates[0]
    assert line["entity_id"] == (
        f"{template.predecessor_id}~{template.successor_id}~RelationshipType.FS"
    ), line
    assert line["classification"] == "ambiguous", line
    assert line["merge_selectable"] is False and line["marked"] is False, line
    assert line["will_apply"] is False and line["operation"] == "", line
    assert "not resolved automatically" in line["not_applied_reason"], line
    assert line["value_before_merging"] == line["value_after_merging"] == "A100 -> A110", line


def test_a_row_with_only_hidden_fields_still_has_no_grid_line(stack: Harness) -> None:
    """The boundary of the rule above: DEC-009 hides scheduling dates from the preview, and
    such a row *does* carry field details. Synthesising a line for it would undo that ruling."""

    session_id, reflection_id = _edited(
        stack, ("A100", {"planned_finish": date(2026, 12, 20)})
    )

    result = _merge_service(stack).merge(
        session_id, reflection_id, dry_run=True, now=stack.clock()
    )

    updated = [line for line in result["grid"] if line["entity_id"] == "A100"]
    assert updated == [], result["grid"]
    assert result["scheduling_fields_applied"], result


# ------------------------------------- pp.24-25 (corpus 15651-15687): the row's right-click


def _blocker_codes(state: dict) -> list[str]:
    return [item["code"] for item in state["merge_reflection"]["blockers"]]


def test_menu_state_hides_the_merge_entry_for_the_row_shapes_p25_names(
    stack: Harness,
) -> None:
    """p.25 hides *Merge Reflection into Source Project* — “Why don't I see the Merge
    Reflection into Source Project menu option when I right click on a reflection project?” —
    for a project with no source value, for a source value without a what-if status, and for
    a what-if status without a source value. Each row shape is answered with its own reason,
    because a menu that simply shortens itself leaves the operator guessing."""

    session_id, reflection_id = _plain_reflection(stack)
    service = _merge_service(stack)

    orphan = stack.create_project(session_id, "p-orphan", "Orphan What-if")
    stack.lifecycle.set_project_status(
        session_id,
        "p-orphan",
        status="what_if",
        # The status guard runs on the configuration revision, not the schedule one.
        expected_revision=orphan.settings_revision,
        now=stack.clock(),
    )

    source_row = service.menu_state(session_id, SOURCE, now=stack.clock())
    assert source_row["contract_version"] == MENU_STATE_CONTRACT_VERSION
    assert source_row["kind"] == "scenario_menu_state"
    assert source_row["merge_reflection"]["visible"] is False
    assert source_row["merge_reflection"]["hidden_reason"] == MENU_MERGE_HIDDEN_NOT_REFLECTION
    # The create half of p.24 is the account's own authority; a project admin has it.
    assert source_row["create_reflection"] == {
        "visible": True,
        "enabled": True,
        "reason_code": "",
    }

    what_if_row = service.menu_state(session_id, "p-orphan", now=stack.clock())
    assert what_if_row["what_if_status"] is True
    assert what_if_row["has_source_link"] is False
    assert what_if_row["merge_reflection"]["hidden_reason"] == (
        MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE
    )

    current = stack.lifecycle.get_project(session_id, reflection_id, now=stack.clock())
    stack.lifecycle.set_project_status(
        session_id,
        reflection_id,
        status="active",
        expected_revision=current.settings_revision,
        now=stack.clock(),
    )
    linked_row = service.menu_state(session_id, reflection_id, now=stack.clock())
    assert linked_row["has_source_link"] is True
    assert linked_row["what_if_status"] is False
    assert linked_row["merge_reflection"]["hidden_reason"] == (
        MENU_MERGE_HIDDEN_SOURCE_WITHOUT_WHAT_IF
    )


def test_menu_state_disables_the_merge_entry_for_the_authority_rules_p25_names(
    stack: Harness,
) -> None:
    """The three disable rules answer with the service's own codes, read through the same
    predicates the merge applies — and a menu read never journals a refusal."""

    session_id, reflection_id = _edited(stack)
    service = _merge_service(stack)
    stack.audit.events.clear()

    ready = service.menu_state(session_id, reflection_id, now=stack.clock())
    assert ready["merge_reflection"]["visible"] is True
    assert ready["merge_reflection"]["enabled"] is True
    assert ready["merge_reflection"]["blockers"] == []
    assert ready["merge_reflection"]["source"]["project_id"] == SOURCE
    assert stack.audit.events == [], "an enabled menu read writes nothing"

    # "You do not have super user privileges to both the source project and the
    # reflection" (p.25) — the same account and projects as p.21's refusal test.
    stack.store.add_members(PREVIEW_TENANT_ID, SOURCE, ("planner-1",))
    stack.store.add_members(PREVIEW_TENANT_ID, reflection_id, ("planner-1",))
    planner = stack.sign_in("planner-1", ("planner",))
    denied = _merge_service(stack).menu_state(planner, reflection_id, now=stack.clock())
    assert "SCENARIO_SUPERUSER_REQUIRED" in _blocker_codes(denied)
    assert denied["merge_reflection"]["enabled"] is False
    missing = [
        item for item in denied["merge_reflection"]["blockers"]
        if item["code"] == "SCENARIO_SUPERUSER_REQUIRED"
    ][0]
    assert missing["detail"]["missing_on"] == ["source", "reflection"]
    assert stack.audit.events == [], (
        "the menu reports the refusal the merge would raise, without journalling it"
    )

    # "The source project has been checked out" (p.25): any holder blocks, including the
    # actor's own session.
    leased = _merge_service(
        stack, checkout_lease=_Lease({SOURCE: "author-1"})
    ).menu_state(session_id, reflection_id, now=stack.clock())
    checkout = [
        item for item in leased["merge_reflection"]["blockers"]
        if item["code"] == "SCENARIO_SOURCE_CHECKED_OUT"
    ]
    assert checkout and checkout[0]["on"] == ["source"]
    assert checkout[0]["detail"]["holders"] == {"source": "author-1"}
    assert leased["merge_reflection"]["enabled"] is False

    # A reflection that was already merged has no second merge to offer (DEC-008).
    merged = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())
    assert merged["applied"] is True
    after = _merge_service(stack).menu_state(session_id, reflection_id, now=stack.clock())
    assert _blocker_codes(after) == ["SCENARIO_ALREADY_MERGED"]
    assert after["merge_reflection"]["enabled"] is False
    assert after["link_status"] == SCENARIO_MERGED

    # p.24's create rule is CUBI's account rule, read from the same policy the create
    # path applies (``ProjectLifecycleService.create_project``).
    stack.store.add_members(PREVIEW_TENANT_ID, SOURCE, ("viewer-1",))
    viewer = stack.sign_in("viewer-1", ("viewer",))
    row = _merge_service(stack).menu_state(viewer, SOURCE, now=stack.clock())
    assert row["create_reflection"]["enabled"] is False
    assert row["create_reflection"]["reason_code"] == MENU_CREATE_DENIED_PRIVILEGE


def test_menu_state_names_the_help_rules_this_product_cannot_observe(
    stack: Harness,
) -> None:
    """The pp.24-25 (corpus 15653-15675) band-node, multi-selection and EPS-node halves have no
    CUBI state to read. They are returned as divergence records citing the clause and the DEC
    entry, so the clause is visibly accounted for rather than quietly dropped."""

    session_id, reflection_id = _plain_reflection(stack)
    state = _merge_service(stack).menu_state(session_id, reflection_id, now=stack.clock())
    codes = {item["code"] for item in state["divergences"]}
    assert {
        "MENU_HIDE_GROUP_BAND_NODE",
        "MENU_HIDE_MULTI_PROJECT_SELECTION",
        "MENU_CREATE_EPS_NODE_SCOPE",
        "MENU_DISABLE_EXCLUSIVE_OPEN",
    } <= codes
    assert all(item["clause"].startswith("G57535-02 p") for item in state["divergences"])
    # The corpus splits this FAQ across a page boundary: the create halves are printed
    # p.24, the merge halves p.25, and the two hide shapes both pages list are cited to
    # both. A clause that loses its page cannot be audited, so the page is asserted here.
    clauses = {item["code"]: item["clause"] for item in state["divergences"]}
    assert clauses["MENU_CREATE_EPS_NODE_SCOPE"].startswith("G57535-02 p.24:")
    assert clauses["MENU_DISABLE_EXCLUSIVE_OPEN"].startswith("G57535-02 p.25:")
    assert clauses["MENU_HIDE_GROUP_BAND_NODE"].startswith("G57535-02 pp.24-25:")  # corpus 15653-15674
    assert clauses["MENU_HIDE_MULTI_PROJECT_SELECTION"].startswith("G57535-02 pp.24-25:")  # corpus 15654-15675


def test_a_failed_merge_writes_prmreflectionmerge_log_and_names_its_location(
    stack: Harness, tmp_path
) -> None:
    """p.25: a failed merge answers with the message *and* the ``prmReflectionMerge.log``
    file in the temporary directory, notifying the caller where that file is."""

    session_id, reflection_id = _edited(stack)
    reflection_scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    relationship = stack.relationships.get(reflection_scope, "REL-1")
    assert relationship is not None
    stack.relationships.save(
        replace(relationship, lag_value=Decimal("5")),
        expected_revision=relationship.record_revision,
    )
    service = _merge_service(
        stack,
        relationship_api=_FailingRelationshipAPI(stack),
        merge_log_dir=str(tmp_path),
    )

    with pytest.raises(ScenarioError) as refused:
        service.merge(session_id, reflection_id, now=stack.clock())

    log = refused.value.detail["failure_log"]
    assert log["name"] == MERGE_FAILURE_LOG_NAME
    assert log["written"] is True, log
    assert log["path"] == f"{str(tmp_path).rstrip(chr(92) + '/')}/{MERGE_FAILURE_LOG_NAME}"
    with open(log["path"], encoding="utf-8") as handle:
        text = handle.read()
    assert "failure_code: SCENARIO_MERGE_RELATIONSHIP_WRITE_REJECTED" in text
    assert f"reflection_project_id: {reflection_id}" in text
    assert f"source_project_id: {SOURCE}" in text
    assert "no change was kept" in text
    assert "run_id:" in text

    # The Help names one file in the temporary directory, so a second failure appends its
    # own section instead of overwriting the evidence of the first.
    with pytest.raises(ScenarioError):
        service.merge(session_id, reflection_id, now=stack.clock())
    with open(log["path"], encoding="utf-8") as handle:
        second = handle.read()
    assert second.count("reflection merge failure") == 2, second

    # The same refusal reaches an HTTP caller through the error detail, which is what the
    # dialog quotes to the operator.
    assert refused.value.detail["failure_log"]["written"] is True


def test_an_unwritable_temporary_directory_is_reported_not_invented(
    stack: Harness, tmp_path
) -> None:
    """When the log cannot be written the merge failure is still the answer: the
    descriptor says where it was attempted and why it failed."""

    session_id, reflection_id = _edited(stack)
    reflection_scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    relationship = stack.relationships.get(reflection_scope, "REL-1")
    stack.relationships.save(
        replace(relationship, lag_value=Decimal("5")),
        expected_revision=relationship.record_revision,
    )
    missing_directory = str(tmp_path / "no-such-temp-area")
    service = _merge_service(
        stack,
        relationship_api=_FailingRelationshipAPI(stack),
        merge_log_dir=missing_directory,
    )

    with pytest.raises(ScenarioError) as refused:
        service.merge(session_id, reflection_id, now=stack.clock())

    log = refused.value.detail["failure_log"]
    assert log["written"] is False
    assert log["path"].endswith(f"/{MERGE_FAILURE_LOG_NAME}")
    assert "FileNotFoundError" in log["reason"] or "NotADirectory" in log["reason"], log
    assert refused.value.code == "SCENARIO_MERGE_APPLY_FAILED"
