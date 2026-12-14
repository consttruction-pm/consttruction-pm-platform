"""SCH-007 leg A: one real calculation feeds both leveling ledgers.

Help G57535-02, "Leveling resources on Task, Resource Dependent, and WBS summary
activities", printed page 40 of 61 (PDF page 302), index 302:

    "If you level a Resource Dependent type activity with a combination of driving
    and nondriving resources, and the driving resource succeeds in finding
    availability, while the nondriving resource fails, the nondriving assignment
    dates will be delayed based on where the driving resources are placed. ... If
    any resource assignment fails leveling, it is noted in the leveling report, even
    in cases where the driving resources succeed."

That case describes a run whose activity *did* move -- the driving side succeeded --
so the activity-level conflict ledger has nothing to note: its whole deferral rule is
"a conflict on an activity that took no accepted shift". Before this unit the log
therefore had no way to say that the run failed at all. This file proves the missing
half through the real chain, with no stub in it:

* :func:`evaluate_schedule_snapshot` runs a persisted snapshot that carries Resource
  Dependent assignment facts, so the Shared Core's placement ledger is produced by the
  same call as the leveling shifts;
* the evaluator's own ``leveling_recorder`` seam receives :class:`LevelingRunFacts`;
* :meth:`LevelingLogService.sink` turns those facts into a register row in the real
  SQLite store, and the note is read back out of the stored document;
* the mounted ``/p6/leveling-log`` route answers with the same note, which is the seam
  the leveling-log window reads -- a served body, not a painted page.

Nothing here asserts a window: there is no Preview browser session in this pass, and
the leveling-log window's rendering is a separate claim.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.leveling_log_routes import LevelingLogHttpRoutes
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.leveling_log import LevelingLogError, LevelingRunFacts
from construction_pm.leveling_log_api import LevelingLogService, log_id_for
from construction_pm.leveling_log_persistence import SQLiteLevelingLogStore
from construction_pm.schedule_evaluator import evaluate_schedule_snapshot
from construction_pm.schedule_input_snapshot_repository import build_snapshot
from construction_pm.scheduling.activity import Activity, ActivityType
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
)
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.resource_dependent import (
    ResourceDependentDemandPeriod,
    ResourceDependentDriverFact,
)
from construction_pm.scheduling.resource_dependent_placement import (
    ASSIGNMENT_FAILED,
    PLACEMENT_FAILED,
)
from construction_pm.scheduling.resource_leveling import (
    BackwardLevelingActivity,
    LevelingActivity,
    ResourceCapacity,
    ResourceDemand,
    ResourceLevelingOptions,
)
from construction_pm.scheduling.schedule_options import ScheduleOptions

# The HTTP half reuses the mount and the stubbed session the route suite already stands
# up, the way ``tests/test_admin_consent_notices_v26.py`` reuses ``_request`` from
# ``tests/test_user_directory_http.py``: the point of this test is the route's answer, not
# another copy of its scaffolding.
from tests.test_leveling_log_routes import LL, _LifecycleStub, _StubSessions, _request

TENANT = "T-1"
# The tenant the route suite's stub session is authorized for; the register is scoped, so
# the row has to be written under the scope the mounted route will read it back from.
HTTP_TENANT = "t1"
PROJECT = "P-1"
REVISION = 7
NOW = datetime(2026, 10, 25, tzinfo=timezone.utc)
CAPACITY_HASH = "b" * 64


def _levels(rows):
    forward = tuple(
        LevelingActivity(
            activity_id=activity_id,
            start=date(2026, 10, 19),
            finish=date(2026, 10, 19),
            total_float=total_float,
            resource_demands=tuple(
                ResourceDemand(resource_id, date(2026, 10, 19), Decimal(units))
                for resource_id, units in demands
            ),
        )
        for activity_id, total_float, demands in rows
    )
    return SchedulerLevelingInput(
        forward_activities=forward,
        backward_activities=tuple(
            BackwardLevelingActivity(
                activity_id=row.activity_id,
                early_start=row.start,
                early_finish=row.finish,
                late_start=row.start,
                late_finish=row.finish,
                resource_demands=row.resource_demands,
                total_float=row.total_float,
            )
            for row in forward
        ),
        # R-1 is over-allocated on 2026-10-19 because A and RD-1 each need all 8 units
        # of that day's capacity. R-FLEX has half a day, every day, which is what
        # starves the nondriving assignment below.
        capacities=(
            ResourceCapacity("R-1", date(2026, 10, 19), Decimal("8"), "RC-1", "v1", CAPACITY_HASH),
            ResourceCapacity("R-1", date(2026, 10, 20), Decimal("8"), "RC-1", "v1", CAPACITY_HASH),
            ResourceCapacity("R-FLEX", date(2026, 10, 19), Decimal("4"), "RC-1", "v1", CAPACITY_HASH),
            ResourceCapacity("R-FLEX", date(2026, 10, 20), Decimal("4"), "RC-1", "v1", CAPACITY_HASH),
            ResourceCapacity("R-FLEX", date(2026, 10, 21), Decimal("4"), "RC-1", "v1", CAPACITY_HASH),
        ),
        options=ResourceLevelingOptions(level_all_resources=True),
    )


def _flex_fact() -> ResourceDependentDriverFact:
    """A nondriving Resource Dependent assignment needing 8 units at 8 units/day."""

    return ResourceDependentDriverFact(
        assignment_id="AS-FLEX",
        activity_id="RD-1",
        resource_id="R-FLEX",
        calendar_id="RC-1",
        calendar_version="v1",
        unit_of_measure="labor-unit",
        planned_units=Decimal("8"),
        is_driving=False,
        units_per_time=Decimal("8"),
        units_per_time_period="day",
        hours_per_units_time_period=Decimal("8"),
        demand_periods=(ResourceDependentDemandPeriod(date(2026, 10, 19), Decimal("8")),),
    )


def _fixture():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    scope = BackendScope(TENANT, PROJECT, REVISION)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-ASSIGN-DEFERRAL",
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=REVISION,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(
            Activity("A", 1),
            Activity("B", 1),
            Activity("RD-1", 1, activity_type=ActivityType.RESOURCE_DEPENDENT),
        ),
        relationships=(),
        activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(level_all_resources=True),
        project_start=date(2026, 10, 19),
        resource_dependent_assignment_facts=(_flex_fact(),),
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
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    store = SQLiteLevelingLogStore(connection)
    store.initialize()
    class Clock:
        def now(self) -> datetime:
            return NOW

    service = LevelingLogService(store=store, clock=Clock())
    return {
        "connection": connection,
        "scope": scope,
        "snapshot": snapshot,
        "context": context,
        "registry": registry,
        "store": store,
        "service": service,
    }


@contextmanager
def _closed(fixture):
    try:
        yield fixture
    finally:
        fixture["connection"].close()


def _run(fixture, recorder):
    return evaluate_schedule_snapshot(
        fixture["snapshot"],
        fixture["context"],
        fixture["registry"],
        leveling_input=_levels(
            # A cannot move (zero float) and RD-1 can (four days), so the leveled
            # schedule leaves A holding the overloaded day and shifts RD-1 to the
            # next one. R-FLEX carries no leveled demand at all: a nondriving
            # assignment is placed into the window afterwards, which is exactly why
            # the activity-level conflict ledger never sees it fail.
            (("A", 0, (("R-1", "8"),)), ("RD-1", 4, (("R-1", "8"),)))
        ),
        leveling_recorder=recorder,
    )


def test_the_same_run_levels_its_activity_and_fails_an_assignment_on_it():
    """The precondition index 302 describes, taken from the engine rather than asserted.

    The overloaded R-1 day is resolved by moving an activity, RD-1 keeps its date, and
    the nondriving Resource Dependent assignment on RD-1 cannot place in any window. If
    this stops being true the witness below proves nothing, so it is checked on its own.
    """

    seen: list[LevelingRunFacts] = []
    fixture = _fixture()
    with _closed(fixture):
        result = _run(fixture, seen.append)
        placement = result.resource_dependent_placement
        assert placement is not None
        assert placement.status == PLACEMENT_FAILED
        assert len(placement.failed_assignments) == 1
        row = placement.failed_assignments[0]
        assert row.assignment_id == "AS-FLEX"
        assert row.status == ASSIGNMENT_FAILED
        assert row.is_driving is False
        assert row.diagnostic_code.startswith("RESOURCE_DEPENDENT_")
        assert row.start is None and row.finish is None
        # The payload the client is answered with says the same thing, and it is the
        # same object the log is built from rather than a second reading of it.
        payload = placement.to_payload()
        assert payload["failed_assignment_count"] == 1
        assert payload["assignments"]["AS-FLEX"]["diagnostic_code"] == row.diagnostic_code
        # The driving side of the calculation did succeed: dates moved, so this is not
        # a run that refused to produce a schedule.
        assert len(seen) == 1
        facts = seen[0]
        assert facts.outcome == "recorded"
        assert facts.resource_dependent_placement is placement
        moved = {
            shift.activity_id for shift in facts.forward_shifts if shift.shift_working_days > 0
        }
        assert moved == {"A"}
        # The one conflict the activity ledger saw is R-1 on 2026-10-19, and it belongs
        # to the activity that moved, so the deferral rule suppresses it. That is the
        # whole gap: this run had no note of any kind to offer about a failed resource.
        assert [
            (conflict.resource_id, conflict.period) for conflict in facts.conflicts_before
        ] == [("R-1", date(2026, 10, 19))]
        assert tuple(facts.residual_over_allocations) == ()


def test_the_failed_assignment_is_logged_although_the_conflict_ledger_cannot_see_it():
    seen: list[LevelingRunFacts] = []
    fixture = _fixture()
    with _closed(fixture):
        _run(fixture, seen.append)
        facts = seen[0]
        # Before this unit the same run produced an empty deferral list: the conflict
        # ledger saw only R-1, its activity moved, and R-FLEX carries no leveled demand
        # at all. The log reported a clean run over a failure it held in its own payload.
        assert facts.resource_dependent_placement is not None
        failed = facts.resource_dependent_placement.failed_assignments[0]

        fixture["service"].sink(
            facts, tenant_id=TENANT, project_id=PROJECT, actor_user_id="U-1"
        )
        log, _ = fixture["store"].get(
            tenant_id=TENANT,
            project_id=PROJECT,
            log_id=log_id_for(
                tenant_id=TENANT,
                project_id=PROJECT,
                calculation_run_identity=facts.calculation_run_identity,
            ),
        )
        assert [
            (item.activity_id, item.resource_id, item.reason) for item in log.deferred
        ] == [("RD-1", "R-FLEX", "assignment-placement-failed")]
        note = log.deferred[0]
        # Every field is the same run's own row value, copied rather than inferred.
        assert note.assignment_id == failed.assignment_id == "AS-FLEX"
        assert note.is_driving is failed.is_driving is False
        assert note.diagnostic_code == failed.diagnostic_code
        assert (
            note.diagnostic_code
            == "RESOURCE_DEPENDENT_NONDRIVING_CAPACITY_EXHAUSTED"
        )
        # The core could not compute a fitting early or late window for this assignment
        # at all, so the note is anchored on the activity date the row itself carries --
        # the last honest date available, not a date this run was asked to invent.
        assert failed.early_start is None and failed.late_start is None
        assert note.period == failed.activity_start.isoformat() == "2026-10-19"
        assert note.excess == str(failed.total_units) == "8"  # the assignment's units
        # RD-1 is a leveling candidate, so its float is in the ledger and the note reads
        # it from there; nothing about it is invented.
        assert note.total_float == 4
        assert note.still_over_allocated is False
        # The verdict stays "feasible": the leveled activity schedule really does fit.
        # The note is what stops that word from reading as "nothing failed".
        assert log.feasibility.verdict == "feasible"
        assert log.feasibility.conflict_count == 1
        assert log.feasibility.deferred_activity_count == 1
        stored = log.as_document()["deferred"][0]
        assert stored["assignment_id"] == "AS-FLEX"
        assert stored["is_driving"] is False
        assert stored["diagnostic_code"] == note.diagnostic_code


def test_the_note_belongs_to_what_the_run_asserts_not_to_a_later_restatement():
    """A replay is the same row; the same run with a different ledger is a conflict.

    The register's whole promise is that a row is evidence about one calculation run.
    So resubmitting identical facts must not fork it, and a document that drops the
    assignment note while keeping the run identity is two disagreeing claims about one
    run -- which is a conflict worth raising, not an update worth applying.
    """

    fixture = _fixture()
    with _closed(fixture):
        seen: list[LevelingRunFacts] = []
        _run(fixture, seen.append)
        facts = seen[0]
        log_id = log_id_for(
            tenant_id=TENANT,
            project_id=PROJECT,
            calculation_run_identity=facts.calculation_run_identity,
        )
        fixture["service"].sink(facts, tenant_id=TENANT, project_id=PROJECT, actor_user_id="U-1")
        assert len(fixture["store"].list_logs(tenant_id=TENANT, project_id=PROJECT)) == 1
        first, _ = fixture["store"].get(
            tenant_id=TENANT, project_id=PROJECT, log_id=log_id
        )

        replay = fixture["service"].record_run(
            tenant_id=TENANT,
            project_id=PROJECT,
            actor_user_id="U-1",
            run=first.run,
            leveling_input=facts.leveling_input,
            forward_shifts=facts.forward_shifts,
            backward_shifts=facts.backward_shifts,
            conflicts_before=facts.conflicts_before,
            residual_over_allocations=facts.residual_over_allocations,
            resource_dependent_placement=facts.resource_dependent_placement,
        )
        assert replay["created"] is False
        assert replay["log"]["log_id"] == log_id
        assert len(fixture["store"].list_logs(tenant_id=TENANT, project_id=PROJECT)) == 1

        # The same run, with the assignment ledger withheld: a different assertion.
        stripped = LevelingRunFacts(
            **{**facts.__dict__, "resource_dependent_placement": None}
        )
        assert stripped.resource_dependent_placement is None
        with pytest.raises(LevelingLogError) as refused:
            fixture["service"].sink(
                stripped, tenant_id=TENANT, project_id=PROJECT, actor_user_id="U-1"
            )
        assert refused.value.code == "LEVELING_LOG_RUN_CONFLICT"

        # The row is untouched by the refused write, and it still carries the note.
        again, _ = fixture["store"].get(tenant_id=TENANT, project_id=PROJECT, log_id=log_id)
        assert again.content_hash() == first.content_hash()
        assert [item.reason for item in again.deferred] == ["assignment-placement-failed"]


def test_the_sink_records_nothing_that_no_run_produced():
    """With the placement ledger withheld, this run leaves no note of anything at all.

    That empty list is the gap this unit closes, stated from the other side: the log is
    still incapable of inventing a deferral that no engine object reported.
    """

    fixture = _fixture()
    with _closed(fixture):
        seen: list[LevelingRunFacts] = []
        _run(fixture, seen.append)
        facts = seen[0]
        bare = LevelingRunFacts(**{**facts.__dict__, "resource_dependent_placement": None})
        fixture["service"].sink(bare, tenant_id=TENANT, project_id=PROJECT, actor_user_id="U-1")
        log, _ = fixture["store"].get(
            tenant_id=TENANT,
            project_id=PROJECT,
            log_id=log_id_for(
                tenant_id=TENANT,
                project_id=PROJECT,
                calculation_run_identity=facts.calculation_run_identity,
            ),
        )
        assert log.deferred == ()
        assert log.feasibility.deferred_activity_count == 0
        assert log.feasibility.verdict == "feasible"
        assert log.run.calculation_run_identity == facts.calculation_run_identity


def test_the_note_reaches_the_window_through_the_http_seam_that_serves_it():
    """The row the register stored is the row the leveling-log route answers with.

    ``GET /p6/leveling-log/<id>`` serves ``LevelingLog.as_document()`` with no field
    list of its own (:meth:`construction_pm.leveling_log_api.LevelingLogService.open_log`),
    and the export wraps that same document, so neither seam could quietly drop a new
    key. That is an argument, not a witness; this test is the witness. It asks the mounted
    route for the log the real chain wrote and reads the assignment note out of the
    response body the window would render -- identity, driving flag and diagnostic code
    included.
    """

    fixture = _fixture()
    app = ProjectLifecycleWsgiApp(
        _LifecycleStub(),
        extra_routes=(
            LevelingLogHttpRoutes(service=fixture["service"], sessions=_StubSessions()),
        ),
    )
    with _closed(fixture):
        seen: list[LevelingRunFacts] = []
        _run(fixture, seen.append)
        facts = seen[0]
        # The route's own authorization surface is tenant ``t1``/project ``P-1``, so the
        # row is recorded under the scope the window will read it back from.
        fixture["service"].sink(
            facts, tenant_id=HTTP_TENANT, project_id=PROJECT, actor_user_id="u1"
        )
        log_id = log_id_for(
            tenant_id=HTTP_TENANT,
            project_id=PROJECT,
            calculation_run_identity=facts.calculation_run_identity,
        )
        status, opened, _ = _request(app, "GET", f"{LL}/{log_id}")
        assert status == "200 OK", opened
        assert opened["log"]["deferred"] == [
            {
                "activity_id": "RD-1",
                "resource_id": "R-FLEX",
                "period": "2026-10-19",
                "reason": "assignment-placement-failed",
                "excess": "8",
                "total_float": 4,
                "still_over_allocated": False,
                "assignment_id": "AS-FLEX",
                "is_driving": False,
                "diagnostic_code": "RESOURCE_DEPENDENT_NONDRIVING_CAPACITY_EXHAUSTED",
            }
        ]
        # The list row the window shows first, and the portable export, carry it too.
        status, listing, _ = _request(app, "GET", LL)
        assert status == "200 OK", listing
        assert listing["logs"][0]["deferred_activity_count"] == 1
        status, exported, _ = _request(app, "GET", f"{LL}/{log_id}/export")
        assert status == "200 OK", exported
        assert exported["log"]["deferred"][0]["assignment_id"] == "AS-FLEX"
        assert exported["log"]["deferred"][0]["is_driving"] is False
