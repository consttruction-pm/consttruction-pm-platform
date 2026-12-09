"""Tests for calendar.read and calendar.working_days.update AI Action tools."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.ai_action_calendar_working_days_tools import (
    CalendarReadDependencies,
    CalendarWorkingDaysUpdateDependencies,
    build_calendar_read_tool,
    build_calendar_working_days_update_tool,
)
from construction_pm.ai_action_runtime import SQLiteAIActionRuntimeStore
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarMasterRepository,
)
from construction_pm.p6_calendar_api import P6CalendarAPI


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


@pytest.fixture
def calendar_repository(connection: sqlite3.Connection, scope: BackendScope) -> SQLiteCalendarMasterRepository:
    repo = SQLiteCalendarMasterRepository(connection)
    calendar = CalendarMaster(
        scope=scope,
        calendar_id="cal-1",
        calendar_version="1",
        kind="working-day",
        name="Standard",
        base_calendar_id=None,
        base_calendar_version=None,
    )
    repo.save(calendar, expected_revision=0)
    return repo


@pytest.fixture
def calendar_api(
    calendar_repository: SQLiteCalendarMasterRepository,
    connection: sqlite3.Connection,
) -> P6CalendarAPI:
    from construction_pm.calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
    policy = default_project_policy()
    return P6CalendarAPI(
        calendar_repository,
        SQLiteCalendarSnapshotRepository(connection),
        None,  # exception_repository
        policy,
        work_hours_repository=None,
        transaction_manager=SQLiteTransactionManager(connection),
    )


@pytest.fixture
def transaction_manager(connection: sqlite3.Connection) -> SQLiteTransactionManager:
    return SQLiteTransactionManager(connection)


@pytest.fixture
def idempotency_store(connection: sqlite3.Connection) -> SQLiteAIActionRuntimeStore:
    store = SQLiteAIActionRuntimeStore(connection)
    store.initialize()
    return store


def test_calendar_read_tool_is_registered() -> None:
    conn = sqlite3.connect(":memory:")
    tm = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    store.initialize()

    tools = build_ai_action_tools(
        idempotency_store=store,
        transaction_manager=tm,
        calendar_read=CalendarReadDependencies(
            calendar_api=None,  # type: ignore[arg-type]
        ),
    )
    tool_names = [t.tool_name if hasattr(t, "tool_name") else t["tool_name"] for t in tools]
    assert "calendar.read" in tool_names


def test_calendar_working_days_update_tool_is_registered() -> None:
    conn = sqlite3.connect(":memory:")
    tm = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    store.initialize()

    tools = build_ai_action_tools(
        idempotency_store=store,
        transaction_manager=tm,
        calendar_working_days_update=CalendarWorkingDaysUpdateDependencies(
            calendar_api=None,  # type: ignore[arg-type]
        ),
    )
    tool_names = [t.tool_name if hasattr(t, "tool_name") else t["tool_name"] for t in tools]
    assert "calendar.working_days.update" in tool_names


def test_calendar_read_returns_calendar(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_calendar_read_tool(
        calendar_read=CalendarReadDependencies(
            calendar_api=calendar_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )

    result = tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload={"calendar_id": "cal-1", "calendar_version": "1"},
    )

    assert result["found"] is True
    assert result["calendar_id"] == "cal-1"
    assert result["calendar_version"] == "1"
    assert result["name"] == "Standard"


def test_calendar_read_returns_not_found(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_calendar_read_tool(
        calendar_read=CalendarReadDependencies(
            calendar_api=calendar_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )

    result = tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload={"calendar_id": "nonexistent", "calendar_version": "1"},
    )

    assert result["found"] is False


def test_calendar_read_validates_payload(
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_calendar_read_tool(
        calendar_read=CalendarReadDependencies(
            calendar_api=calendar_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )

    # Missing payload
    verdict, _ = tool["validate_payload"](None)
    assert verdict == "payload_required"

    # Missing calendar_id
    verdict, _ = tool["validate_payload"]({})
    assert verdict == "calendar_id_required"


def test_calendar_working_days_update_validates_payload(
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_calendar_working_days_update_tool(
        calendar_working_days_update=CalendarWorkingDaysUpdateDependencies(
            calendar_api=calendar_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )

    # Missing payload
    verdict, _ = tool["validate_payload"](None)
    assert verdict == "payload_required"

    # Missing calendar_id
    verdict, _ = tool["validate_payload"]({"working_weekdays": [0, 1, 2, 3, 4]})
    assert verdict == "calendar_id_required"

    # No changes specified
    verdict, _ = tool["validate_payload"]({"calendar_id": "cal-1"})
    assert verdict == "no_changes_specified"


def test_calendar_read_does_not_require_approval(
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_calendar_read_tool(
        calendar_read=CalendarReadDependencies(
            calendar_api=calendar_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    assert tool["requires_human_approval"] is False


def test_calendar_working_days_update_requires_approval(
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_calendar_working_days_update_tool(
        calendar_working_days_update=CalendarWorkingDaysUpdateDependencies(
            calendar_api=calendar_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    assert tool["requires_human_approval"] is True
