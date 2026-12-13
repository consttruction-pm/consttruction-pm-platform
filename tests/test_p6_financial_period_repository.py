import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodApplicationService,
    P6FinancialPeriodBatch,
    P6FinancialPeriodPersistenceError,
    SQLiteP6FinancialPeriodRepository,
)


def scope(revision: int = 1) -> BackendScope:
    return BackendScope("tenant-a", "project-a", revision)


def period(s, period_id="2026-09", status="OPEN", start="2026-09-01", end="2026-09-30"):
    return P6FinancialPeriod(s, period_id, "September 2026", start, end, status)


def test_financial_period_round_trip_and_deterministic_list():
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    # G57530-01 p. 56 forbids overlapping ranges, so the two rows are disjoint.
    repo.upsert(period(scope(), "b", start="2026-10-01", end="2026-10-31"))
    repo.upsert(period(scope(), "a"))

    assert repo.get(scope(), "a") == period(scope(), "a")
    assert [p.period_id for p in repo.list(scope())] == ["a", "b"]


def test_scope_isolation_and_revision_conflict():
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(period(scope()))

    other_tenant = BackendScope("tenant-b", "project-a", 1)
    other_project = BackendScope("tenant-a", "project-b", 1)
    assert repo.get(other_tenant, "2026-09") is None
    assert repo.get(other_project, "2026-09") is None

    with pytest.raises(P6FinancialPeriodPersistenceError, match="REVISION_CONFLICT"):
        repo.get(scope(2), "2026-09")

    with pytest.raises(P6FinancialPeriodPersistenceError, match="REVISION_CONFLICT"):
        repo.upsert(period(scope(2)))


def test_definition_is_immutable_but_identical_replay_is_idempotent():
    """p. 56: "You cannot modify the start and end dates of a financial period after
    you create it."  Only an identical replay of those dates is accepted back."""
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(period(scope()))
    assert repo.upsert(period(scope())) == period(scope())

    with pytest.raises(P6FinancialPeriodPersistenceError, match="IMMUTABLE_FINANCIAL_PERIOD"):
        repo.upsert(
            P6FinancialPeriod(
                scope(), "2026-09", "September 2026", "2026-09-02", "2026-09-30", "OPEN"
            )
        )
    with pytest.raises(P6FinancialPeriodPersistenceError, match="IMMUTABLE_FINANCIAL_PERIOD"):
        repo.upsert(
            P6FinancialPeriod(
                scope(), "2026-09", "September 2026", "2026-09-01", "2026-09-29", "OPEN"
            )
        )
    # Chapter 7 never describes changing the status of a stored period, so that edit
    # stays a refusal as well; the guide leaves exactly one way to move a period:
    # delete it, then create a new one with the new dates (p. 56).
    with pytest.raises(P6FinancialPeriodPersistenceError, match="IMMUTABLE_FINANCIAL_PERIOD"):
        repo.upsert(
            P6FinancialPeriod(
                scope(), "2026-09", "September 2026", "2026-09-01", "2026-09-30", "CLOSED"
            )
        )
    assert repo.get(scope(), "2026-09") == period(scope())


def test_the_period_name_is_the_editable_column_of_a_stored_row():
    """p. 57 Tip: "Click on a period in the Period Name column to edit the name."
    The rename updates the row it names; it never keys a second period beside it."""
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(period(scope()))

    renamed = P6FinancialPeriod(
        scope(), "2026-09", "Fiscal Month 9", "2026-09-01", "2026-09-30", "OPEN"
    )
    assert repo.upsert(renamed) == renamed
    assert repo.get(scope(), "2026-09").name == "Fiscal Month 9"
    assert [p.period_id for p in repo.list(scope())] == ["2026-09"]
    assert (repo.get(scope(), "2026-09").start_date, repo.get(scope(), "2026-09").end_date) == (
        "2026-09-01",
        "2026-09-30",
    )


def test_invalid_status_fails_closed():
    with pytest.raises(P6FinancialPeriodPersistenceError, match="INVALID_STATUS"):
        period(scope(), status="UNKNOWN").validate()


@pytest.mark.parametrize(
    ("start_date", "end_date", "error"),
    [
        ("2026-02-30", "2026-03-31", "INVALID_START_DATE"),
        ("2026-02-01", "2026-02-30", "INVALID_END_DATE"),
        ("2026-10-01", "2026-09-30", "END_DATE_BEFORE_START_DATE"),
        ("20260201", "2026-02-28", "INVALID_START_DATE"),
    ],
)
def test_invalid_period_dates_fail_before_persistence(start_date, end_date, error):
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    invalid = P6FinancialPeriod(
        scope(), "invalid-period", "Invalid period", start_date, end_date
    )

    with pytest.raises(P6FinancialPeriodPersistenceError, match=error):
        repo.upsert(invalid)

    assert repo.list(scope()) == ()


def test_valid_leap_day_financial_period_is_accepted():
    leap_period = P6FinancialPeriod(
        scope(), "2024-02", "February 2024", "2024-02-01", "2024-02-29"
    )
    leap_period.validate()


class _Transactions:
    """Smallest transaction manager the application service asks for."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def transaction(self):
        try:
            yield
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise


def test_monthly_batch_tiles_the_range_on_calendar_month_ends():
    """p. 56: "each financial period will end on the last day of the month"."""

    batch = P6FinancialPeriodBatch(scope(), "2026-01-01", "2026-06-30", "MONTHS", 1)
    assert batch.expand() == (
        ("2026-01-01", "2026-01-31"),
        ("2026-02-01", "2026-02-28"),
        ("2026-03-01", "2026-03-31"),
        ("2026-04-01", "2026-04-30"),
        ("2026-05-01", "2026-05-31"),
        ("2026-06-01", "2026-06-30"),
    )
    # Every n Months keeps the month-end rule and stretches the duration.
    assert P6FinancialPeriodBatch(scope(), "2026-01-01", "2026-12-31", "MONTHS", 3).expand() == (
        ("2026-01-01", "2026-03-31"),
        ("2026-04-01", "2026-06-30"),
        ("2026-07-01", "2026-09-30"),
        ("2026-10-01", "2026-12-31"),
    )


def test_weekly_batch_ends_on_the_selected_weekday_and_never_under_a_week():
    """p. 56: "the financial periods must be at least one week in duration" and
    "If you selected weeks as the duration for the batch, you must select a day of
    the week."  The batch starts on a Monday and is asked to end on Fridays."""

    periods = P6FinancialPeriodBatch(
        scope(), "2026-01-05", "2026-03-06", "WEEKS", 2, "friday"
    ).expand()
    assert periods
    for start, end in periods:
        assert date.fromisoformat(end).weekday() == 4
        assert (date.fromisoformat(end) - date.fromisoformat(start)).days + 1 >= 7
    for start, end in periods[1:]:
        assert (date.fromisoformat(end) - date.fromisoformat(start)).days + 1 == 14
    for (_, previous_end), (start, _) in zip(periods, periods[1:]):
        assert (date.fromisoformat(start) - date.fromisoformat(previous_end)).days == 1


def test_yearly_batch_ends_on_the_selected_month():
    """p. 56: "Select Every Year to make each financial period in the batch one
    year long ... you must select a month"."""

    assert P6FinancialPeriodBatch(
        scope(), "2026-01-01", "2028-12-31", "YEARS", 1, "march"
    ).expand() == (
        ("2026-01-01", "2026-03-31"),
        ("2026-04-01", "2027-03-31"),
        ("2027-04-01", "2028-03-31"),
    )


@pytest.mark.parametrize(
    ("args", "error"),
    [
        (("2026-01-01", "2026-01-04", "MONTHS", 1, ""), "BATCH_RANGE_SHORTER_THAN_ONE_WEEK"),
        (("2026-06-30", "2026-01-01", "MONTHS", 1, ""), "BATCH_END_BEFORE_BATCH_START"),
        (("2026-01-01", "2026-06-30", "DAYS", 3, ""), "INVALID_BATCH_INTERVAL"),
        (("2026-01-01", "2026-06-30", "WEEKS", 0, "friday"), "INVALID_BATCH_INTERVAL_COUNT"),
        (("2026-01-01", "2029-12-31", "YEARS", 2, "june"), "INVALID_BATCH_INTERVAL_COUNT"),
        (("2026-01-01", "2026-06-30", "WEEKS", 1, ""), "MISSING_PERIOD_ENDS_ON"),
        (("2026-01-01", "2026-06-30", "WEEKS", 1, "march"), "INVALID_PERIOD_ENDS_ON"),
        (("2026-01-01", "2026-01-20", "MONTHS", 3, ""), "BATCH_RANGE_TOO_SMALL_FOR_INTERVAL"),
    ],
)
def test_batch_options_outside_the_dialog_fail_before_anything_is_written(
    args, error
):
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    service = P6FinancialPeriodApplicationService(repo, _Transactions(repo.connection))
    batch = P6FinancialPeriodBatch(scope(), *args)

    with pytest.raises(P6FinancialPeriodPersistenceError, match=error):
        service.save_many(batch.periods())

    assert repo.list(scope()) == ()


def test_a_batch_with_one_overlapping_period_stores_none():
    """p. 56 forbids overlapping periods, and Batch Create is one action, so the
    period that collides rolls the periods accepted before it back out."""

    connection = sqlite3.connect(":memory:")
    repo = SQLiteP6FinancialPeriodRepository(connection)
    service = P6FinancialPeriodApplicationService(repo, _Transactions(connection))
    service.save(period(scope(), "blocker", start="2026-04-15", end="2026-06-30"))

    batch = P6FinancialPeriodBatch(scope(), "2026-01-01", "2026-12-31", "MONTHS", 1)
    with pytest.raises(P6FinancialPeriodPersistenceError, match="OVERLAPPING_FINANCIAL_PERIOD"):
        service.save_many(batch.periods())

    assert [p.period_id for p in repo.list(scope())] == ["blocker"]

    service.delete(scope(), "blocker")
    created = service.save_many(batch.periods())
    assert [p.period_id for p in created] == [f"2026-{month:02d}-01" for month in range(1, 13)]
    assert [p.end_date for p in created][:3] == ["2026-01-31", "2026-02-28", "2026-03-31"]
