from __future__ import annotations

"""Production composition of every AI action tool into one runtime.

The assistant discovers commands from ``AIActionRuntime.tools``, so a tool that
is built but never registered is unreachable for the user. Each tool factory
below still enforces its own single-connection contract; this module only
decides which tools the deployment actually exposes.
"""

from dataclasses import dataclass

from .activity_master_repository import ActivityMasterRepository
from .ai_action_activity_tools import (
    AIActionExecutionIdempotencyStore,
    build_activity_create_tool,
    build_activity_delete_tool,
    build_activity_update_tool,
)
from .ai_action_baseline_tools import build_baseline_capture_tool
from .ai_action_relationship_tools import (
    build_relationship_create_tool,
    build_relationship_delete_tool,
    build_relationship_update_tool,
)
from .ai_action_runtime import AIActionRuntimeError, AIActionToolDefinition
from .application.authorization import AuthorizationPolicy
from .p6_activity_master_api import P6ActivityMasterAPI
from .p6_activity_operations import ActivityOperationStore, P6ActivityOperationAPI
from .p6_baseline_capture_api import P6BaselineCaptureAPI
from .p6_relationship_api import P6RelationshipAPI
from .project_checkout import ProjectCheckoutLease
from .wbs_master_repository import WBSMasterRepository


@dataclass(frozen=True)
class ActivityDeleteDependencies:
    """Everything the delete tool needs beyond the shared idempotency store."""

    activity_repository: ActivityMasterRepository
    wbs_repository: WBSMasterRepository
    store: ActivityOperationStore
    authorization_policy: AuthorizationPolicy
    checkout_lease: ProjectCheckoutLease | None = None


def build_ai_action_tools(
    *,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
    activity_api: P6ActivityMasterAPI | None = None,
    activity_delete: ActivityDeleteDependencies | None = None,
    relationship_api: P6RelationshipAPI | None = None,
    baseline_capture_api: P6BaselineCaptureAPI | None = None,
) -> tuple[AIActionToolDefinition, ...]:
    """Build every tool whose authoritative boundary this deployment supplies."""
    tools: list[AIActionToolDefinition] = []

    if activity_api is not None:
        tools.append(
            build_activity_create_tool(
                activity_api=activity_api,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
        tools.append(
            build_activity_update_tool(
                activity_api=activity_api,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if activity_delete is not None:
        tools.append(
            build_activity_delete_tool(
                operation_api=P6ActivityOperationAPI(
                    activity_repository=activity_delete.activity_repository,
                    wbs_repository=activity_delete.wbs_repository,
                    store=activity_delete.store,
                    authorization_policy=activity_delete.authorization_policy,
                    checkout_lease=activity_delete.checkout_lease,
                    # The AI runtime owns the execution transaction. A manager
                    # here would commit inside it instead of extending it.
                    transaction_manager=None,
                ),
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if relationship_api is not None:
        for builder in (
            build_relationship_create_tool,
            build_relationship_update_tool,
            build_relationship_delete_tool,
        ):
            tools.append(
                builder(
                    relationship_api=relationship_api,
                    idempotency_store=idempotency_store,
                    transaction_manager=transaction_manager,
                )
            )

    if baseline_capture_api is not None:
        tools.append(
            build_baseline_capture_tool(
                baseline_capture_api=baseline_capture_api,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if not tools:
        raise AIActionRuntimeError("AI_ACTION_TOOL_REGISTRY_EMPTY")
    return tuple(tools)


__all__ = ["ActivityDeleteDependencies", "build_ai_action_tools"]
