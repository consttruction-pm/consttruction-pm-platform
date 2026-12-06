import sqlite3
from dataclasses import replace
from datetime import date, time
from unittest.mock import Mock
from decimal import Decimal

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    RoleBasedAuthorizationPolicy,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.calendar_exception_repository import CalendarException, SQLiteCalendarExceptionRepository, EXCEPTION_NONWORK
from construction_pm.calendar_master_repository import (
    ActivityCalendarAssignmentMaster,
    CalendarPersistenceError,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.p6_resource_master_repository import SQLiteP6ResourceRepository
from construction_pm.calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
from construction_pm.calendar_work_hours_repository import SQLiteCalendarWorkHourRepository, CalendarWorkHourRule
from construction_pm.p6_calendar_api import (
    P6_CALENDAR_API_VERSION,
    P6CalendarAPI,
    P6CalendarAPIError,
    P6CalendarCreateRequest,
)
from construction_pm.scheduling.calendar import WorkingCalendar
from construction_pm.scheduling.time_calendar import WorkingTimeCalendar
from construction_pm.scheduling.calendar_periods import CalendarTimePeriodFactors
from construction_pm.scheduling.calendar_system import CalendarSystem


def _scope(revision: int = 7) -> BackendScope:
    return BackendScope("T-1", "P-1", revision)


def _auth(role: str = "planner") -> AuthorizationContext:
    return AuthorizationContext("T-1", "P-1", "U-1", frozenset({role}))


def _api(policy=None):
    conn = sqlite3.connect(":memory:")
    master = SQLiteCalendarMasterRepository(conn)
    snapshot = SQLiteCalendarSnapshotRepository(conn)
    exceptions = SQLiteCalendarExceptionRepository(conn)
    work_hours = SQLiteCalendarWorkHourRepository(conn)
    return P6CalendarAPI(
        master,
        snapshot,
        exceptions,
        default_project_policy() if policy is None else policy,
        work_hours,
        SQLiteTransactionManager(conn),
    ), conn


def _definition() -> WorkingCalendar:
    return WorkingCalendar(
        working_weekdays=frozenset({0, 1, 2, 3, 4}),
        holidays=frozenset({date(2026, 3, 21)}),
        system=CalendarSystem.JALALI,
        time_period_factors=CalendarTimePeriodFactors(
            hours_per_day=Decimal("8"), hours_per_week=Decimal("40"),
            hours_per_month=Decimal("176"), hours_per_year=Decimal("2080"),
        ),
    )


def _time_definition() -> WorkingTimeCalendar:
    intervals = ((time(8), time(12)), (time(13), time(17)))
    return WorkingTimeCalendar(
        holidays=frozenset({date(2026, 3, 21)}),
        daily_intervals={weekday: intervals for weekday in range(5)},
    )


def _request(calendar_id: str, version: str = "1", calendar_type: str = "project", expected_revision: int | None = 0) -> P6CalendarCreateRequest:
    return P6CalendarCreateRequest(
        P6_CALENDAR_API_VERSION, calendar_id, version, calendar_type,
        "working-day", "Calendar", expected_revision,
    )


def test_create_list_and_get_expose_explicit_p6_calendar_type():
    api, _ = _api()
    created = api.create(_scope(), _request("CAL-P"), auth_context=_auth())
    assert created["calendar_type"] == "project"
    assert api.get(_scope(), "CAL-P", "1", auth_context=_auth())["calendar_type"] == "project"
    assert api.list(_scope(), auth_context=_auth())["calendars"][0]["calendar_id"] == "CAL-P"


@pytest.mark.parametrize("calendar_type", ["global", "resource", "project"])
def test_all_p6_calendar_types_are_accepted(calendar_type):
    api, _ = _api()
    created = api.create(_scope(), _request(f"CAL-{calendar_type}", calendar_type=calendar_type), auth_context=_auth())
    assert created["calendar_type"] == calendar_type


def test_invalid_calendar_type_is_rejected():
    api, _ = _api()
    with pytest.raises(ValueError, match="INVALID_CALENDAR_TYPE"):
        api.create(_scope(), _request("CAL-X", calendar_type="other"), auth_context=_auth())


def test_update_has_explicit_crud_boundary_and_revision_check():
    api, _ = _api()
    created = api.create(_scope(), _request("CAL-U"), auth_context=_auth())
    request = P6CalendarCreateRequest(
        P6_CALENDAR_API_VERSION, "CAL-U", "1", "resource",
        "working-time", "Updated", created["record_revision"],
    )
    updated = api.update(_scope(), request, auth_context=_auth())
    assert updated["record_revision"] == 2
    assert updated["calendar_type"] == "resource"
    assert updated["kind"] == "working-time"
    with pytest.raises(ValueError, match="REVISION_CONFLICT"):
        api.update(_scope(), request, auth_context=_auth())


def test_update_rejects_kind_change_when_snapshot_exists():
    api, _ = _api()
    api.create(_scope(), _request("CAL-K"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-K", "1")
    api.snapshot_repository.save(source, _definition())
    request = P6CalendarCreateRequest(
        P6_CALENDAR_API_VERSION, "CAL-K", "1", "project",
        "working-time", "Changed", 1,
    )
    with pytest.raises(ValueError, match="CALENDAR_SNAPSHOT_KIND_CONFLICT"):
        api.update(_scope(), request, auth_context=_auth())
    assert api.calendar_repository.get(_scope(), "CAL-K", "1").kind == "working-day"


def _seeded(api, calendar_id: str, *, calendar_type: str = "project", kind: str = "working-day"):
    api.create(_scope(), _request(calendar_id, calendar_type=calendar_type), auth_context=_auth())
    stored = api.calendar_repository.get(_scope(), calendar_id, "1")
    if kind != stored.kind:
        stored = api.calendar_repository.save(replace(stored, kind=kind), 1)
    api.snapshot_repository.save(stored, _definition() if kind == "working-day" else _time_definition())
    return stored


def test_update_sets_preserves_and_clears_the_inherited_base_calendar():
    api, _ = _api()
    _seeded(api, "CAL-GLOBAL", calendar_type="global")
    _seeded(api, "CAL-PRJ")

    linked = api.update(
        _scope(),
        P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-PRJ", "1", "project", "working-day",
            "Renamed", 1, "CAL-GLOBAL", "1",
        ),
        auth_context=_auth(),
    )
    assert linked["base_calendar_id"] == "CAL-GLOBAL"
    assert linked["base_calendar_version"] == "1"

    preserved = api.update(
        _scope(),
        P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-PRJ", "1", "project", "working-day",
            "Renamed again", linked["record_revision"], "CAL-GLOBAL", "1",
        ),
        auth_context=_auth(),
    )
    assert preserved["base_calendar_id"] == "CAL-GLOBAL"
    assert preserved["name"] == "Renamed again"

    cleared = api.update(
        _scope(),
        P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-PRJ", "1", "project", "working-day",
            "Standalone", preserved["record_revision"],
        ),
        auth_context=_auth(),
    )
    assert cleared["base_calendar_id"] is None
    assert cleared["base_calendar_version"] is None


def test_update_rejects_self_reference_and_inheritance_cycle():
    api, _ = _api()
    _seeded(api, "CAL-A")
    _seeded(api, "CAL-B")
    api.update(
        _scope(),
        P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-B", "1", "project", "working-day",
            "B inherits A", 1, "CAL-A", "1",
        ),
        auth_context=_auth(),
    )

    with pytest.raises(P6CalendarAPIError, match="CALENDAR_BASE_SELF_REFERENCE"):
        api.update(
            _scope(),
            P6CalendarCreateRequest(
                P6_CALENDAR_API_VERSION, "CAL-A", "1", "project", "working-day",
                "A inherits A", 1, "CAL-A", "1",
            ),
            auth_context=_auth(),
        )

    with pytest.raises(P6CalendarAPIError, match="CALENDAR_BASE_CYCLE"):
        api.update(
            _scope(),
            P6CalendarCreateRequest(
                P6_CALENDAR_API_VERSION, "CAL-A", "1", "project", "working-day",
                "A inherits B", 1, "CAL-B", "1",
            ),
            auth_context=_auth(),
        )
    assert api.calendar_repository.get(_scope(), "CAL-A", "1").base_calendar_id is None


def test_update_base_reference_requires_a_stored_same_kind_definition():
    api, _ = _api()
    _seeded(api, "CAL-BASE")
    _seeded(api, "CAL-PRJ")
    _seeded(api, "CAL-TIME", kind="working-time")

    with pytest.raises(ValueError, match="BASE_CALENDAR_NOT_FOUND"):
        api.update(
            _scope(),
            P6CalendarCreateRequest(
                P6_CALENDAR_API_VERSION, "CAL-PRJ", "1", "project", "working-day",
                "Missing base", 1, "CAL-MISSING", "1",
            ),
            auth_context=_auth(),
        )

    with pytest.raises(P6CalendarAPIError, match="BASE_CALENDAR_KIND_MISMATCH"):
        api.update(
            _scope(),
            P6CalendarCreateRequest(
                P6_CALENDAR_API_VERSION, "CAL-TIME", "1", "project", "working-time",
                "Kind mismatch", 1, "CAL-BASE", "1",
            ),
            auth_context=_auth(),
        )
    assert api.calendar_repository.get(_scope(), "CAL-TIME", "1").base_calendar_id is None
    assert api.calendar_repository.get(_scope(), "CAL-PRJ", "1").base_calendar_id is None


def test_create_from_base_copies_snapshot_exceptions_and_work_hours():
    api, _ = _api()
    api.create(_scope(), _request("CAL-BASE"), auth_context=_auth())
    base = api.calendar_repository.get(_scope(), "CAL-BASE", "1")
    api.snapshot_repository.save(base, _definition())
    api.save_exception(
        CalendarException(_scope(), "CAL-BASE", "1", date(2026, 3, 22), EXCEPTION_NONWORK),
        auth_context=_auth(),
    )
    api.save_work_hours(
        CalendarWorkHourRule(_scope(), "CAL-BASE", "1", "standard_work_week", 0, True, Decimal("8"), ()),
        auth_context=_auth(),
    )
    request = P6CalendarCreateRequest(
        P6_CALENDAR_API_VERSION, "CAL-NEW", "1", "resource", "working-day", "New Calendar", 0,
        "CAL-BASE", "1",
    )
    created = api.create(_scope(), request, auth_context=_auth())
    assert created["base_calendar_id"] == "CAL-BASE"
    assert created["calendar_type"] == "resource"
    target = api.calendar_repository.get(_scope(), "CAL-NEW", "1")
    assert target is not None
    assert api.snapshot_repository.get(target) is not None
    assert len(api.list_exceptions(_scope(), "CAL-NEW", "1", auth_context=_auth())) == 1
    assert len(api.list_work_hours(_scope(), "CAL-NEW", "1", "standard_work_week", auth_context=_auth())) == 1


def test_create_from_base_rejects_unknown_mismatched_and_incomplete_references():
    api, _ = _api()
    with pytest.raises(ValueError, match="BASE_CALENDAR_NOT_FOUND"):
        api.create(_scope(), P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-NEW", "1", "project", "working-day", "New", 0,
            "CAL-MISSING", "1",
        ), auth_context=_auth())

    api.create(_scope(), _request("CAL-BASE"), auth_context=_auth())
    base = api.calendar_repository.get(_scope(), "CAL-BASE", "1")
    api.snapshot_repository.save(base, _definition())
    with pytest.raises(ValueError, match="BASE_CALENDAR_KIND_MISMATCH"):
        api.create(_scope(), P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-NEW", "1", "project", "working-time", "New", 0,
            "CAL-BASE", "1",
        ), auth_context=_auth())
    with pytest.raises(ValueError, match="INCOMPLETE_BASE_CALENDAR_REFERENCE"):
        api.create(_scope(), P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-NEW", "1", "project", "working-day", "New", 0,
            "CAL-BASE", None,
        ), auth_context=_auth())
    assert api.calendar_repository.get(_scope(), "CAL-NEW", "1") is None


def test_exception_delete_removes_the_exact_date_and_is_idempotent():
    api, _ = _api()
    api.create(_scope(), _request("CAL-X"), auth_context=_auth())
    api.save_exception(
        CalendarException(_scope(), "CAL-X", "1", date(2026, 3, 22), EXCEPTION_NONWORK),
        auth_context=_auth(),
    )
    api.save_exception(
        CalendarException(_scope(), "CAL-X", "1", date(2026, 3, 23), EXCEPTION_NONWORK),
        auth_context=_auth(),
    )
    assert api.delete_exception(_scope(), "CAL-X", "1", date(2026, 3, 22), auth_context=_auth()) is True
    remaining = api.list_exceptions(_scope(), "CAL-X", "1", auth_context=_auth())
    assert [item["date"] for item in remaining] == ["2026-03-23"]
    assert api.delete_exception(_scope(), "CAL-X", "1", date(2026, 3, 22), auth_context=_auth()) is False
    with pytest.raises(ValueError, match="REVISION_CONFLICT"):
        api.delete_exception(BackendScope("T-1", "P-1", 8), "CAL-X", "1", date(2026, 3, 23), auth_context=_auth())
    assert len(api.list_exceptions(_scope(), "CAL-X", "1", auth_context=_auth())) == 1


def test_copy_replays_snapshot_and_keeps_type():
    api, _ = _api()
    api.create(_scope(), _request("CAL-S", calendar_type="global"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-S", "1")
    api.snapshot_repository.save(source, _definition())
    copied = api.copy(_scope(), "CAL-S", "1", "CAL-C", "1", auth_context=_auth())
    assert copied["calendar_type"] == "global"
    assert api.snapshot_repository.get(api.calendar_repository.get(_scope(), "CAL-C", "1")) is not None


def test_copy_replays_exceptions_and_all_work_hour_rules():
    api, _ = _api()
    api.create(_scope(), _request("CAL-S"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-S", "1")
    api.snapshot_repository.save(source, _definition())
    api.save_exception(
        CalendarException(_scope(), "CAL-S", "1", date(2026, 3, 22), EXCEPTION_NONWORK),
        auth_context=_auth(),
    )
    api.save_work_hours(
        CalendarWorkHourRule(_scope(), "CAL-S", "1", "standard_work_week", 0, True, Decimal("8"), ()),
        auth_context=_auth(),
    )
    api.save_work_hours(
        CalendarWorkHourRule(_scope(), "CAL-S", "1", "total_work_hours", None, None, Decimal("40"), ()),
        auth_context=_auth(),
    )

    api.copy(_scope(), "CAL-S", "1", "CAL-C", "1", auth_context=_auth())

    assert len(api.list_exceptions(_scope(), "CAL-C", "1", auth_context=_auth())) == 1
    assert len(api.list_work_hours(_scope(), "CAL-C", "1", "standard_work_week", auth_context=_auth())) == 1
    assert len(api.list_work_hours(_scope(), "CAL-C", "1", "total_work_hours", auth_context=_auth())) == 1


def test_copy_rolls_back_target_master_when_snapshot_write_fails(monkeypatch):
    api, _ = _api()
    api.create(_scope(), _request("CAL-S"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-S", "1")
    api.snapshot_repository.save(source, _definition())

    def fail_snapshot(*args, **kwargs):
        raise RuntimeError("injected snapshot failure")

    monkeypatch.setattr(SQLiteCalendarSnapshotRepository, "save", fail_snapshot)
    with pytest.raises(RuntimeError, match="injected snapshot failure"):
        api.copy(_scope(), "CAL-S", "1", "CAL-C", "1", auth_context=_auth())

    assert api.calendar_repository.get(_scope(), "CAL-C", "1") is None


def test_copy_requires_transaction_manager_before_mutating():
    api, _ = _api()
    api.create(_scope(), _request("CAL-S"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-S", "1")
    api.snapshot_repository.save(source, _definition())
    unsafe_api = P6CalendarAPI(
        api.calendar_repository,
        api.snapshot_repository,
        api.exception_repository,
        api.authorization_policy,
        api.work_hours_repository,
    )

    with pytest.raises(ValueError, match="TRANSACTION_MANAGER_REQUIRED"):
        unsafe_api.copy(_scope(), "CAL-S", "1", "CAL-C", "1", auth_context=_auth())

    assert api.calendar_repository.get(_scope(), "CAL-C", "1") is None


def test_replace_requires_transaction_manager_before_mutating():
    api, _ = _api()
    api.create(_scope(), _request("CAL-S"), auth_context=_auth())
    api.create(_scope(), _request("CAL-T"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-S", "1")
    api.snapshot_repository.save(source, _definition())
    unsafe_api = P6CalendarAPI(
        api.calendar_repository,
        api.snapshot_repository,
        api.exception_repository,
        api.authorization_policy,
        api.work_hours_repository,
    )
    before = api.calendar_repository.get(_scope(), "CAL-T", "1")

    with pytest.raises(ValueError, match="TRANSACTION_MANAGER_REQUIRED"):
        unsafe_api.replace(_scope(), "CAL-T", "1", "CAL-S", "1", auth_context=_auth())

    after = api.calendar_repository.get(_scope(), "CAL-T", "1")
    assert after == before


def test_replace_uses_authoritative_snapshot_and_optimistic_revision():
    api, _ = _api()
    api.create(_scope(), _request("CAL-S"), auth_context=_auth())
    api.create(_scope(), _request("CAL-T"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-S", "1")
    api.snapshot_repository.save(source, _definition())
    replaced = api.replace(_scope(), "CAL-T", "1", "CAL-S", "1", auth_context=_auth())
    assert replaced["calendar_id"] == "CAL-T"
    assert replaced["record_revision"] == 2
    target = api.calendar_repository.get(_scope(), "CAL-T", "1")
    assert api.snapshot_repository.get(target) is not None


def test_replace_rejects_conflicting_target_snapshot_before_mutation():
    api, _ = _api()
    api.create(_scope(), _request("CAL-S"), auth_context=_auth())
    api.create(_scope(), _request("CAL-T"), auth_context=_auth())
    source = api.calendar_repository.get(_scope(), "CAL-S", "1")
    target = api.calendar_repository.get(_scope(), "CAL-T", "1")
    api.snapshot_repository.save(source, _definition())
    alternate = WorkingCalendar(
        working_weekdays=frozenset({0, 1, 2}),
        holidays=frozenset(),
        system=CalendarSystem.GREGORIAN,
        time_period_factors=CalendarTimePeriodFactors(
            hours_per_day=Decimal("8"), hours_per_week=Decimal("24"),
            hours_per_month=Decimal("104"), hours_per_year=Decimal("1248"),
        ),
    )
    api.snapshot_repository.save(target, alternate)
    with pytest.raises(ValueError, match="TARGET_CALENDAR_SNAPSHOT_IMMUTABLE_CONFLICT"):
        api.replace(_scope(), "CAL-T", "1", "CAL-S", "1", auth_context=_auth())
    unchanged = api.calendar_repository.get(_scope(), "CAL-T", "1")
    assert unchanged.record_revision == 1
    assert unchanged.name == "Calendar"


def test_delete_requires_current_record_revision():
    api, _ = _api()
    api.create(_scope(), _request("CAL-D"), auth_context=_auth())
    with pytest.raises(ValueError, match="REVISION_CONFLICT"):
        api.delete(_scope(), "CAL-D", "1", expected_revision=2, auth_context=_auth())
    assert api.delete(_scope(), "CAL-D", "1", expected_revision=1, auth_context=_auth())
    assert api.get(_scope(), "CAL-D", "1", auth_context=_auth()) is None


def test_viewer_can_read_but_cannot_mutate():
    api, _ = _api()
    with pytest.raises(AuthorizationError, match="authorization denied"):
        api.create(_scope(), _request("CAL-V"), auth_context=_auth("viewer"))


def test_standard_work_week_contract_is_typed_and_replay_safe():
    api, _ = _api()
    api.create(_scope(), _request("CAL-W"), auth_context=_auth())
    rule = CalendarWorkHourRule(_scope(), "CAL-W", "1", "standard_work_week", 0, True, Decimal("8"), ())
    stored = api.save_work_hours(rule, auth_context=_auth())
    assert stored["kind"] == "standard_work_week"
    assert stored["weekday"] == 0
    assert stored["total_work_hours"] == "8"
    assert api.list_work_hours(_scope(), "CAL-W", "1", "standard_work_week", auth_context=_auth()) == (stored,)
    assert api.save_work_hours(rule, auth_context=_auth()) == stored
    changed = CalendarWorkHourRule(_scope(), "CAL-W", "1", "standard_work_week", 0, True, Decimal("9"), ())
    with pytest.raises(ValueError, match="WORK_HOUR_IMMUTABLE_CONFLICT"):
        api.save_work_hours(changed, auth_context=_auth())


def test_detailed_and_total_work_hours_are_first_class_contracts():
    api, _ = _api()
    api.create(_scope(), _request("CAL-H"), auth_context=_auth())
    detailed = CalendarWorkHourRule(_scope(), "CAL-H", "1", "detailed_work_hours", 1, True, Decimal("8"), (("08:00", "12:00"), ("13:00", "17:00")))
    total = CalendarWorkHourRule(_scope(), "CAL-H", "1", "total_work_hours", None, None, Decimal("40"), ())
    assert api.save_work_hours(detailed, auth_context=_auth())["intervals"] == [["08:00", "12:00"], ["13:00", "17:00"]]
    assert api.save_work_hours(total, auth_context=_auth())["total_work_hours"] == "40"
    assert len(api.list_work_hours(_scope(), "CAL-H", "1", "detailed_work_hours", auth_context=_auth())) == 1
    assert len(api.list_work_hours(_scope(), "CAL-H", "1", "total_work_hours", auth_context=_auth())) == 1


def test_replace_work_hours_uses_master_revision_and_bumps_it():
    api, _ = _api()
    api.create(_scope(), _request("CAL-RW"), auth_context=_auth())
    rule = CalendarWorkHourRule(_scope(), "CAL-RW", "1", "standard_work_week", 0, True, Decimal("8"), ())
    api.save_work_hours(rule, auth_context=_auth())
    # The first declaration bumps the master: the definition now differs from
    # the seeded snapshot.
    assert api.calendar_repository.get(_scope(), "CAL-RW", "1").record_revision == 2

    changed = CalendarWorkHourRule(_scope(), "CAL-RW", "1", "standard_work_week", 0, True, Decimal("9"), ())
    stored = api.replace_work_hours(changed, expected_revision=2, auth_context=_auth())
    assert stored["total_work_hours"] == "9"
    master = api.calendar_repository.get(_scope(), "CAL-RW", "1")
    assert master.record_revision == 3
    assert api.list_work_hours(_scope(), "CAL-RW", "1", "standard_work_week", auth_context=_auth())[0]["total_work_hours"] == "9"

    with pytest.raises(ValueError, match="REVISION_CONFLICT"):
        api.replace_work_hours(changed, expected_revision=2, auth_context=_auth())
    with pytest.raises(ValueError, match="WORK_HOUR_RULE_NOT_FOUND"):
        api.replace_work_hours(
            CalendarWorkHourRule(_scope(), "CAL-RW", "1", "standard_work_week", 1, True, Decimal("9"), ()),
            expected_revision=3, auth_context=_auth(),
        )


def test_replace_work_hours_requires_positive_revision():
    api, _ = _api()
    api.create(_scope(), _request("CAL-RV"), auth_context=_auth())
    rule = CalendarWorkHourRule(_scope(), "CAL-RV", "1", "standard_work_week", 0, True, Decimal("8"), ())
    with pytest.raises(ValueError, match="INVALID_EXPECTED_REVISION"):
        api.replace_work_hours(rule, expected_revision=0, auth_context=_auth())


def test_sqlite_total_work_hours_is_idempotent_across_replay():
    api, _ = _api()
    api.create(_scope(), _request("CAL-TOTAL"), auth_context=_auth())
    total = CalendarWorkHourRule(_scope(), "CAL-TOTAL", "1", "total_work_hours", None, None, Decimal("40"), ())
    first = api.save_work_hours(total, auth_context=_auth())
    second = api.save_work_hours(total, auth_context=_auth())
    assert second == first
    assert api.list_work_hours(_scope(), "CAL-TOTAL", "1", "total_work_hours", auth_context=_auth()) == (first,)


def test_sqlite_work_hours_list_preserves_weekday_identity():
    api, _ = _api()
    api.create(_scope(), _request("CAL-WD"), auth_context=_auth())
    sunday = CalendarWorkHourRule(_scope(), "CAL-WD", "1", "standard_work_week", 6, False, Decimal("0"), ())
    monday = CalendarWorkHourRule(_scope(), "CAL-WD", "1", "standard_work_week", 0, True, Decimal("8"), ())
    api.save_work_hours(sunday, auth_context=_auth())
    api.save_work_hours(monday, auth_context=_auth())
    listed = api.list_work_hours(_scope(), "CAL-WD", "1", "standard_work_week", auth_context=_auth())
    assert [item["weekday"] for item in listed] == [0, 6]
    assert [item["is_working_day"] for item in listed] == [True, False]


def test_calendar_delete_removes_persisted_work_hours():
    api, _ = _api()
    api.create(_scope(), _request("CAL-DEL"), auth_context=_auth())
    rule = CalendarWorkHourRule(_scope(), "CAL-DEL", "1", "standard_work_week", 0, True, Decimal("8"), ())
    api.save_work_hours(rule, auth_context=_auth())
    current = api.calendar_repository.get(_scope(), "CAL-DEL", "1")
    assert api.delete(_scope(), "CAL-DEL", "1", expected_revision=current.record_revision, auth_context=_auth())
    assert api.calendar_repository.get(_scope(), "CAL-DEL", "1") is None


def test_delete_requires_transaction_manager_before_mutating():
    api, _ = _api()
    api.create(_scope(), _request("CAL-DEL-UNSAFE"), auth_context=_auth())
    unsafe_api = P6CalendarAPI(
        api.calendar_repository,
        api.snapshot_repository,
        api.exception_repository,
        api.authorization_policy,
        api.work_hours_repository,
    )

    with pytest.raises(ValueError, match="TRANSACTION_MANAGER_REQUIRED"):
        unsafe_api.delete(
            _scope(), "CAL-DEL-UNSAFE", "1", expected_revision=1, auth_context=_auth()
        )

    assert api.calendar_repository.get(_scope(), "CAL-DEL-UNSAFE", "1") is not None


def test_delete_rolls_back_calendar_children_when_repository_cleanup_fails(monkeypatch):
    api, _ = _api()
    api.create(_scope(), _request("CAL-DEL-ROLLBACK"), auth_context=_auth())
    stored = api.calendar_repository.get(_scope(), "CAL-DEL-ROLLBACK", "1")
    api.snapshot_repository.save(stored, _definition())

    def fail_after_child_delete(repository, scope, calendar_id, calendar_version, *, expected_revision):
        repository.connection.execute(
            "DELETE FROM calendar_master_snapshot WHERE tenant_id=? AND project_id=? AND calendar_id=? AND calendar_version=?",
            (scope.tenant_id, scope.project_id, calendar_id, calendar_version),
        )
        raise RuntimeError("injected calendar delete cleanup failure")

    monkeypatch.setattr(SQLiteCalendarMasterRepository, "delete", fail_after_child_delete)
    with pytest.raises(RuntimeError, match="injected calendar delete cleanup failure"):
        api.delete(
            _scope(), "CAL-DEL-ROLLBACK", "1", expected_revision=1, auth_context=_auth()
        )

    assert api.calendar_repository.get(_scope(), "CAL-DEL-ROLLBACK", "1") == stored
    assert api.snapshot_repository.get(stored) is not None


def test_create_from_base_can_switch_the_date_system_explicitly():
    api, _ = _api()
    api.create(_scope(), _request("CAL-BASE"), auth_context=_auth())
    base = api.calendar_repository.get(_scope(), "CAL-BASE", "1")
    api.snapshot_repository.save(base, _definition())
    request = P6CalendarCreateRequest(
        P6_CALENDAR_API_VERSION, "CAL-GREG", "1", "resource", "working-day", "Gregorian", 0,
        "CAL-BASE", "1", "gregorian",
    )
    created = api.create(_scope(), request, auth_context=_auth())
    assert created["base_calendar_id"] == "CAL-BASE"
    target = api.calendar_repository.get(_scope(), "CAL-GREG", "1")
    snapshot = api.snapshot_repository.get(target)
    assert snapshot is not None and snapshot.snapshot["system"] == "gregorian"

    with pytest.raises(ValueError, match="INVALID_CALENDAR_SYSTEM"):
        api.create(_scope(), P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-BAD", "1", "resource", "working-day", "Bad", 0,
            "CAL-BASE", "1", "hijri",
        ), auth_context=_auth())
    with pytest.raises(ValueError, match="CALENDAR_SYSTEM_REQUIRES_BASE_DEFINITION"):
        api.create(_scope(), P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-NO-BASE", "1", "resource", "working-day", "No base", 0,
            None, None, "jalali",
        ), auth_context=_auth())


def test_update_cannot_silently_change_the_date_system():
    api, _ = _api()
    api.create(_scope(), _request("CAL-SYS"), auth_context=_auth())
    master = api.calendar_repository.get(_scope(), "CAL-SYS", "1")
    api.snapshot_repository.save(master, _definition())
    with pytest.raises(ValueError, match="CALENDAR_SYSTEM_IMMUTABLE"):
        api.update(_scope(), P6CalendarCreateRequest(
            P6_CALENDAR_API_VERSION, "CAL-SYS", "1", "project", "working-day", "Renamed", 1,
            None, None, "gregorian",
        ), auth_context=_auth())
    updated = api.update(_scope(), P6CalendarCreateRequest(
        P6_CALENDAR_API_VERSION, "CAL-SYS", "1", "project", "working-day", "Renamed", 1,
        None, None, "jalali",
    ), auth_context=_auth())
    assert updated["record_revision"] == 2


def test_exception_revision_increments_and_rejects_stale_edits():
    api, _ = _api()
    api.create(_scope(), _request("CAL-REV"), auth_context=_auth())
    master = api.calendar_repository.get(_scope(), "CAL-REV", "1")
    api.snapshot_repository.save(master, _definition())
    saved = api.save_exception(
        CalendarException(_scope(), "CAL-REV", "1", date(2026, 3, 23), EXCEPTION_NONWORK),
        auth_context=_auth(),
    )
    assert saved["record_revision"] == 1
    listed = api.list_exceptions(_scope(), "CAL-REV", "1", auth_context=_auth())
    assert listed[0]["record_revision"] == 1

    revised = api.revise_exception(
        _scope(), "CAL-REV", "1", date(2026, 3, 23),
        mode="total-work-hours", total_work_hours="6", intervals=(), expected_revision=1,
        auth_context=_auth(),
    )
    assert revised["mode"] == "total-work-hours"
    assert revised["total_work_hours"] == "6"
    assert revised["record_revision"] == 2
    assert revised["system"] == "gregorian"
    with pytest.raises(ValueError, match="EXCEPTION_REVISION_CONFLICT"):
        api.revise_exception(
            _scope(), "CAL-REV", "1", date(2026, 3, 23),
            mode="nonwork", total_work_hours=None, intervals=(), expected_revision=1,
            auth_context=_auth(),
        )
    with pytest.raises(ValueError, match="EXCEPTION_NOT_FOUND"):
        api.revise_exception(
            _scope(), "CAL-REV", "1", date(2026, 3, 24),
            mode="nonwork", total_work_hours=None, intervals=(), expected_revision=1,
            auth_context=_auth(),
        )
    with pytest.raises(ValueError, match="EXPECTED_EXCEPTION_REVISION_REQUIRED"):
        api.revise_exception(
            _scope(), "CAL-REV", "1", date(2026, 3, 23),
            mode="nonwork", total_work_hours=None, intervals=(), expected_revision=0,
            auth_context=_auth(),
        )


# ---------------------------------------------------------------------------
# Root calendar definition: authenticated create/seal path (slice 5)
# ---------------------------------------------------------------------------


def _definition_payload(**overrides):
    payload = {
        "system": "gregorian",
        "working_weekdays": [1, 2, 3, 4, 5],
        "holidays": ["2026-11-03"],
    }
    payload.update(overrides)
    return payload


class _FailingSnapshotRepository(SQLiteCalendarSnapshotRepository):
    """Persists nothing and fails like a storage fault after the master write."""

    def save(self, calendar, calendar_definition):  # noqa: D401 - test double
        raise CalendarPersistenceError("SNAPSHOT_WRITE_FAILED")


def test_create_with_definition_persists_master_and_definition_together():
    api, _ = _api()
    created = api.create(
        _scope(), _request("CAL-DEF"), auth_context=_auth(), definition=_definition_payload()
    )
    assert created["schedulable"] is True
    assert created["record_revision"] == 1

    stored = api.get_definition(_scope(), "CAL-DEF", "1", auth_context=_auth())
    assert stored["schedulable"] is True
    assert stored["calendar"]["record_revision"] == 1
    assert stored["definition"]["working_weekdays"] == [1, 2, 3, 4, 5]
    assert stored["definition"]["holidays"] == ["2026-11-03"]
    assert stored["definition"]["system"] == "gregorian"


def test_failed_definition_write_rolls_the_master_back():
    conn = sqlite3.connect(":memory:")
    master = SQLiteCalendarMasterRepository(conn)
    api = P6CalendarAPI(
        master,
        _FailingSnapshotRepository(conn),
        SQLiteCalendarExceptionRepository(conn),
        default_project_policy(),
        SQLiteCalendarWorkHourRepository(conn),
        SQLiteTransactionManager(conn),
    )
    with pytest.raises(CalendarPersistenceError, match="SNAPSHOT_WRITE_FAILED"):
        api.create(
            _scope(), _request("CAL-ATOMIC"), auth_context=_auth(),
            definition=_definition_payload(),
        )
    # No half-created master survives a failed definition write.
    assert master.get(_scope(), "CAL-ATOMIC", "1") is None


def test_malformed_definition_creates_nothing():
    api, _ = _api()
    with pytest.raises(P6CalendarAPIError, match="CALENDAR_DEFINITION_WORKING_WEEK_REQUIRED"):
        api.create(
            _scope(), _request("CAL-BAD"), auth_context=_auth(),
            definition={"working_weekdays": []},
        )
    with pytest.raises(P6CalendarAPIError, match="CALENDAR_DEFINITION_UNSUPPORTED_FIELD"):
        api.create(
            _scope(), _request("CAL-BAD"), auth_context=_auth(),
            definition=_definition_payload(working_dayz=[0]),
        )
    with pytest.raises(P6CalendarAPIError, match="CALENDAR_DEFINITION_INTERVALS_REQUIRED"):
        api.create(
            _scope(),
            replace(_request("CAL-TIME"), kind="working-time"),
            auth_context=_auth(),
            definition={"working_weekdays": [0, 5]},
        )
    assert api.list(_scope(), auth_context=_auth())["calendars"] == []


def test_save_definition_seals_a_bare_master_under_revision():
    api, _ = _api()
    bare = api.create(_scope(), _request("CAL-SEAL"), auth_context=_auth())
    assert bare["schedulable"] is False
    assert api.get_definition(_scope(), "CAL-SEAL", "1", auth_context=_auth())["definition"] is None

    sealed = api.save_definition(
        _scope(), "CAL-SEAL", "1", _definition_payload(), expected_revision=1, auth_context=_auth()
    )
    assert sealed["schedulable"] is True
    assert sealed["calendar"]["record_revision"] == 2
    assert sealed["definition"]["working_weekdays"] == [1, 2, 3, 4, 5]

    # Re-submitting the identical definition is idempotent.
    replay = api.save_definition(
        _scope(), "CAL-SEAL", "1", _definition_payload(), expected_revision=2, auth_context=_auth()
    )
    assert replay["calendar"]["record_revision"] == 2

    # A stored definition is immutable: a published calculation must stay
    # reproducible until the user creates a new calendar version.
    with pytest.raises(CalendarPersistenceError, match="CALENDAR_DEFINITION_IMMUTABLE"):
        api.save_definition(
            _scope(), "CAL-SEAL", "1", _definition_payload(working_weekdays=[0, 1, 2]),
            expected_revision=2, auth_context=_auth(),
        )
    with pytest.raises(CalendarPersistenceError, match="REVISION_CONFLICT"):
        api.save_definition(
            _scope(), "CAL-SEAL", "1", _definition_payload(), expected_revision=1, auth_context=_auth()
        )


def test_time_calendar_definition_round_trips_through_canonical_snapshot():
    api, _ = _api()
    definition = {
        "system": "gregorian",
        "working_weekdays": [0, 1, 2, 3, 4],
        "holidays": [],
        "daily_intervals": {"0": [["08:00", "12:00"], ["13:00", "17:00"]]},
    }
    created = api.create(
        _scope(), replace(_request("CAL-TIME-OK"), kind="working-time"),
        auth_context=_auth(), definition=definition,
    )
    assert created["schedulable"] is True
    stored = api.get_definition(_scope(), "CAL-TIME-OK", "1", auth_context=_auth())
    assert stored["definition"]["kind"] == "working-time"
    assert stored["definition"]["daily_intervals"]["0"] == [
        ["08:00:00", "12:00:00"], ["13:00:00", "17:00:00"]
    ]


# ---------------------------------------------------------------------------
# G57535-02 chapter 4 calendar facts: the Calendars in Use dialog (p.552), the
# Default checkbox (p.551, p.164 step 5, p.667) and To Personal / To Shared
# (p.551, p.170). Each expectation below restates a quoted Help rule.
# ---------------------------------------------------------------------------


def _resource(connection, resource_id: str, calendar_id: str) -> None:
    """One row in p6_resource_master, the table that carries the assignment."""
    SQLiteP6ResourceRepository(connection)
    connection.execute(
        "INSERT INTO p6_resource_master (tenant_id,project_id,project_revision,resource_id,name,calendar_id)"
        " VALUES ('T-1','P-1',7,?,?,?)",
        (resource_id, resource_id, calendar_id),
    )
    connection.commit()


def _assign_activity(connection, activity_id: str, calendar_id: str, version: str = "1"):
    assignments = SQLiteCalendarAssignmentRepository(connection)
    assignments.save_activity(ActivityCalendarAssignmentMaster(_scope(), activity_id, calendar_id, version))
    return assignments


def test_in_use_calendar_delete_requires_one_of_the_two_p552_modes():
    api, conn = _api()
    api.create(_scope(), _request("CAL-A"), auth_context=_auth())
    api.create(_scope(), _request("CAL-B"), auth_context=_auth())
    assignments = _assign_activity(conn, "ACT-1", "CAL-A")
    with pytest.raises(P6CalendarAPIError, match="CALENDAR_IN_USE_REPLACEMENT_REQUIRED"):
        api.delete(_scope(), "CAL-A", "1", expected_revision=1, auth_context=_auth())
    # The refusal is total: neither the calendar nor the assignment moved.
    assert api.get(_scope(), "CAL-A", "1", auth_context=_auth()) is not None
    moved = assignments.get_activity(_scope(), "ACT-1")
    assert (moved.calendar_id, moved.record_revision) == ("CAL-A", 1)


def test_select_replacement_calendar_moves_assignments_instead_of_deleting_them():
    api, conn = _api()
    api.create(_scope(), _request("CAL-A"), auth_context=_auth())
    api.create(_scope(), _request("CAL-B"), auth_context=_auth())
    assignments = _assign_activity(conn, "ACT-1", "CAL-A")
    assert api.delete(
        _scope(), "CAL-A", "1",
        expected_revision=1, auth_context=_auth(),
        replacement="REPLACEMENT_CALENDAR",
        replacement_calendar_id="CAL-B", replacement_calendar_version="1",
    ) is True
    moved = assignments.get_activity(_scope(), "ACT-1")
    assert (moved.calendar_id, moved.calendar_version) == ("CAL-B", "1")
    # The row was updated under the delete, not dropped and recreated.
    assert moved.record_revision == 2
    assert api.get(_scope(), "CAL-A", "1", auth_context=_auth()) is None


def test_replacement_target_is_validated_before_anything_is_deleted():
    api, conn = _api()
    api.create(_scope(), _request("CAL-A"), auth_context=_auth())
    _assign_activity(conn, "ACT-1", "CAL-A")
    with pytest.raises(P6CalendarAPIError, match="REPLACEMENT_CALENDAR_REQUIRED"):
        api.delete(
            _scope(), "CAL-A", "1", expected_revision=1, auth_context=_auth(),
            replacement="REPLACEMENT_CALENDAR",
        )
    with pytest.raises(P6CalendarAPIError, match="CALENDAR_CANNOT_REASSIGN_TO_ITSELF"):
        api.delete(
            _scope(), "CAL-A", "1", expected_revision=1, auth_context=_auth(),
            replacement="REPLACEMENT_CALENDAR",
            replacement_calendar_id="CAL-A", replacement_calendar_version="1",
        )
    with pytest.raises(CalendarPersistenceError, match="REPLACEMENT_CALENDAR_NOT_FOUND"):
        api.delete(
            _scope(), "CAL-A", "1", expected_revision=1, auth_context=_auth(),
            replacement="REPLACEMENT_CALENDAR",
            replacement_calendar_id="CAL-X", replacement_calendar_version="1",
        )
    with pytest.raises(P6CalendarAPIError, match="INVALID_CALENDAR_REPLACEMENT_MODE"):
        api.delete(
            _scope(), "CAL-A", "1", expected_revision=1, auth_context=_auth(),
            replacement="DROP_ASSIGNMENTS",
        )
    assert api.get(_scope(), "CAL-A", "1", auth_context=_auth()) is not None


def test_link_to_default_global_calendar_uses_the_marked_global_calendar():
    api, conn = _api()
    api.create(_scope(), _request("CAL-A"), auth_context=_auth())
    api.create(_scope(), _request("CAL-G", calendar_type="global"), auth_context=_auth())
    assignments = _assign_activity(conn, "ACT-1", "CAL-A")
    # p.552 names the default global calendar as the target, so the mark must exist.
    with pytest.raises(P6CalendarAPIError, match="DEFAULT_GLOBAL_CALENDAR_NOT_SET"):
        api.delete(
            _scope(), "CAL-A", "1", expected_revision=1, auth_context=_auth(),
            replacement="LINK_TO_DEFAULT_GLOBAL",
        )
    api.set_default_global(_scope(), "CAL-G", "1", auth_context=_auth())
    assert api.delete(
        _scope(), "CAL-A", "1", expected_revision=1, auth_context=_auth(),
        replacement="LINK_TO_DEFAULT_GLOBAL",
    ) is True
    assert assignments.get_activity(_scope(), "ACT-1").calendar_id == "CAL-G"


def test_default_global_marks_exactly_one_calendar_and_refuses_other_types():
    api, _ = _api()
    api.create(_scope(), _request("CAL-G1", calendar_type="global"), auth_context=_auth())
    api.create(_scope(), _request("CAL-G2", calendar_type="global"), auth_context=_auth())
    api.create(_scope(), _request("CAL-P"), auth_context=_auth())
    api.set_default_global(_scope(), "CAL-G1", "1", auth_context=_auth())
    assert api.get(_scope(), "CAL-G1", "1", auth_context=_auth())["is_default_global"] is True
    api.set_default_global(_scope(), "CAL-G2", "1", auth_context=_auth())
    assert api.get(_scope(), "CAL-G1", "1", auth_context=_auth())["is_default_global"] is False
    assert api.get(_scope(), "CAL-G2", "1", auth_context=_auth())["is_default_global"] is True
    marked = [
        item["calendar_id"]
        for item in api.list(_scope(), auth_context=_auth())["calendars"]
        if item["is_default_global"]
    ]
    assert marked == ["CAL-G2"]
    with pytest.raises(CalendarPersistenceError, match="DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR"):
        api.set_default_global(_scope(), "CAL-P", "1", auth_context=_auth())


def test_creating_with_the_default_checkbox_moves_the_mark_in_one_step():
    api, _ = _api()
    api.create(_scope(), _request("CAL-G1", calendar_type="global"), auth_context=_auth())
    api.set_default_global(_scope(), "CAL-G1", "1", auth_context=_auth())
    # p.164 step 5: "Mark the Default checkbox to make the new calendar the
    # default global calendar for activities and resources."
    created = api.create(
        _scope(),
        replace(_request("CAL-G2", calendar_type="global"), is_default_global=True),
        auth_context=_auth(),
    )
    assert created["is_default_global"] is True
    assert api.get(_scope(), "CAL-G1", "1", auth_context=_auth())["is_default_global"] is False


def test_calendar_edits_copy_and_replace_cannot_lose_the_stored_flags():
    definition = {"system": "gregorian", "working_weekdays": [0, 1, 2, 3, 4], "holidays": []}
    api, _ = _api()
    created = api.create(
        _scope(),
        replace(_request("CAL-G", calendar_type="global"), is_default_global=True),
        auth_context=_auth(),
    )
    renamed = api.update(
        _scope(),
        replace(
            _request("CAL-G", calendar_type="global", expected_revision=created["record_revision"]),
            name="Renamed Global",
        ),
        auth_context=_auth(),
    )
    assert renamed["is_default_global"] is True
    sealed = api.save_definition(
        _scope(), "CAL-G", "1", definition,
        expected_revision=renamed["record_revision"], auth_context=_auth(),
    )
    assert sealed["calendar"]["is_default_global"] is True
    copied = api.copy(_scope(), "CAL-G", "1", "CAL-G-COPY", "1", auth_context=_auth())
    # p.667 describes one default global calendar, so a copy cannot inherit the mark.
    assert copied["is_default_global"] is False
    source = api.create(_scope(), _request("CAL-SRC", calendar_type="global"), auth_context=_auth())
    api.save_definition(
        _scope(), "CAL-SRC", "1", definition,
        expected_revision=source["record_revision"], auth_context=_auth(),
    )
    replaced = api.replace(_scope(), "CAL-G", "1", "CAL-SRC", "1", auth_context=_auth())
    assert replaced["is_default_global"] is True
    resource = api.create(
        _scope(),
        replace(_request("CAL-R", calendar_type="resource"), resource_sharing="shared"),
        auth_context=_auth(),
    )
    assert resource["resource_sharing"] == "shared"
    renamed_resource = api.update(
        _scope(),
        replace(
            _request("CAL-R", calendar_type="resource", expected_revision=resource["record_revision"]),
            name="Renamed Resource",
        ),
        auth_context=_auth(),
    )
    assert renamed_resource["resource_sharing"] == "shared"


def test_shared_to_personal_conversion_follows_the_assigned_resource_count():
    api, conn = _api()
    api.create(
        _scope(),
        replace(_request("CAL-R", calendar_type="resource"), resource_sharing="shared"),
        auth_context=_auth(),
    )
    _resource(conn, "R-1", "CAL-R")
    _resource(conn, "R-2", "CAL-R")
    # p.170: "You cannot convert a shared resource calendar to a personal
    # resource calendar when multiple resources are assigned to calendar."
    with pytest.raises(P6CalendarAPIError, match="MULTIPLE_RESOURCES_ASSIGNED"):
        api.convert_resource_calendar(_scope(), "CAL-R", "1", to="personal", auth_context=_auth())
    conn.execute("DELETE FROM p6_resource_master WHERE resource_id='R-2'")
    conn.commit()
    converted = api.convert_resource_calendar(_scope(), "CAL-R", "1", to="personal", auth_context=_auth())
    assert converted["resource_sharing"] == "personal"
    # "The calendar is not renamed when it is converted …"
    assert converted["name"] == "Calendar"


def test_conversion_without_assignments_requires_the_selected_resource():
    api, conn = _api()
    api.create(
        _scope(),
        replace(_request("CAL-R", calendar_type="resource"), resource_sharing="shared"),
        auth_context=_auth(),
    )
    # p.170: "If no resources are assigned to the calendar, the Select Resource
    # dialog box appears. Select a resource to assign to the calendar."
    with pytest.raises(P6CalendarAPIError, match="RESOURCE_SELECTION_REQUIRED"):
        api.convert_resource_calendar(_scope(), "CAL-R", "1", to="personal", auth_context=_auth())
    _resource(conn, "R-9", "OTHER")
    converted = api.convert_resource_calendar(
        _scope(), "CAL-R", "1", to="personal", auth_context=_auth(), resource_id="R-9"
    )
    assert converted["resource_sharing"] == "personal"
    row = conn.execute(
        "SELECT calendar_id FROM p6_resource_master WHERE resource_id='R-9'"
    ).fetchone()
    assert row[0] == "CAL-R"
    # p.551 puts no resource condition on the reverse direction.
    back = api.convert_resource_calendar(_scope(), "CAL-R", "1", to="shared", auth_context=_auth())
    assert back["resource_sharing"] == "shared"


def test_conversion_is_limited_to_resource_calendars_and_the_two_documented_modes():
    api, _ = _api()
    api.create(_scope(), _request("CAL-P"), auth_context=_auth())
    with pytest.raises(P6CalendarAPIError, match="CONVERSION_REQUIRES_RESOURCE_CALENDAR"):
        api.convert_resource_calendar(_scope(), "CAL-P", "1", to="personal", auth_context=_auth())
    api.create(_scope(), _request("CAL-R", calendar_type="resource"), auth_context=_auth())
    with pytest.raises(P6CalendarAPIError, match="INVALID_RESOURCE_CALENDAR_CONVERSION"):
        api.convert_resource_calendar(_scope(), "CAL-R", "1", to="global", auth_context=_auth())
    with pytest.raises(P6CalendarAPIError, match="INVALID_RESOURCE_SHARING"):
        api.create(
            _scope(),
            replace(_request("CAL-R2", calendar_type="resource"), resource_sharing="team"),
            auth_context=_auth(),
        )
    with pytest.raises(P6CalendarAPIError, match="DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR"):
        api.create(
            _scope(),
            replace(_request("CAL-R3", calendar_type="resource"), is_default_global=True),
            auth_context=_auth(),
        )


def test_calendar_delete_impact_reports_what_the_dialog_has_to_resolve():
    api, conn = _api()
    api.create(_scope(), _request("CAL-A"), auth_context=_auth())
    _assign_activity(conn, "ACT-1", "CAL-A")
    _resource(conn, "R-1", "CAL-A")
    impact = api.calendar_delete_impact(_scope(), "CAL-A", "1", auth_context=_auth())
    assert impact["assignments"] == {"activities": 1, "relationship_lags": 0, "resources": 1}
    assert impact["assignment_total"] == 2
    assert impact["replacement_modes"] == ["LINK_TO_DEFAULT_GLOBAL", "REPLACEMENT_CALENDAR"]
    assert impact["default_global_calendar"] is None
    assert impact["help_reference"].startswith("G57535-02 p.552")


def test_platform_owner_is_not_restricted_by_the_calendar_permission_gate():
    """D-44: the owner account is never locked out of its own calendars."""
    api, _ = _api(RoleBasedAuthorizationPolicy({}))
    created = api.create(
        _scope(), _request("CAL-OWN", calendar_type="global"), auth_context=_auth("global_admin")
    )
    assert created["calendar_id"] == "CAL-OWN"
    api.set_default_global(_scope(), "CAL-OWN", "1", auth_context=_auth("global_admin"))
    current = api.get(_scope(), "CAL-OWN", "1", auth_context=_auth("global_admin"))
    assert api.delete(
        _scope(), "CAL-OWN", "1",
        expected_revision=current["record_revision"], auth_context=_auth("global_admin"),
    ) is True
    with pytest.raises(AuthorizationError):
        api.create(_scope(), _request("CAL-PLAIN"), auth_context=_auth("planner"))

