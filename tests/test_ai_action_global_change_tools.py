"""Tests for global_change.preview, global_change.execute, and change.history.read AI Action tools."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_global_change_tools import (
    GlobalChangeExecuteDependencies,
    GlobalChangeReadDependencies,
    build_change_history_read_tool,
    build_global_change_execute_tool,
    build_global_change_preview_tool,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import (
    AuthorizationContext,
    RoleBasedAuthorizationPolicy,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.global_change_api import (
    CONTRACT_VERSION,
    GlobalChangeError,
    GlobalChangeService,
)
from construction_pm.global_change_persistence import (
    ActivityMasterProjectRevisionSource,
    SQLiteGlobalChangeStore,
)
from construction_pm.scheduling.activity import ActivityStatus, ActivityType
from construction_pm.scheduling.time_duration import DurationUnit


TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
USER_ID = "user-1"
REVISION = 1


class FixedClock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def now(self) -> datetime:
        return self.moment


def make_activity(index: int, **overrides) -> ActivityMaster:
    payload = dict(
        scope=BackendScope(TENANT_ID, PROJECT_ID, REVISION),
        activity_id=f"A-{index:03d}",
        duration_value=Decimal("4"),
        duration_unit=DurationUnit.WORKING_DAY,
        actual_start=date(2026, 9, 21),
        record_revision=1,
        name=f"Activity {index}",
        activity_type=ActivityType.TASK_DEPENDENT,
        status=ActivityStatus.NOT_STARTED,
        percent_complete=0.0,
    )
    payload.update(overrides)
    return ActivityMaster(**payload)


def make_plan(**overrides) -> dict[str, Any]:
    payload = {
        "contract_version": CONTRACT_VERSION,
        "subject": "activities",
        "filter": {
            "match": "all",
            "conditions": [
                {"field": "activity_type", "operator": "equals", "value": "Task Dependent"}
            ],
        },
        "action": {
            "kind": "assign",
            "assignments": [{"field": "duration_value", "operator": "add", "value": "2"}],
        },
        "expected_revision": REVISION,
        "preview_limit": 50,
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def scope() -> BackendScope:
    return BackendScope(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        project_revision=REVISION,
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


@pytest.fixture
def env(connection: sqlite3.Connection):
    activities = SQLiteActivityMasterRepository(connection)
    store = SQLiteGlobalChangeStore(connection)
    store.initialize()
    clock = FixedClock(datetime(2026, 12, 7, 12, 0, 0))
    for index in range(1, 6):
        activities.save(make_activity(index), expected_revision=0)
    service = GlobalChangeService(
        activities=activities,
        store=store,
        revisions=ActivityMasterProjectRevisionSource(connection),
        clock=clock,
    )
    transaction_manager = SQLiteTransactionManager(connection)
    return type("Env", (), {
        "connection": connection,
        "activities": activities,
        "store": store,
        "clock": clock,
        "service": service,
        "transaction_manager": transaction_manager,
    })()


def _build_tools(env):
    return build_ai_action_tools(
        idempotency_store=None,
        transaction_manager=env.transaction_manager,
        global_change_read=GlobalChangeReadDependencies(service=env.service),
        global_change_execute=GlobalChangeExecuteDependencies(service=env.service),
    )


def _find_tool(tools, name: str):
    for tool in tools:
        tool_name = tool["tool_name"] if isinstance(tool, dict) else tool.tool_name
        if tool_name == name:
            return tool
    raise KeyError(name)


def _get_attr(tool, attr: str):
    return tool[attr] if isinstance(tool, dict) else getattr(tool, attr)


class TestGlobalChangePreviewTool:
    def test_tool_is_registered(self, env):
        tools = _build_tools(env)
        names = {_get_attr(t, "tool_name") for t in tools}
        assert "global_change.preview" in names

    def test_does_not_require_approval(self, env):
        tools = _build_tools(env)
        tool = _find_tool(tools, "global_change.preview")
        assert _get_attr(tool, "requires_human_approval") is False

    def test_preview_returns_token_and_rows(self, env, scope, auth_context):
        tools = _build_tools(env)
        tool = _find_tool(tools, "global_change.preview")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"plan": make_plan()},
        )
        assert result["kind"] == "global_change_preview"
        assert result["preview_token"]
        assert result["matched_count"] == 5
        assert result["affected_count"] == 5
        assert len(result["rows"]) == 5

    def test_preview_validates_payload(self, env, scope, auth_context):
        tools = _build_tools(env)
        tool = _find_tool(tools, "global_change.preview")
        error, _ = _get_attr(tool, "validate_payload")(None)
        assert error == "payload_required"
        error, _ = _get_attr(tool, "validate_payload")({})
        assert error == "plan_required"
        error, _ = _get_attr(tool, "validate_payload")({"plan": "not_a_dict"})
        assert error == "plan_must_be_object"

    def test_preview_no_match_raises(self, env, scope, auth_context):
        tools = _build_tools(env)
        tool = _find_tool(tools, "global_change.preview")
        with pytest.raises(GlobalChangeError, match="GLOBAL_CHANGE_NO_MATCHES"):
            _get_attr(tool, "execute")(
                scope=scope,
                auth_context=auth_context,
                payload={
                    "plan": make_plan(
                        filter={
                            "match": "all",
                            "conditions": [
                                {"field": "status", "operator": "equals", "value": "Completed"}
                            ],
                        }
                    )
                },
            )


class TestGlobalChangeExecuteTool:
    def test_tool_is_registered(self, env):
        tools = _build_tools(env)
        names = {_get_attr(t, "tool_name") for t in tools}
        assert "global_change.execute" in names

    def test_requires_approval(self, env):
        tools = _build_tools(env)
        tool = _find_tool(tools, "global_change.execute")
        assert _get_attr(tool, "requires_human_approval") is True

    def test_execute_applies_preview(self, env, scope, auth_context):
        tools = _build_tools(env)
        preview_tool = _find_tool(tools, "global_change.preview")
        execute_tool = _find_tool(tools, "global_change.execute")

        preview_result = _get_attr(preview_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"plan": make_plan()},
        )
        token = preview_result["preview_token"]

        result = _get_attr(execute_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"preview_token": token},
        )
        assert result["status"] == "applied"
        assert result["affected_count"] == 5
        assert len(result["entries"]) == 5

    def test_execute_validates_payload(self, env):
        tools = _build_tools(env)
        tool = _find_tool(tools, "global_change.execute")
        error, _ = _get_attr(tool, "validate_payload")(None)
        assert error == "payload_required"
        error, _ = _get_attr(tool, "validate_payload")({})
        assert error == "preview_token_required"

    def test_execute_rejects_unknown_token(self, env, scope, auth_context):
        tools = _build_tools(env)
        execute_tool = _find_tool(tools, "global_change.execute")
        with pytest.raises(GlobalChangeError, match="GLOBAL_CHANGE_PREVIEW_UNKNOWN"):
            _get_attr(execute_tool, "execute")(
                scope=scope,
                auth_context=auth_context,
                payload={"preview_token": "nonexistent-token"},
            )


class TestChangeHistoryReadTool:
    def test_tool_is_registered(self, env):
        tools = _build_tools(env)
        names = {_get_attr(t, "tool_name") for t in tools}
        assert "change.history.read" in names

    def test_does_not_require_approval(self, env):
        tools = _build_tools(env)
        tool = _find_tool(tools, "change.history.read")
        assert _get_attr(tool, "requires_human_approval") is False

    def test_history_empty_initially(self, env, scope, auth_context):
        tools = _build_tools(env)
        tool = _find_tool(tools, "change.history.read")
        result = _get_attr(tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert result["kind"] == "global_change_run_list"
        assert result["count"] == 0
        assert result["runs"] == []

    def test_history_shows_applied_run(self, env, scope, auth_context):
        tools = _build_tools(env)
        preview_tool = _find_tool(tools, "global_change.preview")
        execute_tool = _find_tool(tools, "global_change.execute")
        history_tool = _find_tool(tools, "change.history.read")

        preview_result = _get_attr(preview_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"plan": make_plan()},
        )
        _get_attr(execute_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"preview_token": preview_result["preview_token"]},
        )

        result = _get_attr(history_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload=None,
        )
        assert result["count"] == 1
        assert result["runs"][0]["status"] == "applied"
        assert result["runs"][0]["affected_count"] == 5

    def test_history_read_single_run(self, env, scope, auth_context):
        tools = _build_tools(env)
        preview_tool = _find_tool(tools, "global_change.preview")
        execute_tool = _find_tool(tools, "global_change.execute")
        history_tool = _find_tool(tools, "change.history.read")

        preview_result = _get_attr(preview_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"plan": make_plan()},
        )
        execute_result = _get_attr(execute_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"preview_token": preview_result["preview_token"]},
        )
        run_id = execute_result["run_id"]

        result = _get_attr(history_tool, "execute")(
            scope=scope,
            auth_context=auth_context,
            payload={"run_id": run_id},
        )
        assert result["run_id"] == run_id
        assert result["kind"] == "global_change_run"
        assert "plan" in result
        assert len(result["entries"]) == 5

    def test_history_validates_payload(self, env):
        tools = _build_tools(env)
        tool = _find_tool(tools, "change.history.read")
        error, _ = _get_attr(tool, "validate_payload")({"run_id": 123})
        assert error == "run_id_must_be_string"
        error, _ = _get_attr(tool, "validate_payload")({"limit": "bad"})
        assert error == "limit_must_be_integer"
        error, _ = _get_attr(tool, "validate_payload")({"limit": 0})
        assert error == "limit_out_of_range"
        error, _ = _get_attr(tool, "validate_payload")({"limit": 201})
        assert error == "limit_out_of_range"
