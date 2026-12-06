import sqlite3

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_master_repository import (
    ActivityCalendarAssignmentMaster,
    CalendarMaster,
    CalendarPersistenceError,
    RelationshipLagCalendarAssignmentMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.scheduling.calendar_context import RelationshipLagCalendar
from construction_pm.calendar_exception_repository import SQLiteCalendarExceptionRepository
from construction_pm.calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
from construction_pm.calendar_work_hours_repository import SQLiteCalendarWorkHourRepository


def scope(revision: int = 7) -> BackendScope:
    return BackendScope("T-1", "P-1", revision)


def calendar(version: str = "1") -> CalendarMaster:
    return CalendarMaster(scope(), "CAL-1", version, "working-day", "Project Calendar")


def _sqlite_schema():
    """Every table a calendar write touches, on one in-memory connection."""
    connection = sqlite3.connect(":memory:")
    SQLiteCalendarMasterRepository(connection)
    SQLiteCalendarExceptionRepository(connection)
    SQLiteCalendarSnapshotRepository(connection)
    SQLiteCalendarWorkHourRepository(connection)
    SQLiteCalendarAssignmentRepository(connection)
    return connection


def test_legacy_sqlite_calendar_migration_keeps_optional_base_reference_null():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """CREATE TABLE calendar_master (
            tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision INTEGER NOT NULL,
            calendar_id TEXT NOT NULL, calendar_version TEXT NOT NULL, kind TEXT NOT NULL,
            name TEXT NOT NULL, record_revision INTEGER NOT NULL,
            PRIMARY KEY (tenant_id, project_id, calendar_id, calendar_version)
        )"""
    )
    conn.execute(
        "INSERT INTO calendar_master VALUES (?,?,?,?,?,?,?,?)",
        ("T-1", "P-1", 7, "CAL-LEGACY", "1", "working-day", "Legacy", 1),
    )
    SQLiteCalendarMasterRepository(conn)
    row = conn.execute(
        "SELECT base_calendar_id,base_calendar_version,calendar_type "
        "FROM calendar_master WHERE calendar_id=?",
        ("CAL-LEGACY",),
    ).fetchone()
    assert row == (None, None, "project")


def test_calendar_master_versioned_round_trip_and_order():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteCalendarMasterRepository(conn)
    repo.save(calendar("2"))
    repo.save(CalendarMaster(scope(), "CAL-1", "1", name="Base"))
    assert repo.get(scope(), "CAL-1", "2").calendar_version == "2"
    assert tuple(c.calendar_version for c in repo.list(scope())) == ("1", "2")


def test_calendar_master_revision_conflict():
    repo = SQLiteCalendarMasterRepository(sqlite3.connect(":memory:"))
    repo.save(calendar())
    with pytest.raises(CalendarPersistenceError, match="REVISION_CONFLICT"):
        repo.save(CalendarMaster(scope(), "CAL-1", "1", name="Changed"), expected_revision=0)


def test_activity_assignment_preserves_version_and_revision():
    conn = sqlite3.connect(":memory:")
    SQLiteCalendarMasterRepository(conn).save(calendar())
    repo = SQLiteCalendarAssignmentRepository(conn)
    stored = repo.save_activity(ActivityCalendarAssignmentMaster(scope(), "A-1", "CAL-1", "1"))
    assert stored.record_revision == 1
    updated = repo.save_activity(ActivityCalendarAssignmentMaster(scope(), "A-1", "CAL-1", "2"), expected_revision=1)
    assert updated.calendar_version == "2"


def test_relationship_lag_assignment_supports_all_semantics():
    conn = sqlite3.connect(":memory:")
    SQLiteCalendarMasterRepository(conn).save(calendar())
    repo = SQLiteCalendarAssignmentRepository(conn)
    for option in RelationshipLagCalendar:
        assignment = RelationshipLagCalendarAssignmentMaster(
            scope(), f"R-{option.value}", option,
            None if option in {RelationshipLagCalendar.TWENTY_FOUR_HOUR, RelationshipLagCalendar.PROJECT_DEFAULT} else "CAL-1",
            None if option in {RelationshipLagCalendar.TWENTY_FOUR_HOUR, RelationshipLagCalendar.PROJECT_DEFAULT} else "1",
        )
        assert repo.save_relationship_lag(assignment).record_revision == 1


def test_relationship_lag_rejects_invalid_24_hour_reference():
    with pytest.raises(CalendarPersistenceError, match="24_HOUR_CALENDAR_CANNOT_HAVE_REFERENCE"):
        RelationshipLagCalendarAssignmentMaster(
            scope(), "R-1", RelationshipLagCalendar.TWENTY_FOUR_HOUR, "CAL-1", "1"
        ).validate()

def test_assignment_reads_are_scope_and_revision_aware():
    conn = sqlite3.connect(":memory:")
    SQLiteCalendarMasterRepository(conn).save(calendar())
    repo = SQLiteCalendarAssignmentRepository(conn)
    repo.save_activity(ActivityCalendarAssignmentMaster(scope(), "A-1", "CAL-1", "1"))
    repo.save_relationship_lag(
        RelationshipLagCalendarAssignmentMaster(
            scope(), "R-1", RelationshipLagCalendar.SUCCESSOR, "CAL-1", "1"
        )
    )
    assert repo.get_activity(scope(), "A-1").calendar_version == "1"
    assert len(repo.list_activities(scope())) == 1
    assert repo.get_relationship_lag(scope(), "R-1").option is RelationshipLagCalendar.SUCCESSOR
    assert len(repo.list_relationship_lag(scope())) == 1
    with pytest.raises(CalendarPersistenceError, match="REVISION_CONFLICT"):
        repo.get_activity(scope(8), "A-1")


# ---------------------------------------------------------------------------
# G57535-02 p.551 Default checkbox / p.552 Calendars in Use / p.170 shared and
# personal resource calendars: the stored facts these dialogs depend on.
# ---------------------------------------------------------------------------


def test_default_and_sharing_flags_round_trip_through_the_stored_row():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteCalendarMasterRepository(connection)
    repo.save(CalendarMaster(
        scope(), "CAL-G", "1", "working-day", "Global", calendar_type="global", is_default_global=True
    ))
    repo.save(CalendarMaster(
        scope(), "CAL-R", "1", "working-day", "Resource", calendar_type="resource", resource_sharing="personal"
    ))
    assert repo.get(scope(), "CAL-G", "1").is_default_global is True
    assert repo.get(scope(), "CAL-R", "1").resource_sharing == "personal"
    by_id = {item.calendar_id: item for item in repo.list(scope())}
    assert by_id["CAL-G"].is_default_global is True
    assert by_id["CAL-R"].resource_sharing == "personal"
    assert repo.find_default_global(scope()).calendar_id == "CAL-G"


def test_delete_with_a_replacement_target_moves_the_assignment_rows():
    """p.552: "reassign the selected calendar's assignments to a calendar that you specify"."""
    connection = _sqlite_schema()
    repo = SQLiteCalendarMasterRepository(connection)
    repo.save(CalendarMaster(scope(), "CAL-A", "1", "working-day", "Old", calendar_type="resource"))
    repo.save(CalendarMaster(scope(), "CAL-B", "1", "working-day", "Replacement", calendar_type="global"))
    assignments = SQLiteCalendarAssignmentRepository(connection)
    assignments.save_activity(ActivityCalendarAssignmentMaster(scope(), "A-1", "CAL-A", "1"))
    assignments.save_relationship_lag(
        RelationshipLagCalendarAssignmentMaster(
            scope(), "R-1", RelationshipLagCalendar.SUCCESSOR, "CAL-A", "1"
        )
    )
    assert repo.count_assignments(scope(), "CAL-A", "1")["activities"] == 1
    assert repo.delete(scope(), "CAL-A", "1", expected_revision=1, reassign_to=("CAL-B", "1")) is True
    assert assignments.get_activity(scope(), "A-1").calendar_id == "CAL-B"
    assert assignments.get_relationship_lag(scope(), "R-1").calendar_id == "CAL-B"
    assert repo.get(scope(), "CAL-A", "1") is None


def test_delete_without_a_target_is_the_legacy_clear_out_only_for_the_repository():
    """The repository keeps its plain delete; the API is what enforces p.552."""
    connection = _sqlite_schema()
    repo = SQLiteCalendarMasterRepository(connection)
    repo.save(CalendarMaster(scope(), "CAL-A", "1", "working-day", "Unused"))
    assignments = SQLiteCalendarAssignmentRepository(connection)
    assignments.save_activity(ActivityCalendarAssignmentMaster(scope(), "A-1", "CAL-A", "1"))
    assert repo.delete(scope(), "CAL-A", "1", expected_revision=1) is True
    assert assignments.get_activity(scope(), "A-1") is None


def test_reassigning_to_a_missing_or_identical_calendar_is_refused():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteCalendarMasterRepository(connection)
    repo.save(CalendarMaster(scope(), "CAL-A", "1", "working-day", "Old", calendar_type="resource"))
    with pytest.raises(CalendarPersistenceError, match="CALENDAR_CANNOT_REASSIGN_TO_ITSELF"):
        repo.reassign_assignments(scope(), "CAL-A", "1", target_calendar_id="CAL-A", target_calendar_version="1")
    with pytest.raises(CalendarPersistenceError, match="REPLACEMENT_CALENDAR_NOT_FOUND"):
        repo.reassign_assignments(scope(), "CAL-A", "1", target_calendar_id="CAL-X", target_calendar_version="1")
    assert repo.get(scope(), "CAL-A", "1") is not None


def test_marking_a_new_default_clears_the_previous_global_calendar():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteCalendarMasterRepository(connection)
    for calendar_id in ("CAL-G1", "CAL-G2"):
        repo.save(CalendarMaster(scope(), calendar_id, "1", "working-day", calendar_id, calendar_type="global"))
    repo.save(CalendarMaster(scope(), "CAL-P", "1", "working-day", "Project", calendar_type="project"))
    repo.set_default_global(scope(), "CAL-G1", "1")
    marked = repo.set_default_global(scope(), "CAL-G2", "1")
    assert marked.is_default_global is True
    assert repo.get(scope(), "CAL-G1", "1").is_default_global is False
    assert repo.find_default_global(scope()).calendar_id == "CAL-G2"
    # p.667: the flag "Applies only to global calendars".
    with pytest.raises(CalendarPersistenceError, match="DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR"):
        repo.set_default_global(scope(), "CAL-P", "1")


def test_sharing_conversion_keeps_the_name_and_rejects_an_unknown_resource():
    """p.170: "The calendar is not renamed when it is converted …"."""
    connection = _sqlite_schema()
    repo = SQLiteCalendarMasterRepository(connection)
    repo.save(CalendarMaster(scope(), "CAL-R", "1", "working-day", "Crew Calendar", calendar_type="resource"))
    repo.save(CalendarMaster(scope(), "CAL-P", "1", "working-day", "Project", calendar_type="project"))
    converted = repo.set_resource_sharing(scope(), "CAL-R", "1", sharing="personal")
    assert converted.name == "Crew Calendar"
    assert converted.resource_sharing == "personal"
    with pytest.raises(CalendarPersistenceError, match="SHARING_REQUIRES_RESOURCE_CALENDAR"):
        repo.set_resource_sharing(scope(), "CAL-P", "1", sharing="shared")
    with pytest.raises(CalendarPersistenceError, match="INVALID_RESOURCE_SHARING"):
        repo.set_resource_sharing(scope(), "CAL-R", "1", sharing="team")
    with pytest.raises(CalendarPersistenceError, match="RESOURCE_NOT_FOUND"):
        repo.set_resource_sharing(scope(), "CAL-R", "1", sharing="shared", assigned_resource_id="R-GHOST")


def test_model_validation_rejects_the_flags_on_the_wrong_calendar_type():
    with pytest.raises(CalendarPersistenceError, match="INVALID_DEFAULT_GLOBAL_FLAG"):
        CalendarMaster(scope(), "CAL-P", "1", "working-day", "Project", is_default_global=1).validate()
    with pytest.raises(CalendarPersistenceError, match="DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR"):
        CalendarMaster(
            scope(), "CAL-P", "1", "working-day", "Project", calendar_type="project", is_default_global=True
        ).validate()
    with pytest.raises(CalendarPersistenceError, match="SHARING_REQUIRES_RESOURCE_CALENDAR"):
        CalendarMaster(
            scope(), "CAL-P", "1", "working-day", "Project", calendar_type="project", resource_sharing="shared"
        ).validate()


class _RecordingResult:
    def __init__(self, row, rowcount):
        self._row = row
        self.rowcount = rowcount

    def fetchone(self):
        return self._row

    def fetchall(self):
        return ()


class _RecordingPostgresConnection:
    """Stand-in for a psycopg connection: records statements, answers the SELECTs.

    A live database is not available in this run, so what is checked is the part of
    the Postgres mirror that silently breaks: the new columns have to appear in the
    DDL and in every write statement, and each ``%s`` has to have its parameter.
    """

    def __init__(self, *, existing: bool, calendar_type: str = "global", rowcount: int = 1):
        self.statements = []
        self.existing = existing
        self.calendar_type = calendar_type
        self.rowcount = rowcount

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        normalized = " ".join(sql.split())
        row = None
        if self.existing:
            if normalized.startswith("SELECT COUNT(*)"):
                row = (2,)
            elif normalized.startswith("SELECT record_revision,project_revision"):
                row = (1, 7)
            elif normalized.startswith("SELECT kind,name,record_revision"):
                row = (
                    "working-day", "Calendar", 1, 7, None, None, self.calendar_type, True, None,
                )
        return _RecordingResult(row, self.rowcount)

    def text(self) -> str:
        return " ".join(" ".join(sql.split()) for sql, _ in self.statements)


def test_postgres_calendar_repository_mirror_declares_and_writes_the_new_columns():
    from construction_pm.calendar_master_repository import PostgresCalendarMasterRepository

    fresh = _RecordingPostgresConnection(existing=False)
    repo = PostgresCalendarMasterRepository(fresh)
    repo.initialize()
    assert "ALTER TABLE calendar_master ADD COLUMN IF NOT EXISTS is_default_global BOOLEAN NOT NULL DEFAULT FALSE" in fresh.text()
    assert "ALTER TABLE calendar_master ADD COLUMN IF NOT EXISTS resource_sharing TEXT" in fresh.text()

    fresh.statements.clear()
    repo.save(CalendarMaster(
        scope(), "CAL-R", "1", "working-day", "Resource", calendar_type="resource", resource_sharing="personal"
    ))
    insert = [entry for entry in fresh.statements if entry[0].startswith("INSERT INTO calendar_master")]
    assert len(insert) == 1
    assert insert[0][0].count("%s") == len(insert[0][1])
    assert "is_default_global" in insert[0][0] and "resource_sharing" in insert[0][0]
    assert insert[0][1][-2:] == (False, "personal")

    stored = _RecordingPostgresConnection(existing=True, calendar_type="resource")
    PostgresCalendarMasterRepository(stored).save(
        CalendarMaster(
            scope(), "CAL-R", "1", "working-day", "Resource",
            calendar_type="resource", resource_sharing="shared",
        ),
        expected_revision=1,
    )
    update = [entry for entry in stored.statements if entry[0].startswith("UPDATE calendar_master")]
    assert len(update) == 1
    assert update[0][0].count("%s") == len(update[0][1])
    assert "is_default_global=%s" in update[0][0].replace(" ", "")
    # The flags are written from the object the caller passed, so a partial edit
    # cannot quietly drop them.
    assert update[0][1][7:9] == (False, "shared")


def test_postgres_calendar_repository_mirror_moves_assignments_and_marks_one_default():
    from construction_pm.calendar_master_repository import PostgresCalendarMasterRepository

    connection = _RecordingPostgresConnection(existing=True, calendar_type="resource")
    repo = PostgresCalendarMasterRepository(connection)
    counts = repo.count_assignments(scope(), "CAL-A", "1")
    assert counts == {"activities": 2, "relationship_lags": 2, "resources": 2}
    for sql, params in connection.statements:
        assert sql.count("%s") == len(params)

    connection.statements.clear()
    moved = repo.reassign_assignments(
        scope(), "CAL-A", "1", target_calendar_id="CAL-B", target_calendar_version="1"
    )
    assert moved == {"activities": 1, "relationship_lags": 1, "resources": 1}
    updated = [entry for entry in connection.statements if entry[0].strip().upper().startswith("UPDATE")]
    assert [entry[0].split()[1] for entry in updated] == [
        "activity_calendar_assignment", "relationship_lag_calendar_assignment", "p6_resource_master",
    ]
    for sql, params in updated:
        assert sql.count("%s") == len(params)

    connection.statements.clear()
    repo.delete(scope(), "CAL-A", "1", expected_revision=1, reassign_to=("CAL-B", "1"))
    statements = [entry[0] for entry in connection.statements]
    moved_at = next(i for i, sql in enumerate(statements) if sql.startswith("UPDATE activity_calendar_assignment"))
    deleted_at = max(i for i, sql in enumerate(statements) if sql.startswith("DELETE FROM calendar_master"))
    assert moved_at < deleted_at
    # p.552 moves the rows, so the delete must not also drop them.
    assert not any(sql.startswith("DELETE FROM activity_calendar_assignment") for sql in statements)
    assert not any(sql.startswith("DELETE FROM relationship_lag_calendar_assignment") for sql in statements)

    default_connection = _RecordingPostgresConnection(existing=True, calendar_type="global")
    default_repo = PostgresCalendarMasterRepository(default_connection)
    default_repo.set_default_global(scope(), "CAL-G", "1")
    clears_and_sets = [
        entry for entry in default_connection.statements
        if entry[0].startswith("UPDATE calendar_master")
    ]
    assert len(clears_and_sets) == 2
    assert "is_default_global=FALSE" in clears_and_sets[0][0]
    assert "is_default_global=TRUE" in clears_and_sets[1][0]
    for sql, params in clears_and_sets:
        assert sql.count("%s") == len(params)

    project_connection = _RecordingPostgresConnection(existing=True, calendar_type="project")
    with pytest.raises(CalendarPersistenceError, match="DEFAULT_GLOBAL_REQUIRES_GLOBAL_CALENDAR"):
        PostgresCalendarMasterRepository(project_connection).set_default_global(scope(), "CAL-P", "1")

    missing_connection = _RecordingPostgresConnection(existing=True, calendar_type="resource", rowcount=0)
    with pytest.raises(CalendarPersistenceError, match="RESOURCE_NOT_FOUND"):
        PostgresCalendarMasterRepository(missing_connection).set_resource_sharing(
            scope(), "CAL-R", "1", sharing="personal", assigned_resource_id="R-1"
        )

