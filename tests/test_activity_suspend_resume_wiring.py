"""PRO-004 wiring: an interruption of progress survives every layer the Status tab touches.

Help anchors (docs/reference/help/engineering-v26/pages.txt):
* Activity field dictionary, printed p.4 of 68 — Suspend Date / Resume Date, the actual-start
  precondition, the Task Dependent / Resource Dependent window, and "suspended at the beginning of the
  specified day".
* *Suspend or resume an activity's progress*, printed p.16 of 61 — the Status tab is where the two
  dates are entered, plus the same Note.
* Activity Details Status tab fields, printed p.64 of 79 — "Suspend: Enter the date on which the
  activity's progress stopped. Resume: Enter the date on which the suspended activity's progress
  resumed."
* *Manually Planning Future Period Assignments* FAQ, printed p.45 of 68 — "any work that is planned to
  occur during the suspend time is pushed out to the resume date".
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import sqlite3

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    ActivityPersistenceError,
    SQLiteActivityMasterRepository,
)
from construction_pm.activity_progress_history import (
    PROGRESS_TRACKED_FIELDS,
    diff_progress_fields,
    progress_field_value,
)
from construction_pm.authoritative_schedule_input_composer import (
    AuthoritativeScheduleInputComposer,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
from construction_pm.constraint_master_repository import SQLiteConstraintMasterRepository
from construction_pm.p6_resource_assignment_repository import (
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettings,
    SQLiteProjectScheduleSettingsRepository,
)
from construction_pm.relationship_master_repository import SQLiteRelationshipMasterRepository
from construction_pm.scheduling.activity import ActivityStatus, ActivityType
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.calendar_context import CalendarReference
from construction_pm.scheduling.calendar_system import CalendarSystem
from construction_pm.scheduling.activity_suspend_resume import (
    SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT,
    SUSPEND_DATE_REQUIRES_ACTUAL_START,
    SUSPEND_DATE_NOT_AFTER_ACTUAL_START,
    RESUME_DATE_NOT_AFTER_SUSPEND_DATE,
    RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH,
    RESUME_DATE_WITHOUT_SUSPEND_DATE,
    suspend_resume_violation,
)
from construction_pm.scheduling.calendar import WorkingCalendar
from construction_pm.scheduling.schedule_options import ScheduleOptions
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster

SCOPE = BackendScope("T-PRO004", "P-PRO004", 3)
ACTUAL_START = date(2026, 11, 2)
SUSPEND = date(2026, 11, 6)
RESUME = date(2026, 11, 9)


def _record(**overrides: object) -> ActivityMaster:
    fields: dict[str, object] = {
        "scope": SCOPE,
        "activity_id": "A-SUS",
        "duration_value": Decimal("5"),
        "duration_unit": DurationUnit.WORKING_DAY,
        "actual_start": ACTUAL_START,
        "record_revision": 3,
        "activity_type": ActivityType.TASK_DEPENDENT,
        "status": ActivityStatus.IN_PROGRESS,
        "name": "Erect structural steel",
    }
    fields.update(overrides)
    return ActivityMaster(**fields)  # type: ignore[arg-type]


def _store() -> tuple[sqlite3.Connection, SQLiteActivityMasterRepository]:
    connection = sqlite3.connect(":memory:")
    return connection, SQLiteActivityMasterRepository(connection)


def test_the_store_keeps_the_entry_and_the_rules_read_it_as_a_day() -> None:
    """Storage is verbatim, the day is a rule-level fact — the contract this repository serves.

    Help says the activity is suspended "at the beginning of the specified day", which is a statement
    about where the interruption falls in the schedule, not a licence to discard what the user typed.
    The pair therefore round-trips untouched here, exactly as ``ActivityMaster`` stores every other
    date, and the clock is dropped where the rule is computed: ``normalise_suspend_resume_day`` backs
    the comparisons inside ``suspend_resume_violation``, so a suspend timestamp later on the actual
    start's own day is still the same day Help counts and is refused for it.
    """
    _connection, repository = _store()
    stored = repository.save(
        _record(
            # A caller that hands over a timestamp gets that timestamp back, not a rewritten one.
            suspend_date=datetime(2026, 11, 6, 17, 30),
            resume_date=datetime(2026, 11, 9, 8, 0),
        )
    )
    assert stored.suspend_date == datetime(2026, 11, 6, 17, 30)
    assert stored.resume_date == datetime(2026, 11, 9, 8, 0)
    read_back = repository.get(SCOPE, "A-SUS")
    assert read_back is not None
    assert read_back.suspend_date == datetime(2026, 11, 6, 17, 30)
    assert read_back.resume_date == datetime(2026, 11, 9, 8, 0)

    # The same day is the same day whatever the clock says, and Help's precondition is stated of it.
    assert suspend_resume_violation(
        actual_start=ACTUAL_START,
        actual_finish=None,
        suspend_date=datetime(2026, 11, 2, 17, 30),
        resume_date=None,
    ) == SUSPEND_DATE_NOT_AFTER_ACTUAL_START
    assert suspend_resume_violation(
        actual_start=ACTUAL_START,
        actual_finish=None,
        suspend_date=datetime(2026, 11, 3, 0, 0),
        resume_date=None,
    ) is None

    cleared = repository.save(
        _record(record_revision=stored.record_revision, suspend_date=None, resume_date=None),
        expected_revision=stored.record_revision,
    )
    assert cleared.suspend_date is None
    assert cleared.resume_date is None
    assert cleared.record_revision == stored.record_revision + 1


def test_the_store_refuses_each_broken_pair_with_the_help_derived_code() -> None:
    _connection, repository = _store()
    cases = {
        # resume without suspend
        RESUME_DATE_WITHOUT_SUSPEND_DATE: {"suspend_date": None, "resume_date": RESUME},
        # "The activity must have an actual start date before you can enter a suspend date."
        SUSPEND_DATE_REQUIRES_ACTUAL_START: {
            "actual_start": None,
            "status": ActivityStatus.NOT_STARTED,
            "suspend_date": SUSPEND,
        },
        # the stop has to sit after the start it interrupts
        SUSPEND_DATE_NOT_AFTER_ACTUAL_START: {"suspend_date": ACTUAL_START},
        # resume comes after suspend
        RESUME_DATE_NOT_AFTER_SUSPEND_DATE: {"suspend_date": RESUME, "resume_date": SUSPEND},
        # a finished activity cannot resume after it finished
        RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH: {
            "suspend_date": SUSPEND,
            "actual_finish": date(2026, 11, 8),
            "resume_date": date(2026, 11, 9),
        },
        # "You can only enter suspend and resume dates on Task Dependent and Resource Dependent activities."
        SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT: {
            "activity_type": ActivityType.LEVEL_OF_EFFORT,
            "suspend_date": SUSPEND,
        },
    }
    for code, overrides in cases.items():
        with pytest.raises(ActivityPersistenceError, match=code):
            repository.save(_record(**overrides))


def test_a_recorded_stop_and_start_are_progress_events_like_any_other() -> None:
    # The Status tab documents the interruption as activity progress, so the append-only progress
    # history must carry it; nothing in this test writes a second history path.
    assert "suspend_date" in PROGRESS_TRACKED_FIELDS
    assert "resume_date" in PROGRESS_TRACKED_FIELDS
    before = _record()
    after = _record(suspend_date=SUSPEND, resume_date=RESUME)
    assert progress_field_value(after, "suspend_date") == "2026-11-06"
    assert progress_field_value(after, "resume_date") == "2026-11-09"
    assert progress_field_value(before, "suspend_date") is None
    changes = {change.field: (change.before, change.after) for change in diff_progress_fields(before, after)}
    assert changes == {
        "suspend_date": (None, "2026-11-06"),
        "resume_date": (None, "2026-11-09"),
    }


def _composer(connection: sqlite3.Connection) -> AuthoritativeScheduleInputComposer:
    SQLiteWBSMasterRepository(connection).save(
        WBSMaster(SCOPE, "W-ROOT", WBSParentKind.PROJECT, None, "1", "Project Root", 0)
    )
    calendar_repository = SQLiteCalendarMasterRepository(connection)
    calendar_snapshots = SQLiteCalendarSnapshotRepository(connection)
    project_calendar = CalendarMaster(
        scope=SCOPE,
        calendar_id="CAL-1",
        calendar_version="1",
        kind="working-day",
        name="Project Calendar",
    )
    calendar_repository.save(project_calendar)
    calendar_snapshots.save(project_calendar, WorkingCalendar())
    settings_repository = SQLiteProjectScheduleSettingsRepository(connection)
    settings_repository.save(
        ProjectScheduleSettings(
            scope=SCOPE,
            mode=AuthoritativeScheduleMode.DATE_BASED,
            project_calendar=CalendarReference(
                "CAL-1", "1", "working-day", CalendarSystem.GREGORIAN
            ),
            project_start=ACTUAL_START,
            schedule_options=ScheduleOptions(),
            project_leveling_priority=10,
        )
    )
    return AuthoritativeScheduleInputComposer(
        activity_repository=SQLiteActivityMasterRepository(connection),
        relationship_repository=SQLiteRelationshipMasterRepository(connection),
        constraint_repository=SQLiteConstraintMasterRepository(connection),
        calendar_repository=calendar_repository,
        calendar_assignment_repository=SQLiteCalendarAssignmentRepository(connection),
        calendar_snapshot_repository=calendar_snapshots,
        resource_assignment_repository=SQLiteP6ResourceAssignmentRepository(connection),
        resource_period_repository=SQLiteP6ResourceAssignmentPeriodRepository(connection),
        project_schedule_settings_repository=SQLiteProjectScheduleSettingsRepository(connection),
        wbs_repository=SQLiteWBSMasterRepository(connection),
    )


def test_the_composed_schedule_input_carries_the_interruption_into_the_shared_core() -> None:
    # The forward pass can only push work out of a suspend window if the persisted days reach the
    # scheduling model as days; a datetime here would fail composition outright.
    connection = sqlite3.connect(":memory:")
    composer = _composer(connection)
    SQLiteActivityMasterRepository(connection).save(
        _record(wbs_id="W-ROOT", suspend_date=SUSPEND, resume_date=RESUME)
    )
    composed = composer.compose(SCOPE, snapshot_id="SNAP-PRO004")
    activity = next(item for item in composed.activities if item.id == "A-SUS")
    assert activity.suspend_date == SUSPEND
    assert activity.resume_date == RESUME
    assert type(activity.suspend_date) is date
    assert type(activity.resume_date) is date


def test_the_activity_patch_accepts_the_days_and_reports_a_broken_pair_by_code() -> None:
    from test_p6_activity_master_http_routes import _app, _request
    from construction_pm.p6_wbs_master_api import P6_WBS_MASTER_API_VERSION

    app, _repository, _connection = _app()
    wbs_status, _root = _request(
        app,
        "POST",
        "/api/projects/p1/p6/wbs",
        {
            "contract_version": P6_WBS_MASTER_API_VERSION,
            "wbs_id": "W-ROOT",
            "parent_kind": "project",
            "parent_wbs_id": None,
            "code": "1",
            "name": "Project Root",
            "sequence_number": 0,
        },
    )
    assert wbs_status == "201 Created", wbs_status
    path = "/api/projects/p1/p6/activities"
    status, created = _request(
        app,
        "POST",
        path,
        {
            "contract_version": "p6-activity-master-api.v1",
            "activity_id": "A-SUS",
            "name": "Erect structural steel",
            "duration_value": "5",
            "duration_unit": "working-day",
            "wbs_id": "W-ROOT",
        },
    )
    assert status == "201 Created", status
    revision = created["activity"]["record_revision"]

    status, started = _request(
        app,
        "PATCH",
        f"{path}/A-SUS",
        {
            "contract_version": "p6-activity-master-api.v1",
            "expected_revision": revision,
            "actual_start": "2026-11-02",
            "status": "In Progress",
            "status_code": "Active",
        },
    )
    assert status == "200 OK", (status, started)
    revision = started["activity"]["record_revision"]
    assert started["activity"]["suspend_date"] is None
    assert started["activity"]["resume_date"] is None

    status, stopped = _request(
        app,
        "PATCH",
        f"{path}/A-SUS",
        {
            "contract_version": "p6-activity-master-api.v1",
            "expected_revision": revision,
            "suspend_date": "2026-11-06",
            "resume_date": "2026-11-09",
        },
    )
    assert status == "200 OK", (status, stopped)
    assert stopped["activity"]["suspend_date"] == "2026-11-06"
    assert stopped["activity"]["resume_date"] == "2026-11-09"
    revision = stopped["activity"]["record_revision"]

    # The same rule set the client pre-checks runs again on the server, and the code is what the pane
    # localises.
    status, rejected = _request(
        app,
        "PATCH",
        f"{path}/A-SUS",
        {
            "contract_version": "p6-activity-master-api.v1",
            "expected_revision": revision,
            "suspend_date": "2026-11-01",
        },
    )
    assert status == "400 Bad Request", (status, rejected)
    assert rejected["code"] == SUSPEND_DATE_NOT_AFTER_ACTUAL_START

    status, reread = _request(app, "GET", f"{path}/A-SUS")
    assert status == "200 OK"
    assert reread["activity"]["suspend_date"] == "2026-11-06"

    status, cleared = _request(
        app,
        "PATCH",
        f"{path}/A-SUS",
        {
            "contract_version": "p6-activity-master-api.v1",
            "expected_revision": revision,
            "suspend_date": None,
            "resume_date": None,
        },
    )
    assert status == "200 OK", (status, cleared)
    assert cleared["activity"]["suspend_date"] is None
    assert cleared["activity"]["resume_date"] is None


def test_an_archive_keeps_the_interruption_and_an_old_archive_still_restores() -> None:
    from construction_pm.backup_application import BackupService

    connection = sqlite3.connect(":memory:")
    repository = SQLiteActivityMasterRepository(connection)
    repository.save(_record(suspend_date=SUSPEND, resume_date=RESUME))
    service = BackupService(
        store=None,  # type: ignore[arg-type]
        activity_repository=repository,
        wbs_repository=None,
        relationship_repository=None,
        resource_api=None,  # type: ignore[arg-type]
        layout_repository=None,
        authorization_policy=None,  # type: ignore[arg-type]
        transaction_manager=None,
    )
    captured = service._capture_activities(SCOPE)[0]
    assert captured["suspend_date"] == "2026-11-06"
    assert captured["resume_date"] == "2026-11-09"
    decoded = service._decode_activity(SCOPE, captured)
    assert decoded.suspend_date == SUSPEND
    assert decoded.resume_date == RESUME

    # An archive written before this unit has neither key; restoring it must not invent a stop.
    legacy = {
        key: value
        for key, value in captured.items()
        if key not in {"suspend_date", "resume_date"}
    }
    restored = service._decode_activity(SCOPE, legacy)
    assert restored.suspend_date is None
    assert restored.resume_date is None


def test_an_ai_activity_update_does_not_clear_the_recorded_interruption() -> None:
    # The assistant's activity.update rebuilds the record field by field, so a writer that knows
    # nothing about the interruption days must still leave them standing.
    from construction_pm.ai_action_activity_tools import build_activity_update_runtime
    from construction_pm.ai_action_boundary import (
        AIActionPermissionGrant,
        UserConfiguredAIActionPermissionAdapter,
    )
    from construction_pm.ai_action_runtime import AIActionRuntimeContext
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager

    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    SQLiteWBSMasterRepository(connection).save(
        WBSMaster(SCOPE, "W-ROOT", WBSParentKind.PROJECT, None, "1", "Project Root", 0),
        expected_revision=0,
    )
    repository = SQLiteActivityMasterRepository(connection)
    stored = repository.save(_record(wbs_id="W-ROOT", suspend_date=SUSPEND, resume_date=RESUME))
    grants = (
        AIActionPermissionGrant(
            subject_id="user-1",
            tenant_id=SCOPE.tenant_id,
            project_id=SCOPE.project_id,
            project_revision_id=str(SCOPE.project_revision),
            resource_domain="activities",
            operation="update",
            tool_name="activity.update",
        ),
    )
    runtime = build_activity_update_runtime(
        activity_master_repository=repository,
        authorization_policy=default_project_policy(),
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    context = AIActionRuntimeContext(
        tenant_id=SCOPE.tenant_id,
        project_id=SCOPE.project_id,
        subject_id="user-1",
        project_revision_id=str(SCOPE.project_revision),
        roles=frozenset({"project_admin"}),
    )
    proposal = runtime.propose(
        context=context,
        tool_name="activity.update",
        payload={"activity_id": "A-SUS", "name": "Renamed by the assistant"},
    )
    runtime.decide(context, proposal.proposal.proposal_id, approved=True)
    executed = runtime.execute(context, proposal.proposal.proposal_id)
    assert executed.status == "executed"

    after = repository.get(SCOPE, "A-SUS")
    assert after is not None
    assert after.name == "Renamed by the assistant"
    assert after.suspend_date == stored.suspend_date == SUSPEND
    assert after.resume_date == stored.resume_date == RESUME
