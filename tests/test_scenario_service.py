"""Scenario Service unit tests: reflection creation over the real stores.

These run against the same SQLite repositories, project store and lifecycle
service the preview runtime wires together, so a pass means a reflection is a
real project holding copied WBS/activity/relationship rows — not a fixture the
service invents. HTTP behaviour lives in ``tests/test_scenario_http_routes.py``, and
the merge's own gates in ``tests/test_scenario_merge.py``.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import (
    PLATFORM_OWNER_ROLE,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    ProjectLifecycleError,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.importing.reference_journal import SQLiteReferenceJournal
from construction_pm.p6_baseline_activity_repository import P6BaselineActivity
from construction_pm.p6_baseline_assignment import P6BaselineRoleAssignment
from construction_pm.p6_baseline_repository import P6Baseline
from construction_pm.p6_data_limits import DataLimits, P6DataLimitPolicy
from construction_pm.p6_id_lengths import IdLengths, P6IdLengthPolicy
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
    RelationshipPersistenceError,
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scenario_api import (
    SCENARIO_COPY_BASELINES_VERSION,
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

# See ``Harness.sign_in``: the fixture's sessions outlive the run so the pinned
# service clock, not the wall clock, decides what these tests see.
SESSION_NEVER_EXPIRES = timedelta(days=36_500)


class _Clock:
    def __init__(self) -> None:
        self.moment = NOW

    def __call__(self) -> datetime:
        return self.moment


class _AuditRecorder:
    """Collects the audit events the service writes, in order."""

    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def record(self, **event: object) -> None:
        self.events.append(event)


class Harness:
    """One preview-shaped stack: store, lifecycle, schedule repositories, scenarios."""

    def __init__(
        self,
        connection: sqlite3.Connection | None = None,
        *,
        sessions: PreviewSessionRepository | None = None,
        # The ceiling tests hand the service an Admin Preferences policy; every other test
        # leaves it None, which is what an unwired surface does and takes the tab's default.
        data_limits: object | None = None,
        # The sibling tab, for the same reason: the ID Lengths tab's sixth field can only
        # bite where a new project ID is written onto a project that has a row to read.
        id_lengths: object | None = None,
    ) -> None:
        # The overrides exist for the concurrency suite: two service stacks over one
        # file-backed database sharing one session store, so two HTTP-shaped callers can
        # race the same merge through two separate SQLite connections.
        self.connection = connection or sqlite3.connect(":memory:")
        self.connection.row_factory = None
        self.store = PreviewStore(self.connection)
        self.sessions = sessions or PreviewSessionRepository()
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
        self.audit = _AuditRecorder()
        self.service = ScenarioService(
            lifecycle=self.lifecycle,
            scenarios=self.scenarios,
            wbs=self.repositories.wbs,
            activities=self.repositories.activities,
            relationships=self.repositories.relationships,
            baselines=self.repositories.baselines,
            baseline_activities=self.repositories.baseline_activities,
            baseline_role_assignments=self.repositories.baseline_assignments,
            data_limits=data_limits,  # type: ignore[arg-type]
            id_lengths=id_lengths,  # type: ignore[arg-type]
            clock=self.clock,
            audit=self.audit,
        )
        self.wbs = self.repositories.wbs
        self.activities = self.repositories.activities
        self.relationships = self.repositories.relationships

    def sign_in(self, user_id: str, roles: tuple[str, ...]) -> str:
        # ``PreviewSessionRepository.get()`` drops a session against the *wall* clock
        # (production behaviour), while this suite pins the service clock to ``NOW``.
        # Created at the default TTL the fixture would therefore start raising
        # SESSION_NOT_FOUND once the real time passed ``NOW + 8h``, which is an
        # environment date bomb and not a scenario assertion. The session lifetime is
        # the sessions' own contract and is covered by their tests; this suite pins it
        # open so the fixture's fixed timestamps stay the only clock that matters.
        session = self.sessions.create(
            DemoUser(user_id, user_id, user_id, user_id, frozenset(roles)),
            now=NOW,
            ttl=SESSION_NEVER_EXPIRES,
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


def _capture_baseline(
    stack: Harness,
    baseline_id: str,
    name: str,
    activities: dict[str, str | None],
) -> None:
    """Put a baseline on the source, the way the baseline surface stores one.

    Rows are written through the same SQLite repositories the product uses, at
    the source's live revision, so the reflection's copy is compared against real
    baseline data rather than a fixture shaped for this test.
    """

    scope = stack.scope(SOURCE)
    stack.repositories.baselines.upsert(
        P6Baseline(
            scope=scope,
            baseline_id=baseline_id,
            name=name,
            baseline_type="PRIMARY" if baseline_id.endswith("1") else "SECONDARY",
            source_revision=scope.project_revision,
            created_at=NOW.isoformat(),
        )
    )
    stack.repositories.baseline_activities.save_many(
        tuple(
            P6BaselineActivity(
                scope=scope,
                baseline_id=baseline_id,
                activity_id=activity_id,
                planned_start=date(2026, 11, 1),
                planned_finish=date(2026, 11, 20),
                budgeted_cost=Decimal("1000"),
                currency="USD",
                wbs_id=wbs_id,
            )
            for activity_id, wbs_id in activities.items()
        )
    )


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
        # No baseline was selected, so the reflection holds none.
        "baselines": 0,
        "baseline_activities": 0,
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


def test_p19s_naming_rule_keeps_the_source_name_and_appends_an_increment(harness: Harness) -> None:
    """Pin p.19's naming rule (corpus 15384-15385) across three creations.

    Help prints, under "Create a Reflection": "The reflection you create will have the same
    name as the source project with an incremental number appended to it." (corpus 15384-15385,
    sheet footer `Page 19 of 61` at 15392). Three reflections of Tower Block A created in one
    session must therefore read "Tower Block A - Reflection 1", "Tower Block A - Reflection 2"
    and "Tower Block A - Reflection 3": the source name survives whole and the increment is
    appended. The suffix wording is DEC-019 (DOCUMENTED DIVERGENCE, BLOCKED on the owner's
    ruling) — the clause names an appended increment and the product appends " - Reflection N"
    — so this pin asserts the product's own behaviour and the clause's keep-and-append half,
    not the literal suffix. The `-R1`/`-R2`/`-R3` identity is derived from the same increment.
    """
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    names: list[str] = []
    ids: list[str] = []
    for _ in range(3):
        result = harness.service.create_reflection(session_id, SOURCE, now=harness.clock())
        ids.append(result["scenario"]["project_id"])
        stored = harness.store.get_for_tenant(PREVIEW_TENANT_ID, result["scenario"]["project_id"])
        assert stored is not None
        names.append(stored.name)

    assert names == [
        "Tower Block A - Reflection 1",
        "Tower Block A - Reflection 2",
        "Tower Block A - Reflection 3",
    ]
    assert ids == [f"{SOURCE}-R1", f"{SOURCE}-R2", f"{SOURCE}-R3"]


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
            session_id, SOURCE, options={"copy_resources": True}, now=harness.clock()
        )
    assert unsupported.value.code == "SCENARIO_OPTION_UNSUPPORTED"
    assert unsupported.value.detail["option"] == "copy_resources"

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
    assert result["copy"]["baselines"] == 0


def test_selected_baselines_are_copied_and_the_others_are_not(
    harness: Harness,
) -> None:
    """Help p.20 of 61: “For any baselines you want to copy, mark checkbox(s) in the Copy
    column of the Copy Baselines dialog box and click OK.” — the column decides.

    A reflection must hold exactly the baselines the caller marked, with their
    activity values, under the reflection's own scope.
    """

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    _capture_baseline(harness, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT", "A110": None})
    _capture_baseline(harness, "BL-2", "Baseline 2", {"A100": "WBS-STRUCT"})

    result = harness.service.create_reflection(
        session_id,
        SOURCE,
        options={"copy_baselines": ["BL-1"]},
        now=harness.clock(),
    )
    reflection_id = result["scenario"]["project_id"]
    scope = harness.scope(reflection_id)

    assert result["copy"]["baselines"] == 1
    assert result["copy"]["baseline_activities"] == 2
    assert [
        baseline.baseline_id
        for baseline in harness.repositories.baselines.list(scope)
    ] == ["BL-1"]
    copied = harness.repositories.baseline_activities.list(scope, "BL-1")
    assert sorted(row.activity_id for row in copied) == ["A100", "A110"]
    assert all(row.budgeted_cost == Decimal("1000") for row in copied)
    # The copied rows belong to the reflection, not to the source.
    assert all(row.scope.project_id == reflection_id for row in copied)


def test_copy_baselines_true_copies_every_baseline_and_its_role_slot(
    harness: Harness,
) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    _capture_baseline(harness, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT"})
    _capture_baseline(harness, "BL-2", "Baseline 2", {"A110": None})
    source_scope = harness.scope(SOURCE)
    harness.repositories.baseline_assignments.assign(
        P6BaselineRoleAssignment(
            scope=source_scope,
            role="PRIMARY",
            baseline_id="BL-1",
            assigned_at=NOW.isoformat(),
            assigned_by="author-1",
        ),
        replace=False,
    )

    result = harness.service.create_reflection(
        session_id, SOURCE, options={"copy_baselines": True}, now=harness.clock()
    )
    reflection_id = result["scenario"]["project_id"]
    scope = harness.scope(reflection_id)

    assert result["copy"]["baselines"] == 2
    assert sorted(
        baseline.baseline_id for baseline in harness.repositories.baselines.list(scope)
    ) == ["BL-1", "BL-2"]
    assigned = harness.repositories.baseline_assignments.list(scope)
    assert [(item.role, item.baseline_id) for item in assigned] == [("PRIMARY", "BL-1")]


def test_an_unmarked_baseline_is_refused_before_anything_is_written(
    harness: Harness,
) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    _capture_baseline(harness, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT"})

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(
            session_id, SOURCE, options={"copy_baselines": ["BL-9"]}, now=harness.clock()
        )

    assert refused.value.code == "SCENARIO_BASELINE_NOT_FOUND"
    assert refused.value.detail["requested"] == ("BL-9",)
    assert refused.value.detail["available"] == ("BL-1",)
    assert harness.store.get_for_tenant(PREVIEW_TENANT_ID, f"{SOURCE}-R1") is None
    assert harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()


def test_a_malformed_copy_baselines_answer_is_refused(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(
            session_id, SOURCE, options={"copy_baselines": 3}, now=harness.clock()
        )
    assert refused.value.code == "SCENARIO_OPTION_INVALID"


def _ceiling_stack(count: int) -> Harness:
    """A harness whose Admin Preferences tab allows ``count`` baselines to be copied.

    The tab is the authority the Copy column is bounded by (G57535-02 corpus
    30103-30107), so the ceiling is handed to the service as the same
    ``P6DataLimitPolicy`` object the Administration screen is wired to, not as a
    number the fixture invented.
    """

    limits = DataLimits.defaults().replaced(baselines_copied_with_project=count)
    return Harness(
        data_limits=P6DataLimitPolicy(lambda tenant_id, project_id: limits)
    )


def test_the_copy_baselines_read_answers_the_dialog(harness: Harness) -> None:
    """Copy Baselines dialog box, corpus 30097-30107, read through the product's stores.

    Three columns are documented and each is answered from the store that owns it: the
    available baselines, the read-only Project Baseline marker (which the Assign
    Baselines dialog writes, so it is read from the role slot and not from a copy), and
    the Admin Preferences number the Copy column is bounded by.
    """

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    _capture_baseline(harness, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT"})
    _capture_baseline(harness, "BL-2", "Baseline 2", {"A110": None})
    harness.repositories.baseline_assignments.assign(
        P6BaselineRoleAssignment(
            scope=harness.scope(SOURCE),
            role="PROJECT",
            baseline_id="BL-2",
            assigned_at=NOW.isoformat(),
            assigned_by="author-1",
        ),
        replace=False,
    )

    answer = harness.service.copy_baselines(
        session_id, SOURCE, now=harness.clock(), actor_roles=frozenset({"project_admin"})
    )

    assert answer["contract_version"] == SCENARIO_COPY_BASELINES_VERSION, answer
    assert answer["kind"] == "scenario_copy_baselines", answer
    assert answer["source"]["project_id"] == SOURCE, answer
    assert [row["baseline_id"] for row in answer["baselines"]] == ["BL-1", "BL-2"], answer
    # "Project Name/Baseline Name: The Project baselines that are available."
    assert {row["name"] for row in answer["baselines"]} == {"Baseline 1", "Baseline 2"}
    assert {row["project_name"] for row in answer["baselines"]} == {"Tower Block A"}
    # "Project Baseline: A read-only checkbox column that is marked if the baseline is
    # selected as the project baseline." Only BL-2 holds the slot.
    assert [row["is_project_baseline"] for row in answer["baselines"]] == [False, True], answer
    # The tab's default, because this harness is deliberately unwired: an unwired surface
    # answers the tab's widest value, never a narrower one.
    assert answer["max_copy"] == 50, answer
    # The read writes nothing: no reflection, no audit row.
    assert harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()
    assert harness.audit.events == []


def test_the_project_baseline_marker_follows_the_slot_not_the_type(harness: Harness) -> None:
    """Help's slot is the marker's only source, including when it holds the live project.

    A baseline whose ``baseline_type`` is PRIMARY is not therefore the project baseline --
    the Assign Baselines dialog decides (corpus 30101-30102) -- and when that dialog was
    answered with "the current project", no row is marked, because there is no snapshot
    behind the slot.
    """

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    _capture_baseline(harness, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT"})

    unassigned = harness.service.copy_baselines(session_id, SOURCE, now=harness.clock())
    assert [row["is_project_baseline"] for row in unassigned["baselines"]] == [False]

    harness.repositories.baseline_assignments.assign(
        P6BaselineRoleAssignment(
            scope=harness.scope(SOURCE),
            role="PROJECT",
            baseline_id=None,
            assigned_at=NOW.isoformat(),
            assigned_by="author-1",
            source_kind="CURRENT_PROJECT",
        ),
        replace=False,
    )
    current = harness.service.copy_baselines(session_id, SOURCE, now=harness.clock())
    assert [row["is_project_baseline"] for row in current["baselines"]] == [False], current

    harness.repositories.baseline_assignments.assign(
        P6BaselineRoleAssignment(
            scope=harness.scope(SOURCE),
            role="PRIMARY",
            baseline_id="BL-1",
            assigned_at=NOW.isoformat(),
            assigned_by="author-1",
        ),
        replace=True,
    )
    other_slot = harness.service.copy_baselines(session_id, SOURCE, now=harness.clock())
    assert [row["is_project_baseline"] for row in other_slot["baselines"]] == [False], (
        "the PRIMARY slot is not the Project Baseline column"
    )


def test_a_source_without_baselines_answers_the_dialog_as_empty(harness: Harness) -> None:
    """p.20 of 61, corpus 15420-15421: with no baselines there is no dialog to paint.

    The list itself is the visibility answer, so the read returns an empty set rather
    than inventing a flag, and the client creates the reflection directly.
    """

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    answer = harness.service.copy_baselines(session_id, SOURCE, now=harness.clock())
    assert answer["baselines"] == (), answer
    assert answer["source"]["project_id"] == SOURCE, answer


def test_selection_beyond_the_admin_ceiling_is_refused_and_writes_nothing() -> None:
    """Corpus 30103-30107 turns the tab's number into a bound on the create, too.

    Three shapes of the same overflow are refused, and each refusal is checked to have
    written nothing: a reflection that quietly held fewer baselines than the operator
    marked would misreport itself in the difference dialog that follows.
    """

    stack = _ceiling_stack(1)
    try:
        session_id = stack.sign_in("author-1", ("project_admin",))
        _seed_source(stack, session_id)
        _capture_baseline(stack, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT"})
        _capture_baseline(stack, "BL-2", "Baseline 2", {"A110": None})

        with pytest.raises(ScenarioError) as every:
            stack.service.create_reflection(
                session_id, SOURCE, options={"copy_baselines": True}, now=stack.clock()
            )
        assert every.value.code == "BASELINE_COPY_COUNT_LIMIT_REACHED", every.value.code
        assert every.value.detail["limit"] == 1, every.value.detail
        assert every.value.detail["value"] == 2, every.value.detail
        assert every.value.detail["kind"] == "baselines_copied_with_project", every.value.detail

        with pytest.raises(ScenarioError) as marked:
            stack.service.create_reflection(
                session_id,
                SOURCE,
                options={"copy_baselines": ["BL-1", "BL-2"]},
                now=stack.clock(),
            )
        assert marked.value.code == "BASELINE_COPY_COUNT_LIMIT_REACHED", marked.value.code

        # Inside the ceiling the same request goes through, and the dialog read agrees with
        # the create about what the bound is.
        assert (
            stack.service.copy_baselines(session_id, SOURCE, now=stack.clock())["max_copy"] == 1
        )
        one = stack.service.create_reflection(
            session_id, SOURCE, options={"copy_baselines": ["BL-1"]}, now=stack.clock()
        )
        assert one["copy"]["baselines"] == 1, one
        assert stack.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE).__len__() == 1
    finally:
        stack.close()


def test_the_ceiling_counts_baselines_not_clicks() -> None:
    """A baseline marked twice is one baseline, so it cannot cross the bound twice."""

    stack = _ceiling_stack(1)
    try:
        session_id = stack.sign_in("author-1", ("project_admin",))
        _seed_source(stack, session_id)
        _capture_baseline(stack, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT"})

        twice = stack.service.create_reflection(
            session_id,
            SOURCE,
            options={"copy_baselines": ["BL-1", "BL-1"]},
            now=stack.clock(),
        )
        assert twice["copy"]["baselines"] == 1, twice
    finally:
        stack.close()


def test_the_platform_owner_is_not_bound_by_the_copy_ceiling() -> None:
    """The owner exemption is documented once and has to hold on this surface too.

    ``p6_data_limits.for_actor`` carries the 2026-12-06 instruction that the platform-owner
    account is the single exception to a ceiling. The scenario route is the surface that
    knows the session's roles, so a create that arrives with them must not be refused by the
    number that binds everyone else -- and the same session without roles still is.
    """

    stack = _ceiling_stack(1)
    try:
        session_id = stack.sign_in("author-1", ("project_admin",))
        _seed_source(stack, session_id)
        _capture_baseline(stack, "BL-1", "Baseline 1", {"A100": "WBS-STRUCT"})
        _capture_baseline(stack, "BL-2", "Baseline 2", {"A110": None})

        bound = stack.service.copy_baselines(
            session_id, SOURCE, now=stack.clock(), actor_roles=frozenset({"project_admin"})
        )
        exempt = stack.service.copy_baselines(
            session_id, SOURCE, now=stack.clock(), actor_roles=frozenset({PLATFORM_OWNER_ROLE})
        )
        assert bound["max_copy"] == 1, bound
        # The dialog answers "not bounded" rather than the stored number, because a column that
        # refuses markings the create then accepts would be lying about what may be marked.
        assert exempt["max_copy"] is None, exempt

        copied = stack.service.create_reflection(
            session_id,
            SOURCE,
            options={"copy_baselines": True},
            now=stack.clock(),
            actor_roles=frozenset({PLATFORM_OWNER_ROLE}),
        )
        assert copied["copy"]["baselines"] == 2, copied
    finally:
        stack.close()


def _id_length_stack(maximum: int) -> Harness:
    """A harness whose Admin Preferences ID Lengths tab allows ``maximum`` project characters.

    G57535-02 ch. 12 printed p. 6 of 49 gives the tab: “Click the ID Lengths tab, then
    specify the number of characters each code may have. Valid values are 1-40.”, and the
    Note on that same page says the change binds “only applies when you add new codes or
    edit existing codes”. The identical procedure prints as the fourth page of G57530-01
    ch. 4. Project ID is the sixth of the six
    codes the tab lists, and the reflection create is the one documented operation that
    writes a new project ID while a tab already exists to be read - the source's - so the
    policy arrives as the same ``P6IdLengthPolicy`` shape the Administration screen is wired
    to rather than as a number this fixture invented.
    """

    lengths = IdLengths.defaults().replaced(project_id=maximum)
    return Harness(
        id_lengths=P6IdLengthPolicy(lambda tenant_id, project_id: lengths)
    )


def test_the_project_id_maximum_bounds_the_reflection_id_written() -> None:
    """The sixth field of the tab bites the copy, and the refusal writes nothing.

    Two directions are measured: a typed ID past the stored maximum is refused with the
    tab's own code and detail, and the same create inside the maximum goes through. The
    refusal is checked to have left neither a scenario link nor a project behind, because a
    ceiling that refuses the copy after the copy exists is a worse answer than no ceiling.
    """

    stack = _id_length_stack(10)
    try:
        session_id = stack.sign_in("author-1", ("project_admin",))
        _seed_source(stack, session_id)

        with pytest.raises(ScenarioError) as over:
            stack.service.create_reflection(
                session_id,
                SOURCE,
                reflection_project_id="CUBI-SRC-REFLECTION-LONG",
                now=stack.clock(),
            )
        assert over.value.code == "PROJECT_ID_TOO_LONG", over.value.code
        assert over.value.detail["kind"] == "project_id", over.value.detail
        assert over.value.detail["limit"] == 10, over.value.detail
        assert over.value.detail["length"] == 24, over.value.detail
        assert stack.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()
        assert stack.audit.events == []
        # The register answers an unknown project and an unauthorised one with the same
        # code, so the read refusing is the evidence that no project was created under the
        # refused ID - which is what the route leg of this ceiling asserts over HTTP. The
        # lifecycle error carries that code as its message, and the route is what turns it
        # into the 403 body.
        with pytest.raises(ProjectLifecycleError) as missing:
            stack.lifecycle.get_project(
                session_id, "CUBI-SRC-REFLECTION-LONG", now=stack.clock()
            )
        assert missing.value.args[0] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", (
            missing.value.args
        )

        # An ID that fits the same stored maximum goes through on the same call: seven
        # characters against a ceiling of ten, so the pass measures the ceiling and not an
        # unrelated rule.
        inside = stack.service.create_reflection(
            session_id,
            SOURCE,
            reflection_project_id="CUBI-R1",
            now=stack.clock(),
        )
        assert inside["scenario"]["project_id"] == "CUBI-R1", inside
        assert inside["reflection"]["project_id"] == "CUBI-R1", inside
        assert len(stack.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE)) == 1
    finally:
        stack.close()


def test_a_generated_reflection_id_meets_the_same_maximum() -> None:
    """The ceiling is on the ID written, not on the keystroke that typed it.

    With no ``reflection_project_id`` the service names the copy itself, from the source ID.
    A tab narrower than that generated name still refuses, so the field cannot be walked
    around by leaving the dialog's ID box empty - and the refusal arrives as the tab's code
    rather than as a silently longer project.
    """

    stack = _id_length_stack(9)
    try:
        session_id = stack.sign_in("author-1", ("project_admin",))
        _seed_source(stack, session_id)
        assert len(f"{SOURCE}-R1") == 11

        with pytest.raises(ScenarioError) as generated:
            stack.service.create_reflection(session_id, SOURCE, now=stack.clock())
        assert generated.value.code == "PROJECT_ID_TOO_LONG", generated.value.code
        assert generated.value.detail["limit"] == 9, generated.value.detail
        assert generated.value.detail["length"] == 11, generated.value.detail
        assert stack.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()
    finally:
        stack.close()


def test_the_platform_owner_is_not_bound_by_the_reflection_id_maximum() -> None:
    """The one documented exemption holds on this write path too.

    ``p6_id_lengths.for_actor`` carries the owner's 2026-12-06 instruction, and the route is
    the surface that knows the session's roles. The same request that a project administrator
    is refused is granted to the platform-owner account on the same tab - and the same
    session without those roles still is refused, so the exemption is the account's and not
    the test's.
    """

    stack = _id_length_stack(10)
    try:
        session_id = stack.sign_in("author-1", ("project_admin",))
        _seed_source(stack, session_id)

        with pytest.raises(ScenarioError) as bound:
            stack.service.create_reflection(
                session_id,
                SOURCE,
                reflection_project_id="CUBI-SRC-REFLECTION-LONG",
                now=stack.clock(),
                actor_roles=frozenset({"project_admin"}),
            )
        assert bound.value.code == "PROJECT_ID_TOO_LONG", bound.value.code

        copied = stack.service.create_reflection(
            session_id,
            SOURCE,
            reflection_project_id="CUBI-SRC-REFLECTION-LONG",
            now=stack.clock(),
            actor_roles=frozenset({PLATFORM_OWNER_ROLE}),
        )
        assert copied["scenario"]["project_id"] == "CUBI-SRC-REFLECTION-LONG", copied
    finally:
        stack.close()


def test_a_failed_copy_leaves_an_unlinked_reflection_and_is_audited(
    harness: Harness,
) -> None:
    """The disclosure that matters when a copy breaks halfway.

    There is no project-delete path in this codebase, so the service cannot
    remove the half-filled reflection. What it guarantees instead is that the
    project never becomes a reflection: no source link is stored, so merge and
    difference runs refuse it, and the failure is audited with the reflection id.
    """

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    def explode(*args: object, **kwargs: object) -> None:
        raise RelationshipPersistenceError("REL_TEST_FAILURE")

    harness.relationships.save = explode  # type: ignore[method-assign]

    with pytest.raises(ScenarioError) as failed:
        harness.service.create_reflection(session_id, SOURCE, now=harness.clock())

    assert failed.value.code == "SCENARIO_COPY_FAILED"
    reflection_id = failed.value.detail["reflection_project_id"]
    assert reflection_id == f"{SOURCE}-R1"
    assert harness.scenarios.get(PREVIEW_TENANT_ID, reflection_id) is None
    assert harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()
    with pytest.raises(ScenarioError) as not_a_reflection:
        harness.service.require_reflection(PREVIEW_TENANT_ID, reflection_id)
    assert not_a_reflection.value.code == "SCENARIO_NOT_A_REFLECTION"

    actions = [event["action"] for event in harness.audit.events]
    assert "scenario.reflection.create_failed" in actions
    assert "scenario.reflection.create" not in actions
    failure = next(
        event
        for event in harness.audit.events
        if event["action"] == "scenario.reflection.create_failed"
    )
    assert failure["detail"]["reason"] == "REL_TEST_FAILURE"  # type: ignore[index]
    assert failure["actor_user_id"] == "author-1"


def test_a_denied_what_if_mark_is_answered_as_a_grant_refusal(harness: Harness) -> None:
    """G57535-02 printed p.88 of 93, the Note (corpus 6541-6542).

    "Changing a project's status requires the appropriate access rights." The answer
    has to be the missing grant it is and not the broken write the old code claimed,
    because the two send the operator to different places: one goes to an
    administrator, the other retries. It also has to name the reflection project that
    stays behind, since this repository has no project-delete path (DEC-003/DEC-004).

    The seam is the lifecycle call itself, and that is honest about what the page
    means here: under the real policy the Note is defence-in-depth. The creator of a
    project owns it (`create_project` writes the owner row, and
    `permissions_for_access_level` gives an owner every permission), so the session
    that just made the reflection always holds `project.admin` on it — the ordinary
    mark is what `test_status_event_is_recorded_for_the_what_if_change` proves. What
    this service owns is the classification of the `AuthorizationError` its
    dependency is allowed to raise, which is what this test drives.
    """

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    def refuse(*args: object, **kwargs: object) -> None:
        raise AuthorizationError("authorization denied for permission=project.admin")

    harness.lifecycle.set_project_status = refuse  # type: ignore[method-assign]

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(session_id, SOURCE, now=harness.clock())

    assert refused.value.code == "SCENARIO_STATUS_WRITE_DENIED"
    assert refused.value.detail["access_rights_required"] is True
    reflection_id = refused.value.detail["reflection_project_id"]
    assert reflection_id == f"{SOURCE}-R1"
    # The sentence is the page's own reason, not the bare code: DEC-008.
    assert "access rights" in str(refused.value)
    # Nothing became a reflection: no link row, so every merge surface refuses it.
    assert harness.scenarios.get(PREVIEW_TENANT_ID, reflection_id) is None
    assert harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SOURCE) == ()
    with pytest.raises(ScenarioError) as not_a_reflection:
        harness.service.require_reflection(PREVIEW_TENANT_ID, reflection_id)
    assert not_a_reflection.value.code == "SCENARIO_NOT_A_REFLECTION"
    # The refusal says the project exists but stayed unmarked, so both halves of that
    # claim are read back from the store rather than trusted from the message.
    left = harness.lifecycle.get_project(session_id, reflection_id, now=harness.clock())
    assert left.status != "what_if"
    assert "scenario.reflection.create" not in [
        event["action"] for event in harness.audit.events
    ]


def test_a_storage_failure_during_the_what_if_mark_keeps_the_write_failure_answer(
    harness: Harness,
) -> None:
    """The other half of the split: a real write failure is still a 500-shaped error.

    Splitting p.88's Note out is only correct if nothing that was a failure before
    becomes a grant problem now, so the same seam that refuses with
    `AuthorizationError` refuses here with an ordinary storage fault and the code, the
    message and the carried reason have to come out exactly as they used to.
    """

    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    def explode(*args: object, **kwargs: object) -> None:
        raise RuntimeError("database is locked")

    harness.lifecycle.set_project_status = explode  # type: ignore[method-assign]

    with pytest.raises(ScenarioError) as failed:
        harness.service.create_reflection(session_id, SOURCE, now=harness.clock())

    assert failed.value.code == "SCENARIO_STATUS_WRITE_FAILED"
    assert failed.value.detail["access_rights_required"] is False
    assert failed.value.detail["reason"] == "database is locked"
    assert failed.value.detail["reflection_project_id"] == f"{SOURCE}-R1"
    assert "access rights" not in str(failed.value)
    assert (
        harness.scenarios.get(PREVIEW_TENANT_ID, failed.value.detail["reflection_project_id"])
        is None
    )


def test_a_successful_reflection_is_audited_once(harness: Harness) -> None:
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)

    harness.service.create_reflection(session_id, SOURCE, now=harness.clock())

    assert [event["action"] for event in harness.audit.events] == [
        "scenario.reflection.create"
    ]
    event = harness.audit.events[0]
    assert event["entity_kind"] == "scenario_reflection"
    assert event["detail"]["source_project_id"] == SOURCE  # type: ignore[index]
    assert event["detail"]["activities"] == 2  # type: ignore[index]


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


SHARED = "CUBI-DAM-001"


def _stage_shared_reference(stack: Harness, session_id: str) -> None:
    """Register a shared reference build the way the reference importer does.

    The project is created through the lifecycle so it holds a real WBS root, its
    membership rows are then removed, and the registry row is written through the
    product's own SQLite journal. What is left is the exact shape the Projects
    register renders with the *Shared* badge: reachable through
    ``GET /api/shared-projects``, absent from the personal list, and reported by
    ``is_shared_reference_project``.
    """

    stack.create_project(session_id, SHARED, "Dam Reference Build")
    stack.connection.execute(
        "DELETE FROM preview_project_member WHERE tenant_id=? AND project_id=?",
        (PREVIEW_TENANT_ID, SHARED),
    )
    journal = SQLiteReferenceJournal(stack.connection)
    journal.prepare()
    journal.register_reference(PREVIEW_TENANT_ID, SHARED, "0" * 64, 3)
    journal.commit()


def test_a_shared_reference_project_is_listed_apart_and_not_in_the_personal_list(
    harness: Harness,
) -> None:
    """The read model both the menu and the service consult (DEC-013's premise)."""

    author = harness.sign_in("author-1", ("project_admin",))
    _stage_shared_reference(harness, author)
    planner = harness.sign_in("planner-1", ("planner",))

    shared = harness.lifecycle.list_shared_reference_projects(planner, now=harness.clock())
    assert [item.project_id for item in shared] == [SHARED]
    listed = harness.lifecycle.list_projects(planner, now=harness.clock())
    assert SHARED not in [item.project_id for item in listed]


def test_a_shared_reference_project_cannot_be_reflected(harness: Harness) -> None:
    """The disabled menu and the service have to agree (DEC-010, DEC-013)."""

    author = harness.sign_in("author-1", ("project_admin",))
    _stage_shared_reference(harness, author)
    planner = harness.sign_in("planner-1", ("planner",))

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(planner, SHARED, now=harness.clock())

    assert refused.value.code == "SCENARIO_SHARED_REFERENCE_READ_ONLY"
    assert refused.value.detail["source_project_id"] == SHARED
    # Refused before anything was written: no reflection row, no link.
    assert harness.store.get_for_tenant(PREVIEW_TENANT_ID, f"{SHARED}-R1") is None
    assert list(harness.scenarios.list_for_source(PREVIEW_TENANT_ID, SHARED)) == []


def test_project_authority_does_not_unlock_a_shared_reference_source(
    harness: Harness,
) -> None:
    """No grant unlocks it, which is why the answer names the data and not a role.

    Before this gate the same request answered 400 ``authorization denied for
    permission=project.admin`` for a planner and created the reflection for a
    project admin — an incidental membership grant deciding a rule the register
    states as absolute.
    """

    author = harness.sign_in("author-1", ("project_admin",))
    _stage_shared_reference(harness, author)
    admin = harness.sign_in("admin-2", ("project_admin",))

    with pytest.raises(ScenarioError) as refused:
        harness.service.create_reflection(admin, SHARED, now=harness.clock())

    assert refused.value.code == "SCENARIO_SHARED_REFERENCE_READ_ONLY"
    assert "project.admin" not in str(refused.value)


def test_the_global_admin_still_reflects_a_shared_reference_project(
    harness: Harness,
) -> None:
    """Invariant 1: the account the authorization model never caps keeps its reach."""

    author = harness.sign_in("author-1", ("project_admin",))
    _stage_shared_reference(harness, author)
    owner = harness.sign_in("owner-1", ("global_admin",))

    result = harness.service.create_reflection(owner, SHARED, now=harness.clock())

    assert result["scenario"]["source_project_id"] == SHARED
    assert result["reflection"]["status"] == "what_if"


def test_a_personal_project_is_still_reflectable_after_the_shared_build_exists(
    harness: Harness,
) -> None:
    """The gate reads the shared list, so it must not spill onto owned projects."""

    author = harness.sign_in("author-1", ("project_admin",))
    _stage_shared_reference(harness, author)
    _seed_source(harness, author)
    builder = harness.sign_in("builder-1", ("project_admin",))
    harness.store.add_members(PREVIEW_TENANT_ID, SOURCE, ("builder-1",))

    result = harness.service.create_reflection(builder, SOURCE, now=harness.clock())

    assert result["scenario"]["source_project_id"] == SOURCE
    assert harness.store.get_for_tenant(PREVIEW_TENANT_ID, f"{SOURCE}-R1") is not None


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
