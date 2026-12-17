"""SCH-005 end-to-end: a real leveled calculation writes a readable leveling log.

This is the witness for the whole chain, and it deliberately avoids stubs at the two
ends that matter:

* the leveling input comes from :func:`build_persisted_resource_leveling_input_resolver`,
  the same persisted resolver the deployment wires (resource assignments, resource
  calendars and capacities read out of SQLite);
* the calculation runs through the composed production WSGI app
  (:func:`build_project_lifecycle_wsgi_app`) answering
  ``POST /api/v1/schedule/query`` -- the only route that can produce a log, because a
  log is what a run did rather than something a client may assert.

Then the leveling-log family reads that same register over HTTP. If the seam ever stops
recording, the schedule query still succeeds and these assertions fail; that is the
regression this file exists to catch.

Help basis: G57535-02 Ch.6 index 301 (printed "Page 39 of 61", "record your leveling
results in a log file") and index 302 (printed "Page 40 of 61", assignments that fail
leveling are noted). The leveled outcome asserted below is the one
``tests/test_persisted_resource_leveling_resolver.py`` already pins: B moves off the
over-loaded first day, so the project finishes 2026-10-20.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_exception_repository import SQLiteCalendarExceptionRepository
from construction_pm.calendar_master_repository import CalendarMaster, SQLiteCalendarMasterRepository
from construction_pm.calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
from construction_pm.calendar_work_hours_repository import SQLiteCalendarWorkHourRepository
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.leveling_log import LEVELING_LOG_CONTRACT
from construction_pm.leveling_log_api import log_id_for
from construction_pm.p6_persisted_resource_leveling_resolver import (
    build_persisted_resource_leveling_input_resolver,
)
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentPeriodValue,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_read_api import P6ResourceReadAPI
from construction_pm.p6_resource_spread_repository import (
    P6ResourceSpreadApplicationService,
    SQLiteP6ResourceSpreadRepository,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
    build_persisted_context,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.scheduling.activity import Activity, ActivityLevelingPriority
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarReference, CalendarResolverRegistry
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.schedule_options import ScheduleOptions

PROJECT = "P-1"
TENANT = "T-1"
REVISION = 7
LL = f"/api/projects/{PROJECT}/p6/leveling-log"
NOW = datetime(2026, 10, 25, tzinfo=timezone.utc)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary(PROJECT, tenant_id, "Persisted Leveling Project", REVISION),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Persisted Leveling Project", REVISION)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class TransactionManager:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def transaction(self):
        yield


def _fixture(*, level_all_resources: bool = True):
    """The persisted leveling wiring from the resolver suite, plus an activity master.

    ``level_all_resources=False`` is the untouched case: a project whose Schedule Options
    do not ask for leveling, so the calculation runs and no log row can appear.
    """

    connection = sqlite3.connect(":memory:")
    scope = BackendScope(TENANT, PROJECT, REVISION)
    transaction_manager = TransactionManager(connection)
    assignment_repo = SQLiteP6ResourceAssignmentRepository(connection)
    period_repo = SQLiteP6ResourceAssignmentPeriodRepository(connection)
    spread_repo = SQLiteP6ResourceSpreadRepository(connection)
    read_api = P6ResourceReadAPI(
        P6ResourceAssignmentApplicationService(assignment_repo, transaction_manager),
        P6ResourceAssignmentPeriodApplicationService(period_repo, transaction_manager),
        P6ResourceSpreadApplicationService(spread_repo, transaction_manager),
        default_project_policy(),
    )
    calendar_masters = SQLiteCalendarMasterRepository(connection)
    calendar_snapshots = SQLiteCalendarSnapshotRepository(connection)
    calendar_exceptions = SQLiteCalendarExceptionRepository(connection)
    calendar_work_hours = SQLiteCalendarWorkHourRepository(connection)
    resource_calendar = CalendarMaster(
        scope=scope,
        calendar_id="RC-1",
        calendar_version="v1",
        kind="working-day",
        name="Resource Calendar",
        calendar_type="resource",
    )
    calendar_masters.save(resource_calendar)
    calendar_snapshots.save(
        resource_calendar, WorkingCalendar(working_weekdays=frozenset({0, 1, 2, 3, 4}))
    )
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    source = AuthoritativeScheduleInput(
        snapshot_id="S-LEVEL-WITNESS",
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=REVISION,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(
            Activity("A", 1, leveling_priority=ActivityLevelingPriority.HIGH),
            Activity("B", 1, leveling_priority=ActivityLevelingPriority.NORMAL),
        ),
        relationships=(),
        activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(level_all_resources=level_all_resources),
        project_start=date(2026, 10, 19),
    )
    context = CalculationContext(
        project_id=PROJECT,
        project_version=REVISION,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-test-v1",
        engine_version="engine-test-v1",
        timezone="UTC",
        calculation_timestamp="2026-10-25T00:00:00+00:00",
        input_snapshot_id=source.snapshot_id,
        tenant_id=TENANT,
    )
    snapshot = build_snapshot(source, context, NOW)
    for assignment_id, activity_id in (("AS-A", "A"), ("AS-B", "B")):
        assignment_repo.upsert(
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
        period_repo.upsert(
            P6ResourceAssignmentPeriodValue(
                scope=scope,
                assignment_id=assignment_id,
                activity_id=activity_id,
                resource_id="R-1",
                period_start="2026-10-19",
                units=Decimal("8"),
                cost=Decimal("0"),
            )
        )
    snapshots = SQLiteScheduleInputSnapshotRepository(connection)
    contexts = SQLiteCalculationContextRepository(connection)
    snapshots.save(snapshot)
    contexts.save(build_persisted_context(scope, context))
    connection.commit()
    return {
        "connection": connection,
        "snapshot": snapshot,
        "registry": registry,
        "read_api": read_api,
        "calendar_masters": calendar_masters,
        "calendar_snapshots": calendar_snapshots,
        "calendar_exceptions": calendar_exceptions,
        "calendar_work_hours": calendar_work_hours,
        "activity_master_repository": SQLiteActivityMasterRepository(connection),
        "snapshot_repository": snapshots,
        "calculation_context_repository": contexts,
    }


def _second_snapshot(fixture, *, project_start: date, snapshot_id: str = "S-LEVEL-WITNESS-2"):
    """Another persisted input in the same register, for the case that really differs.

    A leveling run is only re-logged when the calculation itself differs, so the second
    row in these tests comes from a second snapshot the app can be asked to evaluate --
    not from a different label on the same request.
    """

    connection: sqlite3.Connection = fixture["connection"]
    scope = BackendScope(TENANT, PROJECT, REVISION)
    source = AuthoritativeScheduleInput(
        snapshot_id=snapshot_id,
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=REVISION,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(
            Activity("A", 1, leveling_priority=ActivityLevelingPriority.HIGH),
            Activity("B", 1, leveling_priority=ActivityLevelingPriority.NORMAL),
        ),
        relationships=(),
        activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(level_all_resources=True),
        project_start=project_start,
    )
    context = CalculationContext(
        project_id=PROJECT,
        project_version=REVISION,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-test-v1",
        engine_version="engine-test-v1",
        timezone="UTC",
        calculation_timestamp="2026-10-26T00:00:00+00:00",
        input_snapshot_id=snapshot_id,
        tenant_id=TENANT,
    )
    snapshot = build_snapshot(source, context, NOW + timedelta(days=1))
    fixture["snapshot_repository"].save(snapshot)
    fixture["calculation_context_repository"].save(build_persisted_context(scope, context))
    connection.commit()
    return snapshot


def _app(fixture, *, roles=frozenset({"project_admin"})):
    session = AuthenticatedSession(
        "s1", "leveler", TENANT, roles, NOW + timedelta(hours=1)
    )
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    )
    audits: list[dict] = []

    class _Audit:
        def record(self, **kwargs):
            audits.append(kwargs)

    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle,
        snapshot_repository=fixture["snapshot_repository"],
        calendar_registry_factory=lambda: fixture["registry"],
        calculation_context_repository=fixture["calculation_context_repository"],
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        activity_master_repository=fixture["activity_master_repository"],
        resource_read_api=fixture["read_api"],
        resource_calendar_master_repository=fixture["calendar_masters"],
        resource_calendar_snapshot_repository=fixture["calendar_snapshots"],
        resource_calendar_exception_repository=fixture["calendar_exceptions"],
        resource_calendar_work_hours_repository=fixture["calendar_work_hours"],
        central_audit_recorder=_Audit(),
    )
    return app, audits


def _call(app, method: str, path: str, *, body: dict | None = None, query: str = ""):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_COOKIE": "cp_session=s1",
        "wsgi.input": BytesIO(payload),
    }
    if payload:
        environ["CONTENT_TYPE"] = "application/json"
    status: list[str] = []
    chunks = list(app(environ, lambda value, headers: status.append(value)))
    return status[0], json.loads(b"".join(chunks))


def _schedule_query(fixture, query_id: str) -> dict:
    return {
        "contract_version": "schedule-query.v1",
        "query_id": query_id,
        "scope": {"tenant_id": TENANT, "project_id": PROJECT, "project_revision": REVISION},
        "requested_by": "leveler",
        "query_text": "level the persisted resource assignments",
        "kind": "fact",
        "language": "en",
        "constraints": {"snapshot_id": fixture["snapshot"].snapshot_id},
    }


# ---------------------------------------------------------------- the witness


def test_a_leveled_calculation_through_the_production_app_records_its_log():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, payload = _call(app, "POST", "/api/v1/schedule/query", body=_schedule_query(fixture, "W-1"))
        assert status == "200 OK", payload
        # The leveled result the persisted resolver is known for: B leaves the
        # over-loaded first day, so the project finishes one working day later.
        assert payload["data"]["project_finish"] == "2026-10-20"
        run_identity = payload["data"]["calculation_run_identity"]
        assert len(run_identity) == 64

        status, listing = _call(app, "GET", LL)
        assert status == "200 OK", listing
        assert listing["contract_version"] == LEVELING_LOG_CONTRACT
        assert listing["kind"] == "leveling_log_list"
        assert [entry["verdict"] for entry in listing["logs"]] == ["feasible"]
        assert listing["logs"][0]["calculation_run_identity"] == run_identity
        assert listing["logs"][0]["conflict_count"] == 1
        assert listing["logs"][0]["moved_activity_count"] == 2

        status, document = _call(app, "GET", f"{LL}/{listing['logs'][0]['log_id']}")
        assert status == "200 OK", document
        moves = {item["activity_id"]: item for item in document["log"]["moves"]}
        assert sorted(moves) == ["A", "B"]
        assert moves["A"]["direction"] == "forward"
        assert moves["A"]["new_start"] == "2026-10-20"
        assert moves["A"]["shift_working_days"] == 1
        # The lower-priority activity was advanced by the backward pass, which the log
        # records with the engine's own negative offset.
        assert moves["B"]["direction"] == "backward"
        assert moves["B"]["shift_working_days"] == -1
        assert moves["B"]["advanced_days"] == 1
        # The conflict the run was given is the day both activities demanded 8+8 units
        # against 8 units of persisted capacity, counted by the engine itself.
        assert [
            (item["resource_id"], item["period"], item["demand"], item["base_capacity"])
            for item in document["log"]["conflicts"]
        ] == [("R-1", "2026-10-19", "16", "8")]
        assert document["log"]["options"]["level_all_resources"] is True
        assert document["log"]["options"]["source_project_id"] == PROJECT
        assert document["log"]["run"]["snapshot_id"] == "S-LEVEL-WITNESS"
        assert document["log"]["deferred"] == []
        # The dates in the log are the dates the calculation returned.
        assert {
            activity_id: activity["start"]
            for activity_id, activity in payload["data"]["activities"].items()
        } == {"A": "2026-10-20", "B": "2026-10-19"}

        assert [
            event["action"] for event in audits if event["entity_kind"] == "leveling_log"
        ] == ["leveling_log.recorded"]
        assert audits[-1]["detail"]["conflict_count"] == 1
    finally:
        fixture["connection"].close()


def test_the_log_of_the_calculation_on_screen_is_reachable_by_its_run_identity():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, payload = _call(app, "POST", "/api/v1/schedule/query", body=_schedule_query(fixture, "W-2"))
        assert status == "200 OK", payload
        run_identity = payload["data"]["calculation_run_identity"]

        status, document = _call(app, "GET", f"{LL}/by-run/{run_identity}")
        assert status == "200 OK", document
        assert document["kind"] == "leveling_log_document"
        assert document["log"]["run"]["calculation_run_identity"] == run_identity
        assert document["summary"]["verdict"] == "feasible"
        assert document["log"]["log_id"] == log_id_for(
            tenant_id=TENANT, project_id=PROJECT, calculation_run_identity=run_identity
        )

        # The window's export is the log file of index 301: the document plus a content
        # hash, and none of the scope columns that would identify this tenant.
        log_id = document["log"]["log_id"]
        status, exported = _call(app, "GET", f"{LL}/{log_id}/export")
        assert status == "200 OK", exported
        assert exported["format"] == "cubi-leveling-log.v1"
        assert len(exported["content_sha256"]) == 64
        assert exported["log"]["log_id"] == log_id
        assert "tenant_id" not in json.dumps(exported)
        assert "logged_by" not in json.dumps(exported)
    finally:
        fixture["connection"].close()


def test_rerunning_the_same_calculation_replays_one_row_rerunning_after_data_changes_adds_one():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        first_status, first = _call(app, "POST", "/api/v1/schedule/query", body=_schedule_query(fixture, "W-3"))
        assert first_status == "200 OK", first
        run_identity = first["data"]["calculation_run_identity"]

        # Same snapshot, same context, same inputs: the read model legitimately
        # re-evaluates, and the register stays one row.
        again_status, again = _call(app, "POST", "/api/v1/schedule/query", body=_schedule_query(fixture, "W-3"))
        assert again_status == "200 OK", again
        assert again["data"]["calculation_run_identity"] == run_identity
        status, listing = _call(app, "GET", LL)
        assert status == "200 OK"
        assert len(listing["logs"]) == 1
        assert [
            event["action"] for event in audits if event["entity_kind"] == "leveling_log"
        ] == ["leveling_log.recorded"]

        # A second calculation whose inputs differ gets its own row: the log is a
        # history of runs, and the newest one is what the window shows first.
        other = _second_snapshot(fixture, project_start=date(2026, 10, 26))
        status, payload = _call(
            app,
            "POST",
            "/api/v1/schedule/query",
            body=_schedule_query({"snapshot": other}, "W-3-B"),
        )
        assert status == "200 OK", payload
        assert payload["data"]["calculation_run_identity"] != run_identity
        assert payload["data"]["project_finish"] == "2026-10-27"
        status, listing = _call(app, "GET", LL)
        assert [entry["verdict"] for entry in listing["logs"]] == ["feasible", "feasible"]
        assert {entry["calculation_run_identity"] for entry in listing["logs"]} == {
            run_identity,
            payload["data"]["calculation_run_identity"],
        }
    finally:
        fixture["connection"].close()


def test_an_unleveled_calculation_records_nothing_and_a_log_cannot_be_written_by_hand():
    """No Level Resources request, no row: the register is not a schedule history.

    The write half of this test is the one the product has to guarantee: every client
    method in the namespace is refused, whoever the caller is and whatever they send.
    """

    unleveled = _fixture(level_all_resources=False)
    fixture = unleveled
    app, audits = _app(fixture)
    try:
        plain = _schedule_query(unleveled, "W-4")
        status, payload = _call(app, "POST", "/api/v1/schedule/query", body=plain)
        assert status == "200 OK", payload
        status, listing = _call(app, "GET", LL)
        assert status == "200 OK"
        # Without the Level Resources command there is no leveling result to log.
        assert listing["logs"] == []
        assert [event for event in audits if event["entity_kind"] == "leveling_log"] == []

        # No route accepts a hand-authored verdict, whatever the caller's role.
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            status, refused = _call(
                app, method, LL if method == "POST" else f"{LL}/ll-{'a' * 16}", body={}
            )
            assert status in {"403 Forbidden", "409 Conflict"}, (method, refused)
            assert refused["code"] in {
                "LEVELING_LOG_IMMUTABLE",
                "LEVELING_LOG_WRITE_NOT_AUTHORIZED",
                "PRIVILEGE_DENIED",
            }, (method, refused)
        status, listing = _call(app, "GET", LL)
        assert listing["logs"] == []
    finally:
        fixture["connection"].close()


def test_the_window_can_filter_the_history_by_the_verdict_it_is_asked_about():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, payload = _call(app, "POST", "/api/v1/schedule/query", body=_schedule_query(fixture, "W-5"))
        assert status == "200 OK", payload
        status, over = _call(app, "GET", LL, query="verdict=over-allocated")
        assert status == "200 OK", over
        assert over["logs"] == []
        status, feasible = _call(app, "GET", LL, query="verdict=feasible&limit=1")
        assert status == "200 OK", feasible
        assert len(feasible["logs"]) == 1
        status, bad = _call(app, "GET", LL, query="limit=9999")
        assert (bad["code"], bad["message_key"]) == (
            "LEVELING_LOG_LIMIT",
            "error.leveling_log.limit",
        )
        status, catalogue = _call(app, "GET", f"{LL}/catalogue")
        assert status == "200 OK", catalogue
        assert catalogue["client_writable"] is False
        assert catalogue["verdicts"] == ["feasible", "over-allocated", "no-capacity-data"]
        assert catalogue["deferred_reasons"] == [
            "float-limit",
            "resource-selection",
            "no-accepted-shift",
            "assignment-placement-failed",
        ]
        assert catalogue["help_basis"]["log_to_file"] == {
            "page_index": 301,
            "printed": "Page 39 of 61",
        }
        assert catalogue["help_basis"]["failed_assignments_noted"] == {
            "page_index": 302,
            "printed": "Page 40 of 61",
        }
    finally:
        fixture["connection"].close()


def test_a_broken_register_costs_a_row_never_a_schedule_request():
    """The observer is allowed to fail silently, and only in one direction.

    The leveling log is evidence *about* a calculation, so a register that cannot be
    written has to cost the row and nothing else: the same leveled query still answers
    with the same dates. The read side keeps reporting the breakage (it has no other
    honest answer), which is what the second half of this test shows.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, payload = _call(app, "POST", "/api/v1/schedule/query", body=_schedule_query(fixture, "W-6"))
        assert status == "200 OK", payload
        assert payload["data"]["project_finish"] == "2026-10-20"

        # Drop the table the sink writes to: the calculation must not notice.
        fixture["connection"].execute("DROP TABLE leveling_logs")
        fixture["connection"].commit()
        status, payload = _call(app, "POST", "/api/v1/schedule/query", body=_schedule_query(fixture, "W-7"))
        assert status == "200 OK", payload
        assert payload["data"]["project_finish"] == "2026-10-20"

        # A register that is gone is reported as broken rather than answered with an
        # empty history, which would read as "this project never leveled". The
        # dependency-free WSGI seam lets that surface to the server as a 500.
        with pytest.raises(sqlite3.OperationalError):
            _call(app, "GET", LL)
    finally:
        fixture["connection"].close()
