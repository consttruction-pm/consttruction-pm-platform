"""Tests for project.data_date.read and project.data_date.update AI Action tools."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from typing import Any

import pytest

from construction_pm.ai_action_data_date_tools import (
    DataDateReadDependencies,
    DataDateUpdateDependencies,
    build_project_data_date_read_tool,
    build_project_data_date_update_tool,
)
from construction_pm.ai_action_runtime import AIActionRuntime, SQLiteAIActionRuntimeStore
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import (
    AuthorizationContext,
    Permission,
    RoleBasedAuthorizationPolicy,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_schedule_snapshot_publication_api import (
    P6ScheduleSnapshotPublicationAPI,
)
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettings,
    SQLiteProjectScheduleSettingsRepository,
)
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarMasterRepository,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.calendar_context import CalendarReference
from construction_pm.scheduling.calendar_system import CalendarSystem
from construction_pm.scheduling.schedule_options import ScheduleOptions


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
    # Save a calendar so the settings repository can reference it
    from construction_pm.calendar_master_repository import CalendarMaster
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
def settings_repository(connection: sqlite3.Connection) -> SQLiteProjectScheduleSettingsRepository:
    return SQLiteProjectScheduleSettingsRepository(connection)


@pytest.fixture
def schedule_publication_api(
    calendar_repository: SQLiteCalendarMasterRepository,
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    connection: sqlite3.Connection,
) -> P6ScheduleSnapshotPublicationAPI:
    policy = default_project_policy()
    return P6ScheduleSnapshotPublicationAPI(
        publisher=None,  # Not needed for settings operations
        authorization_policy=policy,
        project_schedule_settings_repository=settings_repository,
        calendar_repository=calendar_repository,
        checkout_lease=None,
    )


@pytest.fixture
def transaction_manager(connection: sqlite3.Connection) -> SQLiteTransactionManager:
    return SQLiteTransactionManager(connection)


@pytest.fixture
def idempotency_store(connection: sqlite3.Connection) -> SQLiteAIActionRuntimeStore:
    store = SQLiteAIActionRuntimeStore(connection)
    store.initialize()
    return store


def _seed_settings(
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    scope: BackendScope,
    data_date: date | None = None,
) -> ProjectScheduleSettings:
    from construction_pm.scheduling.schedule_options import ScheduleMode

    settings = ProjectScheduleSettings(
        scope=scope,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference(
            calendar_id="cal-1",
            calendar_version="1",
            kind="working-day",
            system=CalendarSystem.GREGORIAN,
        ),
        project_start=date(2024, 1, 1),
        project_finish=date(2024, 12, 31),
        schedule_options=ScheduleOptions(
            mode=ScheduleMode.EARLIEST,
            data_date=data_date,
        ),
        project_leveling_priority=50,
        record_revision=0,
    )
    return settings_repository.save(settings, expected_revision=0)


def test_data_date_read_tool_is_registered() -> None:
    conn = sqlite3.connect(":memory:")
    tm = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    store.initialize()

    tools = build_ai_action_tools(
        idempotency_store=store,
        transaction_manager=tm,
        data_date_read=DataDateReadDependencies(
            schedule_publication_api=None,  # type: ignore[arg-type]
        ),
    )
    tool_names = [t.tool_name if hasattr(t, "tool_name") else t["tool_name"] for t in tools]
    assert "project.data_date.read" in tool_names


def test_data_date_update_tool_is_registered() -> None:
    conn = sqlite3.connect(":memory:")
    tm = SQLiteTransactionManager(conn)
    store = SQLiteAIActionRuntimeStore(conn)
    store.initialize()

    tools = build_ai_action_tools(
        idempotency_store=store,
        transaction_manager=tm,
        data_date_update=DataDateUpdateDependencies(
            schedule_publication_api=None,  # type: ignore[arg-type]
        ),
    )
    tool_names = [t.tool_name if hasattr(t, "tool_name") else t["tool_name"] for t in tools]
    assert "project.data_date.update" in tool_names


def test_data_date_read_returns_none_when_no_settings(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    connection: sqlite3.Connection,
    calendar_repository: SQLiteCalendarMasterRepository,
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_project_data_date_read_tool(
        data_date_read=DataDateReadDependencies(
            schedule_publication_api=schedule_publication_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    result = tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload=None,
    )
    assert result["data_date"] is None
    assert result["has_settings"] is False


def test_data_date_read_returns_current_data_date(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    connection: sqlite3.Connection,
    calendar_repository: SQLiteCalendarMasterRepository,
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    _seed_settings(settings_repository, scope, data_date=date(2024, 6, 15))

    tool = build_project_data_date_read_tool(
        data_date_read=DataDateReadDependencies(
            schedule_publication_api=schedule_publication_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    result = tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload=None,
    )
    assert result["data_date"] == "2024-06-15"
    assert result["has_settings"] is True


def test_data_date_update_changes_data_date(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    connection: sqlite3.Connection,
    calendar_repository: SQLiteCalendarMasterRepository,
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    _seed_settings(settings_repository, scope, data_date=date(2024, 6, 15))

    tool = build_project_data_date_update_tool(
        data_date_update=DataDateUpdateDependencies(
            schedule_publication_api=schedule_publication_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )

    # Validate payload
    verdict, _ = tool["validate_payload"]({"data_date": "2024-07-01"})
    assert verdict is None

    # Execute update
    result = tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload={"data_date": "2024-07-01"},
    )
    assert result["data_date"] == "2024-07-01"
    assert result["record_revision"] == 2

    # Verify the change persisted
    read_tool = build_project_data_date_read_tool(
        data_date_read=DataDateReadDependencies(
            schedule_publication_api=schedule_publication_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    read_result = read_tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload=None,
    )
    assert read_result["data_date"] == "2024-07-01"


def test_data_date_update_validates_payload(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    connection: sqlite3.Connection,
    calendar_repository: SQLiteCalendarMasterRepository,
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_project_data_date_update_tool(
        data_date_update=DataDateUpdateDependencies(
            schedule_publication_api=schedule_publication_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )

    # Missing payload
    verdict, _ = tool["validate_payload"](None)
    assert verdict == "payload_required"

    # Missing data_date
    verdict, _ = tool["validate_payload"]({})
    assert verdict == "data_date_required"

    # Invalid format
    verdict, _ = tool["validate_payload"]({"data_date": "not-a-date"})
    assert verdict == "invalid_data_date_format"


def test_data_date_update_requires_approval(
    connection: sqlite3.Connection,
    calendar_repository: SQLiteCalendarMasterRepository,
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_project_data_date_update_tool(
        data_date_update=DataDateUpdateDependencies(
            schedule_publication_api=schedule_publication_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    assert tool["requires_human_approval"] is True


def test_data_date_read_does_not_require_approval(
    connection: sqlite3.Connection,
    calendar_repository: SQLiteCalendarMasterRepository,
    settings_repository: SQLiteProjectScheduleSettingsRepository,
    schedule_publication_api: P6ScheduleSnapshotPublicationAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    tool = build_project_data_date_read_tool(
        data_date_read=DataDateReadDependencies(
            schedule_publication_api=schedule_publication_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    assert tool["requires_human_approval"] is False


class _PartialSettingsAPI:
    """Publication API stub that returns a settings payload with option fields omitted.

    `_settings_dto` emits every field, so this shape is unreachable through
    schedule_publication_api.get_settings today. The rebuild in
    ai_action_data_date_tools.py used lowercase fallback names ("earliest",
    "start_float", "project_default", "date_based") that no shipped enum carries, so
    any partial payload raised ValueError. Help v26 (engineering-v26 pages.txt:32043-32048, printed p. 78 of 187) decides the one
    behaviourally visible field: an absent relationship-lag entry means Successor.
    """

    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.saved: ProjectScheduleSettings | None = None
        self.project_schedule_settings_repository = None

    def get_settings(self, scope, *, auth_context):
        return self.payload

    def save_settings(self, scope, *, settings, expected_revision, auth_context):
        self.saved = settings
        return {
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "record_revision": expected_revision + 1,
        }


def _settings_payload(schedule_options: dict) -> dict:
    return {
        "kind": "project_schedule_settings",
        "scope": {
            "tenant_id": TENANT_ID,
            "project_id": PROJECT_ID,
            "project_revision": 1,
        },
        "record_revision": 3,
        "mode": AuthoritativeScheduleMode.DATE_BASED.value,
        "project_calendar": {
            "calendar_id": "cal-1",
            "calendar_version": "1",
            "kind": "working-day",
            "system": CalendarSystem.GREGORIAN.value,
        },
        "project_start": "2024-01-01",
        "project_finish": "2024-12-31",
        "schedule_options": schedule_options,
        "project_leveling_priority": 50,
    }


def _run_update(schedule_options: dict):
    from construction_pm.scheduling.calendar_context import RelationshipLagCalendar  # noqa: F401

    api = _PartialSettingsAPI(_settings_payload(schedule_options))
    tool = build_project_data_date_update_tool(
        data_date_update=DataDateUpdateDependencies(schedule_publication_api=api),
        idempotency_store=None,
        transaction_manager=None,
    )
    result = tool["execute"](
        scope=BackendScope(
            tenant_id=TENANT_ID, project_id=PROJECT_ID, project_revision=1
        ),
        auth_context=AuthorizationContext(
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            user_id=USER_ID,
            roles=frozenset({"planner"}),
        ),
        payload={"data_date": "2024-07-01"},
    )
    return api, result


def test_data_date_update_survives_a_partial_options_payload() -> None:
    from construction_pm.scheduling.calendar_context import RelationshipLagCalendar
    from construction_pm.scheduling.schedule_options import (
        CriticalActivityPathType,
        OutOfSequenceScheduleType,
        ScheduleMode,
        StartToStartLagCalculationType,
        TotalFloatCalculationType,
    )

    api, result = _run_update({})
    assert result["data_date"] == "2024-07-01"
    options = api.saved.schedule_options
    assert options.data_date == date(2024, 7, 1)
    assert options.relationship_lag_calendar is RelationshipLagCalendar.SUCCESSOR
    assert options.mode is ScheduleMode.EARLIEST
    assert options.compute_total_float_type is TotalFloatCalculationType.START_FLOAT
    assert options.critical_activity_path_type is CriticalActivityPathType.CRITICAL_FLOAT
    assert options.out_of_sequence_schedule_type is OutOfSequenceScheduleType.RETAINED_LOGIC
    assert (
        options.start_to_start_lag_calculation_type is StartToStartLagCalculationType.EARLY_START
    )
    assert api.saved.mode is AuthoritativeScheduleMode.DATE_BASED
    assert api.saved.schedule_options is options


def test_data_date_update_keeps_a_stored_lag_calendar_choice() -> None:
    from construction_pm.scheduling.calendar_context import RelationshipLagCalendar
    from construction_pm.scheduling.schedule_options import CriticalActivityPathType

    api, _result = _run_update(
        {
            "relationship_lag_calendar": RelationshipLagCalendar.PROJECT_DEFAULT.value,
            "critical_activity_path_type": CriticalActivityPathType.LONGEST_PATH.value,
        }
    )
    options = api.saved.schedule_options
    assert options.relationship_lag_calendar is RelationshipLagCalendar.PROJECT_DEFAULT
    assert options.critical_activity_path_type is CriticalActivityPathType.LONGEST_PATH
