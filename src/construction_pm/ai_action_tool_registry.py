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
from .ai_action_calendar_tools import build_activity_calendar_assign_tool
from .ai_action_read_tools import (
    BaselineVarianceReadDependencies,
    EarnedValueReadDependencies,
    ResourceCapacityReadDependencies,
    ResourceLevelingReadDependencies,
    WBSReadDependencies,
    build_baseline_variance_tool,
    build_evm_summary_tool,
    build_resource_capacity_tool,
    build_resource_leveling_tool,
    build_schedule_critical_path_tool,
    build_wbs_tree_tool,
)
from .ai_action_relationship_tools import (
    build_relationship_create_tool,
    build_relationship_delete_tool,
    build_relationship_update_tool,
)
from .ai_action_resource_tools import (
    build_resource_assignment_create_tool,
    build_resource_assignment_write_api,
)
from .ai_action_runtime import AIActionRuntimeError, AIActionToolDefinition
from .application.authorization import AuthorizationPolicy
from .backend_p0.authoritative_schedule_facts import PublishedScheduleFactsProvider
from .p6_activity_master_api import P6ActivityMasterAPI
from .p6_activity_operations import ActivityOperationStore, P6ActivityOperationAPI
from .p6_baseline_capture_api import P6BaselineCaptureAPI
from .p6_calendar_assignment_api import P6CalendarAssignmentAPI
from .p6_relationship_api import P6RelationshipAPI
from .p6_resource_assignment_repository import (
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentRepository,
)
from .p6_resource_master_repository import P6ResourceRepository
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


@dataclass(frozen=True)
class ResourceAssignmentDependencies:
    """Everything the resource assignment tool needs beyond the shared store."""

    activity_repository: ActivityMasterRepository
    assignment_repository: P6ResourceAssignmentRepository
    period_service: P6ResourceAssignmentPeriodApplicationService
    resource_repository: P6ResourceRepository
    authorization_policy: AuthorizationPolicy


def build_ai_action_tools(
    *,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
    activity_api: P6ActivityMasterAPI | None = None,
    activity_delete: ActivityDeleteDependencies | None = None,
    relationship_api: P6RelationshipAPI | None = None,
    baseline_capture_api: P6BaselineCaptureAPI | None = None,
    resource_assignment: ResourceAssignmentDependencies | None = None,
    calendar_assignment: P6CalendarAssignmentAPI | None = None,
    earned_value_read: EarnedValueReadDependencies | None = None,
    schedule_facts: PublishedScheduleFactsProvider | None = None,
    baseline_variance: BaselineVarianceReadDependencies | None = None,
    wbs_read: WBSReadDependencies | None = None,
    resource_capacity_read: ResourceCapacityReadDependencies | None = None,
    resource_leveling_read: ResourceLevelingReadDependencies | None = None,
) -> tuple[AIActionToolDefinition, ...]:
    """Build every tool whose authoritative boundary this deployment supplies.

    Read tools belong in the same registry as the mutations: they reach the
    assistant through the same discovery list, the same per-subject grant and
    the same audit trail, and differ only in not waiting for an approval.
    """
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

    if resource_assignment is not None:
        tools.append(
            build_resource_assignment_create_tool(
                resource_write_api=build_resource_assignment_write_api(
                    assignment_repository=resource_assignment.assignment_repository,
                    period_service=resource_assignment.period_service,
                    resource_repository=resource_assignment.resource_repository,
                    authorization_policy=resource_assignment.authorization_policy,
                ),
                activity_repository=resource_assignment.activity_repository,
                assignment_repository=resource_assignment.assignment_repository,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if calendar_assignment is not None:
        tools.append(
            build_activity_calendar_assign_tool(
                calendar_assignment_api=calendar_assignment,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if earned_value_read is not None:
        tools.append(
            build_evm_summary_tool(
                earned_value_read=earned_value_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if schedule_facts is not None:
        tools.append(
            build_schedule_critical_path_tool(
                schedule_facts_provider=schedule_facts,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if baseline_variance is not None:
        tools.append(
            build_baseline_variance_tool(
                baseline_variance=baseline_variance,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if wbs_read is not None:
        tools.append(
            build_wbs_tree_tool(
                wbs_read=wbs_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if resource_capacity_read is not None:
        tools.append(
            build_resource_capacity_tool(
                resource_capacity_read=resource_capacity_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if resource_leveling_read is not None:
        tools.append(
            build_resource_leveling_tool(
                resource_leveling_read=resource_leveling_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if not tools:
        raise AIActionRuntimeError("AI_ACTION_TOOL_REGISTRY_EMPTY")
    return tuple(tools)


__all__ = [
    "ActivityDeleteDependencies",
    "BaselineVarianceReadDependencies",
    "EarnedValueReadDependencies",
    "ResourceAssignmentDependencies",
    "ResourceCapacityReadDependencies",
    "ResourceLevelingReadDependencies",
    "WBSReadDependencies",
    "build_ai_action_tools",
]
