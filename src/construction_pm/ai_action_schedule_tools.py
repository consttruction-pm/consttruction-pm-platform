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
    from .scheduling_job_api import SchedulingJobAPI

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


__all__ = [
    "CALCULATE_JOB_STATES",
    "CALCULATE_OUTCOMES",
    "CALCULATE_SCOPE_CODE",
    "CALCULATE_SESSION_CODE",
    "COMPARE_MODES",
    "MAX_DIFFERENCE_ROWS",
    "MAX_RUN_ROWS",
    "SCHEDULE_CALCULATE_CONTRACT_VERSION",
    "SCHEDULE_CALCULATE_TOOL_NAMES",
    "SCHEDULE_COMPARE_CONTRACT_VERSION",
    "SCHEDULE_COMPARE_TOOL_NAMES",
    "ScheduleCalculateDependencies",
    "ScheduleCompareDependencies",
    "SchedulingJobApiHolder",
    "build_schedule_calculate_tool",
    "build_schedule_compare_tool",
]
