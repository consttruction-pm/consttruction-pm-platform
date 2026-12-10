from __future__ import annotations

"""AI action tool for project comparison and variance analysis (CMP-01).

Exposes three comparison modes through the assistant:
- project_vs_baseline: compare current project against a captured baseline
- revision_vs_revision: compare two revisions of the same project
- project_vs_project: compare two independent projects

All comparisons are read-only operations with no side effects, so they
require no human approval.
"""

from dataclasses import dataclass
from typing import Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext
from .backend_p0.models import BackendScope
from .project_comparison import ProjectComparisonService


VALID_MODES = ("project_vs_baseline", "revision_vs_revision", "project_vs_project")


@dataclass(frozen=True)
class ProjectComparisonDependencies:
    """Everything the project comparison tool needs."""

    comparison_service: ProjectComparisonService


def _revision(context: AIActionRuntimeContext) -> int:
    context.validate()
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError(
            "AI_ACTION_COMPARISON_PROJECT_REVISION_INVALID"
        ) from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError(
            "AI_ACTION_COMPARISON_PROJECT_REVISION_INVALID"
        )
    return revision


def _convert_decimals(value: object) -> object:
    """Convert Decimal values to strings for JSON serialization."""
    from decimal import Decimal

    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _convert_decimals(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_convert_decimals(item) for item in value]
    return value


def build_project_comparison_tool(
    *,
    dependencies: ProjectComparisonDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build a read tool for project comparison and variance analysis.

    Supports three modes:
    - project_vs_baseline: compare current project against a captured baseline
    - revision_vs_revision: compare two revisions of the same project
    - project_vs_project: compare two independent projects
    """
    connection = getattr(transaction_manager, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    if connection is None or idempotency_connection is not connection:
        raise AIActionRuntimeError(
            "AI_ACTION_COMPARISON_TOOL_TRANSACTION_CONNECTION_MISMATCH"
        )

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_COMPARISON_PAYLOAD_INVALID")

        mode = payload.get("mode")
        if not isinstance(mode, str) or mode not in VALID_MODES:
            raise AIActionRuntimeError("AI_ACTION_COMPARISON_MODE_INVALID")

        validated: dict[str, object] = {"mode": mode}

        if mode == "project_vs_baseline":
            baseline_id = payload.get("baseline_id")
            if not isinstance(baseline_id, str) or not baseline_id.strip():
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_BASELINE_ID_INVALID"
                )
            validated["baseline_id"] = baseline_id.strip()

        elif mode == "revision_vs_revision":
            source_revision = payload.get("source_revision")
            target_revision = payload.get("target_revision")
            if not isinstance(source_revision, int) or source_revision < 0:
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_SOURCE_REVISION_INVALID"
                )
            if not isinstance(target_revision, int) or target_revision < 0:
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_TARGET_REVISION_INVALID"
                )
            if source_revision == target_revision:
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_REVISIONS_IDENTICAL"
                )
            validated["source_revision"] = source_revision
            validated["target_revision"] = target_revision

        elif mode == "project_vs_project":
            target_project_id = payload.get("target_project_id")
            if not isinstance(target_project_id, str) or not target_project_id.strip():
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_TARGET_PROJECT_ID_INVALID"
                )
            validated["target_project_id"] = target_project_id.strip()

        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        """Validate that the comparison can be performed."""
        revision = _revision(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        mode = str(payload["mode"])

        if mode == "project_vs_baseline":
            baseline_id = str(payload["baseline_id"])
            if not baseline_id:
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_BASELINE_ID_INVALID"
                )

        elif mode == "revision_vs_revision":
            source_revision = int(payload["source_revision"])
            target_revision = int(payload["target_revision"])
            if source_revision == target_revision:
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_REVISIONS_IDENTICAL"
                )

        elif mode == "project_vs_project":
            target_project_id = str(payload["target_project_id"])
            if target_project_id == context.project_id:
                raise AIActionRuntimeError(
                    "AI_ACTION_COMPARISON_PROJECTS_IDENTICAL"
                )

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        revision = _revision(context)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError(
                "AI_ACTION_COMPARISON_TOOL_SCOPE_MISMATCH"
            )

        mode = str(payload["mode"])
        service = dependencies.comparison_service

        if mode == "project_vs_baseline":
            result = service.compare_project_vs_baseline(
                project_id=context.project_id,
                baseline_id=str(payload["baseline_id"]),
                tenant_id=context.tenant_id,
                expected_revision=revision,
            )
        elif mode == "revision_vs_revision":
            result = service.compare_revisions(
                project_id=context.project_id,
                source_revision=int(payload["source_revision"]),
                target_revision=int(payload["target_revision"]),
                tenant_id=context.tenant_id,
            )
        elif mode == "project_vs_project":
            result = service.compare_projects(
                source_project_id=context.project_id,
                target_project_id=str(payload["target_project_id"]),
                tenant_id=context.tenant_id,
            )
        else:
            raise AIActionRuntimeError("AI_ACTION_COMPARISON_MODE_INVALID")

        return _convert_decimals(result.to_payload())  # type: ignore[return-value]

    return AIActionToolDefinition(
        tool_name="project.comparison",
        action="read",
        resource_domain="project",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Compare project states and measure variance. Three modes: "
            "project_vs_baseline (current vs captured baseline), "
            "revision_vs_revision (two revisions of same project), "
            "project_vs_project (two independent projects). "
            "Returns activity-level diffs with schedule, cost, and WBS variance."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": list(VALID_MODES),
                },
                "baseline_id": {"type": "string", "minLength": 1},
                "source_revision": {"type": "integer", "minimum": 0},
                "target_revision": {"type": "integer", "minimum": 0},
                "target_project_id": {"type": "string", "minLength": 1},
            },
        },
    )


__all__ = [
    "ProjectComparisonDependencies",
    "build_project_comparison_tool",
]
