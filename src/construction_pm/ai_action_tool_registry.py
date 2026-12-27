from __future__ import annotations

"""Production composition of every AI action tool into one runtime.

The assistant discovers commands from ``AIActionRuntime.tools``, so a tool that
is built but never registered is unreachable for the user. Each tool factory
below still enforces its own single-connection contract; this module only
decides which tools the deployment actually exposes.
"""

import inspect
from typing import Any
from dataclasses import dataclass

from .activity_master_repository import ActivityMasterRepository
from .ai_action_activity_tools import (
    AIActionExecutionIdempotencyStore,
    build_activity_create_tool,
    build_activity_delete_tool,
    build_activity_read_tool,
    build_activity_update_tool,
)
from .ai_action_baseline_tools import build_baseline_capture_tool
from .ai_action_bid_tools import (
    BidToolDependencies,
    build_bid_tools,
)
from .ai_action_calendar_tools import build_activity_calendar_assign_tool
from .ai_action_comparison_tools import (
    ProjectComparisonDependencies,
    build_project_comparison_tool,
)
from .ai_action_form_tools import (
    FormToolDependencies,
    build_form_tools,
)
from .ai_action_read_tools import (
    BaselineVarianceReadDependencies,
    EarnedValueReadDependencies,
    ResourceCapacityReadDependencies,
    ResourceLevelingReadDependencies,
    ScheduleHealthReadDependencies,
    WBSReadDependencies,
    build_analyze_schedule_health_tool,
    build_baseline_variance_tool,
    build_check_resource_availability_tool,
    build_evm_summary_tool,
    build_resource_capacity_tool,
    build_resource_leveling_tool,
    build_schedule_critical_path_tool,
    build_wbs_tree_tool,
)
from .ai_action_change_tools import (
    build_draft_change_request_tool,
)
from .ai_action_coaching_tools import (
    CoachingToolDependencies,
    build_coaching_tools,
)
from .ai_action_compliance_tools import (
    ComplianceToolDependencies,
    build_compliance_tools,
)
from .ai_action_audit_tools import (
    AuditToolDependencies,
    build_audit_tools,
)
from .ai_action_document_tools import (
    DocumentToolDependencies,
    build_document_tools,
)
from .ai_action_cost_tools import (
    CostReadDependencies,
    build_cost_tools,
)
from .ai_action_expense_tools import (
    ExpenseWriteDependencies,
    build_expense_tools,
)
from .ai_action_knowledge_tools import (
    KnowledgeToolDependencies,
    build_knowledge_tools,
)
from .ai_action_progress_tools import (
    ProgressToolDependencies,
    build_progress_tools,
)
from .ai_action_workspace_tools import build_workspace_read_tool
# The issue register's family: seven tools over the deployment's own ``P6IssueAPI``, which the
# composition hands over through a holder because the register is built after this catalog runs.
from .ai_action_issue_tools import IssueToolDependencies, build_issue_tools
from .backend_p0.workspace_read import WorkspaceControlRoomReadService
from .ai_action_field_tools import (
    build_log_field_event_tool,
)
from .ai_action_decision_tools import (
    DecisionToolDependencies,
    build_decision_tools,
)
from .ai_action_risk_tools import (
    RiskToolDependencies,
    build_risk_tools,
)
from .ai_action_team_tools import (
    TeamToolDependencies,
    build_team_tools,
)
from .ai_action_scenario_tools import (
    ScenarioSimulationDependencies,
    build_simulate_schedule_impact_tool,
)
from .ai_action_scenario_read_tools import (
    ScenarioReadDependencies,
    build_scenario_read_tool,
)
from .ai_action_schedule_tools import (
    ScheduleCalculateDependencies,
    ScheduleCompareDependencies,
    ScheduleJobReadDependencies,
    build_schedule_calculate_tool,
    build_schedule_compare_tool,
    build_schedule_job_read_tools,
)
from .ai_action_data_date_tools import (
    DataDateReadDependencies,
    DataDateUpdateDependencies,
    build_project_data_date_read_tool,
    build_project_data_date_update_tool,
)
from .ai_action_calendar_working_days_tools import (
    CalendarReadDependencies,
    CalendarWorkingDaysUpdateDependencies,
    build_calendar_read_tool,
    build_calendar_working_days_update_tool,
)
from .ai_action_global_change_tools import (
    GlobalChangeExecuteDependencies,
    GlobalChangeReadDependencies,
    build_change_history_read_tool,
    build_global_change_execute_tool,
    build_global_change_preview_tool,
)
from .ai_action_management_report_tools import (
    ManagementReportDependencies,
    build_management_report_tool,
)
from .ai_action_relationship_tools import (
    build_relationship_create_tool,
    build_relationship_delete_tool,
    build_relationship_update_tool,
)
from .ai_action_report_intelligence_tools import (
    ReportToolDependencies,
    build_report_intelligence_tools,
)
from .ai_action_resource_tools import (
    build_resource_assignment_create_tool,
    build_resource_assignment_write_api,
)
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
)
from .backend_p0.authoritative_schedule_facts import PublishedScheduleFactsProvider
from .backend_p0.models import BackendScope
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


_LEGACY_WRITE_ACTIONS = {"update": "write", "execute": "write"}


def _uses_legacy_handler_shape(execute) -> bool:
    """True for the pre-runtime calling convention: keyword-only scope arguments."""

    try:
        parameters = inspect.signature(execute).parameters
    except (TypeError, ValueError):
        return False
    return {"scope", "auth_context", "payload"} <= set(parameters) and all(
        parameter.kind is inspect.Parameter.KEYWORD_ONLY
        for parameter in parameters.values()
    )


def _bridge_legacy_tool(tool: dict) -> AIActionToolDefinition:
    """Put a dict-style tool onto the calling convention the runtime uses.

    The legacy factories receive a ``BackendScope`` and an ``AuthorizationContext``
    from whoever calls them, while the runtime gives an executor only the
    authenticated :class:`AIActionRuntimeContext`. Deriving both objects here, in
    one place, keeps each service in charge of its own permission check instead of
    rewriting eight tools, and refuses a proposal whose scope no longer matches the
    context that authorised it. The legacy ``"update"``/``"execute"`` action words
    become ``"write"`` because a contract that mutates must not be advertised as a
    read.
    """

    tool_name = str(tool["tool_name"])
    legacy_validate = tool["validate_payload"]
    legacy_execute = tool["execute"]
    action = _LEGACY_WRITE_ACTIONS.get(str(tool["action"]), str(tool["action"]))

    def code(verdict: object) -> str:
        return f"AI_ACTION_TOOL_PAYLOAD_INVALID:{tool_name}:{verdict}"

    def validate_payload(payload):
        # An absent payload and an empty object are the same request here, and the
        # field-level verdict ("calendar_id_required") is the useful answer.
        verdict, _ = legacy_validate(dict(payload or {}))
        if verdict:
            raise AIActionRuntimeError(code(verdict))
        return dict(payload or {})

    def execute(payload, proposal, idempotency_key, context):
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError(
                f"AI_ACTION_TOOL_SCOPE_MISMATCH:{tool_name}"
            )
        scope, auth = _legacy_arguments(context)
        return legacy_execute(
            scope=scope, auth_context=auth, payload=dict(payload or {})
        )

    return AIActionToolDefinition(
        tool_name=tool_name,
        action=action,
        resource_domain=str(tool["resource_domain"]),
        requires_human_approval=bool(tool["requires_human_approval"]),
        validate_payload=validate_payload,
        execute=execute,
        description=str(tool.get("description", "")),
        input_schema=tool.get("input_schema"),
    )


def _legacy_arguments(
    context: AIActionRuntimeContext,
) -> tuple[BackendScope, AuthorizationContext]:
    context.validate()
    revision = context.project_revision_id
    try:
        number = int(revision, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("AI_ACTION_TOOL_PROJECT_REVISION_INVALID") from exc
    if number < 0 or str(number) != revision.strip():
        raise AIActionRuntimeError("AI_ACTION_TOOL_PROJECT_REVISION_INVALID")
    scope = BackendScope(context.tenant_id, context.project_id, number)
    scope.validate()
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    auth.validate()
    return scope, auth


def build_ai_action_tools(
    *,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
    activity_api: P6ActivityMasterAPI | None = None,
    # The membership-row service, held by the surfaces that know who owns which WBS branch.
    # The two reads that walk the structure - ``activity.read`` and ``wbs.tree`` - hydrate
    # their ``AuthorizationContext`` from it, because a runtime context carries roles and an
    # account type but never the branch grant the project owner selected.
    project_access: object | None = None,
    activity_delete: ActivityDeleteDependencies | None = None,
    relationship_api: P6RelationshipAPI | None = None,
    baseline_capture_api: P6BaselineCaptureAPI | None = None,
    resource_assignment: ResourceAssignmentDependencies | None = None,
    calendar_assignment: P6CalendarAssignmentAPI | None = None,
    earned_value_read: EarnedValueReadDependencies | None = None,
    schedule_facts: PublishedScheduleFactsProvider | None = None,
    baseline_variance: BaselineVarianceReadDependencies | None = None,
    scenario_simulation: ScenarioSimulationDependencies | None = None,
    scenario_read: ScenarioReadDependencies | None = None,
    field_operations: Any | None = None,
    change_claims: Any | None = None,
    wbs_read: WBSReadDependencies | None = None,
    resource_capacity_read: ResourceCapacityReadDependencies | None = None,
    resource_leveling_read: ResourceLevelingReadDependencies | None = None,
    data_date_read: DataDateReadDependencies | None = None,
    data_date_update: DataDateUpdateDependencies | None = None,
    calendar_read: CalendarReadDependencies | None = None,
    calendar_working_days_update: CalendarWorkingDaysUpdateDependencies | None = None,
    global_change_read: GlobalChangeReadDependencies | None = None,
    global_change_execute: GlobalChangeExecuteDependencies | None = None,
    management_report: ManagementReportDependencies | None = None,
    project_comparison: ProjectComparisonDependencies | None = None,
    form_tools: FormToolDependencies | None = None,
    report_intelligence: ReportToolDependencies | None = None,
    compliance: ComplianceToolDependencies | None = None,
    risks: RiskToolDependencies | None = None,
    decisions: DecisionToolDependencies | None = None,
    coaching: CoachingToolDependencies | None = None,
    bids: BidToolDependencies | None = None,
    teams: TeamToolDependencies | None = None,
    documents: DocumentToolDependencies | None = None,
    audit: AuditToolDependencies | None = None,
    knowledge: KnowledgeToolDependencies | None = None,
    progress: ProgressToolDependencies | None = None,
    # The composed Workspace Control Room read service - the same object the browser's
    # ``GET /api/v2/workspace/control-room/read`` answers from. Surfaces that do not build the
    # canonical WBS provider leave this ``None``: the legacy v1 provider would answer the same
    # tool from a display mapping with no canonical WBS behind it, and a silent v1/v2 split
    # between surfaces is worse than the tool being absent.
    workspace_read_service: WorkspaceControlRoomReadService | None = None,
    # The composed Comparisons-window service - the same object the browser's
    # ``/api/projects/<id>/p6/comparisons`` routes answer from. A surface that cannot back a
    # recorded run with the scenario store on the Activity Master's own connection leaves this
    # ``None``: the tool is absent rather than present and unable to read a difference anybody
    # stored.
    schedule_compare: ScheduleCompareDependencies | None = None,
    # The durable-run holder. The deployed runtime composes this catalog before it composes the
    # lifecycle app that owns ``SchedulingJobAPI``, so what travels here is the holder the app
    # fills through its ``scheduling_job_api_sink``, not a second job API. A surface with no
    # durable register at all -- the preview and the stdio connector, which pass neither a
    # repository nor a runner -- leaves this ``None`` and gets no id.
    schedule_calculate: ScheduleCalculateDependencies | None = None,
    # The composed Cost API - the same object the ``/api/.../cost`` routes answer from. Unlike the
    # schedule pair this needs no holder: the deployed runtime builds ``CostAPI`` long before it builds
    # the lifecycle app, so the instance is already there to hand over. A surface without one gets no
    # id, because a cost read that can only refuse is the worse product.
    cost: CostReadDependencies | None = None,
    # The write half of the same register: a bag over the deployment's own ``CostAPI``, which the
    # Expenses tab's POST/PUT/DELETE routes are served by. A surface that cannot answer a write with
    # the register's own revision codes gets no expense tools rather than a tool that can only refuse.
    expenses: ExpenseWriteDependencies | None = None,
    # The project issue register. The deployment composes ``P6IssueAPI`` after this catalog, so it
    # hands over the holder that the monitoring block fills with the very instance the
    # ``/api/projects/<id>/p6/issues`` routes serve - the same late-binding shape as
    # ``schedule_calculate`` above, and for the same reason: a second API over the register would be
    # a second writer with its own transaction owner.
    issues: IssueToolDependencies | None = None,
) -> tuple[AIActionToolDefinition, ...]:
    """Build every tool whose authoritative boundary this deployment supplies.

    Read tools belong in the same registry as the mutations: they reach the
    assistant through the same discovery list, the same per-subject grant and
    the same audit trail, and differ only in not waiting for an approval.
    """
    tools: list[AIActionToolDefinition] = []

    if activity_api is not None:
        tools.append(
            build_activity_read_tool(
                activity_api=activity_api,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
                project_access=project_access,
            )
        )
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

    if workspace_read_service is not None:
        tools.append(
            build_workspace_read_tool(
                workspace_service=workspace_read_service,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
                project_access=project_access,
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
        # The health summary composes the very dependency bags the dedicated
        # tools above and below are built from, so every section it reports is
        # produced by the same canonical service instance the assistant can also
        # reach tool-by-tool.
        tools.append(
            build_analyze_schedule_health_tool(
                schedule_facts_provider=schedule_facts,
                schedule_health=ScheduleHealthReadDependencies(
                    earned_value_read=earned_value_read,
                    baseline_variance=baseline_variance,
                    resource_capacity_read=resource_capacity_read,
                    resource_leveling_read=resource_leveling_read,
                ),
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if schedule_facts is not None and resource_capacity_read is not None and resource_assignment is not None:
        # Availability composes the same capacity and assignment bags the
        # dedicated resource tools are built from: one set of canonical
        # services, no second leveling engine.
        tools.append(
            build_check_resource_availability_tool(
                resource_capacity_read=resource_capacity_read,
                resource_assignment=resource_assignment,
                schedule_facts_provider=schedule_facts,
                resource_leveling_read=resource_leveling_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if change_claims is not None:
        tools.append(
            build_draft_change_request_tool(
                change_claims=change_claims,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if field_operations is not None:
        tools.append(
            build_log_field_event_tool(
                field_operations=field_operations,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if scenario_simulation is not None:
        tools.append(
            build_simulate_schedule_impact_tool(
                simulation=scenario_simulation,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if scenario_read is not None:
        tools.append(
            build_scenario_read_tool(
                reads=scenario_read,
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
                project_access=project_access,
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

    if data_date_read is not None:
        tools.append(
            build_project_data_date_read_tool(
                data_date_read=data_date_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if data_date_update is not None:
        tools.append(
            build_project_data_date_update_tool(
                data_date_update=data_date_update,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if calendar_read is not None:
        tools.append(
            build_calendar_read_tool(
                calendar_read=calendar_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if calendar_working_days_update is not None:
        tools.append(
            build_calendar_working_days_update_tool(
                calendar_working_days_update=calendar_working_days_update,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if global_change_read is not None:
        tools.append(
            build_global_change_preview_tool(
                global_change_read=global_change_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
        tools.append(
            build_change_history_read_tool(
                global_change_read=global_change_read,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if global_change_execute is not None:
        tools.append(
            build_global_change_execute_tool(
                global_change_execute=global_change_execute,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if management_report is not None:
        tools.append(
            build_management_report_tool(
                management_report=management_report,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if project_comparison is not None:
        tools.append(
            build_project_comparison_tool(
                dependencies=project_comparison,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if form_tools is not None:
        tools.extend(
            build_form_tools(
                dependencies=form_tools,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if report_intelligence is not None:
        tools.extend(
            build_report_intelligence_tools(
                dependencies=report_intelligence,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if compliance is not None:
        # Both compliance tools read the one Project Checker service the dialog mounts,
        # so what the assistant reports is what the saved report contains.
        tools.extend(
            build_compliance_tools(
                dependencies=compliance,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if risks is not None:
        # Every risk tool goes through the one register service the Risks window uses, so an
        # assistant answer and a window edit cannot disagree about a rating. The two writes in the
        # family are prepared as proposals and never applied here, which is why the family joins the
        # registry on the same single call as its reads.
        tools.extend(
            build_risk_tools(
                dependencies=risks,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if decisions is not None:
        # The approval-decision plane the workbench serves, on the same connection the middleware
        # writes through, so an assistant decision and an approvals-page decision are one row.
        tools.extend(
            build_decision_tools(
                dependencies=decisions,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if coaching is not None:
        # Coaching measures the read-only reference bundle and appends only the coach's own
        # journal, so it joins the registry beside the compliance and risk surfaces rather than
        # waiting behind an approval the operation does not need.
        tools.extend(
            build_coaching_tools(
                dependencies=coaching,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if bids is not None:
        # Bid comparison reads the procurement record store and the currency rows through the
        # one authorization policy the Gateway already checked, so a deployment that composed the
        # two surfaces from different policies would have the tool refuse the grant mid-read.
        # Nothing is written, so there is no journal read-back to tie to the transaction.
        tools.extend(
            build_bid_tools(
                dependencies=bids,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if teams is not None:
        # The coordination tools read the Enterprise task register the project window already
        # serves, so an assistant brief and a window edit cannot disagree about a status. Both
        # task repositories take a connection without running a statement, which is why this
        # surface composes on the deployed runtime where the SQLite-only registers cannot.
        tools.extend(
            build_team_tools(
                dependencies=teams,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if documents is not None:
        # The Work Products and Documents family reads the same DocumentAPI the window and
        # /documents routes are composed with: one register, one policy, read-only tools.
        tools.extend(
            build_document_tools(
                dependencies=documents,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if audit is not None:
        # The history id reads the same CentralAuditAPI the /audit route serves; the
        # register is append-only and the tool only ever reads a bounded page of it.
        tools.extend(
            build_audit_tools(
                dependencies=audit,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if knowledge is not None:
        # The corpus ids read the same KnowledgeAPI the /api/knowledge* middleware serves,
        # over the one deterministic retrieval module: the assistant and the Knowledge window
        # answer from the same published cards, project entries and assistant memory.
        tools.extend(
            build_knowledge_tools(
                dependencies=knowledge,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
    if schedule_compare is not None:
        # The comparison id is built over the one window service this deployment composed:
        # the same ComparisonsService that mounts ``/api/projects/<id>/p6/comparisons``. A surface without it
        # gets no tool, rather than a tool that can only refuse, which is how the schedule
        # family already behaves on the connector.
        tools.append(
            build_schedule_compare_tool(
                deps=schedule_compare,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if schedule_calculate is not None:
        # The write half of the schedule family, over the durable-run object the routes answer
        # from. Its id is advertised from catalog-composition time and the holder fills a moment
        # later, when the lifecycle app is built -- which is why the tool carries a named refusal
        # for an unfilled holder instead of pretending a run was queued.
        tools.append(
            build_schedule_calculate_tool(
                deps=schedule_calculate,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )
        # The two reads of that same run, built over the *one* holder in the bag above: an
        # assistant that can queue a calculation but cannot ask what became of it leaves the
        # engineer with "queued" as the last word, which is the failure the durable register exists
        # to avoid. No new keyword joins the signature here on purpose -- a second bag around the
        # same holder would be a second name for one authority, and the deployed-only gate is
        # already the honest boundary: the preview and the connector compose no register, so they
        # advertise none of these three ids rather than mounting reads that can only refuse.
        tools.extend(
            build_schedule_job_read_tools(
                deps=ScheduleJobReadDependencies(holder=schedule_calculate.holder),
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if progress is not None:
        # The two ids are built only over the canonical object this deployment composed:
        # the same UpdateProgressService that mounts /p6/update-progress and the same
        # TrackingReadAPI that mounts /tracking/read. A surface without one of them does not
        # get a tool that can only refuse, which is how the schedule family already behaves
        # on the connector.
        tools.extend(
            build_progress_tools(
                dependencies=progress,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if cost is not None:
        # ``cost.read`` is built over the deployment's own CostAPI instance, the one the HTTP cost
        # routes are served by, so the assistant and the browser cannot disagree about an expense.
        tools.extend(
            build_cost_tools(
                dependencies=cost,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if expenses is not None:
        # The three expense writes go through the same CostAPI the Expenses tab posts to, so a
        # proposal and a window edit cannot disagree about a row, a revision or a remaining cost. Each
        # one is prepared as a proposal and reaches the register only when a human approves it, which
        # is why the family joins the registry on one call beside its read.
        tools.extend(
            build_expense_tools(
                dependencies=expenses,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if issues is not None:
        # Seven tools over the deployment's own issue register: three reads that answer with the
        # route's contract version, and four mutations that each quote the record revision they were
        # approved against. The family builds no status logic of its own - the transition table, the
        # journal and the reference checks are the register's, and the tools pass its codes through.
        tools.extend(
            build_issue_tools(
                dependencies=issues,
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
            )
        )

    if not tools:
        raise AIActionRuntimeError("AI_ACTION_TOOL_REGISTRY_EMPTY")
    converted: list[AIActionToolDefinition] = []
    for tool in tools:
        if isinstance(tool, AIActionToolDefinition):
            converted.append(tool)
        elif isinstance(tool, dict) and _uses_legacy_handler_shape(tool["execute"]):
            converted.append(_bridge_legacy_tool(tool))
        elif isinstance(tool, dict):
            converted.append(AIActionToolDefinition(**tool))
        else:
            converted.append(tool)
    return tuple(converted)


__all__ = [
    "ActivityDeleteDependencies",
    "AuditToolDependencies",
    "BaselineVarianceReadDependencies",
    "BidToolDependencies",
    "CalendarReadDependencies",
    "CalendarWorkingDaysUpdateDependencies",
    "CoachingToolDependencies",
    "ComplianceToolDependencies",
    "CostReadDependencies",
    "DataDateReadDependencies",
    "DataDateUpdateDependencies",
    "DocumentToolDependencies",
    "EarnedValueReadDependencies",
    "ExpenseWriteDependencies",
    "FormToolDependencies",
    "IssueToolDependencies",
    "KnowledgeToolDependencies",
    "ResourceAssignmentDependencies",
    "ResourceCapacityReadDependencies",
    "ResourceLevelingReadDependencies",
    "ReportToolDependencies",
    "RiskToolDependencies",
    "WBSReadDependencies",
    "build_ai_action_tools",
]
