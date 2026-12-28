"""Schedule comparison reads as an assistant capability, over the Comparisons window's service.

Help G57535-02 puts two answers in front of an engineer before a reflection can change
anything: the Activities Window's comparison column ("Compare projects against each other or
against their baselines in an additional activities column", corpus index 738, printed "Page 2
of 79") and the *Preview Changes to Project* dialog's field list -- *Group Changes by*, the four
*Status* values, *Field*, *Value before merging* and *Value after merging* (corpus indices 633
and 634, printed pp.112-113 of 187). Both are views of one object, and that object already
exists in the product: :class:`construction_pm.comparisons_api.ComparisonsService`, the service
the browser's ``/api/projects/<id>/p6/comparisons`` routes answer from. This module gives the
assistant the same answers through the same instance, so "what moved between this project and
its reflection" is read from the product rather than re-derived by a model.

One canonical object, four reads, no second engine:

* :meth:`~construction_pm.comparisons_api.ComparisonsService.view` -- the grid as it stands
  right now, ``persist=False``, so asking the question banks nothing.
* :meth:`~construction_pm.comparisons_api.ComparisonsService.latest` -- the last *recorded* run
  reopened, which is CMP-01 §167's rule against silently recomputing evidence.
* :meth:`~construction_pm.comparisons_api.ComparisonsService.history` -- the stored run rows a
  picker lists, identity and hash without payload bodies.
* :meth:`~construction_pm.comparisons_api.ComparisonsService.open_run` -- one stored run,
  payload included, addressed by the id the merge step uses.

What this family deliberately does not do. It never records a run
(:meth:`~construction_pm.comparisons_api.ComparisonsService.record` is a write with an audit
row and belongs to a write id), never mutates one (``COMPARISONS_IMMUTABLE``) and never applies
one (``COMPARISONS_APPLY_ELSEWHERE`` names the scenario line's merge route as the only applier).
A run is evidence, so a tool that could edit it would be a weaker copy of the merge path.

The name is the reconciled one. #2125 §B asks for both "schedule calculate/read/compare" and
"scenario create/edit/run/compare" against this engine, and the subject of every answer here is
schedule content: :data:`construction_pm.scenario_diff.COMPARED_DOMAINS` is the project row, the
WBS, milestones, activities and relationships, while costs, resources, calendars, constraints and
documents are in :data:`~construction_pm.scenario_diff.NOT_COMPARED_DOMAINS` and are reported as
not compared rather than silently absent. ``scenario.compare`` was the rejected alternative:
the reflection's own identity, link and merge journal are already served by
``scenario.read_reflection``, and one more id over the same link would split the vocabulary
without adding a read.

Scope is the conservative rule the reflection read already uses: the turn answers for the
project it is bound to, and the engine's own ``result.sources.reference`` -- not a link this
module re-reads -- is what proves the reflection belongs to it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)

if TYPE_CHECKING:
    from .comparisons_api import ComparisonsService
    from .scheduling_job_api import SchedulingJobAPI, SchedulingJobAPIError, SchedulingJobScope

SCHEDULE_COMPARE_TOOL_NAMES = ("schedule.compare",)
SCHEDULE_COMPARE_CONTRACT_VERSION = "ai-schedule-compare.v1"

#: The four reads, in the order the window offers them: look, reopen, list, open one.
COMPARE_MODES = ("current", "latest", "history", "run")

#: Prompt-size bound, the same reasoning as the reflection read's row cap: an unbounded
#: difference list is an answer the model cannot carry, and the window paginates it.
MAX_DIFFERENCE_ROWS = 40
MAX_RUN_ROWS = 20

#: Fields that would turn this read into the write the service keeps apart. A caller
#: asking for one is refused by name, never quietly served the read instead.
_WRITE_SHAPED_WORDS = (
    "record",
    "save",
    "persist",
    "apply",
    "merge",
    "delete",
    "update",
    "edit",
    "write",
)


@dataclass(frozen=True)
class ScheduleCompareDependencies:
    """The composed Comparisons-window service -- the object the routes answer from.

    Passed as the one service the window uses, not rebuilt here: two instances would be
    two authorities over one set of stored runs, which is why the composition helper
    :func:`construction_pm.http.production_composition.compose_comparisons_service` serves
    both the routes and this family from a single construction.
    """

    comparisons: "ComparisonsService"


def _identifier(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    return value.strip()


def _session_id(
    context: AIActionRuntimeContext,
    *,
    code: str = "AI_ACTION_SCHEDULE_COMPARE_SESSION_REQUIRED",
) -> str:
    session_id = getattr(context, "session_id", None)
    if not isinstance(session_id, str) or not session_id.strip():
        raise AIActionRuntimeError(code)
    return session_id.strip()


def _checked_execution(
    proposal: AIActionProposal,
    context: AIActionRuntimeContext,
    *,
    code: str = "AI_ACTION_SCHEDULE_COMPARE_SCOPE_MISMATCH",
) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError(code)


def _refuse_write_shaped_fields(extra: list[str]) -> None:
    """A caller asking this tool to record or apply a comparison is refused, not ignored."""

    write_shaped = [
        name
        for name in extra
        if any(word in name.lower() for word in _WRITE_SHAPED_WORDS)
    ]
    if write_shaped:
        raise AIActionRuntimeError(
            "AI_ACTION_SCHEDULE_COMPARE_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError("AI_ACTION_SCHEDULE_COMPARE_PAYLOAD_INVALID:" + ",".join(extra))


def _envelope(
    deps: ScheduleCompareDependencies,
    context: AIActionRuntimeContext,
    *,
    mode: str,
    target: str,
) -> dict[str, Any]:
    """The frame every answer carries, so a comparison is attributable to one session."""

    return {
        "contract_version": SCHEDULE_COMPARE_CONTRACT_VERSION,
        "kind": "schedule_compare",
        "status": "read",
        "mode": mode,
        "scope": {"tenant_id": context.tenant_id, "project_id": context.project_id},
        "reflection_project_id": target or None,
        "summary": None,
        "differences": [],
        "row_count_total": None,
        "runs": [],
        "run": None,
        "coverage": None,
        "truncated": False,
        "persisted": False,
        "run_id": None,
        "refusal": None,
        "provenance": {
            "services": {
                "comparisons": type(deps.comparisons).__name__,
            },
            "actor_id": context.subject_id,
            "session_id": _session_id(context),
            "caller_project_revision_id": context.project_revision_id,
            # Stated, because the honest difference between mode=current and mode=latest is
            # exactly this: one observes, the other reopens a stored observation.
            "run_recorded": mode != "current",
            "comparison_recomputed": mode == "current",
            "merge_attempted": False,
            "writes_performed": 0,
            "help_contract": (
                "G57535-02 corpus 738 (Activities Window comparison column) + corpus "
                "633-634 (Preview Changes to Project field list)"
            ),
        },
    }


def _refused(
    envelope: dict[str, Any], category: str, code: str, message: str, *, retryable: bool
) -> dict[str, Any]:
    envelope["status"] = "refused"
    envelope["refusal"] = {
        "category": category,
        "code": code,
        "message": message,
        "retryable": retryable,
    }
    return envelope


def _vocabularies(deps: ScheduleCompareDependencies) -> dict[str, Any]:
    """The engine's own constants, read from the service so this module states no table.

    The catalogue is what lets the answer name the four status values and the domains it
    did *not* compare, instead of leaving a reader to infer absence from an empty list.
    """

    catalogue = deps.comparisons.catalogue()
    return {
        "group_by_modes": list(catalogue.get("group_by_modes") or ()),
        "statuses": [str(row.get("value")) for row in catalogue.get("statuses") or ()],
        "compared_domains": list(catalogue.get("compared_domains") or ()),
        "not_compared_domains": dict(catalogue.get("not_compared_domains") or {}),
        "history_limit_default": catalogue.get("history_limit_default"),
        "history_limit_max": catalogue.get("history_limit_max"),
        "run_mutable": catalogue.get("run_mutable"),
        "apply_available_here": catalogue.get("apply_available_here"),
    }


def _carry_result(envelope: dict[str, Any], result: Mapping[str, Any]) -> None:
    """Copy the engine's answer across, bounded, and keep its coverage block visible."""

    rows = [row for row in (result.get("differences") or ()) if isinstance(row, Mapping)]
    envelope["summary"] = dict(result.get("summary") or {})
    envelope["differences"] = [dict(row) for row in rows[:MAX_DIFFERENCE_ROWS]]
    envelope["truncated"] = len(rows) > MAX_DIFFERENCE_ROWS
    envelope["row_count_total"] = len(rows)
    envelope["coverage"] = {
        "compared_domains": list(result.get("coverage", {}).get("compared_domains") or ()),
        "incomparable": list(result.get("coverage", {}).get("incomparable") or ()),
        "not_compared": dict(result.get("coverage", {}).get("not_compared") or {}),
    }
    envelope["provenance"]["captured_at"] = str(
        (result.get("provenance") or {}).get("captured_at") or ""
    ) or None
    envelope["provenance"]["source_moved_after_reflection"] = (
        result.get("provenance") or {}
    ).get("source_moved_after_reflection")


def _assert_source_link(
    envelope: dict[str, Any], result: Mapping[str, Any], context: AIActionRuntimeContext
) -> None:
    """Refuse a reflection whose reference side is not this turn's project.

    The proof is the engine's own ``sources.reference`` side, which it read through the
    lifecycle service under the caller's session -- not a link this module looked up again.
    """

    sources = result.get("sources") if isinstance(result, Mapping) else None
    reference = (sources or {}).get("reference") if isinstance(sources, Mapping) else None
    if not isinstance(reference, Mapping) or not reference.get("project_id"):
        raise AIActionRuntimeError("AI_ACTION_SCHEDULE_COMPARE_SHAPE_UNKNOWN")
    if str(reference.get("project_id")) != context.project_id or (
        reference.get("tenant_id") and str(reference.get("tenant_id")) != context.tenant_id
    ):
        # Named rather than hidden: the caller can re-ask in the project that owns it.
        raise AIActionRuntimeError(
            "AI_ACTION_SCHEDULE_COMPARE_SOURCE_OUTSIDE_SCOPE:"
            + str(reference.get("project_id"))
        )


def build_schedule_compare_tool(
    *,
    deps: ScheduleCompareDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the schedule difference between the current project and one of its reflections."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_COMPARE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"mode", "reflection_project_id", "group_by", "run_id"})
        if extra:
            _refuse_write_shaped_fields(extra)
        validated: dict[str, object] = {}
        mode = payload.get("mode")
        if mode is None:
            mode = "current"
        mode = _identifier(mode, "AI_ACTION_SCHEDULE_COMPARE_MODE_INVALID")
        if mode not in COMPARE_MODES:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_COMPARE_MODE_INVALID:" + mode)
        validated["mode"] = mode
        if payload.get("reflection_project_id") is not None:
            validated["reflection_project_id"] = _identifier(
                payload["reflection_project_id"],
                "AI_ACTION_SCHEDULE_COMPARE_TARGET_INVALID",
            )
        if payload.get("run_id") is not None:
            validated["run_id"] = _identifier(
                payload["run_id"], "AI_ACTION_SCHEDULE_COMPARE_RUN_ID_INVALID"
            )
        if mode == "run" and "run_id" not in validated:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_COMPARE_RUN_ID_REQUIRED")
        if mode != "run" and "run_id" in validated:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_COMPARE_RUN_ID_NOT_APPLICABLE")
        if payload.get("group_by") is not None:
            group_by = _identifier(
                payload["group_by"], "AI_ACTION_SCHEDULE_COMPARE_GROUP_BY_INVALID"
            )
            allowed = _vocabularies(deps)["group_by_modes"]
            if group_by not in allowed:
                raise AIActionRuntimeError(
                    "AI_ACTION_SCHEDULE_COMPARE_GROUP_BY_INVALID:" + group_by
                )
            if mode not in ("current", "latest"):
                # ``latest``/``history``/``run`` answer from a stored payload whose grouping
                # is part of its identity; re-grouping one would be a different run.
                raise AIActionRuntimeError(
                    "AI_ACTION_SCHEDULE_COMPARE_GROUP_BY_NOT_APPLICABLE:" + mode
                )
            validated["group_by"] = group_by
        if "reflection_project_id" not in validated:
            # Every mode is keyed by the reflection: the window's own ``history`` and
            # ``open_run`` take the reflection id, so a call that names none cannot be served
            # by widening to "all runs of this source" -- that answer does not exist in the
            # engine. Free-text targets are never guessed either: the reflections of this
            # project are a call away through ``scenario.read_reflection``, and naming one is
            # the caller's.
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_COMPARE_TARGET_REQUIRED")
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        context.validate()
        # A read still needs the session the canonical services authorize with; without it
        # every read below would be an unscoped store lookup.
        _session_id(context)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context)
        session_id = _session_id(context)
        mode = str(payload["mode"])
        target = str(payload.get("reflection_project_id") or "").strip()
        group_by = payload.get("group_by")
        comparisons = deps.comparisons
        # Imported at call time, not at module scope: ``comparisons_api`` resolves the
        # scenario engine through ``construction_pm.preview.storage``, whose package
        # ``__init__`` imports that runtime, which imports this registry -- the same seam
        # reason ``preview/runtime.py`` and ``ai_action_scenario_read_tools`` give for the
        # lazy scenario import. Only the exception type is needed to read a refusal.
        from .comparisons_api import ComparisonsError

        envelope = _envelope(deps, context, mode=mode, target=target)
        envelope["vocabularies"] = _vocabularies(deps)

        def answer(call: Any) -> Mapping[str, object]:
            try:
                return call()
            except ComparisonsError as exc:
                code = str(getattr(exc, "code", exc))
                category = {
                    "COMPARISONS_IMMUTABLE": "state",
                    "COMPARISONS_APPLY_ELSEWHERE": "capability",
                    "COMPARISONS_LIMIT": "payload",
                    "COMPARISONS_SHAPE_UNKNOWN": "state",
                }.get(code, "scope" if "SCOPE" in code else "state")
                return _refused(
                    envelope,
                    category,
                    code,
                    str(exc),
                    # ``COMPARISONS_RUN_NOT_FOUND`` is the window's one answer with a real retry,
                    # and only in mode=latest: there it means "nothing has been recorded yet",
                    # which a recorded run does change. The same code from mode=run names an id
                    # that will never exist, so the mode is what tells the two apart. Measured:
                    # no refusal in comparisons_api carries a 429, so nothing here is a
                    # "try again later".
                    retryable=code == "COMPARISONS_RUN_NOT_FOUND" and mode == "latest",
                )

        if mode == "history":
            rows = answer(
                lambda: comparisons.history(
                    tenant_id=context.tenant_id, project_id=target
                )
            )
            if envelope["status"] == "refused":
                return rows
            # Every row a picker lists is a stored run, so this answer observes evidence rather
            # than recomputing it -- the same distinction mode=current cannot claim.
            envelope["persisted"] = True
            runs = [row for row in (rows.get("runs") or ()) if isinstance(row, Mapping)]
            envelope["contract_version"] = rows.get(
                "contract_version", envelope["contract_version"]
            )
            envelope["runs"] = [dict(row) for row in runs[:MAX_RUN_ROWS]]
            envelope["truncated"] = len(runs) > MAX_RUN_ROWS or bool(rows.get("count") != len(runs))
            envelope["summary"] = {
                "returned": len(envelope["runs"]),
                "total_recorded": rows.get("total_recorded"),
                "limit": rows.get("limit"),
            }
            envelope["provenance"]["payload_bodies_included"] = False
            return envelope

        if mode == "run":
            run_id = _identifier(payload["run_id"], "AI_ACTION_SCHEDULE_COMPARE_RUN_ID_INVALID")
            envelope["run_id"] = run_id
            rows = answer(
                lambda: comparisons.open_run(
                    tenant_id=context.tenant_id, project_id=target, run_id=run_id
                )
            )
            if envelope["status"] == "refused":
                return rows
        elif mode == "latest":
            rows = answer(
                lambda: comparisons.latest(
                    session_id=session_id,
                    project_id=target,
                    tenant_id=context.tenant_id,
                    actor_user_id=context.subject_id,
                )
            )
            if envelope["status"] == "refused":
                return rows
        else:
            rows = answer(
                lambda: comparisons.view(
                    session_id=session_id,
                    project_id=target,
                    tenant_id=context.tenant_id,
                    actor_user_id=context.subject_id,
                    **({"group_by": str(group_by)} if group_by is not None else {}),
                )
            )
            if envelope["status"] == "refused":
                return rows

        result = rows.get("result")
        if not isinstance(result, Mapping):
            # Refused rather than raised: the family's rule is that every call returns a
            # parseable envelope that names its own code, and a service that answered without a
            # difference block is the window's shape, not the caller's payload.
            return _refused(
                envelope,
                "state",
                "AI_ACTION_SCHEDULE_COMPARE_SHAPE_UNKNOWN",
                str(rows.get("kind") or "no result block"),
                retryable=False,
            )
        try:
            _assert_source_link(envelope, result, context)
        except AIActionRuntimeError as exc:
            # The code stays a code and the foreign id becomes the message, so a reader can
            # match the refusal to this table and still see which project to re-ask in.
            code, _, subject = str(exc).partition(":")
            return _refused(envelope, "scope", code, subject or code, retryable=False)
        envelope["contract_version"] = rows.get(
            "contract_version", envelope["contract_version"]
        )
        envelope["run"] = dict(rows.get("run") or {})
        envelope["persisted"] = bool(rows.get("persisted"))
        _carry_result(envelope, result)
        return envelope

    return AIActionToolDefinition(
        tool_name="schedule.compare",
        action="read",
        resource_domain="schedule",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Compare a project's schedule with one of its reflections and answer with the "
            "difference rows the Comparisons window shows: added, updated, not-in-reflection "
            "and duplicate rows over the project, WBS, milestones, activities and "
            "relationships. Modes: current (look now, banks nothing), latest (reopen the "
            "recorded run), history (list recorded runs), run (one stored run by id). Costs, "
            "resources, calendars, constraints and documents are named as not compared. "
            "Nothing is recorded, edited or applied."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "mode": {"type": "string", "enum": list(COMPARE_MODES)},
                "reflection_project_id": {"type": "string", "minLength": 1},
                "group_by": {"type": "string", "minLength": 1},
                "run_id": {"type": "string", "minLength": 1},
            },
            # Every read in the family is keyed by the reflection, so the id is the one field
            # a caller must name; ``run_id`` becomes required inside mode=run, which a JSON
            # schema of this shape cannot express and ``validate_payload`` enforces.
            "required": ["reflection_project_id"],
        },
    )


# ---------------------------------------------------------------------------
# schedule.calculate -- the write half, over the durable scheduling-job API
# ---------------------------------------------------------------------------

SCHEDULE_CALCULATE_TOOL_NAMES = ("schedule.calculate",)
SCHEDULE_CALCULATE_CONTRACT_VERSION = "ai-schedule-calculate.v1"

#: The five states :class:`construction_pm.scheduling_job_lifecycle.SchedulingJobState` reports.
#: Named here because the answer must distinguish "queued behind a worker" from "finished": an
#: assistant that calls a QUEUED run a done calculation is the failure mode this id is judged on.
CALCULATE_JOB_STATES = ("QUEUED", "LEASED", "SUCCEEDED", "FAILED", "CANCELLED")

#: What the *call* achieved, as distinct from what the register holds: the durable path is
#: asynchronous, so the two answers can never be collapsed into one word.
CALCULATE_OUTCOMES = ("queued", "deduplicated", "refused")

#: Fields a caller might try to send that the durable run derives for itself. Each is refused by
#: name rather than dropped: a quietly ignored ``project_id`` reads as a successful run on the
#: wrong project, which is the one answer this family must never produce.
_CALCULATE_REFUSED_FIELDS = (
    "tenant_id",
    "project_id",
    "project_revision",
    "submitted_by",
    "user_id",
    "roles",
    "calculation_identity",
    "activity_count",
    "relationship_count",
    "engine_version",
    "worker_token",
    "token",
    "execution_mode",
    "contract_version",
    "force",
    "priority",
)

#: The engine's own codes, translated rather than swallowed. ``retryable`` is stated per code
#: because the honest difference between ``SUBMIT_CONTENTION`` (another claim on the same
#: fingerprint, which a later ask can win) and ``SNAPSHOT_NOT_FOUND`` (nothing to calculate on,
#: which no later ask changes) is exactly what a model needs to decide whether to ask again.
_CALCULATE_REFUSALS = {
    "SCHEDULING_JOB_SNAPSHOT_REQUIRED": ("payload", False),
    "SCHEDULING_JOB_ENGINE_VERSION_REQUIRED": ("payload", False),
    "SCHEDULING_JOB_ID_REQUIRED": ("payload", False),
    "SCHEDULING_JOB_PARAMETERS_INVALID": ("payload", False),
    "SCHEDULING_JOB_ACTIVITY_COUNT_INVALID": ("payload", False),
    "SCHEDULING_JOB_RELATIONSHIP_COUNT_INVALID": ("payload", False),
    "SCHEDULING_JOB_SNAPSHOT_NOT_FOUND": ("state", False),
    "SCHEDULING_JOB_SNAPSHOT_MISSING": ("state", False),
    "SCHEDULING_JOB_NOT_FOUND": ("state", False),
    "SCHEDULING_JOB_NOT_VISIBLE": ("state", False),
    "SCHEDULING_JOB_TERMINAL": ("state", False),
    "SCHEDULING_JOB_CANCELLED": ("state", False),
    "SCHEDULING_JOB_ATTEMPTS_EXHAUSTED": ("state", False),
    "SCHEDULING_JOB_SUBMIT_CONTENTION": ("state", True),
    "SCHEDULING_JOB_LEASE_CONTENTION": ("state", True),
    "SCHEDULING_JOB_LEASE_NOT_HELD": ("state", True),
    "SCHEDULING_JOB_CANCEL_CONTENTION": ("state", True),
    # Unreachable from this call site -- the tool sends no identity, no counts and no engine
    # version -- and still named, so a future caller that starts sending them meets a refusal
    # table instead of a silent pass-through.
    "SCHEDULING_JOB_CALCULATION_IDENTITY_MISMATCH": ("state", False),
    "SCHEDULING_JOB_CALCULATION_IDENTITY_REQUIRED": ("state", False),
    "SCHEDULING_JOB_WORKLOAD_MISMATCH": ("state", False),
    "SCHEDULING_JOB_PARAMETER_CONFLICT": ("state", False),
    "SCHEDULING_JOB_ENGINE_IDENTITY_MISMATCH": ("state", False),
    "SCHEDULING_JOB_RESULT_IDENTITY_MISMATCH": ("state", False),
}

#: The write half refuses with its own codes. A ``..._COMPARE_...`` code on a refusal that came
#: from the calculate tool would send a reader to the wrong contract, so the two shared guards
#: take the code as an argument instead of inheriting the read family's.
CALCULATE_SESSION_CODE = "AI_ACTION_SCHEDULE_CALCULATE_SESSION_REQUIRED"
CALCULATE_SCOPE_CODE = "AI_ACTION_SCHEDULE_CALCULATE_SCOPE_MISMATCH"


@dataclass
class SchedulingJobApiHolder:
    """The one seam between an app built later and a catalog built earlier.

    The deployed runtime composes the assistant's tool catalog before it composes the lifecycle
    WSGI app, and the durable-run object only exists inside that app -- it needs the provider the
    app builds with its leveling recorder and cost-input resolver, so recomposing one on this side
    would hand the assistant a *weaker* calculation authority than the operator's click. Instead
    :func:`construction_pm.http.production_composition.build_project_lifecycle_wsgi_app` hands the
    very instance it mounts on the routes back through ``scheduling_job_api_sink``, and this holder
    keeps it. ``adopt`` refuses a second, different object: two adoptions would mean two runners
    over one job register, which is the failure the holder exists to prevent.
    """

    jobs: "SchedulingJobAPI | None" = None

    def adopt(self, api: "SchedulingJobAPI | None") -> None:
        if self.jobs is not None and api is not None and self.jobs is not api:
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_CALCULATE_SECOND_AUTHORITY")
        if api is not None:
            self.jobs = api


@dataclass(frozen=True)
class ScheduleCalculateDependencies:
    """The holder the routes fill. Not a second :class:`SchedulingJobAPI`."""

    holder: SchedulingJobApiHolder


def _calculate_envelope(
    deps: ScheduleCalculateDependencies,
    context: AIActionRuntimeContext,
    *,
    snapshot_id: str,
) -> dict[str, Any]:
    """The frame every answer carries, so a run is attributable to one bound proposal."""

    jobs = deps.holder.jobs
    return {
        "contract_version": SCHEDULE_CALCULATE_CONTRACT_VERSION,
        "kind": "schedule_calculate",
        "status": "refused",
        "snapshot_id": snapshot_id or None,
        "job": None,
        "read_back": None,
        "scope": {
            "tenant_id": context.tenant_id,
            "project_id": context.project_id,
            "project_revision_id": context.project_revision_id,
        },
        "job_state": None,
        "states": list(CALCULATE_JOB_STATES),
        # The three outcomes this call can produce, named in the answer for the same reason the
        # five register states are: a reader must be able to tell a queueing refusal from a
        # finished calculation without knowing the vocabulary in advance.
        "outcomes": list(CALCULATE_OUTCOMES),
        "refusal": None,
        "provenance": {
            "service": type(jobs).__name__ if jobs is not None else None,
            "service_contract": None,
            "actor_id": context.subject_id,
            "session_id": _session_id(context, code=CALCULATE_SESSION_CODE),
            "caller_project_revision_id": context.project_revision_id,
            # Stated because they are the three ways this write could be a lie: a run submitted
            # with a worker token, which would skip both the queue and the approval; a
            # recomputation claimed while the row only queued; and a run queued on an object the
            # routes do not answer from. ``authority_mount`` names the seam that filled the holder.
            "worker_token_used": False,
            "recalculation_performed": False,
            "authority_mount": None,
            "calculation_identity_source": "snapshot",
            "writes_performed": 0,
            "help_contract": (
                "ENGINEERING_AI_WORKBENCH_HELP_MATRIX row 'Scenario / Controls' (run, recalculate)"
                " -- project write"
            ),
        },
    }


def build_schedule_calculate_tool(
    *,
    deps: ScheduleCalculateDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Submit a durable recalculation of a published snapshot through the product's own job API."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_CALCULATE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"snapshot_id"})
        if extra:
            refused = [key for key in extra if key in _CALCULATE_REFUSED_FIELDS]
            if refused:
                raise AIActionRuntimeError(
                    "AI_ACTION_SCHEDULE_CALCULATE_FIELD_NOT_AUTHORITY:" + ",".join(refused)
                )
            raise AIActionRuntimeError(
                "AI_ACTION_SCHEDULE_CALCULATE_FIELD_UNKNOWN:" + ",".join(extra)
            )
        # One code for "absent" and "blank": a caller that sends ``{"snapshot_id": "  "}`` is
        # asking for a calculation with no named input, which is the same refusal.
        snapshot_id = _identifier(
            payload.get("snapshot_id"), "AI_ACTION_SCHEDULE_CALCULATE_SNAPSHOT_REQUIRED"
        )
        return {"snapshot_id": snapshot_id}

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        context.validate()
        # The run is submitted under the authenticated user's own scope, so a turn with no
        # session has nothing to submit with; it is refused here rather than at the store.
        _session_id(context, code=CALCULATE_SESSION_CODE)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context, code=CALCULATE_SCOPE_CODE)
        snapshot_id = str(payload["snapshot_id"])
        envelope = _calculate_envelope(deps, context, snapshot_id=snapshot_id)
        jobs = deps.holder.jobs
        if jobs is None:
            # Reachable: an assistant composed without a durable-run deployment. The answer names
            # the missing mount instead of queueing a run no worker will ever claim.
            return _refused(
                envelope,
                "capability",
                "AI_ACTION_SCHEDULE_CALCULATE_NOT_MOUNTED",
                "no durable scheduling run is composed on this deployment",
                retryable=False,
            )
        from .scheduling_job_api import SchedulingJobAPIError, SchedulingJobScope

        # ``project_revision`` must be the *number* the routes hand the register, for two reasons of
        # different loudness. The loud one: the snapshot bind builds a ``BackendScope`` from it,
        # which refuses anything but an int (backend_p0/models.py:32-33). The quiet one, and the reason
        # a careless fix would survive: the assistant's context carries ``str(context.revision)``
        # (project_lifecycle_routes.py:11131 on the turn door, :11319 on the execute door) and the single-flight fingerprint hashes the revision,
        # so a string would queue a run the operator's own click does not recognise as the same
        # calculation -- a schedule calculated twice, reported as one.
        revision_text = str(context.project_revision_id).strip()
        if not revision_text.isdigit():
            return _refused(
                envelope,
                "scope",
                "AI_ACTION_SCHEDULE_CALCULATE_REVISION_INVALID",
                f"the session revision {revision_text!r} is not a number, so the durable register "
                "cannot be addressed with the operator's own scope",
                retryable=False,
            )
        scope = SchedulingJobScope(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            project_revision=int(revision_text),
            user_id=context.subject_id,
            roles=frozenset(context.roles),
        )
        try:
            # The engine's own ``request_fingerprint`` -- tenant, project, revision, snapshot,
            # engine version, calculation identity -- is the dedup authority, so this call passes
            # no idempotency key of its own: two notions of "the same run" would disagree about
            # whether a calculation is already in flight, which is the single claim the durable
            # register exists to make.
            view = jobs.submit(scope, snapshot_id=snapshot_id)
        except SchedulingJobAPIError as exc:
            category, retryable = _CALCULATE_REFUSALS.get(
                str(getattr(exc, "code", exc)), ("state", False)
            )
            return _refused(
                envelope, category, str(getattr(exc, "code", exc)), str(exc), retryable=retryable
            )
        view_dict = json.loads(json.dumps(view.as_dict(), default=str))
        envelope["job"] = view_dict
        envelope["job_state"] = view_dict.get("state")
        envelope["status"] = "queued" if not view_dict.get("deduplicated") else "deduplicated"
        envelope["provenance"]["engine_version"] = view_dict.get("engine_version")
        envelope["provenance"]["deduplicated"] = bool(view_dict.get("deduplicated"))
        envelope["provenance"]["writes_performed"] = 0 if view_dict.get("deduplicated") else 1
        envelope["provenance"]["service_contract"] = view_dict.get("contract_version")
        envelope["provenance"]["authority_mount"] = "scheduling_job_api_sink"
        try:
            stored = jobs.status(scope, str(view_dict["job_id"]))
        except SchedulingJobAPIError as exc:
            # The write landed; only its proof is unavailable. That is stated, not hidden, and the
            # answer keeps ``writes_performed`` at one so a reader cannot mistake it for a refusal.
            category, retryable = _CALCULATE_REFUSALS.get(
                str(getattr(exc, "code", exc)), ("state", False)
            )
            return _refused(
                envelope,
                category,
                str(getattr(exc, "code", exc)),
                str(exc),
                retryable=retryable,
            )
        read_back = json.loads(json.dumps(stored.as_dict(), default=str))
        envelope["read_back"] = read_back
        envelope["job_state"] = read_back.get("state")
        # ``recalculation_performed`` is true only when the register itself says the run finished:
        # an inline deployment can be SUCCEEDED on arrival, a threaded one is QUEUED here and the
        # worker decides later. Nothing in this module runs the engine.
        envelope["provenance"]["recalculation_performed"] = read_back.get("state") == "SUCCEEDED"
        # ``status`` stays what the submission decided, because the read-back can only confirm or
        # move the job: a QUEUED run that this answer called "submitted" would read as done to a
        # model that never looks at ``job_state``. The five register states travel separately, on
        # purpose, and ``read_back`` is the proof the row was actually fetched.
        return envelope

    return AIActionToolDefinition(
        tool_name="schedule.calculate",
        action="create",
        resource_domain="schedule",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Submit a durable recalculation of a published schedule snapshot through the same "
            "job API the operator's recalculation route uses. The snapshot is named; its "
            "calculation identity, workload counts, engine version and scope come from the "
            "product, not the caller. The write waits for human approval, and the stored job row "
            "is read back. Queued is not finished: the answer states which of the five states the "
            "register holds. Nothing is cancelled, ticked or worker-authenticated."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "snapshot_id": {"type": "string", "minLength": 1},
            },
            # One field, because everything else the run needs is a fact the snapshot already
            # carries and a caller-supplied copy of it would be a second authority.
            "required": ["snapshot_id"],
        },
    )


# ---------------------------------------------------------------------------
# schedule.job_status / schedule.job_result -- the two reads of a durable run
# ---------------------------------------------------------------------------

SCHEDULE_JOB_STATUS_TOOL_NAME = "schedule.job_status"
SCHEDULE_JOB_RESULT_TOOL_NAME = "schedule.job_result"
SCHEDULE_JOB_READ_TOOL_NAMES = (
    SCHEDULE_JOB_STATUS_TOOL_NAME,
    SCHEDULE_JOB_RESULT_TOOL_NAME,
)
SCHEDULE_JOB_STATUS_CONTRACT_VERSION = "ai-schedule-job-status.v1"
SCHEDULE_JOB_RESULT_CONTRACT_VERSION = "ai-schedule-job-result.v1"

#: The three states the register treats as final, taken from
#: :data:`construction_pm.scheduling_job_lifecycle.TERMINAL_JOB_STATES` and spelled here because
#: the answer must say *terminal*, not *succeeded*: a FAILED run is finished and has no result, and
#: an assistant that conflates the two reports a broken calculation as a scheduled one.
#: ``tests/test_ai_action_schedule_job_read_tools.py`` pins this tuple against the engine's own set.
JOB_TERMINAL_STATES = ("CANCELLED", "FAILED", "SUCCEEDED")

#: What the state answer is waiting on. ``QUEUED`` and ``LEASED`` are the only two, and they are
#: named apart from refusal because "a worker has not got to it yet" is retryable and
#: "there is no such run" is not.
JOB_AWAITING_WORKER_STATES = ("QUEUED", "LEASED")

#: What one status call can produce. Deliberately not the register's five states: ``observed`` is
#: a fact about this call, ``SUCCEEDED`` is a fact about the run, and collapsing them is how a
#: read starts pretending it calculated something.
JOB_STATUS_OUTCOMES = ("observed", "not_found", "refused")

#: What one result call can produce, over the same row. A run can be finished and still have no
#: result document, and a run can be perfectly healthy with no result *yet*; one word for both
#: would send a reader to cancel a calculation that was only queued.
JOB_RESULT_OUTCOMES = ("result", "pending", "unavailable", "not_found", "refused")

#: Bound on the result document this answer carries. The operator's
#: ``GET /api/v1/schedule/projects/<id>/jobs/<job_id>/result`` route serves the whole document to a
#: browser that renders it in a table; an assistant answer has no such renderer, and the schedule
#: family already bounds what a model must carry (``MAX_DIFFERENCE_ROWS``). Beyond the bound the
#: answer carries the document's *shape* -- key names and measured JSON sizes -- plus the stored
#: ``output_hash``, which covers content this answer does not repeat. Nothing is cut mid-document.
MAX_JOB_RESULT_PAYLOAD_BYTES = 20_000

#: The write family's refusals, plus the one code only a result read can meet. Among the codes a
#: read can actually reach, ``SCHEDULING_JOB_NOT_SUCCEEDED`` is the only retryable one: a queued run
#: *will* answer later, which is exactly the distinction a model needs before it decides to ask
#: again, cancel, or report a failure. The inherited retryable contention codes stay in the table
#: because a code this call site cannot reach should still translate, not pass through silently.
_JOB_READ_REFUSALS = {
    **_CALCULATE_REFUSALS,
    "SCHEDULING_JOB_NOT_SUCCEEDED": ("state", True),
}

#: Same discipline as ``_CALCULATE_REFUSED_FIELDS``: refused by name, never quietly dropped. The
#: inherited block already carries the scope the register derives and the worker's ``worker_token``
#: door; what is added here is what a caller reaches for when it wants this read to be something
#: else -- a wait, a tick, a by-snapshot lookup, a page of rows.
#: None of those exist here, and a silently ignored ``wait: true`` reads as "the calculation is
#: finished" to a model that asked a second later.
_JOB_READ_REFUSED_FIELDS = _CALCULATE_REFUSED_FIELDS + (
    "snapshot_id",
    "state",
    "job_state",
    "wait",
    "timeout",
    "poll",
    "until",
    "run_now",
    "tick",
    "worker",
    "attempt",
    "limit",
    "offset",
    "include_payload",
    "result",
)

JOB_READ_SESSION_CODE = "AI_ACTION_SCHEDULE_JOB_READ_SESSION_REQUIRED"
JOB_READ_SCOPE_CODE = "AI_ACTION_SCHEDULE_JOB_READ_SCOPE_MISMATCH"
JOB_READ_ID_CODE = "AI_ACTION_SCHEDULE_JOB_READ_ID_REQUIRED"
JOB_READ_NOT_MOUNTED_CODE = "AI_ACTION_SCHEDULE_JOB_READ_NOT_MOUNTED"
JOB_READ_REVISION_CODE = "AI_ACTION_SCHEDULE_JOB_READ_REVISION_INVALID"
#: Raised rather than answered when ``result_payload`` stops nesting the ``result`` block this
#: module copies across. Silence here would read as "the run produced nothing", which is a different
#: and much more confident claim than "this answer does not understand the register's shape".
JOB_READ_RESULT_SHAPE_CODE = "AI_ACTION_SCHEDULE_JOB_READ_RESULT_SHAPE_UNKNOWN"


@dataclass(frozen=True)
class ScheduleJobReadDependencies:
    """The same holder ``schedule.calculate`` reads, wrapped for the two reads.

    Not a second register: the registry builds this from ``schedule_calculate.holder``, so both
    names point at the one :class:`SchedulingJobApiHolder` whose ``adopt`` refuses a second
    authority. A read over a *different* holder could be answered from a register no worker claims,
    which is the failure the holder exists to prevent.
    """

    holder: SchedulingJobApiHolder


def _job_read_envelope(
    deps: ScheduleJobReadDependencies,
    context: AIActionRuntimeContext,
    *,
    kind: str,
    contract_version: str,
    job_id: str,
    outcomes: tuple[str, ...],
    with_result: bool,
) -> dict[str, Any]:
    """The frame both reads answer in, so a state is attributable to one bound session."""

    jobs = deps.holder.jobs
    envelope: dict[str, Any] = {
        "contract_version": contract_version,
        "kind": kind,
        "status": "refused",
        "job_id": job_id or None,
        "job": None,
        "job_state": None,
        "states": list(CALCULATE_JOB_STATES),
        "terminal_states": list(JOB_TERMINAL_STATES),
        "is_terminal": None,
        # Two questions a reader actually asks about a durable run, answered without making it
        # re-derive the vocabulary: is this row finished, and can it still move?
        "awaiting_worker": None,
        "outcomes": list(outcomes),
        "refusal": None,
        "scope": {
            "tenant_id": context.tenant_id,
            "project_id": context.project_id,
            "project_revision_id": context.project_revision_id,
        },
        "provenance": {
            "service": type(jobs).__name__ if jobs is not None else None,
            "service_contract": None,
            "actor_id": context.subject_id,
            "session_id": _session_id(context, code=JOB_READ_SESSION_CODE),
            "caller_project_revision_id": context.project_revision_id,
            # Stated because they are the three ways a read can be a lie: calculating the run in
            # order to have an answer, going through the worker's token door, and writing anything
            # while looking. ``authority_mount`` names the seam that filled the holder.
            "recalculation_performed": False,
            "worker_token_used": False,
            "writes_performed": 0,
            "authority_mount": None,
            "help_contract": (
                "ENGINEERING_AI_WORKBENCH_HELP_MATRIX row 'Scenario / Controls' (run, recalculate)"
                " -- project read of the same register"
            ),
        },
    }
    if with_result:
        envelope["result"] = None
        # ``no_result_yet`` is the difference between "this run has no answer" and "this run has no
        # answer for you *now*", and the register cannot say it: the engine raises one code for
        # every non-succeeded state.
        envelope["no_result_yet"] = None
        envelope["waiting"] = None
    return envelope


@dataclass(frozen=True)
class _JobReadDoor:
    """The held register and the operator-shaped scope both reads address it with.

    One object instead of two returns, because the pair is indivisible: a scope without the
    register's own object would be a second authority, and a register without a scope has no
    tenant, project or user to be visible inside.
    """

    jobs: "SchedulingJobAPI"
    scope: "SchedulingJobScope"


def _job_read_guard(
    deps: ScheduleJobReadDependencies,
    envelope: dict[str, Any],
    context: AIActionRuntimeContext,
) -> tuple[_JobReadDoor | None, dict[str, Any] | None]:
    """What both reads clear before the register is addressed, in one place.

    Returns the door and no answer, or no door and the refusal to return. The revision rule is
    the write half's (:data:`JOB_READ_REVISION_CODE`): ``SchedulingJobScope.project_revision`` is
    the number the operator's routes build their scope from, and a read that could not state it
    would be reporting a scope the product does not have.
    """

    jobs = deps.holder.jobs
    if jobs is None:
        # Reachable: the preview and the connector hand no job repository, so no register exists
        # to adopt. Those surfaces advertise no id at all; this branch is an assistant composed on
        # a deployment whose lifecycle app never mounted.
        return None, _refused(
            envelope,
            "capability",
            JOB_READ_NOT_MOUNTED_CODE,
            "no durable scheduling run is composed on this deployment",
            retryable=False,
        )
    from .scheduling_job_api import SchedulingJobScope

    revision_text = str(context.project_revision_id).strip()
    if not revision_text.isdigit():
        return None, _refused(
            envelope,
            "scope",
            JOB_READ_REVISION_CODE,
            f"the session revision {revision_text!r} is not a number, so the register cannot be "
            "addressed with the operator's own scope",
            retryable=False,
        )
    return (
        _JobReadDoor(
            jobs=jobs,
            scope=SchedulingJobScope(
                tenant_id=context.tenant_id,
                project_id=context.project_id,
                project_revision=int(revision_text),
                user_id=context.subject_id,
                roles=frozenset(context.roles),
            ),
        ),
        None,
    )


def _job_read_carried(envelope: dict[str, Any], view_dict: Mapping[str, Any]) -> None:
    """Copy one register answer across and derive the two facts a reader needs from its state."""

    envelope["job"] = view_dict
    state = view_dict.get("state")
    envelope["job_state"] = state
    envelope["is_terminal"] = state in JOB_TERMINAL_STATES
    envelope["awaiting_worker"] = state in JOB_AWAITING_WORKER_STATES
    envelope["provenance"]["service_contract"] = view_dict.get("contract_version")
    envelope["provenance"]["authority_mount"] = "scheduling_job_api_sink"


def _job_result_document(envelope: dict[str, Any], document: Mapping[str, Any]) -> None:
    """Carry the stored result the way the operator's route serves it, bounded and labelled.

    The register returns one flat document: the job's own fields plus a ``result`` block holding
    ``output_hash``, ``payload`` and ``persisted_at``. Under ``MAX_JOB_RESULT_PAYLOAD_BYTES`` the
    payload is repeated verbatim. Above it, nothing is carried: a document cut at a byte boundary
    is corrupt evidence, so the answer names the keys, measures each one, and points at the hash
    that covers what it left out.
    """

    result = document.get("result")
    if not isinstance(result, Mapping):
        # The register always nests a result block on this door; a document without one is a shape
        # this module cannot describe, so the caller meets a refusal rather than an empty answer.
        raise AIActionRuntimeError(JOB_READ_RESULT_SHAPE_CODE)
    payload = result.get("payload")
    carried = json.loads(json.dumps(payload, default=str)) if payload is not None else None
    mapping = carried if isinstance(carried, Mapping) else None
    size = len(json.dumps(carried, default=str, sort_keys=True)) if carried is not None else 0
    block: dict[str, Any] = {
        "output_hash": result.get("output_hash"),
        "persisted_at": result.get("persisted_at"),
        "payload": None,
        # Measured on the sorted JSON encoding, so the number the answer reports is the number a
        # reader can reproduce from the same document.
        "payload_bytes": size if carried is not None else None,
        "payload_shape": type(carried).__name__ if carried is not None else None,
        "payload_keys": sorted(str(key) for key in mapping) if mapping is not None else None,
        "payload_truncated": False,
    }
    if carried is not None and size <= MAX_JOB_RESULT_PAYLOAD_BYTES:
        block["payload"] = carried
    elif carried is not None:
        block["payload_truncated"] = True
        # Measured, not estimated: a reader deciding whether to fetch the document through the
        # window needs to know what it is declining, key by key.
        if mapping is not None:
            block["payload_key_bytes"] = {
                str(key): len(json.dumps(value, default=str, sort_keys=True))
                for key, value in sorted(mapping.items(), key=lambda item: str(item[0]))
            }
    envelope["result"] = {**block, "engine_contract": document.get("contract_version")}
    envelope["no_result_yet"] = False
    envelope["waiting"] = None
    envelope["provenance"]["payload_carried"] = block["payload"] is not None


def _job_read_failure(envelope: dict[str, Any], exc: "SchedulingJobAPIError") -> dict[str, Any]:
    """One engine refusal, translated through the shared table and never swallowed.

    ``not_found`` is split out from the generic refusal because it is the answer a caller most
    often misreads: the row is not this project's, and the register says so with the same word it
    uses for a row that never existed. Either way nothing was written and nothing was calculated.
    """

    code = str(getattr(exc, "code", exc))
    if code == "SCHEDULING_JOB_NOT_FOUND":
        envelope["status"] = "not_found"
        envelope["refusal"] = {
            "category": "state",
            "code": code,
            "message": str(exc),
            "retryable": False,
        }
        return envelope
    category, retryable = _JOB_READ_REFUSALS.get(code, ("state", False))
    return _refused(envelope, category, code, str(exc), retryable=retryable)


def build_schedule_job_status_tool(
    *,
    deps: ScheduleJobReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Ask the durable register what state one of *this project's* runs is in."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_JOB_READ_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"job_id"})
        if extra:
            refused = [key for key in extra if key in _JOB_READ_REFUSED_FIELDS]
            if refused:
                raise AIActionRuntimeError(
                    "AI_ACTION_SCHEDULE_JOB_READ_FIELD_NOT_AUTHORITY:" + ",".join(refused)
                )
            raise AIActionRuntimeError(
                "AI_ACTION_SCHEDULE_JOB_READ_FIELD_UNKNOWN:" + ",".join(extra)
            )
        return {
            "job_id": _identifier(payload.get("job_id"), JOB_READ_ID_CODE),
        }

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        context.validate()
        # The scope is what the register keys its visibility on, so a turn without a session has
        # no project to be inside of.
        _session_id(context, code=JOB_READ_SESSION_CODE)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context, code=JOB_READ_SCOPE_CODE)
        job_id = str(payload["job_id"])
        envelope = _job_read_envelope(
            deps,
            context,
            kind="schedule_job_status",
            contract_version=SCHEDULE_JOB_STATUS_CONTRACT_VERSION,
            job_id=job_id,
            outcomes=JOB_STATUS_OUTCOMES,
            with_result=False,
        )
        door, refusal = _job_read_guard(deps, envelope, context)
        if refusal is not None:
            return refusal
        from .scheduling_job_api import SchedulingJobAPIError

        try:
            # ``status`` is the same door ``GET /api/v1/schedule/projects/<id>/jobs/<job_id>``
            # answers from, including its visibility check: a row in another project is not found,
            # not described.
            view = door.jobs.status(door.scope, job_id)
        except SchedulingJobAPIError as exc:
            return _job_read_failure(envelope, exc)
        _job_read_carried(
            envelope, json.loads(json.dumps(view.as_dict(), default=str))
        )
        envelope["status"] = "observed"
        # ``status`` names what this call achieved and never the run's state, so a QUEUED row
        # cannot be read as a completed calculation by anything that only looks at the envelope.
        return envelope

    return AIActionToolDefinition(
        # Spelled as a literal rather than as ``SCHEDULE_JOB_STATUS_TOOL_NAME``, on the same
        # discipline every other id in this package follows: ``tools/assistant_audit_matrix.py``
        # accepts a deployed-only id only while a ``tool_name="<id>"`` declaration is greppable under
        # this package, and the family tests pin that the literal and the constant agree.
        tool_name="schedule.job_status",
        action="read",
        resource_domain="schedule",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the state of one durable scheduling run from the same job API the operator's "
            "schedule window uses, addressed by the job id ``schedule.calculate`` returned. The "
            "row is read inside the caller's own project and tenant; anything else is reported as "
            "not found. This call calculates nothing, queues nothing, ticks no worker and writes "
            "nothing: it states which of the five register states the row holds, whether that state "
            "is terminal, and whether a worker is still expected to move it."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {"job_id": {"type": "string", "minLength": 1}},
            # One field, because the run is addressed by its id: scope, roles and revision come
            # from the authenticated session, and a caller-supplied copy would be a second
            # authority over whose row this turn may read.
            "required": ["job_id"],
        },
    )


def build_schedule_job_result_tool(
    *,
    deps: ScheduleJobReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the stored result of a durable run, or the honest reason it has none yet."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCHEDULE_JOB_READ_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"job_id"})
        if extra:
            refused = [key for key in extra if key in _JOB_READ_REFUSED_FIELDS]
            if refused:
                raise AIActionRuntimeError(
                    "AI_ACTION_SCHEDULE_JOB_READ_FIELD_NOT_AUTHORITY:" + ",".join(refused)
                )
            raise AIActionRuntimeError(
                "AI_ACTION_SCHEDULE_JOB_READ_FIELD_UNKNOWN:" + ",".join(extra)
            )
        return {"job_id": _identifier(payload.get("job_id"), JOB_READ_ID_CODE)}

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        context.validate()
        _session_id(context, code=JOB_READ_SESSION_CODE)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context, code=JOB_READ_SCOPE_CODE)
        job_id = str(payload["job_id"])
        envelope = _job_read_envelope(
            deps,
            context,
            kind="schedule_job_result",
            contract_version=SCHEDULE_JOB_RESULT_CONTRACT_VERSION,
            job_id=job_id,
            outcomes=JOB_RESULT_OUTCOMES,
            with_result=True,
        )
        door, refusal = _job_read_guard(deps, envelope, context)
        if refusal is not None:
            return refusal
        from .scheduling_job_api import SchedulingJobAPIError

        try:
            # Two reads of one register, in the order the window answers them: the state first, so
            # the refusal this door raises for a queued run can be reported as *pending* rather
            # than as the bare 409 the engine returns for every non-succeeded state alike.
            seen = door.jobs.status(door.scope, job_id)
        except SchedulingJobAPIError as exc:
            return _job_read_failure(envelope, exc)
        first = json.loads(json.dumps(seen.as_dict(), default=str))
        _job_read_carried(envelope, dict(first))
        state_before_result = first.get("state")
        envelope["provenance"]["state_seen_before_result"] = state_before_result
        try:
            document = json.loads(
                json.dumps(door.jobs.result_payload(door.scope, job_id), default=str)
            )
        except SchedulingJobAPIError as exc:
            code = str(getattr(exc, "code", exc))
            if code == "SCHEDULING_JOB_NOT_SUCCEEDED":
                # Not a refusal: the run is healthy and the worker has not finished it (pending)
                # or never will (terminal). Derived from the register's own state word, because the
                # engine answers this one code for all four non-succeeded states alike, and the
                # difference between "ask again later" and "the run is over" is the whole answer.
                pending = state_before_result in JOB_AWAITING_WORKER_STATES
                envelope["no_result_yet"] = True
                envelope["waiting"] = {
                    "engine_code": code,
                    "engine_status": int(getattr(exc, "status", 409)),
                    "register_state": state_before_result,
                    "reason": (
                        "a worker has not finished this run"
                        if pending
                        else "the run reached a terminal state without a stored result"
                    ),
                    "will_a_future_ask_change_it": "yes" if pending else "no",
                    "last_error": first.get("last_error"),
                    "attempts": first.get("attempts"),
                    "max_attempts": first.get("max_attempts"),
                }
                envelope["status"] = "pending" if pending else "unavailable"
                return envelope
            if code in ("SCHEDULING_JOB_RESULT_MISSING", "SCHEDULING_JOB_RESULT_IDENTITY_MISMATCH"):
                # The row says SUCCEEDED and the register disagrees. That is a product fault, not a
                # wait, and it is named as one instead of answered with an empty payload.
                envelope["no_result_yet"] = False
                envelope["status"] = "unavailable"
                envelope["refusal"] = {
                    "category": "state",
                    "code": code,
                    "message": str(exc),
                    "retryable": False,
                }
                return envelope
            return _job_read_failure(envelope, exc)
        _job_result_document(envelope, document)
        # The later read is the one that produced the document, so its state is the answer's; the
        # first read travels as provenance so a run that moved between the two is visible.
        envelope["job_state"] = document.get("state", state_before_result)
        envelope["is_terminal"] = envelope["job_state"] in JOB_TERMINAL_STATES
        envelope["awaiting_worker"] = envelope["job_state"] in JOB_AWAITING_WORKER_STATES
        envelope["provenance"]["state_moved_between_reads"] = (
            envelope["job_state"] != state_before_result
        )
        envelope["status"] = "result"
        return envelope

    return AIActionToolDefinition(
        # Literal for the same reason as the status declaration above.
        tool_name="schedule.job_result",
        action="read",
        resource_domain="schedule",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the stored result of one durable scheduling run through the same job API the "
            "operator's result route uses, addressed by the job id ``schedule.calculate`` returned. "
            "A finished run answers with its output hash, engine version and result document; a run "
            "no worker has finished answers as pending, and a terminal run with no stored result "
            "answers as unavailable. Nothing here recalculates, queues, ticks a worker, cancels, or "
            "uses a worker token."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {"job_id": {"type": "string", "minLength": 1}},
            # ``job_id`` only: the document is the run's own stored evidence, and a caller that
            # could name a snapshot, a project or a worker token here would be asking for a
            # different calculation's result.
            "required": ["job_id"],
        },
    )


def build_schedule_job_read_tools(
    *,
    deps: ScheduleJobReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, AIActionToolDefinition]:
    """Both reads of one durable run, from one holder, in the order a caller needs them.

    A family builder rather than two registry calls because the pair is the unit: a status id
    without a result id leaves the assistant able to say "SUCCEEDED" and unable to say what was
    calculated, and a result id without a status id leaves it unable to tell a queued run from a
    dead one. Both take the same single argument, so they are mounted and refused together.
    """

    return (
        build_schedule_job_status_tool(
            deps=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_schedule_job_result_tool(
            deps=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


__all__ = [
    "CALCULATE_JOB_STATES",
    "CALCULATE_OUTCOMES",
    "CALCULATE_SCOPE_CODE",
    "CALCULATE_SESSION_CODE",
    "COMPARE_MODES",
    "JOB_AWAITING_WORKER_STATES",
    "JOB_READ_ID_CODE",
    "JOB_READ_NOT_MOUNTED_CODE",
    "JOB_READ_RESULT_SHAPE_CODE",
    "JOB_READ_REVISION_CODE",
    "JOB_READ_SCOPE_CODE",
    "JOB_READ_SESSION_CODE",
    "JOB_RESULT_OUTCOMES",
    "JOB_STATUS_OUTCOMES",
    "JOB_TERMINAL_STATES",
    "MAX_DIFFERENCE_ROWS",
    "MAX_JOB_RESULT_PAYLOAD_BYTES",
    "MAX_RUN_ROWS",
    "SCHEDULE_CALCULATE_CONTRACT_VERSION",
    "SCHEDULE_CALCULATE_TOOL_NAMES",
    "SCHEDULE_COMPARE_CONTRACT_VERSION",
    "SCHEDULE_COMPARE_TOOL_NAMES",
    "SCHEDULE_JOB_READ_TOOL_NAMES",
    "SCHEDULE_JOB_RESULT_CONTRACT_VERSION",
    "SCHEDULE_JOB_RESULT_TOOL_NAME",
    "SCHEDULE_JOB_STATUS_CONTRACT_VERSION",
    "SCHEDULE_JOB_STATUS_TOOL_NAME",
    "ScheduleCalculateDependencies",
    "ScheduleCompareDependencies",
    "ScheduleJobReadDependencies",
    "SchedulingJobApiHolder",
    "build_schedule_calculate_tool",
    "build_schedule_compare_tool",
    "build_schedule_job_read_tools",
    "build_schedule_job_result_tool",
    "build_schedule_job_status_tool",
]
