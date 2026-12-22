"""Tests for the durable recalculation write — Line 2, SCHED-CALC-01.

``schedule.calculate`` has one honest shape to defend: it is the assistant asking the *same*
:class:`~construction_pm.scheduling_job_api.SchedulingJobAPI` the operator's
``POST /api/v1/schedule/projects/<id>/jobs`` route is mounted on, to queue a run it will not
itself wait for. So three things have to be falsifiable here, and each half of this file takes
one of them.

1. The object the tool submits through is the object the routes answer from. That cannot be
   shown with a fake, so the deployed-composition half lives in
   ``tests/architecture/test_production_runtime_scheduling_job_wiring.py``; this file proves the
   tool holds no authority of its own (an unfilled holder refuses) and refuses a second,
   different one.
2. The run is queued, not finished. Every answer carries the register's five states, the call's
   three outcomes, and a read-back row fetched by id — and no path in this module may reach a
   worker endpoint, a cancel, or a synchronous calculation.
3. Scope and identity come from the session, never the payload. The strongest form of that claim
   is arithmetic: the durable register de-duplicates on ``request_fingerprint``, which hashes the
   revision as the number the route sends, so a string revision would quietly queue a second run
   of the same calculation. ``test_the_revision_reaches_the_register_as_the_routes_number`` pins
   that against the engine's own function.

The Help basis is ENGINEERING_AI_WORKBENCH_HELP_MATRIX row "Scenario / Controls" (run,
recalculate), which the matrix records as a project write behind human approval. The five states
and the error codes below are read from ``scheduling_job_api.py`` and ``scheduling_job_lifecycle``
rather than restated from the roadmap.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from construction_pm.ai_action_schedule_tools import (
    CALCULATE_JOB_STATES,
    CALCULATE_OUTCOMES,
    CALCULATE_SCOPE_CODE,
    CALCULATE_SESSION_CODE,
    SCHEDULE_CALCULATE_CONTRACT_VERSION,
    SCHEDULE_CALCULATE_TOOL_NAMES,
    ScheduleCalculateDependencies,
    SchedulingJobApiHolder,
    _CALCULATE_REFUSED_FIELDS,
    build_schedule_calculate_tool,
)
from construction_pm.qoder_capability_registration import (
    CapabilityRegistry,
    register_tools_as_capabilities,
)
from construction_pm.scheduling_job_api import (
    SCHEDULING_JOB_CONTRACT,
    SchedulingJobAPI,
    SchedulingJobAPIError,
    SchedulingJobScope,
)
from construction_pm.scheduling_job_lifecycle import (
    InMemorySchedulingJobRepository,
    SchedulingJobService,
)
from construction_pm.scheduling_job_runner import request_fingerprint

TOOL_NAME = "schedule.calculate"
TENANT = "t-calc"
PROJECT = "P-CALC"
SNAPSHOT = "S-1"
REVISION = 7


class _RecordingJobs:
    """The register as the tool sees it, with every door the tool must not walk through.

    ``submit`` and ``status`` are the only methods the assistant path is allowed to call. The
    rest raise: a worker tick would calculate inside the assistant's own request, and a cancel
    would be a second write the contract does not claim.
    """

    def __init__(self, *, api: SchedulingJobAPI | None = None) -> None:
        self.api = api
        self.calls: list[tuple[str, tuple, dict]] = []

    def _off_limits(self, name: str):
        self.calls.append((name, (), {}))
        raise AssertionError(f"schedule.calculate must never reach {name}")

    def submit(self, scope, **kwargs):
        self.calls.append(("submit", (scope,), kwargs))
        if self.api is not None:
            return self.api.submit(scope, **kwargs)
        raise SchedulingJobAPIError("SCHEDULING_JOB_SUBMIT_CONTENTION")

    def status(self, scope, job_id):
        self.calls.append(("status", (scope, job_id), {}))
        if self.api is not None:
            return self.api.status(scope, job_id)
        raise SchedulingJobAPIError("SCHEDULING_JOB_NOT_FOUND", status=404)

    def cancel(self, *a, **k):  # pragma: no cover - the guard is the point
        return self._off_limits("cancel")

    def result_payload(self, *a, **k):  # pragma: no cover
        return self._off_limits("result_payload")

    def worker_status(self, *a, **k):  # pragma: no cover
        return self._off_limits("worker_status")

    def tick(self, *a, **k):  # pragma: no cover
        return self._off_limits("tick")


def _holder(jobs=None) -> SchedulingJobApiHolder:
    holder = SchedulingJobApiHolder()
    if jobs is not None:
        holder.adopt(jobs)
    return holder


def _tool(jobs=None, *, holder: SchedulingJobApiHolder | None = None) -> AIActionToolDefinition:
    return build_schedule_calculate_tool(
        deps=ScheduleCalculateDependencies(holder=holder or _holder(jobs)),
        idempotency_store=None,  # type: ignore[arg-type]
        transaction_manager=None,  # type: ignore[arg-type]
    )


def _real_api() -> SchedulingJobAPI:
    """A genuine register over the in-memory repository, with no snapshot store.

    Without a snapshot repository the engine derives the calculation identity from the snapshot
    id itself (scheduling_job_api.py:159-160), which is the path the assistant uses: the tool
    names a snapshot and nothing else.
    """

    return SchedulingJobAPI(SchedulingJobService(InMemorySchedulingJobRepository()))


def _context(
    *,
    revision: str = str(REVISION),
    session_id: str | None = "session-1",
    project_id: str = PROJECT,
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT,
        project_id=project_id,
        subject_id="schedule-owner",
        project_revision_id=revision,
        roles=frozenset({"global_admin", "project_admin"}),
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


def _answer(tool: AIActionToolDefinition, context: AIActionRuntimeContext, payload=None) -> dict:
    validated = tool.validate_payload({"snapshot_id": SNAPSHOT} if payload is None else payload)
    tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), "key-1", context))


# ---------------------------------------------------------------------- the contract


def test_the_write_tool_is_a_create_on_the_project_write_grant() -> None:
    tool = _tool()
    tool.validate()
    assert tool.tool_name == TOOL_NAME
    assert TOOL_NAME in SCHEDULE_CALCULATE_TOOL_NAMES
    assert tool.action == "create"
    assert tool.resource_domain == "schedule"
    # Help records recalculate as a project write behind approval, and the contract agrees.
    assert tool.requires_human_approval is True
    from construction_pm.qoder_capability_registration import canonical_permission_for

    assert canonical_permission_for(TOOL_NAME) == "project.write"
    assert len(tool.description) <= 500
    assert tool.input_schema["additionalProperties"] is False
    assert set(tool.input_schema["properties"]) == {"snapshot_id"}
    assert tool.input_schema["required"] == ["snapshot_id"]


def test_the_gateway_contract_carries_the_write_class_and_the_revision_ordering() -> None:
    """A mutation advertised as side-effect-free needs no revision and reads without approval."""

    registry = CapabilityRegistry()
    contracts = register_tools_as_capabilities(registry, [_tool()])
    contract = next(c for c in contracts if c.capability_id == TOOL_NAME)
    assert contract.permission == "project.write"
    assert contract.side_effect == "write"
    assert contract.revision_required is True
    assert contract.approval_mode == "human"
    assert contract.service_binding == f"ai_action_runtime.propose:{TOOL_NAME}"
    assert "qoder" in contract.supported_hosts


def test_the_snapshot_is_the_only_field_a_caller_may_name() -> None:
    tool = _tool()
    assert tool.validate_payload({"snapshot_id": " S-1 "}) == {"snapshot_id": "S-1"}
    for payload in ({}, {"snapshot_id": ""}, {"snapshot_id": "   "}, {"snapshot_id": 7}):
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.validate_payload(payload)
        assert str(refused.value) == (
            "AI_ACTION_SCHEDULE_CALCULATE_SNAPSHOT_REQUIRED"
        ), payload
    with pytest.raises(AIActionRuntimeError) as not_a_mapping:
        tool.validate_payload(["snapshot_id"])  # type: ignore[arg-type]
    assert str(not_a_mapping.value) == "AI_ACTION_SCHEDULE_CALCULATE_PAYLOAD_INVALID"


def test_every_authority_field_is_refused_by_name_instead_of_quietly_dropped() -> None:
    """Each of these would let a caller aim the run; a silent drop reads as success anyway."""

    tool = _tool()
    assert len(_CALCULATE_REFUSED_FIELDS) >= 12
    for field in _CALCULATE_REFUSED_FIELDS:
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.validate_payload({"snapshot_id": SNAPSHOT, field: "x"})
        assert str(refused.value) == (
            f"AI_ACTION_SCHEDULE_CALCULATE_FIELD_NOT_AUTHORITY:{field}"
        ), field
    with pytest.raises(AIActionRuntimeError) as unknown:
        tool.validate_payload({"snapshot_id": SNAPSHOT, "recalculate_now": True})
    assert str(unknown.value) == (
        "AI_ACTION_SCHEDULE_CALCULATE_FIELD_UNKNOWN:recalculate_now"
    )


def test_a_session_is_required_before_a_proposal_exists() -> None:
    tool = _tool()
    payload = tool.validate_payload({"snapshot_id": SNAPSHOT})
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.validate_scope(payload, _context(session_id=None))
    assert str(refused.value) == CALCULATE_SESSION_CODE


def test_the_write_refuses_with_its_own_codes_not_the_read_familys() -> None:
    """A calculate refusal labelled ``..._COMPARE_...`` would send a reader to the wrong contract."""

    tool = _tool()
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.validate_scope(
            tool.validate_payload({"snapshot_id": SNAPSHOT}), _context(session_id=None)
        )
    assert str(refused.value) == CALCULATE_SESSION_CODE
    # A *blank* session never reaches this family's guard: the runtime context refuses it first,
    # with the context's own code. Recorded so nobody later reads the absence of a compare-shaped
    # string in that path as the bug this test is about.
    with pytest.raises(AIActionRuntimeError) as earlier:
        tool.validate_scope(
            tool.validate_payload({"snapshot_id": SNAPSHOT}), _context(session_id=" ")
        )
    assert str(earlier.value) == "AI_ACTION_CONTEXT_SESSION_ID_INVALID"
    assert CALCULATE_SESSION_CODE != "AI_ACTION_SCHEDULE_COMPARE_SESSION_REQUIRED"
    assert CALCULATE_SCOPE_CODE != "AI_ACTION_SCHEDULE_COMPARE_SCOPE_MISMATCH"
    assert _context().session_id == "session-1"


def test_a_proposal_from_another_scope_never_submits() -> None:
    jobs = _RecordingJobs()
    tool = _tool(jobs)
    context = _context()
    foreign = replace(_proposal(tool, context), project_id="P-OTHER")
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.execute({"snapshot_id": SNAPSHOT}, foreign, "k", context)
    assert str(refused.value) == CALCULATE_SCOPE_CODE
    assert jobs.calls == []


# ------------------------------------------------------------- the holder and its one authority


def test_an_unfilled_holder_refuses_and_names_the_missing_mount() -> None:
    """Reachable: an assistant composed on a deployment with no durable-run register."""

    answer = _answer(_tool(), _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_CALCULATE_NOT_MOUNTED"
    assert answer["refusal"]["category"] == "capability"
    assert answer["refusal"]["retryable"] is False
    assert answer["provenance"]["service"] is None
    assert answer["provenance"]["authority_mount"] is None
    assert answer["provenance"]["writes_performed"] == 0
    assert answer["job"] is None


def test_the_holder_adopts_once_and_refuses_a_second_authority() -> None:
    first = _real_api()
    holder = _holder(first)
    # Adopting the same object again is what a re-entrant composition does; it is not a second
    # authority and must not raise.
    holder.adopt(first)
    assert holder.jobs is first
    holder.adopt(None)
    assert holder.jobs is first
    with pytest.raises(AIActionRuntimeError) as refused:
        holder.adopt(_real_api())
    assert str(refused.value) == "AI_ACTION_SCHEDULE_CALCULATE_SECOND_AUTHORITY"


# ---------------------------------------------------------------- the submitted run


def test_a_run_is_queued_and_read_back_from_the_same_register() -> None:
    api = _real_api()
    answer = _answer(_tool(_RecordingJobs(api=api)), _context())
    assert answer["contract_version"] == SCHEDULE_CALCULATE_CONTRACT_VERSION
    assert answer["kind"] == "schedule_calculate"
    assert answer["status"] == "queued"
    assert answer["refusal"] is None
    assert answer["states"] == list(CALCULATE_JOB_STATES)
    assert answer["outcomes"] == list(CALCULATE_OUTCOMES)
    assert answer["snapshot_id"] == SNAPSHOT
    assert answer["scope"] == {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "project_revision_id": str(REVISION),
    }
    job = answer["job"]
    assert job["state"] == "QUEUED"
    assert job["deduplicated"] is False
    assert job["submitted_by"] == "schedule-owner"
    assert job["contract_version"] == SCHEDULING_JOB_CONTRACT
    assert answer["read_back"]["job_id"] == job["job_id"]
    assert answer["job_state"] == "QUEUED"
    # Queued is not finished. The only way this flag may be true is a register that says so.
    assert answer["provenance"]["recalculation_performed"] is False
    assert answer["provenance"]["writes_performed"] == 1
    assert answer["provenance"]["worker_token_used"] is False
    assert answer["provenance"]["deduplicated"] is False
    assert answer["provenance"]["service"] == "_RecordingJobs"
    assert answer["provenance"]["service_contract"] == SCHEDULING_JOB_CONTRACT
    assert answer["provenance"]["authority_mount"] == "scheduling_job_api_sink"
    assert answer["provenance"]["calculation_identity_source"] == "snapshot"
    assert "Scenario / Controls" in answer["provenance"]["help_contract"]


def test_the_authority_it_names_is_the_object_it_was_handed() -> None:
    """``provenance.service`` reports the held type, so a stand-in can never claim to be the product's.

    The deployed half of the same claim — that the object is the one the routes answer from — is
    in tests/architecture/test_production_runtime_scheduling_job_wiring.py.
    """

    api = _real_api()
    answer = _answer(_tool(holder=_holder(api)), _context())
    assert answer["provenance"]["service"] == "SchedulingJobAPI"
    assert answer["status"] == "queued"
    assert answer["read_back"]["state"] == "QUEUED"
    # And the register really holds it: read the same row back through the untouched API.
    stored = api.status(
        SchedulingJobScope(
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision=REVISION,
            user_id="schedule-owner",
            roles=frozenset({"global_admin", "project_admin"}),
        ),
        answer["job"]["job_id"],
    )
    assert stored.job.state.value == answer["job_state"]


def test_the_revision_reaches_the_register_as_the_routes_number() -> None:
    """The single-flight claim is arithmetic, so it is checked against the engine's own hash.

    A string revision produces a different fingerprint, and the assistant's ask would then queue
    a second run of a calculation the operator had already started — the one failure the durable
    register exists to prevent.
    """

    jobs = _RecordingJobs(api=_real_api())
    answer = _answer(_tool(jobs), _context())
    scope = jobs.calls[0][1][0]
    assert isinstance(scope, SchedulingJobScope)
    assert scope.project_revision == REVISION
    assert isinstance(scope.project_revision, int)
    assert scope.tenant_id == TENANT
    assert scope.project_id == PROJECT
    assert scope.user_id == "schedule-owner"
    assert json.dumps(sorted(scope.roles)) == json.dumps(["global_admin", "project_admin"])
    fingerprint = answer["job"]["request_fingerprint"]
    assert fingerprint == request_fingerprint(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=REVISION,
        snapshot_id=SNAPSHOT,
        engine_version=answer["job"]["engine_version"],
        calculation_identity=answer["job"]["calculation_identity"],
    )
    # Negative control for the same claim, measured rather than asserted away: had the tool
    # forwarded the context's string revision, this is the fingerprint it would have stored.
    assert fingerprint != request_fingerprint(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=str(REVISION),
        snapshot_id=SNAPSHOT,
        engine_version=answer["job"]["engine_version"],
        calculation_identity=answer["job"]["calculation_identity"],
    )


def test_a_non_numeric_revision_is_refused_without_submitting_anything() -> None:
    jobs = _RecordingJobs(api=_real_api())
    answer = _answer(_tool(jobs), _context(revision="rev-7"))
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_CALCULATE_REVISION_INVALID"
    assert answer["refusal"]["category"] == "scope"
    assert answer["provenance"]["writes_performed"] == 0
    assert jobs.calls == []


def test_the_payload_carries_no_identity_counts_or_engine_version() -> None:
    """The engine derives them; a caller-supplied copy is the mismatch this family refuses."""

    jobs = _RecordingJobs(api=_real_api())
    answer = _answer(_tool(jobs), _context())
    submit = next(call for call in jobs.calls if call[0] == "submit")
    assert submit[2] == {"snapshot_id": SNAPSHOT}
    assert answer["job"]["calculation_identity"] == SNAPSHOT
    assert "activity_count" not in answer["job"]


def test_a_second_ask_answers_from_the_single_flight_and_writes_nothing() -> None:
    api = _real_api()
    tool = _tool(_RecordingJobs(api=api))
    context = _context()
    first = _answer(tool, context)
    second = _answer(tool, context)
    assert first["status"] == "queued"
    assert second["status"] == "deduplicated"
    assert second["job"]["job_id"] == first["job"]["job_id"]
    assert second["job"]["request_fingerprint"] == first["job"]["request_fingerprint"]
    assert second["provenance"]["deduplicated"] is True
    assert second["provenance"]["writes_performed"] == 0


def test_a_different_revision_is_a_different_run() -> None:
    api = _real_api()
    tool = _tool(_RecordingJobs(api=api))
    first = _answer(tool, _context(revision="7"))
    second = _answer(tool, _context(revision="8"))
    assert second["status"] == "queued"
    assert second["job"]["job_id"] != first["job"]["job_id"]


# ------------------------------------------------------------------- refusals and honesty


def test_an_engine_refusal_reaches_the_answer_as_a_refusal_with_its_own_retry() -> None:
    for code, category, retryable in (
        ("SCHEDULING_JOB_SUBMIT_CONTENTION", "state", True),
        ("SCHEDULING_JOB_SNAPSHOT_NOT_FOUND", "state", False),
        ("SCHEDULING_JOB_SNAPSHOT_REQUIRED", "payload", False),
        ("SCHEDULING_JOB_SOMETHING_UNLISTED", "state", False),
    ):
        jobs = _RecordingJobs()
        jobs.api = None

        def raising(scope, **kwargs):
            jobs.calls.append(("submit", (scope,), kwargs))
            raise SchedulingJobAPIError(code)

        jobs.submit = raising  # type: ignore[method-assign]
        answer = _answer(_tool(jobs), _context())
        assert answer["status"] == "refused", code
        assert answer["refusal"] == {
            "category": category,
            "code": code,
            "message": code,
            "retryable": retryable,
        }, code
        assert answer["provenance"]["writes_performed"] == 0, code
        assert answer["job"] is None, code


def test_a_lost_read_back_still_reports_the_write_that_landed() -> None:
    """The row exists; only its proof is unavailable. Saying "refused" here would be a lie."""

    api = _real_api()

    def fail_status(scope, job_id):
        raise SchedulingJobAPIError("SCHEDULING_JOB_NOT_VISIBLE", status=403)

    api.status = fail_status  # type: ignore[method-assign]
    jobs = _RecordingJobs(api=api)
    answer = _answer(_tool(jobs), _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "SCHEDULING_JOB_NOT_VISIBLE"
    assert answer["job"] is not None
    assert answer["job"]["state"] == "QUEUED"
    assert answer["read_back"] is None
    assert answer["provenance"]["writes_performed"] == 1
    assert answer["provenance"]["recalculation_performed"] is False


def test_no_worker_cancel_or_result_path_is_reachable_from_the_tool() -> None:
    """The assistant queues; only the operator's window and the token-carrying worker advance it."""

    class _TrippingApi:
        contract = SCHEDULING_JOB_CONTRACT

        def submit(self, scope, **kwargs):
            return _real_api().submit(scope, **kwargs)

        def status(self, scope, job_id):
            view = _real_api().submit(scope, snapshot_id=SNAPSHOT)
            return view

        def cancel(self, *a, **k):  # pragma: no cover
            raise AssertionError("schedule.calculate must not cancel")

        def result_payload(self, *a, **k):  # pragma: no cover
            raise AssertionError("schedule.calculate must not read a result payload")

        def worker_status(self, *a, **k):  # pragma: no cover
            raise AssertionError("schedule.calculate must not query a worker")

        def tick(self, *a, **k):  # pragma: no cover
            raise AssertionError("schedule.calculate must not calculate inline")

    jobs = _TrippingApi()
    answer = _answer(_tool(jobs), _context())  # type: ignore[arg-type]
    assert answer["status"] == "queued"


def test_every_answer_carries_the_same_keys_whatever_happened() -> None:
    shapes = [
        _answer(_tool(), _context()),
        _answer(_tool(_RecordingJobs()), _context()),
        _answer(_tool(_RecordingJobs(api=_real_api())), _context()),
        _answer(_tool(_RecordingJobs(api=_real_api())), _context(revision="x")),
    ]
    keys = set(shapes[0])
    assert keys == {
        "contract_version",
        "kind",
        "status",
        "snapshot_id",
        "job",
        "read_back",
        "scope",
        "job_state",
        "states",
        "outcomes",
        "refusal",
        "provenance",
    }
    for answer in shapes:
        assert set(answer) == keys, answer["status"]
        assert answer["provenance"]["worker_token_used"] is False
        assert set(answer["provenance"]) >= {"writes_performed", "authority_mount"}
