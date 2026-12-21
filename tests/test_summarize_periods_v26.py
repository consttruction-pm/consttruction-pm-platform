"""Admin, Preferences - Options tab, "Select summarization periods" (TOOLS-005).

Authority, quoted from the Help v26 corpus archived in this repository
(``docs/reference/help/engineering-v26/pages.txt``):

* ch. 11 "Summary Service", printed page 9 of 31 (``:23424-23455``): "In the 'Select
  summarization periods' section, choose how you want to summarize and store resource data:
  By calendar, By financial period, or both. If you choose to summarize and store resource
  data by calendar intervals, in the WBS Level field, choose the time interval, such as week
  or month, for storing summarized activity data. Then, in the Resource/Role Assignment Level
  field, choose the time interval, such as week or month, for storing summarized resource
  data."
* ch. 12 "Defining Administrative Preferences (P6 Professional Only)", printed page 7 of 49
  (``:24930-24979``) repeats the same procedure, which is where the dialog itself lives.
* ch. 14 "Options tab - Admin Preferences dialog box (P6 Professional Only)", printed page
  108 of 187 (``:33596-33620``) defines the controls and the one shipped default: "By
  calendar: Choose this option if you want to summarize and store activity and resource
  spreads according to the calendar intervals you specify in the WBS Level and Resource/Role
  Assignment Level fields. This option is selected by default", and "By financial period:
  Select this option if you want to summarize and store activity and resource data in
  financial period intervals that correspond to the range of financial periods defined in the
  Financial Periods dictionary."

Before this file the section had no storage at all, and the product said so in its own
Tools ▸ Summarize catalogue (``src/construction_pm/summarize.py:70``: "Admin > Preferences
summarization periods are not stored by this build"). These scenarios drive the section
through the three layers that now carry it - the record, the preferences row on both engines,
and the HTTP surface the dialog calls - so a green run means an administrator's marks and
intervals are the values the product stores and reads back.

Each route scenario runs on its own freshly created preview database
(``open_preview_runtime(..., reset=True)``), so nothing a test writes leaks into another.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from construction_pm.administration_persistence import (
    AdministrationPreferences,
    PostgresAdministrationStore,
    SQLiteAdministrationStore,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_financial_period_repository import P6FinancialPeriod
from construction_pm.p6_summarize_periods import (
    DEFAULT_SUMMARIZE_INTERVAL,
    P6SummarizePeriodError,
    SUMMARIZE_PERIOD_INCREMENTS,
    SUMMARIZE_PERIOD_LABELS,
    SUMMARIZE_PERIOD_MODE_CALENDAR,
    SUMMARIZE_PERIOD_MODE_FINANCIAL,
    SummarizePeriods,
    periods_or_defaults,
    policy_from_administration_store,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from tests.test_admin_general_options_v26 import _entity, _put, _request
from tests.test_administration_api import BASE
from tests.test_postgres_administration_store import FakeConnection, Result

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)

# The four controls, as ch. 14 printed p. 108 prints them.
_UNSET = {
    "by_calendar": True,
    "by_financial_period": False,
    "wbs_interval": "month",
    "resource_interval": "month",
}

# A stored preferences row in the order the Postgres store selects its columns, with the
# section's own cell last so the twenty indices before it keep their meaning.
_PG_ROW = (
    "USD",
    "day",
    "gregorian",
    2,
    1,
    "Project Phase",
    "",
    1,
    "",
    "",
    "",
    "",
    "[]",
    "{}",
    "{}",
    "{}",
    "http://docs.oracle.com/cd/E63417_01_01/client_help/",
    0,
    "",
    1,
    "2026-12-05T00:00:00+00:00",
    "preview-admin",
    "{}",
    # Step 69's Earned Value cell, appended last for the same reason this cell was.
    "{}",
)


def _code(body: bytes) -> str:
    return str(json.loads(body).get("code", ""))


def _tab(app, cookie: str) -> dict:
    status, body = _request(app, "GET", f"{BASE}/preferences", cookie=cookie)
    assert status == 200, body[:400]
    return json.loads(body)


def _period(period_id: str, start: str, end: str) -> SimpleNamespace:
    """A Financial Periods dictionary row, as far as the bucket rule reads it."""

    return SimpleNamespace(period_id=period_id, start_date=start, end_date=end)


# ------------------------------------------------------------------ the record
def test_the_unset_section_carries_the_printed_starting_state() -> None:
    """p. 108 marks By calendar and prints no default sentence for By financial period."""

    periods = SummarizePeriods.defaults()
    assert periods.as_dict() == _UNSET
    assert periods.modes() == (SUMMARIZE_PERIOD_MODE_CALENDAR,)
    assert DEFAULT_SUMMARIZE_INTERVAL == "month"
    # "such as week or month" is the whole printed vocabulary of examples; the set CUBI
    # accepts is its existing rate-period set without "hour", which P6 already stores at.
    assert SUMMARIZE_PERIOD_INCREMENTS == ("day", "week", "month", "year")


def test_choosing_both_boxes_is_a_supported_shape_and_clearing_both_is_a_state() -> None:
    """ch. 11 printed p. 9 names three choices - calendar, financial, or both - and no fourth.

    Both on one run is legal ("the runtime of summarizer jobs will increase", p. 10), and the
    cleared state is reachable from the dialog because p. 10 describes clearing a marked box;
    it narrows what the next run writes rather than being refused.
    """

    both = SummarizePeriods(by_calendar=True, by_financial_period=True)
    assert both.modes() == (SUMMARIZE_PERIOD_MODE_CALENDAR, SUMMARIZE_PERIOD_MODE_FINANCIAL)
    both.validate()

    neither = SummarizePeriods(by_calendar=False, by_financial_period=False)
    neither.validate()
    # An empty list is the answer that says "this run stores no spreads of either kind".
    assert neither.modes() == ()


def test_the_intervals_answer_only_the_calendar_mode() -> None:
    """p. 108 states both fields inside the By calendar sentence; the financial width belongs
    to the dictionary, so the module declines to invent one."""

    periods = SummarizePeriods(wbs_interval="week", resource_interval="day")
    assert periods.interval_for("calendar", "activity") == "week"
    assert periods.interval_for("calendar", "resource") == "day"
    assert periods.interval_for("financial", "activity") is None
    assert periods.interval_for("financial", "resource") is None


def test_a_payload_that_names_one_field_leaves_the_other_three_alone() -> None:
    """The rule the ID Lengths, Data Limits and Time Periods tabs of the same dialog follow."""

    stored = SummarizePeriods(by_calendar=True, wbs_interval="week", resource_interval="year")
    merged = SummarizePeriods.merged(stored, {"by_financial_period": True})
    assert merged.as_dict() == {
        "by_calendar": True,
        "by_financial_period": True,
        "wbs_interval": "week",
        "resource_interval": "year",
    }
    assert SummarizePeriods.merged(stored, None) == stored


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"wbs_interval": "fortnight"}, "UNSUPPORTED_ADMIN_SUMMARIZE_INTERVAL"),
        ({"resource_interval": "hour"}, "UNSUPPORTED_ADMIN_SUMMARIZE_INTERVAL"),
        ({"wbs_interval": 4}, "INVALID_ADMIN_SUMMARIZE_INTERVAL"),
        # The same dialog reads its other checkboxes as booleans, so "true" is refused rather
        # than coerced: one record cannot carry two spelling rules for one checkbox.
        ({"by_calendar": "true"}, "INVALID_ADMIN_SUMMARIZE_PERIOD_FLAG"),
        ({"by_financial_period": 1}, "INVALID_ADMIN_SUMMARIZE_PERIOD_FLAG"),
        # A field the section does not have is refused instead of dropped, so a typo cannot
        # silently mark a box.
        ({"access_mode": "Shared"}, "UNKNOWN_ADMIN_SUMMARIZE_PERIOD_FIELD"),
        ([("by_calendar", True)], "INVALID_ADMIN_SUMMARIZE_PERIODS"),
    ],
)
def test_a_value_the_section_cannot_show_is_refused_by_name(payload, code: str) -> None:
    with pytest.raises(P6SummarizePeriodError) as raised:
        SummarizePeriods.merged(SummarizePeriods.defaults(), payload)
    assert raised.value.code == code


def test_a_damaged_stored_row_costs_one_field_and_not_the_record() -> None:
    """One bad cell cannot make the whole preferences row unreadable; every surviving field
    is still checked, and the write path validates the section again."""

    damaged = SummarizePeriods.from_json(
        '{"by_calendar": "yes", "by_financial_period": true, "wbs_interval": 4,'
        ' "resource_interval": "week"}'
    )
    assert damaged.as_dict() == {
        "by_calendar": True,  # the default, because the stored flag was not a boolean
        "by_financial_period": True,
        "wbs_interval": "month",  # the default, because 4 is not an interval
        "resource_interval": "week",  # survived
    }
    # A blank, absent, or non-mapping cell is an unset section rather than an error.
    assert SummarizePeriods.from_json("").as_dict() == _UNSET
    assert SummarizePeriods.from_json(None).as_dict() == _UNSET
    assert SummarizePeriods.from_json("not json").as_dict() == _UNSET
    assert SummarizePeriods.from_json("[1,2]").as_dict() == _UNSET


def test_the_json_cell_round_trips_through_the_storage_key_order() -> None:
    periods = SummarizePeriods(
        by_calendar=False, by_financial_period=True, wbs_interval="year", resource_interval="day"
    )
    assert json.loads(periods.to_json()) == periods.as_dict()
    assert SummarizePeriods.from_json(periods.to_json()) == periods


# ------------------------------------------------------------------- buckets
def test_a_calendar_bucket_covers_the_interval_it_names() -> None:
    """WBS Level is "the time interval, such as week or month, for storing summarized activity
    data", so the bucket both starts and ends inside it."""

    moment = date(2026, 3, 17)
    assert SummarizePeriods(wbs_interval="day").calendar_bucket_end(moment) == moment
    assert SummarizePeriods(wbs_interval="week").calendar_bucket_start(moment) == date(2026, 3, 16)
    assert SummarizePeriods(wbs_interval="week").calendar_bucket_end(moment) == date(2026, 3, 22)
    assert SummarizePeriods(wbs_interval="month").calendar_bucket_start(moment) == date(2026, 3, 1)
    assert SummarizePeriods(wbs_interval="month").calendar_bucket_end(moment) == date(2026, 3, 31)
    assert SummarizePeriods(wbs_interval="year").calendar_bucket_start(moment) == date(2026, 1, 1)
    assert SummarizePeriods(wbs_interval="year").calendar_bucket_end(moment) == date(2026, 12, 31)
    # The key is the bucket's first day, which is what a stored spread row states alongside it.
    assert SummarizePeriods(wbs_interval="month").calendar_bucket_key(moment) == "2026-03-01"
    # A February that is not 28 days long is still one month.
    assert SummarizePeriods(wbs_interval="month").calendar_bucket_end(
        date(2024, 2, 9)
    ) == date(2024, 2, 29)


def test_the_week_bucket_defers_to_the_general_tab_starting_day_of_week() -> None:
    """ch. 12 printed p. 5 makes the weekday global ("This setting applies to all global,
    project, and resource calendars"), and that tab already owns the table."""

    monday = SummarizePeriods(wbs_interval="week")
    thursday = date(2026, 3, 19)
    assert monday.calendar_bucket_start(thursday) == date(2026, 3, 16)
    sunday_first = lambda value: value - timedelta(days=(value.weekday() + 1) % 7)
    assert monday.calendar_bucket_start(thursday, week_bucket_start=sunday_first) == date(
        2026, 3, 15
    )


def test_the_financial_bucket_is_the_dictionaries_and_nothing_else() -> None:
    """p. 108: the spread lands "in financial period intervals that correspond to the range of
    financial periods defined in the Financial Periods dictionary". A date no period covers
    has no bucket; a dictionary with no periods summarizes nothing by financial period."""

    periods = SummarizePeriods(by_financial_period=True)
    rows = [_period("FP-MAR", "2026-03-01", "2026-03-31"), _period("FP-FEB", "2026-02-01", "2026-02-28")]
    assert periods.financial_bucket(date(2026, 3, 17), rows) == (
        "FP-MAR",
        "2026-03-01",
        "2026-03-31",
    )
    # A hand-built dictionary can overlap; the narrowest covering row wins so a stored bucket
    # never silently claims more days than it states.
    overlapping = rows + [_period("FP-WIDE", "2026-03-04", "2026-03-18")]
    assert periods.financial_bucket(date(2026, 3, 17), overlapping) == (
        "FP-WIDE",
        "2026-03-04",
        "2026-03-18",
    )
    assert periods.financial_bucket(date(2026, 9, 1), rows) is None
    assert periods.financial_bucket(date(2026, 3, 17), ()) is None
    # A row whose end precedes its start cannot be a bucket either.
    assert periods.financial_bucket(
        date(2026, 3, 17), [_period("FP-BAD", "2026-03-31", "2026-03-01")]
    ) is None


def test_the_dictionary_rows_own_type_is_accepted() -> None:
    """The rule reads the dictionary's rows, not a test-shaped copy of them."""

    row = P6FinancialPeriod(
        scope=BackendScope("T", "P", 1),
        period_id="FP-2026-03",
        name="March 2026",
        start_date="2026-03-01",
        end_date="2026-03-31",
    )
    assert SummarizePeriods().financial_bucket(date(2026, 3, 17), [row]) == (
        "FP-2026-03",
        "2026-03-01",
        "2026-03-31",
    )


def test_a_bucket_date_that_is_not_a_date_is_refused() -> None:
    for bad in ("2026-03-17", 4, None):
        with pytest.raises(P6SummarizePeriodError) as raised:
            SummarizePeriods().calendar_bucket_start(bad)
        assert raised.value.code == "INVALID_ADMIN_SUMMARIZE_BUCKET_DATE"
    with pytest.raises(P6SummarizePeriodError) as raised:
        SummarizePeriods().calendar_bucket_start(date(2026, 3, 17), interval="fortnight")
    assert raised.value.code == "UNSUPPORTED_ADMIN_SUMMARIZE_INTERVAL"
    with pytest.raises(P6SummarizePeriodError) as raised:
        SummarizePeriods().interval_for("hourly", "activity")
    assert raised.value.code == "UNKNOWN_ADMIN_SUMMARIZE_MODE"
    with pytest.raises(P6SummarizePeriodError) as raised:
        SummarizePeriods().interval_for("calendar", "portfolio")
    assert raised.value.code == "UNKNOWN_ADMIN_SUMMARIZE_LEVEL"


# ------------------------------------------------------------------- storage
def test_the_section_survives_a_write_and_a_read(tmp_path: Path) -> None:
    store = SQLiteAdministrationStore(sqlite3.connect(tmp_path / "admin.sqlite3"))
    store.initialize()

    stored = store.write_preferences(
        _entity(
            summarize_periods=SummarizePeriods(
                by_calendar=True,
                by_financial_period=True,
                wbs_interval="week",
                resource_interval="day",
            )
        ),
        expected_revision=0,
        actor_id="preview-admin",
        occurred_at=NOW,
    )
    assert stored.summarize_periods.as_dict() == {
        "by_calendar": True,
        "by_financial_period": True,
        "wbs_interval": "week",
        "resource_interval": "day",
    }
    read_back = store.read_preferences("T", "P")
    assert read_back.summarize_periods == stored.summarize_periods
    # The policy view of the same row is what a summarization run reads, so a saved interval
    # applies to the next run rather than only to the dialog.
    policy = policy_from_administration_store(store)
    assert policy.periods("T", "P").interval_for("calendar", "resource") == "day"
    assert periods_or_defaults(policy, "T", "P").modes() == ("calendar", "financial")
    # A surface wired without the policy keeps the printed default instead of failing.
    assert periods_or_defaults(None, "T", "P").as_dict() == _UNSET


def test_an_industry_rename_carries_the_section_unchanged(tmp_path: Path) -> None:
    """Every rebuild of the preferences row has to carry the section: a rename of the WBS
    category has no summarization control, and dropping the four fields would reset the
    administrator's intervals behind their back."""

    store = SQLiteAdministrationStore(sqlite3.connect(tmp_path / "admin-carry.sqlite3"))
    store.initialize()
    store.write_preferences(
        _entity(summarize_periods=SummarizePeriods(wbs_interval="year")),
        expected_revision=0,
        actor_id="preview-admin",
        occurred_at=NOW,
    )
    current = store.read_preferences("T", "P")
    rebuilt = AdministrationPreferences(
        tenant_id=current.tenant_id,
        project_id=current.project_id,
        currency=current.currency,
        wbs_category_name="Phase",
        summarize_periods=current.summarize_periods,
    )
    assert rebuilt.summarize_periods.wbs_interval == "year"


def test_a_database_predating_the_section_reads_the_printed_default(tmp_path: Path) -> None:
    """Migration step 56 is additive: an existing row keeps its values and gains the unset
    section, rather than a missing-column error on the next read."""

    connection = sqlite3.connect(tmp_path / "old.sqlite3")
    connection.execute(
        """CREATE TABLE project_administration_preferences (
            tenant_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            currency TEXT NOT NULL,
            unit_of_measure TEXT NOT NULL,
            date_display TEXT NOT NULL,
            decimal_places INTEGER NOT NULL,
            fiscal_year_start_month INTEGER NOT NULL,
            wbs_category_name TEXT NOT NULL,
            revision INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            PRIMARY KEY (tenant_id, project_id))"""
    )
    connection.execute(
        """INSERT INTO project_administration_preferences
               (tenant_id, project_id, currency, unit_of_measure, date_display,
                decimal_places, fiscal_year_start_month, wbs_category_name,
                revision, updated_at, updated_by)
           VALUES ('T', 'P', 'USD', 'day', 'gregorian', 2, 1, 'Project Phase',
                   7, '2026-12-05T00:00:00+00:00', 'preview-admin')"""
    )
    connection.commit()

    store = SQLiteAdministrationStore(connection)
    store.initialize()

    before = store.read_preferences("T", "P")
    assert before.revision == 7
    assert before.summarize_periods.as_dict() == _UNSET

    store.write_preferences(
        _entity(tenant_id="T", project_id="P", summarize_periods=SummarizePeriods(
            by_calendar=False, by_financial_period=True
        )),
        expected_revision=7,
        actor_id="preview-admin",
        occurred_at=NOW,
    )
    after = store.read_preferences("T", "P")
    assert after.summarize_periods.modes() == (SUMMARIZE_PERIOD_MODE_FINANCIAL,)


def test_the_postgres_statement_binds_the_section_as_one_cell_before_the_cas() -> None:
    connection = FakeConnection(
        Result(rowcount=1),
        Result([_PG_ROW]),
        Result([]),
        Result([]),
    )

    PostgresAdministrationStore(connection).write_preferences(
        _entity(summarize_periods=SummarizePeriods(wbs_interval="week")),
        expected_revision=1,
        actor_id="preview-admin",
        occurred_at=NOW,
    )

    statement, params = connection.calls[0]
    assert "%s" in statement and "?" not in statement
    assert "summarize_periods = EXCLUDED.summarize_periods" in statement
    cell = json.loads(params[24])
    assert cell["wbs_interval"] == "week"
    # The Earned Value tab is named by the same statement's SET list, and its cell
    # follows this one (ch. 14 printed p. 57).
    assert "earned_value = EXCLUDED.earned_value" in statement
    assert json.loads(params[25]) == {
        "performance_technique": "ACTIVITY_PERCENT_COMPLETE",
        "etc_technique": "REMAINING_COST",
        "performance_factor": None,
        "calculation_mode": "PLANNED_VALUES_PLANNED_DATES",
    }
    # The optimistic-concurrency value still closes the statement.
    assert params[26] == 1


# ---------------------------------------------------------------------- route
def test_the_dialog_saves_the_section_and_reads_it_back(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        # GET on an untouched row is the printed starting state, and the derived mode list is
        # the one the next summarization run may write.
        unset = _tab(runtime.app, admin.session_id)
        assert unset["summarize_periods"] == _UNSET
        assert unset["summarize_periods_modes"] == ["calendar"]

        status, body = _put(
            runtime.app,
            admin.session_id,
            {
                "currency": unset["currency"],
                "unit_of_measure": unset["unit_of_measure"],
                "date_display": unset["date_display"],
                "decimal_places": unset["decimal_places"],
                "fiscal_year_start_month": unset["fiscal_year_start_month"],
                "wbs_category_name": unset["wbs_category_name"],
                "expected_revision": unset["revision"],
                "summarize_periods": {
                    "by_calendar": True,
                    "by_financial_period": True,
                    "wbs_interval": "week",
                    "resource_interval": "day",
                },
            },
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["summarize_periods"] == {
            "by_calendar": True,
            "by_financial_period": True,
            "wbs_interval": "week",
            "resource_interval": "day",
        }
        assert saved["summarize_periods_modes"] == ["calendar", "financial"]
        # The write is durable, not echoed: a fresh GET reads the row back.
        assert _tab(runtime.app, admin.session_id)["summarize_periods"] == saved[
            "summarize_periods"
        ]
    finally:
        runtime.close()


def test_a_body_that_omits_the_section_keeps_the_stored_marks(tmp_path: Path) -> None:
    """The rule every other tab of the dialog follows: a key the client never sent belongs to
    a control that dialog does not have."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        base = _tab(runtime.app, admin.session_id)
        body = {
            "currency": base["currency"],
            "unit_of_measure": base["unit_of_measure"],
            "date_display": base["date_display"],
            "decimal_places": base["decimal_places"],
            "fiscal_year_start_month": base["fiscal_year_start_month"],
            "wbs_category_name": base["wbs_category_name"],
        }
        assert (
            _put(
                runtime.app,
                admin.session_id,
                dict(body, expected_revision=0, summarize_periods={"wbs_interval": "year"}),
            )[0]
            == 200
        )
        stored = _tab(runtime.app, admin.session_id)["summarize_periods"]
        assert stored["wbs_interval"] == "year"
        assert stored["by_financial_period"] is False

        assert _put(runtime.app, admin.session_id, dict(body, expected_revision=1))[0] == 200
        assert _tab(runtime.app, admin.session_id)["summarize_periods"] == stored
    finally:
        runtime.close()


def test_a_partial_section_payload_changes_only_the_named_control(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        base = _tab(runtime.app, admin.session_id)
        envelope = {
            "currency": base["currency"],
            "unit_of_measure": base["unit_of_measure"],
            "date_display": base["date_display"],
            "decimal_places": base["decimal_places"],
            "fiscal_year_start_month": base["fiscal_year_start_month"],
            "wbs_category_name": base["wbs_category_name"],
        }
        assert (
            _put(
                runtime.app,
                admin.session_id,
                dict(
                    envelope,
                    expected_revision=0,
                    summarize_periods={"by_financial_period": True, "resource_interval": "week"},
                ),
            )[0]
            == 200
        )
        stored = _tab(runtime.app, admin.session_id)["summarize_periods"]
        assert stored == {
            "by_calendar": True,  # the printed default, never sent by this body
            "by_financial_period": True,
            "wbs_interval": "month",
            "resource_interval": "week",
        }

        # A second partial body has to merge into what the row now holds. Every field the first
        # write left at its shipped default would pass this leg either way, so the non-default
        # "week" above is the only claim here that distinguishes merging over the stored section
        # from merging over the defaults.
        assert (
            _put(
                runtime.app,
                admin.session_id,
                dict(envelope, expected_revision=1, summarize_periods={"by_calendar": False}),
            )[0]
            == 200
        )
        assert _tab(runtime.app, admin.session_id)["summarize_periods"] == {
            "by_calendar": False,
            "by_financial_period": True,  # stored, never re-sent
            "wbs_interval": "month",
            "resource_interval": "week",  # stored, never re-sent
        }
        # And clearing both boxes is a state, not a refusal (ch. 11 printed p. 10).
        assert _tab(runtime.app, admin.session_id)["summarize_periods_modes"] == ["financial"]
        # And clearing both boxes is a state the row records, not a refusal (ch. 11 printed p. 10:
        # the operator who "clear[s] the checkbox and summarize[s] projects again" is expected to be
        # able to say so on this dialog).
        assert (
            _put(
                runtime.app,
                admin.session_id,
                dict(
                    envelope,
                    expected_revision=2,
                    summarize_periods={"by_calendar": False, "by_financial_period": False},
                ),
            )[0]
            == 200
        )
        assert _tab(runtime.app, admin.session_id)["summarize_periods"] == {
            "by_calendar": False,
            "by_financial_period": False,
            "wbs_interval": "month",  # the widths stand while no box asks for them
            "resource_interval": "week",
        }
        assert _tab(runtime.app, admin.session_id)["summarize_periods_modes"] == []
    finally:
        runtime.close()


@pytest.mark.parametrize(
    ("section", "code", "label"),
    [
        ({"wbs_interval": "fortnight"}, "UNSUPPORTED_ADMIN_SUMMARIZE_INTERVAL", "WBS Level"),
        (
            {"resource_interval": "hour"},
            "UNSUPPORTED_ADMIN_SUMMARIZE_INTERVAL",
            "Resource/Role Assignment Level",
        ),
        ({"by_calendar": "true"}, "INVALID_ADMIN_SUMMARIZE_PERIOD_FLAG", "By calendar"),
        ({"access_mode": "Shared"}, "UNKNOWN_ADMIN_SUMMARIZE_PERIOD_FIELD", ""),
    ],
)
def test_the_preferences_write_refuses_a_control_it_cannot_show(
    tmp_path: Path, section: dict, code: str, label: str
) -> None:
    """The refusal names the field, and the label is the one ch. 14 printed p. 108 prints for
    it, so the dialog can mark the control that has to change."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        base = _tab(runtime.app, admin.session_id)
        before = base["summarize_periods"]
        status, body = _put(
            runtime.app,
            admin.session_id,
            {
                "currency": base["currency"],
                "unit_of_measure": base["unit_of_measure"],
                "date_display": base["date_display"],
                "decimal_places": base["decimal_places"],
                "fiscal_year_start_month": base["fiscal_year_start_month"],
                "wbs_category_name": base["wbs_category_name"],
                "expected_revision": base["revision"],
                "summarize_periods": section,
            },
        )
        assert status == 400, body[:400]
        assert _code(body) == code, body[:400]
        details = json.loads(body).get("details") or {}
        assert details.get("label", "") == label
        # A refused write changes nothing, including the revision the dialog holds.
        after = _tab(runtime.app, admin.session_id)
        assert after["summarize_periods"] == before
        assert after["revision"] == base["revision"]
    finally:
        runtime.close()


def test_every_stored_field_has_the_label_the_page_prints() -> None:
    """The dialog labels its controls from the same table the refusal answers use, so a
    section cannot drift from the page that names it."""

    assert SUMMARIZE_PERIOD_LABELS == {
        "by_calendar": "By calendar",
        "wbs_interval": "WBS Level",
        "resource_interval": "Resource/Role Assignment Level",
        "by_financial_period": "By financial period",
    }
    assert set(SUMMARIZE_PERIOD_LABELS) == set(SummarizePeriods.defaults().as_dict())
