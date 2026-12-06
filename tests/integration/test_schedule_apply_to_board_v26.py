"""Apply-to-board integration: the pp.598-599 Schedule Options reach the Activity Master.

Runs the real Shared Scheduling Core over a real SQLite Activity Master store and
asserts what a reviewer needs to trust the board after a schedule. The board is the
single source of input: each run reads the persisted rows, projects them into
scheduling activities exactly as :mod:`construction_pm.authoritative_schedule_input_composer`
does, schedules, and writes the result back. What a reviewer sees here is what the
product does.

* computed early dates land on the rows (T454 "Schedule a project"),
* progress facts are never rewritten and a completed activity is skipped,
* an in-progress activity moves as *remaining work* against the data date (p. 598
  "Retained Logic / Progress Override / Actual Dates", p. 289 "Using the data date"),
* the commit is idempotent and revision-safe,
* a viewer is refused while the platform-owner account is never restricted (D-44),
* the report names the options that governed the commit (pp. 598-599) and the
  critical set that follows from "Compute Total Float as" / the float threshold.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Iterator

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    RoleBasedAuthorizationPolicy,
    Permission,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.schedule_board_apply import (
    SKIP_COMPLETED,
    BoardApplyReport,
    ScheduleBoardApplyError,
    apply_schedule_to_board,
)
from construction_pm.scheduling.activity import Activity, ActivityStatus
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.relationships import Relationship, RelationshipType
from construction_pm.scheduling.schedule import schedule
from construction_pm.scheduling.schedule_options import (
    OutOfSequenceScheduleType,
    ScheduleMode,
    ScheduleOptions,
    TotalFloatCalculationType,
)
from construction_pm.scheduling.time_duration import DurationUnit

TENANT = "tenant-apply-board"
PROJECT = "project-apply-board"
REVISION = 7
START = date(2026, 9, 21)  # a Monday, so the 5-day working week is predictable
STALE_PLANNED_FINISH = date(2026, 1, 5)

RELATIONSHIPS = [
    Relationship("A", "B", RelationshipType.FS),
    Relationship("B", "C", RelationshipType.FS),
]


def scope(revision: int = REVISION) -> BackendScope:
    return BackendScope(TENANT, PROJECT, revision)


def auth(roles: frozenset[str], user_id: str = "user-planner") -> AuthorizationContext:
    return AuthorizationContext(TENANT, PROJECT, user_id, roles)


def policy(**grants: set[Permission]) -> RoleBasedAuthorizationPolicy:
    table = {role: frozenset(permissions) for role, permissions in grants.items()}
    return RoleBasedAuthorizationPolicy(table)


def planner_policy() -> RoleBasedAuthorizationPolicy:
    return policy(
        planner={Permission.PROJECT_READ, Permission.PROJECT_WRITE, Permission.PROJECT_SCHEDULE},
        viewer={Permission.PROJECT_READ},
    )


def to_activity(row: ActivityMaster) -> Activity:
    """Board row -> scheduling activity (the composer's projection, field for field)."""

    return Activity(
        id=row.activity_id,
        duration=int(row.duration_value),
        actual_start=row.actual_start,
        actual_finish=row.actual_finish,
        remaining_duration=row.remaining_duration,
        remaining_start=row.remaining_start,
        percent_complete=row.percent_complete,
        percent_complete_type=row.percent_complete_type,
        expected_finish=row.expected_finish,
        status=row.status,
        activity_type=row.activity_type,
        status_code=row.status_code,
        name=row.name,
        short_name=row.short_name,
        original_duration=row.original_duration,
        planned_finish=row.planned_finish,
        leveling_priority=row.leveling_priority,
        wbs_id=row.wbs_id,
    )


def seed(
    connection: sqlite3.Connection,
    *,
    in_progress: bool = False,
    completed: bool = False,
) -> None:
    """A -3d-> B -4d-> C, with the board deliberately stale (planned dates from January)."""

    repository = SQLiteActivityMasterRepository(connection)
    rows_to_save = [
        ActivityMaster(
            scope=scope(),
            activity_id="A",
            duration_value=Decimal(3),
            duration_unit=DurationUnit.WORKING_DAY,
            planned_finish=STALE_PLANNED_FINISH,
            name="Task A",
        ),
        ActivityMaster(
            scope=scope(),
            activity_id="B",
            duration_value=Decimal(4),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Task B",
            actual_start=date(2026, 9, 23) if in_progress else None,
            status=ActivityStatus.IN_PROGRESS if in_progress else ActivityStatus.NOT_STARTED,
            remaining_duration=2 if in_progress else None,
            remaining_start=date(2026, 9, 23) if in_progress else None,
            percent_complete=50.0 if in_progress else None,
        ),
        ActivityMaster(
            scope=scope(),
            activity_id="C",
            duration_value=Decimal(2),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Task C",
            status=ActivityStatus.COMPLETED if completed else ActivityStatus.NOT_STARTED,
            actual_start=date(2026, 9, 28) if completed else None,
            actual_finish=date(2026, 10, 2) if completed else None,
        ),
    ]
    for row in rows_to_save:
        repository.save(row)


def rows(connection: sqlite3.Connection) -> dict[str, ActivityMaster]:
    repository = SQLiteActivityMasterRepository(connection)
    return {row.activity_id: row for row in repository.list(scope())}


@pytest.fixture()
def connection():
    conn = sqlite3.connect(":memory:")
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def _immediate_transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """A caller-owned unit of work, the way the route layer would open one."""

    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def schedule_the_board(connection, options: ScheduleOptions):
    """The board -> engine -> result path a real Schedule press takes."""

    result = schedule(
        [to_activity(row) for row in rows(connection).values()],
        RELATIONSHIPS,
        START,
        WorkingTimeResolver(WorkingCalendar()),
        options=options,
    )
    return result


def test_apply_writes_the_computed_early_finish_to_the_board(connection):
    seed(connection)
    before = rows(connection)
    assert before["A"].planned_finish == STALE_PLANNED_FINISH, "the seeded board is stale on purpose"

    options = ScheduleOptions(mode=ScheduleMode.EARLIEST)
    result = schedule_the_board(connection, options)
    report = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(before.values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
    )

    assert isinstance(report, BoardApplyReport)
    assert {change.activity_id for change in report.changes} == {"A", "B", "C"}
    after = rows(connection)
    assert after["A"].planned_finish == result.activities["A"].finish
    assert after["B"].planned_finish == result.activities["B"].finish
    assert after["C"].planned_finish == result.activities["C"].finish
    assert report.project_finish == result.project_finish
    # The board moved, so the rows changed identity under the optimistic guard.
    assert after["A"].record_revision > before["A"].record_revision


def test_a_completed_activity_is_never_rewritten(connection):
    seed(connection, completed=True)
    options = ScheduleOptions()
    result = schedule_the_board(connection, options)
    before = rows(connection)

    report = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(before.values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
    )

    assert [(skip.activity_id, skip.reason_code) for skip in report.skipped] == [
        ("C", SKIP_COMPLETED)
    ]
    after = rows(connection)
    assert after["C"].planned_finish == before["C"].planned_finish
    assert after["C"].actual_start == date(2026, 9, 28)
    assert after["C"].actual_finish == date(2026, 10, 2)
    assert after["C"].record_revision == before["C"].record_revision
    assert "C" not in {change.activity_id for change in report.changes}


def test_in_progress_activity_moves_as_remaining_work_and_keeps_its_actual_start(connection):
    seed(connection, in_progress=True)
    options = ScheduleOptions(
        mode=ScheduleMode.EARLIEST,
        out_of_sequence_schedule_type=OutOfSequenceScheduleType.PROGRESS_OVERRIDE,
        data_date=date(2026, 9, 29),
    )
    result = schedule_the_board(connection, options)

    report = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
    )

    changed = {change.activity_id: change for change in report.changes}
    assert "B" in changed
    scheduled = result.activities["B"]
    assert scheduled.remaining_start is not None, "the engine must anchor remaining work"
    assert scheduled.remaining_start >= options.data_date
    after = rows(connection)
    assert after["B"].remaining_start == scheduled.remaining_start
    assert after["B"].planned_finish == scheduled.finish
    assert after["B"].remaining_duration == scheduled.duration
    assert after["B"].actual_start == date(2026, 9, 23), (
        "actuals are user progress, never a schedule output"
    )
    assert after["B"].percent_complete == 50.0
    assert after["B"].status is ActivityStatus.IN_PROGRESS

    assert report.options["out_of_sequence_schedule_type"] == "PROGRESS_OVERRIDE"
    assert report.options["data_date"] == "2026-09-29"


def test_applying_the_same_result_twice_changes_nothing(connection):
    seed(connection)
    options = ScheduleOptions()
    result = schedule_the_board(connection, options)
    repository = SQLiteActivityMasterRepository(connection)

    first = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=repository,
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
    )
    finishes = {key: value.planned_finish for key, value in rows(connection).items()}
    revisions = {key: value.record_revision for key, value in rows(connection).items()}

    second = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=repository,
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
    )

    assert first.changes and not second.changes
    assert set(second.unchanged_ids) == {"A", "B", "C"}
    assert {key: value.planned_finish for key, value in rows(connection).items()} == finishes
    assert {key: value.record_revision for key, value in rows(connection).items()} == revisions


def test_a_concurrent_edit_is_reported_as_a_conflict_not_a_lost_update(connection):
    seed(connection)
    options = ScheduleOptions()
    result = schedule_the_board(connection, options)
    stale = list(rows(connection).values())
    repository = SQLiteActivityMasterRepository(connection)
    # Somebody else edits "B" on the board after our read.
    edited = next(item for item in stale if item.activity_id == "B")
    repository.save(
        ActivityMaster(
            scope=scope(),
            activity_id="B",
            duration_value=Decimal(4),
            duration_unit=DurationUnit.WORKING_DAY,
            planned_finish=date(2026, 10, 1),
            name="Task B (edited elsewhere)",
        ),
        expected_revision=edited.record_revision,
    )

    with pytest.raises(ScheduleBoardApplyError) as excinfo:
        apply_schedule_to_board(
            scope=scope(),
            result=result,
            options=options,
            activities=stale,
            repository=repository,
            authorization_policy=planner_policy(),
            auth_context=auth(frozenset({"planner"})),
        )

    assert excinfo.value.code.startswith("BOARD_WRITE_REJECTED:B:")
    assert "REVISION_CONFLICT" in excinfo.value.code


def test_a_conflict_rolls_back_the_whole_commit_when_the_caller_owns_the_transaction():
    # The repositories honour a caller-owned transaction, and that is what makes
    # "Schedule" all-or-nothing: a rejected write must not leave the rows before it
    # already moved, or the board shows a schedule that never completed.
    conn = sqlite3.connect(":memory:", isolation_level=None)
    try:
        seed(conn)
        options = ScheduleOptions()
        result = schedule_the_board(conn, options)
        stale = list(rows(conn).values())
        repository = SQLiteActivityMasterRepository(conn)
        edited = next(item for item in stale if item.activity_id == "B")
        repository.save(
            ActivityMaster(
                scope=scope(),
                activity_id="B",
                duration_value=Decimal(4),
                duration_unit=DurationUnit.WORKING_DAY,
                planned_finish=date(2026, 10, 1),
                name="Task B (edited elsewhere)",
            ),
            expected_revision=edited.record_revision,
        )
        untouched = {key: value.planned_finish for key, value in rows(conn).items()}

        with pytest.raises(ScheduleBoardApplyError):
            apply_schedule_to_board(
                scope=scope(),
                result=result,
                options=options,
                activities=stale,
                repository=repository,
                authorization_policy=planner_policy(),
                auth_context=auth(frozenset({"planner"})),
                transaction=lambda: _immediate_transaction(conn),
            )

        assert not conn.in_transaction, "the failed apply must release its transaction"
        assert {key: value.planned_finish for key, value in rows(conn).items()} == untouched, (
            "activity A must not be left scheduled while activity B was rejected"
        )
    finally:
        conn.close()


def test_viewer_is_refused_and_the_platform_owner_is_never_restricted(connection):
    seed(connection)
    options = ScheduleOptions()
    result = schedule_the_board(connection, options)
    before = {key: value.planned_finish for key, value in rows(connection).items()}

    with pytest.raises(AuthorizationError):
        apply_schedule_to_board(
            scope=scope(),
            result=result,
            options=options,
            activities=list(rows(connection).values()),
            repository=SQLiteActivityMasterRepository(connection),
            authorization_policy=planner_policy(),
            auth_context=auth(frozenset({"viewer"}), user_id="user-viewer"),
        )
    assert {key: value.planned_finish for key, value in rows(connection).items()} == before, (
        "a refused apply must leave the board untouched"
    )

    # D-44: no permission gate may deny the owner account. An empty role table is
    # the harshest profile the policy can express, and the owner still applies.
    report = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=policy(),
        auth_context=auth(frozenset({"global_admin"}), user_id="user-owner"),
    )
    assert len(report.changes) == 3
    after = rows(connection)
    assert all(after[key].planned_finish == result.activities[key].finish for key in ("A", "B", "C"))


def test_dry_run_reports_the_change_without_touching_the_board(connection):
    seed(connection)
    options = ScheduleOptions()
    result = schedule_the_board(connection, options)
    before = {key: value.planned_finish for key, value in rows(connection).items()}

    report = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
        dry_run=True,
    )

    assert report.dry_run is True
    assert len(report.changes) == 3
    assert {key: value.planned_finish for key, value in rows(connection).items()} == before


def test_report_carries_the_pp_598_599_options_and_the_critical_set(connection):
    seed(connection)
    options = ScheduleOptions(
        mode=ScheduleMode.EARLIEST,
        compute_total_float_type=TotalFloatCalculationType.SMALLER_FLOAT,
        critical_activity_float_threshold=0.0,
    )
    result = schedule_the_board(connection, options)
    options_echo_keys = {
        "mode",
        "out_of_sequence_schedule_type",
        "compute_total_float_type",
        "critical_activity_float_threshold",
        "critical_activity_path_type",
        "make_open_ended_activities_critical",
        "relationship_lag_calendar",
        "use_expected_finish_dates",
        "recalculate_resource_costs",
        "ignore_other_project_relationships",
        "data_date",
    }

    report = apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
    )

    payload = report.as_dict()
    assert set(payload["schedule_options"]) == options_echo_keys
    assert payload["help_reference"] == (
        "G57535-02 pp.598-599 (General tab - Schedule Options dialog box)"
    )
    assert payload["total_float"] == {"A": 0.0, "B": 0.0, "C": 0.0}
    assert payload["critical_activity_ids"] == ["A", "B", "C"], "one chain: every activity drives"
    assert payload["mode"] == "EARLIEST"


def test_the_result_mode_must_match_the_options_it_was_produced_with(connection):
    seed(connection)
    options = ScheduleOptions(mode=ScheduleMode.EARLIEST)
    result = schedule_the_board(connection, options)

    with pytest.raises(ScheduleBoardApplyError) as excinfo:
        apply_schedule_to_board(
            scope=scope(),
            result=result,
            options=ScheduleOptions(mode=ScheduleMode.ALAP),
            activities=list(rows(connection).values()),
            repository=SQLiteActivityMasterRepository(connection),
            authorization_policy=planner_policy(),
            auth_context=auth(frozenset({"planner"})),
        )

    assert excinfo.value.code == "SCHEDULE_OPTIONS_RESULT_MODE_MISMATCH"


def test_audit_records_the_apply_once_per_commit(connection):
    seed(connection)
    options = ScheduleOptions()
    result = schedule_the_board(connection, options)
    seen: list[dict] = []

    def record_audit(**kwargs):
        seen.append(kwargs)

    apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
        record_audit=record_audit,
    )
    apply_schedule_to_board(
        scope=scope(),
        result=result,
        options=options,
        activities=list(rows(connection).values()),
        repository=SQLiteActivityMasterRepository(connection),
        authorization_policy=planner_policy(),
        auth_context=auth(frozenset({"planner"})),
        record_audit=record_audit,
        dry_run=True,
    )

    assert len(seen) == 1, "a dry run must not claim an applied change in the audit trail"
    assert seen[0]["action"] == "schedule.apply_to_board"
    assert seen[0]["detail"]["help_reference"].startswith("G57535-02 pp.598")
    assert seen[0]["detail"]["applied"] == 3
