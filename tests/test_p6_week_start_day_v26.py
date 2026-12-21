"""ADM-004e - the General tab's Starting Day of Week, applied to the week CUBI labels.

Authority, read back from the archived corpus (the last test in this file repeats that
check, so a citation pointing at the neighbouring page fails here rather than shipping):

* G57535-02 ch. 12 printed p. 5, "Set the week start day (P6 Professional Only)":
  "You can specify the day on which the calendar week begins." ... "Click the General
  tab." / "In the Starting Day of Week section, select the day on which you want the
  workweek to begin.", under the Note "This setting applies to all global, project, and
  resource calendars." G57530-01 §4 printed p. 3 carries the same procedure and Note.
* G57535-02 ch. 14 printed p. 72, "General tab - Admin Preference dialog box (P6
  Professional Only)": "The General tab enables you to specify general default options,
  such as the weekday on which the calendar week begins." and "Starting Day of Week: The
  first day of the week for global, project, and resource calendars. You can select a new
  weekday."

Before this unit the stored day had exactly one consumer. The summarize run reads it
(http/project_lifecycle_routes.py:962-966, applied in p6_summarize_periods.py and
p6_resource_analyse_periods.py), the Administration window stores, validates and reads it
back (tests/test_admin_general_options_v26.py), and the calendar window's own title row
labels its weeks with it (apps/web/src/workspace-calendars.ts, weekStartOffset). Nothing
else in CUBI had a week to label, so the ledger held row 7 of chapter 12 as PARTIAL with
"no calendar surface reads the stored day" - a claim this file replaces with behaviour.

Two reads do group stored dates into weeks, and both are now the tab's week:

* the Tracking tab's bar chart and activity profile, which bucket a persisted finish and
  a persisted start (TrackingReadModelService, tracking_read_model.py:109-135);
* the Resource Explorer's time-phased columns, which bucket a stored period start
  (ResourceExplorerService, resource_explorer.py:469-500).

The web Resource Usage chart groups the same stored periods on the same cell, read
through the client's existing resolveWeekStartDay (apps/web/src/workspace-resources.ts),
which tests/resource-usage.test.ts and tests/workspace-resources.test.ts pin.

What the tab does not do, and this file proves rather than assumes: it moves no stored
date, it changes no amount, and it changes no working day. The Note says the setting
applies to the calendars, and the calendars CUBI stores keep their own weekday set -
"Riverside Mon-Fri (Gregorian)" answers to the same snapshot under all seven starts -
because a weekday set is rotation-invariant. The conservative reading of "applies to all
calendars" is therefore the label the week carries, which is what ch. 14's field text
defines ("the first day of the week"), not the days a calendar calls working.

Three week-shaped surfaces are left alone and stated as boundaries instead of widened:
report_schedules.py:263 waits on a weekday the schedule row itself names,
p6_financial_period_batch.py:163 steps to a weekday the Financial Periods dialog picks,
and form_builder_api.py:1406-1408 opens a weekly report window on Monday with no reader
for the tab. Only the last is a genuine unimplemented site, and the parity ledger records
it as one.

Every served scenario runs on its own freshly created preview database
(``open_preview_runtime(..., reset=True)``); no password or credential is involved.
"""

from __future__ import annotations

import inspect
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from construction_pm.administration_persistence import (
    AdministrationPreferences,
    SQLiteAdministrationStore,
    WEEK_START_DAYS,
)
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.p6_general_settings import (
    GeneralSettings,
    WEEK_START_SLOTS,
    policy_from_administration_store,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.resource_explorer import (
    ResourceExplorerRequest,
    ResourceExplorerService,
)
from construction_pm.scheduling.calendar import WorkingCalendar
from construction_pm.tracking_read_model import (
    TrackingReadModelService,
    TrackingRequest,
    TrackingSources,
)
from tests import test_tracking_read_model as tracking_fixture
from tests.test_p6_code_separator_v26 import ADMIN, P6, PROJECT, _json, _request
from tests.test_resource_explorer import SCOPE, _element, stores

NOW = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
TRACK = f"/api/projects/{PROJECT}/tracking"
ADMIN_PREFS = f"{ADMIN}/preferences"

# The two stored period starts the Resource Explorer leg seeds. 2026-10-03 is a Saturday
# and 2026-10-07 a Wednesday, so Monday's week splits them across 2026-09-28 and
# 2026-10-05 while Saturday's week - starting on the first date - joins them.
SEED_PERIODS = (
    ("WK-START", "2026-10-03", "6", "600"),
    ("WK-LATER", "2026-10-07", "3", "300"),
)

# Measured on the shipped preview register for preview-rps-01, not assumed.
MONDAY_BAR = [
    "2026-09-21", "2026-09-28", "2026-10-12", "2026-10-19", "2026-10-26",
    "2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30",
]
SATURDAY_BAR = [
    "2026-09-19", "2026-09-26", "2026-10-10", "2026-10-17", "2026-10-24",
    "2026-10-31", "2026-11-07", "2026-11-14", "2026-11-21", "2026-11-28",
]
# A Wednesday start needs one bucket more than Monday's ten, which is what a different
# boundary means: the same fourteen activities re-group, none is lost or counted twice.
WEDNESDAY_BAR = [
    "2026-09-16", "2026-09-23", "2026-09-30", "2026-10-14", "2026-10-21",
    "2026-10-28", "2026-11-04", "2026-11-11", "2026-11-18", "2026-11-25",
    "2026-12-02",
]
BAR_TOTALS = [2, 1, 1, 1, 1, 3, 1, 1, 1, 2]
MONDAY_PROFILE = [
    ("2026-09-21", 3, "0"), ("2026-10-05", 1, "5"), ("2026-10-19", 4, "29"),
    ("2026-10-26", 1, "6"), ("2026-11-02", 1, "7"), ("2026-11-16", 1, "5"),
    ("2026-11-23", 2, "7"), ("2026-11-30", 1, "2"),
]
SATURDAY_PROFILE = [
    ("2026-09-19", 3, "0"), ("2026-10-03", 1, "5"), ("2026-10-17", 4, "29"),
    ("2026-10-24", 1, "6"), ("2026-10-31", 1, "7"), ("2026-11-14", 1, "5"),
    ("2026-11-21", 2, "7"), ("2026-11-28", 1, "2"),
]
MONDAY_PERIODS = [("RPS-CIVIL-CREW", [("2026-09-28", "6", "600"), ("2026-10-05", "3", "300")])]
SATURDAY_PERIODS = [("RPS-CIVIL-CREW", [("2026-10-03", "9", "900")])]
WEDNESDAY_PERIODS = [("RPS-CIVIL-CREW", [("2026-09-30", "6", "600"), ("2026-10-07", "3", "300")])]
STORED_PERIODS = [("RPS-CIVIL-CREW", [("2026-10-03", "6", "600"), ("2026-10-07", "3", "300")])]
MONTH_PERIODS = [("RPS-CIVIL-CREW", [("2026-10-01", "9", "900")])]


def _set_week_start(app, cookie: str, day: str):
    """Save the General tab with only its starting day changed."""

    current = _prefs(app, cookie)
    return _request(
        app,
        "PUT",
        ADMIN_PREFS,
        body={
            "currency": current["currency"],
            "unit_of_measure": current["unit_of_measure"],
            "date_display": current["date_display"],
            "decimal_places": current["decimal_places"],
            "fiscal_year_start_month": current["fiscal_year_start_month"],
            "wbs_category_name": current["wbs_category_name"],
            "password_policy_enabled": current["password_policy_enabled"],
            "view_currency": current.get("view_currency", ""),
            "code_separator": current["code_separator"],
            "week_start_day": day,
            "id_lengths": current["id_lengths"],
            "data_limits": current["data_limits"],
            "expected_revision": current["revision"],
        },
        cookie=cookie,
    )


def _prefs(app, cookie: str) -> dict:
    status, body = _request(app, "GET", ADMIN_PREFS, cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _tracking(app, cookie: str, scale: str = "week") -> dict:
    status, body = _request(app, "GET", f"{TRACK}/read?scale={scale}", cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _bar(model: dict) -> list[tuple]:
    return [
        (
            entry["bucket"],
            entry["total"],
            entry["not_started"],
            entry["in_progress"],
            entry["completed"],
            entry["critical"],
        )
        for entry in model["bar_chart"]
    ]


def _profile(model: dict) -> list[tuple]:
    return [
        (entry["bucket"], entry["activity_count"], entry["duration"])
        for entry in model["profile"]
    ]


def _without_buckets(model: dict) -> str:
    """The whole read except the labels this unit is allowed to move."""

    clone = json.loads(json.dumps(model))
    for entry in clone["bar_chart"]:
        entry.pop("bucket")
    for entry in clone["profile"]:
        entry.pop("bucket")
    return json.dumps(clone, sort_keys=True)


def _seed_periods(app, cookie: str) -> None:
    """Two stored period rows on the seeded activity, so the pane has a week to group."""

    for assignment_id, period_start, units, cost in SEED_PERIODS:
        status, body = _request(
            app,
            "POST",
            f"{P6}/resource-assignments",
            body={
                "contract_version": "p6-resource-write-api.v1",
                "assignment_id": assignment_id,
                "activity_id": "A100",
                "resource_id": "RPS-CIVIL-CREW",
                "units": units,
                "planned_units": units,
                "remaining_units": units,
                "cost": cost,
                "planned_cost": cost,
                "remaining_cost": cost,
                "unit": "crew",
                "calendar_id": "CUBI-RPS-CAL",
                "units_per_time": units,
                "units_per_time_period": "day",
                "hours_per_units_time_period": "8",
            },
            cookie=cookie,
        )
        assert status == 200, body[:300]
        status, body = _request(
            app,
            "POST",
            f"{P6}/resource-assignment-periods",
            body={
                "contract_version": "p6-resource-write-api.v1",
                "assignment_id": assignment_id,
                "activity_id": "A100",
                "resource_id": "RPS-CIVIL-CREW",
                "period_start": period_start,
                "units": units,
                "cost": cost,
            },
            cookie=cookie,
        )
        assert status == 200, body[:300]


def _explorer(app, cookie: str, view: str = "resource", scale: str = "week") -> dict:
    status, body = _request(
        app,
        "GET",
        f"{TRACK}/resource-explorer?view={view}&scale={scale}",
        cookie=cookie,
    )
    assert status == 200, body[:400]
    return _json(body)


def _periods(payload: dict) -> list[tuple]:
    """Each element that has time-phased columns, as (row label, buckets)."""

    return [
        (
            element.get("resource_id") or element.get("role_id"),
            [
                (entry["bucket"], entry["units"], entry["cost"])
                for entry in element["periods"]
            ],
        )
        for element in payload["elements"]
        if element.get("periods")
    ]


def _stored_periods(app, cookie: str) -> list[tuple]:
    """The period rows themselves, which no label may move (sorted: the store's own
    iteration order is not this unit's claim, the stored dates are)."""

    status, body = _request(app, "GET", f"{P6}/resource-assignment-periods", cookie=cookie)
    assert status == 200, body[:400]
    return sorted(
        (entry["period"]["assignment_id"], entry["period"]["period_start"], entry["period"]["units"])
        for entry in _json(body)["periods"]
        if entry["period"]["assignment_id"].startswith("WK-")
    )


def _buckets(payload_or_rows) -> list[tuple]:
    """The bucket vectors alone, so a resource row and a role row can be compared."""

    rows = _periods(payload_or_rows) if isinstance(payload_or_rows, dict) else payload_or_rows
    return [entry for _, entry in rows]


def _open(tmp_path: Path):
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    return runtime, runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id


def _administration_store(week_start_day: str) -> SQLiteAdministrationStore:
    """A real preferences row, written through the store the Administration window uses."""

    store = SQLiteAdministrationStore(sqlite3.connect(":memory:"))
    store.initialize()
    store.write_preferences(
        AdministrationPreferences(
            tenant_id=SCOPE.tenant_id,
            project_id=SCOPE.project_id,
            currency="USD",
            unit_of_measure="day",
            date_display="gregorian",
            decimal_places=2,
            fiscal_year_start_month=1,
            wbs_category_name="Project Phase",
            week_start_day=week_start_day,
        ),
        expected_revision=0,
        actor_id="week-start-witness",
        occurred_at=NOW,
    )
    return store


# ------------------------------------------------------- the served Tracking tab


def test_an_unset_general_tab_keeps_both_week_reads_monday_anchored(tmp_path: Path) -> None:
    """No printed page gives a starting value, so the week stays the one CUBI showed.

    The shipped preview register spans eight weeks of a seeded project, and with the tab
    never opened every bucket opens on a Monday - the expression this unit replaced
    (tracking_read_model.py:113 before ADM-004e) rather than a new default invented here.
    """

    runtime, admin = _open(tmp_path)
    try:
        assert _prefs(runtime.app, admin)["week_start_day"] == ""
        model = _tracking(runtime.app, admin)
        assert [entry[0] for entry in _bar(model)] == MONDAY_BAR
        assert _profile(model) == MONDAY_PROFILE
        _seed_periods(runtime.app, admin)
        assert _periods(_explorer(runtime.app, admin)) == MONDAY_PERIODS
    finally:
        runtime.close()


def test_a_stored_saturday_rotates_both_reads_and_moves_no_amount(tmp_path: Path) -> None:
    """p. 5 step 3 with its Note: the day the administrator picks is the week both panes show.

    Every bucket label shifts to a Saturday and nothing else in either response changes -
    the counts, the durations, the summary, the rows and the stored period dates are
    compared in full, so a rotated boundary that quietly re-tallied a week would fail here.
    """

    runtime, admin = _open(tmp_path)
    try:
        _seed_periods(runtime.app, admin)
        before = _tracking(runtime.app, admin)
        before_periods = _periods(_explorer(runtime.app, admin))
        before_stored = _stored_periods(runtime.app, admin)
        assert [entry[0] for entry in _bar(before)] == MONDAY_BAR

        status, body = _set_week_start(runtime.app, admin, "saturday")
        assert status == 200, body[:300]
        assert _prefs(runtime.app, admin)["week_start_day"] == "saturday"

        after = _tracking(runtime.app, admin)
        assert [entry[0] for entry in _bar(after)] == SATURDAY_BAR
        assert [entry[1] for entry in _bar(after)] == BAR_TOTALS
        assert _profile(after) == SATURDAY_PROFILE
        assert _without_buckets(after) == _without_buckets(before)
        assert _periods(_explorer(runtime.app, admin)) == SATURDAY_PERIODS
        # The rows the buckets were built from are the rows that were stored.
        assert _stored_periods(runtime.app, admin) == before_stored == [
            ("WK-LATER", "2026-10-07", "3"),
            ("WK-START", "2026-10-03", "6"),
        ]
    finally:
        runtime.close()


def test_a_saved_starting_day_reaches_the_next_read_without_a_restart(
    tmp_path: Path,
) -> None:
    """The tab is read live, so the next pane paints on the week it now stores.

    One application object serves every read below: Monday, then Saturday, then Wednesday,
    then back to unset. Each write changes only labels, and returning to the unset tab
    reproduces the original Monday response byte for byte.
    """

    runtime, admin = _open(tmp_path)
    try:
        _seed_periods(runtime.app, admin)
        unset = _without_buckets(_tracking(runtime.app, admin))
        assert [entry[0] for entry in _bar(_tracking(runtime.app, admin))] == MONDAY_BAR

        assert _set_week_start(runtime.app, admin, "saturday")[0] == 200
        assert [entry[0] for entry in _bar(_tracking(runtime.app, admin))] == SATURDAY_BAR
        assert _periods(_explorer(runtime.app, admin)) == SATURDAY_PERIODS

        assert _set_week_start(runtime.app, admin, "wednesday")[0] == 200
        wednesday = _tracking(runtime.app, admin)
        assert [entry[0] for entry in _bar(wednesday)] == WEDNESDAY_BAR
        assert sum(entry[1] for entry in _bar(wednesday)) == sum(BAR_TOTALS) == 14
        assert _periods(_explorer(runtime.app, admin)) == WEDNESDAY_PERIODS

        assert _set_week_start(runtime.app, admin, "")[0] == 200
        assert _without_buckets(_tracking(runtime.app, admin)) == unset
        assert [entry[0] for entry in _bar(_tracking(runtime.app, admin))] == MONDAY_BAR
        assert _periods(_explorer(runtime.app, admin)) == MONDAY_PERIODS
    finally:
        runtime.close()


def test_a_refused_starting_day_changes_no_label(tmp_path: Path) -> None:
    """A write the tab rejects cannot reach a pane: the stored day and the week stay put.

    tests/test_admin_general_options_v26.py::test_a_week_start_outside_the_seven_days_is_
    refused pins the validation; what belongs here is the consequence, which is that the
    read after the refusal is the read before it.
    """

    runtime, admin = _open(tmp_path)
    try:
        _seed_periods(runtime.app, admin)
        assert _set_week_start(runtime.app, admin, "saturday")[0] == 200
        before = _without_buckets(_tracking(runtime.app, admin))
        status, body = _set_week_start(runtime.app, admin, "someday")
        assert status == 400, body[:200]
        assert _json(body)["code"] == "INVALID_ADMIN_WEEK_START_DAY", body[:200]
        assert _prefs(runtime.app, admin)["week_start_day"] == "saturday"
        assert _without_buckets(_tracking(runtime.app, admin)) == before
        assert [entry[0] for entry in _bar(_tracking(runtime.app, admin))] == SATURDAY_BAR
        assert _periods(_explorer(runtime.app, admin)) == SATURDAY_PERIODS
    finally:
        runtime.close()


def test_only_the_week_scale_follows_the_tab_and_both_views_agree(tmp_path: Path) -> None:
    """Day and month columns are stored dates and month bounds, so a weekday moves neither.

    Ch. 14 defines one field, the first day of the week; the same request at day scale
    keeps the period's own date and at month scale keeps the first of its month, while the
    role view and the resource view - two different aggregations of the same rows - carry
    the identical bucket sequence.
    """

    runtime, admin = _open(tmp_path)
    try:
        _seed_periods(runtime.app, admin)
        assert _set_week_start(runtime.app, admin, "saturday")[0] == 200

        assert _periods(_explorer(runtime.app, admin, scale="day")) == STORED_PERIODS
        assert _periods(_explorer(runtime.app, admin, scale="month")) == MONTH_PERIODS
        # The role view groups the same periods under the role instead of the resource
        # (the seeded crew has no primary role, so its row is "Unassigned"), which is why
        # the comparison below is on bucket vectors rather than on row labels.
        assert _buckets(_explorer(runtime.app, admin, view="role")) == _buckets(
            SATURDAY_PERIODS
        )
        assert _periods(_explorer(runtime.app, admin, view="role")) == [
            ("Unassigned", [("2026-10-03", "9", "900")])
        ]

        # A read the tab governs twice must not disagree with itself.
        resource = _explorer(runtime.app, admin, view="resource")
        role = _explorer(runtime.app, admin, view="role")
        assert json.dumps(resource["totals"], sort_keys=True) == json.dumps(
            role["totals"], sort_keys=True
        )

        day_before = _without_buckets(_tracking(runtime.app, admin, scale="day"))
        month_before = _without_buckets(_tracking(runtime.app, admin, scale="month"))
        assert _set_week_start(runtime.app, admin, "friday")[0] == 200
        assert _without_buckets(_tracking(runtime.app, admin, scale="day")) == day_before
        assert _without_buckets(_tracking(runtime.app, admin, scale="month")) == month_before
        # Friday is a different boundary again, so the week read does move.
        assert [entry[0] for entry in _bar(_tracking(runtime.app, admin))] != SATURDAY_BAR
    finally:
        runtime.close()


# ------------------------------------------------ the calendars the Note names


def test_the_stored_day_moves_no_working_day_in_any_calendar(tmp_path: Path) -> None:
    """"This setting applies to all global, project, and resource calendars" (p. 5 Note).

    Read with ch. 14 printed p. 72, which defines the field as "the first day of the week"
    for those calendars, the Note is about how a week is bounded, not about which days a
    calendar works. CUBI's calendars store their own weekday set, and the served snapshot
    of the seeded project calendar - Mon-Fri with one holiday - is byte-identical under all
    seven starts, which is the conservative reading made observable.
    """

    runtime, admin = _open(tmp_path)
    try:
        status, body = _request(runtime.app, "GET", f"{P6}/calendars", cookie=admin)
        assert status == 200, body[:300]
        paths = {
            entry["calendar_id"]: f"{P6}/calendars/{entry['calendar_id']}/{entry['calendar_version']}/snapshot"
            for entry in _json(body)["calendars"]
        }
        assert sorted(paths) == ["CUBI-RPS-CAL", "CUBI-RPS-CAL-TIME"]
        baselines = {}
        for calendar_id, path in paths.items():
            status, body = _request(runtime.app, "GET", path, cookie=admin)
            assert status == 200, body[:300]
            baselines[calendar_id] = json.dumps(_json(body), sort_keys=True)
        # The seeded project calendar is the Mon-Fri register with one holiday, which is
        # what makes the invariance below worth measuring at all.
        assert '"working_weekdays": [0, 1, 2, 3, 4]' in baselines["CUBI-RPS-CAL"]
        assert '"2026-10-28"' in baselines["CUBI-RPS-CAL"]

        for day in WEEK_START_DAYS:
            assert _set_week_start(runtime.app, admin, day)[0] == 200
            assert _prefs(runtime.app, admin)["week_start_day"] == day
            for calendar_id, baseline in baselines.items():
                status, body = _request(runtime.app, "GET", paths[calendar_id], cookie=admin)
                assert status == 200, body[:300]
                assert json.dumps(_json(body), sort_keys=True) == baseline, (day, calendar_id)

        # The same fact on the object the scheduler works with: a weekday set is
        # rotation-invariant, so no stored start adds or drops a working day.
        window = [date(2026, 10, 26) + timedelta(days=offset) for offset in range(14)]
        # A bare WorkingCalendar is Mon-Fri with no holiday, so ten of the fourteen days
        # are working days - and the list is the same for all seven stored starts.
        baseline_days = [day for day in window if WorkingCalendar().is_working_day(day)]
        assert [d.isoformat() for d in baseline_days] == [
            "2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30",
            "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06",
        ]
        for day_name in WEEK_START_DAYS:
            settings = GeneralSettings(week_start_day=day_name)
            assert settings.week_start_slot == WEEK_START_SLOTS[day_name]
            assert [d for d in window if WorkingCalendar().is_working_day(d)] == baseline_days
            assert settings.as_dict()["week_start_day"] == day_name
    finally:
        runtime.close()


def test_the_stored_week_always_covers_the_date_it_labels() -> None:
    """Each of the seven starts yields a seven-day bucket containing the date, every time.

    A rotated boundary that let one stored date fall outside its own bucket would split a
    week in one pane and not another, so the property is checked over every date of a whole
    year rather than over the few dates this unit happens to serve.
    """

    for day, slot in WEEK_START_SLOTS.items():
        settings = GeneralSettings(week_start_day=day)
        start = date(2026, 1, 1)
        stop = date(2026, 12, 31)
        cursor = start
        while cursor <= stop:
            bucket = settings.week_bucket_start(cursor)
            assert bucket <= cursor <= bucket + timedelta(days=6), (day, cursor)
            assert bucket.weekday() == slot, (day, bucket)
            # Exactly seven dates share the bucket, whatever the boundary.
            inside = [
                bucket + timedelta(days=offset) for offset in range(7)
            ]
            assert len({settings.week_bucket_start(d) for d in inside}) == 1, (day, bucket)
            cursor += timedelta(days=1)
        assert slot == WEEK_START_SLOTS[day]

    # Monday is the unset tab's week, so the conservative default is the week CUBI already
    # painted; the boundary is a label, never a recalculation.
    assert GeneralSettings().week_bucket_start(date(2026, 10, 7)) == date(2026, 10, 5)
    assert GeneralSettings(week_start_day="saturday").week_bucket_start(
        date(2026, 10, 7)
    ) == date(2026, 10, 3)


# ----------------------------------------------------------- the composed services


def test_a_service_wired_without_the_tab_keeps_the_week_it_shipped(stores) -> None:
    """The policy is optional on both services, so a deployment without it is unchanged.

    Two compositions hand the tab to the reads (the next test pins the wiring); a third
    built without it must keep reproducing the bucket tests/test_resource_explorer.py and
    tests/test_tracking_read_model.py already pin, which is what "no behaviour change for
    a caller that never passes it" has to mean for this unit. The ``stores`` fixture is
    the seeded explorer register that module already uses, imported rather than cloned.
    """

    holder = stores
    unpassed = ResourceExplorerService(holder.sources()).build(
        SCOPE, request=ResourceExplorerRequest()
    )
    assert _element(unpassed, "resource:R-CIV-1")["periods"] == [
        {"bucket": "2026-10-05", "units": "8", "cost": "800"}
    ]
    assert _element(unpassed, "resource:R-CON")["periods"] == [
        {"bucket": "2026-10-19", "units": "10", "cost": "50"}
    ]

    policy = policy_from_administration_store(_administration_store("saturday"))
    service = ResourceExplorerService(holder.sources(), general_settings=policy)
    rotated = service.build(SCOPE, request=ResourceExplorerRequest())
    assert _element(rotated, "resource:R-CIV-1")["periods"] == [
        {"bucket": "2026-10-03", "units": "8", "cost": "800"}
    ]
    assert _element(rotated, "resource:R-CIV-2")["periods"] == [
        {"bucket": "2026-10-03", "units": "4", "cost": "400"}
    ]
    assert _element(rotated, "resource:R-EOR")["periods"] == [
        {"bucket": "2026-10-10", "units": "6", "cost": "300"}
    ]
    assert _element(rotated, "resource:R-CON")["periods"] == [
        {"bucket": "2026-10-17", "units": "10", "cost": "50"}
    ]
    # Only the labels moved: the totals are the stored sums either way.
    assert rotated["totals"]["planned_units"] == unpassed["totals"]["planned_units"] == "28"

    def _tracking_service(general_settings=None) -> TrackingReadModelService:
        return TrackingReadModelService(
            schedule_facts_provider=lambda scope, auth: dict(tracking_fixture.FACTS),
            sources=TrackingSources(
                activity_repository=tracking_fixture.ActivityRepository(),
                wbs_repository=tracking_fixture.WBSRepository(),
                resource_assignment_repository=tracking_fixture.AssignmentRepository(),
                resource_repository=tracking_fixture.ResourceRepository(),
            ),
            general_settings=general_settings,
        )

    plain = _tracking_service().build(
        tracking_fixture.SCOPE,
        auth_context=tracking_fixture.AUTH,
        request=TrackingRequest(scale="week"),
    )
    assert [entry["bucket"] for entry in plain["bar_chart"]] == [
        "2026-01-05", "2026-01-12", "2026-02-02"
    ]
    assert [entry["bucket"] for entry in plain["profile"]] == ["2026-01-05", "2026-01-19"]

    moved = _tracking_service(
        policy_from_administration_store(_administration_store("saturday"))
    ).build(
        tracking_fixture.SCOPE,
        auth_context=tracking_fixture.AUTH,
        request=TrackingRequest(scale="week"),
    )
    assert [entry["bucket"] for entry in moved["bar_chart"]] == [
        "2026-01-03", "2026-01-10", "2026-01-31"
    ]
    assert [(e["bucket"], e["activity_count"], e["duration"]) for e in moved["profile"]] == [
        ("2026-01-03", 2, "12"), ("2026-01-17", 1, "14")
    ]
    # A Wednesday start splits Monday's two-activity bucket, which is grouping, not loss.
    split = _tracking_service(
        policy_from_administration_store(_administration_store("wednesday"))
    ).build(
        tracking_fixture.SCOPE,
        auth_context=tracking_fixture.AUTH,
        request=TrackingRequest(scale="week"),
    )
    assert [(e["bucket"], e["activity_count"], e["duration"]) for e in split["profile"]] == [
        ("2025-12-31", 1, "5"), ("2026-01-07", 1, "7"), ("2026-01-14", 1, "14")
    ]
    assert sum(e["total"] for e in split["bar_chart"]) == 3


def test_both_compositions_hand_the_stored_day_to_both_reads() -> None:
    """Neither read is optional wiring: each runtime passes the tab's policy to each.

    The builder accepts the policy as a keyword and forwards it to the tracking service and
    the explorer service; both runtimes name it in the same call. A dropped argument would
    still serve Monday, which is exactly the silent failure this guard exists for.
    """

    parameters = inspect.signature(build_project_lifecycle_wsgi_app).parameters
    assert "general_settings_policy" in parameters
    assert parameters["general_settings_policy"].default is None
    builder = inspect.getsource(build_project_lifecycle_wsgi_app)
    assert "general_settings=general_settings_policy," in builder
    assert builder.count("general_settings=general_settings_policy,") == 2, builder

    for name in ("TrackingReadModelService", "ResourceExplorerService"):
        cls = {"TrackingReadModelService": TrackingReadModelService, "ResourceExplorerService": ResourceExplorerService}[name]
        assert "general_settings" in inspect.signature(cls.__init__).parameters, name

    from construction_pm.deployment import production_runtime
    from construction_pm.preview import runtime as preview_runtime

    for module in (preview_runtime, production_runtime):
        source = inspect.getsource(module)
        assert "general_settings_policy=general_settings_policy," in source, module.__name__
        assert "general_settings_policy_from_store(" in source, module.__name__


# --------------------------------------------------------------------- corpus check

REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINEERING_CORPUS = (
    REPO_ROOT / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"
)
ADMINISTRATION_CORPUS = (
    REPO_ROOT / "docs" / "reference" / "help" / "administration-v26" / "pages.txt"
)


def _corpus_page(path: Path, chapter_pages: int, printed: int) -> str:
    """The chunk whose footer reads ``Page <printed> of <chapter_pages>``."""

    chunks = path.read_text(encoding="utf-8", errors="replace").split("\f")
    marker = f"Page {printed} of {chapter_pages}"
    hits = [i for i, chunk in enumerate(chunks) if marker in chunk]
    assert len(hits) == 1, f"{marker}: found in {len(hits)} chunks of {path.parent.name}"
    return " ".join(chunks[hits[0]].split())


def test_the_help_pages_this_unit_quotes_carry_its_sentences() -> None:
    """The two chapters say what this unit enforces, on the pages it cites."""

    assert ENGINEERING_CORPUS.exists(), ENGINEERING_CORPUS
    assert ADMINISTRATION_CORPUS.exists(), ADMINISTRATION_CORPUS

    heading = "Set the week start day (P6 Professional Only)"
    opening = "You can specify the day on which the calendar week begins."
    step = (
        "In the Starting Day of Week section, select the day on which you want the "
        "workweek to begin."
    )
    note = "This setting applies to all global, project, and resource calendars."
    field = (
        "Starting Day of Week: The first day of the week for global, project, and "
        "resource calendars. You can select a new weekday."
    )

    # G57535-02 ch. 12 printed p. 5: the procedure and the Note this unit's scope comes from.
    eng_p5 = _corpus_page(ENGINEERING_CORPUS, 49, 5)
    assert heading in eng_p5, eng_p5[:300]
    assert opening in eng_p5
    assert "Click the General tab." in eng_p5
    assert step in eng_p5, eng_p5[:300]
    assert note in eng_p5, eng_p5[:300]

    # G57530-01 §4 printed p. 3 carries the same four sentences.
    admin_p3 = _corpus_page(ADMINISTRATION_CORPUS, 7, 3)
    assert heading in admin_p3, admin_p3[:300]
    assert opening in admin_p3
    assert step in admin_p3
    assert note in admin_p3

    # G57535-02 ch. 14 printed p. 72: the field definition, which is the page the dialog
    # citation names - printed p. 71 is the Funding Source page and carries none of it.
    general_tab = _corpus_page(ENGINEERING_CORPUS, 187, 72)
    assert "General tab - Admin Preference dialog box" in general_tab, general_tab[:300]
    assert (
        "The General tab enables you to specify general default options, such as the "
        "weekday on which the calendar week begins." in general_tab
    ), general_tab[:300]
    assert field in general_tab, general_tab[:300]

    neighbour = _corpus_page(ENGINEERING_CORPUS, 187, 71)
    assert "Funding Source in Use dialog box" in neighbour, neighbour[:300]
    assert "Starting Day of Week" not in neighbour
    assert field not in neighbour
    assert note not in neighbour
