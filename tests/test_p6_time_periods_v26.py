"""The Admin Preferences Time Periods tab, applied to how workhours are converted.

Authority, quoted from the documents archived in this repository:

* G57530-01 §4 p. 39, "Set default workhours (P6 Professional Only)": "P6
  Professional calculates and stores time unit values in hourly increments, but users
  can set preferences to display time units in other increments, such as days or
  weeks. The values specified for Hours per Time Period are used to convert hours to
  other time increments for display, and to convert all non-hourly time increments to
  hours for storage in the database. As an administrator, you can globally specify the
  conversion factors, or you can enable the Hours per Time Period settings defined for
  each calendar to control how units and durations are converted and stored." Then the
  procedure: "Click the Time Periods tab. If you want to globally specify conversion
  factors, in the Hours per Time Period section, type the default number of work hours
  you want to use for each time period. If you want to use the Hours per Time Period
  settings defined in each calendar as conversion factors, mark the 'Use assigned
  calendar to specify the number of work hours for each time period' checkbox."
* G57535-02 p. 694, "Time Periods tab - Admin Preferences dialog box": cleared means
  "always use the Hours per Time Period settings you specify on this tab to convert and
  store units and durations in the database"; marked means "ignore the Hours per Time
  Period settings on this tab ... converts and stores units and durations using the
  Hours per Time Period settings defined in each activity's or resource's assigned
  calendar". The section below it: "Time Period Abbreviations - For each time period
  increment, specify the abbreviation you want to use when displaying time unit
  values."
* G57535-02 p. 607, "Hours per Time Period dialog box": "Hours/Day ... Valid range is
  1-24", "Hours/Week ... Valid range is 1-168", "Hours/Month ... Valid range is 1-744",
  "Hours/Year ... Valid range is 1-8784".
* G57535-02 pp. 160-161, "Defining default hours per time period in calendars", gives
  the arithmetic and the recommended state: "Admin Preferences, Hours per Time Period =
  8h/d / Activity calendar, Work hours per day = 10h/d / User-entered activity duration
  = 30h / Actual duration display = 3d6h (30h duration/8h per day, based on the
  conversion factor set in Admin Preferences) / Expected duration display = 3d (30h
  duration/10h per day, based on the conversion factor set in the activity calendar)",
  and "To avoid unexpected display results, an administrator should mark the 'Use
  assigned calendar to specify the number of work hours for each time period' checkbox".

Before this file CUBI had no Time Periods tab at all: the only conversion factor in
the schedule composition path was read from the assigned calendar snapshot, with a
literal "8" behind it (src/construction_pm/authoritative_schedule_input_composer.py:201
and the same fallback inside the resource-leveling resolver). So the administrator had
no way to state the global factors the guide describes, and no way to say which source
decides. Both are measured here over the shipped preview composition: the tab is
written through the Administration routes, read back through the same row, and then
consulted by the code that converts an assignment rate into working days.

The default is the marked checkbox, because that is both the state the Help recommends
(p. 161) and CUBI's behaviour today - an unset tab changes no number. Clearing it is the
documented mode in which the tab's Hours/Day converts "always", so the calendars stop
being consulted, including for an assignment that has no versioned calendar at all.

The last two scenarios hold the owner's 2026-12-06 instruction. This tab converts, it
does not gate, so it carries no owner exemption of its own: the owner account gets the
same factor as every other account, and the only gate near it is the
edit-admin-preferences privilege on the write path, which the owner account holds
without being granted. Test accounts created here are deleted before the scenario
returns.
"""

from __future__ import annotations

import json
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from construction_pm.authoritative_schedule_input_composer import (
    AuthoritativeScheduleInputComposer,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_master_repository import CalendarMaster
from construction_pm.p6_time_periods import (
    TIME_PERIOD_ABBREVIATION_MAX,
    TimePeriods,
    policy_from_administration_store,
)
from construction_pm.preview.runtime import PreviewRepositories, open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)
from construction_pm.scheduling.calendar import WorkingCalendar
from construction_pm.scheduling.calendar_periods import CalendarTimePeriodFactors

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"

PASSWORD = "TimePer-2026-Test-1"  # throwaway, never the owner's

OWNER = DemoUser(
    "tp-platform-owner",
    "Platform owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)

# G57535-02 p. 607 names four fields; p. 694 names the checkbox and five
# abbreviations. CUBI's calendar defaults (scheduling/calendar_periods.py:35-38) are
# the shipped values, so an unset tab is today's behaviour rather than a new number.
DOCUMENTED_FIELDS = (
    "hours_per_day",
    "hours_per_week",
    "hours_per_month",
    "hours_per_year",
    "use_assigned_calendar_hours",
    "abbreviation_hour",
    "abbreviation_day",
    "abbreviation_week",
    "abbreviation_month",
    "abbreviation_year",
)

WIDEST = {
    "hours_per_day": 8,
    "hours_per_week": 40,
    "hours_per_month": 160,
    "hours_per_year": 2080,
    "use_assigned_calendar_hours": True,
    "abbreviation_hour": "h",
    "abbreviation_day": "d",
    "abbreviation_week": "",
    "abbreviation_month": "",
    "abbreviation_year": "",
}


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "HTTP_HOST": "preview",
        "wsgi.url_scheme": "http",
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _payload(status: int, body: bytes) -> dict:
    assert status == 200, body[:400]
    return _json(body)


def _read(app, cookie: str) -> dict:
    status, body = _request(app, "GET", f"{ADMIN}/preferences", cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _set_tab(app, cookie: str, **periods) -> tuple[int, bytes]:
    """Save the preferences row with the Time Periods tab set to ``periods``."""

    current = _read(app, cookie)
    tab = dict(current["time_periods"])
    tab.update(periods)
    return _request(
        app,
        "PUT",
        f"{ADMIN}/preferences",
        body={
            "currency": current["currency"],
            "unit_of_measure": current["unit_of_measure"],
            "date_display": current["date_display"],
            "decimal_places": current["decimal_places"],
            "fiscal_year_start_month": current["fiscal_year_start_month"],
            "wbs_category_name": current["wbs_category_name"],
            "password_policy_enabled": current["password_policy_enabled"],
            "view_currency": current.get("view_currency", ""),
            "id_lengths": current["id_lengths"],
            "data_limits": current["data_limits"],
            "time_periods": tab,
            "expected_revision": current["revision"],
        },
        cookie=cookie,
    )


def _tab(app, cookie: str) -> dict:
    return _read(app, cookie)["time_periods"]


def _code(body: bytes) -> str:
    return str(_json(body).get("code", ""))


def _scope(runtime) -> BackendScope:
    """The demo project's own tenant/project/revision, read from the seeded row."""

    row = runtime.connection.execute(
        "SELECT project_revision FROM preview_project WHERE tenant_id=? AND project_id=?",
        (PREVIEW_TENANT_ID, PROJECT),
    ).fetchone()
    assert row is not None, "the preview demo project is missing"
    return BackendScope(PREVIEW_TENANT_ID, PROJECT, int(row[0]))


class _Assignment:
    """The two assignment facts the conversion actually reads."""

    def __init__(self, calendar_id, calendar_version, period="week") -> None:
        self.calendar_id = calendar_id
        self.calendar_version = calendar_version
        self.units_per_time_period = period


def _composer(runtime, repositories, *, wired: bool = True):
    return AuthoritativeScheduleInputComposer(
        activity_repository=repositories.activities,
        relationship_repository=repositories.relationships,
        constraint_repository=repositories.constraints,
        calendar_repository=repositories.calendars,
        calendar_assignment_repository=repositories.calendar_assignments,
        calendar_snapshot_repository=repositories.calendar_snapshots,
        resource_assignment_repository=repositories.resource_assignments,
        resource_period_repository=repositories.resource_periods,
        project_schedule_settings_repository=repositories.settings,
        time_periods_policy=(
            policy_from_administration_store(repositories.administration)
            if wired
            else None
        ),
        wbs_repository=repositories.wbs,
    )


def _ten_hour_calendar(repositories, scope: BackendScope) -> CalendarMaster:
    """A versioned working calendar whose own Hours/Day is 10 (the Help's example)."""

    calendar = CalendarMaster(
        scope=scope,
        calendar_id="CAL-TP-10",
        calendar_version="1",
        kind="working-day",
        name="Ten hour day calendar",
    )
    repositories.calendars.save(calendar)
    repositories.calendar_snapshots.save(
        calendar,
        WorkingCalendar(
            time_period_factors=CalendarTimePeriodFactors(
                hours_per_day=Decimal("10"),
                hours_per_week=Decimal("50"),
                hours_per_month=Decimal("200"),
                hours_per_year=Decimal("2400"),
            )
        ),
    )
    return calendar


# ----------------------------------------------------------------------- the tab
def test_the_time_periods_tab_lists_the_documented_fields(tmp_path: Path) -> None:
    """p. 607 names four factors, p. 694 the checkbox and five abbreviations."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        tab = _tab(runtime.app, admin.session_id)
        assert sorted(tab) == sorted(DOCUMENTED_FIELDS), tab
        assert tab == WIDEST, tab

        before = _read(runtime.app, admin.session_id)["revision"]
        status, body = _set_tab(runtime.app, admin.session_id, hours_per_day=10)
        assert status == 200, body[:400]
        saved = _tab(runtime.app, admin.session_id)
        assert saved["hours_per_day"] == 10, saved
        # One field of the tab is saved at a time; the rest keep their values.
        assert saved["hours_per_week"] == 40 and saved["hours_per_year"] == 2080, saved
        assert _read(runtime.app, admin.session_id)["revision"] == before + 1

        # The checkbox is a real switch on the same row, and abbreviations round-trip.
        status, body = _set_tab(
            runtime.app,
            admin.session_id,
            use_assigned_calendar_hours=False,
            abbreviation_week="w",
            abbreviation_month="mo",
            abbreviation_year="yr",
        )
        assert status == 200, body[:400]
        saved = _tab(runtime.app, admin.session_id)
        assert saved["use_assigned_calendar_hours"] is False, saved
        assert saved["abbreviation_week"] == "w", saved
        assert saved["abbreviation_month"] == "mo", saved
        assert saved["abbreviation_year"] == "yr", saved
        # The other two tabs ride the same row and are not disturbed by this one.
        assert saved["hours_per_day"] == 10, saved
        assert _read(runtime.app, admin.session_id)["data_limits"]["eps_wbs_levels"] == 50
    finally:
        runtime.close()


def test_the_tab_refuses_what_the_dialog_does_not_offer(tmp_path: Path) -> None:
    """Each factor has its own stated range (p. 607); the checkbox takes a boolean."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cases = [
            ({"hours_per_day": 0}, "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"),
            ({"hours_per_day": 25}, "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"),
            ({"hours_per_week": 169}, "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"),
            ({"hours_per_week": 0}, "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"),
            ({"hours_per_month": 745}, "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"),
            ({"hours_per_year": 8785}, "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"),
            ({"hours_per_day": "8"}, "INVALID_ADMIN_TIME_PERIOD_HOURS"),
            ({"hours_per_day": True}, "INVALID_ADMIN_TIME_PERIOD_HOURS"),
            ({"hours_per_day": 7.5}, "INVALID_ADMIN_TIME_PERIOD_HOURS"),
            ({"hours_per_day": None}, "INVALID_ADMIN_TIME_PERIOD_HOURS"),
            ({"use_assigned_calendar_hours": "yes"}, "INVALID_ADMIN_USE_ASSIGNED_CALENDAR_HOURS"),
            ({"use_assigned_calendar_hours": 1}, "INVALID_ADMIN_USE_ASSIGNED_CALENDAR_HOURS"),
            (
                {"abbreviation_day": "x" * (TIME_PERIOD_ABBREVIATION_MAX + 1)},
                "ADMIN_TIME_PERIOD_ABBREVIATION_TOO_LONG",
            ),
            ({"abbreviation_day": 5}, "INVALID_ADMIN_TIME_PERIOD_ABBREVIATION"),
            ({"abbreviation_day": "a\nb"}, "INVALID_ADMIN_TIME_PERIOD_ABBREVIATION"),
            ({"hours_per_fortnight": 80}, "UNKNOWN_ADMIN_TIME_PERIOD_FIELD"),
            ({"owner_exempt": True}, "UNKNOWN_ADMIN_TIME_PERIOD_FIELD"),
        ]
        for tab, expected in cases:
            status, body = _set_tab(runtime.app, admin.session_id, **tab)
            assert status == 400, (tab, status, body[:300])
            assert _code(body) == expected, (tab, _code(body), body[:300])
        # A refused write leaves the stored tab exactly as it was.
        assert _tab(runtime.app, admin.session_id) == WIDEST
    finally:
        runtime.close()


def test_a_payload_that_omits_the_tab_keeps_the_stored_factors(tmp_path: Path) -> None:
    """The dialog sends one tab at a time; a saved factor is not reset by another."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _set_tab(
            runtime.app, admin.session_id, hours_per_day=7, use_assigned_calendar_hours=False
        )[0] == 200
        current = _read(runtime.app, admin.session_id)
        body = {
            "currency": current["currency"],
            "unit_of_measure": current["unit_of_measure"],
            "date_display": current["date_display"],
            "decimal_places": current["decimal_places"],
            "fiscal_year_start_month": current["fiscal_year_start_month"],
            "wbs_category_name": current["wbs_category_name"],
            "password_policy_enabled": current["password_policy_enabled"],
            "view_currency": current.get("view_currency", ""),
            "id_lengths": current["id_lengths"],
            "data_limits": current["data_limits"],
            "expected_revision": current["revision"],
        }
        status, response = _request(
            runtime.app, "PUT", f"{ADMIN}/preferences", body=body, cookie=admin.session_id
        )
        assert status == 200, response[:400]
        tab = _tab(runtime.app, admin.session_id)
        assert tab["hours_per_day"] == 7, tab
        assert tab["use_assigned_calendar_hours"] is False, tab

        # A rebuild of the row from the other side of the dialog - choosing a view
        # currency rewrites the whole record - carries the tab too, because the
        # service copies the stored tab rather than defaulting it.
        status, response = _request(
            runtime.app,
            "PATCH",
            f"{ADMIN}/preferences/view-currency",
            body={
                "currency_id": "",
                "expected_revision": _read(runtime.app, admin.session_id)["revision"],
            },
            cookie=admin.session_id,
        )
        assert status == 200, response[:400]
        carried = _tab(runtime.app, admin.session_id)
        assert carried["hours_per_day"] == 7, carried
        assert carried["use_assigned_calendar_hours"] is False, carried
    finally:
        runtime.close()


# -------------------------------------------------- which source converts a rate
def test_cleared_checkbox_makes_the_tab_the_only_conversion_factor(tmp_path: Path) -> None:
    """p. 694: cleared means "always use the Hours per Time Period settings you specify
    on this tab", so a calendar that says 10h/d is not the divisor any more."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        scope = _scope(runtime)
        repositories = PreviewRepositories.create(runtime.connection)
        _ten_hour_calendar(repositories, scope)

        # The calendar really does hold 10h/d, so the two sources disagree here exactly
        # as they do in the Help's example (G57535-02 pp. 160-161).
        composer = _composer(runtime, repositories)
        assert composer._load_calendar_hours_per_day(scope, "CAL-TP-10", "1") == Decimal("10")

        # Default state: the checkbox is marked, so the calendar converts.
        assert composer._hours_per_day_for_rate(scope, _Assignment("CAL-TP-10", "1")) == Decimal("10")

        # The administrator writes a global factor of 8 on the tab and clears the box.
        assert _set_tab(
            runtime.app,
            admin.session_id,
            hours_per_day=8,
            use_assigned_calendar_hours=False,
        )[0] == 200
        assert composer._hours_per_day_for_rate(scope, _Assignment("CAL-TP-10", "1")) == Decimal("8")

        # ...and the tab keeps deciding when it is the only number available.
        assert _set_tab(runtime.app, admin.session_id, hours_per_day=6)[0] == 200
        assert composer._hours_per_day_for_rate(scope, _Assignment(None, None)) == Decimal("6")
        assert composer._hours_per_day_for_rate(scope, _Assignment("", "")) == Decimal("6")
    finally:
        runtime.close()


def test_marked_checkbox_ignores_the_tab_and_uses_the_calendar(tmp_path: Path) -> None:
    """p. 694: marked means "ignore the Hours per Time Period settings on this tab"."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        scope = _scope(runtime)
        repositories = PreviewRepositories.create(runtime.connection)
        _ten_hour_calendar(repositories, scope)
        composer = _composer(runtime, repositories)

        assert _set_tab(runtime.app, admin.session_id, hours_per_day=3)[0] == 200
        assert _tab(runtime.app, admin.session_id)["use_assigned_calendar_hours"] is True
        # The tab says 3 and is ignored: the assignment's calendar says 10 and converts.
        assert composer._hours_per_day_for_rate(scope, _Assignment("CAL-TP-10", "1")) == Decimal("10")

        # Marking the box again after a global phase returns to the calendar.
        assert _set_tab(
            runtime.app, admin.session_id, use_assigned_calendar_hours=True
        )[0] == 200
        assert composer._hours_per_day_for_rate(scope, _Assignment("CAL-TP-10", "1")) == Decimal("10")

        # Marked with no calendar leaves the factor unresolved rather than borrowing the
        # tab's number, which is what the scheduler already fails closed on
        # (RESOURCE_DEPENDENT_CALENDAR_HOURS_PER_DAY_REQUIRED).
        assert composer._hours_per_day_for_rate(scope, _Assignment(None, None)) is None
    finally:
        runtime.close()


def test_an_unwired_surface_and_a_legacy_row_keep_today_behaviour(tmp_path: Path) -> None:
    """No policy, and a database written before the tab, both behave as CUBI did."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        scope = _scope(runtime)
        repositories = PreviewRepositories.create(runtime.connection)
        _ten_hour_calendar(repositories, scope)
        unwired = _composer(runtime, repositories, wired=False)
        assert unwired._hours_per_day_for_rate(scope, _Assignment("CAL-TP-10", "1")) == Decimal("10")

        # A stored row that predates the tab has no cell for it. Write a tab, then drop
        # the column the way an old database has it, converge through initialize(), and
        # read the tab back as an unset one instead of failing the whole record.
        assert _set_tab(
            runtime.app, admin.session_id, hours_per_day=7, hours_per_week=35
        )[0] == 200
        store = repositories.administration
        runtime.connection.execute(
            "ALTER TABLE project_administration_preferences DROP COLUMN time_periods"
        )
        runtime.connection.commit()
        store.initialize()
        legacy = store.read_preferences(scope.tenant_id, scope.project_id)
        assert legacy.time_periods == TimePeriods.defaults(), legacy.time_periods
        # The rest of the row survives the convergence: only the tab resets.
        assert legacy.data_limits.eps_wbs_levels == 50, legacy.data_limits
        assert (
            policy_from_administration_store(store).settings(
                scope.tenant_id, scope.project_id
            ).use_assigned_calendar_hours
            is True
        )
        # And with no tab to read, the calendar keeps converting exactly as before.
        assert unwired._hours_per_day_for_rate(scope, _Assignment("CAL-TP-10", "1")) == Decimal("10")
    finally:
        runtime.close()


# ---------------------------------------------------------------- the arithmetic
def test_the_documented_example_disagrees_between_the_two_modes() -> None:
    """G57535-02 p. 161: 30h is 3d6h under an 8h/d Admin tab and 3d under a 10h/d
    calendar. The two modes must produce exactly those two answers."""

    admin_tab = TimePeriods(hours_per_day=8, use_assigned_calendar_hours=False)
    calendar_mode = TimePeriods(hours_per_day=8, use_assigned_calendar_hours=True)

    assert admin_tab.split_for_display(Decimal("30"), "day") == (Decimal(3), Decimal(6))
    assert admin_tab.format_duration(Decimal("30"), "day") == "3d6h"

    # Marked: the tab is ignored and the activity calendar's 10h/d converts, which is
    # the "expected" display of the Help's example.
    resolved = calendar_mode.resolve_hours_per_day(Decimal("10"))
    assert resolved == Decimal("10")
    as_calendar = TimePeriods(hours_per_day=int(resolved))
    assert as_calendar.split_for_display(Decimal("30"), "day") == (Decimal(3), Decimal(0))
    assert as_calendar.format_duration(Decimal("30"), "day") == "3d"

    # Hour is the storage increment, so its factor is 1 by definition (p. 694).
    assert admin_tab.factor_for("hour") == Decimal(1)
    assert admin_tab.factor_for("WEEK") == Decimal(40)
    assert admin_tab.factor_for(" year ") == Decimal(2080)


def test_stored_abbreviations_are_what_a_time_period_displays() -> None:
    """p. 694: "For each time period increment, specify the abbreviation you want to use
    when displaying time unit values"."""

    periods = TimePeriods.from_payload(
        {
            "abbreviation_day": "روز",
            "abbreviation_hour": "س",
            "abbreviation_year": "yr",
        }
    )
    assert periods.abbreviation_for("day") == "روز"
    assert periods.format_duration(Decimal("30"), "day") == "3روز6س"
    # An increment the administrator left blank contributes no label, which is the
    # behaviour G57535-02 p. 203 describes for a time unit label that is not shown.
    assert periods.format_duration(Decimal("2080"), "year") == "1yr"
    assert periods.format_duration(Decimal("40"), "week") == "1"
    # The stored form round-trips, and a damaged cell cannot poison the record:
    # from_json skips what the tab would refuse to store instead of failing the read.
    restored = TimePeriods.from_json(periods.to_json())
    assert restored.abbreviation_day == "روز" and restored.abbreviation_week == ""
    damaged = TimePeriods.from_json('{"hours_per_day": 999, "abbreviation_day": "d"}')
    assert damaged.hours_per_day == 8, damaged
    assert damaged.abbreviation_day == "d", damaged


def test_the_store_keeps_the_tab_beside_the_other_two(tmp_path: Path) -> None:
    """One JSON cell on the revision-guarded row, like the ID Lengths and Data Limits
    tabs it shares the dialog with."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    admin = None
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _set_tab(
            runtime.app,
            admin.session_id,
            hours_per_day=7,
            hours_per_week=35,
            use_assigned_calendar_hours=False,
            abbreviation_month="mo",
        )[0] == 200
        row = runtime.connection.execute(
            "SELECT time_periods FROM project_administration_preferences"
        ).fetchone()
        stored = json.loads(row[0])
        assert stored["hours_per_day"] == 7 and stored["hours_per_week"] == 35, stored
        assert stored["use_assigned_calendar_hours"] is False, stored
        assert stored["abbreviation_month"] == "mo", stored
        # The exemption the other tabs carry for the owner account is never serialized.
        assert "owner_exempt" not in stored, stored
    finally:
        runtime.close()


def test_the_platform_owner_is_not_restricted_by_this_tab(tmp_path: Path) -> None:
    """Owner instruction 2026-12-06, read against a tab that converts rather than gates.

    The owner account must not be blocked, and it must not be special-cased into a
    different number either: the factor it schedules with is the factor every other
    account uses. The only gate here is the edit-admin-preferences privilege the guide
    names on p. 36 - "While all users can view these settings, a user must have special
    security privileges to edit them" - and the owner holds it without being granted.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    owner = runtime.sessions.create(OWNER).session_id
    user_id = ""
    try:
        scope = _scope(runtime)
        repositories = PreviewRepositories.create(runtime.connection)
        _ten_hour_calendar(repositories, scope)
        composer = _composer(runtime, repositories)

        # The owner writes the tab.
        assert _set_tab(
            runtime.app, owner, hours_per_day=8, use_assigned_calendar_hours=False
        )[0] == 200

        # A member account whose global profile has no edit-admin-preferences box reads
        # the tab (p. 36: "all users can view these settings") but cannot write it.
        created = _payload(
            *_request(
                runtime.app,
                "POST",
                f"{ADMIN}/users",
                body={
                    "login_name": "timeperiods-gate",
                    "personal_name": "Time Periods Gate",
                    "password": PASSWORD,
                    "modules": ["engineering"],
                },
                cookie=owner,
            )
        )["user"]
        user_id = str(created["user_id"])
        assert created["global_profile_id"] == "sp-global-read-only", created
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
        member = runtime.sessions.create(
            DemoUser(user_id, "Gate", "کاربر آزمون", "planner", frozenset({"project_admin"}))
        ).session_id
        assert _tab(runtime.app, member)["hours_per_day"] == 8
        status, body = _set_tab(runtime.app, member, hours_per_day=12)
        assert status == 403, body[:300]
        assert _code(body) == "ADMIN_PERMISSION_DENIED", body[:300]
        # And the owner writes the same tab again without being granted the box.
        assert _set_tab(runtime.app, owner, hours_per_day=9)[0] == 200
        assert _tab(runtime.app, owner)["hours_per_day"] == 9

        # Nobody, owner included, converts through a private factor. The number the tab
        # holds is the number both accounts schedule with, including the member session
        # that is not allowed to change it.
        assert _tab(runtime.app, member)["hours_per_day"] == 9, "the member reads the stored tab"
        factor = composer._hours_per_day_for_rate(scope, _Assignment("CAL-TP-10", "1"))
        assert factor == Decimal("9"), factor
        # The record has no exemption to grant, so no payload can ask for one and none is
        # ever stored beside the factors.
        assert not hasattr(TimePeriods.defaults(), "owner_exempt")
        assert "owner_exempt" not in repositories.administration.read_preferences(
            scope.tenant_id, scope.project_id
        ).time_periods.as_dict()
    finally:
        if user_id:
            assert _request(
                runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner
            )[0] == 200
        users = _payload(*_request(runtime.app, "GET", f"{ADMIN}/users", cookie=owner))["users"]
        assert "timeperiods-gate" not in [user["login_name"] for user in users]
        runtime.close()
