"""Register AI action tools as Gateway capabilities for the Qoder host.

This module bridges the AI action tool registry to the Universal AI Gateway,
creating CapabilityContracts with "qoder" in supported_hosts so the Qoder
host adapter can discover and invoke them.

The bridge is one-directional: AI action tools → Gateway capabilities.
It does not modify the original tool definitions or the AI action runtime.
"""
from __future__ import annotations

from typing import Mapping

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

    capability_id = tool.tool_name.replace("_", "-")

    return CapabilityContract(
        capability_id=capability_id,
        version=version,
        title=capability_id.replace(".", " ").replace("-", " ").title(),
        description=tool.description or f"CUBI capability: {capability_id}",
        permission=f"{tool.resource_domain}.{tool.action}",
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

        context = AIActionRuntimeContext(
            tenant_id=principal.tenant_id,
            project_id=principal.project_id or "",
            project_revision_id=principal.revision_id or "0",
            subject_id=principal.subject_id,
            roles=frozenset(principal.roles),
        )

        proposal = AIActionProposal(
            tenant_id=principal.tenant_id,
            project_id=principal.project_id or "",
            project_revision_id=principal.revision_id or "0",
            requested_by=principal.subject_id,
            tool_name=tool.tool_name,
            payload=dict(payload),
        )

        result = tool.execute(payload, proposal, idempotency_key or "", context)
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
