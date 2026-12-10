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

from .ai_action_runtime import AIActionToolDefinition
from .ai_action_tool_registry import build_ai_action_tools
from .ai_gateway import (
    CapabilityContract,
    CapabilityExecutor,
    CapabilityRegistry,
    GatewayPrincipal,
)
from .qoder_host_adapter import QODER_HOST_ID


_SIDE_EFFECT_MAP = {
    "read": "none",
    "write": "write",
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
    "activity.update": "project.write",
    "baseline.capture": "project.write",
    "baseline.variance": "project.read",
    "evm.summary": "project.read",
    "form_approval_status": "form.read",
    "form_clone": "form.create",
    "form_compare_versions": "form.read",
    "form_create": "form.create",
    "form_export": "form.export",
    "form_library_search": "form.read",
    "form_list": "form.read",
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
    "form_update": "form.design",
    "form_validate": "form.read",
    "form_workflow": "form.review",
    "project.comparison": "project.read",
    "project.plan.create": "project.write",
    "relationship.create": "project.write",
    "relationship.delete": "project.write",
    "relationship.update": "project.write",
    "resource.assignment.create": "project.write",
    "resource.capacity": "project.read",
    "resource.leveling": "project.schedule",
    "schedule.critical_path": "project.read",
    "wbs.tree": "project.read",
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
) -> CapabilityContract:
    """Convert an AI action tool definition to a Gateway capability contract."""
    side_effect = _SIDE_EFFECT_MAP.get(tool.action, "none")
    approval_mode = "human" if tool.requires_human_approval else "none"

    hosts = (QODER_HOST_ID, "internal")
    if extra_hosts:
        hosts = tuple(dict.fromkeys(hosts + extra_hosts))

    service_binding = (
        f"ai_action_runtime.propose:{tool.tool_name}"
        if side_effect != "none"
        else f"ai_action_runtime.read:{tool.tool_name}"
    )

    scope = "tenant/project"
    revision_required = tool.action in ("write", "destructive")

    # The tool name is the contract id, verbatim: Workstream A fixes the tool
    # identifiers (``form_create`` ... ``form_report_provenance``) and an agent
    # must see in ``tools/list`` exactly the id the Registry documents.
    capability_id = tool.tool_name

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
        idempotent=True,
        revision_required=revision_required,
        input_schema=tool.input_schema,
        output_schema={"type": "object", "additionalProperties": True},
        supported_hosts=hosts,
    )


def register_tools_as_capabilities(
    registry: CapabilityRegistry,
    tools: tuple[AIActionToolDefinition, ...],
    *,
    version: str = "1.0",
    executor_factory=None,
) -> tuple[CapabilityContract, ...]:
    """Register AI action tools as Gateway capabilities.

    Each tool becomes a CapabilityContract with "qoder" in supported_hosts.
    The executor_factory creates a Callable that bridges Gateway invocations
    to the AI action tool's execute method. If not provided, a passthrough
    executor is used that returns the tool's output schema.
    """
    contracts: list[CapabilityContract] = []

    for tool in tools:
        contract = _tool_to_contract(tool, version=version)
        executor = _make_executor(tool) if executor_factory is None else executor_factory(tool)
        registry.register(contract, executor)
        contracts.append(contract)

    return tuple(contracts)


def _make_executor(tool: AIActionToolDefinition) -> CapabilityExecutor:
    """Create a Gateway executor that delegates to the AI action tool."""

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
        return dict(result)

    return execute


def register_all_tools_for_qoder(
    registry: CapabilityRegistry,
    *,
    version: str = "1.0",
    **tool_dependencies,
) -> tuple[CapabilityContract, ...]:
    """Build all AI action tools and register them for the Qoder host.

    This is the main entry point for connecting the AI action tool registry
    to the Gateway with Qoder host support.
    """
    from .ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
    from .backend_p0.transactions import SQLiteTransactionManager

    tools = build_ai_action_tools(**tool_dependencies)
    return register_tools_as_capabilities(registry, tools, version=version)


__all__ = [
    "register_all_tools_for_qoder",
    "register_tools_as_capabilities",
]
