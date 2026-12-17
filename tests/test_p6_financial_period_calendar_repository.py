import sqlite3
from contextlib import contextmanager

import pytest

from construction_pm.p6_financial_period_calendar_repository import (
    P6FinancialPeriodCalendar,
    P6FinancialPeriodCalendarApplicationService,
    P6FinancialPeriodCalendarAssignment,
    P6FinancialPeriodCalendarError,
    PostgresP6FinancialPeriodCalendarRepository,
    SQLiteP6FinancialPeriodCalendarRepository,
)

TENANT = "tenant-a"


def calendar(calendar_id="FY", name="Fiscal Year", *, is_default=False):
    return P6FinancialPeriodCalendar(TENANT, calendar_id, name, is_default)


class Transactions:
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


def _repo():
    return SQLiteP6FinancialPeriodCalendarRepository(sqlite3.connect(":memory:"))


def _service():
    connection = sqlite3.connect(":memory:")
    repository = SQLiteP6FinancialPeriodCalendarRepository(connection)
    return repository, P6FinancialPeriodCalendarApplicationService(
        repository, Transactions(connection)
    )


# -------------------------------------------------------------------- the register
# Help G57535-02 printed p.21: "Choose Admin, Financial Period Calendars … Click Add …
# In the Financial Period Calendar Name field, type the name for the new calendar."


def test_a_named_calendar_round_trips_and_lists_deterministically():
    repo = _repo()
    repo.upsert(calendar("second", "Second Calendar"))
    repo.upsert(calendar("first", "First Calendar"))

    assert repo.get(TENANT, "second") == calendar("second", "Second Calendar")
    assert repo.get(TENANT, "missing") is None
    assert [item.calendar_id for item in repo.list(TENANT)] == ["first", "second"]


def test_the_calendar_name_is_editable_and_the_identical_replay_is_idempotent():
    """p.22 step 2 selects a calendar and clicks Modify; the row keeps its identity."""

    repo = _repo()
    repo.upsert(calendar("FY", "Fiscal Year"))
    assert repo.upsert(calendar("FY", "Fiscal Year")) == calendar("FY", "Fiscal Year")

    renamed = calendar("FY", "Corporate FY")
    assert repo.upsert(renamed) == renamed
    assert repo.get(TENANT, "FY").name == "Corporate FY"
    assert [item.calendar_id for item in repo.list(TENANT)] == ["FY"]


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("", "INVALID_CALENDAR_ID"),
        ("   ", "INVALID_CALENDAR_ID"),
    ],
)
def test_an_unnamed_calendar_id_fails_before_the_row_is_written(value, code):
    repo = _repo()
    with pytest.raises(P6FinancialPeriodCalendarError, match=code):
        repo.upsert(P6FinancialPeriodCalendar(TENANT, value, "Something"))
    assert repo.list(TENANT) == ()


@pytest.mark.parametrize(
    "row",
    [
        P6FinancialPeriodCalendar("", "FY", "Fiscal Year"),
        P6FinancialPeriodCalendar(TENANT, "FY", ""),
        P6FinancialPeriodCalendar(TENANT, "FY", "   "),
    ],
)
def test_a_blank_name_or_tenant_is_refused(row):
    """Step 3 of p.21 is a name the user types; an empty one never reaches the store."""

    repo = _repo()
    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_"):
        repo.upsert(row)
    assert repo.list(TENANT) == ()


def test_calendars_of_two_organizations_never_meet():
    repo = _repo()
    repo.upsert(calendar("FY", "Fiscal Year"))
    repo.upsert(P6FinancialPeriodCalendar("tenant-b", "FY", "Other Fiscal Year"))

    assert [item.name for item in repo.list(TENANT)] == ["Fiscal Year"]
    assert [item.name for item in repo.list("tenant-b")] == ["Other Fiscal Year"]
    assert repo.get("tenant-b", "FY").is_default is False


# ------------------------------------------------------------------------ the default
# p.21 step 4: "If you want this calendar to be the default financial period calendar
# to be assigned to new projects and projects imported without a financial period
# calendar, mar the Default option." The Ch.14 Assign Financial Period Calendars dialog
# box shows one Default column, so the organization has one default calendar.


def test_a_default_calendar_is_flagged_and_read_back():
    repo = _repo()
    repo.upsert(calendar("FY", "Fiscal Year", is_default=True))

    assert repo.get(TENANT, "FY").is_default is True
    assert [item.calendar_id for item in repo.list(TENANT) if item.is_default] == ["FY"]


def test_marking_a_second_calendar_default_moves_the_flag():
    repo = _repo()
    repo.upsert(calendar("fy", "Fiscal Year", is_default=True))
    repo.upsert(calendar("q", "Quarterly", is_default=True))

    assert repo.get(TENANT, "fy").is_default is False
    assert repo.get(TENANT, "q").is_default is True
    assert [item.calendar_id for item in repo.list(TENANT) if item.is_default] == ["q"]


def test_editing_the_default_calendar_keeps_it_the_default():
    """A Modify that does not touch the Default option must not clear it."""

    repo = _repo()
    repo.upsert(calendar("fy", "Fiscal Year", is_default=True))
    renamed = repo.upsert(calendar("fy", "Fiscal", is_default=False))

    assert repo.get(TENANT, "fy") == P6FinancialPeriodCalendar(
        TENANT, "fy", "Fiscal", True
    )
    # And the answer is the stored row, not the request: a window that repaints its
    # Default box after a Modify has to show the flag the register really holds.
    assert renamed == P6FinancialPeriodCalendar(TENANT, "fy", "Fiscal", True)


def test_the_service_reports_the_one_default_calendar():
    _repo_, service = _service()
    assert service.default_calendar(TENANT) is None
    service.save(calendar("fy", "Fiscal Year", is_default=True))
    service.save(calendar("q", "Quarterly"))

    assert service.default_calendar(TENANT).calendar_id == "fy"
    service.save(calendar("q", "Quarterly", is_default=True))
    assert service.default_calendar(TENANT).calendar_id == "q"


# --------------------------------------------------------------------------- delete
# p.21 creates a calendar and p.24 puts periods inside one, so the store refuses to
# drop a calendar a project still points at. That refusal is an inference from the
# printed text, not a quoted sentence, and the tests below pin exactly that much.


def test_a_calendar_nobody_uses_deletes_and_reports_whether_it_was_there():
    repo = _repo()
    repo.upsert(calendar("fy"))

    assert repo.delete(TENANT, "fy") is True
    assert repo.list(TENANT) == ()
    assert repo.delete(TENANT, "fy") is False


def test_deleting_the_default_calendar_leaves_the_organization_without_one():
    """p.21 names a default but no rule that promotes a replacement, so none is."""

    _repo_, service = _service()
    service.save(calendar("fy", "Fiscal Year", is_default=True))
    service.save(calendar("q", "Quarterly"))

    assert service.delete(TENANT, "fy", has_periods=lambda *_args: False) is True
    assert service.default_calendar(TENANT) is None
    assert [item.calendar_id for item in service.list(TENANT)] == ["q"]


def test_a_calendar_whose_register_still_holds_periods_cannot_be_deleted():
    _repo_, service = _service()
    service.save(calendar("fy"))

    with pytest.raises(
        P6FinancialPeriodCalendarError, match="FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS"
    ):
        service.delete(TENANT, "fy", has_periods=lambda *_args: True)

    assert service.read(TENANT, "fy") is not None


def test_a_calendar_still_assigned_to_a_project_cannot_be_deleted():
    repo = _repo()
    repo.upsert(calendar("fy"))
    repo.assign(P6FinancialPeriodCalendarAssignment(TENANT, "project-1", "fy"))

    with pytest.raises(P6FinancialPeriodCalendarError, match="FINANCIAL_PERIOD_CALENDAR_IN_USE"):
        repo.delete(TENANT, "fy")
    assert repo.get(TENANT, "fy") is not None


# ------------------------------------------------------------------------ assignment
# Ch.14, Assign Financial Period Calendars dialog box: "Use the Assign Financial Period
# Calendar dialog box to assign a financial period calendar to a project. … Default:
# Displays whether the corresponding calendar is the default calendar assigned when you
# create a new project or import a project which does not have a financial period
# calendar assigned."


def test_a_project_is_assigned_the_calendar_it_uses():
    repo = _repo()
    repo.upsert(calendar("fy"))
    repo.upsert(calendar("q", "Quarterly"))

    repo.assign(P6FinancialPeriodCalendarAssignment(TENANT, "project-1", "fy"))
    assert repo.assignment(TENANT, "project-1") == "fy"

    # Re-assigning is what the dialog's OK does to a project that already has one.
    repo.assign(P6FinancialPeriodCalendarAssignment(TENANT, "project-1", "q"))
    assert repo.assignment(TENANT, "project-1") == "q"
    assert repo.unassign(TENANT, "project-1") is True
    assert repo.assignment(TENANT, "project-1") is None
    assert repo.unassign(TENANT, "project-1") is False


def test_assigning_the_same_calendar_twice_changes_nothing():
    repo = _repo()
    repo.upsert(calendar("fy"))
    assignment = P6FinancialPeriodCalendarAssignment(TENANT, "project-1", "fy")

    assert repo.assign(assignment) == assignment
    assert repo.assign(assignment) == assignment
    assert repo.assignment(TENANT, "project-1") == "fy"


def test_an_unassigned_project_reads_through_the_default_calendar():
    _repo_, service = _service()
    service.save(calendar("fy", "Fiscal Year", is_default=True))
    service.save(calendar("q", "Quarterly"))

    assert service.assignment(TENANT, "project-1") is None
    assert service.effective_calendar(TENANT, "project-1").calendar_id == "fy"

    service.assign(TENANT, "project-1", "q")
    assert service.effective_calendar(TENANT, "project-1").calendar_id == "q"


def test_an_unassigned_project_with_no_default_calendar_has_no_calendar():
    _repo_, service = _service()
    service.save(calendar("fy", "Fiscal Year"))

    assert service.effective_calendar(TENANT, "project-1") is None


def test_a_project_cannot_be_assigned_a_calendar_that_does_not_exist():
    _repo_, service = _service()
    service.save(calendar("fy"))

    with pytest.raises(P6FinancialPeriodCalendarError, match="P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND"):
        service.assign(TENANT, "project-1", "nope")
    assert service.assignment(TENANT, "project-1") is None


def test_an_assignment_is_validated_before_the_register_is_consulted():
    _repo_, service = _service()
    service.save(calendar("fy"))

    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_PROJECT_ID"):
        service.assign(TENANT, " ", "fy")
    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_CALENDAR_ID"):
        service.assign(TENANT, "project-1", "")


# --------------------------------------------------------------------- postgres twin
# The same register on the other dialect: identical rules, %s placeholders only.


class Result:
    def __init__(self, rows=(), rowcount=1):
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class Connection:
    def __init__(self, *results):
        self.calls = []
        self.results = list(results)

    def execute(self, sql, params=()):
        self.calls.append((sql, tuple(params)))
        return self.results.pop(0) if self.results else Result()


def test_postgres_twin_creates_the_calendar_then_moves_the_default():
    connection = Connection(Result(), Result(), Result(), Result())
    repo = PostgresP6FinancialPeriodCalendarRepository(connection)

    repo.upsert(calendar("fy", "Fiscal Year", is_default=True))

    insert_sql, insert_params = connection.calls[0]
    assert insert_sql.startswith("INSERT INTO p6_financial_period_calendar")
    assert "%s" in insert_sql and "?" not in insert_sql
    assert insert_params == (TENANT, "fy", "Fiscal Year", 1)
    clear_sql, clear_params = connection.calls[1]
    assert clear_sql.startswith("UPDATE p6_financial_period_calendar SET is_default=0")
    assert "calendar_id<>%s" in clear_sql
    assert clear_params == (TENANT, "fy")
    set_sql, set_params = connection.calls[2]
    assert set_sql.startswith("UPDATE p6_financial_period_calendar SET is_default=1")
    assert set_params == (TENANT, "fy")


def test_postgres_twin_reads_lists_and_deletes_with_its_own_placeholders():
    read = Connection(Result([("fy", "Fiscal Year", 1)]))
    assert PostgresP6FinancialPeriodCalendarRepository(read).get(TENANT, "fy") == calendar(
        "fy", "Fiscal Year", is_default=True
    )
    assert "%s" in read.calls[0][0] and "?" not in read.calls[0][0]
    assert read.calls[0][1] == (TENANT, "fy")

    listed = Connection(Result([("fy", "Fiscal Year", 0), ("q", "Quarterly", 1)]))
    rows = PostgresP6FinancialPeriodCalendarRepository(listed).list(TENANT)
    assert [item.calendar_id for item in rows] == ["fy", "q"]
    assert rows[1].is_default is True
    assert listed.calls[0][1] == (TENANT,)

    removed = Connection(Result(), Result(rowcount=1))
    repo = PostgresP6FinancialPeriodCalendarRepository(removed)
    assert repo.delete(TENANT, "fy") is True
    assert removed.calls[0][0].startswith("SELECT project_id FROM p6_financial_period_calendar_assignment")
    assert removed.calls[1][0].startswith("DELETE FROM p6_financial_period_calendar")

    in_use = Connection(Result([("project-1",)]))
    with pytest.raises(P6FinancialPeriodCalendarError, match="FINANCIAL_PERIOD_CALENDAR_IN_USE"):
        PostgresP6FinancialPeriodCalendarRepository(in_use).delete(TENANT, "fy")
    assert len(in_use.calls) == 1


def test_postgres_twin_assigns_a_project_through_an_upsert():
    connection = Connection(Result(), Result())
    repo = PostgresP6FinancialPeriodCalendarRepository(connection)

    repo.assign(P6FinancialPeriodCalendarAssignment(TENANT, "project-1", "fy"))
    assign_sql, assign_params = connection.calls[0]
    assert assign_sql.startswith("INSERT INTO p6_financial_period_calendar_assignment")
    assert "ON CONFLICT (tenant_id,project_id)" in assign_sql
    assert "%s" in assign_sql and "?" not in assign_sql
    assert assign_params == (TENANT, "project-1", "fy")

    looked = Connection(Result([("fy",)]))
    assert PostgresP6FinancialPeriodCalendarRepository(looked).assignment(TENANT, "project-1") == "fy"


def test_postgres_twin_validates_before_it_talks_to_the_database():
    connection = Connection()
    repo = PostgresP6FinancialPeriodCalendarRepository(connection)

    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_TENANT_ID"):
        repo.get("", "fy")
    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_CALENDAR_ID"):
        repo.get(TENANT, " ")
    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_TENANT_ID"):
        repo.list("")
    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_CALENDAR_ID"):
        repo.delete(TENANT, " ")
    with pytest.raises(P6FinancialPeriodCalendarError, match="INVALID_CALENDAR_ID"):
        repo.upsert(P6FinancialPeriodCalendar(TENANT, "", "Fiscal Year"))
    assert connection.calls == []


# ------------------------------------------------------------------------ the schema
# A window that lists the organization's calendars is only honest if the deployed
# database has the table to list from. Both dialects own their DDL; nothing here
# depends on a preview-only scratch database.


def test_the_sqlite_register_is_created_when_the_repository_is_built():
    connection = sqlite3.connect(":memory:")
    SQLiteP6FinancialPeriodCalendarRepository(connection)

    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert {"p6_financial_period_calendar", "p6_financial_period_calendar_assignment"} <= tables
    # Rebuilding the repository over the same file must not lose the register, which
    # is what CREATE TABLE IF NOT EXISTS buys the preview on every request.
    SQLiteP6FinancialPeriodCalendarRepository(connection).upsert(
        calendar("fy", "Fiscal Year", is_default=True)
    )
    SQLiteP6FinancialPeriodCalendarRepository(connection)
    assert SQLiteP6FinancialPeriodCalendarRepository(connection).get(TENANT, "fy") == calendar(
        "fy", "Fiscal Year", is_default=True
    )


def test_the_postgres_register_creates_the_same_two_relations():
    connection = Connection(Result(), Result())
    PostgresP6FinancialPeriodCalendarRepository(connection).initialize()

    statements = [sql for sql, _ in connection.calls]
    assert len(statements) == 2
    assert statements[0].startswith("CREATE TABLE IF NOT EXISTS p6_financial_period_calendar (")
    assert statements[1].startswith(
        "CREATE TABLE IF NOT EXISTS p6_financial_period_calendar_assignment ("
    )
    for statement in statements:
        assert "?" not in statement
        assert "tenant_id TEXT NOT NULL" in statement
    # Schema only: a migration never rewrites the stored register.
    assert not any(word in " ".join(statements).upper() for word in ("DELETE", "UPDATE ", "INSERT"))
