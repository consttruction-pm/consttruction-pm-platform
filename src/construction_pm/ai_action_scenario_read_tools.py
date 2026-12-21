"""Reflection reads as an assistant capability, over the canonical Scenario Service.

Help G57535-02 pp.19-25 describes a reflection as an ordinary register row that
carries a read-only *Source Project* field (p.24, corpus 15642-15643), a saved
difference report that survives only while the reflection is kept (p.23), the
right-click answers that hide or disable the merge entry (pp.24-25, corpus
15651-15687), and a log of every failed merge attempt (p.25, corpus
15694-15695). Those four answers already exist in the product, served to the
browser by ``/api/scenario/*``. This module gives the assistant the same four
through the same service objects, so a model asked "what is this reflection and
why can't I merge it" reads the product's answer instead of re-deriving it.

Nothing here is a second implementation and nothing here writes. The three reads
are the ones the HTTP boundary calls:

* :meth:`construction_pm.scenario_api.ScenarioService.get_reflection` and
  :meth:`~construction_pm.scenario_api.ScenarioService.list_for_source` -- the
  stored link, with the reflection's own project row.
* :meth:`construction_pm.scenario_merge.ScenarioMergeService.menu_state` -- the
  visible/enabled answer plus the blockers, and :meth:`merge_history`, the
  journal of merge attempts.
* :meth:`construction_pm.scenario_diff.ScenarioDifferenceService.latest_difference`
  -- the stored run reopened, never recomputed. Recomputing would be a write:
  :meth:`~construction_pm.scenario_diff.ScenarioDifferenceService.compare`
  records a run, which is why :meth:`...ScenarioMergeService.merge` is reached
  from a preview button rather than from a read tool.

The scope rule is the conservative one: the tool answers for the project the
assistant turn is bound to -- its reflections, or that project's own link when
the project *is* the reflection -- and refuses anything else by name, because a
read of a third project would be authorized by a grant this turn does not carry.
"""

from __future__ import annotations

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
    from .scenario_api import ScenarioService
    from .scenario_diff import ScenarioDifferenceService
    from .scenario_merge import ScenarioMergeService

SCENARIO_READ_TOOL_NAMES = ("scenario.read_reflection",)
SCENARIO_READ_CONTRACT_VERSION = "ai-scenario-reflection-read.v1"

# The link list is bounded the way the register page is: an unbounded answer is a
# prompt-size problem the model cannot solve, and the Help's own answer is the row.
MAX_REFLECTION_ROWS = 25

_WRITE_SHAPED_WORDS = (
    "merge",
    "create",
    "delete",
    "apply",
    "checkout",
    "checkin",
    "discard",
    "replace",
    "update",
    "write",
)


@dataclass(frozen=True)
class ScenarioReadDependencies:
    """The canonical scenario services, the ones the HTTP boundary already serves.

    ``merge`` is passed for its two reads only (:meth:`menu_state` and
    :meth:`merge_history`); this family never calls :meth:`merge` itself, and the
    tool's contract says so in the payload it returns.
    """

    scenario_service: ScenarioService
    merge: ScenarioMergeService
    difference: ScenarioDifferenceService


def _identifier(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    return value.strip()


def _session_id(context: AIActionRuntimeContext) -> str:
    session_id = getattr(context, "session_id", None)
    if not isinstance(session_id, str) or not session_id.strip():
        raise AIActionRuntimeError("AI_ACTION_SCENARIO_SESSION_REQUIRED")
    return session_id.strip()


def _checked_execution(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("AI_ACTION_SCENARIO_READ_SCOPE_MISMATCH")


def _refuse_write_shaped_fields(extra: list[str]) -> None:
    """A caller asking this tool to merge is refused, not quietly ignored."""

    write_shaped = [
        name
        for name in extra
        if any(word in name.lower() for word in _WRITE_SHAPED_WORDS)
    ]
    if write_shaped:
        raise AIActionRuntimeError(
            "AI_ACTION_SCENARIO_READ_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError("AI_ACTION_SCENARIO_READ_PAYLOAD_INVALID:" + ",".join(extra))


def _envelope(
    reads: ScenarioReadDependencies,
    context: AIActionRuntimeContext,
    *,
    mode: str,
    target: str,
) -> dict[str, Any]:
    """The frame every answer carries, so a read is attributable to one session."""

    return {
        "contract_version": SCENARIO_READ_CONTRACT_VERSION,
        "kind": "scenario_reflection_read",
        "status": "read",
        "mode": mode,
        "scope": {"tenant_id": context.tenant_id, "project_id": context.project_id},
        "target_project_id": target,
        "count": 0,
        "reflection": None,
        "reflections": [],
        "menu_state": None,
        "difference": None,
        "merges": [],
        "refusal": None,
        "provenance": {
            "services": {
                "scenario": type(reads.scenario_service).__name__,
                "merge": type(reads.merge).__name__,
                "difference": type(reads.difference).__name__,
            },
            "actor_id": context.subject_id,
            "session_id": _session_id(context),
            "caller_project_revision_id": context.project_revision_id,
            # Stated, because the honest difference between this tool and the
            # dialog's Preview button is that the dialog records a run and this
            # one reopens the last one.
            "difference_recomputed": False,
            "merge_attempted": False,
            "writes_performed": 0,
            "help_contract": "G57535-02 printed pp.19-24 of 61 + p.25 FAQ (Reflections)",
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


def _scenario_error() -> type[BaseException]:
    """``scenario_api`` is imported at call time, not at module scope.

    ``scenario_api`` resolves its clock through ``construction_pm.preview.storage``,
    which runs that package's ``__init__`` and therefore ``preview/runtime.py``,
    which imports this module's registry. A module-level import here would make the
    scenario services unimportable in that order -- the same seam reason
    ``preview/runtime.py`` gives for importing the scenario services lazily.
    """

    from .scenario_api import ScenarioError

    return ScenarioError


def build_scenario_read_tool(
    *,
    reads: ScenarioReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read one reflection's link, menu answer, saved difference and merge journal."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_SCENARIO_READ_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"reflection_project_id"})
        if extra:
            _refuse_write_shaped_fields(extra)
        validated: dict[str, object] = {}
        if payload.get("reflection_project_id") is not None:
            validated["reflection_project_id"] = _identifier(
                payload["reflection_project_id"],
                "AI_ACTION_SCENARIO_READ_TARGET_INVALID",
            )
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        context.validate()
        # A read still needs the session the canonical services authorize with;
        # without it every read below would be an unscoped store lookup.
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
        target = str(payload.get("reflection_project_id") or "").strip()
        scenario_error = _scenario_error()

        if not target:
            # No target means "the project I am in": every reflection taken from it.
            envelope = _envelope(reads, context, mode="source_reflections", target=context.project_id)
            try:
                listed = reads.scenario_service.list_for_source(session_id, context.project_id)
            except scenario_error as exc:
                return _refused(
                    envelope, "authorization", str(getattr(exc, "code", exc)), str(exc),
                    retryable=False,
                )
            records = list(listed.get("reflections") or ())
            envelope["source"] = listed.get("source")
            envelope["contract_version"] = listed.get(
                "contract_version", envelope["contract_version"]
            )
            envelope["reflections"] = records[:MAX_REFLECTION_ROWS]
            envelope["count"] = len(records)
            envelope["truncated"] = len(records) > MAX_REFLECTION_ROWS
            return envelope

        envelope = _envelope(reads, context, mode="reflection_detail", target=target)
        try:
            detail = reads.scenario_service.get_reflection(session_id, target)
            if detail is None:
                return _refused(
                    envelope,
                    "state",
                    "SCENARIO_NOT_A_REFLECTION",
                    f"{target} carries no source link, so there is no reflection to read",
                    retryable=False,
                )
            record = detail.get("scenario") or {}
            if str(record.get("source_project_id") or "") != context.project_id:
                # Refused by name rather than answered: the turn's scope is the
                # source project, and this project is not it. The message names
                # the project that is, so the caller can re-ask where it belongs.
                return _refused(
                    envelope,
                    "scope",
                    "AI_ACTION_SCENARIO_READ_SOURCE_OUTSIDE_SCOPE",
                    "the reflection's source project is "
                    f"{record.get('source_project_id') or 'unknown'}, not {context.project_id}",
                    retryable=False,
                )
            envelope["reflection"] = detail
            envelope["menu_state"] = reads.merge.menu_state(session_id, target)
            history = reads.merge.merge_history(session_id, target)
            envelope["merges"] = list(history.get("merges") or ())
            envelope["difference"] = reads.difference.latest_difference(session_id, target)
        except scenario_error as exc:
            code = str(getattr(exc, "code", exc))
            return _refused(
                envelope,
                "state" if code.startswith("SCENARIO_") else "authorization",
                code,
                str(exc),
                retryable=False,
            )
        envelope["count"] = 1
        envelope["truncated"] = False
        # The tool's own read of the difference answer: a replayed run is reported
        # as such, and an absent one is stated instead of being recomputed here.
        envelope["provenance"]["difference_run_stored"] = envelope["difference"] is not None
        return envelope

    return AIActionToolDefinition(
        tool_name="scenario.read_reflection",
        action="read",
        resource_domain="scenario",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read a reflection: its read-only Source Project link, the register's "
            "right-click answer for it (visible, enabled, hidden reason, blockers), "
            "the last stored difference report and the journal of merge attempts. "
            "With no argument it lists the reflections of the current project. "
            "Nothing is written and no difference run is recomputed; a merge is not "
            "this tool's subject. Needs the project read permission."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "reflection_project_id": {"type": "string", "minLength": 1},
            },
        },
    )


__all__ = [
    "MAX_REFLECTION_ROWS",
    "SCENARIO_READ_CONTRACT_VERSION",
    "SCENARIO_READ_TOOL_NAMES",
    "ScenarioReadDependencies",
    "build_scenario_read_tool",
]
