"""Tests for the coaching capability — roadmap Stage 4 item 1 (``start_training_session``).

The boundary this suite has to keep honest is written at
``docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:44``: the surface is *read-only against
reference data*, session progress is persisted separately, and every lesson carries a pre-flight
readiness answer. Three consequences are testable and are tested here: a blocked pre-flight must
refuse without writing, the reference bundle must come back byte-identical from a measurement that
claims to have read it, and the journal must behave like a journal — one version per request, a
retry replayed rather than duplicated, and one engineer's sessions invisible to the next.

The store, the pre-flight rule set and the playbook have their own suites
(``test_coaching_persistence.py``, ``test_coaching_preflight.py``,
``test_coaching_playbook.py``); this file covers only what the tools layer adds.
"""

from __future__ import annotations

import copy
import json
import os
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_coaching_tools import (
    COACHING_CONTRACT_VERSION,
    COACHING_TOOL_NAMES,
    DEFAULT_REFERENCE_PROJECT,
    MAX_LISTED_HISTORY,
    MAX_NOTE_CHARS,
    MAX_SESSION_ID_CHARS,
    PROGRESS_ENTRY_KINDS,
    CoachingToolDependencies,
    build_coaching_dependencies,
    build_coaching_progress_record_tool,
    build_coaching_session_read_tool,
    build_coaching_session_start_tool,
    build_coaching_tools,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.coaching_persistence import (
    ENTRY_KINDS,
    LIST_LIMIT_MAX,
    MAX_PLAN_LESSONS,
    SESSION_CONTRACT,
    SESSION_STATUSES,
    SQLiteCoachingSessionStore,
    PostgresCoachingSessionStore,
)
from construction_pm.coaching_playbook import DEFAULT_PLAYBOOK, PLAYBOOK_VERSION
from construction_pm.importing.reference_persistence import load_bundle
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT_ID = "T-1"
#: The engineer's own project. Coaching measures ``DEFAULT_REFERENCE_PROJECT`` but the session is
#: attributed to wherever the question was asked from, so the two must never be conflated.
ASKED_FROM = "P-1"
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
PREVIEW_TENANT_ID = "cubi-preview-tenant"
PREVIEW_PROJECT_ID = "CUBI-REF-001"

BUNDLE = load_bundle()

FOUNDATION_LESSONS = tuple(
    lesson.lesson_id
    for lesson in DEFAULT_PLAYBOOK.lessons
    if lesson.skill_level == "foundation"
)


def _clock():
    return NOW


def _context(
    roles=frozenset({"project_admin"}),
    *,
    tenant_id=TENANT_ID,
    project_id=ASKED_FROM,
    subject_id="u-owner",
    project_revision_id="0",
    account_type="",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=tenant_id,
        project_id=project_id,
        subject_id=subject_id,
        project_revision_id=project_revision_id,
        roles=roles,
        account_type=account_type,
    )


def _dependencies(conn, **changes) -> CoachingToolDependencies:
    values = {
        "session_store": SQLiteCoachingSessionStore(conn),
        "authorization_policy": default_project_policy(),
        "bundle": BUNDLE,
        "clock": _clock,
    }
    values.update(changes)
    return build_coaching_dependencies(**values)


def _tools(conn, **changes):
    dependencies = _dependencies(conn, **changes)
    tools = build_coaching_tools(
        dependencies=dependencies,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    return {tool.tool_name: tool for tool in tools}, dependencies


def _proposal(tool, context) -> AIActionProposal:
    proposal = AIActionProposal(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    proposal.validate()
    return proposal


def _answer(tool, payload, context=None, key="idem-1"):
    """Run a tool the way the Gateway executor does: validate, scope-check, then execute."""

    context = context or _context()
    validated = dict(tool.validate_payload(payload))
    tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), key, context))


def _refuse(tool, payload, code, context=None, key="idem-1"):
    with pytest.raises(AIActionRuntimeError) as refused:
        _answer(tool, payload, context, key)
    assert str(refused.value) == code, str(refused.value)


def _started_session(conn=None, **changes):
    """A foundation session with one journal version, plus the pieces every journey needs."""

    conn = conn or sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn, **changes)
    answer = _answer(by_name["coaching.session_start"], {"skill_level": "foundation"})
    return conn, by_name, dependencies, answer["session_id"], answer


def _nobaseline_bundle():
    """The reference project with its approved baselines removed.

    The pre-flight's own suite proves what ``baseline.present`` decides; here it is the cheapest
    way to obtain a genuinely blocked plan over real reference rows.
    """

    variant = copy.deepcopy(BUNDLE)
    variant["projects"][DEFAULT_REFERENCE_PROJECT]["baselines"] = []
    return variant


# --------------------------------------------------------------------------- contracts


#: The two tools that end in ``session_store.append`` are writes; only the read is a read.
JOURNAL_WRITES = ("coaching.session_start", "coaching.progress_record")


def test_the_coaching_domain_splits_on_whether_a_row_is_written() -> None:
    """The classification is a decision, so it is asserted as one - against the row, not the intent.

    ``session_start`` and ``progress_record`` each reach ``session_store.append``
    (``ai_action_coaching_tools.py``), and ``session_read`` selects without writing. What the code
    persists decides the class, not how light a training session feels: an append is durable state,
    so it is proposed and approved while the read stays one-turn.

    The permission stays ``project.read`` for all three because that is the grant the coaching store
    itself checks. The bound on a reader appending rows is the approval step, which is what §6 of the
    platform rules makes mandatory for a mutation rather than a stricter grant than the served
    surface asks for.
    """

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    assert set(by_name) == set(COACHING_TOOL_NAMES)
    for tool in by_name.values():
        assert tool.resource_domain == "coaching"
        assert tool.input_schema["additionalProperties"] is False
        assert canonical_permission_for(tool.tool_name) == "project.read"
        if tool.tool_name in JOURNAL_WRITES:
            assert tool.action == "create"
            assert tool.requires_human_approval is True
        else:
            assert tool.action == "read"
            assert tool.requires_human_approval is False
        tool.validate()


def test_the_gateway_registers_the_journal_writes_as_writes() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for tool in by_name.values():
        contract = register_tools_as_capabilities(CapabilityRegistry(), (tool,))[0]
        assert contract.capability_id == tool.tool_name
        assert contract.permission == "project.read"
        if tool.tool_name in JOURNAL_WRITES:
            assert contract.side_effect == "write"
            assert contract.approval_mode == "human"
            assert contract.revision_required is True
            assert contract.service_binding == f"ai_action_runtime.propose:{tool.tool_name}"
            # A write is never advertised as replay-safe on a transport that mints a fresh key per
            # call (``mcp_server.py``: ``idempotency_key = f"mcp-" + uuid4().hex``).
            assert contract.idempotent is False
        else:
            assert contract.side_effect == "none"
            assert contract.approval_mode == "none"
            assert contract.revision_required is False
            assert contract.service_binding == f"ai_action_runtime.read:{tool.tool_name}"
            assert contract.idempotent is True


def test_the_progress_tool_cannot_append_a_second_start() -> None:
    assert PROGRESS_ENTRY_KINDS == tuple(k for k in ENTRY_KINDS if k != "started")
    assert "started" not in PROGRESS_ENTRY_KINDS


def test_the_composition_refuses_a_journal_on_another_connection() -> None:
    """Negative control for the single-connection rule.

    The read-back proof compares what ``append`` returned with what a fresh read of the store
    returns. A store on a second database would answer with rows the write never touched, turning
    that proof into decoration.
    """

    conn = sqlite3.connect(":memory:")
    dependencies = _dependencies(sqlite3.connect(":memory:"))
    with pytest.raises(AIActionRuntimeError) as refused:
        build_coaching_tools(
            dependencies=dependencies,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=SQLiteTransactionManager(conn),
        )
    assert str(refused.value) == "AI_ACTION_COACHING_TOOL_TRANSACTION_CONNECTION_MISMATCH"

    class _NoConnectionManager:
        pass

    store = SQLiteCoachingSessionStore(conn)
    with pytest.raises(AIActionRuntimeError) as refused:
        build_coaching_tools(
            dependencies=CoachingToolDependencies(
                session_store=store, authorization_policy=default_project_policy()
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=_NoConnectionManager(),
        )
    assert str(refused.value) == "AI_ACTION_COACHING_TOOL_TRANSACTION_CONNECTION_MISMATCH"


def test_composing_the_dependencies_touches_no_statement() -> None:
    """CB-15: the deployed runtime builds these tools before a request connection is bound.

    ``PostgresCoachingSessionStore`` deliberately creates nothing in ``__init__`` (migration step
    54 owns the relation), so a builder that ran DDL at composition time would take down every
    route of the deployment. The sentinel connection makes any statement a test failure.
    """

    class _NoStatementConnection:
        def execute(self, *args, **kwargs):  # pragma: no cover - must never run
            raise AssertionError("coaching composition ran a statement: " + str(args[:1]))

        def close(self) -> None:  # pragma: no cover
            raise AssertionError("coaching composition closed the request connection")

    class _Manager:
        def __init__(self, connection) -> None:
            self.connection = connection

    connection = _NoStatementConnection()
    store = PostgresCoachingSessionStore(connection)
    dependencies = build_coaching_dependencies(
        session_store=store,
        authorization_policy=default_project_policy(),
        bundle=BUNDLE,
        clock=_clock,
    )
    built = build_coaching_tools(
        dependencies=dependencies,
        idempotency_store=_Manager(connection),
        transaction_manager=_Manager(connection),
    )
    assert [tool.tool_name for tool in built] == list(COACHING_TOOL_NAMES)

    conn = sqlite3.connect(":memory:")

    class _CountingStore(SQLiteCoachingSessionStore):
        def __init__(self, connection) -> None:
            self.initialize_calls = 0
            super().__init__(connection)

        def initialize(self) -> None:
            self.initialize_calls += 1
            super().initialize()

    counting = _CountingStore(conn)
    assert counting.initialize_calls == 1
    build_coaching_tools(
        dependencies=_dependencies(conn, session_store=counting),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    assert counting.initialize_calls == 1, counting.initialize_calls


# --------------------------------------------------------------------------- payload rules


def test_start_takes_its_defaults_from_the_curriculum_not_from_a_prompt() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    start = by_name["coaching.session_start"]
    validated = dict(start.validate_payload({}))
    assert validated["reference_project"] == DEFAULT_REFERENCE_PROJECT
    assert validated["skill_level"] == "foundation"
    assert validated["lesson_ids"] is None
    assert validated["session_id"] is None
    assert validated["persisted"] is None


@pytest.mark.parametrize(
    "payload, code",
    [
        ({"reference_project": "CUBI-REF-001", "tenant_id": "T-2"}, "COACHING_START_PAYLOAD_INVALID"),
        ({"skill_level": "expert"}, "COACHING_SKILL_LEVEL_INVALID"),
        ({"skill_level": "  "}, "COACHING_SKILL_LEVEL_INVALID"),
        ({"note": "x" * (MAX_NOTE_CHARS + 1)}, "COACHING_NOTE_INVALID"),
        ({"lesson_ids": []}, "COACHING_LESSON_IDS_INVALID"),
        (
            {"lesson_ids": [f"l-{i}" for i in range(MAX_PLAN_LESSONS + 1)]},
            "COACHING_PLAN_TOO_LARGE",
        ),
        ({"session_id": "cs/../etc"}, "COACHING_SESSION_ID_INVALID"),
        ({"session_id": "cs" + "x" * MAX_SESSION_ID_CHARS}, "COACHING_SESSION_ID_INVALID"),
        ({"persisted": {"invented": True}}, "COACHING_PERSISTED_STATE_INVALID"),
        ({"persisted": [1, 2]}, "COACHING_PERSISTED_STATE_INVALID"),
    ],
)
def test_start_refuses_every_shape_it_does_not_declare(payload, code) -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    with pytest.raises(AIActionRuntimeError) as refused:
        by_name["coaching.session_start"].validate_payload(payload)
    assert str(refused.value) == code


@pytest.mark.parametrize(
    "payload, code",
    [
        ({"session_id": "cs-1"}, "COACHING_PROGRESS_ENTRY_KIND_INVALID"),
        ({"session_id": "cs-1", "entry_kind": "started"}, "COACHING_PROGRESS_ENTRY_KIND_INVALID"),
        ({"session_id": "cs-1", "entry_kind": "milestone"}, "COACHING_PROGRESS_ENTRY_KIND_INVALID"),
        ({"entry_kind": "note"}, "COACHING_SESSION_ID_REQUIRED"),
        ({"session_id": "cs-1", "entry_kind": "note", "actor_user_id": "u-2"}, "COACHING_PROGRESS_PAYLOAD_INVALID"),
        ({"session_id": "cs-1", "entry_kind": "note", "expected_version": -1}, "COACHING_EXPECTED_VERSION_INVALID"),
        ({"session_id": "cs-1", "entry_kind": "note", "expected_version": "soon"}, "COACHING_EXPECTED_VERSION_INVALID"),
        ({"session_id": "cs-1", "entry_kind": "note", "expected_version": True}, "COACHING_EXPECTED_VERSION_INVALID"),
        ({"session_id": "cs-1", "entry_kind": "note", "note": "n" * (MAX_NOTE_CHARS + 1)}, "COACHING_NOTE_INVALID"),
    ],
)
def test_progress_refuses_a_journal_entry_it_cannot_write(payload, code) -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    with pytest.raises(AIActionRuntimeError) as refused:
        by_name["coaching.progress_record"].validate_payload(payload)
    assert str(refused.value) == code


@pytest.mark.parametrize(
    "payload, code",
    [
        ({"limit": 0}, "COACHING_LIMIT_INVALID"),
        ({"limit": LIST_LIMIT_MAX + 1}, "COACHING_LIMIT_INVALID"),
        ({"limit": "twenty"}, "COACHING_LIMIT_INVALID"),
        ({"status": "archived"}, "COACHING_SESSION_STATUS_INVALID"),
        ({"sort": "recent"}, "COACHING_READ_PAYLOAD_INVALID"),
    ],
)
def test_read_refuses_a_window_the_store_cannot_honour(payload, code) -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    read = by_name["coaching.session_read"]
    with pytest.raises(AIActionRuntimeError) as refused:
        read.validate_payload(payload)
    assert str(refused.value) == code
    # A status that exists is a filter, not a refusal -- and it is checked in scope too.
    assert read.validate_payload({"status": "completed"})["status"] == "completed"
    assert read.validate_payload({})["limit"] == 20


# --------------------------------------------------------------------------- scope and identity


#: A payload each tool accepts, so an identity refusal is the only thing firing.
_VALID_PAYLOAD = {
    "coaching.session_start": {"skill_level": "foundation"},
    "coaching.progress_record": {"session_id": "cs-1", "entry_kind": "note", "note": "x"},
    "coaching.session_read": {"session_id": "cs-1"},
}


def test_an_actor_without_project_read_is_refused() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id="cs-any"
    ) == 0
    for name in COACHING_TOOL_NAMES:
        _refuse(by_name[name], _VALID_PAYLOAD[name], "COACHING_NOT_AUTHORIZED",
                _context(roles=frozenset({"stranger"})))
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id="cs-any"
    ) == 0


def test_a_blank_identity_refuses_before_the_journal_is_read() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    for changes in ({"subject_id": "   "}, {"tenant_id": ""}):
        for name in COACHING_TOOL_NAMES:
            _refuse(by_name[name], _VALID_PAYLOAD[name], "COACHING_SESSION_SCOPE_REQUIRED",
                    _context(**changes), key="idem-440-" + name)
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id="cs-1"
    ) == 0


def test_a_proposal_from_another_scope_cannot_drive_an_execution() -> None:
    """The proposal executed must be the one the authenticated scope produced.

    A journal row names its tenant and actor, so an execution handed another subject's proposal
    would append a version its own author can never read back.
    """

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    start = by_name["coaching.session_start"]
    context = _context()
    payload = dict(start.validate_payload({"skill_level": "foundation"}))
    foreign = AIActionProposal(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-2",
        tool_name=start.tool_name,
        action=start.action,
        requires_human_approval=start.requires_human_approval,
        requested_by="u-someone-else",
        project_revision_id=context.project_revision_id,
        resource_domain=start.resource_domain,
    )
    foreign.validate()
    with pytest.raises(AIActionRuntimeError) as refused:
        start.execute(payload, foreign, "idem-9", context)
    assert str(refused.value) == "COACHING_TOOL_SCOPE_MISMATCH"
    # Nothing was written for the foreign proposal, and the legitimate author can still start.
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id="cs-never"
    ) == 0
    own = dict(start.validate_payload({"skill_level": "foundation", "session_id": "cs-own"}))
    assert start.execute(own, _proposal(start, context), "idem-450", context)["started"] is True


def test_one_engineer_cannot_see_or_progress_anothers_session() -> None:
    _, by_name, dependencies, session_id, _ = _started_session()
    other = _context(subject_id="u-other")
    _refuse(by_name["coaching.session_read"], {"session_id": session_id},
            "COACHING_SESSION_NOT_FOUND", other)
    _refuse(by_name["coaching.progress_record"],
            {"session_id": session_id, "entry_kind": "note", "note": "Curious"},
            "COACHING_SESSION_NOT_FOUND", other, key="idem-30")
    # A second engineer opening the *same* session id gets a start refusal, not a takeover.
    _refuse(by_name["coaching.session_start"],
            {"skill_level": "foundation", "session_id": session_id},
            "COACHING_SESSION_ID_TAKEN", other, key="idem-31")
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 1


def test_a_second_tenant_cannot_reuse_a_session_id() -> None:
    _, by_name, _, session_id, _ = _started_session()
    elsewhere = _context(tenant_id="T-2")
    _refuse(by_name["coaching.session_read"], {"session_id": session_id},
            "COACHING_SESSION_NOT_FOUND", elsewhere)
    started = _answer(
        by_name["coaching.session_start"],
        {"skill_level": "practitioner", "session_id": session_id},
        elsewhere,
        key="idem-40",
    )
    assert started["started"] is True
    assert started["session"]["tenant_id"] == "T-2"
    listing = _answer(by_name["coaching.session_read"], {}, elsewhere, key="idem-41")
    assert [row["session_id"] for row in listing["sessions"]] == [session_id]


def test_the_membership_the_resolver_returns_decides_the_surface() -> None:
    """The deployment's own account rule, not a coaching-specific one.

    A Pro User with no membership row in the session project holds nothing in it -- and coaching
    has to see that, because it asks for the same ``project.read`` grant the Gateway just checked.
    A read membership, on the other hand, is enough: the journal is the coach's own register.
    """

    class _Grant:
        def __init__(self, level) -> None:
            self.level = level
            self.is_owner = False
            self.can_manage_members = False
            self.can_manage_settings = False
            self.wbs_scope_limited = False
            self.wbs_roots = ()
            self.legacy_unclassified = False

    class _Resolver:
        def __init__(self, grant) -> None:
            self.grant = grant
            self.asks = []

        def grant_for(self, tenant_id, project_id, user_id):
            self.asks.append((tenant_id, project_id, user_id))
            return self.grant

    pro = _context(account_type="pro_user")
    conn = sqlite3.connect(":memory:")
    resolver = _Resolver(None)
    by_name, _ = _tools(conn, project_access=resolver)
    for name in COACHING_TOOL_NAMES:
        _refuse(by_name[name], _VALID_PAYLOAD[name], "COACHING_NOT_AUTHORIZED", pro,
                key="idem-445-" + name)
    assert resolver.asks[0] == (TENANT_ID, ASKED_FROM, "u-owner")
    assert resolver.asks, "the resolver was never consulted"

    granted = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(granted, project_access=_Resolver(_Grant("read")))
    started = _answer(by_name["coaching.session_start"], {"skill_level": "foundation"}, pro)
    assert started["started"] is True
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=started["session_id"]
    ) == 1


# --------------------------------------------------------------------------- session_start


def test_start_freezes_the_plan_the_pre_flight_approved() -> None:
    conn, by_name, dependencies, session_id, answer = _started_session()
    assert answer["kind"] == "coaching_session_start"
    assert answer["contract_version"] == COACHING_CONTRACT_VERSION
    assert answer["session_contract"] == SESSION_CONTRACT
    assert answer["started"] is True
    assert answer["replayed"] is False
    assert answer["writes"] == (
        "one append-only coaching-journal version; no engineering row and no reference "
        "bundle row changed"
    )

    session = answer["session"]
    assert session["session_version"] == 1
    assert session["status"] == "active"
    assert session["readiness"] == "READY"
    assert session["project_code"] == DEFAULT_REFERENCE_PROJECT
    assert session["skill_level"] == "foundation"
    assert session["plan"] == list(FOUNDATION_LESSONS)
    assert session["entry"]["asked_from_project"] == ASKED_FROM
    assert session["entry"]["kind"] == "started"
    assert session["recorded_at"] == NOW.isoformat()

    assert [row["lesson_id"] for row in answer["plan"]] == list(FOUNDATION_LESSONS)
    assert all(row["readiness"] == "READY" for row in answer["plan"])
    assert answer["first_lesson"]["lesson_id"] == FOUNDATION_LESSONS[0]
    assert answer["first_lesson"]["steps"] and answer["first_lesson"]["success_criteria"]
    assert answer["progress"] == {
        "plan_size": len(FOUNDATION_LESSONS),
        "completed_count": 0,
        "remaining_count": len(FOUNDATION_LESSONS),
        "remaining_lessons": list(FOUNDATION_LESSONS),
        "next_lesson": FOUNDATION_LESSONS[0],
        "percent_complete": 0.0,
    }
    assert answer["readiness"]["status"] == "READY"
    assert answer["readiness_report"]["supported_operations"] == list(
        answer["supported_operations"]
    )
    assert answer["vocabularies"]["reference_projects"] == ["CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003"]
    assert answer["vocabularies"]["session_statuses"] == list(SESSION_STATUSES)
    assert answer["provenance"]["playbook_version"] == PLAYBOOK_VERSION
    assert len(answer["provenance"]["reference_digest"]) >= 16
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 1
    assert json.dumps(answer, default=str)


def test_start_proves_the_reference_bundle_came_back_unchanged() -> None:
    """The immutability claim is measured, not asserted: same digest, same parsed content."""

    conn = sqlite3.connect(":memory:")
    watched = copy.deepcopy(BUNDLE)
    by_name, _ = _tools(conn, bundle=watched)
    answer = _answer(by_name["coaching.session_start"], {"skill_level": "advanced"})
    immutability = answer["reference_immutability"]
    assert immutability["unchanged"] is True
    assert immutability["bundle_digest_before"] == immutability["bundle_digest_after"]
    assert watched == BUNDLE
    assert load_bundle() == BUNDLE


def test_a_higher_tier_carries_more_lessons_and_says_which_were_only_warned() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    advanced = _answer(
        by_name["coaching.session_start"], {"skill_level": "advanced"}, key="idem-50"
    )
    assert advanced["session"]["readiness"] == "READY_WITH_WARNINGS"
    assert len(advanced["plan"]) == len(DEFAULT_PLAYBOOK.lessons)
    warned = {row["lesson_id"] for row in advanced["plan"] if row["readiness"] != "READY"}
    assert {"prac.critical-path", "adv.leveling-and-reports"} <= warned
    assert advanced["readiness"]["skipped_checks"] == [
        "performance.run_duration",
        "resources.overallocation",
        "resources.leveling_log",
    ]
    # Skipped is reported as skipped: an unmeasured check must not read as a passing one.
    assert advanced["readiness"]["blocking_checks"] == []
    assert all(
        row["skipped"] == [] or row["readiness"] != "READY" for row in advanced["plan"]
    )


def test_persisted_measurements_change_the_plan_that_gets_frozen() -> None:
    """The ``persisted`` argument is wired, not decorative.

    Over-allocation is a computed figure the reference bundle cannot supply. Offering a capacity
    answer with a real conflict moves the leveling lesson out of the warning column, which is the
    only way the parameter can be shown to reach the pre-flight.
    """

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    plain = _answer(by_name["coaching.session_start"], {"skill_level": "advanced"}, key="idem-60")
    measured = _answer(
        by_name["coaching.session_start"],
        {
            "skill_level": "advanced",
            "persisted": {
                "capacity_load": {"resources": [{"resource_id": "R-1", "overallocated": True}]},
                "leveling_log": [{"pass": 1}],
            },
        },
        key="idem-61",
    )

    def readiness(answer, lesson_id):
        return next(row for row in answer["plan"] if row["lesson_id"] == lesson_id)

    before = readiness(plain, "adv.leveling-and-reports")
    after = readiness(measured, "adv.leveling-and-reports")
    assert before["readiness"] == "READY_WITH_WARNINGS"
    assert after["readiness"] == "READY"
    # The plain answer cannot measure over-allocation at all, so it reports the lesson as
    # unverified rather than as verified-and-warned.
    assert before["skipped"] == ["resources.overallocation", "resources.leveling_log"]
    assert before["warnings"] == []
    assert after["skipped"] == []
    assert measured["readiness"]["skipped_checks"] == ["performance.run_duration"]
    assert plain["session"]["readiness_digest"] != measured["session"]["readiness_digest"]


def test_lesson_ids_narrow_the_frozen_plan() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    answer = _answer(
        by_name["coaching.session_start"],
        {"skill_level": "advanced", "lesson_ids": ["found.wbs-tree", "prac.critical-path"]},
        key="idem-70",
    )
    assert answer["session"]["plan"] == ["found.wbs-tree", "prac.critical-path"]
    assert answer["first_lesson"]["lesson_id"] == "found.wbs-tree"
    assert answer["progress"]["plan_size"] == 2


def test_an_unknown_reference_project_is_refused_at_both_gates() -> None:
    conn, by_name, dependencies, _, _ = _started_session()
    for gate in (by_name["coaching.session_start"].validate_scope,):
        with pytest.raises(AIActionRuntimeError) as refused:
            gate({"reference_project": "CUBI-REF-999", "skill_level": "foundation"}, _context())
        assert str(refused.value) == "COACHING_REFERENCE_PROJECT_UNKNOWN"
    _refuse(by_name["coaching.session_start"], {"reference_project": "CUBI-REF-999"},
            "COACHING_REFERENCE_PROJECT_UNKNOWN", key="idem-80")
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id="cs-999"
    ) == 0


def test_an_empty_bundle_refuses_instead_of_offering_no_lessons() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn, bundle={"projects": {}})
    _refuse(by_name["coaching.session_start"], {"skill_level": "foundation"},
            "COACHING_REFERENCE_BUNDLE_EMPTY")
    _refuse(by_name["coaching.session_read"], {}, "COACHING_REFERENCE_BUNDLE_EMPTY",
            key="idem-90")


def test_a_blocked_preflight_refuses_and_writes_no_journal_version() -> None:
    """The roadmap's own sentence, tested: suitable for beginners, not for the advanced tier.

    A blocked answer is diagnostics plus a refusal -- never a session whose plan promises lessons
    the reference data cannot support.
    """

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn, bundle=_nobaseline_bundle())
    refused = _answer(
        by_name["coaching.session_start"], {"skill_level": "advanced"}, key="idem-100"
    )
    assert refused["started"] is False
    assert refused["kind"] == "coaching_session_start_refused"
    assert refused["refusal"] == "COACHING_PREFLIGHT_BLOCKED"
    assert refused["session"] is None
    assert refused["readiness"]["status"] == "BLOCKED"
    assert refused["readiness"]["blocking_checks"] == ["baseline.present"]
    assert refused["writes"] == "none: a blocked pre-flight appends no journal version"
    assert refused["blocked_lessons"]
    for row in refused["blocked_lessons"]:
        assert "baseline.present" in row["blockers"]
        assert row["unavailable_operations"]
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=refused["session_id"]
    ) == 0
    assert list(
        dependencies.session_store.list_sessions(tenant_id=TENANT_ID, actor_user_id="u-owner")
    ) == []

    # The same deficient project still answers READY for the foundation tier.
    usable = _answer(
        by_name["coaching.session_start"],
        {"skill_level": "foundation", "session_id": "cs-foundation-ok"},
        key="idem-101",
    )
    assert usable["started"] is True
    assert usable["readiness"]["status"] == "READY"


def test_a_retry_of_the_same_key_replays_instead_of_opening_a_second_session() -> None:
    conn, by_name, dependencies, session_id, first = _started_session()
    again = _answer(
        by_name["coaching.session_start"],
        {"skill_level": "foundation", "session_id": session_id},
        key="idem-1",
    )
    assert again["replayed"] is True
    assert again["session"]["session_version"] == 1
    assert again["session"] == first["session"]
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 1


def test_a_second_start_under_another_key_is_a_collision_not_a_new_session() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    _refuse(
        by_name["coaching.session_start"],
        {"skill_level": "foundation", "session_id": session_id},
        "COACHING_SESSION_ALREADY_STARTED",
        key="idem-110",
    )
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 1


def test_a_retry_of_a_key_with_a_different_request_is_a_conflict() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    _refuse(
        by_name["coaching.session_start"],
        {"skill_level": "advanced", "session_id": session_id},
        "AI_COACHING_SESSION_REQUEST_CONFLICT",
        key="idem-1",
    )
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 1


def test_a_caller_supplied_session_id_must_stay_in_the_stores_alphabet() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for bad in ("cs|T-2|u-2", "cs\tab", "с-session"):
        with pytest.raises(AIActionRuntimeError) as refused:
            by_name["coaching.session_start"].validate_payload({"session_id": bad})
        assert str(refused.value) == "COACHING_SESSION_ID_INVALID", bad


# --------------------------------------------------------------------------- progress_record


def test_a_completed_lesson_appends_the_next_version_and_carries_the_readiness() -> None:
    conn, by_name, dependencies, session_id, started = _started_session()
    answer = _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed",
         "lesson_id": FOUNDATION_LESSONS[0]},
        key="idem-200",
    )
    assert answer["kind"] == "coaching_progress"
    assert answer["replayed"] is False
    assert answer["writes"] == "one append-only coaching-journal version"
    assert answer["version_before"] == 1
    assert answer["version_after"] == 2
    assert answer["journal_versions"] == 2
    assert answer["completed_lessons"] == [FOUNDATION_LESSONS[0]]
    assert answer["next_lesson"]["lesson_id"] == FOUNDATION_LESSONS[1]
    assert answer["session_complete"] is False
    assert answer["progress"]["percent_complete"] == round(
        100.0 / len(FOUNDATION_LESSONS), 1
    )
    assert answer["entry"] == {
        "kind": "lesson_completed",
        "actor_id": "u-owner",
        "asked_from_project": ASKED_FROM,
        "lesson_id": FOUNDATION_LESSONS[0],
        "lesson_title": started["first_lesson"]["title"],
    }
    carried = answer["readiness_carried_forward"]
    assert carried["readiness"] == "READY"
    assert carried["readiness_digest"] == started["session"]["readiness_digest"]

    stored = dependencies.session_store.get_current(
        tenant_id=TENANT_ID, session_id=session_id, actor_user_id="u-owner"
    )
    assert stored.session_version == 2
    assert list(stored.plan) == started["session"]["plan"]


def test_a_lesson_outside_the_frozen_plan_is_refused() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed",
         "lesson_id": "adv.leveling-and-reports"},
        "COACHING_LESSON_NOT_IN_PLAN",
        key="idem-210",
    )
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed"},
        "COACHING_LESSON_ID_REQUIRED",
        key="idem-211",
    )
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 1


def test_an_already_completed_lesson_is_refused_under_a_new_key() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed",
         "lesson_id": FOUNDATION_LESSONS[0]},
        key="idem-220",
    )
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed",
         "lesson_id": FOUNDATION_LESSONS[0]},
        "COACHING_LESSON_ALREADY_COMPLETED",
        key="idem-221",
    )
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 2


def test_a_retried_progress_request_replays_its_journal_version() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    payload = {"session_id": session_id, "entry_kind": "lesson_completed",
               "lesson_id": FOUNDATION_LESSONS[0]}
    first = _answer(by_name["coaching.progress_record"], payload, key="idem-230")
    # A completion recorded once cannot be recorded twice -- but the same request retrying is a
    # retry, not a second attempt, so it must replay rather than raise.
    replay = _answer(by_name["coaching.progress_record"], payload, key="idem-230")
    assert replay["replayed"] is True
    assert replay["version_after"] == first["version_after"] == 2
    assert replay["progress"] == first["progress"]
    assert replay["writes"] == "none: this request already produced that journal version"
    assert replay["session"] == first["session"]
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 2

    # The replay is keyed on the request, so a different ask under the same key is refused.
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "note", "note": "Different ask"},
        "COACHING_SESSION_REQUEST_CONFLICT",
        key="idem-230",
    )
    # And a key that already belongs to the start cannot be reused for progress.
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "note", "note": "Reusing the start key"},
        "COACHING_SESSION_REQUEST_CONFLICT",
        key="idem-1",
    )
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 2


def test_a_replayed_middle_version_does_not_double_a_lesson_from_a_later_state() -> None:
    """Replay rebuilds from the version that preceded it, not from the current head.

    Deriving the replay off the newest row would report the lesson as already completed and turn
    a network retry into a refusal.
    """

    conn, by_name, dependencies, session_id, _ = _started_session()
    first_lesson = {"session_id": session_id, "entry_kind": "lesson_completed",
                    "lesson_id": FOUNDATION_LESSONS[0]}
    second_lesson = {"session_id": session_id, "entry_kind": "lesson_completed",
                     "lesson_id": FOUNDATION_LESSONS[1]}
    _answer(by_name["coaching.progress_record"], first_lesson, key="idem-240")
    newer = _answer(by_name["coaching.progress_record"], second_lesson, key="idem-241")
    replay = _answer(by_name["coaching.progress_record"], first_lesson, key="idem-240")
    assert replay["session"]["session_version"] == 2
    # The replayed row is the version it produced, so it names one completed lesson -- the state
    # at that point in the journal, not the head the caller happened to read afterwards.
    assert replay["completed_lessons"] == [FOUNDATION_LESSONS[0]]
    assert replay["progress"]["completed_count"] == 1
    assert newer["progress"]["completed_count"] == 2
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 3


def test_a_writer_that_read_a_stale_version_is_refused() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "note", "note": "Second version"},
        key="idem-250",
    )
    # The caller believes the session is at version 0/1; the journal is at 2, so it must say so
    # instead of silently appending version 3 under a stale claim.
    for stale in (0, 1):
        _refuse(
            by_name["coaching.progress_record"],
            {"session_id": session_id, "entry_kind": "note", "note": f"Claimed {stale}",
             "expected_version": stale},
            "AI_COACHING_SESSION_EXPECTED_VERSION_MISMATCH",
            key=f"idem-251-{stale}",
        )
    fresh = _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "note", "note": "Armed with version 2",
         "expected_version": 2},
        key="idem-252",
    )
    assert fresh["version_after"] == 3
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 3


def test_progress_on_an_unknown_session_is_refused() -> None:
    conn, by_name, _, _, _ = _started_session()
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": "cs-never-started", "entry_kind": "note", "note": "Hello"},
        "COACHING_SESSION_NOT_FOUND",
        key="idem-260",
    )


def test_a_status_change_records_the_pair_it_moved_between() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    stopped = _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "status_changed", "status": "stopped"},
        key="idem-270",
    )
    assert stopped["entry"]["from_status"] == "active"
    assert stopped["entry"]["to_status"] == "stopped"
    assert stopped["session"]["status"] == "stopped"
    assert stopped["session_complete"] is False
    assert stopped["progress"]["completed_count"] == 0

    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "status_changed", "status": "stopped"},
        "COACHING_SESSION_STATUS_UNCHANGED",
        key="idem-271",
    )
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "status_changed"},
        "COACHING_SESSION_STATUS_REQUIRED",
        key="idem-272",
    )
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 2


def test_finishing_the_plan_completes_the_session() -> None:
    conn, by_name, dependencies, session_id, started = _started_session()
    for index, lesson_id in enumerate(FOUNDATION_LESSONS):
        answer = _answer(
            by_name["coaching.progress_record"],
            {"session_id": session_id, "entry_kind": "lesson_completed", "lesson_id": lesson_id},
            key=f"idem-280-{index}",
        )
    assert answer["progress"]["remaining_lessons"] == []
    assert answer["progress"]["percent_complete"] == 100.0
    assert answer["next_lesson"] is None
    # Completing every lesson is what makes the session complete, without a status write.
    assert answer["session_complete"] is True
    assert answer["session"]["status"] == "active"
    closed = _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "status_changed", "status": "completed"},
        key="idem-281",
    )
    assert closed["session"]["status"] == "completed"
    assert closed["session"]["readiness_digest"] == started["session"]["readiness_digest"]
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 7


def test_a_note_needs_text_and_rides_along_with_another_entry() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "note"},
        "COACHING_NOTE_REQUIRED",
        key="idem-290",
    )
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "note", "note": "   "},
        "COACHING_NOTE_REQUIRED",
        key="idem-291",
    )
    standalone = _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "note", "note": "Paused for a site visit"},
        key="idem-292",
    )
    assert standalone["entry"]["note"] == "Paused for a site visit"
    together = _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed",
         "lesson_id": FOUNDATION_LESSONS[0], "note": "WBS root agreed"},
        key="idem-293",
    )
    assert together["entry"]["note"] == "WBS root agreed"
    assert together["entry"]["lesson_id"] == FOUNDATION_LESSONS[0]
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == 3


def test_progress_reports_the_version_the_store_holds_not_the_one_it_hoped_for() -> None:
    """A refusal has to leave the journal exactly as it was found."""

    conn, by_name, dependencies, session_id, _ = _started_session()
    before = dependencies.session_store.get_current(
        tenant_id=TENANT_ID, session_id=session_id, actor_user_id="u-owner"
    )
    _refuse(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed", "lesson_id": "nope.nope"},
        "COACHING_LESSON_NOT_IN_PLAN",
        key="idem-300",
    )
    after = dependencies.session_store.get_current(
        tenant_id=TENANT_ID, session_id=session_id, actor_user_id="u-owner"
    )
    assert after.as_dict() == before.as_dict()


# --------------------------------------------------------------------------- session_read


def test_session_read_returns_the_stored_version_and_its_trail() -> None:
    conn, by_name, dependencies, session_id, started = _started_session()
    _answer(
        by_name["coaching.progress_record"],
        {"session_id": session_id, "entry_kind": "lesson_completed",
         "lesson_id": FOUNDATION_LESSONS[0]},
        key="idem-310",
    )
    answer = _answer(
        by_name["coaching.session_read"],
        {"session_id": session_id, "include_history": True, "include_lessons": True},
        key="idem-311",
    )
    assert answer["kind"] == "coaching_sessions"
    assert answer["writes"] == "none"
    assert answer["scope"] == {"tenant_id": TENANT_ID, "actor_user_id": "u-owner"}
    assert answer["session_count"] == 1
    summary = answer["sessions"][0]
    assert summary["session_id"] == session_id
    assert summary["session_version"] == 2
    assert summary["completed_lessons"] == [FOUNDATION_LESSONS[0]]
    assert summary["latest_entry_kind"] == "lesson_completed"
    assert summary["readiness"] == "READY"
    assert summary["readiness_digest"] == started["session"]["readiness_digest"]
    assert summary["progress"]["remaining_count"] == len(FOUNDATION_LESSONS) - 1
    assert [row["lesson_id"] for row in summary["plan"]] == list(FOUNDATION_LESSONS)
    assert summary["plan"][0]["title"] == started["first_lesson"]["title"]

    assert answer["history_versions"] == 2
    assert [row["entry_kind"] for row in answer["history"]] == ["started", "lesson_completed"]
    assert [row["session_version"] for row in answer["history"]] == [1, 2]
    assert answer["history"][0]["idempotency_key"] == "idem-1"
    assert answer["history_truncated"] is False
    assert answer["curriculum"] == {
        "playbook_version": PLAYBOOK_VERSION,
        "lesson_count": len(DEFAULT_PLAYBOOK.lessons),
        "skill_levels": list(DEFAULT_PLAYBOOK.skill_levels),
    }
    assert json.dumps(answer, default=str)


def test_lesson_content_arrives_only_when_the_caller_asks_for_it() -> None:
    conn, by_name, _, session_id, _ = _started_session()
    lean = _answer(by_name["coaching.session_read"], {"session_id": session_id}, key="idem-320")
    assert "plan" not in lean["sessions"][0]
    assert lean["history"] == [] and lean["history_versions"] == 0
    full = _answer(
        by_name["coaching.session_read"],
        {"session_id": session_id, "include_lessons": True},
        key="idem-321",
    )
    assert all(row["steps"] and row["objective"] for row in full["sessions"][0]["plan"])


def test_history_beyond_the_listed_window_is_counted_and_says_so() -> None:
    conn, by_name, dependencies, session_id, _ = _started_session()
    for index in range(MAX_LISTED_HISTORY + 2):
        _answer(
            by_name["coaching.progress_record"],
            {"session_id": session_id, "entry_kind": "note", "note": f"Beat {index}"},
            key=f"idem-330-{index}",
        )
    answer = _answer(
        by_name["coaching.session_read"],
        {"session_id": session_id, "include_history": True},
        key="idem-331",
    )
    assert answer["history_versions"] == MAX_LISTED_HISTORY + 3
    assert len(answer["history"]) == MAX_LISTED_HISTORY
    assert answer["history_truncated"] is True
    assert dependencies.session_store.current_version(
        tenant_id=TENANT_ID, session_id=session_id
    ) == MAX_LISTED_HISTORY + 3


def test_a_list_of_sessions_is_the_actors_own_and_newest_first() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    start = by_name["coaching.session_start"]
    ids = []
    for index in range(3):
        answer = _answer(
            start,
            {"skill_level": "foundation", "session_id": f"cs-list-{index}",
             "note": f"Session {index}"},
            _context(),
            key=f"idem-340-{index}",
        )
        ids.append(answer["session_id"])
    _answer(
        by_name["coaching.progress_record"],
        {"session_id": ids[1], "entry_kind": "status_changed", "status": "completed"},
        key="idem-341",
    )

    listing = _answer(by_name["coaching.session_read"], {"limit": 10}, key="idem-342")
    assert listing["session_count"] == 3
    assert [row["session_id"] for row in listing["sessions"]] == list(reversed(ids))
    assert listing["sessions"][1]["status"] == "completed"
    assert listing["sessions"][0]["progress"]["plan_size"] == len(FOUNDATION_LESSONS)

    completed = _answer(
        by_name["coaching.session_read"], {"status": "completed"}, key="idem-343"
    )
    assert [row["session_id"] for row in completed["sessions"]] == [ids[1]]
    on_other = _answer(
        by_name["coaching.session_read"],
        {"reference_project": "CUBI-REF-002"},
        key="idem-344",
    )
    assert on_other["sessions"] == [] and on_other["session_count"] == 0
    narrow = _answer(by_name["coaching.session_read"], {"limit": 2}, key="idem-345")
    assert [row["session_id"] for row in narrow["sessions"]] == list(reversed(ids))[:2]


def test_an_unknown_session_id_is_a_refusal_not_an_empty_list() -> None:
    conn, by_name, _, _, _ = _started_session()
    _refuse(by_name["coaching.session_read"], {"session_id": "cs-nope"},
            "COACHING_SESSION_NOT_FOUND", key="idem-350")


def test_a_session_id_belongs_to_the_engineer_who_opened_it() -> None:
    """The journal keys a version on (tenant, session, version) with no actor in it.

    A second engineer cannot be allowed to reach the store with a taken id: the insert would be a
    silent no-op against the primary key and the answer would be a read-back failure. The refusal is
    named, and it happens before anything is written.
    """

    conn = sqlite3.connect(":memory:")
    _, by_name, dependencies, session_id, _ = _started_session()
    other = _context(subject_id="u-other")
    _refuse(
        by_name["coaching.session_start"],
        {"skill_level": "practitioner", "session_id": session_id},
        "COACHING_SESSION_ID_TAKEN",
        other,
        key="idem-460",
    )
    rows = list(
        dependencies.session_store.history(
            tenant_id=TENANT_ID, session_id=session_id
        )
    )
    assert [row.actor_user_id for row in rows] == ["u-owner"]


def test_a_progress_answer_has_the_same_shape_whether_it_ran_or_replayed() -> None:
    """An assistant parses one shape.

    The retry path used to omit the entry, the completed list, the next lesson and the carried
    readiness, so any caller reading a progress answer had to branch on ``replayed`` first.
    """

    conn, by_name, _, session_id, _ = _started_session()
    payload = {"session_id": session_id, "entry_kind": "lesson_completed",
               "lesson_id": FOUNDATION_LESSONS[0]}
    fresh = _answer(by_name["coaching.progress_record"], payload, key="idem-470")
    replay = _answer(by_name["coaching.progress_record"], payload, key="idem-470")
    assert replay["replayed"] is True
    assert set(replay) == set(fresh)
    for key in (
        "entry",
        "session",
        "progress",
        "completed_lessons",
        "next_lesson",
        "session_complete",
        "readiness_carried_forward",
    ):
        assert key in fresh, key
    assert replay["completed_lessons"] == fresh["completed_lessons"]
    assert replay["next_lesson"]["lesson_id"] == fresh["next_lesson"]["lesson_id"]
    assert replay["session"] == fresh["session"]


def test_the_immutability_digest_tracks_the_rows_it_measures() -> None:
    """The reference-immutability proof is content-derived, so it could move.

    A digest that ignored the bundle would report ``unchanged: True`` for any measurement and make
    the claim decorative. The same bundle read twice has to give the same digest; a bundle that
    differs by one reference row has to give a different one.
    """

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    start = by_name["coaching.session_start"]
    first = _answer(
        start, {"skill_level": "foundation", "session_id": "cs-digest-a"}, key="idem-480"
    )["reference_immutability"]
    second = _answer(
        start, {"skill_level": "foundation", "session_id": "cs-digest-b"}, key="idem-481"
    )["reference_immutability"]
    assert first["bundle_digest_before"] == second["bundle_digest_before"]

    moved = copy.deepcopy(BUNDLE)
    project = moved["projects"][DEFAULT_REFERENCE_PROJECT]
    activities = project.get("activities")
    assert isinstance(activities, list) and activities, sorted(project)
    activities[0]["name"] = str(activities[0].get("name", "")) + " renamed by the control"
    tampered_by_name, _ = _tools(sqlite3.connect(":memory:"), bundle=moved)
    moved_answer = _answer(
        tampered_by_name["coaching.session_start"],
        {"skill_level": "foundation", "session_id": "cs-digest-c"},
        key="idem-482",
    )["reference_immutability"]

    assert moved_answer["bundle_digest_before"] != first["bundle_digest_before"], (
        "the digest ignored the reference row that changed"
    )
    # Both measurements still come back untouched, each cited by its own digest.
    assert first["unchanged"] is moved_answer["unchanged"] is True
    assert first["bundle_digest_before"] == first["bundle_digest_after"]
    assert moved_answer["bundle_digest_before"] == moved_answer["bundle_digest_after"]


# --------------------------------------------------------------------------- composition


def _assistant(tmp_path, tool_names):
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
    revision = str(
        runtime.store.get_for_tenant(PREVIEW_TENANT_ID, PREVIEW_PROJECT_ID).revision
    )
    # Same rule as the compliance fixture: the grant operation is the verb the tool declares, so
    # journal-appending coaching tools are authorised as the writes they are.
    actions = {tool.tool_name: tool.action for tool in runtime.ai_action_tools}
    grants = tuple(
        AIActionPermissionGrant(
            subject_id="admin-1",
            tenant_id=PREVIEW_TENANT_ID,
            project_id=PREVIEW_PROJECT_ID,
            project_revision_id=revision,
            resource_domain=name.split(".")[0],
            operation=actions[name],
            tool_name=name,
        )
        for name in tool_names
    )
    action_store = SQLiteAIActionRuntimeStore(runtime.connection)
    action_runtime = AIActionRuntime(
        store=action_store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        audit_sink=action_store,
        tools=list(runtime.ai_action_tools),
        transaction_manager=SQLiteTransactionManager(runtime.connection),
    )
    context = AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=PREVIEW_PROJECT_ID,
        subject_id="admin-1",
        project_revision_id=revision,
        roles=frozenset({"project_admin"}),
        session_id=admin.session_id,
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

    return (
        runtime,
        AIAssistantTurnOrchestrator(action_runtime=action_runtime),
        context,
        action_runtime,
    )


def _ask(action_runtime, orchestrator, context, tool_name: str, payload: dict | None = None):
    """Drive one turn to its answer, approving it when the tool's contract asks a human.

    A tool that records something - a coaching journal version, a checker run - comes back as
    ``action_proposal`` rather than ``answer``, so the fixture has to decide and execute it. Reading
    the kind instead of assuming it keeps the helper correct on both sides of a reclassification.
    """
    message = f"/{tool_name} " + json.dumps(payload or {})
    turn = orchestrator.turn(context, user_message=message, language="en")
    if turn.kind == "answer":
        assert turn.proposal is not None, turn
        return dict(turn.proposal.result or {})
    assert turn.kind == "action_proposal", turn
    proposal_id = turn.proposal.proposal.proposal_id
    assert action_runtime.decide(context, proposal_id, approved=True).status == "approved"
    executed = action_runtime.execute(context, proposal_id)
    assert executed.status == "executed", executed
    return dict(executed.result or {})


def _close(runtime) -> None:
    os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    runtime.close()


def test_the_preview_runtime_composes_the_coaching_surface(tmp_path) -> None:
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert set(COACHING_TOOL_NAMES) <= names, sorted(names)
    finally:
        _close(runtime)


def test_the_connector_qoder_launches_discovers_all_three(tmp_path, monkeypatch) -> None:
    """The stdio entry point, not a test-built server.

    A coaching capability the plugin cannot list is one the engineer never sees, so discovery is
    proved on the composition ``python -m construction_pm.mcp_server_cli`` actually runs.
    """

    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(connector, config=None, **kwargs) -> None:
        # ``main`` hands the loop a factory now, so the bundle is resolved here the way
        # ``MCPServer._resolve_connector`` resolves it: no registry exists until it is called.
        bundle = connector() if callable(connector) else {"gateway": connector}
        captured["gateway"] = bundle["gateway"]

    monkeypatch.setenv("CUBI_MCP_DB", str(tmp_path / "cubi-mcp.db"))
    monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    mcp_server_cli.main()
    ids = {contract.capability_id for contract in captured["gateway"].registry.snapshot()}
    assert set(COACHING_TOOL_NAMES) <= ids, sorted(ids)


def test_an_assistant_turn_opens_a_session_and_records_a_lesson(tmp_path) -> None:
    runtime, orchestrator, context, action_runtime = _assistant(tmp_path, COACHING_TOOL_NAMES)
    try:
        started = _ask(action_runtime, orchestrator, context, "coaching.session_start",
                       {"skill_level": "foundation"})
        assert started["started"] is True
        assert started["session"]["plan"] == list(FOUNDATION_LESSONS)
        progressed = _ask(
            action_runtime,
            orchestrator,
            context,
            "coaching.progress_record",
            {"session_id": started["session_id"], "entry_kind": "lesson_completed",
             "lesson_id": FOUNDATION_LESSONS[0]},
        )
        assert progressed["version_after"] == 2
        read = _ask(action_runtime, orchestrator, context, "coaching.session_read",
                    {"session_id": started["session_id"]})
        assert read["sessions"][0]["completed_lessons"] == [FOUNDATION_LESSONS[0]]
        # The assistant's journal lives on the preview connection it was handed, which is the
        # only reason the turn below survives a reopen.
        assert SQLiteCoachingSessionStore(runtime.connection).current_version(
            tenant_id=PREVIEW_TENANT_ID, session_id=started["session_id"]
        ) == 2
    finally:
        _close(runtime)


def test_a_coaching_write_is_gated_by_approval_and_records_one_row(tmp_path) -> None:
    """§2.D: the journal row is what makes these writes, and the approval is what bounds them.

    Three things are proved on the durable store rather than in a docstring: creating the proposal
    changes no row, declining it changes no row, and only an approved execution appends exactly one
    journal version. Under the old ``read`` classification this turn answered in one step and wrote
    the row with no decision recorded by a human at all.
    """

    runtime, orchestrator, context, action_runtime = _assistant(tmp_path, COACHING_TOOL_NAMES)

    def rows() -> int:
        return int(
            runtime.connection.execute(
                "SELECT count(*) FROM ai_coaching_session_records"
            ).fetchone()[0]
        )

    try:
        before = rows()
        turn = orchestrator.turn(
            context,
            user_message="/coaching.session_start "
            + json.dumps({"skill_level": "foundation", "session_id": "cs-gated"}),
            language="en",
        )
        assert turn.kind == "action_proposal", turn
        proposal_id = turn.proposal.proposal.proposal_id
        assert rows() == before, "a proposal alone must not append"

        declined = action_runtime.decide(context, proposal_id, approved=False)
        assert declined.status == "rejected"
        assert rows() == before, "a declined proposal must not append"

        with pytest.raises(AIActionRuntimeError) as refused:
            action_runtime.execute(context, proposal_id)
        assert "AI_ACTION" in str(refused.value) or "NOT_APPROVED" in str(refused.value)
        assert rows() == before, "an unapproved proposal cannot be executed"

        second = orchestrator.turn(
            context,
            user_message="/coaching.session_start "
            + json.dumps({"skill_level": "foundation", "session_id": "cs-gated-2"}),
            language="en",
        )
        approved_id = second.proposal.proposal.proposal_id
        assert action_runtime.decide(context, approved_id, approved=True).status == "approved"
        executed = action_runtime.execute(context, approved_id)
        assert executed.status == "executed", executed
        assert rows() == before + 1, "one approved start appends exactly one journal version"

        # §2.A at the layer that actually guards a replay: a second execution of the same approved
        # proposal is refused by the proposal state machine, so the row does not double.
        with pytest.raises(AIActionRuntimeError) as replayed:
            action_runtime.execute(context, approved_id)
        assert str(replayed.value) == "AI_ACTION_PROPOSAL_NOT_APPROVED"
        assert rows() == before + 1
    finally:
        _close(runtime)


def test_a_session_survives_reopening_the_stored_file(tmp_path) -> None:
    """Progress persisted in one process is the progress the next process reads back."""

    db_path = str(tmp_path / "coach.sqlite3")
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    by_name, dependencies = _tools(conn)
    started = _answer(
        by_name["coaching.session_start"],
        {"skill_level": "practitioner", "session_id": "cs-durable"},
        key="idem-400",
    )
    digest = started["session"]["readiness_digest"]
    _answer(
        by_name["coaching.progress_record"],
        {"session_id": "cs-durable", "entry_kind": "lesson_completed",
         "lesson_id": "found.wbs-tree"},
        key="idem-401",
    )
    conn.commit()
    conn.close()
    del dependencies

    reopened = sqlite3.connect(db_path)
    try:
        later_by_name, later_dependencies = _tools(reopened)
        read = _answer(
            later_by_name["coaching.session_read"],
            {"session_id": "cs-durable", "include_history": True},
            key="idem-402",
        )
        assert read["sessions"][0]["session_version"] == 2
        assert read["sessions"][0]["readiness_digest"] == digest
        assert read["sessions"][0]["completed_lessons"] == ["found.wbs-tree"]
        assert [row["idempotency_key"] for row in read["history"]] == [
            "idem-400",
            "idem-401",
        ]
        # A retry after the restart replays the stored version instead of appending version 3.
        replay = _answer(
            later_by_name["coaching.progress_record"],
            {"session_id": "cs-durable", "entry_kind": "lesson_completed",
             "lesson_id": "found.wbs-tree"},
            key="idem-401",
        )
        assert replay["replayed"] is True
        assert replay["version_after"] == 2
        assert later_dependencies.session_store.current_version(
            tenant_id=TENANT_ID, session_id="cs-durable"
        ) == 2
    finally:
        reopened.close()


def test_the_module_names_are_the_only_coaching_surface_the_registry_builds() -> None:
    """No fourth tool quietly joined the family.

    The Gateway's discovery list is what an assistant may call; a tool added here has to be
    mapped, described and tested at the same time, and this assertion is where that is noticed.
    """

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    assert tuple(sorted(by_name)) == tuple(sorted(COACHING_TOOL_NAMES))
    assert all(name.startswith("coaching.") for name in COACHING_TOOL_NAMES)
