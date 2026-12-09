"""The Apply Actuals service (PRO-002): read the stores, plan, apply, record.

Everything the reference product says the tool touches is here, and nothing else:

* the projects to update, with *their own* current data date and planned start — read from
  ``project_schedule_settings``, so a project with no settings row is reported as having
  none instead of being shown a date the product invented;
* the window — the financial periods that end inside ``new_data_date`` and no earlier run
  consumed, which is what keeps a repeated Apply from counting the same actuals twice;
* the arithmetic — :func:`construction_pm.apply_actuals.remaining_duration_after_actuals`,
  the two branches of the dialog's one switch;
* the two writes — the activity master rows and the data date, in one transaction on the
  deployment's connection, so a refused row cannot leave a half-applied project behind;
* the receipt — ``apply_actuals_runs``, immutable, hashed, and the answer to "what did the
  tool do last Tuesday".
"""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Mapping, Protocol

from .activity_master_repository import ActivityMaster, ActivityPersistenceError
from .apply_actuals import (
    APPLY_ACTUALS_CONTRACT,
    DATA_DATE_MODES,
    DATA_DATE_PER_PROJECT,
    HELP_CITATIONS,
    LIMITATIONS,
    LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN,
    LIMITATION_CALENDAR_UNBOUND,
    LIMITATION_PERCENT_COMPLETE_LEFT,
    LIMITATION_PROGRESS_BASIS_MISSING,
    LIMITATION_RECALCULATE_OPTION_ABSENT,
    LIMITATION_TIMESHEETS_ABSENT,
    LIMITATION_UNITS_RATE_MISSING,
    P6_APPLY_ACTUALS_CONTRACT,
    PROGRESS_BASES,
    RECALCULATE_ALWAYS,
    RECALCULATE_BY_DURATION_TYPE,
    RECALCULATE_MODES,
    ActivityActualInputs,
    ApplyActualsError,
    ApplyActualsPlan,
    CalendarDayCounter,
    build_run,
    period_candidates,
    select_window,
    target_for_activity,
    activity_with_target,
    validate_request,
)
from .apply_actuals_persistence import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
    ApplyActualsPersistenceError,
    ApplyActualsRunStore,
)
from .backend_p0.models import BackendScope
from .p6_activity_period_actual_repository import P6ActivityPeriodActual
from .p6_financial_period_repository import P6FinancialPeriod
from .project_schedule_settings_repository import (
    ProjectScheduleSettings,
    ProjectScheduleSettingsPersistenceError,
)

_LIMITATION_ORDER = (
    LIMITATION_PROGRESS_BASIS_MISSING,
    LIMITATION_UNITS_RATE_MISSING,
    LIMITATION_CALENDAR_UNBOUND,
    LIMITATION_PERCENT_COMPLETE_LEFT,
    LIMITATION_RECALCULATE_OPTION_ABSENT,
    LIMITATION_TIMESHEETS_ABSENT,
    LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN,
)


class ScheduleSettingsSource(Protocol):
    def get(self, scope: BackendScope) -> ProjectScheduleSettings | None: ...

    def save(
        self, settings: ProjectScheduleSettings, expected_revision: int | None = None
    ) -> ProjectScheduleSettings: ...


class ActivitySource(Protocol):
    def list(self, scope: BackendScope) -> tuple[ActivityMaster, ...]: ...

    def save(
        self, activity: ActivityMaster, expected_revision: int | None = None
    ) -> ActivityMaster: ...


class PeriodSource(Protocol):
    def list(self, scope: BackendScope) -> tuple[P6FinancialPeriod, ...]: ...


class ActualSource(Protocol):
    def list(
        self,
        scope: BackendScope,
        activity_id: str | None = None,
        period_id: str | None = None,
    ) -> tuple[P6ActivityPeriodActual, ...]: ...


class AssignmentRow(Protocol):
    activity_id: str
    units: Decimal | None
    actual_units: Decimal | None
    remaining_units: Decimal | None
    units_per_time: Decimal | None


class AssignmentSource(Protocol):
    def list(
        self, scope: BackendScope, activity_id: str | None = None
    ) -> tuple[AssignmentRow, ...]: ...


def _sum(values: list[Decimal | None]) -> Decimal | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return sum(present, Decimal("0"))


@dataclass(frozen=True)
class ApplyActualsService:
    """One project's apply-actuals surface, over the authoritative stores."""

    settings: ScheduleSettingsSource
    activities: ActivitySource
    periods: PeriodSource
    actuals: ActualSource
    runs: ApplyActualsRunStore
    assignments: AssignmentSource | None = None
    clock: Callable[[], datetime] | None = None
    connection: Any | None = None
    day_resolver: Callable[[BackendScope, ProjectScheduleSettings], Any] | None = None
    run_id_factory: Callable[[str, str, str], str] | None = None

    # -- reads -------------------------------------------------------------
    def read_settings(self, scope: BackendScope) -> ProjectScheduleSettings | None:
        return self.settings.get(scope)

    def current_data_date(self, scope: BackendScope) -> date | None:
        settings = self.settings.get(scope)
        if settings is None:
            return None
        return settings.schedule_options.data_date

    def row(
        self, scope: BackendScope, *, project_name: str | None = None
    ) -> dict[str, Any]:
        """The dialog's row for this project: the four columns Help names, plus the
        dates the arrows can step over and how many runs are already recorded."""

        settings = self.settings.get(scope)
        periods = tuple(self.periods.list(scope))
        current = None if settings is None else settings.schedule_options.data_date
        with _register_reads():
            runs = self.runs.list_rows(scope, limit=1)
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_row",
            "scope": _scope_payload(scope),
            "project_id": scope.project_id,
            "project_name": project_name or scope.project_id,
            "project_name_source": "session" if project_name else "project_id_fallback",
            "current_data_date": None if current is None else current.isoformat(),
            "planned_start": (
                None
                if settings is None
                else (
                    settings.project_start.isoformat()
                    if settings.project_start is not None
                    else None
                )
            ),
            "settings_present": settings is not None,
            "settings_revision": None if settings is None else settings.record_revision,
            "schedule_mode": None if settings is None else settings.mode.value,
            "period_count": len(periods),
            "period_candidates": [
                candidate.isoformat() for candidate in period_candidates(periods, current_data_date=current)
            ],
            "recalculate_modes": [
                {"value": RECALCULATE_BY_DURATION_TYPE, "label_en": "Based on activity duration type"},
                {"value": RECALCULATE_ALWAYS, "label_en": "Always recalculate (Fixed Units / Fixed Units & Time)"},
            ],
            "data_date_modes": [
                {"value": DATA_DATE_PER_PROJECT, "label_en": "Each project uses its own new data date"},
                {"value": "shared", "label_en": "The same new data date for all projects"},
            ],
            "last_run": runs[0] if runs else None,
            "help": dict(HELP_CITATIONS),
        }

    def catalogue(self) -> dict[str, Any]:
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_catalogue",
            "recalculate_modes": list(RECALCULATE_MODES),
            "data_date_modes": list(DATA_DATE_MODES),
            "progress_bases": list(PROGRESS_BASES),
            "limitations": list(LIMITATIONS),
            "duration_type_branches": {
                "duration_driven": [
                    "Fixed Duration & Units",
                    "Fixed Duration & Units/Time",
                ],
                "units_driven": ["Fixed Units", "Fixed Units/Time"],
                "always_recalculate": "every activity uses the units-driven branch",
            },
            "immutability": (
                "apply_actuals_runs has no update and no delete; a period is applied once, "
                "and a corrected run is a new run"
            ),
            "help": dict(HELP_CITATIONS),
        }

    def list_runs(self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > MAX_LIST_LIMIT:
            raise ApplyActualsError("APPLY_ACTUALS_LIMIT_INVALID", {"limit": limit})
        with _register_reads():
            rows = self.runs.list_rows(scope, limit=limit)
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_run_list",
            "scope": _scope_payload(scope),
            "count": len(rows),
            "runs": list(rows),
        }

    def open_run(self, scope: BackendScope, run_id: str) -> dict[str, Any]:
        with _register_reads():
            stored = self.runs.get(scope, run_id)
        if stored is None:
            raise ApplyActualsError("APPLY_ACTUALS_RUN_NOT_FOUND", {"run_id": run_id})
        return stored

    # -- the compare-and-set guard ----------------------------------------
    @staticmethod
    def _check_settings_revision(settings: Any, expected_settings_revision: Any) -> None:
        """One guard, used by both endpoints that receive the field.

        The revision is the settings row's own ``record_revision`` (``read_settings``), so a
        window that has not re-read the row since an Admin edit loses here rather than writing
        against a data date it no longer has.
        """
        if isinstance(expected_settings_revision, bool) or not isinstance(
            expected_settings_revision, int
        ):
            raise ApplyActualsError(
                "APPLY_ACTUALS_SETTINGS_REVISION_INVALID",
                {"expected_settings_revision": expected_settings_revision},
            )
        if expected_settings_revision != settings.record_revision:
            # The dialog was built on a different revision of the settings row, so its
            # current data date is not the one the project has now.
            raise ApplyActualsError(
                "APPLY_ACTUALS_SETTINGS_STALE",
                {
                    "expected_settings_revision": expected_settings_revision,
                    "record_revision": settings.record_revision,
                },
            )

    # -- planning ----------------------------------------------------------
    def plan(
        self,
        scope: BackendScope,
        *,
        mode: str = RECALCULATE_BY_DURATION_TYPE,
        data_date_mode: str = DATA_DATE_PER_PROJECT,
        new_data_date: Any,
        project_name: str | None = None,
        expected_settings_revision: Any = None,
    ) -> ApplyActualsPlan:
        settings = self.settings.get(scope)
        if settings is None:
            # Without schedule settings there is no current data date and no planned
            # start, i.e. the two columns the dialog is built from do not exist.
            raise ApplyActualsError("APPLY_ACTUALS_SETTINGS_MISSING")
        if expected_settings_revision is not None:
            # The field is in the request envelope, so the preview honours it: a window
            # built on a settings revision the project no longer has cannot be applied,
            # and showing its arithmetic first only hides that at the run.
            self._check_settings_revision(settings, expected_settings_revision)
        current = settings.schedule_options.data_date
        mode, data_date_mode, requested = validate_request(
            mode=mode,
            data_date_mode=data_date_mode,
            new_data_date=new_data_date,
            current_data_date=current,
        )
        periods = tuple(self.periods.list(scope))
        applied = self._applied_periods(scope)
        window = select_window(
            periods=periods,
            current_data_date=current,
            new_data_date=requested,
            applied_period_ids=applied,
        )
        window_ids = frozenset(period.period_id for period in window)
        inputs_by_activity = self._inputs(
            scope,
            window_ids,
            period_ends={period.period_id: period.end_date for period in periods},
            measured_on=requested,
        )
        counter = CalendarDayCounter(
            None if self.day_resolver is None else self.day_resolver(scope, settings)
        )
        targets = tuple(
            target_for_activity(
                inputs=inputs_by_activity[activity.activity_id],
                mode=mode,
                new_data_date=requested,
                day_counter=counter,
                project_start=settings.project_start,
            )
            for activity in self.activities.list(scope)
        )
        limitations = [
            candidate
            for candidate in _LIMITATION_ORDER
            if any(candidate in target.result.limitations for target in targets)
        ]
        if counter.is_calendar_bound is False and LIMITATION_CALENDAR_UNBOUND not in limitations:
            limitations.append(LIMITATION_CALENDAR_UNBOUND)
        limitations.append(LIMITATION_TIMESHEETS_ABSENT)
        # The window's period actuals stay where the user entered them; the run moves
        # the data date and the activity master rows, it does not re-bucket units.
        limitations.append(LIMITATION_ASSIGNMENT_BUCKETS_NOT_REWRITTEN)
        return ApplyActualsPlan(
            scope=scope,
            project_id=scope.project_id,
            project_name=project_name or scope.project_id,
            current_data_date=current,
            project_start=settings.project_start,
            new_data_date=requested,
            mode=mode,
            window_period_ids=tuple(period.period_id for period in window),
            window_periods=tuple(
                {
                    "period_id": period.period_id,
                    "name": period.name,
                    "start_date": period.start_date,
                    "end_date": period.end_date,
                    "status": period.status,
                }
                for period in window
            ),
            period_candidates=period_candidates(periods, current_data_date=current),
            targets=targets,
            limitations=tuple(dict.fromkeys(limitations)),
            data_date_mode=data_date_mode,
        )

    def _applied_periods(self, scope: BackendScope) -> frozenset[str]:
        reader = getattr(self.runs, "applied_periods", None)
        if not callable(reader):
            return frozenset()
        with _register_reads():
            return frozenset(reader(scope))

    def _inputs(
        self,
        scope: BackendScope,
        window_ids: frozenset[str],
        *,
        period_ends: Mapping[str, str] | None = None,
        measured_on: date | None = None,
    ) -> dict[str, ActivityActualInputs]:
        """Per activity: the window's rows, and the work an earlier run already applied.

        ``period_actuals`` is deliberately the window only -- it is what the receipt
        records as applied and what the run's totals add up. ``prior_units`` is the sum of
        the rows whose period ended on or before the new data date but which this window
        does not carry, because a period already applied by an earlier run stays applied:
        progress accumulates, it does not restart.
        """

        activities = tuple(self.activities.list(scope))
        rows = tuple(self.actuals.list(scope))
        by_activity: dict[str, list[P6ActivityPeriodActual]] = {}
        prior: dict[str, Decimal] = {}
        for row in rows:
            if row.period_id in window_ids:
                by_activity.setdefault(row.activity_id, []).append(row)
                continue
            end = None if period_ends is None else period_ends.get(row.period_id)
            if end is None or measured_on is None or end > measured_on.isoformat():
                continue
            prior[row.activity_id] = prior.get(row.activity_id, Decimal("0")) + (
                row.actual_units
                if isinstance(row.actual_units, Decimal)
                else Decimal("0")
            )
        assignment_summary: dict[str, tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None]] = {}
        if self.assignments is not None:
            for activity in activities:
                listed = tuple(self.assignments.list(scope, activity.activity_id))
                assignment_summary[activity.activity_id] = (
                    _sum([row.units for row in listed]),
                    _sum([row.actual_units for row in listed]),
                    _sum([row.remaining_units for row in listed]),
                    _sum([row.units_per_time for row in listed]),
                )
        result: dict[str, ActivityActualInputs] = {}
        for activity in activities:
            planned, stored_actual, remaining, rate = assignment_summary.get(
                activity.activity_id, (None, None, None, None)
            )
            duration = (
                activity.duration_value
                if isinstance(activity.duration_value, Decimal)
                else Decimal(str(activity.duration_value))
            )
            if rate is None and planned is not None and planned > 0 and duration > 0:
                # No stored Units/Time: the plan itself implies the rate, which is the
                # statement the reference product makes for a Fixed Units activity whose
                # duration and units are both known.
                rate = planned / duration
            result[activity.activity_id] = ActivityActualInputs(
                activity=activity,
                period_actuals=tuple(by_activity.get(activity.activity_id, ())),
                planned_units=planned,
                stored_actual_units=stored_actual,
                assignment_remaining_units=remaining,
                units_per_time=rate,
                prior_units=prior.get(activity.activity_id, Decimal("0")),
            )
        return result

    # -- the write ---------------------------------------------------------
    def run(
        self,
        scope: BackendScope,
        *,
        mode: str = RECALCULATE_BY_DURATION_TYPE,
        data_date_mode: str = DATA_DATE_PER_PROJECT,
        new_data_date: Any,
        expected_settings_revision: int,
        actor_user_id: str,
        project_name: str | None = None,
    ) -> dict[str, Any]:
        """Apply the window, move the data date, record the run — or do none of it."""

        plan = self.plan(
            scope,
            mode=mode,
            data_date_mode=data_date_mode,
            new_data_date=new_data_date,
            project_name=project_name,
        )
        settings = self.settings.get(scope)
        if settings is None:
            raise ApplyActualsError("APPLY_ACTUALS_SETTINGS_MISSING")
        self._check_settings_revision(settings, expected_settings_revision)
        if not plan.window_period_ids:
            raise ApplyActualsError(
                "APPLY_ACTUALS_WINDOW_EMPTY",
                {
                    "current_data_date": (
                        None if plan.current_data_date is None else plan.current_data_date.isoformat()
                    ),
                    "new_data_date": plan.new_data_date.isoformat(),
                },
            )

        changed = [target for target in plan.targets if target.changed]
        updated: list[str] = []
        now = self._now()
        requested_at = now.isoformat()
        run_id = self._run_id(scope, now, actor_user_id)
        stored_activities = {
            activity.activity_id: activity for activity in self.activities.list(scope)
        }

        with self._transaction():
            for target in changed:
                activity = stored_activities[target.activity_id]
                rebuilt = activity_with_target(activity, target)
                try:
                    self.activities.save(rebuilt, expected_revision=activity.record_revision)
                except ActivityPersistenceError as exc:
                    raise ApplyActualsError(
                        "APPLY_ACTUALS_ACTIVITY_WRITE_REFUSED",
                        {"activity_id": target.activity_id, "detail": str(exc)},
                    ) from exc
                updated.append(target.activity_id)
            moved = replace(
                settings,
                schedule_options=replace(
                    settings.schedule_options, data_date=plan.new_data_date
                ),
            )
            try:
                stored_settings = self.settings.save(moved, expected_revision=settings.record_revision)
            except ProjectScheduleSettingsPersistenceError as exc:
                raise ApplyActualsError(
                    "APPLY_ACTUALS_SETTINGS_WRITE_REFUSED", {"detail": str(exc)}
                ) from exc
            receipt = build_run(
                run_id=run_id,
                plan=plan,
                actor_user_id=actor_user_id,
                requested_at=requested_at,
                data_date_mode=data_date_mode,
                applied_period_ids=plan.window_period_ids,
                updated_activity_ids=updated,
                settings_revision=stored_settings.record_revision,
            )
            try:
                self.runs.insert(receipt)
            except ApplyActualsPersistenceError as exc:
                raise ApplyActualsError(
                    "APPLY_ACTUALS_RUN_REFUSED",
                    {"code": getattr(exc, "code", str(exc)), "detail": str(exc)},
                ) from exc
        payload = receipt.to_payload()
        payload["applied"] = {
            "activities_updated": len(updated),
            "data_date_moved_to": plan.new_data_date.isoformat(),
            "settings_revision": stored_settings.record_revision,
        }
        return payload

    def _now(self) -> datetime:
        if self.clock is not None:
            value = self.clock()
            if isinstance(value, datetime):
                return value
        return datetime.now(timezone.utc)

    def _run_id(self, scope: BackendScope, now: datetime, actor_user_id: str) -> str:
        if self.run_id_factory is not None:
            return self.run_id_factory(scope.project_id, now.isoformat(), actor_user_id)
        seed = f"{scope.tenant_id}|{scope.project_id}|{scope.project_revision}|{now.isoformat()}|{actor_user_id}"
        return "aa-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]

    class _NoTransaction:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *_: object) -> bool:
            return False

    def _transaction(self) -> Any:
        connection = self.connection
        if connection is None or not hasattr(connection, "execute"):
            return ApplyActualsService._NoTransaction()
        return _SqliteTransaction(connection)


class _SqliteTransaction:
    """One write transaction on the deployment's connection.

    ``SQLiteActivityMasterRepository.save`` and ``SQLiteProjectScheduleSettingsRepository.save``
    both honour an ambient transaction, so the activity rows, the data date and the receipt
    either all land or none of them do.
    """

    def __init__(self, connection: Any) -> None:
        self._connection = connection
        self._owns = False

    def __enter__(self) -> None:
        if not getattr(self._connection, "in_transaction", False):
            self._connection.execute("BEGIN IMMEDIATE")
            self._owns = True

    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        if not self._owns:
            return False
        if exc_type is None:
            self._connection.commit()
            return False
        if getattr(self._connection, "in_transaction", False):
            self._connection.rollback()
        return False


@contextmanager
def _register_reads():
    """Translate a register refusal into the answer the HTTP boundary maps.

    ``apply_actuals_persistence`` reports a document that no longer matches its own hash
    with :class:`ApplyActualsPersistenceError`. That is the sibling of
    :class:`ApplyActualsError`, not its subclass, so left alone it escapes the router's
    ``except`` and the request dies without a response instead of answering 500 with the
    code the boundary already knows how to phrase.
    """

    try:
        yield
    except ApplyActualsPersistenceError as exc:
        raise ApplyActualsError(exc.code, exc.detail) from exc


def _scope_payload(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


__all__ = [
    "APPLY_ACTUALS_CONTRACT",
    "ActivitySource",
    "ActualSource",
    "ApplyActualsService",
    "AssignmentSource",
    "PeriodSource",
    "ScheduleSettingsSource",
]
