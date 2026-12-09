"""Tests for the authenticated activity calendar assignment boundary."""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    CalendarPersistenceError,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.calendar_snapshot_repository import (
    SQLiteCalendarSnapshotRepository,
)
from construction_pm.p6_calendar_assignment_api import (
    P6_CALENDAR_ASSIGNMENT_API_VERSION,
    P6CalendarAssignmentAPI,
    P6CalendarAssignmentAPIError,
)
from construction_pm.scheduling.calendar import WorkingCalendar
from construction_pm.scheduling.calendar_periods import CalendarTimePeriodFactors
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

TENANT_ID = "T-1"
PROJECT_ID = "P-1"
REVISION = 7


def _scope() -> BackendScope:
    return BackendScope(TENANT_ID, PROJECT_ID, REVISION)


def _auth(role: str = "project_admin") -> AuthorizationContext:
    return AuthorizationContext(TENANT_ID, PROJECT_ID, "U-1", frozenset({role}))


def _definition() -> WorkingCalendar:
    return WorkingCalendar(
        working_weekdays=frozenset({0, 1, 2, 3, 4}),
        holidays=frozenset({date(2026, 3, 21)}),
        time_period_factors=CalendarTimePeriodFactors(
            hours_per_day=Decimal("8"),
            hours_per_week=Decimal("40"),
            hours_per_month=Decimal("176"),
            hours_per_year=Decimal("2080"),
        ),
    )


@pytest.fixture
def setup():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    scope = _scope()

    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(
            scope=scope,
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
            scope=scope,
            activity_id="A-1",
            name="Excavation",
            duration_value=Decimal("8"),
            duration_unit=DurationUnit.WORKING_DAY,
            wbs_id="WBS-1",
        ),
        expected_revision=0,
    )
    calendars = SQLiteCalendarMasterRepository(conn)
    snapshots = SQLiteCalendarSnapshotRepository(conn)
    schedulable = calendars.save(
        CalendarMaster(scope, "CAL-1", "1", "working-day", "Project Calendar")
    )
    snapshots.save(schedulable, _definition())
    calendars.save(CalendarMaster(scope, "CAL-BARE", "1", "working-day", "Bare"))
    conn.commit()

    api = P6CalendarAssignmentAPI(
        assignment_repository=SQLiteCalendarAssignmentRepository(conn),
        calendar_repository=calendars,
        snapshot_repository=snapshots,
        activity_repository=SQLiteActivityMasterRepository(conn),
        authorization_policy=default_project_policy(),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    return {"api": api, "conn": conn}


def test_assign_activity_to_schedulable_calendar(setup) -> None:
    result = setup["api"].assign(
        _scope(),
        activity_id="A-1",
        calendar_id="CAL-1",
        calendar_version="1",
        auth_context=_auth(),
    )

    assert result["contract_version"] == P6_CALENDAR_ASSIGNMENT_API_VERSION
    assert result["assignment"] == {
        "activity_id": "A-1",
        "calendar_id": "CAL-1",
        "calendar_version": "1",
        "record_revision": 1,
    }
    stored = setup["api"].get(_scope(), "A-1", auth_context=_auth())
    assert stored["assignment"]["calendar_id"] == "CAL-1"


def test_reassignment_requires_the_record_revision_it_read(setup) -> None:
    api = setup["api"]
    api.assign(
        _scope(),
        activity_id="A-1",
        calendar_id="CAL-1",
        calendar_version="1",
        auth_context=_auth(),
    )

    with pytest.raises(CalendarPersistenceError, match="REVISION_CONFLICT"):
        api.assign(
            _scope(),
            activity_id="A-1",
            calendar_id="CAL-1",
            calendar_version="1",
            auth_context=_auth(),
        )

    replaced = api.assign(
        _scope(),
        activity_id="A-1",
        calendar_id="CAL-1",
        calendar_version="1",
        auth_context=_auth(),
        expected_revision=1,
    )
    assert replaced["assignment"]["record_revision"] == 2


def test_reject_missing_activity(setup) -> None:
    with pytest.raises(P6CalendarAssignmentAPIError) as exc_info:
        setup["api"].assign(
            _scope(),
            activity_id="A-404",
            calendar_id="CAL-1",
            calendar_version="1",
            auth_context=_auth(),
        )
    assert "ACTIVITY_NOT_FOUND" in str(exc_info.value)


def test_reject_missing_calendar(setup) -> None:
    with pytest.raises(P6CalendarAssignmentAPIError) as exc_info:
        setup["api"].assign(
            _scope(),
            activity_id="A-1",
            calendar_id="CAL-404",
            calendar_version="1",
            auth_context=_auth(),
        )
    assert "CALENDAR_NOT_FOUND" in str(exc_info.value)


def test_reject_calendar_without_a_stored_definition(setup) -> None:
    with pytest.raises(P6CalendarAssignmentAPIError) as exc_info:
        setup["api"].assign(
            _scope(),
            activity_id="A-1",
            calendar_id="CAL-BARE",
            calendar_version="1",
            auth_context=_auth(),
        )
    assert "DEFINITION_MISSING" in str(exc_info.value)
    assert setup["api"].get(_scope(), "A-1", auth_context=_auth()) is None


def test_reject_reader(setup) -> None:
    with pytest.raises(AuthorizationError):
        setup["api"].assign(
            _scope(),
            activity_id="A-1",
            calendar_id="CAL-1",
            calendar_version="1",
            auth_context=_auth("viewer"),
        )


def test_reject_cross_scope(setup) -> None:
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        setup["api"].assign(
            _scope(),
            activity_id="A-1",
            calendar_id="CAL-1",
            calendar_version="1",
            auth_context=AuthorizationContext(
                "T-2", PROJECT_ID, "U-1", frozenset({"project_admin"})
            ),
        )


def test_reject_invalid_expected_revision(setup) -> None:
    with pytest.raises(P6CalendarAssignmentAPIError) as exc_info:
        setup["api"].assign(
            _scope(),
            activity_id="A-1",
            calendar_id="CAL-1",
            calendar_version="1",
            auth_context=_auth(),
            expected_revision=-1,
        )
    assert "EXPECTED_REVISION_INVALID" in str(exc_info.value)


def test_list_returns_every_assignment_in_scope(setup) -> None:
    api = setup["api"]
    api.assign(
        _scope(),
        activity_id="A-1",
        calendar_id="CAL-1",
        calendar_version="1",
        auth_context=_auth(),
    )

    listing = api.list(_scope(), auth_context=_auth("viewer"))

    assert listing["kind"] == "activity_calendar_assignment_catalog"
    assert [item["activity_id"] for item in listing["assignments"]] == ["A-1"]
