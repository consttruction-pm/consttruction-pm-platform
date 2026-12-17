"""Tests for Qoder capability registration bridge."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from construction_pm.ai_action_runtime import AIActionToolDefinition
from construction_pm.ai_gateway import (
    CapabilityContract,
    CapabilityRegistry,
    GatewayPrincipal,
)
from construction_pm.qoder_capability_registration import (
    register_tools_as_capabilities,
    _tool_to_contract,
)
from construction_pm.qoder_host_adapter import QODER_HOST_ID


def _make_tool(
    *,
    tool_name: str = "evm.summary",
    action: str = "read",
    resource_domain: str = "earned_value",
    requires_human_approval: bool = False,
) -> AIActionToolDefinition:
    return AIActionToolDefinition(
        tool_name=tool_name,
        action=action,
        resource_domain=resource_domain,
        requires_human_approval=requires_human_approval,
        validate_payload=lambda p: p,
        validate_scope=lambda p, c: None,
        execute=lambda p, pr, ik, c: {"result": "ok"},
        description=f"Test tool: {tool_name}",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )


class TestToolToContract:
    """Test conversion from AI action tool to Gateway contract."""

    def test_read_tool_becomes_no_side_effect(self):
        tool = _make_tool(action="read")
        contract = _tool_to_contract(tool)

        assert contract.side_effect == "none"
        assert contract.approval_mode == "none"

    def test_write_tool_becomes_write_side_effect(self):
        tool = _make_tool(action="write", requires_human_approval=True)
        contract = _tool_to_contract(tool)

        assert contract.side_effect == "write"
        assert contract.approval_mode == "human"

    def test_contract_includes_qoder_host(self):
        tool = _make_tool()
        contract = _tool_to_contract(tool)

        assert QODER_HOST_ID in contract.supported_hosts
        assert "internal" in contract.supported_hosts

    def test_contract_preserves_tool_name(self):
        tool = _make_tool(tool_name="project.comparison")
        contract = _tool_to_contract(tool)

        assert contract.capability_id == "project.comparison"

    def test_contract_has_input_schema(self):
        tool = _make_tool()
        contract = _tool_to_contract(tool)

        assert contract.input_schema["type"] == "object"

    def test_write_tool_requires_revision(self):
        tool = _make_tool(action="write", requires_human_approval=True)
        contract = _tool_to_contract(tool)

        assert contract.revision_required is True

    def test_read_tool_no_revision_required(self):
        tool = _make_tool(action="read")
        contract = _tool_to_contract(tool)

        assert contract.revision_required is False


class TestRegisterToolsAsCapabilities:
    """Test registration of tools into Gateway registry."""

    def test_register_single_tool(self):
        registry = CapabilityRegistry()
        tool = _make_tool()

        contracts = register_tools_as_capabilities(registry, (tool,))

        assert len(contracts) == 1
        assert contracts[0].capability_id == "evm.summary"
        assert QODER_HOST_ID in contracts[0].supported_hosts

    def test_register_multiple_tools(self):
        registry = CapabilityRegistry()
        tools = (
            _make_tool(tool_name="evm.summary"),
            _make_tool(tool_name="schedule.critical_path"),
            _make_tool(tool_name="project.comparison"),
        )

        contracts = register_tools_as_capabilities(registry, tools)

        assert len(contracts) == 3
        capability_ids = {c.capability_id for c in contracts}
        # The contract id is the tool name verbatim, so a Registry row and the
        # ``tools/list`` entry an agent sees can never drift apart.
        assert capability_ids == {
            "evm.summary",
            "schedule.critical_path",
            "project.comparison",
        }

    def test_registered_tools_are_discoverable(self):
        registry = CapabilityRegistry()
        tool = _make_tool()
        register_tools_as_capabilities(registry, (tool,))

        contract = registry.get("evm.summary", "1.0")
        assert contract is not None
        assert QODER_HOST_ID in contract.supported_hosts

    def test_registered_tools_have_executors(self):
        registry = CapabilityRegistry()
        tool = _make_tool()
        register_tools_as_capabilities(registry, (tool,))

        executor = registry.executor(("evm.summary", "1.0"))
        assert executor is not None
        assert callable(executor)

    def test_custom_version(self):
        registry = CapabilityRegistry()
        tool = _make_tool()

        contracts = register_tools_as_capabilities(registry, (tool,), version="2.0")

        assert contracts[0].version == "2.0"
        contract = registry.get("evm.summary", "2.0")
        assert contract is not None

    def test_duplicate_registration_raises(self):
        registry = CapabilityRegistry()
        tool = _make_tool()
        register_tools_as_capabilities(registry, (tool,))

        with pytest.raises(Exception):
            register_tools_as_capabilities(registry, (tool,))
