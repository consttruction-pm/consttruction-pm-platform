"""Register AI action tools as Gateway capabilities for the Qoder host.

This module bridges the AI action tool registry to the Universal AI Gateway,
creating CapabilityContracts with "qoder" in supported_hosts so the Qoder
host adapter can discover and invoke them.

The bridge is one-directional: AI action tools → Gateway capabilities.
It does not modify the original tool definitions or the AI action runtime.
"""
from __future__ import annotations

from typing import Mapping
from uuid import uuid4

from .ai_action_output_schemas import output_schema_for
from .ai_action_runtime import (
    AIActionRuntimeError,
    AIActionToolDefinition,
    gateway_refusal_code,
)
from .ai_action_tool_registry import build_ai_action_tools
from .ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    CapabilityExecutor,
    CapabilityRegistry,
    GatewayPrincipal,
)
from .qoder_host_adapter import QODER_HOST_ID


# A tool's own verb describes the operation; the Gateway's side-effect class
# decides how it is guarded. ``create``, ``update`` and ``delete`` are therefore
# mutations, not a fourth class of their own: left unmapped they defaulted to
# ``"none"``, which advertised a mutating capability as side-effect-free - no
# revision requirement and a read service binding. A verb absent from this table
# fails at registration instead of inheriting the harmless reading.
_SIDE_EFFECT_MAP = {
    "read": "none",
    "create": "write",
    "update": "write",
    "write": "write",
    "execute": "write",
    "delete": "destructive",
    "destructive": "destructive",
}


# Every capability is bound to one canonical Engineering permission. The
# ``{domain}.{action}`` spelling the tool metadata carries is a description of
# the operation, not a grant: "form.write" and "activities.create" name nothing
# the account model can decide, so a contract built from them would authorize
# nothing or everything depending on who read it next. A tool missing from this
# table fails at registration instead of inheriting an invented permission.
CANONICAL_CAPABILITY_PERMISSIONS = {
    "activity.calendar.assign": "project.schedule",
    "activity.create": "project.write",
    "activity.delete": "project.write",
    # The activity read reaches the project through P6ActivityMasterAPI.get/.list, which
    # check PROJECT_READ themselves, so the Gateway grant is the same permission and not a
    # second, looser one.
    "activity.read": "project.read",
    "activity.update": "project.write",
    # The audit history tool reads the central audit register through the canonical
    # CentralAuditAPI, whose list_project checks PROJECT_READ itself.
    "audit.read": "project.read",
    "baseline.capture": "project.write",
    "baseline.variance": "project.read",
    # The legacy schedule tools are mapped to the permission their own service
    # checks, so the Gateway grant and the service decision cannot drift:
    # P6CalendarAPI and GlobalChangeService gate a read on project.read and a
    # mutation on project.write, while the project data date goes through
    # P6ScheduleSnapshotPublicationAPI.save_settings, whose minimum is
    # project.schedule.
    "calendar.read": "project.read",
    "calendar.working_days.update": "project.write",
    "change.draft_request": "project.write",
    "change.history.read": "project.read",
    # The coaching tools measure the immutable reference bundle and append only the coach's own
    # session journal, which the roadmap keeps separate from project data on purpose ("session
    # progress may be persisted separately", AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:44). The grant
    # therefore stays the read the pre-flight itself needs - the coaching store is not the project
    # register - but the capability is not a read: ``session_store.append`` writes a journal version
    # per answer, so the tool declares ``create``, and the mutation is bounded by the human approval
    # a write requires rather than by a project-write permission the served surface never asks for.
    "coaching.progress_record": "project.read",
    "coaching.session_read": "project.read",
    "coaching.session_start": "project.read",
    # The compliance surface reads stored data and appends the checker's own immutable run row, so
    # the grant matches the Project Checker dialog's own check (project.read) while the classification
    # follows the row: ``compliance.run_checks`` is proposed and approved because it stores a run.
    "compliance.rule_set": "project.read",
    "compliance.run_checks": "project.read",
    # ``cost.read`` goes through the canonical CostAPI, whose list/read methods check PROJECT_READ
    # themselves, so the Gateway grant is the same permission the service already decides on rather
    # than a looser second one. ``cost.read`` reads only, so it keeps that grant; the expense writes
    # this plane now mounts are recorded under their own ids below rather than folded in here.
    "cost.read": "project.read",
    # The decision plane is role-gated in its own middleware
    # (EnterpriseWorkbenchHttpMiddleware._require_read/_require_write,
    # enterprise_workbench_http.py:991/:997), which is a different axis from the collaboration
    # permission these two ids mount on. The tools ask both: PROJECT_READ/PROJECT_WRITE for the
    # scoped project, and the plane's own role set from the session. The grant recorded here is the
    # project axis, because that is what a Gateway caller can be denied for.
    "decision.read": "project.read",
    "decision.record": "project.write",
    # The Work Products and Documents tools read the document register through the
    # DocumentAPI the Documents window calls, which gates every read on PROJECT_READ.
    "document.read": "project.read",
    "document.search": "project.read",
    "document.version": "project.read",
    "evm.summary": "project.read",
    # The three expense writes go through the canonical CostAPI the browser's Expenses tab posts to:
    # the /api/projects/<id>/cost/expenses routes build an AuthorizationContext from the session roles
    # (project_lifecycle_routes.py:6226-6240) and every write there lands on
    # CostApplicationService._authorize_write, whose minimum is Permission.PROJECT_WRITE
    # (cost_application.py:469/:478). ``_checked_write_scope`` asks that same permission before a
    # proposal is prepared (ai_action_expense_tools.py:500), so the grant here cannot authorize a call
    # the served surface would refuse, and the p6 expense routes the same tab writes through carry the
    # matching privilege rule (privilege_gates.py:401-406). The write class in the contract still comes
    # from the tool's own registry verb through _SIDE_EFFECT_MAP above, ``delete`` included.
    "expense.create": "project.write",
    "expense.delete": "project.write",
    "expense.update": "project.write",
    "field.log_event": "project.write",
    "form_approval_status": "form.read",
    "form_clone": "form.create",
    "form_compare_versions": "form.read",
    "form_create": "form.create",
    # Version history, formula testing and the assignee directory are read paths
    # in FormBuilderAPI, which gates each one on FORM_READ itself.
    "form_get_version": "form.read",
    "form_library_search": "form.read",
    "form_list": "form.read",
    "form_list_assignees": "form.read",
    "form_list_versions": "form.read",
    "form_preview": "form.read",
    "form_publish": "form.publish",
    "form_read": "form.read",
    "form_report_analyze": "form.read",
    "form_report_compare": "form.read",
    "form_report_export": "form.export",
    "form_report_provenance": "form.read",
    "form_report_summarize": "form.read",
    "form_submission_list": "form.read",
    "form_submission_read": "form.read",
    "form_submission_search": "form.read",
    "form_submission_validate": "form.read",
    "form_submission_write": "form.fill",
    "form_test_formula": "form.read",
    "form_update": "form.design",
    "form_validate": "form.read",
    "form_workflow": "form.review",
    "global_change.execute": "project.write",
    "global_change.preview": "project.read",
    # The corpus tools read the published help cards, the project's own knowledge
    # entries and the assistant's memory through the canonical KnowledgeAPI, which
    # gates every one of them on KNOWLEDGE_READ itself (knowledge/api.py:_require).
    # ``knowledge.ask`` answers from those same cards; when nothing matches it
    # appends only the assistant's own gap journal and audit row, never a project
    # record, so - like the coaching tools - it answers on the read grant rather
    # than a write the tool does not perform.
    "knowledge.ask": "knowledge.read",
    "knowledge.read": "knowledge.read",
    "knowledge.search": "knowledge.read",
    "management.report": "project.read",
    # The bid tools read the procurement register and the project's own currency rows and
    # write nothing, so they carry the grant the P0 and Administration read paths themselves
    # require (PROJECT_READ in BackendP0ApplicationService and AdministrationApplicationService)
    # rather than a write the comparison never performs.
    "procurement.bid_compare": "project.read",
    "procurement.bid_policy_read": "project.read",
    "procurement.bid_read": "project.read",
    # Neither progress tool writes: ``progress.read`` reads the dialog's own row and
    # run register, ``tracking.read`` projects the tracking view. Each carries the
    # grant the surface it mirrors applies to a GET - update_progress_routes.py:190
    # for the Progress window and tracking_read_model.py:526 for the tracking read -
    # and the assistant tools repeat that check in _checked_scope, so a contract
    # cannot authorize a call the service itself would refuse.
    "progress.read": "project.read",
    "project.comparison": "project.read",
    "project.data_date.read": "project.read",
    "project.data_date.update": "project.schedule",
    "project.plan.create": "project.write",
    "qoder.agent.connection.disconnect": "assistant.action",
    "qoder.agent.connection.reconnect": "assistant.action",
    "qoder.agent.reply.read": "assistant.action",
    "qoder.agent.session.start": "assistant.action",
    "qoder.agent.turn.send": "assistant.action",
    # Every report tool is bound to the permission the report service checks itself:
    # ReportApplicationService._allow* requires PROJECT_READ for the catalogue-shaped
    # reads and for ``run_report`` too - generating a report reads the authoritative
    # dataset and appends an immutable run, it does not change the schedule. The write
    # class in the contract comes from that stored run, not from the permission.
    "report.catalogue": "project.read",
    "report.export_run": "project.read",
    "report.list_definitions": "project.read",
    "report.list_runs": "project.read",
    "report.read_definition": "project.read",
    "report.read_run": "project.read",
    "report.run": "project.read",
    "relationship.create": "project.write",
    "relationship.delete": "project.write",
    "relationship.update": "project.write",
    "resource.assignment.create": "project.write",
    "resource.capacity": "project.read",
    "resource.leveling": "project.schedule",
    # The two reads answer on the grant the Risks window's read path uses. The three writes carry the
    # grant the canonical service checks for them: RiskApplicationService._check asks
    # Permission.PROJECT_WRITE on the write paths (risk_application.py:172), which is what
    # ``_checked_write_scope`` asks before a proposal is prepared, and the window's own POST/PATCH
    # /api/projects/<id>/risks routes go through the same service. ``delete_risk`` enters that check
    # through the same ``_authorize_write`` as the other two (risk_application.py:138), and the window
    # already serves its DELETE over the same privilege line (privilege_gates.py:492), so the delete
    # mount adds no authority the surface does not already hold. The write class in the contract
    # comes from the tool's own registry verb through _SIDE_EFFECT_MAP above -- ``create`` and
    # ``update`` to ``write``, ``delete`` to ``destructive`` -- not from a declaration in this table.
    "risk.create": "project.write",
    "risk.delete": "project.write",
    "risk.identify": "project.read",
    "risk.register_read": "project.read",
    "risk.update": "project.write",
    "schedule.critical_path": "project.read",
    "schedule.health_summary": "project.read",
    # ``schedule.compare`` answers from ComparisonsService, whose every read authorizes the
    # session against both sides of the diff (scenario_diff.py:586-616 reads the reflection and
    # then re-reads the source), so the Gateway grant is the project read the
    # ``/api/projects/<id>/p6/comparisons`` routes require. The durable run this family never
    # performs is gated by ``project.write`` too, not by the ``project.schedule`` that
    # ``project.data_date.update`` and ``resource.leveling`` carry: the product's own check on
    # ``POST /api/v1/schedule/projects/<id>/jobs`` is Permission.PROJECT_WRITE
    # (project_lifecycle_routes.py:13474-13476), which is what ``schedule.calculate`` matches.
    "schedule.compare": "project.read",
    "schedule.calculate": "project.write",
    # The two reads of a durable run carry the grant the operator's own job routes ask for:
    # ``GET /api/v1/schedule/projects/<id>/jobs/<job_id>`` and its ``/result`` half open the project
    # through ``_api.open_project`` (project_lifecycle_routes.py:13844) rather than the
    # ``Permission.PROJECT_WRITE`` that submitting and cancelling ask for (:13840). The register's
    # own visibility check then refuses a row outside the caller's tenant and project as not found,
    # so the assistant's grant and the engine's boundary are the same line twice, not a choice.
    "schedule.job_result": "project.read",
    "schedule.job_status": "project.read",
    "resource.check_availability": "project.read",
    # The reflection read answers from the stored link, the register's own menu state,
    # the saved difference run and the merge journal; it writes nothing and recomputes
    # nothing, so it carries the grant the ``/api/scenario/*`` reads already require.
    "scenario.read_reflection": "project.read",
    "scenario.simulate_impact": "project.write",
    # The coordination tools read the Enterprise task register and the project's own grant rows
    # and write nothing, so they carry PROJECT_READ - the permission the canonical task service
    # applies to a project read (enterprise_task_application.py:66) - rather than a write that no
    # assignment, notification or meeting action here performs.
    "team.briefing_prepare": "project.read",
    "team.collaboration_roster": "project.read",
    "team.task_read": "project.read",
    "tracking.read": "project.read",
    "wbs.tree": "project.read",
    # ``workspace.read`` delegates to WorkspaceControlRoomReadService.read, which enforces
    # Permission.PROJECT_READ itself (backend_p0/workspace_read.py:137) and narrows the payload
    # for a Limited-WBS grant on the way out (:152). The Gateway grant is that same permission.
    "workspace.read": "project.read",
    # The issue family answers from ``P6IssueAPI``, which enforces the permission itself on every
    # call: ``Permission.PROJECT_READ`` on list/get/history (p6_issue_api.py:241, :259) and
    # ``Permission.PROJECT_WRITE`` on create/update/comment/delete (:229, :378, :399, :425). The
    # Gateway grant is therefore the same word the ``/api/projects/<id>/p6/issues`` routes are served
    # with - an assistant answer cannot be authorized on a permission the window's click is refused
    # for, and vice versa.
    "issue.list": "project.read",
    "issue.read": "project.read",
    "issue.history": "project.read",
    "issue.create": "project.write",
    "issue.update": "project.write",
    "issue.comment": "project.write",
    "issue.delete": "project.write",
}


def canonical_permission_for(tool_name: str) -> str:
    permission = CANONICAL_CAPABILITY_PERMISSIONS.get(tool_name)
    if permission is None:
        raise ValueError(f"CUBI_CAPABILITY_PERMISSION_UNMAPPED:{tool_name}")
    return permission


def _tool_to_contract(
    tool: AIActionToolDefinition,
    *,
    version: str = "1.0",
    extra_hosts: tuple[str, ...] = (),
    hosts: tuple[str, ...] | None = None,
) -> CapabilityContract:
    """Convert an AI action tool definition to a Gateway capability contract."""
    try:
        side_effect = _SIDE_EFFECT_MAP[tool.action]
    except KeyError:
        raise ValueError(
            f"CUBI_CAPABILITY_SIDE_EFFECT_UNMAPPED:{tool.tool_name}:{tool.action}"
        ) from None
    approval_mode = "human" if tool.requires_human_approval else "none"

    # ``hosts`` replaces the default pair outright. The reverse direction uses it
    # to stay internal-only, so a Qoder connector cannot ask CUBI to drive a
    # Qoder agent on the user's behalf.
    if hosts is not None:
        resolved_hosts = tuple(dict.fromkeys(hosts))
    else:
        resolved_hosts = (QODER_HOST_ID, "internal")
        if extra_hosts:
            resolved_hosts = tuple(dict.fromkeys(resolved_hosts + extra_hosts))

    service_binding = (
        f"ai_action_runtime.propose:{tool.tool_name}"
        if side_effect != "none"
        else f"ai_action_runtime.read:{tool.tool_name}"
    )

    scope = "tenant/project"
    # The side-effect class, not the verb, decides the ordering requirement: a
    # mutation that does not name a revision cannot be serialised against the
    # project state it claims to change.
    revision_required = side_effect != "none"

    # The tool name is the contract id, verbatim: Workstream A fixes the tool
    # identifiers (``form_create`` ... ``form_report_provenance``) and an agent
    # must see in ``tools/list`` exactly the id the Registry documents.
    capability_id = tool.tool_name

    # ``idempotent`` is a claim about replay, not about intent, and the claim was measured tool by
    # tool (``tools/assistant_contract_integrity.py``). Two facts decide it:
    #
    # * A mutation whose handler chain reaches ``AIActionExecutionIdempotencyStore.execute`` or
    #   ``_idempotent_write`` answers a same-key replay from the stored envelope: 14 ids. Another 14
    #   thread the key into their own application service, which dedupes on that key. The remaining
    #   nine of the 37 write-class ids mutate with no replay guard at all.
    # * The connector cannot supply the key that makes any of that reachable.
    #   ``mcp_server.py`` builds ``idempotency_key = f"mcp-{uuid.uuid4().hex}"`` per ``tools/call``,
    #   so every repeated host request arrives with a fresh key and the guard never sees a replay.
    #
    # So a write is advertised as replay-safe only when a caller can actually prove it is, and on
    # this transport no write can. Reads answer the same question twice because nothing is written.
    # A tool that measures its own answer passes it on the definition; the rest take the schema the
    # runtime witness recorded for that id. Either way an advertised contract is one something
    # enforced, never the permissive ``{"additionalProperties": true}`` that stood in for all 105.
    output_schema = tool.output_schema or output_schema_for(capability_id)
    if output_schema is not None and not (output_schema.get("properties") or {}):
        # A schema with no properties enforces nothing: ``{"type": "object"}`` and
        # ``{"type": "object", "additionalProperties": true}`` both accept every JSON object, which
        # is what every one of the 105 ids carried until §2.B measured them. Refusing it here keeps
        # a placeholder from returning disguised as a contract - the honest state of an unmeasured
        # id is ``None``, which the gateway neither promises nor enforces.
        raise ValueError(f"CUBI_CAPABILITY_OUTPUT_SCHEMA_PLACEHOLDER:{capability_id}")

    return CapabilityContract(
        capability_id=capability_id,
        version=version,
        title=capability_id.replace(".", " ").replace("-", " ").replace("_", " ").title(),
        description=tool.description or f"CUBI capability: {capability_id}",
        permission=canonical_permission_for(tool.tool_name),
        scope=scope,
        service_binding=service_binding,
        side_effect=side_effect,
        approval_mode=approval_mode,
        idempotent=side_effect == "none",
        revision_required=revision_required,
        input_schema=tool.input_schema,
        output_schema=output_schema,
        supported_hosts=resolved_hosts,
    )


def register_tools_as_capabilities(
    registry: CapabilityRegistry,
    tools: tuple[AIActionToolDefinition, ...],
    *,
    version: str = "1.0",
    executor_factory=None,
    hosts: tuple[str, ...] | None = None,
    approval_gate=None,
) -> tuple[CapabilityContract, ...]:
    """Register AI action tools as Gateway capabilities.

    Each tool becomes a CapabilityContract with "qoder" in supported_hosts.
    The executor_factory creates a Callable that bridges Gateway invocations
    to the AI action tool's execute method. If not provided, a passthrough
    executor is used that returns the tool's output schema.

    ``approval_gate`` is what a write is bridged *through*: see
    :func:`_gated_executor`. ``executor_factory`` still wins when a caller supplies one, which is
    how a test composes its own seam.
    """
    contracts: list[CapabilityContract] = []

    for tool in tools:
        contract = _tool_to_contract(tool, version=version, hosts=hosts)
        if executor_factory is not None:
            executor = executor_factory(tool)
        elif tool.requires_human_approval:
            executor = _gated_executor(tool, contract, approval_gate)
        else:
            executor = _make_executor(tool, contract, approval_gate)
        registry.register(contract, executor)
        contracts.append(contract)

    return tuple(contracts)


def _make_executor(
    tool: AIActionToolDefinition,
    contract: CapabilityContract | None = None,
    approval_gate=None,
) -> CapabilityExecutor:
    """Create a Gateway executor that delegates to the AI action tool.

    Reads only. A ``side_effect == "none"`` tool answers from the handler because nothing it can
    return needs a human's consent, and its grant was already decided by the Gateway authorizer at
    ``ai_gateway.py:605``. A tool that requires approval does not come through here: the contract's
    own ``service_binding`` says ``ai_action_runtime.propose:<id>``, and
    :func:`_gated_executor` is what makes that binding the code path instead of a caption.
    """

    def execute(
        contract: CapabilityContract,
        principal: GatewayPrincipal,
        payload: Mapping[str, object],
        idempotency_key: str | None,
    ) -> dict[str, object]:
        from .ai_action_boundary import AIActionProposal
        from .ai_action_runtime import AIActionRuntimeContext

        revision_id = principal.revision_id or "0"
        context = AIActionRuntimeContext(
            tenant_id=principal.tenant_id,
            project_id=principal.project_id or "",
            project_revision_id=revision_id,
            subject_id=principal.subject_id,
            roles=frozenset(principal.roles),
            account_type=principal.account_type,
        )
        # The Gateway checks the JSON shape; the tool's own validator and scope
        # check are what turn that shape into an authoritative request. Skipping
        # them would let a connector reference a foreign record that the web
        # surface refuses, because the assistant path runs both before mutating.
        try:
            validated = dict(tool.validate_payload(payload))
            if tool.validate_scope is not None:
                tool.validate_scope(validated, context)
            proposal = AIActionProposal(
                tenant_id=principal.tenant_id,
                project_id=principal.project_id or "",
                proposal_id=idempotency_key or str(uuid4()),
                tool_name=tool.tool_name,
                action=tool.action,
                requires_human_approval=tool.requires_human_approval,
                requested_by=principal.subject_id,
                project_revision_id=revision_id,
                resource_domain=tool.resource_domain,
            )
            proposal.validate()
            result = tool.execute(validated, proposal, proposal.proposal_id, context)
        except AIActionRuntimeError as exc:
            # A refusal the tool raised itself is an answer the host can act on. The
            # gateway flattens anything else into GATEWAY_EXECUTION_FAILED, which hides
            # a stale revision or a scope denial behind a generic failure; the code
            # shape bound in gateway_refusal_code is what keeps free text out of it.
            raise AIGatewayError(gateway_refusal_code(exc)) from exc

        return dict(result)

    return execute


def _gated_executor(
    tool: AIActionToolDefinition,
    contract: CapabilityContract,
    approval_gate,
) -> CapabilityExecutor:
    """The write path: the proposal/approval runtime decides whether the handler ever runs.

    ``approval_gate`` is a :class:`~.qoder_hosted_approval.HostedWriteApprovalGate`. When a
    composition registers a write with no gate, invoking it raises
    ``AI_ACTION_APPROVAL_SURFACE_UNAVAILABLE`` rather than mutating - the bypass this unit exists to
    remove must not survive as a default.
    """

    from .qoder_hosted_approval import unapproved_write_executor

    if approval_gate is None:
        return unapproved_write_executor(tool, contract)
    return approval_gate.executor(tool, contract)


def register_all_tools_for_qoder(
    registry: CapabilityRegistry,
    *,
    version: str = "1.0",
    approval_gate=None,
    **tool_dependencies,
) -> tuple[CapabilityContract, ...]:
    """Build all AI action tools and register them for the Qoder host.

    This is the main entry point for connecting the AI action tool registry
    to the Gateway with Qoder host support.
    """
    from .ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
    from .backend_p0.transactions import SQLiteTransactionManager

    tools = build_ai_action_tools(**tool_dependencies)
    return register_tools_as_capabilities(
        registry, tools, version=version, approval_gate=approval_gate
    )


def register_qoder_agent_capabilities(
    registry: CapabilityRegistry,
    *,
    client: object | None,
    version: str = "1.0",
    approval_gate=None,
) -> tuple[CapabilityContract, ...]:
    """Register the reverse direction, and only when a credential is deployed.

    ``client=None`` is the disabled state: the registry gains nothing, so there
    is nothing to discover, nothing to invoke, and no path to the platform. The
    contracts are internal-only, so a Qoder connector can never use CUBI to
    drive another Qoder agent.

    The four agent tools declare ``requires_human_approval=True``, so they are gated exactly like
    the CUBI-side writes: ``approval_gate`` carries the same ``AIActionRuntime`` the platform's own
    approval surfaces use, and a composition that omits it can register them but not run them.
    """

    if client is None:
        return ()
    from .qoder_agent_bridge import build_qoder_agent_tools

    tools = build_qoder_agent_tools(client)
    return register_tools_as_capabilities(
        registry, tools, version=version, hosts=("internal",), approval_gate=approval_gate
    )


__all__ = [
    "register_all_tools_for_qoder",
    "register_qoder_agent_capabilities",
    "register_tools_as_capabilities",
]
