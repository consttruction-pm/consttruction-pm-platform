"""The Update Progress service (PRO-001): read the stores, plan, apply, record.

The tool touches exactly four things, and this service is the only place they are touched
together:

* the candidate set, which Help defines as a *date window* (Ch.6, printed "Page 13 of 61":
  Progress Spotlight highlights "the activities that fall between the last data date and the
  new data date") or as the client's selection (the dialog's second radio button);
* the early dates, which are not on the activity row. They come from the published schedule
  facts, the same authoritative CPM output the Gantt reads; a project whose facts cannot be
  read yields rows refused with ``UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING``;
* the writes: one :meth:`P6ActivityProgressAPI.update` call per changed activity, so a bulk
  Apply still appends one immutable progress event per activity, plus the assignment unit
  rows Help's third bullet moves, plus the data date itself under the same ``record_revision``
  compare-and-set Apply Actuals uses — all inside one transaction, so a refused row cannot
  leave a project half-progressed;
* the receipt: ``update_progress_runs``, immutable and hashed.

The data date is not duplicated here. ``ProjectScheduleSettings.schedule_options.data_date``
is the only live date in the product, and :mod:`construction_pm.apply_actuals_api` already
guards it; this service reads it through the same source and moves it through the same save.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence

from .activity_master_repository import ActivityMaster, ActivityPersistenceError
from .apply_actuals import (
    RECALCULATE_ALWAYS,
    RECALCULATE_BY_DURATION_TYPE,
    RECALCULATE_MODES,
    CalendarDayCounter,
    content_sha256,
)
from .apply_actuals_api import ActivitySource, ScheduleSettingsSource
from .backend_p0.models import BackendScope
from .p6_activity_progress_api import P6ActivityProgressAPI
from .p6_resource_assignment_repository import P6ResourceAssignment
from .project_schedule_settings_repository import (
    ProjectScheduleSettings,
    ProjectScheduleSettingsPersistenceError,
)
from .update_progress import (
    FORMULAS,
    LIMITATIONS,
    P6_UPDATE_PROGRESS_CONTRACT,
    SCOPE_ALL_HIGHLIGHTED,
    SCOPE_MODES,
    SCOPE_SELECTED,
    ActivityScheduleFacts,
    UpdateProgressError,
    UpdateProgressPlan,
    activity_with_target,
    assignment_targets,
    build_plan,
)
from .update_progress_persistence import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
    UpdateProgressPersistenceError,
    UpdateProgressRunStore,
)

HELP_CITATIONS: dict[str, str] = {
    "shortcut": "Ch.2 shortcut table: Alt-T, U -> Update Progress",
    "toolbar": 'Ch.3 toolbar table: "Update Progress - Opens the Update Progress dialog box. '
    'In this dialog box, you can estimate progress for spotlighted or selected activities."',
    "spotlight": 'Ch.6 Progress Spotlight, printed "Page 13 of 61": highlights "the activities '
    'that fall between the last data date and the new data date"',
    "procedure": 'Ch.6 "Update progress for spotlighted activities", printed "Page 13 of 61": '
    "Tools > Update Progress, pick a new data date, update all highlighted or only selected, "
    "recalculate by duration type or always, Apply",
    "promise": 'Ch.6, printed "Page 18 of 61": "P6 Professional will apply actual dates to the '
    "activities that should have started and finished, update the actual and remaining "
    'durations, and update the remaining units according to the new data date."',
    "dialog": 'Ch.14 "Update Progress dialog box", printed "Page 181 of 187" and "Page 182 of '
    '187": Current Data Date, New Data Date, the two scopes, the recalculate switch, and '
    "Apply's four effects",
    "at_complete_units": 'Ch. Activity Details Units tab: "At Complete Units(or Cost) = Actual '
    'Units(or Cost) + Remaining Units(or Cost)"',
}


class AssignmentStore(Protocol):
    """What the dialog needs from the assignment register.

    ``record_progress_units`` is the narrow write the repository exposes for exactly these two
    numbers. The plain ``upsert`` there refuses to change a stored assignment at all, so a store
    without the progress write cannot carry Help's third bullet and says so instead of skipping it.
    """

    def list(
        self, scope: BackendScope, activity_id: str | None = None
    ) -> tuple[P6ResourceAssignment, ...]: ...

    def record_progress_units(
        self,
        scope: BackendScope,
        assignment_id: str,
        *,
        actual_units: Any = None,
        remaining_units: Any = None,
    ) -> P6ResourceAssignment: ...


class FactsReader(Protocol):
    def __call__(
        self, scope: BackendScope, auth_context: Any = None
    ) -> Mapping[str, ActivityScheduleFacts]: ...


def _scope_payload(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


def _as_date(value: Any) -> date | None:
    """Coerce one FACT date back into a ``date``.

    ``_date_activity_fact`` serialises every scheduled date with ``isoformat()``, so the
    projection this adapter reads carries strings, not objects. The rules module counts days,
    so the conversion happens here at the boundary rather than in the arithmetic.
    """

    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def facts_from_schedule_data(data: Mapping[str, Any] | None) -> dict[str, ActivityScheduleFacts]:
    """Project the published FACT payload into the dates the dialog needs.

    ``start`` is the scheduled (planned) start, ``finish`` the planned finish and
    ``early_finish`` the CPM early finish — the three operands Help names. Nothing here is
    computed a second time.
    """

    activities = (data or {}).get("activities")
    if not isinstance(activities, Mapping):
        return {}
    out: dict[str, ActivityScheduleFacts] = {}
    for activity_id, fact in activities.items():
        if not isinstance(fact, Mapping):
            continue
        out[str(activity_id)] = ActivityScheduleFacts(
            planned_start=_as_date(fact.get("start")),
            early_finish=_as_date(fact.get("early_finish")),
            planned_finish=_as_date(fact.get("finish")),
            source="published-schedule-facts",
        )
    return out


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except Exception:  # noqa: BLE001 - a malformed unit is missing, not fatal
        return None


@dataclass(frozen=True)
class UpdateProgressService:
    """One project's Update Progress surface, over the authoritative stores."""

    settings: ScheduleSettingsSource
    activities: ActivitySource
    runs: UpdateProgressRunStore
    facts: FactsReader | None = None
    assignments: AssignmentStore | None = None
    progress_api: P6ActivityProgressAPI | None = None
    authorization_policy: Any | None = None
    clock: Callable[[], datetime] | None = None
    connection: Any | None = None
    day_resolver: Callable[[BackendScope, ProjectScheduleSettings], Any] | None = None
    run_id_factory: Callable[[str, str, str], str] | None = None

    # -- reads -------------------------------------------------------------
    def current_data_date(self, scope: BackendScope) -> date | None:
        settings = self.settings.get(scope)
        if settings is None:
            return None
        return settings.schedule_options.data_date

    def read_facts(self, scope: BackendScope, auth_context: Any = None) -> dict[str, ActivityScheduleFacts]:
        if self.facts is None:
            return {}
        return dict(self.facts(scope, auth_context) or {})

    def row(
        self,
        scope: BackendScope,
        *,
        project_name: str | None = None,
        auth_context: Any = None,
    ) -> dict[str, Any]:
        """The dialog's row: the two data dates, the settings revision, both scope counts."""

        settings = self.settings.get(scope)
        current = None if settings is None else settings.schedule_options.data_date
        rows = self.runs.list_rows(scope, limit=1)
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_row",
            "scope": _scope_payload(scope),
            "project_id": scope.project_id,
            "project_name": project_name or scope.project_id,
            "current_data_date": None if current is None else current.isoformat(),
            "settings_present": settings is not None,
            "settings_revision": None if settings is None else settings.record_revision,
            "activity_count": len(tuple(self.activities.list(scope))),
            "last_run": rows[0] if rows else None,
            "scope_modes": [
                {"value": SCOPE_ALL_HIGHLIGHTED, "label_en": "All of the highlighted activities"},
                {"value": SCOPE_SELECTED, "label_en": "Only the activities that have been selected"},
            ],
            "recalculate_modes": [
                {
                    "value": RECALCULATE_BY_DURATION_TYPE,
                    "label_en": "Based on the activity duration type",
                },
                {
                    "value": RECALCULATE_ALWAYS,
                    "label_en": "Always recalculate (Fixed Units / Fixed Units & Time)",
                },
            ],
            "help": dict(HELP_CITATIONS),
        }

    def counts(
        self,
        scope: BackendScope,
        *,
        new_data_date: Any,
        auth_context: Any = None,
    ) -> dict[str, Any]:
        """Both scope counts the dialog shows before the user picks one."""

        facts_by_id = self.read_facts(scope, auth_context)
        current = self.current_data_date(scope)
        target = None
        try:
            target = build_plan(
                activities=self.activities.list(scope),
                facts_by_id=facts_by_id,
                current_data_date=current,
                new_data_date=new_data_date,
                scope_mode=SCOPE_ALL_HIGHLIGHTED,
            )
        except UpdateProgressError as exc:
            return {"error": exc.code, "detail": exc.detail, "highlighted": 0, "facts": len(facts_by_id)}
        return {
            "highlighted": sum(1 for row in target.rows if row.in_scope),
            "refused": sum(1 for row in target.rows if not row.in_scope),
            "facts": len(facts_by_id),
            "facts_source": next(
                (row.facts.source for row in target.rows if row.facts is not None), "none"
            ),
        }

    def catalogue(self) -> dict[str, Any]:
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_catalogue",
            "scope_modes": list(SCOPE_MODES),
            "recalculate_modes": list(RECALCULATE_MODES),
            "formulas": list(FORMULAS),
            "limitations": list(LIMITATIONS),
            "duration_type_branches": {
                "duration_driven": ["Fixed Duration & Units", "Fixed Duration & Units/Time"],
                "units_driven": ["Fixed Units", "Fixed Units/Time"],
                "always_recalculate": "every activity is treated as Fixed Units or Fixed Units/Time",
            },
            "immutability": (
                "update_progress_runs has no update and no delete; each Apply is its own row, "
                "and every activity it moved owns a progress event in activity_progress_events"
            ),
            "not_implemented": [
                "Progress Spotlight curtain (CUBI has no spotlight display state, so the scope "
                "is the server-computed window)",
                'Help\'s "spotlighting turns off automatic scheduling" (CUBI\'s schedule is not '
                "in that mode)",
                "Timesheet-driven recalculation (the switch is honoured, there are no timesheets)",
            ],
            "help": dict(HELP_CITATIONS),
        }

    def list_runs(self, scope: BackendScope, *, limit: int = DEFAULT_LIST_LIMIT) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > MAX_LIST_LIMIT:
            raise UpdateProgressError("UPDATE_PROGRESS_LIMIT_INVALID", {"limit": limit})
        rows = self.runs.list_rows(scope, limit=limit)
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_run_list",
            "scope": _scope_payload(scope),
            "count": len(rows),
            "runs": list(rows),
        }

    def open_run(self, scope: BackendScope, run_id: str) -> dict[str, Any]:
        """One receipt from the register, as this family's own document.

        The register stores the columns the digest covers, so ``kind``, ``contract_version`` and
        ``help`` are the service's stamp rather than stored columns — the envelope every other read
        in the family already answers with, and what lets the dialog tell a receipt from a refusal.
        ``verified`` is the store's own re-derivation of the digest. ``applied`` is not recoverable:
        it counted the writes as they happened, so a past run is read through the register's
        ``*_count`` columns instead, and the client is told so rather than being handed a guess.
        """

        stored = self.runs.get(scope, run_id)
        if stored is None:
            raise UpdateProgressError("UPDATE_PROGRESS_RUN_NOT_FOUND", {"run_id": run_id})
        document = dict(stored)
        document.setdefault("kind", "p6_update_progress_run")
        document.setdefault("contract_version", P6_UPDATE_PROGRESS_CONTRACT)
        document.setdefault("help", dict(HELP_CITATIONS))
        return document

    # -- the compare-and-set guard ----------------------------------------
    @staticmethod
    def _check_settings_revision(
        settings: ProjectScheduleSettings, expected_settings_revision: Any
    ) -> None:
        """The same guard Apply Actuals uses, because this tool moves the same field."""

        if isinstance(expected_settings_revision, bool) or not isinstance(
            expected_settings_revision, int
        ):
            raise UpdateProgressError(
                "UPDATE_PROGRESS_SETTINGS_REVISION_INVALID",
                {"expected_settings_revision": expected_settings_revision},
            )
        if expected_settings_revision != settings.record_revision:
            raise UpdateProgressError(
                "UPDATE_PROGRESS_SETTINGS_STALE",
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
        new_data_date: Any,
        scope_mode: str = SCOPE_ALL_HIGHLIGHTED,
        recalculate_mode: str = RECALCULATE_BY_DURATION_TYPE,
        selected_ids: Sequence[str] | None = None,
        expected_settings_revision: Any = None,
        project_name: str | None = None,
        auth_context: Any = None,
    ) -> UpdateProgressPlan:
        settings = self.settings.get(scope)
        if settings is None:
            raise UpdateProgressError("UPDATE_PROGRESS_SETTINGS_MISSING")
        if expected_settings_revision is not None:
            self._check_settings_revision(settings, expected_settings_revision)
        activities = tuple(self.activities.list(scope))
        facts_by_id = self.read_facts(scope, auth_context)
        if activities and not facts_by_id:
            # ActivityMaster carries no planned_start and no early_finish column, and those two
            # dates are three of Help's four bullets. A project with no readable schedule
            # projection therefore gets a refusal naming the missing source, not a plan built
            # from the dates the master does happen to hold.
            raise UpdateProgressError(
                "UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING",
                {"activities": len(activities), "facts_source": "none"},
            )
        assignments_by_activity = self._assignments_by_activity(scope, activities)
        counter = CalendarDayCounter(
            None if self.day_resolver is None else self.day_resolver(scope, settings)
        )
        return build_plan(
            activities=activities,
            facts_by_id=facts_by_id,
            assignments_by_activity=assignments_by_activity,
            current_data_date=settings.schedule_options.data_date,
            new_data_date=new_data_date,
            recalculate_mode=recalculate_mode,
            scope_mode=scope_mode,
            selected_ids=selected_ids,
            counter=counter,
            project_name=project_name or scope.project_id,
            settings_revision=settings.record_revision,
        )

    def _assignments_by_activity(
        self, scope: BackendScope, activities: Iterable[ActivityMaster]
    ) -> dict[str, tuple[P6ResourceAssignment, ...]] | None:
        if self.assignments is None:
            return None
        out: dict[str, tuple[P6ResourceAssignment, ...]] = {
            activity.activity_id: () for activity in activities
        }
        for assignment in self.assignments.list(scope):
            if assignment.activity_id in out:
                out[assignment.activity_id] = out[assignment.activity_id] + (assignment,)
        return out

    # -- applying ----------------------------------------------------------
    def run(
        self,
        scope: BackendScope,
        *,
        new_data_date: Any,
        scope_mode: str = SCOPE_ALL_HIGHLIGHTED,
        recalculate_mode: str = RECALCULATE_BY_DURATION_TYPE,
        selected_ids: Sequence[str] | None = None,
        expected_settings_revision: Any,
        actor_user_id: str,
        project_name: str | None = None,
        auth_context: Any = None,
    ) -> dict[str, Any]:
        """Write the promised rows, move the data date, record the run — or do none of it."""

        plan = self.plan(
            scope,
            new_data_date=new_data_date,
            scope_mode=scope_mode,
            recalculate_mode=recalculate_mode,
            selected_ids=selected_ids,
            expected_settings_revision=expected_settings_revision,
            project_name=project_name,
            auth_context=auth_context,
        )
        settings = self.settings.get(scope)
        if settings is None:
            raise UpdateProgressError("UPDATE_PROGRESS_SETTINGS_MISSING")
        self._check_settings_revision(settings, expected_settings_revision)
        changed = plan.changed_rows()
        if not changed:
            raise UpdateProgressError(
                "UPDATE_PROGRESS_NOTHING_TO_APPLY",
                {
                    "considered": len(plan.rows),
                    "refused": sum(1 for row in plan.rows if not row.in_scope),
                },
            )

        now = self._now()
        run_id = self._run_id(scope, now, actor_user_id)
        stored_activities = {
            activity.activity_id: activity for activity in self.activities.list(scope)
        }
        updated: list[str] = []
        event_ids: list[str] = []
        units_written: list[str] = []

        with self._transaction():
            for row in changed:
                activity = stored_activities[row.activity_id]
                rebuilt = activity_with_target(row, activity)
                try:
                    if self.progress_api is not None:
                        result = self.progress_api.update(
                            rebuilt,
                            expected_revision=activity.record_revision,
                            auth_context=_require_auth_context(auth_context),
                        )
                        revision = (
                            result.get("activity", {}).get("record_revision")
                            if isinstance(result, Mapping)
                            else None
                        )
                        if revision is not None:
                            event_ids.append(f"{row.activity_id}@{revision}")
                    else:
                        self.activities.save(rebuilt, expected_revision=activity.record_revision)
                except ActivityPersistenceError as exc:
                    raise UpdateProgressError(
                        "UPDATE_PROGRESS_ACTIVITY_WRITE_REFUSED",
                        {"activity_id": row.activity_id, "detail": str(exc)},
                    ) from exc
                except ValueError as exc:  # the progress API's own refusals
                    if isinstance(exc, UpdateProgressError):
                        raise
                    raise UpdateProgressError(
                        "UPDATE_PROGRESS_ACTIVITY_WRITE_REFUSED",
                        {"activity_id": row.activity_id, "detail": str(exc)},
                    ) from exc
                updated.append(row.activity_id)
                units_written.extend(self._write_assignment_units(scope, row, run_id))
            moved = replace(
                settings,
                schedule_options=replace(
                    settings.schedule_options, data_date=plan.new_data_date
                ),
            )
            try:
                stored_settings = self.settings.save(
                    moved, expected_revision=settings.record_revision
                )
            except ProjectScheduleSettingsPersistenceError as exc:
                raise UpdateProgressError(
                    "UPDATE_PROGRESS_SETTINGS_WRITE_REFUSED", {"detail": str(exc)}
                ) from exc
            payload = self._receipt(
                run_id=run_id,
                scope=scope,
                plan=plan,
                actor_user_id=actor_user_id,
                requested_at=now.isoformat(),
                settings_revision=stored_settings.record_revision,
                updated_activity_ids=updated,
                progress_event_ids=event_ids,
            )
            try:
                self.runs.insert(payload)
            except UpdateProgressPersistenceError as exc:
                raise UpdateProgressError(
                    "UPDATE_PROGRESS_RUN_REFUSED",
                    {"code": exc.code, "detail": exc.detail},
                ) from exc
        payload["applied"] = {
            "activities_updated": len(updated),
            "assignment_units_updated": len(units_written),
            "progress_events_recorded": len(event_ids),
            "data_date_moved_to": plan.new_data_date.isoformat(),
            "settings_revision": stored_settings.record_revision,
        }
        return payload

    def _write_assignment_units(
        self, scope: BackendScope, row: Any, run_id: str
    ) -> list[str]:
        """Help's third bullet lands on the assignment rows it computed them from."""

        if self.assignments is None:
            return []
        targets = assignment_targets(row)
        if not targets:
            return []
        writer = getattr(self.assignments, "record_progress_units", None)
        if not callable(writer):
            raise UpdateProgressError(
                "UPDATE_PROGRESS_ASSIGNMENT_UNITS_UNWRITABLE",
                {
                    "activity_id": row.activity_id,
                    "assignments": len(targets),
                    "store": type(self.assignments).__name__,
                },
            )
        stored = {
            assignment.assignment_id: assignment
            for assignment in self.assignments.list(scope, activity_id=row.activity_id)
        }
        written: list[str] = []
        for target in targets:
            assignment = stored.get(target["assignment_id"])
            if assignment is None:
                continue
            updates: dict[str, Any] = {}
            if "actual_units" in target:
                updates["actual_units"] = _decimal_or_none(target["actual_units"])
            if "remaining_units" in target:
                updates["remaining_units"] = _decimal_or_none(target["remaining_units"])
            if not updates:
                continue
            try:
                writer(
                    scope,
                    assignment.assignment_id,
                    actual_units=updates.get("actual_units"),
                    remaining_units=updates.get("remaining_units"),
                )
            except UpdateProgressError:
                raise
            except ValueError as exc:
                raise UpdateProgressError(
                    "UPDATE_PROGRESS_ASSIGNMENT_WRITE_REFUSED",
                    {
                        "assignment_id": assignment.assignment_id,
                        "detail": str(exc),
                        "wanted": updates,
                    },
                ) from exc
            written.append(assignment.assignment_id)
        return written

    def _receipt(
        self,
        *,
        run_id: str,
        scope: BackendScope,
        plan: UpdateProgressPlan,
        actor_user_id: str,
        requested_at: str,
        settings_revision: int,
        updated_activity_ids: Sequence[str],
        progress_event_ids: Sequence[str],
    ) -> dict[str, Any]:
        plan_payload = plan.to_payload()
        digest_input = {
            "run_id": run_id,
            "scope": _scope_payload(scope),
            "actor_user_id": actor_user_id,
            "requested_at": requested_at,
            "scope_mode": plan.scope_mode,
            "recalculate_mode": plan.recalculate_mode,
            "previous_data_date": (
                None if plan.current_data_date is None else plan.current_data_date.isoformat()
            ),
            "new_data_date": plan.new_data_date.isoformat(),
            "settings_revision": settings_revision,
            "updated_activity_ids": list(updated_activity_ids),
            "progress_event_ids": list(progress_event_ids),
            "totals": dict(plan.totals),
            "plan": plan_payload,
        }
        digest = content_sha256(digest_input)
        return {
            "kind": "p6_update_progress_run",
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "run_id": run_id,
            "scope": _scope_payload(scope),
            "actor_user_id": actor_user_id,
            "requested_at": requested_at,
            "scope_mode": plan.scope_mode,
            "recalculate_mode": plan.recalculate_mode,
            "previous_data_date": digest_input["previous_data_date"],
            "new_data_date": digest_input["new_data_date"],
            "settings_revision": settings_revision,
            "updated_activity_ids": list(updated_activity_ids),
            "progress_event_ids": list(progress_event_ids),
            "totals": dict(plan.totals),
            "plan": plan_payload,
            "content_sha256": digest,
            "help": dict(HELP_CITATIONS),
        }

    def _now(self) -> datetime:
        if self.clock is not None:
            value = self.clock()
            if isinstance(value, datetime):
                return value
        return datetime.now(timezone.utc)

    def _run_id(self, scope: BackendScope, now: datetime, actor_user_id: str) -> str:
        if self.run_id_factory is not None:
            return self.run_id_factory(scope.project_id, now.isoformat(), actor_user_id)
        seed = (
            f"{scope.tenant_id}|{scope.project_id}|{scope.project_revision}"
            f"|{now.isoformat()}|{actor_user_id}"
        )
        return "up-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]

    class _NoTransaction:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *_: object) -> bool:
            return False

    def _transaction(self) -> Any:
        """One write scope for the whole Apply.

        A composition that hands the progress API its own ``TransactionManager`` reuses that
        manager rather than opening a second transaction on the same connection; a bare SQLite
        connection is wrapped directly, and a connection that is already inside a transaction is
        joined, never re-opened.
        """

        manager = None if self.progress_api is None else getattr(
            self.progress_api, "transaction_manager", None
        )
        if manager is not None:
            return manager.transaction()
        connection = self.connection
        if connection is None or not hasattr(connection, "execute"):
            return UpdateProgressService._NoTransaction()
        return _SqliteTransaction(connection)


def _require_auth_context(auth_context: Any) -> Any:
    """The progress API needs a context; a composition without one is a wiring bug."""

    if auth_context is None:
        raise UpdateProgressError("UPDATE_PROGRESS_AUTH_CONTEXT_MISSING")
    return auth_context


class _SqliteTransaction:
    """One write transaction on the deployment's connection.

    The activity rows, the assignment rows, the settings row and the receipt either all land
    or none of them do, which is what makes a refused row recoverable.
    """

    def __init__(self, connection: Any) -> None:
        self._connection = connection
        self._began = False

    def __enter__(self) -> None:
        if not getattr(self._connection, "in_transaction", False):
            self._connection.execute("BEGIN IMMEDIATE")
            self._began = True

    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        if not self._began:
            return False
        if exc_type is None:
            self._connection.commit()
            return False
        self._connection.rollback()
        return False


__all__ = [
    "HELP_CITATIONS",
    "UpdateProgressService",
    "facts_from_schedule_data",
]
