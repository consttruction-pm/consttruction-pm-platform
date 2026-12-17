"""Tests for the management.report AI Action tool.

The tool is built through :func:`build_ai_action_tools`, so every case here runs
the calling convention the assistant actually uses: a payload, a proposal, an
idempotency key and the authenticated runtime context. The mocks name the
methods the real read APIs expose, because a mock of a method no service has
proves nothing about whether a report section can be filled.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_management_report_tools import (
    ManagementReportDependencies,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.backend_p0.transactions import SQLiteTransactionManager


TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
USER_ID = "user-1"
REVISION = 1

EVM_INPUTS = {"baseline_id": "BL-1", "data_date": "2026-01-31", "currency": "USD"}


@pytest.fixture
def context() -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        subject_id=USER_ID,
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        project_revision_id=str(REVISION),
        roles=frozenset({"planner"}),
    )


def _mock_evm_api():
    api = MagicMock()
    api.get.return_value = {
        "cost_performance_index": 1.05,
        "schedule_performance_index": 0.95,
        "budget_at_completion": Decimal("100000"),
        "earned_value": Decimal("50000"),
        "actual_cost": Decimal("47500"),
        "planned_value": Decimal("52500"),
        "cost_variance": Decimal("2500"),
        "schedule_variance": Decimal("-2500"),
    }
    return api


def _mock_wbs_api():
    api = MagicMock()
    api.list.return_value = [
        {"wbs_id": "WBS-1", "name": "Root", "parent_wbs_id": None},
        {"wbs_id": "WBS-2", "name": "Phase 1", "parent_wbs_id": "WBS-1"},
    ]
    return api


def _mock_capacity_api():
    api = MagicMock()
    api.list_segments.return_value = [
        {"resource_id": "R-1", "period": "2026-01", "planned_units": 160},
    ]
    return api


def _mock_leveling_service():
    svc = MagicMock()
    svc.list_logs.return_value = {
        "contract_version": "leveling-log.v1",
        "kind": "leveling_log_list",
        "logs": [{"log_id": "LOG-1", "verdict": "feasible"}],
    }
    return svc


def _mock_baseline_repo():
    repo = MagicMock()
    repo.list.return_value = []
    return repo


def _build_deps():
    return ManagementReportDependencies(
        earned_value_read_api=_mock_evm_api(),
        wbs_api=_mock_wbs_api(),
        capacity_read_api=_mock_capacity_api(),
        leveling_log_service=_mock_leveling_service(),
        baseline_repository=_mock_baseline_repo(),
        baseline_activity_repository=MagicMock(),
        baseline_update_api=MagicMock(),
    )


def _build_tools(deps=None):
    if deps is None:
        deps = _build_deps()
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    transaction_manager = SQLiteTransactionManager(connection)
    return build_ai_action_tools(
        idempotency_store=None,
        transaction_manager=transaction_manager,
        management_report=deps,
    )


def _find_tool(tools, name: str):
    for tool in tools:
        if tool.tool_name == name:
            return tool
    raise KeyError(name)


def _proposal(tool: object) -> AIActionProposal:
    return AIActionProposal(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        proposal_id="proposal-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=USER_ID,
        project_revision_id=str(REVISION),
        resource_domain=tool.resource_domain,
    )


def _run(tool, context, payload=None):
    validated = dict(tool.validate_payload(dict(payload or {})))
    return tool.execute(validated, _proposal(tool), "idem-1", context)


class TestManagementReportTool:
    def test_tool_is_registered(self):
        tools = _build_tools()
        assert "management.report" in {tool.tool_name for tool in tools}

    def test_does_not_require_approval(self):
        tool = _find_tool(_build_tools(), "management.report")
        assert tool.requires_human_approval is False
        assert tool.action == "read"

    def test_advertises_a_schema_the_gateway_can_validate(self):
        tool = _find_tool(_build_tools(), "management.report")
        assert tool.description
        assert tool.input_schema["type"] == "object"
        assert "baseline_id" in tool.input_schema["properties"]

    def test_report_contains_evm_data(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert result["kind"] == "management_report"
        evm = result["sections"]["earned_value"]
        assert evm["cost_performance_index"] == 1.05
        assert evm["schedule_performance_index"] == 0.95
        assert result["sections_omitted"] == {}

    def test_evm_read_receives_the_baseline_and_data_date(self, context):
        deps = _build_deps()
        tool = _find_tool(_build_tools(deps), "management.report")
        _run(tool, context, EVM_INPUTS)
        args, kwargs = deps.earned_value_read_api.get.call_args
        assert args[1] == "BL-1"
        assert kwargs["currency"] == "USD"
        assert kwargs["auth_context"].user_id == USER_ID

    def test_report_contains_wbs_data(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert result["sections"]["wbs"]["node_count"] == 2

    def test_report_contains_resource_capacity(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert result["sections"]["resource_capacity"]["segment_count"] == 1

    def test_report_contains_leveling_data(self, context):
        deps = _build_deps()
        tool = _find_tool(_build_tools(deps), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert result["sections"]["resource_leveling"]["log_count"] == 1
        # The log service decides who may read by the actor, so the tool cannot
        # leave the identity out of the call.
        assert (
            deps.leveling_log_service.list_logs.call_args.kwargs["actor_user_id"]
            == USER_ID
        )

    def test_report_contains_baseline_variance(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert result["sections"]["baseline_variance"]["baseline_count"] == 0

    def test_health_indicators_computed(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert "cost_on_track" in result["health_indicators"]
        assert "schedule_slightly_behind" in result["health_indicators"]

    def test_report_type_in_response(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context, {"report_type": "project_health"})
        assert result["report_type"] == "project_health"

    def test_validates_payload(self):
        tool = _find_tool(_build_tools(), "management.report")
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.validate_payload({"report_type": 123})
        assert "report_type_must_be_string" in str(refused.value)
        assert tool.validate_payload({}) == {}

    def test_partial_earned_value_inputs_are_refused(self):
        tool = _find_tool(_build_tools(), "management.report")
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.validate_payload({"baseline_id": "BL-1"})
        assert "earned_value_inputs_incomplete" in str(refused.value)

    def test_section_count_matches(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert result["section_count"] == len(result["sections"])
        assert result["section_count"] == 5

    def test_missing_dependency_is_named_not_hidden(self, context):
        deps = ManagementReportDependencies(earned_value_read_api=_mock_evm_api())
        tool = _find_tool(_build_tools(deps), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert "earned_value" in result["sections"]
        assert result["section_count"] == 1
        assert set(result["sections_omitted"]) == {
            "wbs",
            "resource_capacity",
            "resource_leveling",
            "baseline_variance",
        }
        assert result["sections_omitted"]["wbs"] == "wbs_source_not_wired"

    def test_earned_value_without_inputs_reports_the_gap(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        result = _run(tool, context)
        assert "earned_value" not in result["sections"]
        assert result["sections_omitted"]["earned_value"] == (
            "earned_value_inputs_missing"
        )
        assert result["health_indicators"] == []

    def test_a_failing_read_is_reported_as_a_failure(self, context):
        deps = _build_deps()
        deps.wbs_api.list.side_effect = RuntimeError("WBS_STORE_UNAVAILABLE")
        tool = _find_tool(_build_tools(deps), "management.report")
        result = _run(tool, context, EVM_INPUTS)
        assert "wbs" not in result["sections"]
        assert result["sections_omitted"]["wbs"] == "wbs_read_failed:RuntimeError"

    def test_a_proposal_from_another_project_is_refused(self, context):
        tool = _find_tool(_build_tools(), "management.report")
        proposal = _proposal(tool)
        moved = AIActionProposal(
            tenant_id=proposal.tenant_id,
            project_id="project-2",
            proposal_id=proposal.proposal_id,
            tool_name=proposal.tool_name,
            action=proposal.action,
            requires_human_approval=proposal.requires_human_approval,
            requested_by=proposal.requested_by,
            project_revision_id=proposal.project_revision_id,
            resource_domain=proposal.resource_domain,
        )
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute(dict(EVM_INPUTS), moved, "idem-1", context)
        assert "SCOPE_MISMATCH" in str(refused.value)
