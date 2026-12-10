"""PRO-001 over the *real* stores: the dialog's Apply against SQLite rows.

No stub stands in for the part that matters. The three stores the family reads and writes are
the real SQLite repositories over one shared connection — project schedule settings (the data
date), the Activity Master rows, resource assignments — plus the append-only receipt register,
and the early dates come through the same adapter shape the published schedule FACT projection
returns (``activities`` keyed by activity id with ``start``/``finish``/``early_finish``). So a
pass means:

* pressing Apply writes exactly the rows the plan promised, moves the project's data date to
  the New Data Date, and banks one immutable receipt, in one transaction;
* a receipt read back still matches the hash it was written with;
* a plan that cannot see the schedule refuses the row instead of inventing a date;
* a register that refuses the receipt rolls the data date back with it.

Help basis (G57535-02 Ch.14, printed "Page 181 of 187" and "Page 182 of 187"): Apply sets
Actual Start from Planned Start, sets Remaining Duration to Early Finish − New Data Date and
Actual Duration to Original − Remaining, sets Actual Units to Units Percent Complete × At
Complete Units, sets Actual Finish from Planned Finish, and "changes Current Data date to the
New Data Date you specify".
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettings,
    SQLiteProjectScheduleSettingsRepository,
)
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatus,
    ActivityStatusCode,
    PercentCompleteType,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.calendar_context import CalendarReference
from construction_pm.scheduling.calendar_system import CalendarSystem
from construction_pm.scheduling.schedule_options import ScheduleOptions
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.update_progress import (
    FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH,
    FORMULA_ACTUAL_START_FROM_PLANNED_START,
    LIMIT_SCHEDULE_FACTS_MISSING,
    RECALCULATE_ALWAYS,
    SCOPE_ALL_HIGHLIGHTED,
    SCOPE_SELECTED,
    UpdateProgressError,
)
from construction_pm.update_progress_api import (
    P6_UPDATE_PROGRESS_CONTRACT,
    UpdateProgressService,
    facts_from_schedule_data,
)
from construction_pm.update_progress_persistence import (
    SQLiteUpdateProgressRunStore,
    UpdateProgressPersistenceError,
)

SCOPE = BackendScope("tenant-1", "project-1", 7)


def settings(data_date: date = date(2026, 1, 15)) -> ProjectScheduleSettings:
    return ProjectScheduleSettings(
        scope=SCOPE,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference(
            "CAL-PROJECT", "v3", "working-day", CalendarSystem.GREGORIAN
        ),
        project_start=date(2026, 1, 1),
        project_finish=date(2026, 3, 31),
        schedule_options=ScheduleOptions(data_date=data_date),
        project_leveling_priority=23,
    )


def row(activity_id: str, **kwargs) -> ActivityMaster:
    values: dict = dict(
        scope=SCOPE,
        activity_id=activity_id,
        name=f"activity {activity_id}",
        duration_value=Decimal("20"),
        duration_unit=DurationUnit.WORKING_DAY,
        duration_type=ActivityDurationType.FIXED_UNITS,
        remaining_duration=10,
        original_duration=20,
        status=ActivityStatus.NOT_STARTED,
        status_code=ActivityStatusCode.PLANNED,
        percent_complete_type=PercentCompleteType.DURATION,
    )
    values.update(kwargs)
    return ActivityMaster(**values)


SCHEDULE_DATA = {
    "project_finish": "2026-03-31",
    "activities": {
        "A100": {
            "start": "2026-01-05",
            "finish": "2026-02-05",
            "early_start": "2026-01-05",
            "early_finish": "2026-02-05",
            "late_start": "2026-01-08",
            "late_finish": "2026-02-08",
        },
        "A200": {
            "start": "2026-01-10",
            "finish": "2026-01-20",
            "early_start": "2026-01-10",
            "early_finish": "2026-01-20",
            "late_start": "2026-01-10",
            "late_finish": "2026-01-20",
        },
        "A400": {
            "start": "2026-01-06",
            "finish": "2026-01-12",
            "early_start": "2026-01-06",
            "early_finish": "2026-01-12",
            "late_start": "2026-01-06",
            "late_finish": "2026-01-12",
        },
        "A300": {
            "start": "2026-02-20",
            "finish": "2026-03-05",
            "early_start": "2026-02-20",
            "early_finish": "2026-03-05",
            "late_start": "2026-02-25",
            "late_finish": "2026-03-10",
        },
    },
}


class _Stores:
    def __init__(self, *, with_facts: bool = True, fail_run_insert: bool = False) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.activities = SQLiteActivityMasterRepository(self.connection)
        self.settings = SQLiteProjectScheduleSettingsRepository(self.connection)
        self.assignments = SQLiteP6ResourceAssignmentRepository(self.connection)
        self.runs = SQLiteUpdateProgressRunStore(self.connection)
        self.runs.initialize()
        # SQLiteProjectScheduleSettingsRepository opens a project's register at record_revision 1,
        # so the dialog's compare-and-set baseline is read back instead of assumed.
        self.revision = self.settings.save(settings()).record_revision
        # Percent Complete Type = Units is what makes Help's third bullet computable: Actual
        # Units = Units Percent Complete x At Complete Units, and At Complete Units is the
        # assignment's own Actual + Remaining (Units tab definition).
        self.activities.save(
            row("A100", percent_complete_type=PercentCompleteType.UNITS, percent_complete=40)
        )
        # Fixed Duration & Units is the duration-driven branch: under "based on the activity
        # duration type" its units stay put, under "always recalculate" they do not. Without a
        # row on this branch the switch would be recorded but never observable.
        self.activities.save(row("A200", duration_type=ActivityDurationType.FIXED_DURATION_UNITS))
        self.activities.save(row("A300"))
        self.activities.save(
            row(
                "A400",
                status=ActivityStatus.COMPLETED,
                actual_start=date(2026, 1, 6),
                actual_finish=date(2026, 1, 12),
                percent_complete=100,
                remaining_duration=0,
            )
        )
        self.assignments.upsert(
            P6ResourceAssignment(
                scope=SCOPE,
                assignment_id="RA1",
                activity_id="A100",
                resource_id="elec",
                units=Decimal("40"),
                actual_units=Decimal("0"),
                remaining_units=Decimal("20"),
            )
        )
        # Seeding has to end on a committed boundary: the service joins an ambient transaction
        # instead of opening a second one, so an uncommitted seed would make a rolled-back Apply
        # still readable and the recovery assertion below would prove nothing.
        self.connection.commit()
        self.facts_calls: list = []
        self.fail_run_insert = fail_run_insert
        self.service = UpdateProgressService(
            settings=self.settings,
            activities=self.activities,
            assignments=self.assignments,
            runs=self._runs(),
            facts=None if not with_facts else self._facts,
            connection=self.connection,
            clock=lambda: datetime(2026, 2, 1, 9, 0, tzinfo=timezone.utc),
        )

    def _runs(self):
        if not self.fail_run_insert:
            return self.runs

        class _Refusing:
            def __init__(self, inner):
                self._inner = inner

            def insert(self, payload):
                raise UpdateProgressPersistenceError("UPDATE_PROGRESS_RUN_DUPLICATE", {})

            def get(self, scope, run_id):
                return self._inner.get(scope, run_id)

            def list_rows(self, scope, *, limit=50):
                return self._inner.list_rows(scope, limit=limit)

        return _Refusing(self.runs)

    def _facts(self, scope, auth_context=None):
        self.facts_calls.append((scope, auth_context))
        return facts_from_schedule_data(SCHEDULE_DATA)


def test_the_dialog_row_carries_the_two_data_dates_and_the_revision() -> None:
    stores = _Stores()
    payload = stores.service.row(SCOPE, project_name="Project One")
    assert payload["kind"] == "p6_update_progress_row"
    assert payload["current_data_date"] == "2026-01-15"
    assert payload["settings_revision"] == stores.revision == 1
    assert payload["activity_count"] == 4
    assert [mode["value"] for mode in payload["scope_modes"]] == [
        SCOPE_ALL_HIGHLIGHTED,
        SCOPE_SELECTED,
    ]
    assert payload["help"]["dialog"].startswith('Ch.14 "Update Progress dialog box"')


def test_the_catalogue_names_the_switches_the_help_dialog_has() -> None:
    catalogue = _Stores().service.catalogue()
    assert catalogue["scope_modes"] == [SCOPE_ALL_HIGHLIGHTED, SCOPE_SELECTED]
    assert "always" in catalogue["recalculate_modes"]
    assert "actual_units_is_percent_complete_times_at_complete" in catalogue["formulas"]
    assert any(
        "spotlight" in note.lower() for note in catalogue["not_implemented"]
    ), catalogue["not_implemented"]


def test_counts_answers_both_radio_buttons_before_either_is_chosen() -> None:
    stores = _Stores()
    counts = stores.service.counts(SCOPE, new_data_date="2026-01-31")
    assert counts["highlighted"] == 2  # A100 and A200 straddle the window
    # A300 starts after the New Data Date and A400 finished before the old data date, so Help's
    # "activities that fall between the last data date and the new data date" leaves both out.
    assert counts["refused"] == 2
    assert counts["facts_source"] == "published-schedule-facts"


def test_a_plan_names_the_window_and_promises_the_four_effects() -> None:
    stores = _Stores()
    plan = stores.service.plan(SCOPE, new_data_date="2026-01-31")
    rows = {r.activity_id: r for r in plan.rows if r.in_scope}
    assert set(rows) == {"A100", "A200"}
    a100 = rows["A100"]
    assert a100.after["actual_start"] == "2026-01-05"
    assert a100.after["remaining_duration"] == 5
    assert a100.after["actual_duration"] == 15
    assert FORMULA_ACTUAL_START_FROM_PLANNED_START in a100.formulas
    a200 = rows["A200"]
    assert a200.after["actual_finish"] == "2026-01-20"
    assert a200.after["remaining_duration"] == 0
    assert FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH in a200.formulas
    refused = {r.activity_id: r for r in plan.rows if not r.in_scope}
    assert refused["A300"].scope_reason == "UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE"
    assert refused["A400"].scope_reason == "UPDATE_PROGRESS_FINISHED_BEFORE_DATA_DATE"


def test_a_project_without_readable_facts_refuses_every_row() -> None:
    """The early dates are not on the activity row, so an unreadable projection cannot be
    replaced by a guess from the master."""

    stores = _Stores(with_facts=False)
    with pytest.raises(UpdateProgressError) as exc:
        stores.service.plan(SCOPE, new_data_date="2026-01-31")
    assert exc.value.code == "UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING"
    counts = stores.service.counts(SCOPE, new_data_date="2026-01-31")
    assert counts["highlighted"] == 0 and counts["facts"] == 0


def test_apply_writes_the_promised_rows_the_units_and_the_data_date() -> None:
    stores = _Stores()
    receipt = stores.service.run(
        SCOPE,
        new_data_date="2026-01-31",
        expected_settings_revision=stores.revision,
        actor_user_id="user-1",
    )
    assert receipt["kind"] == "p6_update_progress_run"
    assert receipt["applied"]["activities_updated"] == 2  # A400 is already finished
    assert receipt["applied"]["data_date_moved_to"] == "2026-01-31"
    assert receipt["applied"]["assignment_units_updated"] == 1
    a100 = stores.activities.get(SCOPE, "A100")
    assert a100.actual_start == date(2026, 1, 5)
    assert a100.remaining_duration == 5
    a300 = stores.activities.get(SCOPE, "A300")
    assert a300.actual_start is None and a300.remaining_duration == 10
    assignment = stores.assignments.get(SCOPE, "RA1")
    assert assignment.actual_units == Decimal("8.0")
    assert assignment.remaining_units == Decimal("12.0")
    moved = stores.settings.get(SCOPE)
    assert moved.schedule_options.data_date == date(2026, 1, 31)
    assert moved.record_revision == stores.revision + 1


def test_always_recalculate_is_recorded_on_the_request_not_guessed_per_row() -> None:
    """The switch is honoured per request, and the difference is visible on the duration-driven
    row: the same plan over the same window treats A200 as units only because the client asked."""

    stores = _Stores()
    by_type = stores.service.plan(SCOPE, new_data_date="2026-01-31")
    always = stores.service.plan(
        SCOPE, new_data_date="2026-01-31", recalculate_mode=RECALCULATE_ALWAYS
    )
    def treated(plan):
        return {row.activity_id: row.treated_as_units for row in plan.rows if row.in_scope}

    assert treated(by_type) == {"A100": True, "A200": False}
    assert treated(always) == {"A100": True, "A200": True}
    assert [r.scope_reason for r in by_type.rows if r.in_scope] == [
        r.scope_reason for r in always.rows if r.in_scope
    ]
    receipt = stores.service.run(
        SCOPE,
        new_data_date="2026-01-31",
        recalculate_mode=RECALCULATE_ALWAYS,
        expected_settings_revision=stores.revision,
        actor_user_id="user-1",
    )
    assert receipt["recalculate_mode"] == RECALCULATE_ALWAYS
    assert receipt["plan"]["recalculate_mode"] == RECALCULATE_ALWAYS


def test_the_selected_scope_only_touches_the_ids_the_client_sent() -> None:
    """The dialog asks for one activity and the window hands it that one, in that order, even
    when the spotlight rule would have picked a different pair."""

    stores = _Stores()
    plan = stores.service.plan(
        SCOPE, new_data_date="2026-01-31", scope_mode=SCOPE_SELECTED, selected_ids=["A300", "A100"]
    )
    # "Only the activities that have been selected" is the client's list, in the client's order:
    # the spotlight window does not second-guess it, which is why A300 is a row here at all.
    assert [r.activity_id for r in plan.rows if r.in_scope] == ["A300", "A100"]
    assert all(not r.in_scope for r in plan.rows if r.activity_id in {"A200", "A400"})
    receipt = stores.service.run(
        SCOPE,
        new_data_date="2026-01-31",
        scope_mode=SCOPE_SELECTED,
        selected_ids=["A300"],
        expected_settings_revision=stores.revision,
        actor_user_id="user-1",
    )
    assert receipt["updated_activity_ids"] == ["A300"]
    assert stores.activities.get(SCOPE, "A300").remaining_duration == 33
    assert stores.activities.get(SCOPE, "A100").actual_start is None


def test_a_stale_settings_revision_is_refused_before_anything_is_read() -> None:
    stores = _Stores()
    stores.settings.save(settings(date(2026, 1, 16)), expected_revision=stores.revision)
    with pytest.raises(UpdateProgressError) as exc:
        stores.service.plan(
            SCOPE, new_data_date="2026-01-31", expected_settings_revision=stores.revision
        )
    assert exc.value.code == "UPDATE_PROGRESS_SETTINGS_STALE"
    assert exc.value.detail["record_revision"] == stores.revision + 1


def test_a_data_date_that_does_not_move_forward_is_refused() -> None:
    stores = _Stores()
    with pytest.raises(UpdateProgressError) as exc:
        stores.service.plan(SCOPE, new_data_date="2026-01-15")
    assert exc.value.code == "UPDATE_PROGRESS_DATA_DATE_NOT_FORWARD"


def test_the_receipt_is_stored_and_verifies_against_its_own_hash() -> None:
    stores = _Stores()
    receipt = stores.service.run(
        SCOPE,
        new_data_date="2026-01-31",
        expected_settings_revision=stores.revision,
        actor_user_id="user-1",
    )
    stored = stores.runs.get(SCOPE, receipt["run_id"])
    assert stored["verified"] is True
    assert stored["content_sha256"] == receipt["content_sha256"]
    assert stored["plan"]["counts"]["changed"] == 2
    listed = stores.runs.list_rows(SCOPE, limit=10)
    assert [r["run_id"] for r in listed] == [receipt["run_id"]]
    assert "plan_payload" not in listed[0]


def test_a_register_read_back_is_the_same_document_the_apply_answered() -> None:
    """Opening a past run answers with the receipt document, not with the bare register row.

    The register stores the columns the digest covers and no envelope, so the service stamps
    ``kind``, ``contract_version`` and ``help`` on the way out; that is what lets the dialog read a
    stored run with the same parser it used for the answer it had just been given. ``applied``
    counted the writes as they happened, so it is deliberately absent and the read-back carries the
    register's own ``*_count`` columns instead.
    """

    stores = _Stores()
    answered = stores.service.run(
        SCOPE,
        new_data_date="2026-01-31",
        expected_settings_revision=stores.revision,
        actor_user_id="user-1",
    )
    opened = stores.service.open_run(SCOPE, answered["run_id"])
    assert opened["kind"] == answered["kind"] == "p6_update_progress_run"
    assert opened["contract_version"] == answered["contract_version"] == P6_UPDATE_PROGRESS_CONTRACT
    assert opened["help"] == answered["help"]
    assert opened["content_sha256"] == answered["content_sha256"]
    assert opened["totals"] == answered["totals"]
    assert opened["verified"] is True
    assert "applied" not in opened
    assert (opened["considered_count"], opened["changed_count"], opened["refused_count"]) == (4, 2, 2)
    refused_row = [row for row in opened["plan"]["rows"] if row["activity_id"] == "A300"][0]
    assert refused_row["before"] == {} and refused_row["in_scope"] is False


def test_a_tampered_receipt_stops_verifying() -> None:
    stores = _Stores()
    receipt = stores.service.run(
        SCOPE,
        new_data_date="2026-01-31",
        expected_settings_revision=stores.revision,
        actor_user_id="user-1",
    )
    stores.connection.execute(
        "UPDATE update_progress_runs SET new_data_date = '2026-09-09' WHERE run_id = ?",
        (receipt["run_id"],),
    )
    stores.connection.commit()
    assert stores.runs.get(SCOPE, receipt["run_id"])["verified"] is False


def test_the_register_leaves_the_shared_connection_reading_plain_tuples() -> None:
    """One SQLite connection is handed to every P6 family, so no family may rewire it.

    The register used to set ``connection.row_factory = sqlite3.Row`` in its constructor so its own
    read-back could select by name. The deployment shares that one connection with Apply Actuals,
    Activity Master and the assignment store, and those families compare raw ``fetchall()`` rows
    against tuples — so merely *constructing* the register changed what a sibling suite's SELECT
    returned. ``test_a_period_applied_once_is_never_applied_again`` in the Apply Actuals composition
    suite is the witness: it failed with ``<sqlite3.Row object> != ('aa-…', …)`` on a tree where
    nothing but PRO-001 had changed. The register now names its own columns instead.
    """

    stores = _Stores()
    assert stores.connection.row_factory is None
    assert stores.connection.execute("SELECT 1, 'x'").fetchone() == (1, "x")
    receipt = stores.service.run(
        SCOPE,
        new_data_date="2026-01-31",
        expected_settings_revision=stores.revision,
        actor_user_id="user-1",
    )
    assert stores.connection.row_factory is None, "banking a receipt does not rewire the connection"
    rows = stores.connection.execute(
        "SELECT run_id, content_sha256, changed_count FROM update_progress_runs"
        " WHERE tenant_id = ? AND project_id = ?",
        (SCOPE.tenant_id, SCOPE.project_id),
    ).fetchall()
    assert rows == [(receipt["run_id"], receipt["content_sha256"], 2)], rows
    assert all(type(row) is tuple for row in rows), "a sibling family's SELECT still returns tuples"
    opened = stores.runs.get(SCOPE, receipt["run_id"])
    assert opened["verified"] is True, "and the register still reads its own receipt back by name"
    assert opened["plan"]["counts"]["changed"] == 2
    listed = stores.runs.list_rows(SCOPE, limit=5)
    assert [(row["run_id"], row["changed_count"]) for row in listed] == [
        (receipt["run_id"], 2)
    ]


def test_a_refused_receipt_rolls_the_data_date_back_with_the_rows() -> None:
    """Nothing is half-applied: the rows, the units and the data date all go back together."""
    stores = _Stores(fail_run_insert=True)
    with pytest.raises(UpdateProgressError) as exc:
        stores.service.run(
            SCOPE,
            new_data_date="2026-01-31",
            expected_settings_revision=stores.revision,
            actor_user_id="user-1",
        )
    assert exc.value.code == "UPDATE_PROGRESS_RUN_REFUSED"
    assert stores.activities.get(SCOPE, "A100").actual_start is None
    assert stores.assignments.get(SCOPE, "RA1").actual_units == Decimal("0")
    assert stores.settings.get(SCOPE).schedule_options.data_date == date(2026, 1, 15)
    assert stores.runs.list_rows(SCOPE, limit=5) == []


def test_an_apply_with_nothing_to_write_is_refused_rather_than_recorded() -> None:
    stores = _Stores()
    with pytest.raises(UpdateProgressError) as exc:
        stores.service.run(
            SCOPE,
            new_data_date="2026-01-31",
            scope_mode=SCOPE_SELECTED,
            selected_ids=["A400"],
            expected_settings_revision=stores.revision,
            actor_user_id="user-1",
        )
    assert exc.value.code == "UPDATE_PROGRESS_NOTHING_TO_APPLY"
    assert stores.runs.list_rows(SCOPE, limit=5) == []


def test_a_store_that_cannot_write_progress_units_says_so_instead_of_skipping_them() -> None:
    """Silently dropping Help's third bullet would make the receipt a claim, not a record."""

    stores = _Stores()
    assignment = stores.assignments.get(SCOPE, "RA1")

    class _PlanOnlyStore:
        def __init__(self, inner):
            self._inner = inner

        def list(self, scope, activity_id=None):
            return self._inner.list(scope, activity_id)

        def upsert(self, value):
            return self._inner.upsert(value)

    stores.assignments = _PlanOnlyStore(stores.assignments)
    stores.service = UpdateProgressService(
        settings=stores.settings,
        activities=stores.activities,
        assignments=stores.assignments,
        runs=stores.runs,
        facts=stores._facts,
        connection=stores.connection,
        clock=lambda: datetime(2026, 2, 1, 9, 0, tzinfo=timezone.utc),
    )
    with pytest.raises(UpdateProgressError) as exc:
        stores.service.run(
            SCOPE,
            new_data_date="2026-01-31",
            expected_settings_revision=stores.revision,
            actor_user_id="user-1",
        )
    assert exc.value.code == "UPDATE_PROGRESS_ASSIGNMENT_UNITS_UNWRITABLE"
    assert exc.value.detail["assignments"] == 1
    # The refusal is inside the transaction, so no half-written activity row survives it either.
    assert stores.activities.get(SCOPE, "A100").actual_start is None
    assert stores.settings.get(SCOPE).schedule_options.data_date == date(2026, 1, 15)
    assert assignment.actual_units == Decimal("0")


def test_the_facts_adapter_reads_the_projection_the_gantt_uses() -> None:
    facts = facts_from_schedule_data(SCHEDULE_DATA)
    assert facts["A100"].planned_start.isoformat() == "2026-01-05"
    assert facts["A100"].early_finish.isoformat() == "2026-02-05"
    assert facts["A100"].source == "published-schedule-facts"
    assert facts_from_schedule_data(None) == {}
    assert facts_from_schedule_data({"activities": []}) == {}
