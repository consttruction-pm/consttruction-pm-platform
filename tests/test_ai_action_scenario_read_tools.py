"""Tests for the reflection read tool — Line 2, SC-43.

The unit's claim is narrow and has to be falsifiable on both halves: the assistant
answers a reflection question from the *same* service objects the Projects register
and the merge dialog are wrapped with, and it answers it without writing. So half of
this file drives the composed preview runtime and compares the tool's answer to the
served HTTP answer for the same row, and the other half fingerprints every table of
the preview database around a call.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_scenario_read_tools import (
    SCENARIO_READ_CONTRACT_VERSION,
    SCENARIO_READ_TOOL_NAMES,
    ScenarioReadDependencies,
    build_scenario_read_tool,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DemoUser,
    PREVIEW_TENANT_ID,
)
from construction_pm.qoder_capability_registration import canonical_permission_for
from construction_pm.scenario_api import ScenarioError

TOOL_NAME = "scenario.read_reflection"
SOURCE = "preview-rps-01"

# The preview has no global_admin persona, so the platform owner is composed the way
# the scenario HTTP tests compose theirs: the menu answer and the merge share one
# account rule, and a read tool tested on a planner would hide that.
OWNER = DemoUser(
    "scenario-owner",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


# --------------------------------------------------------------- the recorded fakes


class _Fakes:
    """The three canonical services, each one recording every call it receives.

    The write methods raise rather than return: a read tool that reached
    ``merge`` or ``compare`` would be a different unit, and the difference has to
    be caught here rather than in a review note.
    """

    def __init__(
        self,
        *,
        reflection: dict[str, Any] | None = None,
        reflections: tuple[dict[str, Any], ...] = (),
        menu: dict[str, Any] | None = None,
        merges: tuple[dict[str, Any], ...] = (),
        difference: dict[str, Any] | None = None,
        raises: BaseException | None = None,
        menu_raises: BaseException | None = None,
    ) -> None:
        self.calls: list[str] = []
        self.raises = raises
        self.menu_raises = menu_raises
        self.scenario_service = self._Scenario(self, reflection, reflections)
        self.merge = self._Merge(self, menu, merges)
        self.difference = self._Difference(self, difference)

    class _Scenario:
        def __init__(self, owner: "_Fakes", reflection, reflections) -> None:
            self._owner = owner
            self._reflection = reflection
            self._reflections = reflections

        def get_reflection(self, session_id, project_id, *, now=None):
            self._owner.calls.append(f"get_reflection:{project_id}")
            if self._owner.raises is not None:
                raise self._owner.raises
            return self._reflection

        def list_for_source(self, session_id, project_id, *, now=None):
            self._owner.calls.append(f"list_for_source:{project_id}")
            if self._owner.raises is not None:
                raise self._owner.raises
            return {
                "contract_version": "cubi-scenario-service.v1",
                "kind": "scenario_reflection_list",
                "source": {"project_id": project_id},
                "reflections": list(self._reflections),
            }

    class _Merge:
        def __init__(self, owner: "_Fakes", menu, merges) -> None:
            self._owner = owner
            self._menu = menu
            self._merges = merges

        def menu_state(self, session_id, project_id, *, now=None):
            self._owner.calls.append(f"menu_state:{project_id}")
            if self._owner.menu_raises is not None:
                raise self._owner.menu_raises
            return self._menu or {
                "project_id": project_id,
                "kind": "scenario_menu_state",
            }

        def merge_history(self, session_id, project_id, *, now=None):
            self._owner.calls.append(f"merge_history:{project_id}")
            return {
                "contract_version": "cubi-scenario-merge.v1",
                "kind": "scenario_merge_history",
                "scenario": {"project_id": project_id},
                "merges": list(self._merges),
            }

        def merge(self, *args, **kwargs):  # pragma: no cover - the guard is the point
            raise AssertionError("the reflection read must never call merge()")
    class _Difference:
        def __init__(self, owner: "_Fakes", difference) -> None:
            self._owner = owner
            self._difference = difference

        def latest_difference(self, session_id, project_id, *, now=None):
            self._owner.calls.append(f"latest_difference:{project_id}")
            return self._difference

        def compare(self, *args, **kwargs):  # pragma: no cover - the guard is the point
            raise AssertionError("the reflection read must never recompute a difference")

    @property
    def dependencies(self) -> ScenarioReadDependencies:
        return ScenarioReadDependencies(
            scenario_service=self.scenario_service,
            merge=self.merge,
            difference=self.difference,
        )

    @property
    def tool(self) -> AIActionToolDefinition:
        return build_scenario_read_tool(
            reads=self.dependencies,
            idempotency_store=None,  # type: ignore[arg-type]
            transaction_manager=None,  # type: ignore[arg-type]
        )


def _context(
    *,
    project_id: str = SOURCE,
    revision: str = "7",
    session_id: str | None = "session-1",
    roles: frozenset[str] = frozenset({"global_admin", "project_admin"}),
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=project_id,
        subject_id="scenario-owner",
        project_revision_id=revision,
        roles=roles,
        session_id=session_id,
    )


def _proposal(tool: AIActionToolDefinition, context: AIActionRuntimeContext) -> AIActionProposal:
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


def _answer(fakes: _Fakes, payload: dict[str, Any], context: AIActionRuntimeContext):
    tool = fakes.tool
    validated = tool.validate_payload(payload)
    tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), "key-1", context))


# ---------------------------------------------------------------------- the contract


def test_the_read_tool_is_a_read_on_the_project_read_grant() -> None:
    tool = _Fakes().tool
    tool.validate()
    assert tool.tool_name == TOOL_NAME
    assert TOOL_NAME in SCENARIO_READ_TOOL_NAMES
    assert tool.action == "read"
    assert tool.resource_domain == "scenario"
    assert tool.requires_human_approval is False
    assert canonical_permission_for(TOOL_NAME) == "project.read"
    assert len(tool.description) <= 500
    assert tool.input_schema["additionalProperties"] is False
    assert set(tool.input_schema["properties"]) == {"reflection_project_id"}
    assert tool.input_schema.get("required", []) == []


def test_the_payload_takes_one_optional_id_and_refuses_everything_write_shaped() -> None:
    tool = _Fakes().tool
    assert tool.validate_payload({}) == {}
    assert tool.validate_payload({"reflection_project_id": " P-1 "}) == {
        "reflection_project_id": "P-1"
    }
    with pytest.raises(AIActionRuntimeError) as write_shaped:
        tool.validate_payload({"merge_now": True})
    assert str(write_shaped.value) == (
        "AI_ACTION_SCENARIO_READ_WRITE_FIELD_UNSUPPORTED:merge_now"
    )
    with pytest.raises(AIActionRuntimeError) as unknown:
        tool.validate_payload({"group_by": "activity"})
    assert str(unknown.value) == "AI_ACTION_SCENARIO_READ_PAYLOAD_INVALID:group_by"
    with pytest.raises(AIActionRuntimeError) as blank:
        tool.validate_payload({"reflection_project_id": "   "})
    assert str(blank.value) == "AI_ACTION_SCENARIO_READ_TARGET_INVALID"


def test_a_session_is_required_before_a_proposal_exists() -> None:
    tool = _Fakes().tool
    payload = tool.validate_payload({})
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.validate_scope(payload, _context(session_id=None))
    assert str(refused.value) == "AI_ACTION_SCENARIO_SESSION_REQUIRED"


def test_a_proposal_from_another_scope_never_touches_a_service() -> None:
    fakes = _Fakes()
    tool = fakes.tool
    context = _context()
    foreign = replace(_proposal(tool, context), project_id="somewhere-else")
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.execute({}, foreign, "key-1", context)
    assert str(refused.value) == "AI_ACTION_SCENARIO_READ_SCOPE_MISMATCH"
    assert fakes.calls == []


# --------------------------------------------------------------------------- answers


def test_a_row_with_no_source_link_is_a_refusal_and_the_merge_is_not_asked() -> None:
    fakes = _Fakes(reflection=None)
    answer = _answer(fakes, {"reflection_project_id": "P-PLAIN"}, _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "SCENARIO_NOT_A_REFLECTION"
    assert answer["refusal"]["category"] == "state"
    assert answer["refusal"]["retryable"] is False
    assert answer["reflection"] is None
    assert fakes.calls == ["get_reflection:P-PLAIN"]


def test_a_reflection_of_another_source_is_refused_by_name() -> None:
    fakes = _Fakes(
        reflection={
            "kind": "scenario_reflection",
            "scenario": {"project_id": "P-R1", "source_project_id": "P-OTHER"},
        }
    )
    answer = _answer(fakes, {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "AI_ACTION_SCENARIO_READ_SOURCE_OUTSIDE_SCOPE"
    assert "P-OTHER" in answer["refusal"]["message"]
    # The refusal is a scope answer, not a read: nothing downstream was consulted.
    assert fakes.calls == ["get_reflection:P-R1"]


def test_the_detail_answer_carries_the_menu_the_stored_run_and_the_journal() -> None:
    fakes = _Fakes(
        reflection={
            "kind": "scenario_reflection",
            "scenario": {
                "project_id": "P-R1",
                "source_project_id": SOURCE,
                "status": "open",
                "source_revision": 7,
            },
            "reflection": {"project_id": "P-R1", "status": "what_if"},
        },
        menu={"project_id": "P-R1", "merge_reflection": {"visible": True, "enabled": False}},
        merges=({"merge_id": "m-1", "outcome": "failed"},),
        difference={
            "kind": "scenario_difference_replay",
            "run": {"run_id": "run-9"},
            "result": {"summary": {"changed_activities": 3}},
        },
    )
    answer = _answer(fakes, {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "read"
    assert answer["contract_version"] == SCENARIO_READ_CONTRACT_VERSION
    assert answer["mode"] == "reflection_detail"
    assert answer["count"] == 1
    assert answer["scope"] == {"tenant_id": PREVIEW_TENANT_ID, "project_id": SOURCE}
    assert answer["reflection"]["scenario"]["project_id"] == "P-R1"
    assert answer["menu_state"]["merge_reflection"]["enabled"] is False
    assert answer["merges"] == [{"merge_id": "m-1", "outcome": "failed"}]
    assert answer["difference"]["run"]["run_id"] == "run-9"
    assert answer["refusal"] is None
    assert answer["provenance"]["difference_recomputed"] is False
    assert answer["provenance"]["difference_run_stored"] is True
    assert answer["provenance"]["merge_attempted"] is False
    assert answer["provenance"]["writes_performed"] == 0
    assert answer["provenance"]["session_id"] == "session-1"
    assert fakes.calls == [
        "get_reflection:P-R1",
        "menu_state:P-R1",
        "merge_history:P-R1",
        "latest_difference:P-R1",
    ]


def test_an_absent_difference_run_is_reported_as_absent_not_recomputed() -> None:
    fakes = _Fakes(
        reflection={
            "kind": "scenario_reflection",
            "scenario": {"project_id": "P-R1", "source_project_id": SOURCE},
        },
        difference=None,
    )
    answer = _answer(fakes, {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "read"
    assert answer["difference"] is None
    assert answer["provenance"]["difference_run_stored"] is False
    assert "compare" not in " ".join(fakes.calls)


def test_a_service_refusal_becomes_a_refused_envelope_not_an_unmapped_error() -> None:
    # ``merge`` raises inside the same try: an escaping ValueError would be
    # converted to AI_ACTION_TOOL_PAYLOAD_INVALID by the runtime and blamed on
    # the caller's payload.
    fakes = _Fakes(
        reflection={
            "kind": "scenario_reflection",
            "scenario": {"project_id": "P-R1", "source_project_id": SOURCE},
        },
        menu_raises=ScenarioError(
            "SCENARIO_CHECKED_OUT_ELSEWHERE", "held by another session"
        ),
    )
    answer = _answer(fakes, {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "SCENARIO_CHECKED_OUT_ELSEWHERE"
    assert answer["refusal"]["category"] == "state"
    # The part of the answer that was reached stays readable.
    assert answer["reflection"]["scenario"]["project_id"] == "P-R1"


def test_the_list_answer_carries_the_links_and_bounds_the_page() -> None:
    rows = [{"project_id": f"P-R{i}", "source_project_id": SOURCE} for i in range(30)]
    fakes = _Fakes(reflections=tuple(rows))
    answer = _answer(fakes, {}, _context())
    assert answer["status"] == "read"
    assert answer["mode"] == "source_reflections"
    assert answer["count"] == 30
    assert answer["reflections"] == rows[:25]
    assert answer["truncated"] is True
    assert fakes.calls == ["list_for_source:preview-rps-01"]


# ------------------------------------------------------- the composition the product runs


@pytest.fixture(scope="module")
def runtime(tmp_path_factory: pytest.TempPathFactory):
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    stack = open_preview_runtime(
        tmp_path_factory.mktemp("scenario-read") / "preview.sqlite3", reset=True
    )
    try:
        yield stack
    finally:
        stack.connection.close()
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)


def _request(app, method: str, path: str, *, cookie: str, body: dict | None = None):
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(raw)),
        "CONTENT_TYPE": "application/json",
        "HTTP_COOKIE": f"cp_session={cookie}",
        "wsgi.input": io.BytesIO(raw),
        "wsgi.errors": io.StringIO(),
        "wsgi.url_scheme": "http",
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
    }
    captured: dict[str, object] = {}

    def start_response(status, headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks or b"{}")


def _reflection_of(runtime, session_id: str) -> str:
    """Create a reflection through the served route, so the read answers a real link."""

    status, created = _request(
        runtime.app,
        "POST",
        f"/api/projects/{SOURCE}/scenario/reflections",
        cookie=session_id,
        body={},
    )
    assert status == 201, created
    return str(created["scenario"]["project_id"])


def _fingerprint(connection: sqlite3.Connection) -> dict[str, tuple[int, str]]:
    """Every row of the preview database, hashed. A write anywhere moves this."""

    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        ).fetchall()
    ]
    out: dict[str, tuple[int, str]] = {}
    for name in tables:
        rows = connection.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
        out[name] = (
            len(rows),
            hashlib.sha256(repr(rows).encode("utf-8", "replace")).hexdigest(),
        )
    return out


def _read_tool(runtime) -> AIActionToolDefinition:
    by_name = {tool.tool_name: tool for tool in runtime.ai_action_tools}
    assert TOOL_NAME in by_name, sorted(by_name)
    return by_name[TOOL_NAME]


def test_the_preview_composition_registers_the_reflection_read(runtime) -> None:
    names = set(runtime.ai_tool_names)
    assert TOOL_NAME in names
    assert TOOL_NAME in {tool.tool_name for tool in runtime.ai_action_tools}
    assert canonical_permission_for(TOOL_NAME) == "project.read"


def test_the_read_answers_the_menu_the_served_route_answers_for_the_same_row(runtime) -> None:
    """One authority, not a second derivation.

    The register right-clicks and the assistant reads must agree on a row: the
    tool is built over the ``ScenarioMergeService`` the middleware wraps, so the
    two answers are compared byte for byte rather than paraphrased.
    """

    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    status, served = _request(
        runtime.app, "GET", f"/api/projects/{reflection_id}/scenario/menu-state",
        cookie=session_id,
    )
    assert status == 200, served
    tool = _read_tool(runtime)
    context = AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=SOURCE,
        subject_id="scenario-owner",
        project_revision_id=str(
            runtime.lifecycle_api.get_project(
                session_id, SOURCE, now=datetime.now(timezone.utc)
            ).revision
        ),
        roles=frozenset({"global_admin", "project_admin"}),
        session_id=session_id,
    )
    answer = dict(
        tool.execute(
            tool.validate_payload({"reflection_project_id": reflection_id}),
            _proposal(tool, context),
            "key-menu",
            context,
        )
    )
    assert answer["status"] == "read", answer
    assert answer["menu_state"] == served, (answer["menu_state"], served)


def test_a_reflection_read_writes_nothing_anywhere(runtime) -> None:
    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    tool = _read_tool(runtime)
    context = AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=SOURCE,
        subject_id="scenario-owner",
        project_revision_id=str(
            runtime.lifecycle_api.get_project(
                session_id, SOURCE, now=datetime.now(timezone.utc)
            ).revision
        ),
        roles=frozenset({"global_admin", "project_admin"}),
        session_id=session_id,
    )
    proposal = _proposal(tool, context)

    before = _fingerprint(runtime.connection)
    listed = dict(tool.execute(tool.validate_payload({}), proposal, "key-list", context))
    detail = dict(
        tool.execute(
            tool.validate_payload({"reflection_project_id": reflection_id}),
            proposal,
            "key-detail",
            context,
        )
    )
    after = _fingerprint(runtime.connection)

    moved = {
        name: (before.get(name), after.get(name))
        for name in set(before) | set(after)
        if before.get(name) != after.get(name)
    }
    assert not moved, f"the reflection read wrote to: {sorted(moved)}"
    # The reads themselves answered, so the equality above is not a no-op.
    assert listed["status"] == "read" and listed["count"] >= 1
    assert reflection_id in [row["project_id"] for row in listed["reflections"]]
    assert detail["status"] == "read"
    assert detail["reflection"]["scenario"]["project_id"] == reflection_id
    # No difference run exists for a fresh reflection, and the read did not create one.
    assert detail["difference"] is None
    assert detail["provenance"]["difference_run_stored"] is False
    assert runtime.connection.execute(
        "SELECT COUNT(*) FROM scenario_run WHERE scenario_project_id = ?", (reflection_id,)
    ).fetchone()[0] == 0


def test_a_stored_difference_run_is_replayed_and_a_real_write_still_writes(runtime) -> None:
    """The positive control for the pure-read leg above.

    If the fingerprint could not see a write, its silence would prove nothing: so the
    same reflection is compared through the canonical service -- which records a run --
    and the read is then shown to answer from that stored run instead of recomputing.
    """

    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    tool = _read_tool(runtime)
    context = AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=SOURCE,
        subject_id="scenario-owner",
        project_revision_id=str(
            runtime.lifecycle_api.get_project(
                session_id, SOURCE, now=datetime.now(timezone.utc)
            ).revision
        ),
        roles=frozenset({"global_admin", "project_admin"}),
        session_id=session_id,
    )
    proposal = _proposal(tool, context)
    payload = tool.validate_payload({"reflection_project_id": reflection_id})
    before = _fingerprint(runtime.connection)
    runtime.scenario_differences.compare(session_id, reflection_id, persist=True)
    after_write = _fingerprint(runtime.connection)
    assert after_write != before, "a persisted comparison left no trace to detect"
    # The fingerprint is sensitive where this unit claims it is: exactly one stored
    # difference run appeared, and nothing else in the scenario stores moved.
    assert after_write["scenario_run"][0] == before["scenario_run"][0] + 1, (
        before.get("scenario_run"),
        after_write.get("scenario_run"),
    )
    assert after_write["scenario_merge"] == before["scenario_merge"]

    answered = dict(tool.execute(payload, proposal, "key-replay", context))
    assert answered["status"] == "read", answered
    assert answered["difference"]["run"] is not None
    assert answered["provenance"]["difference_run_stored"] is True
    fingerprint = _fingerprint(runtime.connection)
    assert fingerprint == after_write, (
        "replaying the stored run wrote: "
        f"{sorted(n for n in set(fingerprint) | set(after_write) if fingerprint.get(n) != after_write.get(n))}"
    )


def test_the_assistant_turn_reads_its_reflections_and_only_the_journal_moves(runtime) -> None:
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    revision = str(
        runtime.lifecycle_api.get_project(
            session_id, SOURCE, now=datetime.now(timezone.utc)
        ).revision
    )
    grants = (
        AIActionPermissionGrant(
            subject_id="scenario-owner",
            tenant_id=PREVIEW_TENANT_ID,
            project_id=SOURCE,
            project_revision_id=revision,
            resource_domain="scenario",
            operation="read",
            tool_name=TOOL_NAME,
        ),
    )
    store = SQLiteAIActionRuntimeStore(runtime.connection)
    action_runtime = AIActionRuntime(
        store=store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        audit_sink=store,
        tools=list(runtime.ai_action_tools),
        transaction_manager=SQLiteTransactionManager(runtime.connection),
    )
    context = AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=SOURCE,
        subject_id="scenario-owner",
        project_revision_id=revision,
        roles=frozenset({"global_admin", "project_admin"}),
        session_id=session_id,
    )
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=action_runtime)

    def journal():
        return {
            json.loads(raw).get("tool_name"): status
            for raw, status in runtime.connection.execute(
                "SELECT proposal_json, status FROM ai_action_proposals"
            ).fetchall()
            if json.loads(raw).get("requested_by") == "scenario-owner"
        }

    before_journal = journal()
    assert TOOL_NAME not in before_journal, before_journal

    def scenario_runs() -> int:
        """Difference runs the reflection itself already owed (G57535-02 p.23)."""

        return int(
            runtime.connection.execute("SELECT COUNT(*) FROM scenario_run").fetchone()[0]
        )

    runs_before = scenario_runs()
    before_data = {
        name: value
        for name, value in _fingerprint(runtime.connection).items()
        if not name.startswith(("ai_action_", "cubi_audit_event"))
    }
    turn = orchestrator.turn(
        context, user_message=f"/{TOOL_NAME} {{}}", language="en"
    )
    assert turn.kind == "answer", turn
    assert turn.command_name == TOOL_NAME
    result = dict(turn.proposal.result or {})
    assert result["status"] == "read", result
    assert result["mode"] == "source_reflections"
    assert reflection_id in [row["project_id"] for row in result["reflections"]]
    assert result["provenance"]["session_id"] == session_id

    after_data = {
        name: value
        for name, value in _fingerprint(runtime.connection).items()
        if not name.startswith(("ai_action_", "cubi_audit_event"))
    }
    assert after_data == before_data, (
        "the assistant read touched product data: "
        f"{sorted(n for n in set(after_data) | set(before_data) if after_data.get(n) != before_data.get(n))}"
    )
    after_journal = journal()
    assert after_journal.get(TOOL_NAME) == "executed", after_journal
    # Named again, because the fingerprint above is a hash: a reader of the failure
    # should see which table this unit is most afraid of. Not "== 0" -- the runtime is
    # module-scoped and the positive control legitimately persisted a difference run
    # into this same database before this turn ran.
    assert scenario_runs() == runs_before, (runs_before, scenario_runs())
