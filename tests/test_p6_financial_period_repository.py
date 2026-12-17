import sqlite3
from contextlib import contextmanager

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodApplicationService,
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
                scope(), "2026-09", "September 2026", "2026-09-01", "2026-09-30", "CLOSED"
            )
        )


def test_only_the_period_name_is_editable_after_creation():
    """p.22 edits the Period Name column; the same page fixes the dates."""

    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(period(scope()))
    renamed = P6FinancialPeriod(
        scope(), "2026-09", "September", "2026-09-01", "2026-09-30", "OPEN"
    )
    assert repo.upsert(renamed) == renamed
    assert repo.get(scope(), "2026-09").name == "September"
    assert repo.list(scope()) == (renamed,)

    for start_date, end_date in (
        ("2026-09-02", "2026-09-30"),
        ("2026-09-01", "2026-10-01"),
    ):
        with pytest.raises(P6FinancialPeriodPersistenceError, match="IMMUTABLE_FINANCIAL_PERIOD"):
            repo.upsert(
                P6FinancialPeriod(scope(), "2026-09", "September", start_date, end_date, "OPEN")
            )
    # The refused write leaves the stored name exactly as the accepted one set it.
    assert repo.get(scope(), "2026-09") == renamed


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


def test_postgres_twin_renames_only_when_the_dates_are_unchanged():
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

    renamed = Connection(
        Result(),  # the overlap check never matches the period's own row
        Result(),  # the insert is a no-op against the existing key
        Result([(1, "January 2026", "2026-01-01", "2026-01-31", "OPEN")]),
    )
    stored = PostgresP6FinancialPeriodRepository(renamed).upsert(
        P6FinancialPeriod(scope(), "2026-01", "Jan", "2026-01-01", "2026-01-31")
    )
    assert stored.name == "Jan"
    update_sql, update_params = renamed.calls[-1]
    assert update_sql.startswith("UPDATE p6_financial_period SET name=%s")
    assert "?" not in update_sql
    assert update_params == ("Jan", "tenant-a", "project-a", "2026-01")

    moved = Connection(
        Result(),
        Result(),
        Result([(1, "January 2026", "2026-01-01", "2026-01-31", "OPEN")]),
    )
    with pytest.raises(P6FinancialPeriodPersistenceError, match="IMMUTABLE_FINANCIAL_PERIOD"):
        PostgresP6FinancialPeriodRepository(moved).upsert(
            P6FinancialPeriod(scope(), "2026-01", "Jan", "2026-01-01", "2026-02-15")
        )
    assert not any("UPDATE" in sql for sql, _ in moved.calls)


# ----------------------------------------------------------------------- delete
# Help G57535-02 printed p.24: "You cannot delete a financial period that
# contains past period actual data for at least one project."


def test_delete_removes_the_period_and_reports_whether_it_was_there():
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(
        P6FinancialPeriod(scope(), "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )

    assert repo.delete(scope(), "2026-01") is True
    assert repo.list(scope()) == ()
    assert repo.delete(scope(), "2026-01") is False
    with pytest.raises(P6FinancialPeriodPersistenceError, match="INVALID_PERIOD_ID"):
        repo.delete(scope(), " ")


def test_delete_of_another_revisions_row_is_a_conflict():
    repo = SQLiteP6FinancialPeriodRepository(sqlite3.connect(":memory:"))
    repo.upsert(
        P6FinancialPeriod(scope(), "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )

    with pytest.raises(P6FinancialPeriodPersistenceError, match="REVISION_CONFLICT"):
        repo.delete(scope(2), "2026-01")
    assert repo.get(scope(), "2026-01") is not None


class _Transactions:
    """The service owns the boundary; the test only needs it to be re-entrant."""

    def __init__(self, connection) -> None:
        self.connection = connection

    @contextmanager
    def transaction(self):
        try:
            yield
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise


def _service(repo_cls=SQLiteP6FinancialPeriodRepository):
    connection = sqlite3.connect(":memory:")
    repository = repo_cls(connection)
    service = P6FinancialPeriodApplicationService(repository, _Transactions(connection))
    # Seed through the service so the row is committed: the guard test has to
    # prove a rollback leaves stored data behind, not uncommitted test setup.
    service.save(
        P6FinancialPeriod(scope(), "2026-01", "January 2026", "2026-01-01", "2026-01-31")
    )
    return repository, service


def test_a_period_with_past_period_actuals_cannot_be_deleted():
    repo, service = _service()

    with pytest.raises(
        P6FinancialPeriodPersistenceError, match="FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"
    ):
        service.delete(scope(), "2026-01", contains_actuals=lambda _s, _p: True)

    assert repo.get(scope(), "2026-01") is not None
    assert service.delete(scope(), "2026-01", contains_actuals=lambda _s, _p: False) is True
    assert repo.list(scope()) == ()


def test_the_actuals_check_runs_inside_the_delete_transaction():
    """The guard is not a read the caller does first: p.24 refuses the delete, so
    an actual written between the read and the write must still stop it."""

    repo, service = _service()
    seen: list[tuple[bool, tuple[str, ...]]] = []

    def check(_scope, _period_id: str) -> bool:
        seen.append((repo.list(_scope) != (), tuple(p.period_id for p in repo.list(_scope))))
        return False

    assert service.delete(scope(), "2026-01", contains_actuals=check) is True
    assert seen and seen[0][0] is True


def test_postgres_delete_uses_the_same_guard_and_placeholders():
    class Result:
        def __init__(self, rows=(), rowcount=1):
            self.rows = list(rows)
            self.rowcount = rowcount

        def fetchone(self):
            return self.rows[0] if self.rows else None

    class Connection:
        def __init__(self, *results):
            self.calls = []
            self.results = list(results)

        def execute(self, sql, params=()):
            self.calls.append((sql, tuple(params)))
            return self.results.pop(0) if self.results else Result()

    connection = Connection(Result([(7,)]), Result(rowcount=1))
    repo = PostgresP6FinancialPeriodRepository(connection)
    assert repo.delete(scope(7), "2026-01") is True
    lookup_sql, lookup_params = connection.calls[0]
    delete_sql, delete_params = connection.calls[1]
    assert "%s" in lookup_sql and "?" not in lookup_sql
    assert delete_sql.startswith("DELETE FROM p6_financial_period")
    assert lookup_params == delete_params == ("tenant-a", "project-a", "2026-01")

    missing = Connection(Result())
    assert PostgresP6FinancialPeriodRepository(missing).delete(scope(7), "2026-01") is False
    assert [sql for sql, _ in missing.calls] == [connection.calls[0][0]]

    stale = Connection(Result([(6,)]))
    with pytest.raises(P6FinancialPeriodPersistenceError, match="REVISION_CONFLICT"):
        PostgresP6FinancialPeriodRepository(stale).delete(scope(7), "2026-01")
    assert len(stale.calls) == 1


# p.24 does not describe a one-period-only delete: "If you attempt to delete
# multiple financial periods at the same time, none of the financial periods will
# be deleted if any period contains past period actual data." The service therefore
# answers a selection, and one refusal rolls the whole selection back.


def _february(service):
    return service.save(
        P6FinancialPeriod(scope(), "2026-02", "February 2026", "2026-02-01", "2026-02-28")
    )


def test_deleting_several_periods_removes_the_whole_selection():
    repo, service = _service()
    _february(service)
    service.save(P6FinancialPeriod(scope(), "2026-03", "March 2026", "2026-03-01", "2026-03-31"))

    deleted = service.delete_many(
        scope(), ["2026-02", "2026-01"], contains_actuals=lambda *_args: False
    )

    assert deleted == ("2026-02", "2026-01")
    assert [item.period_id for item in repo.list(scope())] == ["2026-03"]


def test_one_period_with_actuals_keeps_every_period_in_the_selection():
    repo, service = _service()
    _february(service)

    def actuals(_scope, period_id):
        return period_id == "2026-02"

    with pytest.raises(
        P6FinancialPeriodPersistenceError, match="FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"
    ):
        service.delete_many(scope(), ["2026-01", "2026-02"], contains_actuals=actuals)

    assert [item.period_id for item in repo.list(scope())] == ["2026-01", "2026-02"]


def test_a_selection_that_misses_one_period_deletes_none():
    repo, service = _service()
    _february(service)

    with pytest.raises(P6FinancialPeriodPersistenceError, match="P6_FINANCIAL_PERIOD_NOT_FOUND"):
        service.delete_many(
            scope(), ["2026-01", "2026-04"], contains_actuals=lambda *_args: False
        )

    assert [item.period_id for item in repo.list(scope())] == ["2026-01", "2026-02"]


@pytest.mark.parametrize(
    ("period_ids", "code"),
    [
        ((), "FINANCIAL_PERIOD_DELETE_SELECTION_EMPTY"),
        (["2026-01", "  "], "INVALID_PERIOD_ID"),
        (["2026-01", "2026-01"], "DUPLICATE_PERIOD_ID"),
    ],
)
def test_a_selection_is_validated_before_any_period_is_touched(period_ids, code):
    """The guard is never consulted for a selection that cannot be honoured, so a
    bad request leaves the register exactly as the window last read it."""

    repo, service = _service()

    with pytest.raises(P6FinancialPeriodPersistenceError, match=code):
        service.delete_many(scope(), period_ids, contains_actuals=lambda *_args: True)

    assert [item.period_id for item in repo.list(scope())] == ["2026-01"]
