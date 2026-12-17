"""The narrow progress write on the resource-assignment register.

Help's Update Progress promise (G57535-02 Ch.6, printed "Page 18 of 61") includes "update the
remaining units according to the new data date", and Ch.14 states the arithmetic: Actual Units =
Units Percent Complete x At Complete Units. Those two numbers live on the assignment row, which is
otherwise immutable — ``upsert`` refuses any change to a stored row, on purpose, because the row is
the plan. So progress gets its own write, and this file pins what that write may and may not move.

The Postgres side is exercised through a recording double rather than a live database: the point of
parity here is the statement shape and the refusal paths, and ``tests/test_p6_postgres_resource_assignment.py``
already carries the live-DSN coverage for this table.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentPersistenceError,
    PostgresP6ResourceAssignmentRepository,
    SQLiteP6ResourceAssignmentRepository,
)

SCOPE = BackendScope("tenant-1", "project-1", 7)


def assignment(**kwargs) -> P6ResourceAssignment:
    values: dict = dict(
        scope=SCOPE,
        assignment_id="RA1",
        activity_id="A100",
        resource_id="elec",
        units=Decimal("40"),
        actual_units=Decimal("0"),
        remaining_units=Decimal("20"),
        planned_cost=Decimal("800"),
    )
    values.update(kwargs)
    return P6ResourceAssignment(**values)


@pytest.fixture()
def store() -> SQLiteP6ResourceAssignmentRepository:
    repository = SQLiteP6ResourceAssignmentRepository(sqlite3.connect(":memory:"))
    repository.upsert(assignment())
    return repository


def _columns(repository, assignment_id: str = "RA1") -> tuple:
    return repository.connection.execute(
        "SELECT activity_id,resource_id,units,actual_units,remaining_units,planned_cost,note "
        "FROM p6_resource_assignment WHERE assignment_id=?",
        (assignment_id,),
    ).fetchone()


def test_the_progress_write_moves_the_two_numbers_help_names(store) -> None:
    written = store.record_progress_units(
        SCOPE, "RA1", actual_units=Decimal("8"), remaining_units=Decimal("12")
    )
    assert written.actual_units == Decimal("8")
    assert written.remaining_units == Decimal("12")
    stored = store.get(SCOPE, "RA1")
    assert (stored.actual_units, stored.remaining_units) == (Decimal("8"), Decimal("12"))


def test_everything_else_on_the_row_is_left_alone(store) -> None:
    before = _columns(store)
    store.record_progress_units(
        SCOPE, "RA1", actual_units=Decimal("8"), remaining_units=Decimal("12")
    )
    after = _columns(store)
    # activity, resource, planned units, planned cost and the note are the plan side of the row.
    assert (before[0], before[1], before[2], before[5], before[6]) == (
        after[0],
        after[1],
        after[2],
        after[5],
        after[6],
    )
    assert (before[3], before[4]) == ("0", "20")
    assert (after[3], after[4]) == ("8", "12")


def test_one_number_alone_leaves_the_other_exactly_as_stored(store) -> None:
    store.record_progress_units(SCOPE, "RA1", remaining_units=Decimal("6"))
    stored = store.get(SCOPE, "RA1")
    assert (stored.actual_units, stored.remaining_units) == (Decimal("0"), Decimal("6"))


def test_the_plan_side_guard_still_refuses_a_changed_row_after_a_progress_write(store) -> None:
    """Widening progress storage must not turn ``upsert`` back into a general update."""

    store.record_progress_units(SCOPE, "RA1", actual_units=Decimal("8"))
    with pytest.raises(P6ResourceAssignmentPersistenceError) as exc:
        store.upsert(assignment(units=Decimal("99")))
    assert exc.value.args[0] == "IMMUTABLE_RESOURCE_ASSIGNMENT"
    assert store.get(SCOPE, "RA1").units == Decimal("40")


def test_a_row_that_does_not_exist_is_not_created_by_a_progress_write(store) -> None:
    with pytest.raises(P6ResourceAssignmentPersistenceError) as exc:
        store.record_progress_units(
            SCOPE, "RA9", actual_units=Decimal("1"), remaining_units=Decimal("1")
        )
    assert exc.value.args[0] == "RESOURCE_ASSIGNMENT_NOT_FOUND"
    assert store.list(SCOPE) and len(store.list(SCOPE)) == 1


def test_progress_numbers_have_to_be_usable(store) -> None:
    for kwargs, code in (
        ({}, "INVALID_PROGRESS_UNITS"),
        ({"actual_units": Decimal("-1")}, "INVALID_ACTUAL_UNITS"),
        ({"remaining_units": Decimal("-0.5")}, "INVALID_REMAINING_UNITS"),
        ({"actual_units": Decimal("NaN")}, "INVALID_ACTUAL_UNITS"),
        ({"actual_units": "8"}, "INVALID_ACTUAL_UNITS"),
    ):
        with pytest.raises(P6ResourceAssignmentPersistenceError) as exc:
            store.record_progress_units(SCOPE, "RA1", **kwargs)
        assert exc.value.args[0] == code, kwargs
    assert _columns(store)[3:5] == ("0", "20")


def test_a_progress_write_does_not_commit_an_ambient_transaction_of_its_own(store) -> None:
    """Update Progress wraps rows, units, the data date and the receipt in one transaction, so the
    store has to stay inside the caller's boundary instead of landing partial work."""

    connection = store.connection
    connection.commit()
    connection.execute("BEGIN IMMEDIATE")
    store.record_progress_units(SCOPE, "RA1", actual_units=Decimal("8"))
    assert connection.in_transaction is True
    connection.rollback()
    assert store.get(SCOPE, "RA1").actual_units == Decimal("0")


class _Cursor:
    def __init__(self, sql: str, owner: "_Recording") -> None:
        self._sql = sql
        self._owner = owner
        self.rowcount = owner.rowcount

    def fetchone(self):
        return None if not self._sql.lstrip().upper().startswith("SELECT") else self._owner.row

    def fetchall(self):
        return [] if self._owner.row is None else [self._owner.row]


class _Recording:
    """Enough of a DB-API connection to watch the statement the Postgres side emits."""

    def __init__(self, *, row=None, rowcount: int = 1) -> None:
        self.row = row
        self.rowcount = rowcount
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql, params=None):
        self.calls.append((sql, tuple(params or ())))
        return _Cursor(sql, self)


# (project_revision, assignment_id, activity_id, resource_id, role_id, units, actual_units,
#  remaining_units, planned_cost, actual_cost, remaining_cost, unit, currency, calendar_id, note,
#  calendar_version, is_driving, units_per_time, units_per_time_period, hours_per_units_time_period)
STORED_ROW = (7, "RA1", "A100", "elec", None, "40", "0", "20", None, None, None, None, None, None,
              None, None, None, None, None, None)


def test_the_postgres_side_issues_the_same_narrow_update() -> None:
    connection = _Recording(row=STORED_ROW)
    repository = PostgresP6ResourceAssignmentRepository(connection)
    written = repository.record_progress_units(
        SCOPE, "RA1", actual_units=Decimal("8"), remaining_units=Decimal("12")
    )
    update = [call for call in connection.calls if call[0].lstrip().upper().startswith("UPDATE")]
    assert len(update) == 1, connection.calls
    sql, params = update[0]
    assert sql == (
        "UPDATE p6_resource_assignment SET actual_units=%s, remaining_units=%s "
        "WHERE tenant_id=%s AND project_id=%s AND assignment_id=%s"
    )
    assert params == ("8", "12", "tenant-1", "project-1", "RA1")
    assert (written.actual_units, written.remaining_units) == (Decimal("8"), Decimal("12"))


def test_the_postgres_side_refuses_when_no_row_was_updated() -> None:
    connection = _Recording(row=STORED_ROW, rowcount=0)
    repository = PostgresP6ResourceAssignmentRepository(connection)
    with pytest.raises(P6ResourceAssignmentPersistenceError) as exc:
        repository.record_progress_units(SCOPE, "RA1", remaining_units=Decimal("4"))
    assert exc.value.args[0] == "RESOURCE_ASSIGNMENT_UPDATE_FAILED"


def test_the_postgres_side_refuses_a_missing_row_before_writing() -> None:
    connection = _Recording(row=None)
    repository = PostgresP6ResourceAssignmentRepository(connection)
    with pytest.raises(P6ResourceAssignmentPersistenceError) as exc:
        repository.record_progress_units(SCOPE, "RA1", remaining_units=Decimal("4"))
    assert exc.value.args[0] == "RESOURCE_ASSIGNMENT_NOT_FOUND"
    # Only the read happened: no UPDATE is issued for a row the register does not have.
    assert [call[0].lstrip().upper()[:6] for call in connection.calls] == ["SELECT"]
