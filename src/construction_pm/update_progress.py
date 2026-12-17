"""Update Progress (PRO-001): the rules behind Tools > Update Progress.

Help G57535-02 describes this tool twice, and both places decide arithmetic rather than
look. Ch.6 *Update progress for spotlighted activities* (printed "Page 13 of 61") gives the
procedure: Tools > Update Progress, pick a New Data Date, choose whether to update "all
highlighted activities in the Gantt Chart, or … the activities that have been selected",
choose the recalculate switch, Apply. Ch.14 *Update Progress dialog box* (printed "Page 181
of 187" and "Page 182 of 187") gives the fields and the effects of Apply, quoted here because
each one becomes a named formula below:

* "Actual Start — If Planned Start is earlier than the New Data Date, P6 Professional applies
  the Planned Start date to the Actual Start field."
* "Remaining Duration — P6 Professional calculates remaining duration by using the following
  formula: Early Finish - New Data Date … Actual Duration = Original Duration - Remaining
  Duration."
* "Actual Units — P6 Professional calculates actual units by using the following formula:
  Units Percent Complete x At Complete Units."
* "Actual Finish — … If Planned Finish is earlier than the New Data Date, P6 Professional
  applies the Planned Finish date to the Actual Finish field."

and the switch: "When actuals are applied from timesheets, calculate activity remaining
durations: … based on the activity duration type or … always recalculate. If you choose to
always recalculate, all activities are treated as Fixed Units and Fixed Units/Time." That is
the same sentence PRO-002 already modelled, so the modes and the duration-type sets are
imported from :mod:`construction_pm.apply_actuals` instead of being defined twice.

Ch.6, printed "Page 18 of 61", states the promise the window keeps when the scope is the
spotlight window: "P6 Professional will apply actual dates to the activities that should have
started and finished, update the actual and remaining durations, and update the remaining
units according to the new data date." The remaining-units half of that sentence is
FORMULA_REMAINING_UNITS_FOR_NEW_DATA_DATE below.

Deviations from the reference product, stated rather than hidden:

* Help writes the Planned Start of the *project* in bullet one while the operation is per
  activity, and :class:`ActivityMaster` has no ``planned_start`` column at all. The date
  therefore comes from :class:`ActivityScheduleFacts`, filled from the authoritative schedule
  query's per-activity ``start``/``early_finish``. With no facts bound the row is refused with
  ``UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING`` rather than guessed.
* "At Complete Units" is not a registry column (``p6_field_registry.py`` has no ``at_complete``
  field). Help defines it (Activity Details, Units tab) as "At Complete Units(or Cost) = Actual
  Units(or Cost) + Remaining Units(or Cost)", so it is derived here from the assignment rows
  read *before* the update, per assignment, and each operand is named in the payload.
* "Remaining Duration = Early Finish - New Data Date" is a *day* difference in a product that
  counts working days. This module counts the way Apply Actuals does: through the injected
  calendar when one is bound, through calendar days otherwise, recording
  ``UPDATE_PROGRESS_WORKING_DAY_CALENDAR_UNBOUND`` on each affected row.
* ``actual_duration`` is a P6 screen value, not a CUBI column, so it is reported and never
  written (``UPDATE_PROGRESS_ACTUAL_DURATION_REPORTED_NOT_STORED``).
* CUBI has no Progress Spotlight curtain, so "all highlighted" can only mean the server-side
  window between the current data date and the new one; the plan reports that reading in
  ``scope_basis`` instead of claiming parity.
* Help also says spotlighting "turns off automatic scheduling"; CUBI's schedule is not in that
  mode, so this unit does not emulate it.
* Applying moves the project's data date, which lives at ``settings.schedule_options.data_date``
  and is guarded by ``record_revision``. :mod:`construction_pm.apply_actuals_api` already owns
  that compare-and-set, so the write happens there under the same guard; this module only
  promises the value.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Sequence

from .activity_master_repository import ActivityMaster
from .apply_actuals import (
    RECALCULATE_ALWAYS,
    RECALCULATE_BY_DURATION_TYPE,
    RECALCULATE_MODES,
    UNITS_DRIVEN_TYPES,
    CalendarDayCounter,
    canonical_json,
    content_sha256,
)
from .p6_resource_assignment_repository import P6ResourceAssignment
from .scheduling.activity import ActivityStatus, PercentCompleteType

P6_UPDATE_PROGRESS_CONTRACT = "p6-update-progress.v1"

# Help's two scopes, named after the dialog's two radio buttons.
SCOPE_ALL_HIGHLIGHTED = "all_highlighted"
SCOPE_SELECTED = "selected"
SCOPE_MODES: tuple[str, ...] = (SCOPE_ALL_HIGHLIGHTED, SCOPE_SELECTED)

# One named formula per Help sentence, so a witness can point at the sentence behind a value.
FORMULA_ACTUAL_START_FROM_PLANNED_START = "actual_start_is_planned_start_when_earlier"
FORMULA_REMAINING_FROM_EARLY_FINISH = "remaining_is_early_finish_minus_new_data_date"
FORMULA_ACTUAL_DURATION_FROM_ORIGINAL = "actual_duration_is_original_minus_remaining"
FORMULA_ACTUAL_UNITS_FROM_AT_COMPLETE = "actual_units_is_percent_complete_times_at_complete"
FORMULA_REMAINING_UNITS_FOR_NEW_DATA_DATE = "remaining_units_follow_the_new_data_date"
FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH = "actual_finish_is_planned_finish_when_earlier"
FORMULAS: tuple[str, ...] = (
    FORMULA_ACTUAL_START_FROM_PLANNED_START,
    FORMULA_REMAINING_FROM_EARLY_FINISH,
    FORMULA_ACTUAL_DURATION_FROM_ORIGINAL,
    FORMULA_ACTUAL_UNITS_FROM_AT_COMPLETE,
    FORMULA_REMAINING_UNITS_FOR_NEW_DATA_DATE,
    FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH,
)

# Where the "Units Percent Complete" operand came from. CUBI stores one percent whose meaning
# the percent-complete type decides, so the basis is reported rather than relabelled.
RATIO_FROM_UNITS_PERCENT = "RATIO_FROM_UNITS_PERCENT"
RATIO_FROM_UNITS_RATIO = "RATIO_FROM_UNITS_RATIO"
RATIO_FROM_DURATION_PERCENT = "RATIO_FROM_DURATION_PERCENT"
RATIO_MISSING = "RATIO_MISSING"

LIMIT_NEW_DATE_MISSING = "UPDATE_PROGRESS_NEW_DATA_DATE_MISSING"
LIMIT_NEW_DATE_NOT_FORWARD = "UPDATE_PROGRESS_DATA_DATE_NOT_FORWARD"
LIMIT_SCHEDULE_FACTS_MISSING = "UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING"
LIMIT_CALENDAR_UNBOUND = "UPDATE_PROGRESS_WORKING_DAY_CALENDAR_UNBOUND"
LIMIT_SCOPE_EMPTY = "UPDATE_PROGRESS_SCOPE_EMPTY"
LIMIT_ORIGINAL_DURATION_MISSING = "UPDATE_PROGRESS_ORIGINAL_DURATION_MISSING"
LIMIT_AT_COMPLETE_UNITS_MISSING = "UPDATE_PROGRESS_AT_COMPLETE_UNITS_MISSING"
LIMIT_ACTIVITY_FINISHED = "UPDATE_PROGRESS_ACTIVITY_FINISHED"
LIMIT_ACTIVITY_NOT_FOUND = "UPDATE_PROGRESS_ACTIVITY_NOT_FOUND"
LIMIT_STARTS_AFTER_NEW_DATE = "UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE"
LIMIT_FINISHED_BEFORE_DATA_DATE = "UPDATE_PROGRESS_FINISHED_BEFORE_DATA_DATE"
LIMIT_ACTUAL_DURATION_NOT_STORED = "UPDATE_PROGRESS_ACTUAL_DURATION_REPORTED_NOT_STORED"
LIMITATIONS: tuple[str, ...] = (
    LIMIT_NEW_DATE_MISSING,
    LIMIT_NEW_DATE_NOT_FORWARD,
    LIMIT_SCHEDULE_FACTS_MISSING,
    LIMIT_CALENDAR_UNBOUND,
    LIMIT_SCOPE_EMPTY,
    LIMIT_ORIGINAL_DURATION_MISSING,
    LIMIT_AT_COMPLETE_UNITS_MISSING,
    LIMIT_ACTIVITY_FINISHED,
    LIMIT_ACTUAL_DURATION_NOT_STORED,
)

# The activity-master columns Update Progress is allowed to move. Anything else the plan
# reports (actual_duration, actual_units) belongs to another table or to no table at all.
STORED_TARGET_FIELDS: tuple[str, ...] = ("actual_start", "actual_finish", "remaining_duration")


class UpdateProgressError(ValueError):
    """A request the window may not carry out, phrased as a code the client can translate."""

    def __init__(self, code: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail or {}


def _date_of(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _iso(value: object) -> str | None:
    day = _date_of(value)
    return None if day is None else day.isoformat()


def _decimal(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _trimmed(value: Decimal | int | float | None) -> str | None:
    dec = _decimal(value)
    if dec is None:
        return None
    normalized = dec.normalize()
    if normalized == normalized.to_integral_value():
        return str(normalized.quantize(Decimal(1)))
    return format(normalized, "f")


def _clamp_unit(value: Decimal) -> Decimal:
    if value < Decimal(0):
        return Decimal(0)
    if value > Decimal(1):
        return Decimal(1)
    return value


@dataclass(frozen=True)
class ActivityScheduleFacts:
    """The scheduled dates the dialog needs and the activity master does not carry.

    ``source`` names where they came from so a plan never presents a fallback as authoritative
    CPM output.
    """

    planned_start: date | datetime | None = None
    early_finish: date | datetime | None = None
    planned_finish: date | datetime | None = None
    source: str = "none"

    def bound(self) -> bool:
        return self.planned_start is not None or self.early_finish is not None

    def to_payload(self) -> dict[str, Any]:
        return {
            "planned_start": _iso(self.planned_start),
            "early_finish": _iso(self.early_finish),
            "planned_finish": _iso(self.planned_finish),
            "source": self.source,
        }


@dataclass(frozen=True)
class AssignmentUnits:
    """One assignment row's unit columns, the operands of Help's units bullets."""

    assignment_id: str
    resource_id: str
    actual_units: Decimal | None = None
    remaining_units: Decimal | None = None
    planned_units: Decimal | None = None
    target_actual_units: Decimal | None = None
    target_remaining_units: Decimal | None = None
    formulas: tuple[str, ...] = ()

    def at_complete_units(self) -> Decimal | None:
        """Help's own definition: "At Complete Units = Actual Units + Remaining Units"."""

        if self.actual_units is None and self.remaining_units is None:
            return None
        return (self.actual_units or Decimal(0)) + (self.remaining_units or Decimal(0))

    def to_payload(self) -> dict[str, Any]:
        return {
            "assignment_id": self.assignment_id,
            "resource_id": self.resource_id,
            "actual_units": _trimmed(self.actual_units),
            "remaining_units": _trimmed(self.remaining_units),
            "planned_units": _trimmed(self.planned_units),
            "at_complete_units": _trimmed(self.at_complete_units()),
            "target_actual_units": _trimmed(self.target_actual_units),
            "target_remaining_units": _trimmed(self.target_remaining_units),
            "formulas": list(self.formulas),
        }


def aggregate_assignment_units(assignments: Iterable[P6ResourceAssignment]) -> AssignmentUnits:
    """Fold a row's assignments into the single aggregate the dialog lists on the activity."""

    actual: Decimal | None = None
    remaining: Decimal | None = None
    planned: Decimal | None = None
    ids: list[str] = []
    for assignment in assignments:
        ids.append(assignment.assignment_id)
        if assignment.actual_units is not None:
            actual = (actual or Decimal(0)) + assignment.actual_units
        if assignment.remaining_units is not None:
            remaining = (remaining or Decimal(0)) + assignment.remaining_units
        if assignment.units is not None:
            planned = (planned or Decimal(0)) + assignment.units
    return AssignmentUnits(
        assignment_id=",".join(ids) if len(ids) > 1 else (ids[0] if ids else ""),
        resource_id=f"{len(ids)} assignments",
        actual_units=actual,
        remaining_units=remaining,
        planned_units=planned,
    )


@dataclass(frozen=True)
class UpdateProgressRow:
    """One activity: what the dialog promises to write, which bullet said so, what stopped it."""

    activity_id: str
    name: str
    status: str
    duration_type: str
    percent_complete_type: str
    in_scope: bool
    scope_reason: str
    before: dict[str, Any]
    after: dict[str, Any]
    formulas: tuple[str, ...]
    limitations: tuple[str, ...]
    ratio_basis: str
    ratio: Decimal | None
    day_basis: str
    facts: ActivityScheduleFacts | None = None
    assignments: tuple[AssignmentUnits, ...] = ()
    treated_as_units: bool = False
    changed: bool = False

    @property
    def at_complete_units(self) -> Decimal | None:
        total: Decimal | None = None
        for assignment in self.assignments:
            value = assignment.at_complete_units()
            if value is not None:
                total = (total or Decimal(0)) + value
        return total

    def to_payload(self) -> dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "name": self.name,
            "status": self.status,
            "duration_type": self.duration_type,
            "percent_complete_type": self.percent_complete_type,
            "in_scope": self.in_scope,
            "scope_reason": self.scope_reason,
            "changed": self.changed,
            "treated_as_units": self.treated_as_units,
            "before": dict(self.before),
            "after": dict(self.after),
            "formulas": list(self.formulas),
            "limitations": list(self.limitations),
            "ratio_basis": self.ratio_basis,
            "ratio": None if self.ratio is None else _trimmed(self.ratio),
            "day_basis": self.day_basis,
            "at_complete_units": _trimmed(self.at_complete_units),
            "schedule_facts": None if self.facts is None else self.facts.to_payload(),
            "assignments": [assignment.to_payload() for assignment in self.assignments],
        }


def snapshot_activity(activity: ActivityMaster) -> dict[str, Any]:
    """The fields the bullets touch, as the row holds them before any write."""

    return {
        "actual_start": _iso(activity.actual_start),
        "actual_finish": _iso(activity.actual_finish),
        "remaining_duration": activity.remaining_duration,
        "original_duration": activity.original_duration,
        "percent_complete": activity.percent_complete,
        "planned_finish": _iso(activity.planned_finish),
        "expected_finish": _iso(activity.expected_finish),
    }


def ratio_for_activity(
    activity: ActivityMaster,
    *,
    at_complete: Decimal | None = None,
    actual_units: Decimal | None = None,
) -> tuple[str, Decimal | None]:
    """The "Units Percent Complete" operand of Help's third bullet, with its source named.

    CUBI stores one percent whose meaning the percent-complete type decides. A row on the UNITS
    type carries the operand Help names; any other type carries a duration percent, which is what
    the arithmetic has to use, and the basis in the payload says so instead of quietly relabelling
    it. With no percent at all, the ratio the assignment rows already show is used.
    """

    percent = _decimal(activity.percent_complete)
    if activity.percent_complete_type is PercentCompleteType.UNITS and percent is not None:
        return RATIO_FROM_UNITS_PERCENT, _clamp_unit(percent / Decimal(100))
    if percent is not None:
        return RATIO_FROM_DURATION_PERCENT, _clamp_unit(percent / Decimal(100))
    if (
        at_complete is not None
        and actual_units is not None
        and at_complete > 0
    ):
        return RATIO_FROM_UNITS_RATIO, _clamp_unit(actual_units / at_complete)
    return RATIO_MISSING, None


def _day_count(
    start: date, finish: date, counter: CalendarDayCounter | None
) -> tuple[int, str]:
    """Working days when a calendar is bound, calendar days when it is not, and which one."""

    if counter is not None and counter.is_calendar_bound:
        return counter.count(start, finish), "working_days"
    return max(0, (finish - start).days), "calendar_days"


def _assignment_targets(
    assignments: Sequence[P6ResourceAssignment], ratio: Decimal | None
) -> tuple[AssignmentUnits, ...]:
    """Help's units bullets applied per assignment row, in the order the repository listed them."""

    out: list[AssignmentUnits] = []
    for assignment in assignments:
        at_complete = None
        if assignment.actual_units is not None or assignment.remaining_units is not None:
            at_complete = (assignment.actual_units or Decimal(0)) + (
                assignment.remaining_units or Decimal(0)
            )
        target_actual: Decimal | None = None
        target_remaining: Decimal | None = None
        formulas: list[str] = []
        if ratio is not None and at_complete is not None and at_complete > 0:
            target_actual = _clamp_unit(ratio) * at_complete
            target_remaining = at_complete - target_actual
            formulas.append(FORMULA_ACTUAL_UNITS_FROM_AT_COMPLETE)
            formulas.append(FORMULA_REMAINING_UNITS_FOR_NEW_DATA_DATE)
        out.append(
            AssignmentUnits(
                assignment_id=assignment.assignment_id,
                resource_id=assignment.resource_id,
                actual_units=assignment.actual_units,
                remaining_units=assignment.remaining_units,
                planned_units=assignment.units,
                target_actual_units=target_actual,
                target_remaining_units=target_remaining,
                formulas=tuple(formulas),
            )
        )
    return tuple(out)


def target_for_activity(
    activity: ActivityMaster,
    *,
    facts: ActivityScheduleFacts | None,
    assignments: Sequence[P6ResourceAssignment] = (),
    new_data_date: date,
    recalculate_mode: str,
    counter: CalendarDayCounter | None = None,
) -> UpdateProgressRow:
    """Apply Help's bullets to one activity and report what each of them produced."""

    before = snapshot_activity(activity)
    after: dict[str, Any] = dict(before)
    formulas: list[str] = []
    limitations: list[str] = [LIMIT_ACTUAL_DURATION_NOT_STORED]
    bound = facts is not None and facts.bound()

    # Help's "Fixed Units" pair keeps remaining duration on the units; "always" forces that
    # reading for every row, which is what the dialog's own sentence says the switch does.
    treated_as_units = recalculate_mode == RECALCULATE_ALWAYS or (
        recalculate_mode == RECALCULATE_BY_DURATION_TYPE
        and activity.duration_type in UNITS_DRIVEN_TYPES
    )

    # Bullet 1: Actual Start = Planned Start when Planned Start is earlier than the new date.
    # ActivityMaster has no planned_start column, so an unbound schedule query leaves this
    # bullet unsatisfied and the row carries UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING.
    planned_start = None if facts is None else _date_of(facts.planned_start)
    if activity.actual_start is None and planned_start is not None:
        if planned_start <= new_data_date:
            after["actual_start"] = planned_start.isoformat()
            formulas.append(FORMULA_ACTUAL_START_FROM_PLANNED_START)

    at_complete_total: Decimal | None = None
    actual_units_total: Decimal | None = None
    for assignment in assignments:
        if assignment.actual_units is not None:
            actual_units_total = (actual_units_total or Decimal(0)) + assignment.actual_units
        if assignment.actual_units is not None or assignment.remaining_units is not None:
            value = (assignment.actual_units or Decimal(0)) + (
                assignment.remaining_units or Decimal(0)
            )
            at_complete_total = (at_complete_total or Decimal(0)) + value

    # Bullet 3 runs before the remaining-duration bullets only in the sense that the
    # recalculate switch must be visible in the payload; the arithmetic itself is independent.
    ratio_basis, ratio = ratio_for_activity(
        activity, at_complete=at_complete_total, actual_units=actual_units_total
    )
    assignment_rows = _assignment_targets(assignments, ratio)
    if all(not row.formulas for row in assignment_rows):
        limitations.append(LIMIT_AT_COMPLETE_UNITS_MISSING)

    # Bullets 2: Remaining Duration = Early Finish - New Data Date, then
    #            Actual Duration = Original Duration - Remaining Duration.
    early_finish = None if facts is None else _date_of(facts.early_finish)
    remaining: int | None = None
    day_basis = "not_applied"
    if activity.status is ActivityStatus.COMPLETED:
        limitations.append(LIMIT_ACTIVITY_FINISHED)
    elif early_finish is not None:
        counted, day_basis = _day_count(new_data_date, early_finish, counter)
        remaining = max(0, counted)
        formulas.append(FORMULA_REMAINING_FROM_EARLY_FINISH)
        if counter is None or not counter.is_calendar_bound:
            limitations.append(LIMIT_CALENDAR_UNBOUND)
    elif not bound:
        limitations.append(LIMIT_SCHEDULE_FACTS_MISSING)

    original = activity.original_duration
    if remaining is not None:
        if original is None:
            limitations.append(LIMIT_ORIGINAL_DURATION_MISSING)
        else:
            after["remaining_duration"] = remaining
            after["actual_duration"] = max(0, original - remaining)
            formulas.append(FORMULA_ACTUAL_DURATION_FROM_ORIGINAL)

    # Bullet 4: Actual Finish = Planned Finish when Planned Finish is earlier than the new date.
    planned_finish = None if facts is None else _date_of(facts.planned_finish)
    if planned_finish is None:
        planned_finish = _date_of(activity.planned_finish)
    if planned_finish is not None and planned_finish <= new_data_date:
        if _date_of(after.get("actual_finish")) != planned_finish:
            after["actual_finish"] = planned_finish.isoformat()
            formulas.append(FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH)

    if not bound:
        limitations.append(LIMIT_SCHEDULE_FACTS_MISSING)

    changed = any(after.get(key) != before.get(key) for key in STORED_TARGET_FIELDS)
    limitations_tuple = tuple(dict.fromkeys(limitations))
    return UpdateProgressRow(
        activity_id=activity.activity_id,
        name=activity.name or activity.activity_id,
        status=str(getattr(activity.status, "value", activity.status)),
        duration_type=str(getattr(activity.duration_type, "value", activity.duration_type)),
        percent_complete_type=str(
            getattr(activity.percent_complete_type, "value", activity.percent_complete_type)
        ),
        in_scope=True,
        scope_reason="requested",
        before=before,
        after=after,
        formulas=tuple(formulas),
        limitations=limitations_tuple,
        ratio_basis=ratio_basis,
        ratio=ratio,
        day_basis=day_basis,
        facts=facts,
        assignments=assignment_rows,
        treated_as_units=treated_as_units,
        changed=changed,
    )


def activity_with_target(row: UpdateProgressRow, activity: ActivityMaster) -> ActivityMaster:
    """The DTO to hand :meth:`P6ActivityProgressAPI.update` for a planned row.

    Only the stored fields the row says it changes are moved, so an unchanged row cannot
    produce a spurious progress event. Assignment units go through
    :func:`assignment_targets` instead.
    """

    updates: dict[str, Any] = {}
    for key in STORED_TARGET_FIELDS:
        if key in row.after and row.after[key] != row.before.get(key):
            value = row.after[key]
            updates[key] = date.fromisoformat(str(value)) if key != "remaining_duration" else int(value)
    if not updates:
        return activity
    return replace(activity, **updates)


def assignment_targets(row: UpdateProgressRow) -> list[dict[str, Any]]:
    """The unit writes Help's third bullet promises, per assignment row that actually changes."""

    out: list[dict[str, Any]] = []
    for assignment in row.assignments:
        entry: dict[str, Any] = {"assignment_id": assignment.assignment_id}
        if assignment.target_actual_units is not None and (
            assignment.target_actual_units != assignment.actual_units
        ):
            entry["actual_units"] = _trimmed(assignment.target_actual_units)
        if assignment.target_remaining_units is not None and (
            assignment.target_remaining_units != assignment.remaining_units
        ):
            entry["remaining_units"] = _trimmed(assignment.target_remaining_units)
        if len(entry) > 1:
            out.append(entry)
    return out


@dataclass(frozen=True)
class UpdateProgressPlan:
    """The whole dialog's promise: which rows, what they become, and what stopped any of them."""

    contract: str
    current_data_date: date | None
    new_data_date: date
    recalculate_mode: str
    scope_mode: str
    scope_basis: str
    rows: tuple[UpdateProgressRow, ...]
    project_name: str | None = None
    settings_revision: int | None = None
    totals: dict[str, Any] = field(default_factory=dict)

    def changed_rows(self) -> tuple[UpdateProgressRow, ...]:
        return tuple(row for row in self.rows if row.changed)

    def to_payload(self) -> dict[str, Any]:
        changed = self.changed_rows()
        return {
            "kind": "p6_update_progress_plan",
            "contract": self.contract,
            "project_name": self.project_name,
            "current_data_date": _iso(self.current_data_date),
            "new_data_date": self.new_data_date.isoformat(),
            "recalculate_mode": self.recalculate_mode,
            "scope_mode": self.scope_mode,
            "scope_basis": self.scope_basis,
            "settings_revision": self.settings_revision,
            "counts": {
                "considered": len(self.rows),
                "in_scope": sum(1 for row in self.rows if row.in_scope),
                "changed": len(changed),
                "refused": sum(1 for row in self.rows if not row.in_scope),
            },
            "formula_names": list(FORMULAS),
            "limitation_codes": list(LIMITATIONS),
            "rows": [row.to_payload() for row in self.rows],
            "totals": dict(self.totals),
        }

    def content_sha256(self) -> str:
        return content_sha256(self.to_payload())


def select_scope(
    activities: Iterable[ActivityMaster],
    facts_by_id: dict[str, ActivityScheduleFacts],
    *,
    current_data_date: date | None,
    new_data_date: date,
    scope_mode: str,
    selected_ids: Sequence[str] | None,
) -> tuple[list[tuple[ActivityMaster, str]], list[tuple[str, str]]]:
    """Split the schedule into the dialog's two scopes, and say why anything fell out.

    ``all_highlighted`` is Help's spotlight window: an activity whose scheduled work reaches
    across the gap between the current data date and the new one. ``selected`` is exactly the
    ids the client sent, in the order it sent them.
    """

    if scope_mode not in SCOPE_MODES:
        raise UpdateProgressError("UPDATE_PROGRESS_SCOPE_MODE_INVALID", {"scope_mode": scope_mode})
    materialised = list(activities)
    taken: list[tuple[ActivityMaster, str]] = []
    refused: list[tuple[str, str]] = []
    if scope_mode == SCOPE_SELECTED:
        wanted = [str(value) for value in (selected_ids or []) if str(value)]
        if not wanted:
            raise UpdateProgressError(LIMIT_SCOPE_EMPTY, {"scope_mode": scope_mode})
        by_id = {activity.activity_id: activity for activity in materialised}
        for activity_id in dict.fromkeys(wanted):
            activity = by_id.get(activity_id)
            if activity is None:
                refused.append((activity_id, LIMIT_ACTIVITY_NOT_FOUND))
                continue
            taken.append((activity, "selected"))
        return taken, refused

    floor = current_data_date or new_data_date
    considered = 0
    for activity in materialised:
        considered += 1
        facts = facts_by_id.get(activity.activity_id)
        start = None if facts is None else _date_of(facts.planned_start)
        finish = None if facts is None else _date_of(facts.early_finish)
        if start is None or finish is None:
            refused.append((activity.activity_id, LIMIT_SCHEDULE_FACTS_MISSING))
            continue
        if start > new_data_date:
            refused.append((activity.activity_id, LIMIT_STARTS_AFTER_NEW_DATE))
            continue
        if finish < floor:
            refused.append((activity.activity_id, LIMIT_FINISHED_BEFORE_DATA_DATE))
            continue
        taken.append((activity, "spotlight_window"))
    if not taken and not considered:
        raise UpdateProgressError(LIMIT_SCOPE_EMPTY, {"scope_mode": scope_mode})
    return taken, refused


def validate_request(
    *,
    current_data_date: object,
    new_data_date: object,
    recalculate_mode: str,
    scope_mode: str,
) -> date:
    """The dialog's own preconditions, checked before any activity is read."""

    target = _date_of(new_data_date)
    if target is None:
        raise UpdateProgressError(LIMIT_NEW_DATE_MISSING, {"new_data_date": new_data_date})
    current = _date_of(current_data_date)
    if current is not None and target <= current:
        raise UpdateProgressError(
            LIMIT_NEW_DATE_NOT_FORWARD,
            {"current_data_date": current.isoformat(), "new_data_date": target.isoformat()},
        )
    if recalculate_mode not in RECALCULATE_MODES:
        raise UpdateProgressError(
            "UPDATE_PROGRESS_RECALCULATE_MODE_INVALID", {"recalculate_mode": recalculate_mode}
        )
    if scope_mode not in SCOPE_MODES:
        raise UpdateProgressError("UPDATE_PROGRESS_SCOPE_MODE_INVALID", {"scope_mode": scope_mode})
    return target


def build_plan(
    *,
    activities: Iterable[ActivityMaster],
    facts_by_id: dict[str, ActivityScheduleFacts],
    assignments_by_activity: dict[str, Sequence[P6ResourceAssignment]] | None = None,
    current_data_date: object,
    new_data_date: object,
    recalculate_mode: str = RECALCULATE_BY_DURATION_TYPE,
    scope_mode: str = SCOPE_ALL_HIGHLIGHTED,
    selected_ids: Sequence[str] | None = None,
    counter: CalendarDayCounter | None = None,
    project_name: str | None = None,
    settings_revision: int | None = None,
) -> UpdateProgressPlan:
    """The plan the dialog shows before anything is written."""

    target = validate_request(
        current_data_date=current_data_date,
        new_data_date=new_data_date,
        recalculate_mode=recalculate_mode,
        scope_mode=scope_mode,
    )
    materialised = list(activities)
    taken, refused = select_scope(
        materialised,
        facts_by_id,
        current_data_date=_date_of(current_data_date),
        new_data_date=target,
        scope_mode=scope_mode,
        selected_ids=selected_ids,
    )
    rows: list[UpdateProgressRow] = [
        target_for_activity(
            activity,
            facts=facts_by_id.get(activity.activity_id),
            assignments=()
            if assignments_by_activity is None
            else assignments_by_activity.get(activity.activity_id, ()),
            new_data_date=target,
            recalculate_mode=recalculate_mode,
            counter=counter,
        )
        for activity, reason in taken
    ]
    for activity_id, reason in refused:
        rows.append(
            UpdateProgressRow(
                activity_id=activity_id,
                name=activity_id,
                status="unknown",
                duration_type="unknown",
                percent_complete_type="unknown",
                in_scope=False,
                scope_reason=reason,
                before={},
                after={},
                formulas=(),
                limitations=(reason,),
                ratio_basis=RATIO_MISSING,
                ratio=None,
                day_basis="not_applied",
            )
        )
    changed = [row for row in rows if row.changed]
    current = _date_of(current_data_date)
    scope_basis = (
        "activities whose planned start is on or before the new data date and whose early "
        "finish is on or after the current data date (CUBI has no spotlight curtain)"
        if scope_mode == SCOPE_ALL_HIGHLIGHTED
        else "the activity ids the client sent, in the order it sent them"
    )
    return UpdateProgressPlan(
        contract=P6_UPDATE_PROGRESS_CONTRACT,
        current_data_date=current,
        new_data_date=target,
        recalculate_mode=recalculate_mode,
        scope_mode=scope_mode,
        scope_basis=scope_basis,
        rows=tuple(rows),
        project_name=project_name,
        settings_revision=settings_revision,
        totals={
            "changed": len(changed),
            "days_moved": 0 if current is None else (target - current).days,
            "actual_starts_written": sum(
                1 for row in changed if FORMULA_ACTUAL_START_FROM_PLANNED_START in row.formulas
            ),
            "actual_finishes_written": sum(
                1 for row in changed if FORMULA_ACTUAL_FINISH_FROM_PLANNED_FINISH in row.formulas
            ),
            "remaining_recomputed": sum(
                1 for row in changed if FORMULA_REMAINING_FROM_EARLY_FINISH in row.formulas
            ),
            "units_recomputed": sum(
                1 for row in rows if any(a.formulas for a in row.assignments)
            ),
            "refused": len(refused),
        },
    )


def canonical_plan_payload(plan: UpdateProgressPlan) -> str:
    return canonical_json(plan.to_payload())


__all__ = [
    "FORMULAS",
    "LIMITATIONS",
    "P6_UPDATE_PROGRESS_CONTRACT",
    "SCOPE_ALL_HIGHLIGHTED",
    "SCOPE_MODES",
    "SCOPE_SELECTED",
    "STORED_TARGET_FIELDS",
    "ActivityScheduleFacts",
    "AssignmentUnits",
    "UpdateProgressError",
    "UpdateProgressPlan",
    "UpdateProgressRow",
    "activity_with_target",
    "aggregate_assignment_units",
    "assignment_targets",
    "build_plan",
    "canonical_plan_payload",
    "ratio_for_activity",
    "select_scope",
    "snapshot_activity",
    "target_for_activity",
    "validate_request",
]
