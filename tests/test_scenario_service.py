"""Scenario Service unit tests: reflection creation over the real stores.

These run against the same SQLite repositories, project store and lifecycle
service the preview runtime wires together, so a pass means a reflection is a
real project holding copied WBS/activity/relationship rows — not a fixture the
service invents. Acceptance against the Help procedure text lives in
``tests/test_scenario_acceptance.py``; HTTP behaviour lives in
``tests/test_scenario_http_routes.py``.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.preview.runtime import (
    PreviewRepositories,
    PreviewProjectInitializer,
)
from construction_pm.preview.storage import (
    PREVIEW_TENANT_ID,
    DemoUser,
    PreviewProjectRepository,
    PreviewSessionRepository,
    PreviewStore,
)
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scenario_api import (
    SCENARIO_SERVICE_VERSION,
    ScenarioError,
    ScenarioService,
    _hierarchical_order,
)
from construction_pm.scenario_repository import (
    RUN_DIFFERENCE,
    SCENARIO_MERGED,
    SCENARIO_OPEN,
    ScenarioPersistenceError,
    ScenarioRecord,
    ScenarioRun,
    SQLiteScenarioRepository,
    payload_digest,
)
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    PercentCompleteTechnique,
    SQLiteWBSMasterRepository,
    WBSParentKind,
    WBSMaster,
    WBSMilestone,
)


NOW = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
SOURCE = "CUBI-SRC"


class _Clock:
    def __init__(self) -> None:
        self.moment = NOW

    def __call__(self) -> datetime:
        return self.moment


class Harness:
    """One preview-shaped stack: store, lifecycle, schedule repositories, scenarios."""

    def __init__(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = None
        self.store = PreviewStore(self.connection)
        self.sessions = PreviewSessionRepository()
        self.repositories = PreviewRepositories.create(self.connection)
        self.projects = PreviewProjectRepository(
            self.store,
            initializer=PreviewProjectInitializer(self.repositories),
            member_user_ids=(),
        )
        self.policy = default_project_policy()
        self.lifecycle = ProjectLifecycleService(
            self.sessions,
            self.projects,
            self.policy,
            cost_accounts=self.repositories.cost_accounts,
            obs_nodes=self.repositories.obs_nodes,
        )
        self.scenarios = SQLiteScenarioRepository(self.connection)
        self.clock = _Clock()
        self.service = ScenarioService(
            lifecycle=self.lifecycle,
            scenarios=self.scenarios,
            wbs=self.repositories.wbs,
            activities=self.repositories.activities,
            relationships=self.repositories.relationships,
            clock=self.clock,
        )
        self.wbs = self.repositories.wbs
        self.activities = self.repositories.activities
        self.relationships = self.repositories.relationships

    def sign_in(self, user_id: str, roles: tuple[str, ...]) -> str:
        session = self.sessions.create(
            DemoUser(user_id, user_id, user_id, user_id, frozenset(roles)),
            now=NOW,
        )
        return session.session_id

    def create_project(self, session_id: str, project_id: str, name: str) -> ProjectSummary:
        self.lifecycle.create_project(session_id, project_id, name, now=self.clock())
        return self.lifecycle.get_project(session_id, project_id, now=self.clock())

    def scope(self, project_id: str) -> BackendScope:
        summary = self.store.get_for_tenant(PREVIEW_TENANT_ID, project_id)
        assert summary is not None
        return BackendScope(PREVIEW_TENANT_ID, project_id, summary.revision)

    def close(self) -> None:
        self.connection.close()


@pytest.fixture
def harness() -> object:
    stack = Harness()
    try:
        yield stack
    finally:
        stack.close()


def _seed_source(stack: Harness, session_id: str) -> None:
    """A source project with WBS, milestones, activities and one relationship."""

    stack.create_project(session_id, SOURCE, "Tower Block A")
    scope = stack.scope(SOURCE)
    root = stack.wbs.list(scope)[0]
    stack.wbs.save(
        WBSMaster(
            scope=scope,
            wbs_id="WBS-STRUCT",
            parent_kind=WBSParentKind.WBS,
            parent_wbs_id=root.wbs_id,
            code="1.1",
            name="Structure",
            sequence_number=0,
            status=stack.wbs.list(scope)[0].status,
            percent_complete_technique=PercentCompleteTechnique.MILESTONES,
        ),
        expected_revision=0,
    )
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
                milestone_id="MS-2",
                name="Slab cast",
                weight=1.0,
                completed=False,
                sequence_number=1,
            ),
        ),
        expected_revision=1,
    )
    stack.activities.save(
        ActivityMaster(
            scope=scope,
            activity_id="A100",
            duration_value=Decimal("10"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Excavation",
            short_name="EXC",
            activity_type=ActivityType.TASK_DEPENDENT,
            status_code=ActivityStatusCode.PLANNED,
            percent_complete=0.0,
            percent_complete_type=PercentCompleteType.DURATION,
            duration_type=ActivityDurationType.FIXED_UNITS_TIME,
            actual_start=date(2026, 11, 1),
            wbs_id="WBS-STRUCT",
        ),
        expected_revision=0,
    )
    stack.activities.save(
        ActivityMaster(
            scope=scope,
            activity_id="A110",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Pour slab",
            wbs_id=root.wbs_id,
        ),
        expected_revision=0,
    )
    stack.relationships.save(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-1",
            predecessor_id="A100",
            successor_id="A110",
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("2"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        expected_revision=0,
    )


# ---------------------------------------------------------------- creation


def test_reflection_is_a_real_what_if_project_holding_the_copied_schedule(
    harness: Harness,
) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    result = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())

    assert result["contract_version"] == SCENARIO_SERVICE_VERSION
    reflection_id = result["scenario"]["project_id"]
    stored = harness.store.get_for_tenant(PREVIEW_TENANT_ID, reflection_id)
    assert stored is not None
    assert stored.status == "what_if", "the reflection is not marked what-if"
    assert stored.name == "Tower Block A - Reflection 1"

    source_scope = harness.scope(SOURCE)
    reflection_scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, stored.revision)
    assert [item.activity_id for item in harness.activities.list(reflection_scope)] == [
        "A100",
        "A110",
    ]
    assert [item.relationship_id for item in harness.relationships.list(reflection_scope)] == [
        "REL-1"
    ]
    # The source's project root is mapped onto the reflection's own root, so the
    # copied tree keeps one root element instead of duplicating it.
    source_roots = [
        item for item in harness.wbs.list(source_scope) if item.parent_kind is WBSParentKind.PROJECT
    ]
    reflection_roots = [
        item
        for item in harness.wbs.list(reflection_scope)
        if item.parent_kind is WBSParentKind.PROJECT
    ]
    assert len(source_roots) == len(reflection_roots) == 1
    assert reflection_roots[0].wbs_id != source_roots[0].wbs_id
    copied_child = next(item for item in harness.wbs.list(reflection_scope) if item.wbs_id == "WBS-STRUCT")
    assert copied_child.parent_wbs_id == reflection_roots[0].wbs_id
    assert copied_child.code == "1.1"
    assert copied_child.percent_complete_technique is PercentCompleteTechnique.MILESTONES
    milestones = harness.wbs.list_milestones(reflection_scope, "WBS-STRUCT")
    assert [(item.milestone_id, item.weight, item.completed) for item in milestones] == [
        ("MS-1", 2.0, True),
        ("MS-2", 1.0, False),
    ]
    assert result["copy"] == {
        "wbs_elements": 1,
        "milestones": 2,
        "activities": 2,
        "relationships": 1,
        "source_root_mapped": True,
    }


def test_copied_records_keep_every_schedule_field(
    harness: Harness,
) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    result = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())
    reflection_id = result["scenario"]["project_id"]
    original = harness.activities.get(harness.scope(SOURCE), "A100")
    copied = harness.activities.get(
        BackendScope(PREVIEW_TENANT_ID, reflection_id, 0), "A100"
    )
    assert original is not None and copied is not None

    # Comparing the fields that must survive the copy, excluding the scope and
    # the optimistic token, which belong to the new project.
    assert replace(copied, scope=original.scope, record_revision=original.record_revision) == original


def test_source_revision_is_pinned_in_the_link(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    source_revision = harness.scope(SOURCE).project_revision

    result = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())

    assert result["scenario"]["source_project_id"] == SOURCE
    assert result["scenario"]["source_revision"] == source_revision
    assert result["scenario"]["status"] == SCENARIO_OPEN
    assert result["scenario"]["created_by"] == "author-1"
    record = harness.scenarios.get(PREVIEW_TENANT_ID, result["scenario"]["project_id"])
    assert record is not None and record.source_revision == source_revision


def test_reflection_edit_never_touches_the_source(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    before = harness.activities.get(harness.scope(SOURCE), "A100")
    assert before is not None
    result = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())
    reflection_id = result["scenario"]["project_id"]

    harness.activities.save(
        replace(
            before,
            scope=BackendScope(PREVIEW_TENANT_ID, reflection_id, 0),
            duration_value=Decimal("30"),
        ),
        expected_revision=1,
    )

    after = harness.activities.get(harness.scope(SOURCE), "A100")
    assert after is not None
    assert after.duration_value == Decimal("10"), "editing the reflection changed the source"
    edited = harness.activities.get(BackendScope(PREVIEW_TENANT_ID, reflection_id, 0), "A100")
    assert edited is not None and edited.duration_value == Decimal("30")


def test_status_event_is_recorded_for_the_what_if_change(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    result = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())
    reflection_id = result["scenario"]["project_id"]

    history = harness.store.project_status_history(
        PREVIEW_TENANT_ID, reflection_id, "author-1"
    )
    assert [event.to_status for event in history][-1] == "what_if"
    assert history[-1].actor_user_id == "author-1"


def test_names_and_ids_are_derived_and_stay_unique(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    first = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())
    second = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())

    assert first["scenario"]["project_id"] == f"{SOURCE}-R1"
    assert second["scenario"]["project_id"] == f"{SOURCE}-R2"
    assert second["reflection"]["name"] == "Tower Block A - Reflection 2"


def test_caller_supplied_identity_is_honoured_and_collisions_refused(
    harness: Harness,
) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    result = harness.service.create_reflection(
        session_id,
        SOURCE,
        reflection_project_id="SCEN-FAST-TRACK",
        name="Fast track",
        now=harness.clock(),
    )
    assert result["scenario"]["project_id"] == "SCEN-FAST-TRACK"
    assert result["reflection"]["name"] == "Fast track"

    with pytest.raises(ScenarioError) as conflict:
        harness.service.create_reflection(
            session_id,
            SOURCE,
            reflection_project_id="SCEN-FAST-TRACK",
            now=harness.clock(),
        )
    assert conflict.value.code == "SCENARIO_REFLECTION_ALREADY_EXISTS"


def test_a_project_cannot_be_its_own_reflection(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(
            session_id, SOURCE, reflection_project_id=SOURCE, now=harness.clock()
        )
    assert refused.value.code == "SCENARIO_SELF_REFERENCE"


def test_unknown_or_unsupported_dialog_options_are_refused(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    with pytest.raises(ScenarioError) as unsupported:
        harness.service.create_reflection(
            session_id, SOURCE, options={"copy_baselines": True}, now=harness.clock()
        )
    assert unsupported.value.code == "SCENARIO_OPTION_UNSUPPORTED"
    assert unsupported.value.detail["option"] == "copy_baselines"

    with pytest.raises(ScenarioError) as unknown:
        harness.service.create_reflection(
            session_id, SOURCE, options={"teleport": True}, now=harness.clock()
        )
    assert unknown.value.code == "SCENARIO_OPTION_UNKNOWN"

    # Nothing was written by the refused calls.
    assert harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()

    # A false option is the default state, so it must not fail the request.
    result = harness.service.create_reflection(
        session_id, SOURCE, options={"copy_baselines": False}, now=harness.clock()
    )
    assert result["scenario"]["source_project_id"] == SOURCE


# ------------------------------------------------------------- authorization


def test_a_viewer_cannot_create_a_reflection(harness: Harness) -> None:
    """Membership is granted here on purpose: only the privilege may refuse.

    Without the membership row the store would answer
    ``PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`` and the test would prove nothing
    about the Add Projects gate.
    """

    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)
    harness.store.add_members(PREVIEW_TENANT_ID, SOURCE, ("viewer-1",))
    viewer = harness.sign_in("viewer-1", ("viewer",))
    assert harness.lifecycle.get_project(viewer, SOURCE, now=harness.clock()) is not None

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(viewer, SOURCE, now=harness.clock())
    assert "project.admin" in refused.value.code or refused.value.code.startswith(
        "authorization denied"
    )
    assert harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()


def test_a_project_without_add_projects_cannot_create_a_reflection(
    harness: Harness,
) -> None:
    """A reflection is a project, so the Add Projects privilege governs it.

    G57530-01 p.68 (v26 p.488) makes "Add Projects" the box that decides project
    creation; a planner who may edit an existing schedule therefore may not
    spawn a new project from it.
    """

    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)
    # Give a planner membership of the source so the refusal is about the
    # privilege, not about visibility.
    harness.store.add_members(PREVIEW_TENANT_ID, SOURCE, ("planner-2",))
    planner = harness.sign_in("planner-2", ("planner",))

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(planner, SOURCE, now=harness.clock())
    assert refused.value.code == "authorization denied for permission=project.admin"
    assert harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()


def test_a_session_without_read_access_cannot_reflect_a_project(
    harness: Harness,
) -> None:
    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)
    # A planner outside the project's membership cannot resolve it at all.
    stranger = harness.sign_in("planner-2", ("planner",))

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(stranger, SOURCE, now=harness.clock())
    assert refused.value.code == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"


def test_the_platform_owner_reflects_a_project_they_do_not_belong_to(
    harness: Harness,
) -> None:
    """Invariant 1: the unified model must not narrow the owner's access."""

    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)
    owner = harness.sign_in("owner-1", ("global_admin",))

    result = harness.service.create_reflection(owner, SOURCE, now=harness.clock())

    assert result["scenario"]["source_project_id"] == SOURCE
    assert result["reflection"]["status"] == "what_if"
    assert harness.scenarios.get(PREVIEW_TENANT_ID, result["scenario"]["project_id"]) is not None


def test_listing_reflections_requires_read_on_the_source(harness: Harness) -> None:
    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)
    created = harness.service.create_reflection(author, SOURCE, now=harness.clock())
    stranger = harness.sign_in("planner-2", ("planner",))

    listing = harness.service.list_for_source(author, SOURCE, now=harness.clock())
    assert [item["project_id"] for item in listing["reflections"]] == [
        created["scenario"]["project_id"]
    ]

    with pytest.raises(ScenarioError) as refused:
        harness.service.list_for_source(stranger, SOURCE, now=harness.clock())
    assert refused.value.code == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"


def test_a_reflection_the_session_cannot_see_is_not_listed(harness: Harness) -> None:
    """Membership is re-checked at read time, not trusted from the link row."""

    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)
    created = harness.service.create_reflection(author, SOURCE, now=harness.clock())
    reflection_id = created["scenario"]["project_id"]
    # Remove the creator's membership of the reflection only.
    harness.connection.execute(
        "DELETE FROM preview_project_member WHERE tenant_id=? AND project_id=? AND user_id=?",
        (PREVIEW_TENANT_ID, reflection_id, "author-1"),
    )
    harness.connection.commit()

    listing = harness.service.list_for_source(author, SOURCE, now=harness.clock())

    assert listing["reflections"] == ()


def test_get_reflection_reads_the_link_through_the_project(harness: Harness) -> None:
    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)
    created = harness.service.create_reflection(author, SOURCE, now=harness.clock())
    reflection_id = created["scenario"]["project_id"]

    record = harness.service.get_reflection(author, reflection_id, now=harness.clock())
    missing = harness.service.get_reflection(author, SOURCE, now=harness.clock())

    assert record is not None and record["scenario"]["source_project_id"] == SOURCE
    assert missing is None, "the source project is not a reflection of anything"


def test_require_reflection_refuses_an_ordinary_project(harness: Harness) -> None:
    author = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, author)

    with pytest.raises(ScenarioError) as refused:
        harness.service.require_reflection(PREVIEW_TENANT_ID, SOURCE)
    assert refused.value.code == "SCENARIO_NOT_A_REFLECTION"


# --------------------------------------------------------------- repository


def test_reflection_link_is_idempotent_and_conflicts_on_different_content(
    harness: Harness,
) -> None:
    record = ScenarioRecord(
        tenant_id="t1",
        project_id="r1",
        source_tenant_id="t1",
        source_project_id="p1",
        source_revision=7,
        created_by="u1",
        created_at=NOW,
    )
    assert harness.scenarios.insert(record) == record
    assert harness.scenarios.insert(record) == record

    with pytest.raises(ScenarioPersistenceError) as conflict:
        harness.scenarios.insert(replace(record, source_revision=8))
    assert conflict.value.args[0] == "SCENARIO_ALREADY_EXISTS"


@pytest.mark.parametrize(
    "kwargs, code",
    [
        ({"project_id": "p1"}, "SCENARIO_SELF_REFERENCE"),
        ({"source_revision": -1}, "SCENARIO_INVALID_SOURCE_REVISION"),
        ({"created_at": NOW.replace(tzinfo=None)}, "SCENARIO_INVALID_CREATED_AT"),
        ({"status": "deleted"}, "SCENARIO_INVALID_STATUS"),
        ({"status": SCENARIO_MERGED}, "SCENARIO_INVALID_MERGE_STAMP"),
    ],
)
def test_reflection_link_validation(harness: Harness, kwargs: dict, code: str) -> None:
    base = dict(
        tenant_id="t1",
        project_id="r1",
        source_tenant_id="t1",
        source_project_id="p1",
        source_revision=7,
        created_by="u1",
        created_at=NOW,
    )
    with pytest.raises(ScenarioPersistenceError) as refused:
        ScenarioRecord(**{**base, **kwargs}).validate()  # type: ignore[arg-type]
    assert refused.value.args[0] == code


def test_merged_state_transition_is_guarded(harness: Harness) -> None:
    record = harness.scenarios.insert(
        ScenarioRecord(
            tenant_id="t1",
            project_id="r1",
            source_tenant_id="t1",
            source_project_id="p1",
            source_revision=4,
            created_by="u1",
            created_at=NOW,
        )
    )
    assert record.status == SCENARIO_OPEN

    merged = harness.scenarios.mark_merged(
        tenant_id="t1", project_id="r1", actor_user_id="u2", merged_at=NOW
    )
    assert merged.status == SCENARIO_MERGED
    assert merged.merged_by == "u2"
    assert merged.source_revision == 4, "merging must not rewrite the source link"

    with pytest.raises(ScenarioPersistenceError) as again:
        harness.scenarios.mark_merged(
            tenant_id="t1", project_id="r1", actor_user_id="u2", merged_at=NOW
        )
    assert again.value.args[0] == "SCENARIO_STATE_CONFLICT"


def test_difference_runs_are_immutable_and_addressable(harness: Harness) -> None:
    payload = {"groups": [{"key": "A100", "changes": [{"field": "duration", "old": "10d", "new": "20d"}]}]}
    run = ScenarioRun(
        run_id="run-1",
        tenant_id="t1",
        scenario_project_id="r1",
        kind=RUN_DIFFERENCE,
        base_project_id="p1",
        base_revision=4,
        target_revision=0,
        created_by="u1",
        created_at=NOW,
        payload=payload,
    )
    stored = harness.scenarios.insert_run(run)
    assert stored.result_hash == payload_digest(payload)
    assert harness.scenarios.get_run("t1", "run-1") is not None
    assert stored is not None

    with pytest.raises(ScenarioPersistenceError) as rewrite:
        harness.scenarios.insert_run(replace(run, payload={"groups": []}))
    assert rewrite.value.args[0] == "SCENARIO_RUN_IMMUTABLE"

    later = harness.scenarios.insert_run(
        replace(run, run_id="run-2", created_at=NOW.replace(hour=10))
    )
    assert harness.scenarios.latest_run("t1", "r1", kind=RUN_DIFFERENCE) == later
    assert [item.run_id for item in harness.scenarios.list_runs("t1", "r1")] == ["run-1", "run-2"]


def test_a_stored_run_is_rejected_when_its_payload_would_not_hash(
    harness: Harness,
) -> None:
    with pytest.raises(ScenarioPersistenceError) as refused:
        harness.scenarios.insert_run(
            ScenarioRun(
                run_id="run-bad",
                tenant_id="t1",
                scenario_project_id="r1",
                kind=RUN_DIFFERENCE,
                base_project_id="p1",
                base_revision=1,
                target_revision=1,
                created_by="u1",
                created_at=NOW,
                payload={"a": 1},
                result_hash="0" * 64,
            )
        )
    assert refused.value.args[0] == "SCENARIO_RUN_HASH_MISMATCH"


def test_merge_journal_keeps_the_revisions_it_was_guarded_against(
    harness: Harness,
) -> None:
    from construction_pm.scenario_repository import ScenarioMergeJournal

    harness.scenarios.insert_merge(
        ScenarioMergeJournal(
            merge_id="merge-1",
            tenant_id="t1",
            scenario_project_id="r1",
            source_project_id="p1",
            source_revision_before=4,
            source_revision_after=5,
            reflection_revision=0,
            actor_user_id="u1",
            recorded_at=NOW,
            outcome="applied",
            run_id="run-1",
            detail={"applied": [{"activity_id": "A100", "fields": ["duration"]}]},
        )
    )
    rows = harness.scenarios.list_merges("t1", "r1")
    assert len(rows) == 1
    assert rows[0].source_revision_before == 4
    assert rows[0].detail["applied"][0]["activity_id"] == "A100"


# ------------------------------------------------------------- hierarchy


def test_hierarchy_order_is_parent_first(harness: Harness) -> None:
    scope = BackendScope("t1", "p1", 1)

    def node(wbs_id: str, parent: str | None) -> WBSMaster:
        return WBSMaster(
            scope=scope,
            wbs_id=wbs_id,
            parent_kind=WBSParentKind.PROJECT if parent is None else WBSParentKind.WBS,
            parent_wbs_id=parent,
            code=wbs_id,
            name=wbs_id,
            sequence_number=0,
        )

    ordered = _hierarchical_order(
        (node("C", "B"), node("B", "A"), node("A", None))
    )
    assert [item.wbs_id for item in ordered] == ["A", "B", "C"]

    with pytest.raises(ScenarioError) as orphan:
        _hierarchical_order((node("Z", "MISSING"),))
    assert orphan.value.code == "SCENARIO_WBS_HIERARCHY_UNRESOLVED"
