"""One Tools > Summarize click writes the spreads the stored Admin section describes.

Ch. 11 "Summary Service", printed page 9 of 31, states what the command stores besides the
rollup: "if you have administrator rights, you can specify global summarization options for
storing resource spreads at the activity and resource levels", where "in the WBS Level field,
choose the time interval, such as week or month, for storing summarized activity data. Then,
in the Resource/Role Assignment Level field, choose the time interval, such as week or month,
for storing summarized resource data." Two fields, two subject kinds, two widths — so the same
day's units are credited to a week-wide activity bucket and a month-wide resource bucket in one
run, which is what ``rollup_periods`` implements.

Ch. 11 printed page 10 of 31 supplies the three rules these tests are mostly about, all stated
as consequences rather than advice:

* "If you summarize projects with the 'By calendar' option selected, then clear the checkbox and
  summarize projects again, the previously existing summary activity and resource spreads are not
  removed; you must remove them manually." So a run deletes only inside the modes it marked, and
  a cleared box narrows what the next click overwrites.
* "If no financial period calendars are defined, you can select the 'By financial period' option
  but data will not be summarized by financial period." Marking the box is legal and empty: the
  mode leaves the overwrite set, so the spreads an earlier dictionary left standing survive.
* "If you choose to summarize by both calendar and financial period intervals, the runtime of
  summarizer jobs will increase." Both modes on one run is a supported shape, and the run that
  takes them is still one click — one ``record_revision``, because page 9's own sentence is that
  the command "saves the new summary values to the project database, overwriting any previously
  calculated summary values" once.

Page 9's tip also bounds a financial bucket to its dictionary: "financial periods defined for
that calendar should begin on or before that date", so a day outside every defined period is
counted as uncovered rather than widened into a neighbour. Where a row cannot be attributed to
either subject the engine counts it instead of guessing one, and where two currencies feed one
bucket the bucket reports no currency rather than a chosen one. Both are CUBI's own rule, stated
here because the printed page has nothing to say about a spread that belongs to no assignment.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from construction_pm.p6_summarize_periods import (
    SUMMARIZE_PERIOD_MODE_CALENDAR,
    SUMMARIZE_PERIOD_MODE_FINANCIAL,
    SummarizePeriods,
)
from construction_pm.summarize import (
    SUMMARIZE_NOTE_BOTH_MODES_CLEARED,
    SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY,
    SUMMARIZE_NOTE_FINANCIAL_PERIODS_UNCOVERED,
    SUMMARIZE_NOTE_NO_TIMEPHASED_ROWS,
    rollup_periods,
    summarize_project,
)
from construction_pm.summarize_persistence import (
    SQLiteProjectSummaryStore,
    bind_period_rows,
)

TENANT = "T-1"
PROJECT = "P-1"
MOMENT = datetime(2026, 12, 15, 9, 30, tzinfo=timezone.utc)

# The tree the rollup writes, and the only node a ceiling of 2 keeps.
WBS_ROWS = (
    {"wbs_id": "1", "parent_wbs_id": None, "level": 1},
    {"wbs_id": "1.1", "parent_wbs_id": "1", "level": 2},
    {"wbs_id": "1.1.1", "parent_wbs_id": "1.1", "level": 3},
)
ACTIVITY_ROWS = (
    {"activity_id": "A-1", "wbs_id": "1.1.1"},
    {"activity_id": "A-2", "wbs_id": "1.1.1"},
)
ROLLED_ROWS = ({"wbs_id": "1", "level": 1}, {"wbs_id": "1.1", "level": 2})


def _period(
    assignment_id: str,
    activity_id: str,
    resource_id: str,
    period_start: str,
    *,
    units: str | None = "8",
    cost: str | None = "100",
) -> dict:
    """The envelope ``P6ResourceReadAPI.list_assignment_periods`` answers (p6_resource_read_api.py)."""

    return {
        "period": {
            "assignment_id": assignment_id,
            "activity_id": activity_id,
            "resource_id": resource_id,
            "period_start": period_start,
            "units": units,
            "cost": cost,
            "remaining_units": units,
            "remaining_cost": cost,
            "origin": "timesheet",
        }
    }


PERIOD_ROWS = (
    _period("AS-1", "A-1", "R-1", "2026-01-05"),
    _period("AS-1", "A-1", "R-1", "2026-01-12", units="4", cost="50"),
    _period("AS-2", "A-2", "R-2", "2026-02-10", units="2", cost="25"),
)
ASSIGNMENT_ROWS = (
    {"assignment": {"assignment_id": "AS-1", "currency": "USD"}},
    {"assignment": {"assignment_id": "AS-2", "currency": "USD"}},
)


def _rows_by_key(rows, **wanted):
    out = []
    for row in rows:
        if all(row[key] == value for key, value in wanted.items()):
            out.append(row)
    return out


# ------------------------------------------------------------------- the section's own math
def test_the_two_fields_bucket_the_same_day_at_their_own_widths() -> None:
    """Page 9: WBS Level is "for storing summarized activity data", the other field resource data."""

    periods = SummarizePeriods(
        by_calendar=True, wbs_interval="week", resource_interval="month"
    )

    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )

    # 2026-01-05 is a Monday; the shipped week starts Monday, so its week bucket is itself.
    activity = _rows_by_key(
        rows, subject_kind="wbs", subject_id="1.1", metric="units"
    )
    assert [(row["interval"], row["period_start"], row["period_end"]) for row in activity] == [
        ("week", "2026-01-05", "2026-01-11"),
        ("week", "2026-01-12", "2026-01-18"),
        ("week", "2026-02-09", "2026-02-15"),
    ], activity
    resource = _rows_by_key(
        rows, subject_kind="resource", subject_id="R-1", metric="units"
    )
    assert [
        (row["interval"], row["period_start"], row["period_end"]) for row in resource
    ] == [("month", "2026-01-01", "2026-01-31")], resource
    # The month bucket holds both January days: one row per (mode, subject, period, metric).
    assert [row["value"] for row in resource] == ["12"], resource
    assert report["modes_selected"] == [SUMMARIZE_PERIOD_MODE_CALENDAR]
    assert report["modes_applied"] == [SUMMARIZE_PERIOD_MODE_CALENDAR]
    assert report["rows"] == len(rows)
    assert report["skipped_rows"] == 0 and report["unattributed_rows"] == 0
    assert report["notes"] == []


def test_the_week_buckets_defer_to_the_general_tab_starting_day_of_week() -> None:
    """Ch. 12 printed p. 5 makes the starting day global, so a run must not own a second table."""

    def saturday_bucket_start(day: date) -> date:
        return date.fromordinal(day.toordinal() - ((day.weekday() + 2) % 7))

    periods = SummarizePeriods(
        by_calendar=True, wbs_interval="week", resource_interval="week"
    )

    plain, _ = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=(_period("AS-1", "A-1", "R-1", "2026-01-07"),),
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )
    shifted, _ = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=(_period("AS-1", "A-1", "R-1", "2026-01-07"),),
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
        week_bucket_start=saturday_bucket_start,
    )

    assert [(r["period_start"], r["period_end"]) for r in plain][0] == (
        "2026-01-05",
        "2026-01-11",
    )
    assert [(r["period_start"], r["period_end"]) for r in shifted][0] == (
        "2026-01-03",
        "2026-01-09",
    )


def test_only_the_nodes_this_run_wrote_get_a_spread() -> None:
    """A branch the ceiling or the starting WBS dropped keeps whatever it stored before."""

    periods = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")

    rows, _ = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=({"wbs_id": "1.1", "level": 2},),
        period_rows=PERIOD_ROWS,
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert {row["subject_id"] for row in rows if row["subject_kind"] == "wbs"} == {"1.1"}


def test_a_row_the_run_cannot_attribute_is_counted_and_never_guessed() -> None:
    periods = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")

    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        # A-9 belongs to no WBS row, so its period names neither a rolled node nor a resource.
        activity_rows=ACTIVITY_ROWS + ({"activity_id": "A-9", "wbs_id": "9.9"},),
        rolled_rows=ROLLED_ROWS,
        period_rows=(
            _period("AS-9", "A-9", "", "2026-01-05"),
            _period("AS-1", "A-1", "R-1", "2026-01-05"),
        ),
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert report["unattributed_rows"] == 1
    assert {row["subject_id"] for row in rows} == {"1", "1.1", "R-1"}


def test_a_bucket_fed_by_two_currencies_reports_no_currency() -> None:
    """CUBI's rule, not Help's: a spread that mixes currencies states none rather than a choice."""

    periods = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")
    mixed = ASSIGNMENT_ROWS + ({"assignment": {"assignment_id": "AS-3", "currency": "EUR"}},)

    rows, _ = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=(
            _period("AS-1", "A-1", "R-1", "2026-01-05"),
            _period("AS-3", "A-2", "R-1", "2026-01-06"),
        ),
        summarize_periods=periods,
        assignment_rows=mixed,
    )

    resource_units = _rows_by_key(
        rows, subject_kind="resource", subject_id="R-1", metric="units"
    )[0]
    assert resource_units["currency"] is None
    single, _ = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=(_period("AS-1", "A-1", "R-1", "2026-01-05"),),
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )
    assert _rows_by_key(single, subject_kind="resource", subject_id="R-1", metric="units")[0][
        "currency"
    ] == "USD"


# ------------------------------------------------------------------- page 10's three rules
def test_a_cleared_checkbox_narrows_the_overwrite_and_never_deletes() -> None:
    """"the previously existing summary activity and resource spreads are not removed"."""

    calendar = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")
    financial = SummarizePeriods(
        by_calendar=False, by_financial_period=True, wbs_interval="month", resource_interval="month"
    )
    dictionary = (
        _dictionary_row("FP-1", "2026-01-01", "2026-01-31"),
        _dictionary_row("FP-2", "2026-02-01", "2026-02-28"),
    )

    first, _ = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,
        summarize_periods=calendar,
        assignment_rows=ASSIGNMENT_ROWS,
    )
    # The administrator clears By calendar and marks By financial period, then summarizes again.
    second, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,
        summarize_periods=financial,
        financial_periods=dictionary,
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert {row["mode"] for row in first} == {SUMMARIZE_PERIOD_MODE_CALENDAR}
    assert {row["mode"] for row in second} == {SUMMARIZE_PERIOD_MODE_FINANCIAL}
    assert report["modes_selected"] == [SUMMARIZE_PERIOD_MODE_FINANCIAL]
    # The overwrite set the second run passes the register is its own mode only, so the calendar
    # rows the store already holds stay standing (that half is pinned on the register below).
    assert report["modes_applied"] == [SUMMARIZE_PERIOD_MODE_FINANCIAL]


def test_a_marked_financial_box_with_an_empty_dictionary_writes_and_deletes_nothing() -> None:
    """"you can select the 'By financial period' option but data will not be summarized"."""

    periods = SummarizePeriods(
        by_calendar=False, by_financial_period=True, wbs_interval="month", resource_interval="month"
    )

    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,
        summarize_periods=periods,
        financial_periods=(),
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert rows == []
    assert report["modes_selected"] == [SUMMARIZE_PERIOD_MODE_FINANCIAL]
    assert report["modes_applied"] == []
    assert SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY in report["notes"]
    # The register is told nothing was overwritten, which is what keeps an earlier dictionary's
    # spreads standing: the mode leaves the list rather than arriving as an empty bucket set.
    selected, bindings = bind_period_rows(
        modes=report["modes_selected"], rows=rows
    )
    assert selected == [SUMMARIZE_PERIOD_MODE_FINANCIAL] and bindings == []


def test_both_boxes_cleared_is_a_storable_state_that_writes_no_spreads() -> None:
    """Page 9 names three choices — calendar, financial, or both — and page 10 a fourth arrival."""

    periods = SummarizePeriods(by_calendar=False, by_financial_period=False)

    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert rows == []
    assert report["modes_selected"] == []
    assert report["notes"] == [SUMMARIZE_NOTE_BOTH_MODES_CLEARED]


def _dictionary_row(period_id: str, start: str, end: str, status: str = "open") -> dict:
    """The envelope ``P6FinancialPeriodAPI.list`` answers (p6_financial_period_api.py::_dto)."""

    return {
        "financial_period": {
            "period_id": period_id,
            "name": period_id,
            "start_date": start,
            "end_date": end,
            "status": status,
        }
    }


def test_a_day_outside_the_dictionary_is_counted_as_uncovered_not_widened() -> None:
    """Page 9's tip: a period "should begin on or before that date", so a gap stays a gap."""

    periods = SummarizePeriods(
        by_calendar=False, by_financial_period=True, wbs_interval="month", resource_interval="month"
    )

    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,  # one row lands in March, outside this dictionary
        summarize_periods=periods,
        financial_periods=(_dictionary_row("FP-1", "2026-01-01", "2026-01-31"),),
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert report["financial_periods"] == 1
    assert report["uncovered_days"] >= 1
    assert SUMMARIZE_NOTE_FINANCIAL_PERIODS_UNCOVERED in report["notes"]
    assert {row["period_key"] for row in rows} == {"FP-1"}


def test_a_run_with_no_timephased_rows_says_so_instead_of_storing_zeros() -> None:
    periods = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")

    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=(),
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert rows == []
    assert SUMMARIZE_NOTE_NO_TIMEPHASED_ROWS in report["notes"]


def test_both_modes_on_one_run_is_a_supported_shape() -> None:
    """"If you choose to summarize by both ... the runtime of summarizer jobs will increase"."""

    periods = SummarizePeriods(
        by_calendar=True, by_financial_period=True, wbs_interval="month", resource_interval="month"
    )

    rows, report = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=PERIOD_ROWS,
        summarize_periods=periods,
        financial_periods=(_dictionary_row("FP-1", "2026-01-01", "2026-01-31"),),
        assignment_rows=ASSIGNMENT_ROWS,
    )

    assert report["modes_selected"] == [
        SUMMARIZE_PERIOD_MODE_CALENDAR,
        SUMMARIZE_PERIOD_MODE_FINANCIAL,
    ]
    assert report["modes_applied"] == [
        SUMMARIZE_PERIOD_MODE_CALENDAR,
        SUMMARIZE_PERIOD_MODE_FINANCIAL,
    ]
    assert {row["mode"] for row in rows} == {
        SUMMARIZE_PERIOD_MODE_CALENDAR,
        SUMMARIZE_PERIOD_MODE_FINANCIAL,
    }


# ---------------------------------------------------------------------------- the register
def test_one_click_bumps_the_record_revision_once_and_lands_both_registers() -> None:
    """The rollup and its spreads are one store call, so "overwriting" is one revision."""

    store = SQLiteProjectSummaryStore(_sqlite())
    store.initialize()
    periods = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")

    result = summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name="CB-17 Summarize One",
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=2,
        starting_wbs_id=None,
        expected_revision=None,
        summarized_at=MOMENT,
        period_rows=PERIOD_ROWS,
        summarize_periods=periods,
    )

    assert result["error"] is None, result
    assert result["record_revision"] == 1, "one click must bump the register once, not twice"
    # 2 WBS nodes and 2 resources, 4 metrics, the January and February month buckets.
    assert result["spreads_written"] == 24
    assert result["summarize_periods_read"] is True
    assert result["period_modes_selected"] == [SUMMARIZE_PERIOD_MODE_CALENDAR]
    assert result["period_modes_replaced"] == [SUMMARIZE_PERIOD_MODE_CALENDAR]
    stored = store.list_periods(tenant_id=TENANT, project_id=PROJECT)
    assert len(stored) == result["spreads_written"]
    assert {row["mode"] for row in stored} == {SUMMARIZE_PERIOD_MODE_CALENDAR}
    assert all(row["summarized_at"] == result["summarized_at"] for row in stored)


def test_a_run_that_never_read_the_section_leaves_the_spreads_it_found_alone() -> None:
    """An unreadable preferences row must not wipe a register nobody asked to change."""

    store = SQLiteProjectSummaryStore(_sqlite())
    store.initialize()
    periods = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")
    first = summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name=None,
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=None,
        starting_wbs_id=None,
        expected_revision=None,
        summarized_at=MOMENT,
        period_rows=PERIOD_ROWS,
        summarize_periods=periods,
    )
    stored = store.list_periods(tenant_id=TENANT, project_id=PROJECT)
    assert len(stored) == first["spreads_written"] > 0

    again = summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name=None,
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=None,
        starting_wbs_id=None,
        expected_revision=first["record_revision"],
        summarized_at=MOMENT,
        # No section, no rows: the second click is a rollup only.
        period_rows=PERIOD_ROWS,
        summarize_periods=None,
    )

    assert again["summarize_periods_read"] is False
    assert again["record_revision"] == first["record_revision"] + 1
    assert store.list_periods(tenant_id=TENANT, project_id=PROJECT) == stored


def test_clearing_the_box_and_summarizing_again_keeps_the_stored_spreads() -> None:
    """The register-side half of page 10: the delete is scoped to the modes the run marked."""

    store = SQLiteProjectSummaryStore(_sqlite())
    store.initialize()
    calendar = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")
    summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name=None,
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=None,
        starting_wbs_id=None,
        expected_revision=None,
        summarized_at=MOMENT,
        period_rows=PERIOD_ROWS,
        summarize_periods=calendar,
    )
    before = store.list_periods(tenant_id=TENANT, project_id=PROJECT)
    assert before

    # By calendar cleared: the section now marks nothing, so the overwrite set is empty.
    cleared = SummarizePeriods(by_calendar=False, by_financial_period=False)
    result = summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name=None,
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=None,
        starting_wbs_id=None,
        expected_revision=1,
        summarized_at=MOMENT,
        period_rows=PERIOD_ROWS,
        summarize_periods=cleared,
    )

    assert result["spreads_written"] == 0
    assert result["period_modes_replaced"] == []
    assert result["period_notes"] == [SUMMARIZE_NOTE_BOTH_MODES_CLEARED]
    assert store.list_periods(tenant_id=TENANT, project_id=PROJECT) == before


def test_the_financial_mode_replaces_only_its_own_rows() -> None:
    store = SQLiteProjectSummaryStore(_sqlite())
    store.initialize()
    calendar = SummarizePeriods(by_calendar=True, wbs_interval="month", resource_interval="month")
    summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name=None,
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=None,
        starting_wbs_id=None,
        expected_revision=None,
        summarized_at=MOMENT,
        period_rows=PERIOD_ROWS,
        summarize_periods=calendar,
    )
    calendar_rows = store.list_periods(tenant_id=TENANT, project_id=PROJECT)

    financial = SummarizePeriods(
        by_calendar=False,
        by_financial_period=True,
        wbs_interval="month",
        resource_interval="month",
    )
    result = summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name=None,
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=None,
        starting_wbs_id=None,
        expected_revision=1,
        summarized_at=MOMENT,
        period_rows=PERIOD_ROWS,
        summarize_periods=financial,
        financial_periods=(_dictionary_row("FP-1", "2026-01-01", "2026-01-31"),),
    )

    assert result["period_modes_replaced"] == [SUMMARIZE_PERIOD_MODE_FINANCIAL]
    after = store.list_periods(tenant_id=TENANT, project_id=PROJECT)
    # Every earlier calendar row survives, and the financial rows stand beside them.
    assert all(row in after for row in calendar_rows), after
    assert {row["mode"] for row in after} == {
        SUMMARIZE_PERIOD_MODE_CALENDAR,
        SUMMARIZE_PERIOD_MODE_FINANCIAL,
    }
    # A second financial run overwrites its own mode only, which is the "overwriting any
    # previously calculated summary values" half applied to the mode it marked.
    summarize_project(
        tenant_id=TENANT,
        project_id=PROJECT,
        project_name=None,
        store=store,
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        assignment_rows=ASSIGNMENT_ROWS,
        summarize_to_wbs_level=None,
        starting_wbs_id=None,
        expected_revision=2,
        summarized_at=MOMENT,
        period_rows=PERIOD_ROWS,
        summarize_periods=financial,
        financial_periods=(_dictionary_row("FP-9", "2026-02-01", "2026-02-28"),),
    )
    final = store.list_periods(tenant_id=TENANT, project_id=PROJECT)
    assert {row["period_key"] for row in final if row["mode"] == "financial"} == {"FP-9"}
    assert all(row in final for row in calendar_rows)


def test_the_register_refuses_a_row_for_a_mode_the_section_did_not_mark() -> None:
    """``bind_period_rows`` is what makes page 10's rule hold against a careless caller."""

    row = {
        "mode": SUMMARIZE_PERIOD_MODE_FINANCIAL,
        "subject_kind": "wbs",
        "subject_id": "1",
        "period_key": "FP-1",
        "interval": None,
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "metric": "units",
        "value": "8",
        "currency": "USD",
    }

    try:
        bind_period_rows(modes=[SUMMARIZE_PERIOD_MODE_CALENDAR], rows=[row])
    except Exception as exc:  # ProjectSummaryError
        assert exc.__class__.__name__ == "ProjectSummaryError"
        assert exc.code == "PERIOD_MODE_NOT_SELECTED"
    else:  # pragma: no cover - the refusal is the whole point
        raise AssertionError("an unmarked mode was accepted")


def test_a_money_bucket_keeps_the_printed_precision_and_the_zero_is_a_value() -> None:
    store = SQLiteProjectSummaryStore(_sqlite())
    store.initialize()
    periods = SummarizePeriods(by_calendar=True, wbs_interval="day", resource_interval="day")

    rows, _ = rollup_periods(
        wbs_rows=WBS_ROWS,
        activity_rows=ACTIVITY_ROWS,
        rolled_rows=ROLLED_ROWS,
        period_rows=(_period("AS-1", "A-1", "R-1", "2026-01-05", units="0", cost="0.5"),),
        summarize_periods=periods,
        assignment_rows=ASSIGNMENT_ROWS,
    )

    units = _rows_by_key(rows, subject_kind="resource", subject_id="R-1", metric="units")[0]
    cost = _rows_by_key(rows, subject_kind="resource", subject_id="R-1", metric="cost")[0]
    assert units["value"] == "0" and cost["value"] == "0.5"
    assert Decimal(cost["value"]) == Decimal("0.5")


def _sqlite():
    import sqlite3

    return sqlite3.connect(":memory:")
