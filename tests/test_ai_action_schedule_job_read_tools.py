"""The two reads that finish the durable-run story: what happened to that job, and what it produced.

``schedule.calculate`` can queue a recalculation and report the state the register holds *at the
moment of submission*. On a threaded deployment that answer is always ``QUEUED``: the engine runs on
a worker, so the assistant's write ends with a promise it had no way to follow up on. That is the
gap these two ids close, and it is why the family is judged on one behaviour above all others -- the
answer must keep *the state of the row* apart from *whether a calculation happened*. A model that
reads ``status: "result"`` and ``state: "SUCCEEDED"`` as one word, or reads a queued run as a dead
one, was handed a wrong fact by this module rather than by itself.

Both ids therefore go through the object the operator's window already answers from:
:meth:`construction_pm.scheduling_job_api.SchedulingJobAPI.status` and
:meth:`~construction_pm.scheduling_job_api.SchedulingJobAPI.result_payload`, the same two calls the
``GET /api/v1/schedule/projects/<id>/jobs/<job_id>`` route and its ``/result`` half serve
(http/project_lifecycle_routes.py:13872-13879). No second engine, no re-derived visibility rule, no
invented progress percentage. What this module adds is the *vocabulary of the wait*: ``pending`` for
a run a worker still owes, ``unavailable`` for a terminal run with no document, and the engine's own
``SCHEDULING_JOB_NOT_SUCCEEDED`` -- one code for four states -- translated into which of the two the
caller is looking at.

The refusal side is tested as carefully as the answer. A job id from another project is *not found*,
never described; a blank id never reaches the register; and neither read may submit, cancel, tick or
use the worker's token door, because a status poll that advanced the calculation would be a write
wearing a read's name.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from construction_pm.ai_action_schedule_tools import (
    CALCULATE_JOB_STATES,
    CALCULATE_SESSION_CODE,
    JOB_AWAITING_WORKER_STATES,
    JOB_READ_ID_CODE,
    JOB_READ_NOT_MOUNTED_CODE,
    JOB_READ_RESULT_SHAPE_CODE,
    JOB_READ_REVISION_CODE,
    JOB_READ_SCOPE_CODE,
    JOB_READ_SESSION_CODE,
    JOB_RESULT_OUTCOMES,
    JOB_STATUS_OUTCOMES,
    JOB_TERMINAL_STATES,
    MAX_JOB_RESULT_PAYLOAD_BYTES,
    SCHEDULE_CALCULATE_CONTRACT_VERSION,
    SCHEDULE_JOB_READ_TOOL_NAMES,
    SCHEDULE_JOB_RESULT_CONTRACT_VERSION,
    SCHEDULE_JOB_RESULT_TOOL_NAME,
    SCHEDULE_JOB_STATUS_CONTRACT_VERSION,
    SCHEDULE_JOB_STATUS_TOOL_NAME,
    ScheduleCalculateDependencies,
    ScheduleJobReadDependencies,
    SchedulingJobApiHolder,
    _CALCULATE_REFUSED_FIELDS,
    _JOB_READ_REFUSED_FIELDS,
    build_schedule_calculate_tool,
    build_schedule_job_read_tools,
    build_schedule_job_result_tool,
    build_schedule_job_status_tool,
)
from construction_pm.qoder_capability_registration import (
    CapabilityRegistry,
    canonical_permission_for,
    register_tools_as_capabilities,
)
from construction_pm.scheduling_job_api import (
    SCHEDULING_JOB_CONTRACT,
    SchedulingJobAPI,
    SchedulingJobAPIError,
    SchedulingJobScope,
)
from construction_pm.scheduling_job_lifecycle import (
    TERMINAL_JOB_STATES,
    InMemorySchedulingJobRepository,
    SchedulingJobResult,
    SchedulingJobService,
    SchedulingJobState,
)

TENANT = "t-read"
PROJECT = "P-READ"
OTHER_PROJECT = "P-OTHER"
SNAPSHOT = "S-1"
REVISION = 7
NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


# ------------------------------------------------------------------ the register under test


def _register():
    """One real durable register, shared by the assistant's reads and the worker's doors.

    :class:`SchedulingJobAPI` is what the holder carries and what the operator's routes are served
    by; the :class:`SchedulingJobService` underneath is what a worker claims and completes through.
    Using both rather than a stand-in is the point: the states these reads report come from the
    engine's own transitions, not from a fixture's typing.
    """

    repository = InMemorySchedulingJobRepository()
    service = SchedulingJobService(repository)
    return repository, service, SchedulingJobAPI(service)


def _scope(
    *,
    project_id: str = PROJECT,
    revision: int = REVISION,
    user: str = "schedule-owner",
    tenant_id: str = TENANT,
) -> SchedulingJobScope:
    return SchedulingJobScope(
        tenant_id=tenant_id,
        project_id=project_id,
        project_revision=revision,
        user_id=user,
        roles=frozenset({"global_admin", "project_admin"}),
    )


def _queue(service: SchedulingJobService, api: SchedulingJobAPI, snapshot: str, **scope) -> str:
    """Queue a run the way ``schedule.calculate`` does and hand back its id."""

    return api.submit(_scope(**scope), snapshot_id=snapshot).job.job_id


def _succeed(service: SchedulingJobService, job_id: str, payload=None) -> None:
    """Run the worker's own half: take the lease, then complete it with a result document.

    ``persisted_at`` is only a valid input here -- ``complete`` re-stamps it with the engine's own
    clock -- so the tests compare the answer against what the register serves rather than against a
    fixture timestamp.
    """

    lease = service.claim(
        tenant_id=TENANT, project_id=PROJECT, job_id=job_id, owner="worker-1"
    )
    service.complete(
        tenant_id=TENANT,
        project_id=PROJECT,
        job_id=job_id,
        token=lease.lease_token,
        result=SchedulingJobResult(
            tenant_id=TENANT,
            project_id=PROJECT,
            job_id=job_id,
            engine_version=lease.engine_version,
            calculation_identity=lease.calculation_identity,
            output_hash="sha256:job-result",
            payload=(
                {"activities": [{"activity_id": "A1000"}], "finish": "2026-11-06"}
                if payload is None
                else payload
            ),
            persisted_at=NOW,
        ),
    )


def _cancel(service: SchedulingJobService, job_id: str) -> None:
    service.cancel(
        tenant_id=TENANT, project_id=PROJECT, job_id=job_id, user_id="schedule-owner"
    )


def _served(api: SchedulingJobAPI, job_id: str) -> dict:
    """The operator's own ``/result`` answer, straight from the register.

    Used to prove the assistant's answer carries the stored document unchanged instead of
    re-deriving it: an answer that merely *looked* right would be worthless if it quietly rebuilt
    the evidence.
    """

    return json.loads(json.dumps(api.result_payload(_scope(), job_id), default=str))


class _RecordingJobs:
    """The holder's object, with every door these two reads must never walk through.

    ``status`` and ``result_payload`` are the whole surface the assistant is allowed. ``submit``
    would queue a calculation nobody asked for, ``tick`` would run one inside a read, ``cancel``
    would be a write, and ``worker_status`` would reach the token-carrying door.
    """

    def __init__(self, *, api: SchedulingJobAPI) -> None:
        self.api = api
        self.calls: list[str] = []

    def _off_limits(self, name: str):
        self.calls.append(name)
        raise AssertionError(f"the schedule job reads must never reach {name}")

    def status(self, scope, job_id):
        self.calls.append("status")
        return self.api.status(scope, job_id)

    def result_payload(self, scope, job_id):
        self.calls.append("result_payload")
        return self.api.result_payload(scope, job_id)

    def submit(self, *a, **k):  # pragma: no cover - the guard is the point
        return self._off_limits("submit")

    def cancel(self, *a, **k):  # pragma: no cover
        return self._off_limits("cancel")

    def worker_status(self, *a, **k):  # pragma: no cover
        return self._off_limits("worker_status")

    def tick(self, *a, **k):  # pragma: no cover
        return self._off_limits("tick")


# ------------------------------------------------------------------------ the harness


def _tools(jobs=None, *, holder: SchedulingJobApiHolder | None = None):
    holder = holder or SchedulingJobApiHolder()
    if jobs is not None:
        holder.adopt(jobs)
    return build_schedule_job_read_tools(
        deps=ScheduleJobReadDependencies(holder=holder),
        idempotency_store=None,  # type: ignore[arg-type]
        transaction_manager=None,  # type: ignore[arg-type]
    )


def _status(jobs=None) -> AIActionToolDefinition:
    return _tools(jobs)[0]


def _result(jobs=None) -> AIActionToolDefinition:
    return _tools(jobs)[1]


def _context(
    *,
    revision: str = str(REVISION),
    session_id: str | None = "session-1",
    project_id: str = PROJECT,
    tenant_id: str = TENANT,
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=tenant_id,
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


def _answer(
    tool: AIActionToolDefinition, context: AIActionRuntimeContext, payload
) -> dict:
    validated = tool.validate_payload(payload)
    tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), "key-1", context))


@pytest.fixture()
def durable():
    """One register, plus a queued run in it, addressed by id."""

    repository, service, api = _register()
    jobs = _RecordingJobs(api=api)
    return {
        "repository": repository,
        "service": service,
        "api": api,
        "jobs": jobs,
        "queued": _queue(service, api, "S-QUEUED"),
    }


# ---------------------------------------------------------------------- the contract


def test_both_reads_are_project_reads_that_ask_for_no_approval() -> None:
    status_tool, result_tool = _tools()
    assert [tool.tool_name for tool in (status_tool, result_tool)] == list(
        SCHEDULE_JOB_READ_TOOL_NAMES
    )
    for tool, contract, kind in (
        (status_tool, SCHEDULE_JOB_STATUS_CONTRACT_VERSION, "schedule_job_status"),
        (result_tool, SCHEDULE_JOB_RESULT_CONTRACT_VERSION, "schedule_job_result"),
    ):
        tool.validate()
        assert tool.action == "read"
        assert tool.resource_domain == "schedule"
        # Reading a row the caller may already see is not a mutation: the operator's GET routes
        # open the project rather than asking for the write permission, and nothing here prepares a
        # proposal that a human would have to decide.
        assert tool.requires_human_approval is False, tool.tool_name
        assert contract.startswith("ai-schedule-job-")
        assert tool.description and len(tool.description) <= 500
        assert tool.input_schema == {
            "type": "object",
            "additionalProperties": False,
            "properties": {"job_id": {"type": "string", "minLength": 1}},
            "required": ["job_id"],
        }, tool.tool_name
        assert kind in tool.tool_name.replace(".", "_")
    assert canonical_permission_for(SCHEDULE_JOB_STATUS_TOOL_NAME) == "project.read"
    assert canonical_permission_for(SCHEDULE_JOB_RESULT_TOOL_NAME) == "project.read"


def test_the_gateway_contracts_advertise_reads_without_revision_ordering() -> None:
    contracts = register_tools_as_capabilities(CapabilityRegistry(), _tools())
    by_id = {contract.capability_id: contract for contract in contracts}
    assert set(by_id) == set(SCHEDULE_JOB_READ_TOOL_NAMES)
    for capability_id, contract in by_id.items():
        assert contract.permission == "project.read", capability_id
        assert contract.side_effect == "none", capability_id
        # A read names no revision, so the Gateway has nothing to serialise it against -- which is
        # exactly the claim the write half of this family makes about itself.
        assert contract.revision_required is False, capability_id
        assert contract.approval_mode == "none", capability_id
        assert contract.service_binding == f"ai_action_runtime.read:{capability_id}"
        assert "qoder" in contract.supported_hosts
    write_contract = register_tools_as_capabilities(
        CapabilityRegistry(),
        (
            build_schedule_calculate_tool(
                deps=ScheduleCalculateDependencies(holder=SchedulingJobApiHolder()),
                idempotency_store=None,  # type: ignore[arg-type]
                transaction_manager=None,  # type: ignore[arg-type]
            ),
        ),
    )[0]
    assert write_contract.side_effect == "write"
    assert write_contract.revision_required is True


def test_the_job_id_is_the_only_field_a_caller_may_name() -> None:
    for tool in _tools():
        assert tool.validate_payload({"job_id": " J-9 "}) == {"job_id": "J-9"}
        for payload in ({}, {"job_id": ""}, {"job_id": "   "}, {"job_id": 9}):
            with pytest.raises(AIActionRuntimeError) as refused:
                tool.validate_payload(payload)
            assert str(refused.value) == JOB_READ_ID_CODE, (tool.tool_name, payload)
        with pytest.raises(AIActionRuntimeError) as not_a_mapping:
            tool.validate_payload(["job_id"])  # type: ignore[arg-type]
        assert str(not_a_mapping.value) == "AI_ACTION_SCHEDULE_JOB_READ_PAYLOAD_INVALID"


def test_every_authority_and_wait_field_is_refused_by_name() -> None:
    """``wait`` and ``tick`` are refused, not ignored: this read cannot be made to calculate."""

    for tool in _tools():
        for field in _JOB_READ_REFUSED_FIELDS:
            with pytest.raises(AIActionRuntimeError) as refused:
                tool.validate_payload({"job_id": "J-1", field: True})
            assert str(refused.value) == (
                f"AI_ACTION_SCHEDULE_JOB_READ_FIELD_NOT_AUTHORITY:{field}"
            ), (tool.tool_name, field)
        with pytest.raises(AIActionRuntimeError) as unknown:
            tool.validate_payload({"job_id": "J-1", "progress_percent": 40})
        assert str(unknown.value) == (
            "AI_ACTION_SCHEDULE_JOB_READ_FIELD_UNKNOWN:progress_percent"
        )
    # The reads refuse strictly more than the write: everything the register derives for itself,
    # plus the temptations specific to a poll.
    assert set(_CALCULATE_REFUSED_FIELDS) < set(_JOB_READ_REFUSED_FIELDS)
    assert {"wait", "tick", "snapshot_id", "limit"} <= set(_JOB_READ_REFUSED_FIELDS)
    # ``worker_token`` is refused because the write family already names it, not because it is listed
    # twice: a doubled entry would make the table look longer than it is.
    assert "worker_token" in _CALCULATE_REFUSED_FIELDS
    assert len(_JOB_READ_REFUSED_FIELDS) == len(set(_JOB_READ_REFUSED_FIELDS))
    assert "job_id" not in _JOB_READ_REFUSED_FIELDS


def test_a_session_is_required_before_anything_is_read(durable) -> None:
    for tool in _tools(durable["jobs"]):
        payload = tool.validate_payload({"job_id": durable["queued"]})
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.validate_scope(payload, _context(session_id=None))
        assert str(refused.value) == JOB_READ_SESSION_CODE, tool.tool_name
        # A blank session is refused by the context's own guard first, which is the product's rule
        # and not this family's; recorded so the two codes are never confused.
        with pytest.raises(AIActionRuntimeError) as earlier:
            tool.validate_scope(payload, _context(session_id=" "))
        assert str(earlier.value) == "AI_ACTION_CONTEXT_SESSION_ID_INVALID"
    # A reader who is refused for a missing session is pointed at this family's own contract, not at
    # the write half's, so the code can only come from a read.
    assert JOB_READ_SESSION_CODE != CALCULATE_SESSION_CODE
    assert "CALCULATE" not in JOB_READ_SESSION_CODE


def test_a_proposal_from_another_scope_never_reaches_the_register(durable) -> None:
    for tool in _tools(durable["jobs"]):
        context = _context()
        forged = replace(_proposal(tool, context), project_id=OTHER_PROJECT)
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute(tool.validate_payload({"job_id": durable["queued"]}), forged, "k", context)
        assert str(refused.value) == JOB_READ_SCOPE_CODE, tool.tool_name
    assert durable["jobs"].calls == [], "a scope mismatch read the register anyway"


# ------------------------------------------------------------- the holder and its one authority


def test_an_unfilled_holder_refuses_both_reads_and_names_the_missing_mount() -> None:
    """Reachable: an assistant composed on a deployment whose lifecycle app never mounted."""

    for tool in _tools():
        answer = _answer(tool, _context(), {"job_id": "J-1"})
        assert answer["status"] == "refused", tool.tool_name
        assert answer["refusal"]["code"] == JOB_READ_NOT_MOUNTED_CODE, tool.tool_name
        assert answer["refusal"]["category"] == "capability"
        assert answer["refusal"]["retryable"] is False
        assert answer["provenance"]["service"] is None
        assert answer["provenance"]["authority_mount"] is None
        assert answer["provenance"]["writes_performed"] == 0
        assert answer["job"] is None


def test_the_reads_and_the_write_share_the_one_holder_the_routes_fill() -> None:
    """Two bags, one authority: ``adopt`` still refuses a second register for all three ids.

    The registry builds ``ScheduleJobReadDependencies(holder=schedule_calculate.holder)``. A second
    holder would let a read answer from a register no worker claims.
    """

    api = _register()[2]
    calculate_bag = ScheduleCalculateDependencies(holder=SchedulingJobApiHolder())
    read_bag = ScheduleJobReadDependencies(holder=calculate_bag.holder)
    assert read_bag.holder is calculate_bag.holder
    calculate_bag.holder.adopt(api)
    assert read_bag.holder.jobs is api
    with pytest.raises(AIActionRuntimeError) as refused:
        read_bag.holder.adopt(_register()[2])
    assert str(refused.value) == "AI_ACTION_SCHEDULE_CALCULATE_SECOND_AUTHORITY"
    write = build_schedule_calculate_tool(
        deps=calculate_bag,
        idempotency_store=None,  # type: ignore[arg-type]
        transaction_manager=None,  # type: ignore[arg-type]
    )
    answer = _answer(write, _context(), {"snapshot_id": SNAPSHOT})
    assert answer["provenance"]["service"] == "SchedulingJobAPI"
    assert answer["job_state"] == "QUEUED"


def test_a_non_numeric_revision_is_refused_without_reading_anything(durable) -> None:
    """Same rule as the write half: the register is addressed with the operator's number.

    The lookup itself keys on tenant, project and user, so this is not a correctness guard -- it is
    the guard against an answer reporting a scope the product does not have.
    """

    for tool in _tools(durable["jobs"]):
        answer = _answer(tool, _context(revision="rev-7"), {"job_id": durable["queued"]})
        assert answer["status"] == "refused", tool.tool_name
        assert answer["refusal"]["code"] == JOB_READ_REVISION_CODE, tool.tool_name
        assert answer["refusal"]["category"] == "scope"
        assert answer["provenance"]["writes_performed"] == 0
    assert durable["jobs"].calls == []


# ------------------------------------------------------------------------ schedule.job_status


def test_a_queued_run_is_observed_and_says_a_worker_still_owes_it(durable) -> None:
    answer = _answer(_status(durable["jobs"]), _context(), {"job_id": durable["queued"]})
    assert answer["contract_version"] == SCHEDULE_JOB_STATUS_CONTRACT_VERSION
    assert answer["kind"] == "schedule_job_status"
    # ``observed`` is what the call achieved; the run's own state travels in ``job_state``.
    assert answer["status"] == "observed"
    assert answer["refusal"] is None
    assert answer["job_id"] == durable["queued"]
    assert answer["job_state"] == "QUEUED"
    assert answer["is_terminal"] is False
    assert answer["awaiting_worker"] is True
    assert answer["states"] == list(CALCULATE_JOB_STATES)
    assert answer["terminal_states"] == list(JOB_TERMINAL_STATES)
    assert answer["outcomes"] == list(JOB_STATUS_OUTCOMES)
    assert answer["scope"] == {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "project_revision_id": str(REVISION),
    }
    job = answer["job"]
    assert job["contract_version"] == SCHEDULING_JOB_CONTRACT
    assert job["job_id"] == durable["queued"]
    assert job["calculation_identity"] == "S-QUEUED"
    assert job["submitted_by"] == "schedule-owner"
    provenance = answer["provenance"]
    assert provenance["service"] == "_RecordingJobs"
    assert provenance["service_contract"] == SCHEDULING_JOB_CONTRACT
    assert provenance["authority_mount"] == "scheduling_job_api_sink"
    assert provenance["worker_token_used"] is False
    # The two ways a poll could lie about the calculation, both stated false on every answer.
    assert provenance["recalculation_performed"] is False
    assert provenance["writes_performed"] == 0
    assert "project read" in provenance["help_contract"]
    assert durable["jobs"].calls == ["status"]


def test_the_same_read_answers_differently_once_the_worker_has_run(durable) -> None:
    """One row, three states, observed rather than inferred.

    ``revision`` moving on the row is the register's own compare-and-set counter: proof the second
    answer came from a changed row and not from this module remembering anything.
    """

    tool = _status(durable["jobs"])
    context = _context()
    before = _answer(tool, context, {"job_id": durable["queued"]})
    assert (before["job_state"], before["awaiting_worker"]) == ("QUEUED", True)
    _succeed(durable["service"], durable["queued"])
    after = _answer(tool, context, {"job_id": durable["queued"]})
    assert (after["job_state"], after["awaiting_worker"]) == ("SUCCEEDED", False)
    assert after["is_terminal"] is True
    assert after["job"]["job_id"] == before["job"]["job_id"]
    assert after["job"]["revision"] > before["job"]["revision"]
    assert after["provenance"]["recalculation_performed"] is False


def test_a_cancelled_run_is_terminal_and_says_no_worker_is_coming(durable) -> None:
    _cancel(durable["service"], durable["queued"])
    answer = _answer(_status(durable["jobs"]), _context(), {"job_id": durable["queued"]})
    assert answer["status"] == "observed"
    assert answer["job_state"] == "CANCELLED"
    assert answer["is_terminal"] is True
    assert answer["awaiting_worker"] is False


def test_a_row_outside_the_callers_project_is_not_found_and_never_described(durable) -> None:
    """The register's own visibility rule, kept: another project's job reads as absent.

    This is the IDOR-shaped claim of the family. A permission-denied answer would confirm the row
    exists, which is information the product withholds from the browser as well.
    """

    for tool in _tools(durable["jobs"]):
        answer = _answer(tool, _context(project_id=OTHER_PROJECT), {"job_id": durable["queued"]})
        assert answer["status"] == "not_found", tool.tool_name
        assert answer["refusal"] == {
            "category": "state",
            "code": "SCHEDULING_JOB_NOT_FOUND",
            "message": "SCHEDULING_JOB_NOT_FOUND",
            "retryable": False,
        }, tool.tool_name
        assert answer["job"] is None
        assert answer["job_state"] is None
        # Another tenant claiming the same project id: the row is echoed by its own id and nothing
        # else, because the id is what the caller brought.
        foreign = _answer(
            tool,
            _context(tenant_id="t-stranger", project_id="P-STRANGER"),
            {"job_id": durable["queued"]},
        )
        assert foreign["status"] == "not_found"
        assert json.dumps(foreign, default=str).count(durable["queued"]) == 1
    # Four status reads and no result read at all: the register's own visibility check answers the
    # first door, so this family never asks a second one about a row it cannot see.
    assert durable["jobs"].calls == ["status"] * 4


def test_an_unknown_job_id_answers_not_found_rather_than_a_waiting_run(durable) -> None:
    status_answer = _answer(
        _status(durable["jobs"]), _context(), {"job_id": "J-NEVER-QUEUED"}
    )
    assert status_answer["status"] == "not_found"
    assert status_answer["refusal"]["code"] == "SCHEDULING_JOB_NOT_FOUND"
    assert status_answer["refusal"]["retryable"] is False
    result_answer = _answer(
        _result(durable["jobs"]), _context(), {"job_id": "J-NEVER-QUEUED"}
    )
    assert result_answer["status"] == "not_found"
    assert result_answer["refusal"]["code"] == "SCHEDULING_JOB_NOT_FOUND"
    # A row that does not exist is not a row that is still waiting: nothing in this answer invites a
    # second ask, which is the difference between a 404 and a 409 the caller has to get right.
    assert result_answer["waiting"] is None
    assert result_answer["no_result_yet"] is None
    assert result_answer["result"] is None
    assert durable["jobs"].calls == ["status", "status"]


def test_the_revision_does_not_decide_the_answer_and_the_answer_says_which_one_did(durable) -> None:
    """Measured, not assumed: the register addresses a row by tenant, project and user.

    A run queued while the project sat at revision 7 is still readable from a session at revision
    9. The answer carries the caller's revision in ``scope`` and the row's own revision inside
    ``job``, so the two are never collapsed into "the state at revision 9".
    """

    answer = _answer(
        _status(durable["jobs"]), _context(revision="9"), {"job_id": durable["queued"]}
    )
    assert answer["status"] == "observed"
    assert answer["scope"]["project_revision_id"] == "9"
    assert answer["provenance"]["caller_project_revision_id"] == "9"
    assert answer["job"]["project_id"] == PROJECT


# ----------------------------------------------------------------------- schedule.job_result


def test_a_queued_run_answers_pending_instead_of_the_engines_single_refusal(durable) -> None:
    """The engine raises one code for four states; the answer says which one it met.

    Without this translation an assistant meets ``SCHEDULING_JOB_NOT_SUCCEEDED`` and cannot tell a
    worker that has not started from a run that is over.
    """

    answer = _answer(_result(durable["jobs"]), _context(), {"job_id": durable["queued"]})
    assert answer["contract_version"] == SCHEDULE_JOB_RESULT_CONTRACT_VERSION
    assert answer["kind"] == "schedule_job_result"
    assert answer["status"] == "pending"
    assert answer["refusal"] is None, "a wait is not a refusal"
    assert answer["result"] is None
    assert answer["no_result_yet"] is True
    assert answer["job_state"] == "QUEUED"
    assert answer["awaiting_worker"] is True
    waiting = answer["waiting"]
    assert waiting["engine_code"] == "SCHEDULING_JOB_NOT_SUCCEEDED"
    assert waiting["engine_status"] == 409
    assert waiting["register_state"] == "QUEUED"
    assert waiting["will_a_future_ask_change_it"] == "yes"
    assert waiting["reason"] == "a worker has not finished this run"
    assert waiting["attempts"] == 0
    assert waiting["max_attempts"] == 3
    assert waiting["last_error"] is None
    assert answer["provenance"]["state_seen_before_result"] == "QUEUED"
    assert answer["provenance"]["recalculation_performed"] is False
    # Two reads of one register, in the order the window answers them, and nothing else.
    assert durable["jobs"].calls == ["status", "result_payload"]


def test_a_succeeded_run_carries_the_stored_document_and_the_hash_that_covers_it(durable) -> None:
    _succeed(durable["service"], durable["queued"])
    answer = _answer(_result(durable["jobs"]), _context(), {"job_id": durable["queued"]})
    assert answer["status"] == "result"
    assert answer["job_state"] == "SUCCEEDED"
    assert answer["is_terminal"] is True
    assert answer["awaiting_worker"] is False
    assert answer["no_result_yet"] is False
    assert answer["waiting"] is None
    result = answer["result"]
    assert result["output_hash"] == "sha256:job-result"
    assert result["engine_contract"] == SCHEDULING_JOB_CONTRACT
    assert result["payload_truncated"] is False
    assert result["payload_keys"] == ["activities", "finish"]
    assert result["payload"] == {
        "activities": [{"activity_id": "A1000"}],
        "finish": "2026-11-06",
    }
    assert result["payload_bytes"] == len(
        json.dumps(result["payload"], default=str, sort_keys=True)
    )
    # The document travels unchanged from the register: the same hash, the same engine timestamp,
    # the same payload the operator's window renders.
    served = _served(durable["api"], durable["queued"])["result"]
    assert result["persisted_at"] == served["persisted_at"]
    assert result["payload"] == json.loads(json.dumps(served["payload"], default=str))
    assert answer["provenance"]["payload_carried"] is True
    assert answer["provenance"]["state_moved_between_reads"] is False
    # The register was read, never written: completing the run was the worker's doing above.
    assert answer["provenance"]["writes_performed"] == 0
    assert durable["jobs"].calls == ["status", "result_payload"]


def test_a_run_that_moves_between_the_two_reads_is_reported_as_moved(durable) -> None:
    """The race is real on a threaded deployment, so the answer carries both states."""

    class _RacingJobs(_RecordingJobs):
        def status(self, scope, job_id):
            answer = super().status(scope, job_id)
            # The worker wins the race between the state read and the result read.
            _succeed(durable["service"], job_id)
            return answer

    answer = _answer(_result(_RacingJobs(api=durable["api"])), _context(), {
        "job_id": durable["queued"]
    })
    assert answer["status"] == "result"
    assert answer["provenance"]["state_seen_before_result"] == "QUEUED"
    assert answer["job_state"] == "SUCCEEDED"
    assert answer["provenance"]["state_moved_between_reads"] is True
    assert answer["is_terminal"] is True


def test_a_terminal_run_with_no_result_is_unavailable_and_says_asking_again_wont_help(
    durable,
) -> None:
    _cancel(durable["service"], durable["queued"])
    answer = _answer(_result(durable["jobs"]), _context(), {"job_id": durable["queued"]})
    assert answer["status"] == "unavailable"
    assert answer["job_state"] == "CANCELLED"
    assert answer["is_terminal"] is True
    assert answer["awaiting_worker"] is False
    assert answer["no_result_yet"] is True
    assert answer["result"] is None
    assert answer["refusal"] is None, "the run is finished; nothing about this was refused"
    assert answer["waiting"]["will_a_future_ask_change_it"] == "no"
    assert answer["waiting"]["reason"] == (
        "the run reached a terminal state without a stored result"
    )
    assert answer["waiting"]["register_state"] == "CANCELLED"


def test_a_succeeded_row_whose_document_is_gone_is_named_as_a_product_fault() -> None:
    """``RESULT_MISSING`` is not a wait: the register says it finished and disagrees with itself."""

    class _LossyRepository(InMemorySchedulingJobRepository):
        def get_result(self, tenant_id, project_id, job_id):  # type: ignore[override]
            return None

    service = SchedulingJobService(_LossyRepository())
    api = SchedulingJobAPI(service)
    job_id = _queue(service, api, "S-LOSSY")
    _succeed(service, job_id)
    answer = _answer(_result(_RecordingJobs(api=api)), _context(), {"job_id": job_id})
    assert answer["status"] == "unavailable"
    assert answer["job_state"] == "SUCCEEDED"
    assert answer["no_result_yet"] is False
    assert answer["result"] is None
    assert answer["waiting"] is None
    assert answer["refusal"] == {
        "category": "state",
        "code": "SCHEDULING_JOB_RESULT_MISSING",
        "message": "SCHEDULING_JOB_RESULT_MISSING",
        "retryable": False,
    }


def test_an_oversized_document_is_left_out_measured_and_said_so(durable) -> None:
    """Beyond the bound the answer carries the document's shape, never a cut-open copy of it."""

    big = {"rows": [{"activity_id": f"A{index:04d}", "float": index} for index in range(2000)]}
    assert len(json.dumps(big, sort_keys=True)) > MAX_JOB_RESULT_PAYLOAD_BYTES
    _succeed(durable["service"], durable["queued"], payload=big)
    answer = _answer(_result(durable["jobs"]), _context(), {"job_id": durable["queued"]})
    assert answer["status"] == "result"
    result = answer["result"]
    assert result["payload"] is None
    assert result["payload_truncated"] is True
    assert result["payload_keys"] == ["rows"]
    assert result["payload_shape"] == "dict"
    assert result["payload_bytes"] == len(json.dumps(big, sort_keys=True))
    assert result["payload_key_bytes"] == {
        "rows": len(json.dumps(big["rows"], sort_keys=True))
    }
    # The evidence that covers the whole document survives the bound.
    assert result["output_hash"] == "sha256:job-result"
    assert result["persisted_at"] == _served(durable["api"], durable["queued"])["result"][
        "persisted_at"
    ]
    assert answer["provenance"]["payload_carried"] is False
    assert answer["no_result_yet"] is False


def test_a_document_the_module_cannot_describe_is_refused_by_name(durable) -> None:
    """A register that stopped nesting its result block is a shape change, not an empty answer."""

    _succeed(durable["service"], durable["queued"])
    jobs = durable["jobs"]
    real = jobs.result_payload

    def flatten(scope, job_id):
        document = real(scope, job_id)
        document.pop("result")
        return document

    jobs.result_payload = flatten  # type: ignore[method-assign]
    with pytest.raises(AIActionRuntimeError) as refused:
        _answer(_result(jobs), _context(), {"job_id": durable["queued"]})
    assert str(refused.value) == JOB_READ_RESULT_SHAPE_CODE


# ------------------------------------------------------------------ what the family may not do


def test_no_write_or_worker_door_is_reachable_from_either_read(durable) -> None:
    """A poll that advanced the calculation would be a write wearing a read's name."""

    _succeed(durable["service"], durable["queued"])
    for tool in _tools(durable["jobs"]):
        answer = _answer(tool, _context(), {"job_id": durable["queued"]})
        assert answer["status"] in {"observed", "result"}, tool.tool_name
    assert durable["jobs"].calls == ["status", "status", "result_payload"]
    row = durable["service"].get(
        tenant_id=TENANT, project_id=PROJECT, job_id=durable["queued"], user_id="schedule-owner"
    )
    assert row.state.value == "SUCCEEDED"
    # One attempt, taken by ``_succeed`` above: neither read claimed a lease or ran the engine.
    assert row.attempts == 1


def test_the_reads_refuse_with_their_own_codes_and_not_the_write_familys(durable) -> None:
    """A ``..._CALCULATE_...`` code on a read sends a reader to the wrong contract."""

    for tool in _tools(durable["jobs"]):
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.validate_payload({})
        assert "CALCULATE" not in str(refused.value), tool.tool_name
        with pytest.raises(AIActionRuntimeError) as scoped:
            tool.validate_scope({"job_id": durable["queued"]}, _context(session_id=None))
        assert "CALCULATE" not in str(scoped.value)
        assert "COMPARE" not in str(scoped.value)
    unfilled = _answer(_status(), _context(), {"job_id": "J-1"})
    assert unfilled["refusal"]["code"] == JOB_READ_NOT_MOUNTED_CODE
    assert unfilled["contract_version"] != SCHEDULE_CALCULATE_CONTRACT_VERSION


def test_an_engine_refusal_reaches_the_answer_through_the_shared_table(durable) -> None:
    for code, category, retryable in (
        ("SCHEDULING_JOB_NOT_VISIBLE", "state", False),
        ("SCHEDULING_JOB_TERMINAL", "state", False),
        ("SCHEDULING_JOB_PARAMETERS_INVALID", "payload", False),
        ("SCHEDULING_JOB_SOMETHING_UNLISTED", "state", False),
    ):
        jobs = durable["jobs"]
        original = jobs.status

        def raising(scope, job_id, *, _code=code, _original=original):
            jobs.calls.append("status")
            raise SchedulingJobAPIError(_code)

        jobs.status = raising  # type: ignore[method-assign]
        answer = _answer(_status(jobs), _context(), {"job_id": durable["queued"]})
        assert answer["status"] == "refused", code
        assert answer["refusal"] == {
            "category": category,
            "code": code,
            "message": code,
            "retryable": retryable,
        }, code
        assert answer["job"] is None
        assert answer["provenance"]["writes_performed"] == 0
        jobs.status = original  # type: ignore[method-assign]


# ---------------------------------------------------------------------------- the shape holds


def test_every_answer_carries_the_same_keys_whatever_happened(durable) -> None:
    service, api, jobs = durable["service"], durable["api"], durable["jobs"]
    succeeded = _queue(service, api, "S-DONE")
    _succeed(service, succeeded)
    cancelled = _queue(service, api, "S-GONE")
    _cancel(service, cancelled)

    status_shapes = [
        _answer(_status(), _context(), {"job_id": durable["queued"]}),  # nothing mounted
        _answer(_status(jobs), _context(revision="x"), {"job_id": durable["queued"]}),
        _answer(_status(jobs), _context(), {"job_id": durable["queued"]}),
        _answer(_status(jobs), _context(), {"job_id": succeeded}),
        _answer(_status(jobs), _context(), {"job_id": "J-NOPE"}),
    ]
    keys = set(status_shapes[0])
    assert keys == {
        "contract_version",
        "kind",
        "status",
        "job_id",
        "job",
        "job_state",
        "states",
        "terminal_states",
        "is_terminal",
        "awaiting_worker",
        "outcomes",
        "refusal",
        "scope",
        "provenance",
    }
    for answer in status_shapes:
        assert set(answer) == keys, answer["status"]
        assert answer["outcomes"] == list(JOB_STATUS_OUTCOMES)
        assert answer["provenance"]["worker_token_used"] is False
        assert answer["provenance"]["recalculation_performed"] is False
        assert answer["provenance"]["writes_performed"] == 0

    result_shapes = [
        _answer(_result(), _context(), {"job_id": durable["queued"]}),
        _answer(_result(jobs), _context(revision="x"), {"job_id": durable["queued"]}),
        _answer(_result(jobs), _context(), {"job_id": durable["queued"]}),
        _answer(_result(jobs), _context(), {"job_id": succeeded}),
        _answer(_result(jobs), _context(), {"job_id": cancelled}),
        _answer(_result(jobs), _context(), {"job_id": "J-NOPE"}),
    ]
    assert set(result_shapes[0]) == keys | {"result", "no_result_yet", "waiting"}
    for answer in result_shapes:
        assert set(answer) == set(result_shapes[0]), answer["status"]
        assert answer["outcomes"] == list(JOB_RESULT_OUTCOMES)
        assert answer["status"] in JOB_RESULT_OUTCOMES, answer["status"]
        # A reader is never left to infer the outcome from an empty block: either the state is
        # named, or the refusal names why it is not.
        assert answer["job_state"] is not None or answer["refusal"] is not None
    # The two ids answer in different vocabularies on purpose, and neither carries the other's
    # result block.
    assert "result" not in keys
    assert set(status_shapes[0]) & {"waiting", "no_result_yet"} == set()


def test_the_state_vocabulary_is_the_engines_and_not_a_table_this_module_invented() -> None:
    assert sorted(JOB_TERMINAL_STATES) == sorted(state.value for state in TERMINAL_JOB_STATES)
    assert len(JOB_TERMINAL_STATES) == len(TERMINAL_JOB_STATES)
    assert list(CALCULATE_JOB_STATES) == [state.value for state in SchedulingJobState]
    assert {
        state.value for state in SchedulingJobState if state.value not in JOB_TERMINAL_STATES
    } == set(JOB_AWAITING_WORKER_STATES)
    # Every state the register can hold is classified exactly once by the two reads.
    for state in CALCULATE_JOB_STATES:
        assert (state in JOB_TERMINAL_STATES) != (state in JOB_AWAITING_WORKER_STATES), state


def test_the_family_builder_and_the_two_builders_mount_the_same_pair() -> None:
    holder = SchedulingJobApiHolder()
    from_holder = (
        build_schedule_job_status_tool(
            deps=ScheduleJobReadDependencies(holder=holder),
            idempotency_store=None,  # type: ignore[arg-type]
            transaction_manager=None,  # type: ignore[arg-type]
        ),
        build_schedule_job_result_tool(
            deps=ScheduleJobReadDependencies(holder=holder),
            idempotency_store=None,  # type: ignore[arg-type]
            transaction_manager=None,  # type: ignore[arg-type]
        ),
    )
    assert [tool.tool_name for tool in from_holder] == [
        tool.tool_name for tool in _tools(holder=holder)
    ] == list(SCHEDULE_JOB_READ_TOOL_NAMES)
