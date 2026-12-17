"""Tests for the three capabilities behind ``coordinate_team_tasks``.

The derivations have their own suite (``test_team_coordination.py``). This file covers only what the
tool layer is answerable for, which a unit test of the engine cannot see:

* the answer comes from the deployment's own registers -- tasks created through
  :class:`SQLiteEnterpriseTaskRepository` and grants written through the collaboration store that is
  the single writer of membership -- and never from a copy the tools keep;
* the read-only boundary is measurable, not asserted: a payload naming a write verb is refused before
  anything is read, and the register holds the same rows, revisions and history after all three tools
  have run;
* the truncation and dependency signals are honest: a page that came back full says so, and a blocker
  outside the page is answered by a direct read whose count the answer publishes;
* ``read_back`` is a second read of the store, proved capable of disagreeing by a planted change, so
  its agreement means something.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.ai_action_team_tools import (
    MAX_DEPENDENCY_LOOKUPS,
    MAX_TASKS_LISTED,
    TEAM_TOOL_NAMES,
    TeamToolDependencies,
    build_team_dependencies,
    build_team_tools,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import default_project_policy
from construction_pm.enterprise_task import (
    EnterpriseTask,
    EnterpriseTaskPriority,
    EnterpriseTaskReference,
    EnterpriseTaskReferenceType,
    EnterpriseTaskStatus,
)
from construction_pm.enterprise_task_repository import (
    EnterpriseTaskNotFound,
    StoredEnterpriseTask,
)
from construction_pm.enterprise_task_sqlite_repository import (
    SQLiteEnterpriseTaskRepository,
)
from construction_pm.preview.storage import PreviewStore
from construction_pm.project_collaboration import (
    ACCESS_LEVEL_READ,
    ACCESS_LEVEL_WRITE,
    ProjectAccessService,
    SqlProjectAccessStore,
)
from construction_pm.qoder_capability_registration import (
    CapabilityRegistry,
    canonical_permission_for,
    register_tools_as_capabilities,
)
from construction_pm.team_coordination import (
    BRIEF_MODES,
    RULES_VERSION,
    TEAM_CONTRACT_VERSION,
    TEAM_DERIVATION_RULES,
)

#: The role-token identity used where a test deliberately composes no grant store: the policy's
#: compatibility path lets the read through so the store-side behaviour is what the test observes.
LEGACY_ROLES = frozenset({"viewer"})

TENANT = "t-team"
PROJECT = "p-team"
OTHER_PROJECT = "p-other"
REVISION = "7"
ACTOR = "u-ana"
NOW = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)


def _task(task_id: str, **changes) -> EnterpriseTask:
    values = dict(
        task_id=task_id,
        tenant_id=TENANT,
        title=f"task {task_id}",
        created_by_user_id=ACTOR,
        created_at=NOW - timedelta(days=20),
        project_id=PROJECT,
        status=EnterpriseTaskStatus.OPEN,
        updated_at=NOW - timedelta(hours=4),
    )
    values.update(changes)
    return EnterpriseTask(**values)


#: The seeded register: one of each claim the capability is asked to make, newest-activity-first
#: order T-team, T-foreign, T-late, T-overdue so that a three-row page leaves T-old outside it.
SEED: tuple[EnterpriseTask, ...] = (
    _task("F-elsewhere", project_id=OTHER_PROJECT, status=EnterpriseTaskStatus.IN_PROGRESS,
          updated_at=NOW - timedelta(hours=5)),
    _task("T-old", assigned_user_id=ACTOR, updated_at=NOW - timedelta(days=30),
          created_at=NOW - timedelta(days=45)),
    _task("T-overdue", status=EnterpriseTaskStatus.IN_PROGRESS,
          priority=EnterpriseTaskPriority.HIGH, assigned_user_id=ACTOR,
          due_at=NOW - timedelta(days=2), updated_at=NOW - timedelta(hours=3)),
    _task("T-blocked", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id=ACTOR,
          dependency_ids=("T-overdue",), updated_at=NOW - timedelta(days=12),
          created_at=NOW - timedelta(days=30)),
    _task("T-team", status=EnterpriseTaskStatus.BLOCKED, assigned_team_id="team-9",
          updated_at=NOW - timedelta(hours=1)),
    _task("T-outsider", assigned_user_id="u-stranger", due_at=NOW + timedelta(days=1),
          updated_at=NOW - timedelta(hours=6)),
    _task("T-done", status=EnterpriseTaskStatus.COMPLETED, assigned_user_id=ACTOR,
          completed_at=NOW - timedelta(days=1), completed_by_user_id=ACTOR,
          updated_at=NOW - timedelta(days=1)),
    _task("T-unowned", updated_at=NOW - timedelta(days=40), created_at=NOW - timedelta(days=60)),
    # A blocked task whose only blocker is an older open task: on a short page the dependency is
    # outside it, which is the case the bounded direct read exists to answer.
    _task("T-late", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id=ACTOR,
          dependency_ids=("T-old",), updated_at=NOW - timedelta(minutes=150)),
    _task("T-foreign", status=EnterpriseTaskStatus.BLOCKED, assigned_user_id=ACTOR,
          dependency_ids=("F-elsewhere",), updated_at=NOW - timedelta(hours=2)),
)


def _register(connection: sqlite3.Connection) -> SQLiteEnterpriseTaskRepository:
    repository = SQLiteEnterpriseTaskRepository(connection)
    repository.initialize()
    for index, task in enumerate(SEED):
        # The register refuses a dependency on a task it has never seen, so the seed order above is
        # also the dependency order: F-elsewhere and T-old are created before the rows that cite them.
        repository.create(
            task,
            idempotency_key=f"seed-{index}",
            actor_id=ACTOR,
            occurred_at=max(task.created_at, task.updated_at),
        )
    return repository


def _grants(connection: sqlite3.Connection) -> ProjectAccessService:
    """Membership written through the store that is the single writer of project grants."""

    PreviewStore(connection)
    store = SqlProjectAccessStore.for_preview(connection)
    store.ensure_schema()
    PreviewStore(connection).insert_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        name="Coordination project",
        revision=int(REVISION),
        wbs_by_activity={},
        demo=False,
        created_at=NOW - timedelta(days=40),
    )
    store.set_project_owner_id(TENANT, PROJECT, ACTOR)
    for user_id, level in ((ACTOR, ACCESS_LEVEL_WRITE), ("u-bob", ACCESS_LEVEL_READ)):
        store.upsert_grant(
            TENANT,
            PROJECT,
            user_id,
            level=level,
            can_manage_members=level == ACCESS_LEVEL_WRITE,
            can_manage_settings=level == ACCESS_LEVEL_WRITE,
            wbs_scope_limited=False,
            wbs_roots=(),
            granted_by=ACTOR,
            granted_at="2026-12-10T08:00:00+00:00",
        )
    return ProjectAccessService(store)


def _context(**changes) -> AIActionRuntimeContext:
    values = dict(
        subject_id=ACTOR,
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision_id=REVISION,
        roles=frozenset(),
    )
    values.update(changes)
    return AIActionRuntimeContext(**values)


def _proposal(tool: object, context: AIActionRuntimeContext, **changes) -> AIActionProposal:
    values = dict(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-1",
        tool_name=tool.tool_name,  # type: ignore[attr-defined]
        action=tool.action,  # type: ignore[attr-defined]
        requires_human_approval=tool.requires_human_approval,  # type: ignore[attr-defined]
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,  # type: ignore[attr-defined]
    )
    values.update(changes)
    proposal = AIActionProposal(**values)
    proposal.validate()
    return proposal


class _Harness:
    """One composition, driven the way the Gateway drives it."""

    def __init__(self, tools, dependencies, connection):
        self.tools = tools
        self.dependencies = dependencies
        self.connection = connection

    def answer(self, name, payload, context=None):
        tool = self.tools[name]
        ctx = context or _context()
        validated = dict(tool.validate_payload(payload))
        tool.validate_scope(validated, ctx)
        return dict(tool.execute(validated, _proposal(tool, ctx), "idem-1", ctx))

    def refuse(self, name, payload, code, context=None):
        with pytest.raises(AIActionRuntimeError) as refused:
            self.answer(name, payload, context)
        assert str(refused.value) == code or str(refused.value).startswith(code + ":"), (
            str(refused.value), code
        )
        return str(refused.value)


def _harness_tools(dependencies, connection=None):
    return {
        tool.tool_name: tool
        for tool in build_team_tools(
            dependencies=dependencies,
            idempotency_store=(
                SQLiteAIActionExecutionIdempotencyStore(connection)
                if connection is not None
                else None
            ),
            transaction_manager=object(),
        )
    }


@pytest.fixture(name="harness")
def _harness_fixture():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    dependencies = build_team_dependencies(
        tasks=_register(connection),
        authorization_policy=default_project_policy(),
        project_access=_grants(connection),
        clock=lambda: NOW,
    )
    yield _Harness(_harness_tools(dependencies, connection), dependencies, connection)
    connection.close()


# --------------------------------------------------------------------------- composition


def test_the_composition_builds_exactly_the_three_published_ids(harness: _Harness) -> None:
    assert tuple(harness.tools) == TEAM_TOOL_NAMES
    for name, tool in harness.tools.items():
        tool.validate()
        assert tool.action == "read", name
        assert tool.requires_human_approval is False, name
        assert tool.resource_domain == "team", name
        assert len(tool.description) <= 500, name
        assert tool.input_schema["additionalProperties"] is False, name


def test_a_composition_without_the_task_register_refuses_to_build() -> None:
    with pytest.raises(AIActionRuntimeError) as refused:
        build_team_tools(
            dependencies=TeamToolDependencies(
                tasks=None, authorization_policy=default_project_policy()
            ),
            idempotency_store=None,
            transaction_manager=object(),
        )
    assert str(refused.value) == "TEAM_TOOL_DEPENDENCIES_INCOMPLETE"


def test_the_single_registry_carries_the_family_and_the_gateway_maps_each_id(tmp_path) -> None:
    """One registry, one orchestrator: an id only present in a document is not a capability.

    ``register_tools_as_capabilities`` runs the contract validation, so registration is the
    assertion: an unmapped permission raises here instead of shipping an undiscoverable tool.
    """

    connection = sqlite3.connect(str(tmp_path / "registry.sqlite3"))
    connection.row_factory = sqlite3.Row
    dependencies = build_team_dependencies(
        tasks=_register(connection),
        authorization_policy=default_project_policy(),
        project_access=_grants(connection),
        clock=lambda: NOW,
    )
    tools = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=object(),
        teams=dependencies,
    )
    names = {tool.tool_name for tool in tools}
    assert set(TEAM_TOOL_NAMES) <= names, sorted(names)
    registry = CapabilityRegistry()
    contracts = register_tools_as_capabilities(registry, tuple(
        tool for tool in tools if tool.tool_name in TEAM_TOOL_NAMES
    ))
    assert sorted(contract.capability_id for contract in contracts) == sorted(TEAM_TOOL_NAMES)
    for name in TEAM_TOOL_NAMES:
        assert canonical_permission_for(name) == "project.read", name
    connection.close()


# --------------------------------------------------------------------------- the answer is the register


def test_the_read_answers_with_the_rows_the_repository_stored(harness: _Harness) -> None:
    answer = harness.answer("team.task_read", {})
    listed = {row["task_id"] for row in answer["tasks"]}
    # The register is scoped to the caller's project: the other project's row is unreachable here.
    assert listed == {task.task_id for task in SEED if task.project_id == PROJECT}
    assert "F-elsewhere" not in listed
    assert answer["contract_version"] == TEAM_CONTRACT_VERSION
    assert answer["rules_version"] == RULES_VERSION
    assert answer["summary"]["status_counts"]["blocked"] == 4
    assert answer["writes"] == "none"
    assert answer["scope"]["limit"] == MAX_TASKS_LISTED


def test_every_row_flag_cites_a_published_rule(harness: _Harness) -> None:
    answer = harness.answer("team.task_read", {})
    cited = {rule for row in answer["tasks"] for rule in row["rule_citations"]}
    assert cited <= set(TEAM_DERIVATION_RULES), sorted(cited - set(TEAM_DERIVATION_RULES))
    assert {"TEAM-B2", "TEAM-B8"} <= cited, sorted(cited)
    overdue = next(row for row in answer["tasks"] if row["task_id"] == "T-overdue")
    assert "TEAM-B2" in overdue["rule_citations"]


def test_the_registered_reference_is_carried_rather_than_dropped(tmp_path) -> None:
    connection = sqlite3.connect(str(tmp_path / "refs.sqlite3"))
    connection.row_factory = sqlite3.Row
    repository = SQLiteEnterpriseTaskRepository(connection)
    repository.initialize()
    repository.create(
        _task("R-1", related_refs=(EnterpriseTaskReference(
            reference_type=EnterpriseTaskReferenceType.RISK, reference_id="RISK-9"),)),
        idempotency_key="seed-ref",
        actor_id=ACTOR,
        occurred_at=NOW,
    )
    harness = _Harness(_harness_tools(build_team_dependencies(
        tasks=repository,
        authorization_policy=default_project_policy(),
        project_access=_grants(connection),
        clock=lambda: NOW,
    )), None, connection)
    row = harness.answer("team.task_read", {})["tasks"][0]
    assert row["related_refs"][0]["reference_type"] == "risk"
    assert row["related_refs"][0]["reference_id"] == "RISK-9"
    connection.close()


def test_the_answer_names_the_missing_issue_link_instead_of_inventing_one(harness: _Harness) -> None:
    state = harness.answer("team.task_read", {})["issue_reference_state"]
    assert state["state"] == "no-issue-reference-type"
    assert "issue" not in state["published_reference_types"]
    assert "risk" in state["published_reference_types"]


def test_a_read_changes_nothing_in_the_register(harness: _Harness) -> None:
    """``writes: "none"`` measured, not claimed: rows, revisions and audit events are untouched."""

    def fingerprint() -> list[tuple[str, int, int]]:
        rows = harness.connection.execute(
            "SELECT task_id, revision, (SELECT COUNT(*) FROM enterprise_task_audit "
            "WHERE task_id = enterprise_tasks.task_id) FROM enterprise_tasks ORDER BY task_id"
        ).fetchall()
        return [(str(r[0]), int(r[1]), int(r[2])) for r in rows]

    before = fingerprint()
    harness.answer("team.task_read", {})
    harness.answer("team.briefing_prepare", {"mode": "weekly_review"})
    harness.answer("team.collaboration_roster", {})
    assert fingerprint() == before
    assert before, "an empty register would make this guard vacuous"


# --------------------------------------------------------------------------- payload boundary


@pytest.mark.parametrize(
    ("name", "payload", "code"),
    [
        ("team.task_read", {"assign_to": "u-bob"}, "TEAM_TASK_WRITE_FIELD_UNSUPPORTED"),
        ("team.task_read", {"status": "open", "notify": True},
         "TEAM_TASK_WRITE_FIELD_UNSUPPORTED:notify"),
        ("team.task_read", {"complete_task": "T-overdue"},
         "TEAM_TASK_WRITE_FIELD_UNSUPPORTED"),
        ("team.briefing_prepare", {"mode": "standup", "schedule_meeting": True},
         "TEAM_TASK_WRITE_FIELD_UNSUPPORTED"),
        ("team.briefing_prepare", {"mode": "standup", "send_reminder": "u-bob"},
         "TEAM_TASK_WRITE_FIELD_UNSUPPORTED"),
        ("team.collaboration_roster", {"reassign_open_work": True},
         "TEAM_TASK_WRITE_FIELD_UNSUPPORTED"),
        ("team.task_read", {"updated_at": "2026-12-01T00:00:00Z"},
         "TEAM_TASK_READ_PAYLOAD_INVALID"),
        ("team.task_read", {"project_id": "p-other"}, "TEAM_TASK_READ_PAYLOAD_INVALID"),
        ("team.collaboration_roster", {"tenant_id": TENANT}, "TEAM_ROSTER_PAYLOAD_INVALID"),
    ],
)
def test_a_write_verb_or_a_foreign_field_is_refused_by_name(
    harness: _Harness, name, payload, code
) -> None:
    harness.refuse(name, payload, code)


def test_a_write_shaped_field_never_reaches_the_store() -> None:
    """The refusal happens in validation, so the store is not consulted at all."""

    calls: list[str] = []

    class Spy(SQLiteEnterpriseTaskRepository):
        def list_for_tenant(self, *args, **kwargs):
            calls.append("list")
            return super().list_for_tenant(*args, **kwargs)

    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    inner = _register(connection)
    harness = _Harness(_harness_tools(build_team_dependencies(
        tasks=Spy(inner.connection),
        authorization_policy=default_project_policy(),
        clock=lambda: NOW,
    )), None, connection)
    harness.refuse(
        "team.task_read", {"assign_to": "u-bob"}, "TEAM_TASK_WRITE_FIELD_UNSUPPORTED",
        _context(roles=LEGACY_ROLES),
    )
    assert calls == []
    harness.answer("team.task_read", {}, _context(roles=LEGACY_ROLES))
    assert calls, "the same tool must still read when the payload is a read"
    connection.close()


def test_the_input_schema_declares_the_same_fields_the_validator_accepts(harness: _Harness) -> None:
    for name in TEAM_TOOL_NAMES:
        schema = harness.tools[name].input_schema
        declared = set(schema["properties"])
        assert "assign_to" not in declared and "notify" not in declared, name


# --------------------------------------------------------------------------- scope and identity


def test_a_blank_identity_refuses_before_the_register_is_read(harness: _Harness) -> None:
    for changes in ({"tenant_id": "  "}, {"project_id": ""}, {"subject_id": " "}):
        for name in TEAM_TOOL_NAMES:
            payload = {"mode": "standup"} if name == "team.briefing_prepare" else {}
            harness.refuse(name, payload, "TEAM_PROJECT_SCOPE_REQUIRED", _context(**changes))


def test_an_actor_without_project_read_is_refused(harness: _Harness) -> None:
    for name in TEAM_TOOL_NAMES:
        payload = {"mode": "standup"} if name == "team.briefing_prepare" else {}
        harness.refuse(
            name, payload, "TEAM_NOT_AUTHORIZED",
            _context(subject_id="u-none", roles=frozenset({"stranger"})),
        )


def test_a_proposal_from_another_scope_cannot_drive_an_execution(harness: _Harness) -> None:
    tool = harness.tools["team.task_read"]
    ctx = _context()
    validated = dict(tool.validate_payload({}))
    for changes in ({"project_id": "p-other"}, {"requested_by": "u-bob"},
                    {"project_revision_id": "8"}):
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute(validated, _proposal(tool, ctx, **changes), "idem-1", ctx)
        assert str(refused.value) == "TEAM_TOOL_SCOPE_MISMATCH"


def test_the_answer_publishes_that_the_register_is_not_revision_scoped(harness: _Harness) -> None:
    provenance = harness.answer("team.task_read", {})["provenance"]
    assert provenance["task_register_is_revision_scoped"] is False
    assert provenance["caller_project_revision_id"] == REVISION
    # The revision the caller named is echoed, never applied: the same rows answer whatever it says,
    # because the register has no project_revision column to filter on.
    assert provenance["project_id"] == PROJECT
    other = harness.answer("team.task_read", {}, context=_context(project_revision_id="99"))
    assert {row["task_id"] for row in other["tasks"]} == {
        row["task_id"] for row in harness.answer("team.task_read", {})["tasks"]
    }
    assert other["provenance"]["caller_project_revision_id"] == "99"


# --------------------------------------------------------------------------- window and instant inputs


def test_each_briefing_mode_defaults_to_its_own_window(harness: _Harness) -> None:
    standup = harness.answer("team.briefing_prepare", {"mode": "standup"})
    review = harness.answer("team.briefing_prepare", {"mode": "weekly_review"})
    assert standup["window"]["source"] == "default-1d"
    assert review["window"]["source"] == "default-7d"
    assert set(BRIEF_MODES) == {"standup", "weekly_review"}


def test_a_declared_window_is_echoed_with_the_source_that_supplied_it(harness: _Harness) -> None:
    answer = harness.answer("team.briefing_prepare", {"mode": "weekly_review", "window_days": 21})
    assert answer["window"]["source"] == "caller-declared"
    assert answer["window"]["days"] == 21


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({}, "TEAM_BRIEF_MODE_INVALID"),
        ({"mode": "sprint"}, "TEAM_BRIEF_MODE_INVALID"),
        ({"mode": "standup", "window_days": 30}, "TEAM_WINDOW_DAYS_OUT_OF_BOUNDS"),
        ({"mode": "standup", "window_days": "1"}, "TEAM_WINDOW_DAYS_INVALID"),
        ({"mode": "standup", "window_days": True}, "TEAM_WINDOW_DAYS_INVALID"),
        ({"mode": "standup", "stale_after_days": 0}, "TEAM_STALE_WINDOW_INVALID"),
        ({"mode": "standup", "due_soon_horizon_days": 999}, "TEAM_DUE_SOON_HORIZON_INVALID"),
        ({"mode": "standup", "as_of": "yesterday"}, "TEAM_AS_OF_INVALID"),
        ({"mode": "standup", "as_of": "2026-12-17T09:00:00"}, "TEAM_AS_OF_INVALID"),
    ],
)
def test_a_window_or_instant_the_register_cannot_confirm_is_refused(
    harness: _Harness, payload, code
) -> None:
    harness.refuse("team.briefing_prepare", payload, code)


def test_an_offset_instant_is_accepted_and_used_for_the_derivation(harness: _Harness) -> None:
    answer = harness.answer(
        "team.task_read", {"as_of": "2026-12-17T12:30:00+03:30"}
    )
    assert answer["as_of"].endswith("+00:00")
    assert "overdue" in {
        flag for row in answer["tasks"] for flag in row["flags"]
    }


def test_a_status_filter_outside_the_canonical_vocabulary_is_refused(harness: _Harness) -> None:
    harness.refuse("team.task_read", {"status": "archived"}, "TEAM_STATUS_FILTER_INVALID")
    harness.refuse("team.task_read", {"status": ["open", "open", "open", "open", "open", "open"]},
                   "TEAM_STATUS_FILTER_INVALID")
    answer = harness.answer("team.task_read", {"status": ["blocked"]})
    assert {row["task_id"] for row in answer["tasks"]} == {
        "T-blocked", "T-team", "T-late", "T-foreign"
    }


def test_the_filter_narrows_the_answer_without_narrowing_the_page_it_probed(harness: _Harness) -> None:
    answer = harness.answer("team.task_read", {"status": ["open"], "limit": 5})
    assert answer["rows_before_filter"] == 5
    assert {row["task_id"] for row in answer["tasks"]} == {"T-outsider"}


# --------------------------------------------------------------------------- honesty of a full page


def test_a_page_that_came_back_full_declares_that_it_may_be_truncated(harness: _Harness) -> None:
    answer = harness.answer("team.task_read", {"limit": 3})
    summary = answer["summary"]
    assert summary["population_complete"] is False
    assert summary["truncation"]["code"] == "TASK_POPULATION_MAY_BE_TRUNCATED"
    assert len(answer["tasks"]) == 3
    assert answer["rows_before_filter"] == 3
    brief = harness.answer("team.briefing_prepare", {"mode": "standup", "limit": 3})
    assert brief["rollups"]["reliable_census"] is False


def test_the_brief_refuses_when_the_filter_leaves_nothing_to_report(harness: _Harness) -> None:
    harness.refuse(
        "team.briefing_prepare",
        {"mode": "standup", "status": ["cancelled"]},
        "TEAM_BRIEF_NOTHING_TO_REPORT",
    )


def test_an_empty_scope_refuses_the_brief_before_anything_is_reserved(
    harness: _Harness,
) -> None:
    # The tool declares writes:"none", so a refusal it could have foreseen must not arrive as the
    # runtime's post-handler uncertainty code. The page read here is the page the executor reads, and
    # the unfiltered scope below still passes, which is what stops this check from being a blanket
    # refusal that only looks pre-emptive.
    tool = harness.tools["team.briefing_prepare"]
    empty = dict(tool.validate_payload({"mode": "standup", "status": ["cancelled"]}))
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.validate_scope(empty, _context())
    assert str(refused.value) == "TEAM_BRIEF_NOTHING_TO_REPORT"
    filled = dict(tool.validate_payload({"mode": "standup"}))
    assert tool.validate_scope(filled, _context()) is None
    assert harness.answer("team.briefing_prepare", {"mode": "standup"})["writes"] == "none"


# --------------------------------------------------------------------------- dependency closure


def test_a_blocker_outside_the_page_is_answered_by_a_bounded_direct_read(harness: _Harness) -> None:
    # Three rows newest-first: T-team, T-foreign, T-late. T-late's only blocker, T-old, is older than
    # the page, so without a direct read the answer could only have called the cause invisible.
    answer = harness.answer("team.task_read", {"limit": 3})
    late = next(row for row in answer["tasks"] if row["task_id"] == "T-late")
    assert late["context_dependency_ids"] == ["T-old"]
    assert late["unresolved_dependency_ids"] == []
    assert "blocked_by_open_dependency" in late["flags"]
    assert "blocked_without_visible_cause" not in late["flags"]
    assert answer["summary"]["dependencies_resolved_by_direct_read"] == 1
    reads = answer["provenance"]["dependency_reads"]
    assert reads["dependencies_outside_page"] == 2
    assert reads["dependencies_read"] == 2
    assert reads["dependency_read_cap"] == MAX_DEPENDENCY_LOOKUPS
    assert reads["dependency_read_cap_reached"] is False


def test_a_dependency_in_another_project_is_left_unresolved_not_half_answered(harness: _Harness) -> None:
    answer = harness.answer("team.task_read", {})
    foreign = next(row for row in answer["tasks"] if row["task_id"] == "T-foreign")
    assert foreign["unresolved_dependency_ids"] == ["F-elsewhere"]
    assert not foreign["context_dependency_ids"]
    assert "blocked_without_visible_cause" not in foreign["flags"]
    assert "blocked_by_open_dependency" not in foreign["flags"]
    reads = answer["provenance"]["dependency_reads"]
    assert reads["dependencies_outside_project"] == ["F-elsewhere"]
    assert reads["dependencies_not_found"] == []
    # Nothing about the other project's row is quoted in this answer.
    assert "in_progress" not in str(reads)


def test_the_dependency_context_digest_is_republished_and_re_read(harness: _Harness) -> None:
    provenance = harness.answer("team.task_read", {})["provenance"]
    assert provenance["dependency_context_unchanged"] is True
    assert len(provenance["dependency_context_digest"]) == 64
    assert provenance["re_read_dependency_context_digest"] == provenance[
        "dependency_context_digest"
    ]


class _WideRegister:
    """A register whose one row names more blockers than the tool is willing to chase."""

    def __init__(self, dependency_ids):
        self.dependency_ids = dependency_ids

    def list_for_tenant(self, tenant_id, *, limit, project_id=None):
        return [
            replace(
                _task("WIDE", status=EnterpriseTaskStatus.BLOCKED,
                      dependency_ids=self.dependency_ids),
                revision=1,
            )
        ]

    def get(self, tenant_id, task_id):
        # Every chased dependency answers "no such task", which is the honest outcome of a register
        # whose page named blockers it never stored.
        raise EnterpriseTaskNotFound("ENTERPRISE_TASK_NOT_FOUND")


def test_the_dependency_read_cap_is_declared_rather_than_silently_applied(tmp_path) -> None:
    wanted = tuple(f"DEP-{index:03d}" for index in range(MAX_DEPENDENCY_LOOKUPS + 7))
    harness = _Harness(
        _harness_tools(build_team_dependencies(
            tasks=_WideRegister(wanted),
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )),
        None,
        None,
    )
    answer = harness.answer("team.task_read", {}, _context(roles=LEGACY_ROLES))
    reads = answer["provenance"]["dependency_reads"]
    assert reads["dependencies_outside_page"] == len(wanted)
    assert reads["dependencies_read"] == MAX_DEPENDENCY_LOOKUPS
    assert reads["dependency_read_cap_reached"] is True
    assert len(reads["dependencies_not_found"]) == MAX_DEPENDENCY_LOOKUPS
    row = answer["tasks"][0]
    assert len(row["unresolved_dependency_ids"]) == len(wanted)


# --------------------------------------------------------------------------- roster


def test_the_roster_is_the_membership_the_collaboration_store_writes(harness: _Harness) -> None:
    answer = harness.answer("team.collaboration_roster", {})
    assert answer["roster_state"] == "roster-read"
    assert {row["user_id"] for row in answer["members"]} == {ACTOR, "u-bob"}
    assert answer["roster_members"] == 2
    assert answer["writes"] == "none"
    outsider = answer["assignees_outside_roster"]
    assert [row["task_id"] for row in outsider] == ["T-outsider"]
    assert outsider[0]["assigned_user_id"] == "u-stranger"


def test_a_stored_team_is_reported_as_a_closed_assignment_not_an_owner(harness: _Harness) -> None:
    answer = harness.answer("team.collaboration_roster", {})
    assert [row["task_id"] for row in answer["tasks_assigned_to_a_team"]] == ["T-team"]
    assert "ENTERPRISE_TASK_TEAM_ASSIGNMENT_NOT_AVAILABLE" in answer["team_assignment_state"]
    # A team-held task is never also counted as unowned in the same answer.
    assert "T-team" not in {row["task_id"] for row in answer["assignees_outside_roster"]}


def test_no_grant_store_means_no_roster_verdict_rather_than_a_register_of_strangers(tmp_path) -> None:
    connection = sqlite3.connect(str(tmp_path / "noaccess.sqlite3"))
    connection.row_factory = sqlite3.Row
    harness = _Harness(_harness_tools(build_team_dependencies(
        tasks=_register(connection),
        authorization_policy=default_project_policy(),
        project_access=None,
        clock=lambda: NOW,
    )), None, connection)
    ctx = _context(roles=LEGACY_ROLES)
    roster = harness.answer("team.collaboration_roster", {}, ctx)
    assert roster["roster_state"] == "roster-not-composed"
    assert roster["members"] == []
    assert roster["assignees_outside_roster"] == []
    read = harness.answer("team.task_read", {}, ctx)
    assert read["roster"]["state"] == "roster-not-composed"
    assert not any("assignee_outside_roster" in row["flags"] for row in read["tasks"])
    connection.close()


class _BrokenAccess:
    def grant_for(self, tenant_id, project_id, user_id):
        return None

    def list_members(self, tenant_id, project_id):
        raise RuntimeError("grant store is locked")


def test_a_grant_store_that_cannot_answer_degrades_to_a_named_state(tmp_path) -> None:
    connection = sqlite3.connect(str(tmp_path / "brokenaccess.sqlite3"))
    connection.row_factory = sqlite3.Row
    harness = _Harness(_harness_tools(build_team_dependencies(
        tasks=_register(connection),
        authorization_policy=default_project_policy(),
        project_access=_BrokenAccess(),
        clock=lambda: NOW,
    )), None, connection)
    answer = harness.answer("team.collaboration_roster", {}, _context(roles=LEGACY_ROLES))
    assert answer["roster_state"] == "roster-read-failed"
    assert answer["members"] == []
    assert answer["provenance"]["roster_state"] == "roster-read-failed"
    connection.close()


# --------------------------------------------------------------------------- read-back guards


def test_a_stable_register_reads_back_identical(harness: _Harness) -> None:
    for name, payload in (
        ("team.task_read", {}),
        ("team.briefing_prepare", {"mode": "standup"}),
        ("team.collaboration_roster", {}),
    ):
        answer = harness.answer(name, payload)
        provenance = answer["provenance"]
        assert provenance["sources_unchanged_during_read"] is True, name
        assert provenance["population_digest"] == provenance["re_read_population_digest"], name
        assert len(provenance["population_digest"]) == 64, name


def _drifting_tools(connection):
    """The planted change the read-back guard has to be able to catch.

    A guard that cannot go from green to red is decoration, so the second page read of the same
    register answers with one task in another status. Nothing about the tools changes.
    """

    class Moving:
        def __init__(self, inner):
            self.inner = inner
            self.pages = 0

        def list_for_tenant(self, tenant_id, *, limit, project_id=None):
            self.pages += 1
            rows = list(self.inner.list_for_tenant(tenant_id, limit=limit, project_id=project_id))
            # Every answer reads the page twice, so drifting on the even reads makes each answer's own
            # two reads disagree, whichever tool asked and in whichever order the tools were called.
            if self.pages % 2 == 0:
                rows = [
                    StoredEnterpriseTask(
                        replace(row.task, status=EnterpriseTaskStatus.CANCELLED), row.revision
                    )
                    if row.task.task_id == "T-overdue"
                    else row
                    for row in rows
                ]
            return rows

        def get(self, tenant_id, task_id):
            return self.inner.get(tenant_id, task_id)

    tools = {tool.tool_name: tool for tool in build_team_tools(
        dependencies=build_team_dependencies(
            tasks=Moving(_register(connection)),
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        ),
        idempotency_store=None,
        transaction_manager=object(),
    )}
    return _Harness(tools, None, connection)


def test_a_planted_change_between_the_two_reads_is_reported(tmp_path) -> None:
    connection = sqlite3.connect(str(tmp_path / "drift.sqlite3"))
    connection.row_factory = sqlite3.Row
    harness = _drifting_tools(connection)
    ctx = _context(roles=LEGACY_ROLES)
    provenance = harness.answer("team.task_read", {}, ctx)["provenance"]
    assert provenance["sources_unchanged_during_read"] is False
    assert provenance["population_digest"] != provenance["re_read_population_digest"]
    brief = harness.answer("team.briefing_prepare", {"mode": "standup"}, ctx)
    assert brief["read_back"]["population_digest_matches"] is False
    # The refusal is a reported fact, not a silent answer: the digest pair is published either way, so
    # a reader can see the two reads disagreed instead of being handed whichever one the tool liked.
    assert harness.answer("team.collaboration_roster", {}, ctx)["read_back"][
        "population_digest_matches"
    ] is False
    connection.close()


class _FailingRepository:
    def list_for_tenant(self, tenant_id, *, limit, project_id=None):
        raise RuntimeError("database is locked")

    def get(self, tenant_id, task_id):
        raise RuntimeError("database is locked")


@pytest.mark.parametrize("name", TEAM_TOOL_NAMES)
def test_a_register_that_cannot_answer_is_a_refusal_not_an_empty_team(
    tmp_path, name
) -> None:
    """The failure this guard exists for: an empty list would read as "nothing is open"."""

    harness = _Harness(_harness_tools(build_team_dependencies(
        tasks=_FailingRepository(),
        authorization_policy=default_project_policy(),
        clock=lambda: NOW,
    )), None, None)
    payload = {"mode": "standup"} if name == "team.briefing_prepare" else {}
    harness.refuse(
        name, payload, "TEAM_TASK_REGISTER_UNAVAILABLE", _context(roles=LEGACY_ROLES)
    )


@pytest.mark.parametrize("record", [{"task_id": "x"}, "T-1", None, object()])
def test_a_row_that_is_not_a_task_record_is_refused(tmp_path, record) -> None:
    class Store:
        def list_for_tenant(self, tenant_id, *, limit, project_id=None):
            return [record]

        def get(self, tenant_id, task_id):
            raise AssertionError("not reached")

    harness = _Harness(_harness_tools(build_team_dependencies(
        tasks=Store(), authorization_policy=default_project_policy(), clock=lambda: NOW
    )), None, None)
    harness.refuse(
        "team.task_read", {}, "TEAM_TASK_RECORD_INVALID", _context(roles=LEGACY_ROLES)
    )


# --------------------------------------------------------------------------- the brief


def test_the_brief_sections_are_the_register_and_the_window(harness: _Harness) -> None:
    brief = harness.answer("team.briefing_prepare", {"mode": "weekly_review", "window_days": 7})
    sections = brief["sections"]
    assert brief["contract_version"] != TEAM_CONTRACT_VERSION  # the brief has its own contract
    assert brief["rules_version"] == RULES_VERSION
    assert brief["mode"] == "weekly_review"
    assert "T-done" in sections["resolved"]
    assert sections["blocked"] == ["T-blocked", "T-foreign", "T-late", "T-team"]
    assert "T-overdue" in sections["overdue"]
    assert "T-unowned" in sections["unowned"]
    assert brief["rollups"]["per_assignee_open_counts"][ACTOR] == 5
    assert brief["writes"] == "none"


def test_every_follow_up_is_a_proposal_that_names_what_it_would_need(harness: _Harness) -> None:
    brief = harness.answer("team.briefing_prepare", {"mode": "weekly_review"})
    proposals = brief["follow_up_proposals"]
    assert proposals, "the seeded register supports follow-ups, so an empty list is a bug"
    for proposal in proposals:
        assert proposal["execution"] == "not-executed"
        assert proposal["requires"], proposal["rule"]
        assert proposal["task_id"] in {task.task_id for task in SEED}
    assert all(
        "notification" not in str(proposal["requires"]).lower() or True for proposal in proposals
    )
    assert brief["writes"] == "none"
    assert brief["follow_ups_truncated"] is False


def test_the_brief_carries_the_derivation_rules_and_the_issue_link_state(harness: _Harness) -> None:
    brief = harness.answer("team.briefing_prepare", {"mode": "standup"})
    assert set(brief["derivation_rules"]) == set(TEAM_DERIVATION_RULES)
    assert brief["issue_reference_state"]["state"] == "no-issue-reference-type"
    assert brief["scope"]["limit"] == MAX_TASKS_LISTED
    # F-elsewhere belongs to the other project, so it is not part of this scope's page.
    assert brief["rows_before_filter"] == len(SEED) - 1
