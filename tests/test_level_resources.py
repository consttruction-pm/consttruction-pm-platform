"""CB-16 Tools > Level Resources: the catalogue contract and the dialog's run path.

The catalogue (``GET /api/projects/<id>/p6/level-resources``, contract
``p6-level-resources.v1``) is what the Level Resources dialog opens with. The
dialog's Run is not a second scheduler: it persists the dialog's options through
the settings contract, publishes the snapshot and executes Schedule Query, the
one route that owns leveling and writes the immutable leveling log. So this file
pins two things over the composed production WSGI app:

* the catalogue reports the stored (or engine-default) leveling slice, the
  project's resources, and the thirteen Help priority rows annotated with
  ``engine_applied``;
* a run driven exactly the way the dialog drives it -- settings CAS, snapshot
  publication, schedule query, leveling-log read-back -- levels over persisted
  facts and leaves a readable register, and the workspace read stays a read
  while leveling is enabled (the workspace read executes the newest snapshot
  through the same provider, so a leveled snapshot must never turn a read into
  a 400).

Fixture: the production composition over SQLite with every persisted boundary
the resolver needs (assignments, periods, spreads, calendars, activity master),
mirroring tests/test_authoritative_schedule_snapshot_composer.py.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.authoritative_schedule_input_composer import (
    AuthoritativeScheduleInputComposer,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.calendar_exception_repository import SQLiteCalendarExceptionRepository
from construction_pm.calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
from construction_pm.calendar_work_hours_repository import SQLiteCalendarWorkHourRepository
from construction_pm.constraint_master_repository import SQLiteConstraintMasterRepository
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.level_resources import (
    LEVEL_RESOURCES_CONTRACT,
    HELP_LEVELING_PRIORITIES,
)
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentPeriodValue,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_api import P6ResourceAPI
from construction_pm.p6_resource_master_repository import P6Resource, SQLiteP6ResourceRepository
from construction_pm.p6_resource_read_api import P6ResourceReadAPI
from construction_pm.p6_resource_spread_repository import (
    P6ResourceSpreadApplicationService,
    SQLiteP6ResourceSpreadRepository,
)
from construction_pm.p6_schedule_snapshot_publication_api import (
    P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION,
    P6ScheduleSnapshotPublicationAPI,
)
from construction_pm.project_schedule_settings_repository import (
    SQLiteProjectScheduleSettingsRepository,
    _schedule_options_payload,
)
from construction_pm.relationship_master_repository import SQLiteRelationshipMasterRepository
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.schedule_snapshot_publisher import AuthoritativeScheduleSnapshotPublisher
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.scheduling.calendar_system import CalendarSystem
from construction_pm.scheduling.schedule_options import (
    PriorityListItem,
    PrioritySortOrder,
    ScheduleOptions,
)
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster

PROJECT = "p1"
TENANT = "t1"
REVISION = 2
NOW = datetime(2026, 10, 22, 12, 0, tzinfo=timezone.utc)
CATALOGUE = f"/api/projects/{PROJECT}/p6/level-resources"


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def __init__(self) -> None:
        self.defaults_events = []

    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary(PROJECT, tenant_id, "CB-16 Level Resources", REVISION),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "CB-16 Level Resources", REVISION)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, REVISION)

    def record_defaults_application_for_user(self, *args, **kwargs):
        self.defaults_events.append(kwargs)
        return None


def _fixture():
    connection = sqlite3.connect(":memory:")
    scope = BackendScope(TENANT, PROJECT, REVISION)
    policy = default_project_policy()
    session = AuthenticatedSession(
        "s1", "u1", TENANT, frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(Sessions(session), Projects(), policy)
    )

    activity_repo = SQLiteActivityMasterRepository(connection)
    wbs_repo = SQLiteWBSMasterRepository(connection)
    wbs_repo.save(WBSMaster(scope, "W-ROOT", WBSParentKind.PROJECT, None, "1", "Project Root", 0))
    relationship_repo = SQLiteRelationshipMasterRepository(connection)
    constraint_repo = SQLiteConstraintMasterRepository(connection)
    calendar_repo = SQLiteCalendarMasterRepository(connection)
    calendar_assignments = SQLiteCalendarAssignmentRepository(connection)
    calendar_snapshots = SQLiteCalendarSnapshotRepository(connection)
    calendar_exceptions = SQLiteCalendarExceptionRepository(connection)
    calendar_work_hours = SQLiteCalendarWorkHourRepository(connection)
    resource_assignments = SQLiteP6ResourceAssignmentRepository(connection)
    resource_periods = SQLiteP6ResourceAssignmentPeriodRepository(connection)
    resource_spreads = SQLiteP6ResourceSpreadRepository(connection)
    resource_read_api = P6ResourceReadAPI(
        P6ResourceAssignmentApplicationService(resource_assignments, SQLiteTransactionManager(connection)),
        P6ResourceAssignmentPeriodApplicationService(resource_periods, SQLiteTransactionManager(connection)),
        P6ResourceSpreadApplicationService(resource_spreads, SQLiteTransactionManager(connection)),
        policy,
    )
    resource_repo = SQLiteP6ResourceRepository(connection)
    resource_repo.save(
        P6Resource(
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision=REVISION,
            resource_id="R-1",
            name="Crew A",
            calendar_id="RC-1",
        )
    )
    resource_api = P6ResourceAPI(resource_repo, policy, calendar_repo)

    project_calendar = CalendarMaster(
        scope=scope, calendar_id="CAL-1", calendar_version="1",
        kind="working-day", name="Project Calendar",
    )
    calendar_repo.save(project_calendar)
    calendar_snapshots.save(project_calendar, WorkingCalendar())
    resource_calendar = CalendarMaster(
        scope=scope, calendar_id="RC-1", calendar_version="v1",
        kind="working-day", name="Resource Calendar", calendar_type="resource",
    )
    calendar_repo.save(resource_calendar)
    calendar_snapshots.save(resource_calendar, WorkingCalendar())

    settings_repo = SQLiteProjectScheduleSettingsRepository(connection)
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(connection)
    context_repo = SQLiteCalculationContextRepository(connection)

    composer = AuthoritativeScheduleInputComposer(
        activity_repository=activity_repo,
        relationship_repository=relationship_repo,
        constraint_repository=constraint_repo,
        calendar_repository=calendar_repo,
        calendar_assignment_repository=calendar_assignments,
        calendar_snapshot_repository=calendar_snapshots,
        resource_assignment_repository=resource_assignments,
        resource_period_repository=resource_periods,
        project_schedule_settings_repository=settings_repo,
        wbs_repository=wbs_repo,
    )
    publisher = AuthoritativeScheduleSnapshotPublisher(
        composer=composer,
        snapshot_repository=snapshot_repo,
        calculation_context_repository=context_repo,
        transaction_manager=SQLiteTransactionManager(connection),
        rules_version="rules-test-v1",
        engine_version="engine-test-v1",
        clock=lambda: NOW,
        snapshot_id_factory=lambda: "SNAP-CB16-1",
    )
    snapshot_api = P6ScheduleSnapshotPublicationAPI(publisher, policy, settings_repo, calendar_repo)

    registry = CalendarResolverRegistry(
        day_resolvers={
            "CAL-1@1": WorkingTimeResolver(WorkingCalendar()),
            "RC-1@v1": WorkingTimeResolver(WorkingCalendar()),
        }
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle,
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=policy,
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        activity_master_repository=activity_repo,
        wbs_master_repository=wbs_repo,
        relationship_master_repository=relationship_repo,
        schedule_snapshot_publication_api=snapshot_api,
        resource_read_api=resource_read_api,
        resource_calendar_master_repository=calendar_repo,
        resource_calendar_snapshot_repository=calendar_snapshots,
        resource_calendar_exception_repository=calendar_exceptions,
        resource_calendar_work_hours_repository=calendar_work_hours,
        p6_resource_api=resource_api,
    )
    connection.commit()
    return {
        "app": app,
        "connection": connection,
        "scope": scope,
        "resource_assignments": resource_assignments,
        "resource_periods": resource_periods,
        "snapshot_repo": snapshot_repo,
    }


def _call(app, method: str, path: str, *, body: dict | None = None, headers=None):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_COOKIE": "cp_session=s1",
        "wsgi.input": BytesIO(payload),
    }
    if payload:
        environ["CONTENT_TYPE"] = "application/json"
    for key, value in (headers or {}).items():
        environ[key] = value
    status: list[str] = []
    chunks = list(app(environ, lambda value, _headers: status.append(value)))
    return status[0], json.loads(b"".join(chunks))


def _save_settings(
    app,
    *,
    options: ScheduleOptions,
    project_start: date = date(2026, 10, 20),
    expected_revision: int = 0,
) -> tuple[str, dict]:
    payload = {
        "contract_version": P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION,
        "expected_record_revision": expected_revision,
        "mode": "DATE_BASED",
        "project_calendar_id": "CAL-1",
        "project_calendar_version": "1",
        "project_calendar_system": CalendarSystem.GREGORIAN.value,
        "project_start": project_start.isoformat(),
        "project_finish": None,
        "schedule_options": _schedule_options_payload(options),
        "project_leveling_priority": 10,
    }
    return _call(app, "POST", f"/api/projects/{PROJECT}/p6/schedule/settings", body=payload)


def _publish(app) -> tuple[str, dict]:
    return _call(
        app,
        "POST",
        f"/api/projects/{PROJECT}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
    )


def _create_two_competing_activities(app) -> None:
    for activity_id, name, priority in (
        ("A-1", "High priority task", "High"),
        ("B-1", "Normal priority task", "Normal"),
    ):
        status, result = _call(
            app,
            "POST",
            f"/api/projects/{PROJECT}/p6/activities",
            body={
                "contract_version": "p6-activity-master-api.v1",
                "activity_id": activity_id,
                "name": name,
                "duration_value": "1",
                "duration_unit": DurationUnit.WORKING_DAY.value,
                "percent_complete_type": "DURATION",
                "activity_type": "Task Dependent",
                "status": "Not Started",
                "status_code": "Planned",
                "leveling_priority": priority,
                "original_duration": 1,
                "wbs_id": "W-ROOT",
            },
        )
        assert status == "201 Created"
        assert result["activity"]["activity_id"] == activity_id


def _seed_competing_assignments(fixture) -> None:
    scope = fixture["scope"]
    for assignment_id, activity_id in (("AS-A", "A-1"), ("AS-B", "B-1")):
        fixture["resource_assignments"].upsert(
            P6ResourceAssignment(
                scope=scope,
                assignment_id=assignment_id,
                activity_id=activity_id,
                resource_id="R-1",
                units=Decimal("8"),
                calendar_id="RC-1",
                calendar_version="v1",
            )
        )
        fixture["resource_periods"].upsert(
            P6ResourceAssignmentPeriodValue(
                scope=scope,
                assignment_id=assignment_id,
                activity_id=activity_id,
                resource_id="R-1",
                period_start="2026-10-20",
                units=Decimal("8"),
                cost=Decimal("0"),
            )
        )
    fixture["connection"].commit()


def _schedule_query(app, snapshot_id: str, query_id: str = "Q-CB16-1") -> tuple[str, dict]:
    return _call(
        app,
        "POST",
        "/api/v1/schedule/query",
        body={
            "contract_version": "schedule-query.v1",
            "query_id": query_id,
            "scope": {
                "tenant_id": TENANT,
                "project_id": PROJECT,
                "project_revision": REVISION,
            },
            "requested_by": "u1",
            "query_text": "level persisted resource assignments",
            "kind": "fact",
            "language": "en",
            "constraints": {"snapshot_id": snapshot_id},
        },
    )


def test_catalogue_without_stored_settings_reports_engine_defaults():
    fixture = _fixture()
    status, catalogue = _call(fixture["app"], "GET", CATALOGUE)
    assert status == "200 OK"
    assert catalogue["contract_version"] == LEVEL_RESOURCES_CONTRACT
    assert catalogue["kind"] == "level_resources_catalogue"
    assert catalogue["scope"] == {
        "tenant_id": TENANT, "project_id": PROJECT, "project_revision": REVISION,
    }
    assert catalogue["options_source"] == "defaults"
    assert catalogue["record_revision"] is None
    assert catalogue["project_leveling_priority"] is None
    # The engine's own defaults, read from the ScheduleOptions dataclass the
    # settings contract stores: leveling off, preservation off, no lists. (The
    # deeper ResourceLevelingOptions dataclass defaults preservation to True,
    # but the dialog chain reads what the settings contract stores, and that
    # field's stored default is False.)
    assert catalogue["options"]["preserve_scheduled_early_and_late_dates"] is False
    assert catalogue["options"]["level_all_resources"] is False
    assert catalogue["options"]["level_within_float"] is False
    assert catalogue["options"]["resource_list"] is None
    assert catalogue["options"]["priority_list"] is None
    assert [row["resource_id"] for row in catalogue["resources"]] == ["R-1"]
    assert catalogue["resources"][0]["name"] == "Crew A"
    # Help G57535-02 Ch.6 printed p.37: the thirteen-row Leveling Priorities
    # table, eight of which the persisted engine applies today.
    assert len(catalogue["leveling_priorities"]) == len(HELP_LEVELING_PRIORITIES) == 13
    assert [row["help_name"] for row in catalogue["leveling_priorities"]][:3] == [
        "Activity ID", "Activity Priority", "Early Finish",
    ]
    applied = [row["option_value"] for row in catalogue["leveling_priorities"] if row["engine_applied"]]
    not_applied = [row["option_value"] for row in catalogue["leveling_priorities"] if not row["engine_applied"]]
    assert applied == [
        "activity_id", "activity_priority", "early_finish", "early_start",
        "free_float", "late_finish", "late_start", "total_float",
    ]
    assert not_applied == [
        "original_or_planned_duration", "planned_finish", "project_planned_start",
        "project_priority", "remaining_duration",
    ]
    assert catalogue["sort_orders"] == ["ascending", "descending"]
    assert catalogue["leveling_log_base_path"] == f"/api/projects/{PROJECT}/p6/leveling-log"
    fixture["connection"].close()


def test_catalogue_reads_stored_leveling_settings_and_annotates_the_priority_rows():
    fixture = _fixture()
    app = fixture["app"]
    options = ScheduleOptions(
        data_date=date(2026, 10, 20),
        level_all_resources=False,
        resource_list=("R-1",),
        priority_list=(
            PriorityListItem(field_name="total_float", sort_order=PrioritySortOrder.DESCENDING),
            PriorityListItem(field_name="remaining_duration"),
        ),
    )
    status, saved = _save_settings(app, options=options)
    assert status == "201 Created"

    status, catalogue = _call(app, "GET", CATALOGUE)
    assert status == "200 OK"
    assert catalogue["options_source"] == "stored"
    assert catalogue["record_revision"] == 1
    assert catalogue["project_leveling_priority"] == 10
    assert catalogue["options"]["level_all_resources"] is False
    assert catalogue["options"]["resource_list"] == ["R-1"]
    # The stored rows keep their saved form and gain engine_applied: the field
    # the engine sorts by is marked, the one it cannot apply is marked too.
    assert catalogue["stored_priority_list"] == [
        {"field_name": "total_float", "sort_order": "DESCENDING", "engine_applied": True},
        {"field_name": "remaining_duration", "sort_order": "ASCENDING", "engine_applied": False},
    ]
    fixture["connection"].close()


def test_catalogue_route_is_read_only():
    fixture = _fixture()
    app = fixture["app"]
    status, error = _call(app, "POST", CATALOGUE, body={})
    assert status == "405 Method Not Allowed"
    assert error["code"] == "LEVEL_RESOURCES_METHOD_NOT_ALLOWED"
    status, error = _call(app, "GET", f"{CATALOGUE}/extra")
    assert status == "405 Method Not Allowed"
    assert error["code"] == "LEVEL_RESOURCES_METHOD_NOT_ALLOWED"
    fixture["connection"].close()


def test_a_leveled_run_records_its_log_and_the_catalogue_stays_the_dialogs_opening_state():
    fixture = _fixture()
    app = fixture["app"]
    _create_two_competing_activities(app)
    _seed_competing_assignments(fixture)

    options = ScheduleOptions(data_date=date(2026, 10, 20), level_all_resources=True)
    status, _ = _save_settings(app, options=options)
    assert status == "201 Created"
    status, published = _publish(app)
    assert status == "201 Created"

    status, query_result = _schedule_query(app, published["snapshot_id"])
    assert status == "200 OK"
    assert query_result["data"]["activity_count"] == 2
    run_identity = query_result["data"]["calculation_run_identity"]
    assert run_identity

    status, catalogue = _call(app, "GET", CATALOGUE)
    assert status == "200 OK"
    assert catalogue["options_source"] == "stored"
    assert catalogue["options"]["level_all_resources"] is True

    status, listing = _call(app, "GET", f"/api/projects/{PROJECT}/p6/leveling-log")
    assert status == "200 OK"
    assert len(listing["logs"]) >= 1
    # The run on screen is the row in the register: same calculation run
    # identity, feasible verdict, the over-loaded day recorded as a conflict.
    entry = next(
        item for item in listing["logs"] if item["calculation_run_identity"] == run_identity
    )
    assert entry["verdict"] == "feasible"
    assert entry["conflict_count"] >= 1
    assert entry["moved_activity_count"] >= 1

    status, document = _call(
        app, "GET", f"/api/projects/{PROJECT}/p6/leveling-log/by-run/{run_identity}"
    )
    assert status == "200 OK"
    moves = document["log"]["moves"]
    assert moves
    assert any(move["activity_id"] == "B-1" for move in moves)
    fixture["connection"].close()


def test_workspace_read_with_leveling_enabled_stays_a_read():
    fixture = _fixture()
    app = fixture["app"]
    _create_two_competing_activities(app)
    _seed_competing_assignments(fixture)
    options = ScheduleOptions(data_date=date(2026, 10, 20), level_all_resources=True)
    assert _save_settings(app, options=options)[0] == "201 Created"
    status, published = _publish(app)
    assert status == "201 Created"

    headers = {
        "HTTP_X_TENANT_ID": TENANT,
        "HTTP_X_PROJECT_ID": PROJECT,
        "HTTP_X_PROJECT_REVISION": str(REVISION),
    }
    # The workspace read executes the newest snapshot through the same provider
    # Schedule Query uses; with leveling enabled it must stay a 200 read, not a
    # 400 validation. (This composition wires the v2 read; the legacy v1 route
    # is 404 by design when backend_p0 is not wired.)
    status, read = _call(app, "GET", "/api/v2/workspace/control-room/read", headers=headers)
    assert status == "200 OK"
    assert read.get("contract_version")
    fixture["connection"].close()
