"""Tests for the AI action calendar assignment tool — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_calendar_tools import (
    build_activity_calendar_assign_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.calendar_snapshot_repository import (
    SQLiteCalendarSnapshotRepository,
)
from construction_pm.p6_calendar_assignment_api import P6CalendarAssignmentAPI
from construction_pm.scheduling.calendar import WorkingCalendar
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
SCOPE = BackendScope(TENANT_ID, PROJECT_ID, REVISION)
PAYLOAD = {
    "activity_id": "A1000",
    "calendar_id": "CAL-1",
    "calendar_version": "1",
}


def _context() -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id="user-1",
        project_revision_id=str(REVISION),
        roles=frozenset({"project_admin"}),
    )


def _auth() -> AuthorizationContext:
    return AuthorizationContext(
        TENANT_ID, PROJECT_ID, "user-1", frozenset({"project_admin"})
    )


def _api(connection: sqlite3.Connection) -> P6CalendarAssignmentAPI:
    return P6CalendarAssignmentAPI(
        assignment_repository=SQLiteCalendarAssignmentRepository(connection),
        calendar_repository=SQLiteCalendarMasterRepository(connection),
        snapshot_repository=SQLiteCalendarSnapshotRepository(connection),
        activity_repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=default_project_policy(),
        transaction_manager=None,
    )


@pytest.fixture
def setup(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "test.db"))
    conn.execute("PRAGMA foreign_keys = ON")
    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(
            scope=SCOPE,
            wbs_id="WBS-1",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
        ),
        expected_revision=0,
    )
    SQLiteActivityMasterRepository(conn).save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A1000",
            name="Excavation",
            duration_value=Decimal("8"),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id="WBS-1",
        ),
        expected_revision=0,
    )
    calendars = SQLiteCalendarMasterRepository(conn)
    schedulable = calendars.save(
        CalendarMaster(SCOPE, "CAL-1", "1", "working-day", "Project Calendar")
    )
    SQLiteCalendarSnapshotRepository(conn).save(
        schedulable, WorkingCalendar(working_weekdays=frozenset({0, 1, 2, 3, 4}))
    )
    calendars.save(CalendarMaster(SCOPE, "CAL-BARE", "1", "working-day", "Bare"))
    conn.commit()

    api = _api(conn)
    tool = build_activity_calendar_assign_tool(
        calendar_assignment_api=api,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    yield {"conn": conn, "api": api, "tool": tool}
    conn.close()


def test_valid_payload_is_trimmed(setup) -> None:
    padded = {key: f" {value} " for key, value in PAYLOAD.items()}
    assert setup["tool"].validate_payload(padded) == PAYLOAD


def test_reject_unknown_field(setup) -> None:
    with pytest.raises(ValueError, match="ACTIVITY_CALENDAR_ASSIGN_PAYLOAD_INVALID"):
        setup["tool"].validate_payload({**PAYLOAD, "force": True})


def test_reject_missing_field(setup) -> None:
    payload = dict(PAYLOAD)
    payload.pop("calendar_version")
    with pytest.raises(ValueError, match="ACTIVITY_CALENDAR_ASSIGN_PAYLOAD_INVALID"):
        setup["tool"].validate_payload(payload)


def test_reject_blank_text(setup) -> None:
    with pytest.raises(ValueError, match="TEXT_FIELD_INVALID"):
        setup["tool"].validate_payload({**PAYLOAD, "calendar_id": "  "})


def test_scope_rejects_missing_activity(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["tool"].validate_scope({**PAYLOAD, "activity_id": "A9999"}, _context())
    assert "ACTIVITY_NOT_FOUND" in str(exc_info.value)


def test_scope_rejects_missing_calendar(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["tool"].validate_scope({**PAYLOAD, "calendar_id": "CAL-404"}, _context())
    assert "CALENDAR_NOT_FOUND" in str(exc_info.value)


def test_scope_rejects_calendar_without_definition(setup) -> None:
    with pytest.raises(AIActionRuntimeError) as exc_info:
        setup["tool"].validate_scope({**PAYLOAD, "calendar_id": "CAL-BARE"}, _context())
    assert "DEFINITION_MISSING" in str(exc_info.value)


def test_reject_split_connection_wiring(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "one.db"))
    other = sqlite3.connect(str(tmp_path / "two.db"))
    with pytest.raises(AIActionRuntimeError) as exc_info:
        build_activity_calendar_assign_tool(
            calendar_assignment_api=_api(conn),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(other),
            transaction_manager=SQLiteTransactionManager(conn),
        )
    assert "CONNECTION_MISMATCH" in str(exc_info.value)


def test_assignment_round_trip_through_the_boundary(setup) -> None:
    result = setup["api"].assign(
        SCOPE,
        activity_id="A1000",
        calendar_id="CAL-1",
        calendar_version="1",
        auth_context=_auth(),
    )

    assert result["assignment"]["record_revision"] == 1
    stored = setup["api"].assignment_repository.get_activity(SCOPE, "A1000")
    assert stored is not None
    assert stored.calendar_id == "CAL-1"
    assert stored.calendar_version == "1"
