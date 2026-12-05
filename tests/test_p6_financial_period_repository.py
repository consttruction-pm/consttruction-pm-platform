import sqlite3

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodPersistenceError,
    PostgresP6FinancialPeriodRepository,
    SQLiteP6FinancialPeriodRepository,
)


def scope(revision: int = 1) -> BackendScope:
    return BackendScope("tenant-a", "project-a", revision)


def period(s, period_id="2026-09", status="OPEN"):
    return P6FinancialPeriod(s, period_id, "September 2026", "2026-09-01", "2026-09-30", status)


def test_financial_period_round_trip_and_deterministic_list():
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(period(scope(), "b"))
    # A second period has to cover other days: p.22 forbids overlapping ranges.
    repo.upsert(
        P6FinancialPeriod(scope(), "a", "October 2026", "2026-10-01", "2026-10-31")
    )

    assert repo.get(scope(), "b") == period(scope(), "b")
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
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(period(scope()))
    assert repo.upsert(period(scope())) == period(scope())

    with pytest.raises(P6FinancialPeriodPersistenceError, match="IMMUTABLE_FINANCIAL_PERIOD"):
        repo.upsert(
            P6FinancialPeriod(
                scope(), "2026-09", "Changed", "2026-09-01", "2026-09-30", "OPEN"
            )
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


# Help G57535-02 printed p.22: "The start and end dates of a financial period
# cannot overlap existing financial period dates." The rule is repeated with the
# batch dialog on p.23, so it is a storage contract, not a dialog convenience.
@pytest.mark.parametrize(
    ("period_id", "start_date", "end_date"),
    [
        ("january-b", "2026-01-01", "2026-01-31"),  # same days, another ID
        ("mid", "2026-01-10", "2026-01-20"),  # fully inside
        ("span", "2025-12-20", "2026-02-10"),  # fully around
        ("tail", "2026-01-20", "2026-02-10"),  # shares the end of January
        ("head", "2025-12-20", "2026-01-10"),  # shares the start of January
        ("one-day", "2026-01-15", "2026-01-15"),  # one day inside a month
    ],
)
def test_overlapping_period_dates_are_rejected(period_id, start_date, end_date):
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(
        P6FinancialPeriod(scope(), "january", "January 2026", "2026-01-01", "2026-01-31")
    )

    with pytest.raises(P6FinancialPeriodPersistenceError, match="OVERLAPPING_FINANCIAL_PERIOD"):
        repo.upsert(P6FinancialPeriod(scope(), period_id, "Clash", start_date, end_date))

    assert [p.period_id for p in repo.list(scope())] == ["january"]


def test_contiguous_periods_touch_but_do_not_overlap():
    """January ends 2026-01-31 and February starts 2026-02-01: a shared boundary
    day is an overlap, an empty gap between them is not."""

    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(
        P6FinancialPeriod(scope(), "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )
    repo.upsert(
        P6FinancialPeriod(scope(), "2026-02", "February 2026", "2026-02-01", "2026-02-28")
    )

    assert [p.period_id for p in repo.list(scope())] == ["2026-01", "2026-02"]

    with pytest.raises(P6FinancialPeriodPersistenceError, match="OVERLAPPING_FINANCIAL_PERIOD"):
        repo.upsert(
            P6FinancialPeriod(scope(), "2026-03", "March 2026", "2026-01-31", "2026-03-31")
        )


def test_overlap_is_checked_only_within_the_periods_own_scope():
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(
        P6FinancialPeriod(scope(), "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )

    other_project = BackendScope("tenant-a", "project-b", 1)
    other_tenant = BackendScope("tenant-b", "project-a", 1)
    repo.upsert(
        P6FinancialPeriod(other_project, "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )
    repo.upsert(
        P6FinancialPeriod(other_tenant, "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )

    assert len(repo.list(scope())) == 1
    assert len(repo.list(other_project)) == 1
    assert len(repo.list(other_tenant)) == 1


def test_postgres_twin_checks_the_overlap_before_inserting():
    class Result:
        def __init__(self, rows=()):
            self.rows = list(rows)

        def fetchone(self):
            return self.rows[0] if self.rows else None

    class Connection:
        def __init__(self, *results):
            self.calls = []
            self.results = list(results)

        def execute(self, sql, params=()):
            self.calls.append((sql, tuple(params)))
            return self.results.pop(0) if self.results else Result()

    overlapping = Connection(Result([("january",)]))
    repo = PostgresP6FinancialPeriodRepository(overlapping)
    with pytest.raises(P6FinancialPeriodPersistenceError, match="OVERLAPPING_FINANCIAL_PERIOD"):
        repo.upsert(
            P6FinancialPeriod(
                scope(), "mid", "Clash", "2026-01-10", "2026-01-20"
            )
        )
    check_sql, check_params = overlapping.calls[0]
    assert "%s" in check_sql and "?" not in check_sql
    assert "start_date<=%s AND end_date>=%s" in check_sql
    assert check_params == ("tenant-a", "project-a", 1, "mid", "2026-01-20", "2026-01-10")
    assert not any("INSERT" in sql for sql, _ in overlapping.calls)

    free = Connection(
        Result(),  # the overlap check finds nothing
        Result(),  # the insert
        Result([(1, "January 2026", "2026-01-01", "2026-01-31", "OPEN")]),
    )
    stored = PostgresP6FinancialPeriodRepository(free).upsert(
        P6FinancialPeriod(scope(), "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )
    assert stored.period_id == "2026-01"
    assert "INSERT INTO p6_financial_period" in free.calls[1][0]
