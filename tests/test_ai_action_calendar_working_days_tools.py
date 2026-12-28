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
from construction_pm.p6_calendar_api import (
    P6_CALENDAR_DEFINITION_VERSION,
    P6CalendarAPI,
)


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

    # The platform cannot seal a definition without a working week, so the tool must not
    # accept a holidays-only payload and then fail inside the API.
    verdict, _ = tool["validate_payload"]({"calendar_id": "cal-1", "holidays": ["2026-03-21"]})
    assert verdict == "working_weekdays_required"

    # A write that names no revision cannot be checked against the stored record.
    verdict, _ = tool["validate_payload"]({"calendar_id": "cal-1", "working_weekdays": [0, 1, 2, 3, 4]})
    assert verdict == "expected_revision_required"

    verdict, _ = tool["validate_payload"](
        {"calendar_id": "cal-1", "working_weekdays": [0, 1, 2, 3, 4], "expected_revision": 1}
    )
    assert verdict is None


def _update_tool(
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
):
    return build_calendar_working_days_update_tool(
        calendar_working_days_update=CalendarWorkingDaysUpdateDependencies(
            calendar_api=calendar_api,
        ),
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )


def test_the_working_days_write_stores_the_week_the_calendar_reads_back(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    """The tool runs against the real calendar API, not a stand-in.

    Before this test existed the tool had never been executed anywhere: its ``execute`` called
    ``calendar_api.update_definition``, a method ``P6CalendarAPI`` does not define, so every call
    would have raised ``AttributeError`` inside a production or preview composition that both mount
    this id. The assertions below are the contract the tool now keeps with the platform's own
    definition path.
    """

    tool = _update_tool(calendar_api, transaction_manager, idempotency_store)

    result = tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload={
            "calendar_id": "cal-1",
            "calendar_version": "1",
            "expected_revision": 1,
            "working_weekdays": [0, 1, 2, 3, 5],
            "holidays": ["2026-03-21"],
        },
    )

    assert result["kind"] == "calendar_definition_stored"
    assert result["contract_version"] == P6_CALENDAR_DEFINITION_VERSION
    assert result["schedulable"] is True
    assert result["calendar_id"] == "cal-1"
    assert result["scope"] == {
        "tenant_id": TENANT_ID,
        "project_id": PROJECT_ID,
        "project_revision": 1,
    }
    assert result["definition"]["working_weekdays"] == [0, 1, 2, 3, 5]
    assert result["definition"]["holidays"] == ["2026-03-21"]

    # Read-back through the same API the web designer uses: the write really landed.
    stored = calendar_api.get_definition(
        scope, "cal-1", "1", auth_context=auth_context
    )
    assert stored["definition"]["working_weekdays"] == [0, 1, 2, 3, 5]
    assert stored["schedulable"] is True


def test_an_identical_resubmit_changes_nothing_after_the_first_write(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    """Repeat execution (§3): the second call is a no-op, not a second definition.

    The revision the caller must present is the one the first write produced, because
    ``save_definition`` checks ``expected_revision`` before it compares the payload - so an
    unchanged resubmit cannot create a row, and the calendar keeps a single stored version.
    """

    tool = _update_tool(calendar_api, transaction_manager, idempotency_store)
    payload = {
        "calendar_id": "cal-1",
        "calendar_version": "1",
        "working_weekdays": [0, 1, 2, 3, 4],
        "holidays": [],
    }

    first = tool["execute"](scope=scope, auth_context=auth_context, payload={**payload, "expected_revision": 1})
    after_first = calendar_api.get(scope, "cal-1", "1", auth_context=auth_context)
    second = tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload={**payload, "expected_revision": after_first["record_revision"]},
    )
    after_second = calendar_api.get(scope, "cal-1", "1", auth_context=auth_context)

    assert second["definition"] == first["definition"]
    assert second["record_revision"] == after_second["record_revision"]
    assert after_second["record_revision"] == after_first["record_revision"]


def test_a_different_week_on_a_sealed_calendar_is_refused_and_leaves_the_definition(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    """The immutability the platform enforces, now part of the tool's stated contract.

    A definition a schedule snapshot already references cannot be rewritten, so this write is a
    seal rather than an update. The refusal has to reach the caller as a refusal, and the stored
    definition has to be the one the first call wrote.
    """

    from construction_pm.calendar_master_repository import CalendarPersistenceError

    tool = _update_tool(calendar_api, transaction_manager, idempotency_store)
    tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload={
            "calendar_id": "cal-1",
            "calendar_version": "1",
            "expected_revision": 1,
            "working_weekdays": [0, 1, 2, 3, 4],
        },
    )
    revision = calendar_api.get(scope, "cal-1", "1", auth_context=auth_context)["record_revision"]

    with pytest.raises(CalendarPersistenceError) as refused:
        tool["execute"](
            scope=scope,
            auth_context=auth_context,
            payload={
                "calendar_id": "cal-1",
                "calendar_version": "1",
                "expected_revision": revision,
                "working_weekdays": [1, 2, 3, 4, 5],
            },
        )
    assert "CALENDAR_DEFINITION_IMMUTABLE" in str(refused.value)

    assert calendar_api.get_definition(
        scope, "cal-1", "1", auth_context=auth_context
    )["definition"]["working_weekdays"] == [0, 1, 2, 3, 4]


def test_a_stale_revision_is_refused_before_anything_is_stored(
    scope: BackendScope,
    auth_context: AuthorizationContext,
    calendar_api: P6CalendarAPI,
    transaction_manager: SQLiteTransactionManager,
    idempotency_store: SQLiteAIActionRuntimeStore,
) -> None:
    from construction_pm.calendar_master_repository import CalendarPersistenceError

    tool = _update_tool(calendar_api, transaction_manager, idempotency_store)
    tool["execute"](
        scope=scope,
        auth_context=auth_context,
        payload={
            "calendar_id": "cal-1",
            "calendar_version": "1",
            "expected_revision": 1,
            "working_weekdays": [0, 1, 2, 3, 4],
        },
    )

    with pytest.raises(CalendarPersistenceError) as refused:
        tool["execute"](
            scope=scope,
            auth_context=auth_context,
            payload={
                "calendar_id": "cal-1",
                "calendar_version": "1",
                "expected_revision": 1,  # the revision the caller saw, not the current one
                "working_weekdays": [0, 1, 2, 3, 4],
            },
        )
    assert "REVISION_CONFLICT" in str(refused.value)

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
