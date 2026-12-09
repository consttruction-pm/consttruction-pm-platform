"""Tests for management.report AI Action tool."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

import pytest

from construction_pm.ai_action_management_report_tools import (
    ManagementReportDependencies,
    build_management_report_tool,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import (
    AuthorizationContext,
    RoleBasedAuthorizationPolicy,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager


TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
USER_ID = "user-1"


@pytest.fixture
def scope() -> BackendScope:
    return BackendScope(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        project_revision=1,
    )


@pytest.fixture
def auth_context() -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        user_id=USER_ID,
        roles=frozenset({"planner"}),
    )


@pytest.fixture
def connection() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return conn


def _mock_evm_api():
    api = MagicMock()
    api.summary.return_value = {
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
    api.tree.return_value = [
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
    svc.list_logs.return_value = []
    return svc


def _mock_baseline_repo():
    repo = MagicMock()
    repo.list.return_value = []
    return repo


def _mock_baseline_activity_repo():
    return MagicMock()


def _mock_baseline_update_api():
    api = MagicMock()
    return api


def _build_deps():
    return ManagementReportDependencies(
        earned_value_read_api=_mock_evm_api(),
        wbs_api=_mock_wbs_api(),
        capacity_read_api=_mock_capacity_api(),
        leveling_log_service=_mock_leveling_service(),
        baseline_repository=_mock_baseline_repo(),
        baseline_activity_repository=_mock_baseline_activity_repo(),
        baseline_update_api=_mock_baseline_update_api(),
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
        tool_name = tool["tool_name"] if isinstance(tool, dict) else tool.tool_name
        if tool_name == name:
            return tool
    raise KeyError(name)


def _get_attr(tool, attr: str):
    return tool[attr] if isinstance(tool, dict) else getattr(tool, attr)


class TestManagementReportTool:
    def test_tool_is_registered(self):
        tools = _build_tools()
        names = {_get_attr(t, "tool_name") for t in tools}
        assert "management.report" in names

    def test_does_not_require_approval(self):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        assert _get_attr(tool, "requires_human_approval") is False

    def test_report_contains_evm_data(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert result["kind"] == "management_report"
        assert "earned_value" in result["sections"]
        evm = result["sections"]["earned_value"]
        assert evm["cost_performance_index"] == 1.05
        assert evm["schedule_performance_index"] == 0.95

    def test_report_contains_wbs_data(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert "wbs" in result["sections"]
        assert result["sections"]["wbs"]["node_count"] == 2

    def test_report_contains_resource_capacity(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert "resource_capacity" in result["sections"]
        assert result["sections"]["resource_capacity"]["segment_count"] == 1

    def test_report_contains_leveling_data(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert "resource_leveling" in result["sections"]

    def test_report_contains_baseline_variance(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert "baseline_variance" in result["sections"]
        assert result["sections"]["baseline_variance"]["baseline_count"] == 0

    def test_health_indicators_computed(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert "health_indicators" in result
        assert "cost_on_track" in result["health_indicators"]
        assert "schedule_slightly_behind" in result["health_indicators"]

    def test_report_type_in_response(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"report_type": "project_health"},
        )
        assert result["report_type"] == "project_health"

    def test_validates_payload(self):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        error, _ = _get_attr(tool, "validate_payload")({"report_type": 123})
        assert error == "report_type_must_be_string"
        error, _ = _get_attr(tool, "validate_payload")(None)
        assert error is None

    def test_section_count_matches(self, scope, auth_context):
        tools = _build_tools()
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert result["section_count"] == len(result["sections"])
        assert result["section_count"] == 5

    def test_omits_section_when_dependency_missing(self, scope, auth_context):
        deps = ManagementReportDependencies(
            earned_value_read_api=_mock_evm_api(),
        )
        tools = _build_tools(deps)
        tool = _find_tool(tools, "management.report")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert "earned_value" in result["sections"]
        assert "wbs" not in result["sections"]
        assert "resource_capacity" not in result["sections"]
        assert result["section_count"] == 1
