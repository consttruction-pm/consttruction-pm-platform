"""RES-007 — manual planning of future-period assignment buckets.

Every assertion here is a sentence of G57535-02 Chapter 5 restated as behaviour, with
the page it came from in the comment. The two-series store, the origin rule that decides
what may be edited, the Unit/Time conversion, the interval refusal and the *Manual* curve
stamp are all measured against the SQLite repository the deployment ships; the Postgres
mirror of the same class is gated in :mod:`tests.integration.test_p6_resource_assignment_postgres_live`.
The same rules are then measured through the mounted route family, because the box grants three
verbs: a cell is typed, edited and deleted over HTTP, and the privilege matrix must answer before
a bucket is written.
"""

import sqlite3
from contextlib import contextmanager
from decimal import Decimal

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentPeriodValue,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    SQLiteP6ResourceRepository,
)
from construction_pm.p6_resource_write_api import P6ResourceWriteAPI
from construction_pm.p6_time_periods import TimePeriods
from construction_pm.privilege_gates import GATE_RULES, _V26_PAGES, route_privilege
from construction_pm.resources.future_periods import (
    DEFAULT_TIME_DISTRIBUTED_INTERVAL,
    FuturePeriodError,
    assignment_curve,
    bucket_is_editable,
    hours_per_increment,
    linked_bucket_pair,
    parse_bucket_entry,
    spread_total_over_periods,
)
from construction_pm.scheduling.calendar_periods import CalendarTimePeriodFactors


class TransactionManager:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def transaction(self):
        yield


def auth(tenant="tenant-a", project="project-a", *, writer=True):
    roles = frozenset({"viewer", "planner"}) if writer else frozenset({"viewer"})
    return AuthorizationContext(tenant, project, "writer" if writer else "reader", roles)


def build_api(*, rate=None):
    """The composed write boundary over one assignment the spreadsheet can edit.

    ``rate`` is the assignment's Units/Time trio; the default is a daily resource at
    eight hours per day, which is the state Help's own worked example assumes
    ("if the Unit/Time user preference is set to Hour and you enter 1d, the value is
    converted to 8h" — the hourly variant is built explicitly in the conversion test).
    """

    connection = sqlite3.connect(":memory:")
    manager = TransactionManager(connection)
    period_repository = SQLiteP6ResourceAssignmentPeriodRepository(connection)
    assignment_repository = SQLiteP6ResourceAssignmentRepository(connection)
    service = P6ResourceAssignmentPeriodApplicationService(period_repository, manager)
    assignment_service = P6ResourceAssignmentApplicationService(assignment_repository, manager)
    resources = SQLiteP6ResourceRepository(connection)
    resources.save(
        P6Resource(
            tenant_id="tenant-a",
            project_id="project-a",
            project_revision=1,
            resource_id="res-1",
            name="Crew",
        )
    )
    assignment_service.save(
        P6ResourceAssignment(
            scope=BackendScope("tenant-a", "project-a", 1),
            assignment_id="ra-1",
            activity_id="act-1",
            resource_id="res-1",
            units=Decimal("40"),
            **(rate or {}),
        )
    )
    return (
        connection,
        period_repository,
        P6ResourceWriteAPI(
            service,
            default_project_policy(),
            resources,
            assignment_service=assignment_service,
        ),
    )


def hourly_rate():
    return dict(
        units_per_time=Decimal("8"),
        units_per_time_period="hour",
        hours_per_units_time_period=Decimal("8"),
    )


# ------------------------------------------------------- the stored bucket (R2/R3)


def test_manual_bucket_is_editable_and_keeps_both_series():
    _, repository, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)

    first = api.plan_future_bucket(
        scope=scope,
        assignment_id="ra-1",
        period_start="2026-10-01",
        planned_units="1d",
        remaining_units="6h",
        timescale="week",
        auth_context=auth(),
    )
    # PDF p. 248: the typed 1d arrives in the assignment's own Unit/Time of hours.
    assert first["period"]["units"] == Decimal("8")
    assert first["period"]["remaining_units"] == Decimal("6")
    assert first["period"]["origin"] == "MANUAL"
    assert first["period"]["curve"] == "Manual"

    second = api.plan_future_bucket(
        scope=scope,
        assignment_id="ra-1",
        period_start="2026-10-01",
        planned_units="4h",
        timescale="week",
        auth_context=auth(),
    )
    assert second["period"]["units"] == Decimal("4")
    stored = repository.get(scope, "ra-1", "2026-10-01")
    assert stored.units == Decimal("4")
    # An edit that stops typing a Remaining cell clears the series instead of leaving a
    # stale number behind, which is what the reload of a blank cell shows.
    assert stored.remaining_units is None
    assert stored.origin == "MANUAL"


def test_a_reference_bucket_is_still_immutable_to_another_import():
    """The importer keeps its provenance rule; only a typed bucket replaces it."""

    _, repository, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)
    original = P6ResourceAssignmentPeriodValue(
        scope=scope,
        assignment_id="ra-1",
        activity_id="act-1",
        resource_id="res-1",
        period_start="2026-10-08",
        units=Decimal("10"),
        cost=Decimal("100"),
    )
    api.save_assignment_period(original, auth_context=auth())

    with pytest.raises(ValueError, match="IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"):
        api.save_assignment_period(
            P6ResourceAssignmentPeriodValue(
                scope=scope,
                assignment_id="ra-1",
                activity_id="act-1",
                resource_id="res-1",
                period_start="2026-10-08",
                units=Decimal("12"),
                cost=Decimal("100"),
            ),
            auth_context=auth(),
        )

    # The same bucket becomes the user's own once the spreadsheet writes it, and an
    # import can no longer erase that (printed p.53 of 68, corpus 13543-13550: "Once you
    # modify a resource curve's distribution, the curve is removed from the assignment";
    # printed p.49 of 68, corpus 13301-13309: manual buckets "remain intact" except under
    # the Update Existing action).
    api.plan_future_bucket(
        scope=scope,
        assignment_id="ra-1",
        period_start="2026-10-08",
        planned_units="2d",
        timescale="week",
        auth_context=auth(),
    )
    assert repository.get(scope, "ra-1", "2026-10-08").units == Decimal("16")
    with pytest.raises(ValueError, match="IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"):
        api.save_assignment_period(
            P6ResourceAssignmentPeriodValue(
                scope=scope,
                assignment_id="ra-1",
                activity_id="act-1",
                resource_id="res-1",
                period_start="2026-10-08",
                units=Decimal("99"),
                cost=Decimal("990"),
            ),
            auth_context=auth(),
        )


def test_delete_removes_a_typed_bucket_and_protects_an_imported_one():
    _, repository, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)
    api.plan_future_bucket(
        scope=scope,
        assignment_id="ra-1",
        period_start="2026-10-15",
        planned_units="3h",
        timescale="week",
        auth_context=auth(),
    )
    imported = P6ResourceAssignmentPeriodValue(
        scope=scope,
        assignment_id="ra-1",
        activity_id="act-1",
        resource_id="res-1",
        period_start="2026-10-22",
        units=Decimal("5"),
        cost=Decimal("50"),
    )
    api.save_assignment_period(imported, auth_context=auth())

    result = api.delete_future_bucket(
        scope=scope, assignment_id="ra-1", period_start="2026-10-15", auth_context=auth()
    )
    assert result["deleted"] is True
    assert repository.get(scope, "ra-1", "2026-10-15") is None

    with pytest.raises(ValueError, match="IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE"):
        api.delete_future_bucket(
            scope=scope, assignment_id="ra-1", period_start="2026-10-22", auth_context=auth()
        )

    absent = api.delete_future_bucket(
        scope=scope, assignment_id="ra-1", period_start="2026-11-01", auth_context=auth()
    )
    assert absent["deleted"] is False


def test_a_bucket_without_a_planned_cell_is_refused_rather_than_invented():
    _, _, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)

    with pytest.raises(FuturePeriodError) as refused:
        api.plan_future_bucket(
            scope=scope,
            assignment_id="ra-1",
            period_start="2026-10-01",
            planned_units=None,
            remaining_units="2d",
            timescale="week",
            auth_context=auth(),
        )
    assert refused.value.code == "INVALID_BUCKET_ENTRY"


def test_old_period_table_gains_the_new_columns_without_losing_rows():
    """The upgrade path is an ALTER, not a rebuild, so stored spreads survive."""

    connection = sqlite3.connect(":memory:")
    connection.execute(
        """CREATE TABLE p6_resource_assignment_period_value (
          tenant_id TEXT NOT NULL,
          project_id TEXT NOT NULL,
          project_revision INTEGER NOT NULL,
          assignment_id TEXT NOT NULL,
          activity_id TEXT NOT NULL,
          resource_id TEXT NOT NULL,
          period_start TEXT NOT NULL,
          units TEXT NOT NULL,
          cost TEXT NOT NULL,
          PRIMARY KEY (tenant_id, project_id, assignment_id, period_start)
        )"""
    )
    connection.execute(
        "INSERT INTO p6_resource_assignment_period_value VALUES "
        "('tenant-a','project-a',1,'ra-1','act-1','res-1','2026-10-01','7','70')"
    )
    connection.commit()

    repository = SQLiteP6ResourceAssignmentPeriodRepository(connection)

    columns = {
        str(row[1])
        for row in connection.execute(
            "PRAGMA table_info(p6_resource_assignment_period_value)"
        ).fetchall()
    }
    assert {"remaining_units", "remaining_cost", "origin"} <= columns
    stored = repository.get(BackendScope("tenant-a", "project-a", 1), "ra-1", "2026-10-01")
    assert stored.units == Decimal("7")
    assert stored.remaining_units is None
    # A row written before the column existed is reference data, not a typed cell.
    assert stored.origin == "IMPORTED"


# ------------------------------------------------- the conversion and the interval


def test_entered_bucket_converts_through_the_time_period_factors():
    periods = TimePeriods.defaults()
    calendar = CalendarTimePeriodFactors()

    assert parse_bucket_entry(
        "1d", unit_time="hour", periods=periods, calendar=calendar
    ) == Decimal("8")
    assert parse_bucket_entry(
        "1w", unit_time="day", periods=periods, calendar=calendar
    ) == Decimal("5")
    assert parse_bucket_entry(
        "16h", unit_time="day", periods=periods, calendar=calendar
    ) == Decimal("2")
    # A number typed without a unit is already in the column's own unit.
    assert parse_bucket_entry(
        "6", unit_time="hour", periods=periods, calendar=calendar
    ) == Decimal("6")
    # Hours/Month of 160 and a quarter of three months, from the same source.
    assert hours_per_increment("month", periods=periods, calendar=calendar) == Decimal("160")
    assert hours_per_increment("quarter", periods=periods, calendar=calendar) == Decimal("480")


def test_a_cleared_tab_converts_globally_and_a_marked_tab_defers_to_the_calendar():
    cleared = TimePeriods(hours_per_day=10, use_assigned_calendar_hours=False)
    marked = TimePeriods(hours_per_day=8, use_assigned_calendar_hours=True)

    assert parse_bucket_entry(
        "1d", unit_time="hour", periods=cleared, calendar=CalendarTimePeriodFactors()
    ) == Decimal("10")
    assert parse_bucket_entry(
        "1d",
        unit_time="hour",
        periods=marked,
        calendar=CalendarTimePeriodFactors(hours_per_day=6),
    ) == Decimal("6")
    # Marked with no calendar to read stays unresolved instead of falling back to the tab.
    with pytest.raises(FuturePeriodError) as unresolved:
        parse_bucket_entry("1d", unit_time="hour", periods=marked, calendar=None)
    assert unresolved.value.code == "UNRESOLVED_BUCKET_CONVERSION"


def test_buckets_finer_than_the_interval_are_not_editable():
    # PDF p. 248: an interval of Week leaves weekly and coarser buckets editable.
    assert bucket_is_editable(timescale="week", interval="week") is True
    assert bucket_is_editable(timescale="month", interval="week") is True
    assert bucket_is_editable(timescale="financial_period", interval="week") is True
    assert bucket_is_editable(timescale="day", interval="week") is False
    assert bucket_is_editable(timescale="hour", interval="week") is False
    assert bucket_is_editable(timescale="day", interval=DEFAULT_TIME_DISTRIBUTED_INTERVAL) is True
    with pytest.raises(FuturePeriodError) as unknown:
        bucket_is_editable(timescale="fortnight", interval="week")
    assert unknown.value.code == "UNSUPPORTED_BUCKET_TIMESCALE"


def test_write_path_refuses_a_bucket_the_interval_would_gray():
    _, _, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)

    with pytest.raises(FuturePeriodError) as refused:
        api.plan_future_bucket(
            scope=scope,
            assignment_id="ra-1",
            period_start="2026-10-01",
            planned_units="2h",
            timescale="hour",
            interval="day",
            auth_context=auth(),
        )
    assert refused.value.code == "BUCKET_INTERVAL_NOT_EDITABLE"


# ------------------------------------------------------------ spread, link, curve


def test_entered_total_spreads_evenly_over_the_planned_buckets():
    # PDF p. 247: "spread evenly over the budgeted or planned duration of the activity".
    assert spread_total_over_periods("30", ["a", "b", "c"]) == (
        ("a", Decimal("10.000000")),
        ("b", Decimal("10.000000")),
        ("c", Decimal("10.000000")),
    )
    # The remainder lands on the last period, so the buckets still add to the total,
    # which is how resources.loading.spread_units already absorbs rounding.
    buckets = spread_total_over_periods(Decimal("10"), ["a", "b", "c"])
    assert sum(amount for _, amount in buckets) == Decimal("10")

    _, repository, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)
    result = api.spread_future_buckets(
        scope=scope,
        assignment_id="ra-1",
        total_units="3d",
        period_starts=("2026-10-01", "2026-10-08", "2026-10-15"),
        timescale="week",
        auth_context=auth(),
    )
    assert result["total_units"] == "24"
    assert [bucket["units"] for bucket in result["periods"]] == [
        Decimal("8"),
        Decimal("8"),
        Decimal("8"),
    ]
    assert repository.list(scope, "ra-1") and all(
        bucket.origin == "MANUAL" for bucket in repository.list(scope, "ra-1")
    )


def test_the_link_option_mirrors_the_two_fields_only_for_not_started_work():
    # PDF p. 247: the mirror is stated for a not started activity, and "the reverse is
    # also true".
    assert linked_bucket_pair(
        link_planned_and_at_completion=True,
        not_started=True,
        planned=Decimal("8"),
        remaining=None,
    ) == (Decimal("8"), Decimal("8"))
    assert linked_bucket_pair(
        link_planned_and_at_completion=True,
        not_started=True,
        planned=None,
        remaining=Decimal("6"),
    ) == (Decimal("6"), Decimal("6"))
    assert linked_bucket_pair(
        link_planned_and_at_completion=True,
        not_started=False,
        planned=Decimal("8"),
        remaining=None,
    ) == (Decimal("8"), None)
    assert linked_bucket_pair(
        link_planned_and_at_completion=False,
        not_started=True,
        planned=Decimal("8"),
        remaining=Decimal("3"),
    ) == (Decimal("8"), Decimal("3"))

    _, repository, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)
    api.plan_future_bucket(
        scope=scope,
        assignment_id="ra-1",
        period_start="2026-10-01",
        planned_units="1d",
        timescale="week",
        link_planned_and_at_completion=True,
        not_started=True,
        auth_context=auth(),
    )
    stored = repository.get(scope, "ra-1", "2026-10-01")
    assert stored.units == stored.remaining_units == Decimal("8")


def test_a_typed_bucket_stamps_the_curve_and_an_untouched_one_does_not():
    # PDF p. 245: "the module automatically enters a value of Manual in the assignment's
    # associated Curve column".
    assert assignment_curve(["IMPORTED"]) is None
    assert assignment_curve(["IMPORTED", "MANUAL"]) == "Manual"

    _, _, api = build_api(rate=hourly_rate())
    scope = BackendScope("tenant-a", "project-a", 1)
    plain = api.save_assignment_period(
        P6ResourceAssignmentPeriodValue(
            scope=scope,
            assignment_id="ra-1",
            activity_id="act-1",
            resource_id="res-1",
            period_start="2026-10-01",
            units=Decimal("4"),
            cost=Decimal("40"),
        ),
        auth_context=auth(),
    )
    assert plain["period"]["origin"] == "IMPORTED"

    typed = api.plan_future_bucket(
        scope=scope,
        assignment_id="ra-1",
        period_start="2026-10-08",
        planned_units="4h",
        timescale="week",
        auth_context=auth(),
    )
    assert typed["period"]["curve"] == "Manual"


# ------------------------------------------------------------------ the privilege


def test_edit_future_periods_gates_every_bucket_verb():
    """The privilege the chapter names three times, now on the route it governs."""

    for verb in ("POST", "PUT", "PATCH", "DELETE"):
        route = route_privilege(verb, "/api/projects/p1/p6/resource-assignment-periods", b"{}")
        assert route is not None, verb
        assert route.key == "project.edit_future_periods", verb
        assert route.v26_page == _V26_PAGES["project.edit_future_periods"]
    nested = route_privilege(
        "DELETE", "/api/projects/p1/p6/resource-assignment-periods/ra-1/2026-10-01", b""
    )
    assert nested is not None and nested.key == "project.edit_future_periods"
    # A read stays ungated: the window opens for anyone who can see the project.
    assert route_privilege("GET", "/api/projects/p1/p6/resource-assignment-periods", b"") is None
    assert any(rule.key == "project.edit_future_periods" for rule in GATE_RULES)


def test_the_gate_carries_the_catalogue_wording_the_help_uses():
    """The rule is paired to the box whose text names the two fields and the three verbs."""

    from construction_pm.security_privileges import PRIVILEGE_BY_KEY

    definition = PRIVILEGE_BY_KEY["project.edit_future_periods"]
    assert definition.label_en == "Edit Future Periods"
    assert definition.page == 72
    assert "enter, modify and delete" in definition.summary_en.lower()
    assert "Planned Units" in definition.summary_en
    assert "Remaining (Early) Units" in definition.summary_en
    assert definition.also_requires == (
        "project.add_edit_activities_except_relationships",
    )


# ------------------------------------------------------------------ the transport

import json  # noqa: E402
from datetime import date, datetime, timedelta, timezone  # noqa: E402

from construction_pm.calendar_master_repository import (  # noqa: E402
    CalendarMaster,
    SQLiteCalendarMasterRepository,
)
from construction_pm.p6_schedule_snapshot_publication_api import (  # noqa: E402
    P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION,
    P6ScheduleSnapshotPublicationAPI,
)
from construction_pm.project_schedule_settings_repository import (  # noqa: E402
    ProjectScheduleSettings,
    SQLiteProjectScheduleSettingsRepository,
    _schedule_options_payload,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode  # noqa: E402
from construction_pm.scheduling.calendar_context import CalendarReference  # noqa: E402
from construction_pm.scheduling.calendar_system import CalendarSystem  # noqa: E402
from construction_pm.scheduling.schedule_options import ScheduleOptions  # noqa: E402

from construction_pm.application.project_lifecycle import (  # noqa: E402
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI  # noqa: E402
from construction_pm.backend_p0.transactions import SQLiteTransactionManager  # noqa: E402
from construction_pm.http.project_lifecycle_routes import (  # noqa: E402
    ProjectLifecycleHttpRoutes,
)
from construction_pm.privilege_gates import PRIVILEGE_DENIED, GateDecision  # noqa: E402


class Sessions:
    def __init__(self, session):
        self.session = session

    def get(self, session_id):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def __init__(self):
        self.items = {"p1": ProjectSummary("p1", "t1", "Project One", 2)}

    def get_for_user(self, tenant_id, project_id, user_id):
        return self.items.get(project_id)

    def list_for_user(self, tenant_id, user_id):
        return tuple(self.items.values())


class StubAdministration:
    """The matrix's answer, without an enterprise profile store behind it."""

    def __init__(self, *, mutation_allowed=True, reason="profile-granted"):
        self.mutation_allowed = mutation_allowed
        self.reason = reason
        self.routes: list[object] = []

    def module_gate(self, **kwargs):
        return GateDecision(True, "profile-granted")

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        return GateDecision(
            self.mutation_allowed,
            "profile-granted" if self.mutation_allowed else self.reason,
            route,
        )


def http_routes(*, administration=None, link_planned=False):
    """The mounted route family over one hourly assignment the grid can edit.

    ``link_planned`` is the Project Details > Calculations checkbox the project stores, which
    is what decides whether a typed bucket mirrors into the other series (audit decision D6):
    Help calls it "the project option" on the future-period page itself (engineering-v26
    pages.txt:13519-13528, printed p.52 of 68) and defines it on the Calculations tab
    (pages.txt:39727-39736). The snapshot API is built without a publisher because every leg
    under test reads or writes settings, never a snapshot.
    """

    now = datetime(2026, 9, 30, tzinfo=timezone.utc)
    session = AuthenticatedSession(
        "s1", "u1", "t1", frozenset({"project_admin"}), now + timedelta(hours=1)
    )
    service = ProjectLifecycleService(
        Sessions(session), Projects(), default_project_policy()
    )
    connection = sqlite3.connect(":memory:")
    manager = SQLiteTransactionManager(connection)
    period_repository = SQLiteP6ResourceAssignmentPeriodRepository(connection)
    assignment_service = P6ResourceAssignmentApplicationService(
        SQLiteP6ResourceAssignmentRepository(connection), manager
    )
    period_service = P6ResourceAssignmentPeriodApplicationService(period_repository, manager)
    assignment_service.save(
        P6ResourceAssignment(
            BackendScope("t1", "p1", 2),
            "A-R-1",
            "ACT-1",
            "RES-1",
            units=Decimal("40"),
            **hourly_rate(),
        )
    )
    resources = SQLiteP6ResourceRepository(connection)
    resources.save(P6Resource("t1", "p1", 2, "RES-1", "Crew"))
    project_scope = BackendScope("t1", "p1", 2)
    calendar_repo = SQLiteCalendarMasterRepository(connection)
    calendar_repo.save(
        CalendarMaster(
            scope=project_scope,
            calendar_id="CAL-PROJECT",
            calendar_version="v3",
            kind="working-day",
            name="Project Calendar",
        )
    )
    settings_repo = SQLiteProjectScheduleSettingsRepository(connection)
    settings_repo.save(
        ProjectScheduleSettings(
            scope=project_scope,
            mode=AuthoritativeScheduleMode.DATE_BASED,
            project_calendar=CalendarReference(
                "CAL-PROJECT", "v3", "working-day", CalendarSystem.GREGORIAN
            ),
            project_start=date(2026, 10, 1),
            project_finish=None,
            schedule_options=ScheduleOptions(),
            project_leveling_priority=10,
            link_planned_and_at_completion=link_planned,
        ),
        expected_revision=0,
    )
    routes = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: now})(),
        p6_resource_write_api=P6ResourceWriteAPI(
            period_service,
            default_project_policy(),
            resources,
            assignment_service=assignment_service,
        ),
        administration_api=administration,
        p6_schedule_snapshot_api=P6ScheduleSnapshotPublicationAPI(
            None, default_project_policy(), settings_repo, calendar_repo
        ),
    )
    return routes, period_repository


def settings_body(**overrides):
    """A complete Project Details save, the way the panel that owns the tab sends it."""

    body = {
        "contract_version": P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION,
        "expected_record_revision": 1,
        "mode": "DATE_BASED",
        "project_calendar_id": "CAL-PROJECT",
        "project_calendar_version": "v3",
        "project_calendar_system": CalendarSystem.GREGORIAN.value,
        "project_start": "2026-10-01",
        "project_finish": None,
        "schedule_options": _schedule_options_payload(ScheduleOptions()),
        "project_leveling_priority": 10,
    }
    body.update(overrides)
    return body


def plan_bucket(routes, **overrides):
    payload = {
        "assignment_id": "A-R-1",
        "period_start": "2026-10-01",
        "planned_units": "1d",
        "timescale": "week",
        "not_started": True,
    }
    payload.update(overrides)
    return post(
        routes, "/api/projects/p1/p6/resource-assignment-periods/plan", payload
    )


def post(routes, path, payload):
    return routes.handle(
        "POST", path, cookies={"cp_session": "s1"}, body=json.dumps(payload).encode()
    )


def test_the_route_family_answers_the_three_verbs_of_the_box():
    """PDF p. 492's "enter, modify, and delete" as three HTTP legs on one cell."""

    routes, repository = http_routes()
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods/plan",
        {"assignment_id": "A-R-1", "period_start": "2026-10-01", "planned_units": "1d", "timescale": "week"},
    )
    assert status == 200
    entered = json.loads(raw)
    # PDF p. 248: the typed 1d is stored in the assignment's own Unit/Time.
    assert Decimal(entered["period"]["units"]) == Decimal("8")
    assert entered["period"]["origin"] == "MANUAL"
    assert entered["period"]["curve"] == "Manual"

    status, _, raw = routes.handle(
        "PUT",
        "/api/projects/p1/p6/resource-assignment-periods/A-R-1/2026-10-01",
        cookies={"cp_session": "s1"},
        body=json.dumps({"planned_units": "2d", "timescale": "week"}).encode(),
    )
    assert status == 200
    assert Decimal(json.loads(raw)["period"]["units"]) == Decimal("16")
    assert repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-10-01").units == Decimal("16")

    status, _, raw = routes.handle(
        "DELETE",
        "/api/projects/p1/p6/resource-assignment-periods/A-R-1/2026-10-01",
        cookies={"cp_session": "s1"},
    )
    assert status == 200
    assert json.loads(raw)["deleted"] is True
    assert repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-10-01") is None


def test_a_bucket_finer_than_the_interval_answers_conflict_with_its_own_code():
    """The grayed cell (PDF p. 248) is a refusal of state, not a malformed request."""

    routes, repository = http_routes()
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods/plan",
        {
            "assignment_id": "A-R-1",
            "period_start": "2026-10-01",
            "planned_units": "2h",
            "timescale": "hour",
            "interval": "week",
        },
    )
    assert status == 409
    assert json.loads(raw)["code"] == "BUCKET_INTERVAL_NOT_EDITABLE"
    assert repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-10-01") is None


def test_an_unreadable_cell_reports_the_refusal_the_parser_raised():
    """The two refusals stay distinct: a number with no unit name, then no number at all."""

    routes, _ = http_routes()
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods/plan",
        {"assignment_id": "A-R-1", "period_start": "2026-10-01", "planned_units": "1x", "timescale": "week"},
    )
    assert status == 400
    assert json.loads(raw)["code"] == "UNKNOWN_BUCKET_UNIT"

    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods/plan",
        {"assignment_id": "A-R-1", "period_start": "2026-10-01", "planned_units": "junk", "timescale": "week"},
    )
    assert status == 400
    assert json.loads(raw)["code"] == "INVALID_BUCKET_ENTRY"


def test_the_spread_route_writes_each_bucket_and_adds_up_to_the_entered_total():
    # PDF p. 247: the entered total is "spread evenly over the budgeted or planned
    # duration of the activity", so the served buckets are the total re-divided.
    routes, repository = http_routes()
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods/spread",
        {
            "assignment_id": "A-R-1",
            "total_units": "3d",
            "period_starts": ["2026-10-01", "2026-10-08", "2026-10-15"],
            "timescale": "week",
        },
    )
    assert status == 200
    result = json.loads(raw)
    assert result["kind"] == "resource_assignment_period_spread"
    assert [Decimal(bucket["units"]) for bucket in result["periods"]] == [
        Decimal("8"),
        Decimal("8"),
        Decimal("8"),
    ]
    stored = repository.list(BackendScope("t1", "p1", 2), "A-R-1")
    assert sum(bucket.units for bucket in stored) == Decimal("24")
    assert {bucket.origin for bucket in stored} == {"MANUAL"}


def test_the_matrix_refuses_the_cell_before_the_bucket_is_written():
    """One gate covers the family: a profile without the box cannot type, edit or delete."""

    administration = StubAdministration(mutation_allowed=False, reason="profile-denied")
    routes, repository = http_routes(administration=administration)
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods/plan",
        {"assignment_id": "A-R-1", "period_start": "2026-10-22", "planned_units": "1d", "timescale": "week"},
    )
    assert status == 403
    assert json.loads(raw)["code"] == PRIVILEGE_DENIED
    assert repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-10-22") is None
    assert [route.key for route in administration.routes] == ["project.edit_future_periods"]

    status, _, _ = routes.handle(
        "DELETE",
        "/api/projects/p1/p6/resource-assignment-periods/A-R-1/2026-10-22",
        cookies={"cp_session": "s1"},
    )
    assert status == 403
    assert [route.key for route in administration.routes] == [
        "project.edit_future_periods",
        "project.edit_future_periods",
    ]


def test_the_legacy_post_still_records_a_reference_bucket():
    """The import shape stays untouched: a plain POST is still provenance, not typing."""

    routes, repository = http_routes()
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods",
        {
            "assignment_id": "A-R-1",
            "activity_id": "ACT-1",
            "resource_id": "RES-1",
            "period_start": "2026-11-05",
            "units": "4",
            "cost": "50",
        },
    )
    assert status == 200
    assert json.loads(raw)["period"]["origin"] == "IMPORTED"
    stored = repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-11-05")
    assert stored.origin == "IMPORTED"
    # The grid can still take the bucket over, which is what makes it the user's own.
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/resource-assignment-periods/plan",
        {"assignment_id": "A-R-1", "period_start": "2026-11-05", "planned_units": "6h", "timescale": "week"},
    )
    assert status == 200
    assert Decimal(json.loads(raw)["period"]["units"]) == Decimal("6")
    assert repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-11-05").origin == "MANUAL"


# ------------------------------------------- the Calculations-tab link option (D6)


def test_the_bucket_request_cannot_state_a_project_setting():
    """A typed cell carries the cell, not the project's Calculations checkbox.

    The request-level key was the interim shape; audit decision D6 moved the authority to the
    stored settings record, so a caller that still sends it is refused by name instead of
    quietly overriding the project the way a per-bucket flag would.
    """

    routes, repository = http_routes(link_planned=True)
    status, _, raw = plan_bucket(routes, link_planned_and_at_completion=True)
    assert status == 400
    assert json.loads(raw)["code"] == "LINK_PLANNED_AND_AT_COMPLETION_IS_A_PROJECT_SETTING"
    assert repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-10-01") is None


def test_the_stored_project_option_is_what_mirrors_the_two_fields():
    """Nothing on the request states the link, yet the project's mark still fills the pair.

    pages.txt:13521-13524: "you enter a value in the Planned or Budgeted Units field for a not
    started activity, the module automatically populates the Remaining Units field with the
    same value". The route reads that mark from the settings record it already stores.
    """

    routes, repository = http_routes(link_planned=True)
    status, _, raw = plan_bucket(routes)
    assert status == 200
    period = json.loads(raw)["period"]
    assert Decimal(period["units"]) == Decimal("8")
    assert Decimal(period["remaining_units"]) == Decimal("8")
    stored = repository.get(BackendScope("t1", "p1", 2), "A-R-1", "2026-10-01")
    assert stored.remaining_units == Decimal("8")


def test_an_unmarked_project_option_leaves_the_two_fields_independent():
    """pages.txt:13525-13527: unmarked, "you can enter different values for the same future
    period in the Planned or Budgeted Units and Remaining Units fields"."""

    routes, _ = http_routes(link_planned=False)
    status, _, raw = plan_bucket(routes, remaining_units="3h")
    assert status == 200
    period = json.loads(raw)["period"]
    assert Decimal(period["units"]) == Decimal("8")
    assert Decimal(period["remaining_units"]) == Decimal("3")


def test_the_settings_route_writes_the_link_option_and_reports_it():
    """Project Details > Calculations is the window that owns the checkbox, so its save
    carries the key and the read model answers with it."""

    routes, _ = http_routes(link_planned=False)
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/schedule/settings",
        settings_body(link_planned_and_at_completion=True),
    )
    assert status == 200
    assert json.loads(raw)["link_planned_and_at_completion"] is True

    status, _, raw = routes.handle(
        "GET", "/api/projects/p1/p6/schedule/settings", cookies={"cp_session": "s1"}
    )
    assert status == 200
    assert json.loads(raw)["link_planned_and_at_completion"] is True

    # The mirror now drives the grid without the request saying anything about it.
    status, _, raw = plan_bucket(routes)
    assert status == 200
    assert Decimal(json.loads(raw)["period"]["remaining_units"]) == Decimal("8")


def test_a_settings_save_that_omits_the_key_keeps_the_stored_mark():
    """Tools > Level Resources posts the same record for its own priority.

    An absent key means "this window does not speak to that field", so preserving the stored
    value is what keeps a leveling run from silently unchecking a project option it never
    displays; a v1-era record with no value at all still reads as Help's unmarked box.
    """

    routes, _ = http_routes(link_planned=True)
    status, _, raw = post(
        routes,
        "/api/projects/p1/p6/schedule/settings",
        settings_body(project_leveling_priority=42),
    )
    assert status == 200
    saved = json.loads(raw)
    assert saved["project_leveling_priority"] == 42
    assert saved["link_planned_and_at_completion"] is True


def test_a_non_boolean_link_option_is_refused_rather_than_coerced():
    """"null means keep the stored value" would let a mistaken sender uncheck the box, so a
    present key must be the checkbox's own state."""

    routes, _ = http_routes(link_planned=True)
    for value in ("yes", 1, None):
        status, _, raw = post(
            routes,
            "/api/projects/p1/p6/schedule/settings",
            settings_body(link_planned_and_at_completion=value),
        )
        assert status == 400, value
        assert json.loads(raw)["code"] == "LINK_PLANNED_AND_AT_COMPLETION_MUST_BE_BOOLEAN"
    # Nothing was written, so the project still carries the mark it had.
    status, _, raw = routes.handle(
        "GET", "/api/projects/p1/p6/schedule/settings", cookies={"cp_session": "s1"}
    )
    assert json.loads(raw)["link_planned_and_at_completion"] is True
