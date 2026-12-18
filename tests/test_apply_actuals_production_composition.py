"""PRO-002 end-to-end: Apply Actuals over the *composed* production application.

No stub stands in for the part that matters. The five stores the family reads and writes
are the real SQLite repositories over one shared connection -- project schedule settings (the
data date), the Activity Master rows, financial periods, per-period activity actuals and
resource assignments -- and the HTTP target is the application
:func:`construction_pm.http.production_composition.build_project_lifecycle_wsgi_app`
returns, mounted additively the way the deployment mounts it. So a pass means:

* pressing Apply moves the project's data date, rewrites exactly the activity rows the plan
  promised, and banks one immutable receipt, in one transaction;
* the register answers with the receipt it was given, verified against its own hash on read;
* a period already applied stays applied, and a later window keeps the progress an earlier
  run recorded instead of un-counting it;
* a receipt the register refuses rolls the whole write back, date included;
* a project whose stores are absent gets no mount at all, so the namespace answers with the
  lifecycle router's 404 rather than a plan nobody can apply.

Help basis (G57535-02 Ch.6, committed text): the dialog updates "all activities and
resource assignments for the periods between the current data date and the new data date"
(index 278, printed "Page 16 of 61"); the one switch decides whether remaining duration is
recomputed for Fixed Units / Fixed Units/Time only or for every activity (index 279, printed
"Page 17 of 61"); each project keeps its own data date (index 510, printed "Page 7 of 18").
Privilege basis: Admin > Project > "Apply Actuals option", committed chunk 489 (footer
"Page 35 of 49").

These tests are also what found two defects the unit suites could not see: ``timedelta`` was
never imported in ``apply_actuals`` (any row the run started raised ``NameError``), and
``validate_request`` refused the ISO date text a JSON body can only contain. Both are pinned
below, at the seam where the dialog actually talks to the service.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.apply_actuals import (
    BASIS_ASSIGNMENT_UNITS,
    BASIS_ELAPSED_WORKING_DAYS,
    BASIS_NO_PROGRESS,
    FORMULA_DURATION_ELAPSED,
    FORMULA_RATIO_OF_DURATION,
    FORMULA_UNITS_OVER_RATE,
    LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN,
    LIMITATION_PERCENT_COMPLETE_LEFT,
    LIMITATION_UNITS_RATE_MISSING,
    content_sha256,
)
from construction_pm.apply_actuals_api import ApplyActualsService
from construction_pm.apply_actuals_persistence import (
    ApplyActualsPersistenceError,
    SQLiteApplyActualsRunStore,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.production_composition import (
    _build_apply_actuals_routes,
    build_project_lifecycle_wsgi_app,
)
from construction_pm.p6_activity_period_actual_repository import (
    P6ActivityPeriodActual,
    SQLiteP6ActivityPeriodActualRepository,
)
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    SQLiteP6FinancialPeriodRepository,
)
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.privilege_gates import PRIVILEGE_DENIED, GateDecision
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettings,
    SQLiteProjectScheduleSettingsRepository,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatus,
    ActivityStatusCode,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarReference, CalendarResolverRegistry
from construction_pm.scheduling.schedule_options import ScheduleOptions
from construction_pm.scheduling.time_duration import DurationUnit

PROJECT = "P-1"
TENANT = "T-1"
REVISION = 7
AA = f"/api/projects/{PROJECT}/p6/apply-actuals"
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
SCOPE = BackendScope(TENANT, PROJECT, REVISION)

# 2026-11-02 through 2026-11-30 on the default Monday-to-Friday calendar: 21 working days
# counted inclusively, which is CalendarDayCounter.count's own measured answer.
A2_ELAPSED_DAYS = 21


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary(PROJECT, tenant_id, "Apply Actuals Witness", REVISION),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Apply Actuals Witness", REVISION)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class Clock:
    """A clock that moves one second per reading, unless pinned.

    A receipt's identity is derived from the request instant, so two runs of the same
    project need two instants -- except in the test that pins the clock to prove what a
    colliding identity does to the transaction.
    """

    def __init__(self, *, pinned: bool = False) -> None:
        self.pinned = pinned
        self.ticks = 0

    def now(self) -> datetime:
        if self.pinned:
            return NOW
        self.ticks += 1
        return NOW + timedelta(seconds=self.ticks)


def _activity(
    activity_id: str,
    duration_type: ActivityDurationType,
    days: str,
    **kwargs,
) -> ActivityMaster:
    return ActivityMaster(
        scope=SCOPE,
        activity_id=activity_id,
        name=f"activity {activity_id}",
        duration_value=Decimal(days),
        duration_unit=DurationUnit.WORKING_DAY,
        duration_type=duration_type,
        remaining_duration=int(Decimal(days)),
        status_code=ActivityStatusCode.PLANNED,
        **kwargs,
    )


def _fixture() -> dict:
    """One project, three activities, three financial periods, two months of actuals.

    The rows are chosen so the dialog's single switch is exercised by data rather than by
    a mock: A1 is Fixed Units (remaining units over a stored rate), A2 is Fixed Duration &
    Units (duration minus elapsed working days), A3 has no work in either window and must
    not move at all.
    """

    connection = sqlite3.connect(":memory:")
    settings_repo = SQLiteProjectScheduleSettingsRepository(connection)
    activities = SQLiteActivityMasterRepository(connection)
    periods = SQLiteP6FinancialPeriodRepository(connection)
    actuals = SQLiteP6ActivityPeriodActualRepository(connection)
    assignments = SQLiteP6ResourceAssignmentRepository(connection)

    settings_repo.save(
        ProjectScheduleSettings(
            scope=SCOPE,
            mode=AuthoritativeScheduleMode.DATE_BASED,
            project_calendar=CalendarReference("CAL-1", "1"),
            project_start=date(2026, 10, 1),
            schedule_options=ScheduleOptions(data_date=date(2026, 10, 31)),
            project_leveling_priority=50,
        )
    )
    activities.save(_activity("A1", ActivityDurationType.FIXED_UNITS, "10"))
    activities.save(
        _activity(
            "A2",
            ActivityDurationType.FIXED_DURATION_UNITS,
            "25",
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 11, 2),
        )
    )
    activities.save(_activity("A3", ActivityDurationType.FIXED_DURATION_UNITS, "5"))
    assignments.upsert(
        P6ResourceAssignment(
            scope=SCOPE,
            assignment_id="AS-A1",
            activity_id="A1",
            resource_id="R-1",
            units=Decimal("40"),
            unit="h",
            # Assignment Units/Time of 4 a day is the statement the reference product
            # makes for a Fixed Units activity with 40 units over a 10-day duration.
            units_per_time=Decimal("4"),
            units_per_time_period="day",
            hours_per_units_time_period=Decimal("8"),
        )
    )
    for period_id, start, end, status in (
        ("2026-10-01", "2026-10-01", "2026-10-31", "CLOSED"),
        ("2026-11-01", "2026-11-01", "2026-11-30", "CLOSED"),
        ("2026-12-01", "2026-12-01", "2026-12-31", "OPEN"),
    ):
        periods.upsert(
            P6FinancialPeriod(
                scope=SCOPE,
                period_id=period_id,
                name=f"period {period_id}",
                start_date=start,
                end_date=end,
                status=status,
            )
        )
    for activity_id, period_id, units, cost in (
        # Applied by the run that set the current data date: outside November's window, and
        # it must still count as work done.
        ("A1", "2026-10-01", "8", "80"),
        ("A1", "2026-11-01", "16", "160"),
        ("A1", "2026-12-01", "8", "80"),
        ("A2", "2026-11-01", "0", "0"),
    ):
        actuals.upsert(
            P6ActivityPeriodActual(
                scope=SCOPE,
                actual_id=f"{activity_id}-{period_id}",
                activity_id=activity_id,
                period_id=period_id,
                actual_units=Decimal(units),
                actual_cost=Decimal(cost),
                unit="h",
                currency="USD",
            )
        )
    connection.commit()
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    return {
        "connection": connection,
        "settings": settings_repo,
        "activities": activities,
        "periods": periods,
        "actuals": actuals,
        "assignments": assignments,
        "registry": registry,
        "snapshots": SQLiteScheduleInputSnapshotRepository(connection),
        "contexts": SQLiteCalculationContextRepository(connection),
    }


class _DenyingAdministration:
    """The answer the Admin > Project "Apply Actuals" box would give a reader."""

    def __init__(self) -> None:
        self.routes: list[object] = []

    def module_gate(self, **kwargs):
        return GateDecision(True, "profile-granted")

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        return GateDecision(False, "profile-denied", route)


def _app(
    fixture,
    *,
    administration_api=None,
    with_stores: bool = True,
    roles=frozenset({"project_admin"}),
    clock: Clock | None = None,
):
    session = AuthenticatedSession("s1", "witness", TENANT, roles, NOW + timedelta(hours=1))
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    )
    audits: list[dict] = []

    class _Audit:
        def record(self, **kwargs):
            audits.append(kwargs)

    stores = (
        {
            "p6_activity_period_actual_repository": fixture["actuals"],
            "p6_financial_period_repository": fixture["periods"],
            "project_schedule_settings_repository": fixture["settings"],
        }
        if with_stores
        else {}
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle,
        snapshot_repository=fixture["snapshots"],
        calendar_registry_factory=lambda: fixture["registry"],
        calculation_context_repository=fixture["contexts"],
        authorization_policy=default_project_policy(),
        clock=clock or Clock(),
        activity_master_repository=fixture["activities"],
        tracking_resource_assignment_repository=fixture["assignments"],
        central_audit_recorder=_Audit(),
        administration_api=administration_api,
        **stores,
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
    captured: list[str] = []
    chunks = list(app(environ, lambda status, headers: captured.append(status)))
    return captured[0], json.loads(b"".join(chunks))


def _run(app, new_data_date: str, expected_revision: int, **body):
    return _call(
        app,
        "POST",
        f"{AA}/run",
        body={"new_data_date": new_data_date, "expected_settings_revision": expected_revision, **body},
    )


def _plan(app, new_data_date: str, expected_revision: int | None = None, **body):
    payload = {"new_data_date": new_data_date, **body}
    if expected_revision is not None:
        payload["expected_settings_revision"] = expected_revision
    return _call(app, "POST", f"{AA}/plan", body=payload)


def _stored(fixture, activity_id: str) -> ActivityMaster:
    return next(row for row in fixture["activities"].list(SCOPE) if row.activity_id == activity_id)


def _data_date(fixture) -> date | None:
    settings = fixture["settings"].get(SCOPE)
    return None if settings is None else settings.schedule_options.data_date


def _revisions(fixture) -> dict[str, int]:
    return {row.activity_id: row.record_revision for row in fixture["activities"].list(SCOPE)}


def _run_rows(fixture) -> list[tuple]:
    return list(
        fixture["connection"]
        .execute(
            "SELECT run_id, content_sha256, digest_input FROM apply_actuals_runs "
            "WHERE tenant_id=? AND project_id=?",
            (TENANT, PROJECT),
        )
        .fetchall()
    )


def _applied(fixture) -> list[str]:
    return [
        row[0]
        for row in fixture["connection"]
        .execute(
            "SELECT period_id FROM apply_actuals_periods WHERE tenant_id=? AND project_id=?",
            (TENANT, PROJECT),
        )
        .fetchall()
    ]


# ---------------------------------------------------------------- the dialog


def test_the_row_reports_the_projects_own_dates_and_the_dates_the_arrows_offer():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, row = _call(app, "GET", AA, query="project_name=Apply%20Actuals%20Witness")
        assert status == "200 OK", row
        assert row["kind"] == "p6_apply_actuals_row"
        assert row["contract_version"] == "p6-apply-actuals.v1"
        assert row["project_name"] == "Apply Actuals Witness"
        assert row["project_name_source"] == "session"
        # The two columns the dialog is built from, read out of the settings row.
        assert row["current_data_date"] == "2026-10-31"
        assert row["planned_start"] == "2026-10-01"
        assert row["settings_present"] is True
        assert row["settings_revision"] == 1
        assert row["schedule_mode"] == AuthoritativeScheduleMode.DATE_BASED.value
        assert row["period_count"] == 3
        # The arrows may land only on period ends after the current data date.
        assert row["period_candidates"] == ["2026-11-30", "2026-12-31"]
        assert row["last_run"] is None
        assert [mode["value"] for mode in row["recalculate_modes"]] == [
            "by_duration_type",
            "always",
        ]
        assert [mode["value"] for mode in row["data_date_modes"]] == ["per_project", "shared"]
        assert "Page 16 of 61" in row["help"]["procedure"]
        assert "Apply Actuals option" in row["help"]["privilege"]

        status, catalogue = _call(app, "GET", f"{AA}/catalogue")
        assert status == "200 OK", catalogue
        assert catalogue["kind"] == "p6_apply_actuals_catalogue"
        assert LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN in catalogue["limitations"]
        assert catalogue["duration_type_branches"]["units_driven"] == [
            "Fixed Units",
            "Fixed Units/Time",
        ]
        assert catalogue["recalculate_modes"] == ["by_duration_type", "always"]
    finally:
        fixture["connection"].close()


def test_a_plan_is_answered_from_the_same_stores_and_leaves_every_one_of_them_alone():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        before = _revisions(fixture)
        status, plan = _call(app, "POST", f"{AA}/plan", body={"new_data_date": "2026-11-30"})
        assert status == "200 OK", plan
        assert plan["kind"] == "p6_apply_actuals_plan"
        assert plan["writes"] is False
        assert plan["recalculate_mode"] == "by_duration_type"
        assert plan["data_date_mode"] == "per_project"
        assert plan["window"]["period_ids"] == ["2026-11-01"]
        # A closed period inside the window still contributes its work: the date bound is
        # what the dialog states, not the period's admin status.
        assert plan["window"]["periods"] == [
            {
                "period_id": "2026-11-01",
                "name": "period 2026-11-01",
                "start_date": "2026-11-01",
                "end_date": "2026-11-30",
                "status": "CLOSED",
            }
        ]
        rows = {row["activity_id"]: row for row in plan["activities"]}
        assert sorted(rows) == ["A1", "A2", "A3"]
        a1 = rows["A1"]
        assert a1["window_actual_units"] == "16"
        assert a1["prior_actual_units"] == "8"
        assert a1["formula"] == FORMULA_UNITS_OVER_RATE
        assert a1["progress_basis"] == BASIS_ASSIGNMENT_UNITS
        # (40 planned - 8 already applied - 16 this window) over 4 units a day = 4.
        assert a1["after"]["remaining_duration"] == 4
        assert a1["progress_ratio"] == "0.6"
        assert a1["started"] is True
        assert a1["after"]["actual_start"] == "2026-11-01"
        assert a1["after"]["remaining_start"] == "2026-12-01"
        assert a1["after"]["status"] == ActivityStatus.IN_PROGRESS.value
        a2 = rows["A2"]
        assert a2["formula"] == FORMULA_DURATION_ELAPSED
        assert a2["progress_basis"] == BASIS_ELAPSED_WORKING_DAYS
        assert a2["actual_duration_days"] == A2_ELAPSED_DAYS
        assert a2["after"]["remaining_duration"] == 25 - A2_ELAPSED_DAYS
        # A3 has no work in the window, so the plan says nothing changed rather than
        # inventing progress.
        a3 = rows["A3"]
        assert a3["changed"] is False
        assert a3["progress_basis"] == BASIS_NO_PROGRESS
        assert a3["after"]["remaining_duration"] == 5

        assert plan["totals"] == {
            "activities_in_window": 2,
            "activities_changed": 2,
            "activities_started": 1,
            "activities_finished": 0,
            "applied_actual_units": "16",
            "applied_actual_cost": "160",
        }
        assert LIMITATION_PERCENT_COMPLETE_LEFT in plan["limitations"]
        assert LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN in plan["limitations"]
        assert "APPLY_ACTUALS_PROGRESS_BASIS_MISSING" in plan["limitations"]

        # The preview stayed a preview: no row, no date, no receipt.
        assert _revisions(fixture) == before
        assert _data_date(fixture) == date(2026, 10, 31)
        assert _run_rows(fixture) == []
        assert _applied(fixture) == []
        assert [event["action"] for event in audits] == ["apply_actuals.plan"]
        assert audits[0]["entity_id"] is None
    finally:
        fixture["connection"].close()


def test_a_row_that_carries_a_percent_complete_sends_it_as_text_on_the_wire():
    """A JSON number is a refusal, not a format, and the dialog is the consumer here.

    Every other plan test in this file seeds rows that never had a percentage, which is how
    the defect survived three python legs and fifteen web legs: the preview's own RPS project
    carries 100.0 and 37.5 (src/construction_pm/preview/fixtures.py:228-263), and witness run
    50240939429 pressed Plan on exactly those rows and got INVALID_APPLY_ACTUALS_RESPONSE, so
    Help's before/after table never opened. This puts a percentage on a row and reads the
    bytes the route serialized.
    """

    fixture = _fixture()
    fixture["activities"].save(
        _activity(
            "A4",
            ActivityDurationType.FIXED_UNITS,
            "6",
            status=ActivityStatus.IN_PROGRESS,
            actual_start=date(2026, 11, 2),
            percent_complete=37.5,
        )
    )
    fixture["activities"].save(
        _activity(
            "A5",
            ActivityDurationType.FIXED_UNITS,
            "4",
            status=ActivityStatus.COMPLETED,
            actual_start=date(2026, 11, 2),
            actual_finish=date(2026, 11, 20),
            percent_complete=100.0,
        )
    )
    fixture["connection"].commit()
    app, _audits = _app(fixture)
    try:
        status, plan = _plan(app, "2026-11-30")
        assert status == "200 OK", plan
        rows = {row["activity_id"]: row for row in plan["activities"]}
        assert rows["A4"]["before"]["percent_complete"] == "37.5"
        assert rows["A4"]["after"]["percent_complete"] == "37.5"
        # 100.0 renders as "100", the same way duration_value renders a whole number.
        assert rows["A5"]["after"]["percent_complete"] == "100"
        for side in ("before", "after"):
            value = rows["A4"][side]["percent_complete"]
            assert isinstance(value, str), (
                f"{side} percent_complete reached the client as {type(value).__name__}: {value!r}"
            )
        # A row that never had a percentage stays null, so the dialog shows a gap, not a zero.
        assert rows["A1"]["after"]["percent_complete"] is None
    finally:
        fixture["connection"].close()


def test_always_recalculate_moves_the_duration_driven_row_onto_the_units_branch():
    """The dialog's one switch, measured on the same rows."""

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, plan = _call(
            app,
            "POST",
            f"{AA}/plan",
            body={"new_data_date": "2026-11-30", "recalculate_mode": "always"},
        )
        assert status == "200 OK", plan
        assert plan["recalculate_mode"] == "always"
        rows = {row["activity_id"]: row for row in plan["activities"]}
        # A2 has no assignment, so the units branch has no rate to divide by: the honest
        # answer is the stored remaining duration plus the caveat that says why.
        assert rows["A2"]["formula"] == FORMULA_RATIO_OF_DURATION
        assert LIMITATION_UNITS_RATE_MISSING in rows["A2"]["limitations"]
        assert rows["A2"]["after"]["remaining_duration"] == 25
        # A1 is units-driven either way; the switch must not disturb it.
        assert rows["A1"]["formula"] == FORMULA_UNITS_OVER_RATE
        assert rows["A1"]["after"]["remaining_duration"] == 4
    finally:
        fixture["connection"].close()


def test_a_date_that_is_not_a_date_is_refused_before_any_arithmetic():
    """The seam a browser can only reach with text.

    ``validate_request`` used to reject ISO date text outright, which meant every dialog
    request answered 400 "new data date required" while the field was filled in.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, refusal = _call(app, "POST", f"{AA}/plan", body={"new_data_date": "30/11/2026"})
        assert status == "400 Bad Request", refusal
        assert refusal["code"] == "APPLY_ACTUALS_NEW_DATA_DATE_INVALID"
        assert refusal["details"]["detail"] == {"value": "30/11/2026"}
        status, refusal = _call(app, "POST", f"{AA}/plan", body={})
        assert status == "400 Bad Request", refusal
        assert refusal["code"] == "APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED"
        assert _run_rows(fixture) == []
        assert _data_date(fixture) == date(2026, 10, 31)
    finally:
        fixture["connection"].close()


# -------------------------------------------------------------------- the run


def test_a_run_moves_the_data_date_rewrites_the_promised_rows_and_banks_one_receipt():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, plan = _call(app, "POST", f"{AA}/plan", body={"new_data_date": "2026-11-30"})
        assert status == "200 OK", plan
        promised = {row["activity_id"]: row["after"] for row in plan["activities"]}

        status, receipt = _run(app, "2026-11-30", 1)
        assert status == "200 OK", receipt
        assert receipt["kind"] == "p6_apply_actuals_run"
        assert receipt["applied_period_ids"] == ["2026-11-01"]
        assert receipt["updated_activity_ids"] == ["A1", "A2"]
        assert receipt["previous_data_date"] == "2026-10-31"
        assert receipt["new_data_date"] == "2026-11-30"
        assert receipt["settings_revision"] == 2
        assert receipt["recalculate_mode"] == "by_duration_type"
        assert receipt["data_date_mode"] == "per_project"
        assert receipt["actor_user_id"] == "witness"
        assert receipt["scope"] == {
            "tenant_id": TENANT,
            "project_id": PROJECT,
            "project_revision": REVISION,
        }
        assert len(receipt["content_sha256"]) == 64
        assert receipt["applied"] == {
            "activities_updated": 2,
            "data_date_moved_to": "2026-11-30",
            "settings_revision": 2,
        }

        # The data date is the thing the tool exists to move.
        assert _data_date(fixture) == date(2026, 11, 30)
        for activity_id in ("A1", "A2"):
            stored = _stored(fixture, activity_id)
            after = promised[activity_id]
            assert stored.actual_start.isoformat() == after["actual_start"]
            assert stored.remaining_duration == after["remaining_duration"]
            assert stored.status.value == after["status"]
            assert stored.remaining_start.isoformat() == after["remaining_start"]
        untouched = _stored(fixture, "A3")
        assert untouched.remaining_duration == 5
        assert untouched.status is ActivityStatus.NOT_STARTED
        assert untouched.record_revision == 1

        # One register row, and the period is marked applied.
        runs = _run_rows(fixture)
        assert [row[0] for row in runs] == [receipt["run_id"]]
        assert len(runs[0][1]) == 64
        # The side column holds the canonical fact set the hash was taken over, so the
        # register can be re-verified from the row alone: re-deriving it must land on the
        # hash the response carried.
        assert content_sha256(json.loads(runs[0][2])) == receipt["content_sha256"]
        assert _applied(fixture) == ["2026-11-01"]

        status, listing = _call(app, "GET", f"{AA}/runs")
        assert status == "200 OK", listing
        assert listing["count"] == 1
        assert listing["runs"][0]["run_id"] == receipt["run_id"]
        assert listing["runs"][0]["applied_actual_units"] == "16"
        assert listing["runs"][0]["content_sha256"] == receipt["content_sha256"]

        status, opened = _call(app, "GET", f"{AA}/runs/{receipt['run_id']}")
        assert status == "200 OK", opened
        # The receipt read back is the receipt that was banked, and it verifies against
        # its own digest inside the store.
        assert {k: v for k, v in opened.items() if k != "applied"} == {
            k: v for k, v in receipt.items() if k != "applied"
        }
        assert opened["plan"]["window"]["period_ids"] == ["2026-11-01"]

        status, row = _call(app, "GET", AA)
        assert status == "200 OK", row
        assert row["current_data_date"] == "2026-11-30"
        assert row["settings_revision"] == 2
        assert row["last_run"]["run_id"] == receipt["run_id"]

        assert [event["action"] for event in audits] == ["apply_actuals.plan", "apply_actuals.run"]
        assert audits[-1]["entity_id"] == receipt["run_id"]
        assert audits[-1]["entity_kind"] == "apply_actuals"
        assert audits[-1]["detail"] == {
            "activities_updated": 2,
            "data_date_moved_to": "2026-11-30",
            "settings_revision": 2,
            "totals": receipt["totals"],
            "content_sha256": receipt["content_sha256"],
            "new_data_date": "2026-11-30",
            "recalculate_mode": "by_duration_type",
            "data_date_mode": "per_project",
        }
    finally:
        fixture["connection"].close()


def test_a_period_applied_once_is_never_applied_again():
    """The register's whole purpose, witnessed where the exclusion actually runs.

    The store's primary key would also refuse a second November; what this proves is that
    the *plan* consults the register first, so a window whose only period is already
    applied yields nothing to apply instead of a receipt that double-counts it.
    """

    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, first = _run(app, "2026-11-30", 1)
        assert status == "200 OK", first
        assert _stored(fixture, "A1").remaining_duration == 4

        # Somebody moves the data date back without touching the register.
        settings = fixture["settings"].get(SCOPE)
        fixture["settings"].save(
            replace(
                settings,
                schedule_options=replace(settings.schedule_options, data_date=date(2026, 10, 31)),
            ),
            expected_revision=settings.record_revision,
        )
        status, refused = _run(app, "2026-11-30", 3)
        assert status == "409 Conflict", refused
        assert refused["code"] == "APPLY_ACTUALS_WINDOW_EMPTY"
        assert refused["details"]["detail"] == {
            "current_data_date": "2026-10-31",
            "new_data_date": "2026-11-30",
        }
        # Nothing was applied a second time.
        assert _applied(fixture) == ["2026-11-01"]
        assert _run_rows(fixture) == [
            (first["run_id"], first["content_sha256"], _run_rows(fixture)[0][2])
        ]
        assert _stored(fixture, "A1").remaining_duration == 4
        assert _data_date(fixture) == date(2026, 10, 31)

        # A date that moves the window backwards is refused before the window is built.
        status, refused = _run(app, "2026-10-15", 3)
        assert status == "400 Bad Request", refused
        assert refused["code"] == "APPLY_ACTUALS_DATA_DATE_NOT_FORWARD"

        assert [event["action"] for event in audits] == [
            "apply_actuals.run",
            "apply_actuals.refused",
        ]
        # Only the refusal that could look like an attempt is audited: a date that cannot
        # be a data date is a form error, below the 409 line the router draws.
        assert audits[-1]["entity_id"] == "APPLY_ACTUALS_WINDOW_EMPTY"
    finally:
        fixture["connection"].close()


def test_a_later_window_keeps_the_progress_an_earlier_run_applied():
    """Cumulative arithmetic over two real runs.

    Assignment buckets are deliberately not rewritten (the plan states it), so if the
    second run counted only its own window, A1's remaining duration would jump back from
    4 days to 10 -- progress would undo itself each month.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, first = _run(app, "2026-11-30", 1)
        assert status == "200 OK", first
        assert _stored(fixture, "A1").remaining_duration == 4

        status, second = _run(app, "2026-12-31", 2)
        assert status == "200 OK", second
        assert second["run_id"] != first["run_id"]
        assert second["applied_period_ids"] == ["2026-12-01"]
        assert second["previous_data_date"] == "2026-11-30"
        assert second["settings_revision"] == 3
        assert second["totals"] == {
            "activities_in_window": 1,
            "activities_changed": 2,
            "activities_started": 0,
            "activities_finished": 0,
            "applied_actual_units": "8",
            "applied_actual_cost": "80",
        }
        a1 = _stored(fixture, "A1")
        # 40 planned - (8 October + 16 November + 8 December) over 4 units a day = 2.
        assert a1.remaining_duration == 2
        assert a1.actual_start == date(2026, 11, 1)
        assert a1.remaining_start == date(2027, 1, 1)
        assert _applied(fixture) == ["2026-11-01", "2026-12-01"]
        assert _data_date(fixture) == date(2026, 12, 31)
        # A2 is fixed duration: past its 25 days, so nothing of it remains.
        assert _stored(fixture, "A2").remaining_duration == 0
        # The dialog's arrows now have nowhere to go.
        status, row = _call(app, "GET", AA)
        assert row["period_candidates"] == []
        assert row["current_data_date"] == "2026-12-31"
        assert row["settings_revision"] == 3
        assert row["last_run"]["run_id"] == second["run_id"]

        status, both = _call(app, "GET", f"{AA}/runs")
        assert [run["run_id"] for run in both["runs"]] == [
            second["run_id"],
            first["run_id"],
        ]
        status, page = _call(app, "GET", f"{AA}/runs", query="limit=1")
        assert status == "200 OK", page
        assert page["count"] == 1
        assert page["runs"][0]["run_id"] == second["run_id"]
    finally:
        fixture["connection"].close()


def test_a_receipt_the_register_refuses_leaves_the_project_exactly_as_it_was():
    """One transaction: if the document cannot be banked, the date and the rows do not move."""

    fixture = _fixture()
    app, _ = _app(fixture, clock=Clock(pinned=True))
    try:
        status, first = _run(app, "2026-11-30", 1)
        assert status == "200 OK", first
        before_revisions = _revisions(fixture)
        assert _stored(fixture, "A1").remaining_duration == 4

        # A pinned clock gives the December run the same identity the register already
        # holds, so the insert refuses after the activity rows and the date were written.
        status, refused = _run(app, "2026-12-31", 2)
        assert status == "409 Conflict", refused
        assert refused["code"] == "APPLY_ACTUALS_RUN_REFUSED"
        assert refused["details"]["detail"]["code"] == "APPLY_ACTUALS_RUN_ID_CONFLICT"
        assert _data_date(fixture) == date(2026, 11, 30)
        assert fixture["settings"].get(SCOPE).record_revision == 2
        assert _revisions(fixture) == before_revisions
        assert _stored(fixture, "A1").remaining_duration == 4
        assert _applied(fixture) == ["2026-11-01"]
        assert len(_run_rows(fixture)) == 1
    finally:
        fixture["connection"].close()


def test_a_dialog_built_on_an_older_settings_revision_moves_nothing():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        before = _revisions(fixture)
        # Somebody else saved the settings row while this dialog was open.
        fixture["settings"].save(
            fixture["settings"].get(SCOPE), expected_revision=1
        )
        status, refused = _run(app, "2026-11-30", 1)
        assert status == "409 Conflict", refused
        assert refused["code"] == "APPLY_ACTUALS_SETTINGS_STALE"
        assert refused["details"]["detail"] == {
            "expected_settings_revision": 1,
            "record_revision": 2,
        }
        assert _data_date(fixture) == date(2026, 10, 31)
        assert _revisions(fixture) == before
        assert _run_rows(fixture) == []
        assert [event["action"] for event in audits] == ["apply_actuals.refused"]
        # A revision that is not a number is a bad request, not a stale dialog.
        status, refused = _call(
            app, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30", "expected_settings_revision": "x"}
        )
        assert status == "400 Bad Request", refused
        assert refused["code"] == "APPLY_ACTUALS_SETTINGS_REVISION_INVALID"
    finally:
        fixture["connection"].close()


def test_the_preview_honours_the_revision_the_dialog_sends():
    """Third defect, found by the socket witness and not by the in-process one.

    ``run`` guarded ``expected_settings_revision``; ``plan`` accepted the same envelope and
    ignored the field, so a window built on a spent revision was shown a full page of
    arithmetic that its own Apply button could never bank. The preview and the write now
    answer with the same two codes.
    """

    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        before = _revisions(fixture)
        # Somebody else saved the settings row while this dialog was open.
        fixture["settings"].save(fixture["settings"].get(SCOPE), expected_revision=1)
        status, refused = _plan(app, "2026-11-30", 1)
        assert status == "409 Conflict", refused
        assert refused["code"] == "APPLY_ACTUALS_SETTINGS_STALE"
        assert refused["details"]["detail"] == {
            "expected_settings_revision": 1,
            "record_revision": 2,
        }
        # A revision that is not a number stays a bad request on the preview too.
        status, refused = _plan(app, "2026-11-30", "x")
        assert status == "400 Bad Request", refused
        assert refused["code"] == "APPLY_ACTUALS_SETTINGS_REVISION_INVALID"
        assert _data_date(fixture) == date(2026, 10, 31)
        assert _revisions(fixture) == before
        assert _run_rows(fixture) == []
        # The revision the dialog really holds plans, and an envelope that names no revision
        # still gets its arithmetic: the field guards the read, it does not gate it.
        status, planned = _plan(app, "2026-11-30", 2)
        assert status == "200 OK", planned
        assert planned["kind"] == "p6_apply_actuals_plan" and planned["writes"] is False
        status, bare = _plan(app, "2026-11-30")
        assert status == "200 OK", bare
        assert [event["action"] for event in audits] == [
            "apply_actuals.refused",
            "apply_actuals.plan",
            "apply_actuals.plan",
        ]
    finally:
        fixture["connection"].close()


# ------------------------------------------------------------------- the gates


def test_a_role_without_project_write_cannot_apply_anything():
    """No stub: the deployment's own role policy answers for the dialog."""

    fixture = _fixture()
    app, audits = _app(fixture, roles=frozenset({"viewer"}))
    try:
        status, row = _call(app, "GET", AA)
        assert status == "200 OK", row
        status, refusal = _run(app, "2026-11-30", 1)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == "APPLY_ACTUALS_WRITE_NOT_AUTHORIZED"
        assert _data_date(fixture) == date(2026, 10, 31)
        assert _run_rows(fixture) == []
        assert [event["action"] for event in audits] == ["apply_actuals.denied"]

        # A reader with write keeps the dialog's preview, because a plan writes nothing.
        writer, _ = _app(fixture, roles=frozenset({"planner"}))
        status, plan = _call(writer, "POST", f"{AA}/plan", body={"new_data_date": "2026-11-30"})
        assert status == "200 OK", plan
        assert plan["writes"] is False
    finally:
        fixture["connection"].close()


def test_the_apply_actuals_box_decides_before_the_dialog_does_anything():
    """The Admin > Project option (chunk 489) inside the composed application.

    The matrix itself is witnessed by ``tests/test_privilege_gates_v26.py`` (which re-reads
    the committed Help chunk behind the ``project.apply_actuals`` rule) and by the routes
    suite; what is proven here is that the mounted family asks it before any arithmetic,
    and that a profile refusal does not fall through to the coarse role.
    """

    fixture = _fixture()
    administration = _DenyingAdministration()
    app, audits = _app(fixture, administration_api=administration)
    try:
        status, refusal = _run(app, "2026-11-30", 1)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == PRIVILEGE_DENIED
        assert [route.key for route in administration.routes] == ["project.apply_actuals"]
        assert [route.v26_page for route in administration.routes] == [489]
        assert _data_date(fixture) == date(2026, 10, 31)
        assert _run_rows(fixture) == []
        assert [event["action"] for event in audits] == ["privilege.denied"]
        assert audits[0]["entity_kind"] == "security"
        assert audits[0]["entity_id"] == "project.apply_actuals"

        # Reads are not the box's business: the dialog still opens.
        status, row = _call(app, "GET", AA)
        assert status == "200 OK", row
        assert [event["action"] for event in audits] == ["privilege.denied"]
    finally:
        fixture["connection"].close()


# ------------------------------------------------------------------ the mount


def test_without_its_stores_the_family_is_not_mounted_and_the_namespace_stays_the_lifecycles():
    fixture = _fixture()
    app, _ = _app(fixture, with_stores=False)
    try:
        status, payload = _call(app, "GET", AA)
        assert status == "404 Not Found", payload
        assert payload.get("kind") is None
        status, payload = _call(app, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30"})
        assert status == "404 Not Found", payload
        assert payload.get("code") not in {
            "APPLY_ACTUALS_WINDOW_EMPTY",
            "APPLY_ACTUALS_SETTINGS_MISSING",
            "SESSION_REQUIRED",
        }
        assert "contract_version" not in payload or payload["contract_version"] != "p6-apply-actuals.v1"
    finally:
        fixture["connection"].close()


def test_a_non_sqlite_activity_store_does_not_get_a_half_wired_transaction():
    """The mount's stated boundary: the family needs the connection it transacts on."""

    class _NotSqlite:
        connection = object()

        def list(self, scope):
            return ()

    def _mounted(**overrides):
        kwargs = {
            "activities": _NotSqlite(),
            "settings_repository": object(),
            "financial_periods": object(),
            "period_actuals": object(),
            "assignments": None,
            "calendar_registry_factory": lambda: CalendarResolverRegistry(),
            "lifecycle_api": None,
            "administration_api": None,
            "audit_recorder": None,
            "clock": Clock(),
        }
        kwargs.update(overrides)
        return _build_apply_actuals_routes(**kwargs)

    assert _mounted() is None
    for key in ("activities", "settings_repository", "financial_periods", "period_actuals"):
        assert _mounted(**{key: None}) is None, key

    fixture = _fixture()
    try:
        assert _mounted(activities=fixture["activities"]) is not None
    finally:
        fixture["connection"].close()


def test_the_service_needs_its_own_transaction_boundary():
    """Without a connection the writes would land outside the receipt.

    The builder refuses that shape, and the service says so too: a service built without a
    connection still plans, but its write would be a set of un-coordinated commits.
    """

    fixture = _fixture()
    store = SQLiteApplyActualsRunStore(fixture["connection"])
    store.initialize()
    registry = fixture["registry"]
    service = ApplyActualsService(
        settings=fixture["settings"],
        activities=fixture["activities"],
        periods=fixture["periods"],
        actuals=fixture["actuals"],
        assignments=fixture["assignments"],
        runs=store,
        clock=Clock().now,
        connection=None,
        day_resolver=lambda scope, settings: registry.resolve(settings.project_calendar),
    )
    try:
        plan = service.plan(SCOPE, new_data_date=date(2026, 11, 30))
        assert plan.window_period_ids == ("2026-11-01",)
        # A ``date`` object is a valid input for a caller that holds one; the run is refused
        # only because the settings revision is not the stored one.
        try:
            service.run(
                SCOPE,
                new_data_date=date(2026, 11, 30),
                expected_settings_revision=99,
                actor_user_id="witness",
            )
        except Exception as exc:  # noqa: BLE001 - the refusal is the assertion
            assert getattr(exc, "code", None) == "APPLY_ACTUALS_SETTINGS_STALE"
        else:  # pragma: no cover - reached only if the guard is removed
            raise AssertionError("a stale revision must not apply a window")
        assert _data_date(fixture) == date(2026, 10, 31)
    finally:
        fixture["connection"].close()


def test_a_register_row_written_by_one_application_is_readable_through_the_next():
    """The receipt outlives the request that made it."""

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, receipt = _run(app, "2026-11-30", 1)
        assert status == "200 OK", receipt
    finally:
        pass
    second_app, _ = _app(fixture)
    try:
        status, listing = _call(second_app, "GET", f"{AA}/runs")
        assert status == "200 OK", listing
        assert listing["count"] == 1
        status, opened = _call(second_app, "GET", f"{AA}/runs/{receipt['run_id']}")
        assert status == "200 OK", opened
        assert opened["content_sha256"] == receipt["content_sha256"]
        assert opened["totals"] == receipt["totals"]
        assert opened["applied_period_ids"] == ["2026-11-01"]

        # A receipt that was never recorded is an HTTP answer, not a dropped connection.
        status, missing = _call(second_app, "GET", f"{AA}/runs/aa-never-ran")
        assert status == "404 Not Found", missing
        assert missing["code"] == "APPLY_ACTUALS_RUN_NOT_FOUND"
        assert missing["retryable"] is False

        # A tampered document is caught on read, not silently served.
        fixture["connection"].execute(
            "UPDATE apply_actuals_runs SET payload = ? WHERE run_id = ?",
            (json.dumps({"run_id": receipt["run_id"]}), receipt["run_id"]),
        )
        fixture["connection"].commit()
        status, tampered = _call(second_app, "GET", f"{AA}/runs/{receipt['run_id']}")
        assert status == "500 Internal Server Error", tampered
        assert tampered["code"] in {"APPLY_ACTUALS_RUN_TAMPERED", "APPLY_ACTUALS_RUN_UNREADABLE"}
        assert tampered["retryable"] is True
    finally:
        fixture["connection"].close()
