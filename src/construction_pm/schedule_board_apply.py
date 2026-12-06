"""Apply a computed CPM result to the board (the Activity Master rows).

Authority: *P6 Professional Help* G57535-02, Chapter 14 "Dialog Box Helps (CSH)",
**General tab - Schedule Options dialog box** (pp. 598-599), together with the
procedure rows **Schedule a project** (p. 294) and **Schedule a project
automatically** (p. 295). The engine in :mod:`construction_pm.scheduling.schedule`
already computes the dates; until now nothing in the product committed them, which
is why matrix rows T454-T457 stayed PARTIAL under D-39 ("CPM is implemented as a
live logic check over the link table, not as a scheduler that rewrites the board").

D-39 refused an *implicit* rewrite of a stored demo board, and that refusal holds:
this module is never called by a preview or a render path. It is the explicit
"Schedule" action of the D-42 write contract, it runs only on rows read back from
the Activity Master, and it returns the change list it applied, so a reviewer can
see which board dates the engine owned and which it left alone.

What the Help fixes, and what this module therefore does:

* p. 598 keeps the option set on the *project*, so the run is governed by the
  stored :class:`~construction_pm.scheduling.schedule_options.ScheduleOptions`
  and this applier never re-interprets them. It refuses a result whose mode
  disagrees with the options it is told about.
* Scheduling moves planned/remaining work only. ``actual_start`` and
  ``actual_finish`` are progress facts entered by the user (p. 273 "Updating the
  schedule"), so they are never written here and a completed activity is
  skipped outright.
* p. 599 "Calendar for scheduling Relationship Lag" and "Compute Total Float as"
  change *which* dates and floats the engine produces; the applier records them in
  its report so a reviewer can tie a board change back to the option that caused
  it instead of guessing from the dates.
* The board model has no planned-start column (``ActivityMaster`` stores
  ``planned_finish``, ``remaining_start``, ``remaining_duration``), so a
  not-started activity takes ``planned_finish`` plus the remaining window, and an
  in-progress activity takes exactly what P6 shows as remaining work. This is a
  documented mapping, not a silent approximation.

The write path is the real one: ``ActivityMasterRepository.save`` with an
``expected_revision`` guard, so a concurrent edit surfaces as a conflict rather
than a lost update. Passing the host transaction through ``transaction`` is what
makes the commit all-or-nothing: the SQLite repository skips its own BEGIN and
commit while a transaction is already open, and the Postgres repository never
commits at all, so a conflict on the third activity cannot leave the first two
already written.
"""

from __future__ import annotations

"""Board write-back for the authoritative schedule result."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date
from typing import Callable, Iterator, Mapping, Sequence

from .activity_master_repository import ActivityMaster, ActivityPersistenceError
from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
    is_platform_owner,
)
from .backend_p0.models import BackendScope
from .scheduling.activity import ActivityStatus
from .scheduling.schedule import ScheduleResult
from .scheduling.schedule_options import ScheduleMode, ScheduleOptions

HELP_REFERENCE = "G57535-02 pp.598-599 (General tab - Schedule Options dialog box)"

# Skip reasons are stable codes: they are what a reviewer reads when a row on the
# board did not move, and they are asserted by name in the integration test.
SKIP_COMPLETED = "ACTIVITY_COMPLETED"
SKIP_NOT_IN_RESULT = "ACTIVITY_NOT_IN_SCHEDULE_RESULT"
SKIP_NO_REMAINING_WORK = "IN_PROGRESS_WITHOUT_REMAINING_WORK"
SKIP_REMAINING_BEFORE_DATA_DATE = "REMAINING_START_BEFORE_DATA_DATE"
SKIP_INFEASIBLE_DATES = "SCHEDULED_FINISH_BEFORE_SCHEDULED_START"

APPLY_AUDIT_ACTION = "schedule.apply_to_board"


class ScheduleBoardApplyError(ValueError):
    """The apply cannot proceed; the code is the client-safe identifier."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class BoardActivityChange:
    """One committed board row, with the before/after pair for the audit trail."""

    activity_id: str
    planned_finish_before: object
    planned_finish_after: object
    remaining_start_before: object
    remaining_start_after: object
    remaining_duration_before: int | None
    remaining_duration_after: int | None
    record_revision: int
    critical: bool


@dataclass(frozen=True)
class BoardActivitySkip:
    activity_id: str
    reason_code: str


@dataclass(frozen=True)
class BoardApplyReport:
    scope: BackendScope
    mode: str
    data_date: date | None
    project_finish: date
    changes: tuple[BoardActivityChange, ...]
    skipped: tuple[BoardActivitySkip, ...]
    unchanged_ids: tuple[str, ...]
    missing_ids: tuple[str, ...]
    critical_ids: tuple[str, ...]
    total_float: Mapping[str, float]
    options: Mapping[str, object]
    dry_run: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "kind": "schedule_board_apply_report",
            "help_reference": HELP_REFERENCE,
            "scope": {
                "tenant_id": self.scope.tenant_id,
                "project_id": self.scope.project_id,
                "project_revision": self.scope.project_revision,
            },
            "mode": self.mode,
            "data_date": None if self.data_date is None else self.data_date.isoformat(),
            "project_finish": self.project_finish.isoformat(),
            "applied": len(self.changes),
            "unchanged": len(self.unchanged_ids),
            "skipped": [{"activity_id": s.activity_id, "reason": s.reason_code} for s in self.skipped],
            "missing_from_result": list(self.missing_ids),
            "critical_activity_ids": list(self.critical_ids),
            "total_float": {key: value for key, value in self.total_float.items()},
            "changes": [
                {
                    "activity_id": c.activity_id,
                    "planned_finish_before": _iso(c.planned_finish_before),
                    "planned_finish_after": _iso(c.planned_finish_after),
                    "remaining_start_before": _iso(c.remaining_start_before),
                    "remaining_start_after": _iso(c.remaining_start_after),
                    "remaining_duration_before": c.remaining_duration_before,
                    "remaining_duration_after": c.remaining_duration_after,
                    "record_revision": c.record_revision,
                    "critical": c.critical,
                }
                for c in self.changes
            ],
            "schedule_options": dict(self.options),
            "dry_run": self.dry_run,
        }


def _iso(value: object) -> str | None:
    return None if value is None else value.isoformat()  # date or datetime


def _options_echo(options: ScheduleOptions) -> dict[str, object]:
    """The pp.598-599 fields that governed this commit, by name."""

    return {
        "mode": options.mode.value,
        "out_of_sequence_schedule_type": options.out_of_sequence_schedule_type.value,
        "compute_total_float_type": options.compute_total_float_type.value,
        "critical_activity_float_threshold": options.critical_activity_float_threshold,
        "critical_activity_path_type": options.critical_activity_path_type.value,
        "make_open_ended_activities_critical": options.make_open_ended_activities_critical,
        "relationship_lag_calendar": options.relationship_lag_calendar.value,
        "use_expected_finish_dates": options.use_expected_finish_dates,
        "recalculate_resource_costs": options.recalculate_resource_costs,
        "ignore_other_project_relationships": options.ignore_other_project_relationships,
        "data_date": None if options.data_date is None else options.data_date.isoformat(),
    }


def _total_float_value(float_entry: object) -> float:
    for attribute in ("total_float", "float_value", "total_float_value"):
        value = getattr(float_entry, attribute, None)
        if value is not None:
            return float(value)
    return 0.0


def _is_critical(float_entry: object, threshold: float) -> bool:
    flag = getattr(float_entry, "critical", None)
    if flag is not None:
        return bool(flag)
    return _total_float_value(float_entry) <= threshold


def plan_board_apply(
    *,
    activities: Sequence[ActivityMaster],
    result: ScheduleResult,
    options: ScheduleOptions,
    data_date: date | None = None,
) -> tuple[list[ActivityMaster], list[BoardActivityChange], list[BoardActivitySkip], list[str]]:
    """Compute the writes without touching the repository.

    Splitting the plan from the commit is what makes the whole operation
    checkable: :func:`apply_schedule_to_board` runs this first, so a malformed
    activity or a missing date can never leave the board half-written.
    """

    if result.mode is not options.mode:
        raise ScheduleBoardApplyError("SCHEDULE_OPTIONS_RESULT_MODE_MISMATCH")

    effective_data_date = data_date if data_date is not None else options.data_date
    threshold = options.critical_activity_float_threshold
    scheduled: Mapping[str, object] = result.activities
    floats: Mapping[str, object] = result.floats

    updates: list[ActivityMaster] = []
    changes: list[BoardActivityChange] = []
    skips: list[BoardActivitySkip] = []
    unchanged: list[str] = []
    seen: set[str] = set()

    for activity in sorted(activities, key=lambda item: item.activity_id):
        seen.add(activity.activity_id)
        if activity.status is ActivityStatus.COMPLETED or activity.actual_finish is not None:
            skips.append(BoardActivitySkip(activity.activity_id, SKIP_COMPLETED))
            continue
        entry = scheduled.get(activity.activity_id)
        if entry is None:
            skips.append(BoardActivitySkip(activity.activity_id, SKIP_NOT_IN_RESULT))
            continue
        start = getattr(entry, "start", None)
        finish = getattr(entry, "finish", None)
        if start is None or finish is None or finish < start:
            skips.append(BoardActivitySkip(activity.activity_id, SKIP_INFEASIBLE_DATES))
            continue

        in_progress = activity.actual_start is not None or activity.status is ActivityStatus.IN_PROGRESS
        if in_progress:
            remaining_start = getattr(entry, "remaining_start", None)
            remaining_finish = getattr(entry, "remaining_finish", None)
            if remaining_start is None or remaining_finish is None:
                # A started activity with no remaining work has nothing for the
                # board to move; writing its finish from the early pass would
                # contradict the progress the user already entered.
                skips.append(BoardActivitySkip(activity.activity_id, SKIP_NO_REMAINING_WORK))
                continue
            if effective_data_date is not None and remaining_start < effective_data_date:
                skips.append(
                    BoardActivitySkip(activity.activity_id, SKIP_REMAINING_BEFORE_DATA_DATE)
                )
                continue
            next_values = {
                "planned_finish": remaining_finish,
                "remaining_start": remaining_start,
                "remaining_duration": int(getattr(entry, "duration", 0) or 0),
            }
        else:
            next_values = {
                "planned_finish": finish,
                "remaining_start": None,
                "remaining_duration": int(getattr(entry, "duration", 0) or 0),
            }

        dirty = {
            field: value
            for field, value in next_values.items()
            if getattr(activity, field) != value
        }
        if not dirty:
            unchanged.append(activity.activity_id)
            continue

        float_entry = floats.get(activity.activity_id)
        changes.append(
            BoardActivityChange(
                activity_id=activity.activity_id,
                planned_finish_before=activity.planned_finish,
                planned_finish_after=dirty.get("planned_finish", activity.planned_finish),
                remaining_start_before=activity.remaining_start,
                remaining_start_after=dirty.get("remaining_start", activity.remaining_start),
                remaining_duration_before=activity.remaining_duration,
                remaining_duration_after=dirty.get("remaining_duration", activity.remaining_duration),
                record_revision=activity.record_revision,
                critical=bool(
                    float_entry is not None and _is_critical(float_entry, threshold)
                ),
            )
        )
        updates.append(replace(activity, **dirty))

    missing = tuple(sorted(set(scheduled) - seen))
    return updates, changes, skips, missing


@contextmanager
def _host_transaction(transaction: Callable[[], object] | None) -> Iterator[None]:
    """Run the writes inside the caller's transaction when it has one."""

    if transaction is None:
        yield
        return
    with transaction():  # type: ignore[operator]
        yield


def apply_schedule_to_board(
    *,
    scope: BackendScope,
    result: ScheduleResult,
    options: ScheduleOptions,
    activities: Sequence[ActivityMaster],
    repository: object,
    authorization_policy: AuthorizationPolicy,
    auth_context: AuthorizationContext,
    data_date: date | None = None,
    dry_run: bool = False,
    record_audit: Callable[..., None] | None = None,
    transaction: Callable[[], object] | None = None,
) -> BoardApplyReport:
    """Commit the computed dates onto the Activity Master rows for one project.

    ``dry_run=True`` answers the same question without writing, which is how the
    "Checking Schedules" procedure (p. 296) is reproduced: the reviewer sees what
    a schedule would move before it moves.

    ``transaction`` is a zero-argument callable returning a context manager, so a
    caller that already owns a unit of work (an HTTP request, a batch schedule)
    can pass it here and have all row writes commit or roll back together.
    Without it each ``save`` owns its own transaction, which is the existing
    repository contract.
    """

    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")

    # D-44 (owner decision 2026-12-06): the platform-owner account is never
    # restricted by a permission gate. The policy already grants the owner the
    # administrator project roles, but the exemption is stated here as well so a
    # future tightening of the role table cannot lock the owner out of its own
    # board; it is asserted by test_schedule_apply_to_board_v26.py.
    if not is_platform_owner(auth_context.roles) and not authorization_policy.is_allowed(
        auth_context, Permission.PROJECT_SCHEDULE
    ):
        raise AuthorizationError("authorization denied for permission=project.schedule")

    updates, changes, skips, missing = plan_board_apply(
        activities=activities, result=result, options=options, data_date=data_date
    )

    if not dry_run:
        with _host_transaction(transaction):
            for activity, change in zip(updates, changes):
                try:
                    repository.save(  # type: ignore[attr-defined]
                        activity, expected_revision=change.record_revision
                    )
                except ActivityPersistenceError as exc:
                    code = str(exc) or "ACTIVITY_PERSISTENCE_ERROR"
                    raise ScheduleBoardApplyError(
                        "BOARD_WRITE_REJECTED:%s:%s" % (change.activity_id, code)
                    ) from exc

    effective_data_date = data_date if data_date is not None else options.data_date
    report = BoardApplyReport(
        scope=scope,
        mode=options.mode.value,
        data_date=effective_data_date,
        project_finish=result.project_finish,
        changes=tuple(changes),
        skipped=tuple(skips),
        unchanged_ids=tuple(unchanged_ids_of(changes, activities, skips, missing)),
        missing_ids=missing,
        critical_ids=tuple(
            sorted(
                activity_id
                for activity_id, entry in result.floats.items()
                if _is_critical(entry, options.critical_activity_float_threshold)
            )
        ),
        total_float={
            key: _total_float_value(entry) for key, entry in sorted(result.floats.items())
        },
        options=_options_echo(options),
        dry_run=dry_run,
    )

    if record_audit is not None and not dry_run:
        record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=auth_context.user_id,
            action=APPLY_AUDIT_ACTION,
            entity_kind="schedule",
            entity_id=None,
            detail={
                "applied": len(report.changes),
                "skipped": [skip.reason_code for skip in report.skipped],
                "mode": report.mode,
                "help_reference": HELP_REFERENCE,
            },
        )
    return report


def unchanged_ids_of(
    changes: Sequence[BoardActivityChange],
    activities: Sequence[ActivityMaster],
    skips: Sequence[BoardActivitySkip],
    missing: Sequence[str],
) -> list[str]:
    """Activities the run left exactly as they were (not skipped, not written)."""

    moved = {change.activity_id for change in changes}
    skipped = {skip.activity_id for skip in skips}
    return [
        activity.activity_id
        for activity in activities
        if activity.activity_id not in moved and activity.activity_id not in skipped
    ]


__all__ = [
    "APPLY_AUDIT_ACTION",
    "HELP_REFERENCE",
    "SKIP_COMPLETED",
    "SKIP_INFEASIBLE_DATES",
    "SKIP_NOT_IN_RESULT",
    "SKIP_NO_REMAINING_WORK",
    "SKIP_REMAINING_BEFORE_DATA_DATE",
    "BoardActivityChange",
    "BoardActivitySkip",
    "BoardApplyReport",
    "ScheduleBoardApplyError",
    "apply_schedule_to_board",
    "plan_board_apply",
]
