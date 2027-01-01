from __future__ import annotations

"""Authoritative snapshot -> Shared Scheduling Core evaluation boundary."""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Mapping

from .leveling_log import (
    LevelingRunFacts,
    conflicts_before_leveling,
    residual_conflicts_after_leveling,
)
from .schedule_input_snapshot_repository import ScheduleInputSnapshot
from .schedule_completeness import completeness_from_evaluation
from .schedule_snapshot_materializer import MaterializedScheduleInput, materialize_schedule_snapshot
from .scheduling.calendar_context import CalendarResolverRegistry
from .scheduling.calculation_context import CalculationContext
from .scheduling.diagnostics import (
    ScheduleDiagnostic,
    ScheduleInfeasibilityError,
)
from .scheduling.forward_pass import ScheduledActivity
from .scheduling.leveling_scheduler import schedule_with_resource_leveling
from .scheduling.leveling_boundary import SchedulerLevelingInput
from .scheduling.leveling_cost_recalculation import LevelingCostInputs
from .scheduling.project_relationships import (
    ExternalProjectRelationshipError,
    resolve_ignore_other_project_relationships,
)
from .scheduling.resource_dependent_placement import (
    PLACEMENT_DIRECTION_EARLY,
    PLACEMENT_DIRECTION_LATE,
    ResourceDependentPlacementResult,
    demands_at_final_schedule,
    place_resource_dependent_assignments,
)
from .scheduling.calendar_resolution import resolve_relationship_lag_resolvers
from .scheduling.schedule import ScheduleResult, schedule
from .scheduling.schedule_checks import (
    ScheduleCheckFinding,
    evaluate_schedule_checks,
    resolve_schedule_check_assignments,
    resolve_schedule_check_baseline,
    resolve_schedule_check_thresholds,
    schedule_check_analyses,
    schedule_check_rule_indices,
    schedule_check_rule_populations,
)
from .scheduling.schedule_options import ScheduleMode
from .scheduling.time_forward_pass import TimeScheduledActivity
from .scheduling.time_schedule import (
    FloatExecutionPolicy,
    TimeScheduleOptions,
    TimeScheduleResult,
    time_schedule,
)


class ScheduleEvaluationError(ValueError):
    """Raised when an immutable snapshot cannot be evaluated safely."""


@dataclass(frozen=True)
class ScheduleEvaluationResult:
    """Auditable result of one authoritative scheduling calculation."""

    snapshot_id: str
    snapshot_hash: str
    calculation_identity: str
    calculation_run_identity: str
    project_id: str
    project_revision: int
    mode: str
    date_result: ScheduleResult | None = None
    time_activities: Mapping[str, TimeScheduledActivity] | None = None
    time_result: TimeScheduleResult | None = None
    resource_dependent_placement: ResourceDependentPlacementResult | None = None
    # Explicit schedule-quality findings derived from this exact input/result.
    schedule_check_findings: tuple[ScheduleCheckFinding, ...] = ()
    # Denominators the Check Schedule report divides its counts by (Help p.34:
    # targets are percentages of activities or relationships). Counted from the
    # same immutable input the findings came from, so the report never has to
    # invent a population in the browser.
    schedule_check_population: Mapping[str, int] | None = None
    # SCH-006: the fourth number (how many activities this evaluation produced)
    # beside the snapshot population it was calculated from, with every activity id
    # that left a population and the code that accounts for it. Counted here, at the
    # boundary that owns both sides, so no caller has to infer a population from the
    # size of a payload.
    schedule_completeness: Mapping[str, object] | None = None
    # Which declared Check Schedule analyses this calculation could not run, and why.
    # Carried beside the findings so the report can tell "checked and clean" from
    # "no data date to check against" instead of leaving a zero count to be read as a pass.
    schedule_check_analyses: tuple[Mapping[str, str], ...] = ()
    # The population each excluded rule analysed for itself, keyed by rule id. Help prints an
    # exclusion clause on several analyses, so a rule's percentage divides by this base rather
    # than by ``schedule_check_population`` whenever the two differ.
    schedule_check_rule_bases: Mapping[str, int] | None = None
    # The two terms an index-style analysis is measured over, keyed by rule id: BEI's numerator is
    # completed activities and its denominator is baseline activities due by the data date, and neither
    # is a share of the other, so the payload states both instead of making a reader divide findings by
    # a base that counts something else.
    schedule_check_rule_indices: Mapping[str, Mapping[str, int]] | None = None
    # The threshold values this run's findings were actually counted against, including the defaults
    # it fell back to. Help prints one number of its own (352 hours for Long Lags) and leaves the
    # rest to Check Schedule Thresholds, so a report has to say which set produced its counts; a
    # rule with no value is listed in ``schedule_check_analyses`` and carries no key here.
    schedule_check_thresholds: Mapping[str, Decimal] = field(default_factory=dict)
    # True when this project's Schedule Options say "Ignore Other Project Relationships" and this
    # single-snapshot calculation satisfied that instruction here, at the boundary that knows which
    # activities the snapshot owns. The engine never sees the flag (schedule.py:1019 refuses it
    # because an id alone cannot tell a foreign activity from a broken one), so without this field
    # an applied setting and a silently dropped one would look identical in the run record.
    other_project_relationships_ignored: bool = False

    @property
    def evaluated_activity_ids(self) -> tuple[str, ...]:
        """The activity ids this evaluation actually produced dates for."""
        if self.date_result is not None:
            return tuple(sorted(self.date_result.activities))
        if self.time_activities is not None:
            return tuple(sorted(self.time_activities))
        return ()

    @property
    def evaluated_activity_count(self) -> int:
        """The evaluator output activity count that SCH-006 asks to compare."""
        return len(self.evaluated_activity_ids)

    @property
    def diagnostics(self) -> tuple[ScheduleDiagnostic, ...]:
        """Stable findings for this run (for example, negative float)."""
        if self.date_result is not None:
            return self.date_result.diagnostics
        return ()

    @property
    def project_finish(self) -> date | datetime:
        if self.date_result is not None:
            return self.date_result.project_finish
        if self.time_activities:
            return max(item.finish for item in self.time_activities.values())
        raise ScheduleEvaluationError("EVALUATION_HAS_NO_ACTIVITIES")


def evaluate_schedule_snapshot(
    snapshot: ScheduleInputSnapshot,
    calculation_context: CalculationContext,
    calendar_registry: CalendarResolverRegistry,
    *,
    leveling_input: SchedulerLevelingInput | None = None,
    cost_inputs: LevelingCostInputs | None = None,
    float_execution: FloatExecutionPolicy | None = None,
    leveling_recorder: Callable[[LevelingRunFacts], None] | None = None,
    schedule_check_thresholds: Mapping[str, object] | None = None,
    schedule_check_assignments: Mapping[str, object] | None = None,
    schedule_check_baseline: Mapping[str, object] | None = None,
) -> ScheduleEvaluationResult:
    """Materialize and evaluate one immutable snapshot.

    The evaluator never reads mutable repositories during calculation. The
    snapshot and CalculationContext are the complete calculation inputs.

    Identity compatibility:
    - New snapshots bind to deterministic v2 semantic identity.
    - Pre-v2 snapshots remain explicitly supported until migrated.

    Resource-leveling ScheduleOptions are routed explicitly through the
    authoritative leveling seam when the application supplies its already
    mapped SchedulerLevelingInput. Post-leveling cost recalculation receives the
    application-bound LevelingCostInputs (persisted assignments and effective
    rate facts); this evaluator still reads no repository while calculating.

    ``schedule_check_thresholds`` carries the operator's Check Schedule Thresholds settings. They
    change no date and no float - only which findings the check layer counts - so the calculation
    identity is deliberately unaffected and the applied set travels on the result for the report to
    echo. A value that cannot be read raises here rather than silently widening a rule.

    ``schedule_check_assignments`` carries how many resources, roles and expenses each activity has,
    for Help's Resource / Cost analysis. It is a check-only input like the thresholds: it changes no
    date, no float and no calculation identity, and the evaluator still reads no repository for it -
    the caller hands the facts in, and an activity it does not describe stays out of that analysis
    instead of being reported as unassigned.

    ``schedule_check_baseline`` carries the project baseline facts for Help's Late Activities analysis:
    whether the project has a project baseline at all, which one, and the finish it gives each activity.
    Check-only like the two above - no date, no float, no calculation identity moves - and read by the
    caller, never here: an absent fact set leaves the analysis reported as unrun rather than scoring
    every activity on time against a baseline nobody read.
    """
    if calculation_context.input_snapshot_id != snapshot.snapshot_id:
        raise ScheduleEvaluationError("INPUT_SNAPSHOT_ID_MISMATCH")
    if calculation_context.project_id != snapshot.scope.project_id:
        raise ScheduleEvaluationError("PROJECT_ID_MISMATCH")
    if calculation_context.project_version != snapshot.scope.project_revision:
        raise ScheduleEvaluationError("PROJECT_REVISION_MISMATCH")
    if calculation_context.tenant_id is not None and calculation_context.tenant_id != snapshot.scope.tenant_id:
        raise ScheduleEvaluationError("TENANT_ID_MISMATCH")
    if snapshot.calculation_identity_version == 2:
        identity_matches = (
            calculation_context.calculation_identity == snapshot.calculation_identity
        )
    elif snapshot.calculation_identity_version == 1:
        identity_matches = (
            calculation_context.legacy_calculation_identity == snapshot.calculation_identity
        )
    else:
        raise ScheduleEvaluationError("INVALID_CALCULATION_IDENTITY_VERSION")
    if not identity_matches:
        raise ScheduleEvaluationError("CALCULATION_IDENTITY_MISMATCH")

    materialized = materialize_schedule_snapshot(snapshot, calendar_registry)
    return _evaluate_materialized(
        materialized,
        snapshot,
        calculation_context,
        leveling_input=leveling_input,
        cost_inputs=cost_inputs,
        float_execution=float_execution,
        leveling_recorder=leveling_recorder,
        schedule_check_thresholds=schedule_check_thresholds,
        schedule_check_assignments=schedule_check_assignments,
        schedule_check_baseline=schedule_check_baseline,
    )


def _evaluate_materialized(
    materialized: MaterializedScheduleInput,
    snapshot: ScheduleInputSnapshot,
    calculation_context: CalculationContext,
    *,
    leveling_input: SchedulerLevelingInput | None = None,
    cost_inputs: LevelingCostInputs | None = None,
    float_execution: FloatExecutionPolicy | None = None,
    leveling_recorder: Callable[[LevelingRunFacts], None] | None = None,
    schedule_check_thresholds: Mapping[str, object] | None = None,
    schedule_check_assignments: Mapping[str, object] | None = None,
    schedule_check_baseline: Mapping[str, object] | None = None,
) -> ScheduleEvaluationResult:
    source = materialized.schedule_input
    # Resolved before any calculating so an unreadable setting fails the request rather than
    # producing a schedule whose report quietly applied the defaults instead.
    applied_thresholds = resolve_schedule_check_thresholds(schedule_check_thresholds)
    # Same reasoning for the assignment facts: a malformed entry raises here rather than quietly
    # shrinking Help's Resource / Cost population to whatever the check layer could parse.
    applied_assignments = resolve_schedule_check_assignments(schedule_check_assignments)
    # And for the baseline facts: an answer that states no baseline id while claiming one is assigned
    # has to raise here rather than reach the Late Activities analysis as an empty comparison.
    applied_baseline = resolve_schedule_check_baseline(schedule_check_baseline)
    # Resolve the multi-project routing flag before anything is calculated. A snapshot carries one
    # project's activities, so "ignore other project relationships" is either already true of this
    # graph -- in which case the calculation goes ahead -- or the snapshot holds an edge that leaves
    # its own activity set, which is a data claim this boundary cannot settle and has to name. It
    # used to be refused whatever the graph said, so a Help-documented checkbox disabled scheduling
    # for every project that had it turned on.
    try:
        engine_options, other_project_relationships_ignored = (
            resolve_ignore_other_project_relationships(
                source.schedule_options,
                activity_ids={activity.id for activity in source.activities},
                relationships=source.relationships,
            )
        )
    except ExternalProjectRelationshipError as exc:
        raise ScheduleEvaluationError(
            "SCHEDULE_IGNORE_OTHER_PROJECT_RELATIONSHIPS_UNRESOLVED"
        ) from exc
    try:
        if source.mode.value == "DATE_BASED":
            resolver = materialized.calendar_registry.resolve(source.project_calendar)
            relationship_lag_resolvers = resolve_relationship_lag_resolvers(
                source, materialized.calendar_registry
            )
            activity_resolvers = {
                assignment.activity_id: materialized.calendar_registry.resolve(
                    assignment.calendar
                )
                for assignment in source.activity_calendar_assignments
            }
            leveling_requested = _resource_leveling_requested(source.schedule_options)
            placement_required = bool(source.resource_dependent_assignment_facts)
            leveling_facts: tuple[Any, Any, Any, Any] | None = None
            if leveling_requested:
                if leveling_input is None:
                    raise ScheduleEvaluationError("SCHEDULE_LEVELING_INPUT_REQUIRED")
                # Conflicts are counted only when someone will read them: the
                # ledger walk is O(demands) and the default path must stay as
                # cheap as it was before the leveling log existed. When the count
                # itself cannot be taken, the run is not logged at all -- a row
                # asserting "no conflicts" would be a claim, not an observation.
                conflicts_before = (
                    None
                    if leveling_recorder is None
                    else _observe(lambda: conflicts_before_leveling(leveling_input))
                )
                try:
                    result, forward_shifts, backward_shifts = schedule_with_resource_leveling(
                        activities=source.activities,
                        relationships=source.relationships,
                        project_start=source.project_start,
                        resolver=resolver,
                        leveling_input=leveling_input,
                        project_finish=source.project_finish,
                        constraints=source.constraints,
                        options=engine_options,
                        calculation_context=calculation_context,
                        relationship_lag_resolvers=relationship_lag_resolvers,
                        activity_resolvers=activity_resolvers,
                        cost_assignments=(
                            () if cost_inputs is None else cost_inputs.assignments
                        ),
                        cost_resources=(
                            None if cost_inputs is None else cost_inputs.resources
                        ),
                        cost_project_currency=(
                            None if cost_inputs is None else cost_inputs.project_currency
                        ),
                    )
                except Exception as exc:
                    if leveling_recorder is not None:
                        _record_failed_leveling(
                            leveling_recorder,
                            snapshot=snapshot,
                            calculation_context=calculation_context,
                            source=source,
                            leveling_input=leveling_input,
                            conflicts_before=(
                                () if conflicts_before is None else conflicts_before
                            ),
                            error=exc,
                        )
                    raise
                if leveling_recorder is not None and conflicts_before is not None:
                    residuals = _observe(
                        lambda: residual_conflicts_after_leveling(
                            leveling_input,
                            final_activities=result.activities,
                            resolver=resolver,
                            activity_resolvers=activity_resolvers,
                        )
                    )
                    if residuals is not None:
                        leveling_facts = (
                            forward_shifts,
                            backward_shifts,
                            conflicts_before,
                            residuals,
                        )
            else:
                if placement_required and leveling_input is None:
                    raise ScheduleEvaluationError("SCHEDULE_RESOURCE_INPUT_REQUIRED")
                result = schedule(
                    activities=source.activities,
                    relationships=source.relationships,
                    project_start=source.project_start,
                    resolver=resolver,
                    project_finish=source.project_finish,
                    constraints=source.constraints,
                    options=engine_options,
                    calculation_context=calculation_context,
                    relationship_lag_resolvers=relationship_lag_resolvers,
                    activity_resolvers=activity_resolvers,
                )
            placement = None
            if placement_required:
                # Placement is triggerable by immutable RD facts even when no
                # leveling option is enabled. Capacities and demand are already
                # bound by the application resolver; no repository is read here.
                assert leveling_input is not None
                resource_dependent_activity_ids = frozenset(
                    fact.activity_id
                    for fact in source.resource_dependent_assignment_facts
                )
                committed_demands = demands_at_final_schedule(
                    forward_activities=leveling_input.forward_activities,
                    final_activities=result.activities,
                    resolver=resolver,
                    activity_resolvers=activity_resolvers,
                    excluded_activity_ids=resource_dependent_activity_ids,
                )
                placement = place_resource_dependent_assignments(
                    facts=source.resource_dependent_assignment_facts,
                    activities=result.activities,
                    capacities=leveling_input.capacities,
                    committed_demands=committed_demands,
                    # Assignment early/late windows are derived from the
                    # authoritative CPM early/late dates of this same run; this
                    # module never recalculates activity dates or float. In
                    # ALAP mode ``result.activities`` are the scheduled late
                    # dates, so the CPM early dates are bound explicitly.
                    early_activities=result.early_activities,
                    late_activities=result.late_activities,
                    # Competing nondriving assignments use the exact activity
                    # priority fields and order that the Shared Core applies to
                    # activity leveling. No client or parallel ordering is used.
                    priority_activities={
                        activity.activity_id: activity
                        for activity in leveling_input.forward_activities
                    },
                    priorities=leveling_input.options.priorities,
                    # ALAP selects the late activity schedule. The separate
                    # resource-leveling preservation flag controls the activity
                    # passes; it must not force every nondriving assignment to a
                    # late window when ScheduleMode remains EARLIEST.
                    placement_direction=(
                        PLACEMENT_DIRECTION_LATE
                        if result.mode is ScheduleMode.ALAP
                        else PLACEMENT_DIRECTION_EARLY
                    ),
                )
            run_identity = _run_identity(
                snapshot.snapshot_hash,
                calculation_context.calculation_identity,
                _canonical_result(result),
                leveling_input_identity=_leveling_input_identity(leveling_input),
                resource_dependent_placement=(
                    None if placement is None else placement.to_payload()
                ),
            )
            if leveling_facts is not None and leveling_recorder is not None:
                forward_shifts, backward_shifts, conflicts_before, residuals = leveling_facts
                _record_leveling(
                    leveling_recorder,
                    LevelingRunFacts(
                        outcome="recorded",
                        snapshot_id=snapshot.snapshot_id,
                        snapshot_hash=snapshot.snapshot_hash,
                        calculation_identity=calculation_context.calculation_identity,
                        calculation_run_identity=run_identity,
                        project_id=source.project_id,
                        project_revision=source.project_revision,
                        mode=source.mode.value,
                        leveling_input=leveling_input,
                        forward_shifts=tuple(forward_shifts),
                        backward_shifts=tuple(backward_shifts),
                        conflicts_before=tuple(conflicts_before),
                        residual_over_allocations=tuple(residuals),
                        # The same run's assignment ledger: a nondriving placement that
                        # failed while the activity moved is a leveling failure the
                        # activity-level conflicts cannot report (Ch.6 index 302).
                        resource_dependent_placement=placement,
                    ),
                )
            return ScheduleEvaluationResult(
                snapshot_id=snapshot.snapshot_id,
                snapshot_hash=snapshot.snapshot_hash,
                calculation_identity=calculation_context.calculation_identity,
                calculation_run_identity=run_identity,
                project_id=source.project_id,
                project_revision=source.project_revision,
                mode=source.mode.value,
                other_project_relationships_ignored=other_project_relationships_ignored,
                date_result=result,
                resource_dependent_placement=placement,
                schedule_check_findings=evaluate_schedule_checks(
                    source,
                    date_result=result,
                    thresholds=applied_thresholds,
                    assignments=applied_assignments,
                    baseline=applied_baseline,
                ),
                schedule_check_analyses=schedule_check_analyses(
                    source,
                    date_result=result,
                    thresholds=applied_thresholds,
                    # The raw input, not the resolved mapping: "no caller gave me facts" and "a caller
                    # gave me facts that name nothing here" are different reasons, and resolving first
                    # would flatten the first into the second.
                    assignments=schedule_check_assignments,
                    baseline=schedule_check_baseline,
                ),
                schedule_check_rule_bases=schedule_check_rule_populations(
                    source,
                    date_result=result,
                    assignments=schedule_check_assignments,
                    baseline=schedule_check_baseline,
                ),
                schedule_check_rule_indices=schedule_check_rule_indices(
                    source, baseline=schedule_check_baseline
                ),
                schedule_check_thresholds=applied_thresholds,
                schedule_check_population={
                    "activities": len(source.activities),
                    "relationships": len(source.relationships),
                },
                schedule_completeness=completeness_from_evaluation(
                    source_activities=source.activities,
                    output_ids=tuple(result.activities),
                    identity={
                        "snapshot_id": snapshot.snapshot_id,
                        "snapshot_hash": snapshot.snapshot_hash,
                        "calculation_run_identity": run_identity,
                        "project_id": source.project_id,
                        "project_revision": source.project_revision,
                        "mode": source.mode.value,
                    },
                ),
            )

        activities = source.activities
        relationships = source.relationships
        constraints = source.constraints
        timed_result = time_schedule(
            activities=activities,
            relationships=relationships,
            project_start=source.project_start,
            project_finish=source.project_finish,
            registry=materialized.calendar_registry,
            constraints=constraints,
            options=TimeScheduleOptions(
                relationship_lag_calendar=source.schedule_options.relationship_lag_calendar,
                start_to_start_lag_calculation_type=source.schedule_options.start_to_start_lag_calculation_type,
                data_date=(
                    datetime.combine(
                        source.schedule_options.data_date,
                        datetime.min.time(),
                        tzinfo=source.project_start.tzinfo,
                    )
                    if source.schedule_options.data_date is not None
                    else None
                ),
            ),
            float_policy=float_execution,
        )
        run_identity = _run_identity(
            snapshot.snapshot_hash,
            calculation_context.calculation_identity,
            _canonical_result(timed_result),
        )
        return ScheduleEvaluationResult(
            snapshot_id=snapshot.snapshot_id,
            snapshot_hash=snapshot.snapshot_hash,
            calculation_identity=calculation_context.calculation_identity,
            calculation_run_identity=run_identity,
            project_id=source.project_id,
            project_revision=source.project_revision,
            mode=source.mode.value,
            other_project_relationships_ignored=other_project_relationships_ignored,
            time_activities=timed_result.early_activities,
            time_result=timed_result,
            schedule_check_findings=evaluate_schedule_checks(
                source,
                time_result=timed_result,
                thresholds=applied_thresholds,
                assignments=applied_assignments,
                baseline=applied_baseline,
            ),
            schedule_check_analyses=schedule_check_analyses(
                source,
                time_result=timed_result,
                thresholds=applied_thresholds,
                assignments=schedule_check_assignments,
                baseline=schedule_check_baseline,
            ),
            schedule_check_rule_bases=schedule_check_rule_populations(
                source,
                time_result=timed_result,
                assignments=schedule_check_assignments,
                baseline=schedule_check_baseline,
            ),
            schedule_check_rule_indices=schedule_check_rule_indices(
                source, baseline=schedule_check_baseline
            ),
            schedule_check_thresholds=applied_thresholds,
            schedule_check_population={
                "activities": len(source.activities),
                "relationships": len(source.relationships),
            },
            schedule_completeness=completeness_from_evaluation(
                source_activities=source.activities,
                output_ids=tuple(timed_result.early_activities),
                identity={
                    "snapshot_id": snapshot.snapshot_id,
                    "snapshot_hash": snapshot.snapshot_hash,
                    "calculation_run_identity": run_identity,
                    "project_id": source.project_id,
                    "project_revision": source.project_revision,
                    "mode": source.mode.value,
                },
            ),
        )
    except ScheduleEvaluationError:
        raise
    except ScheduleInfeasibilityError as exc:
        # Preserve the stable schedule diagnostic code across the evaluation
        # boundary instead of collapsing every infeasible input into an opaque
        # failure. Callers may rely on the ``SCHEDULE_INFEASIBLE:<CODE>`` form.
        raise ScheduleEvaluationError(
            f"SCHEDULE_INFEASIBLE:{exc.code.value}"
        ) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise ScheduleEvaluationError("SCHEDULE_EVALUATION_FAILED") from exc


def _observe(observe: Callable[[], Any]) -> Any | None:
    """Take one measurement for the leveling log, or ``None`` when it cannot be taken.

    ``None`` means "unknown", and the caller logs nothing rather than logging a zero.
    The leveling log is a register *about* a calculation; it must not be able to change
    the answer the calculation gives, so an observer's own failure stops here.
    """

    try:
        return observe()
    except Exception:  # noqa: BLE001 - a broken observer never fails a schedule run
        return None


def _record_leveling(
    recorder: Callable[[LevelingRunFacts], None], facts: LevelingRunFacts
) -> None:
    """Hand one completed run to the register, best-effort.

    The leveled result is already computed and is what the caller receives; a register
    that cannot accept the row loses the row, not the request.
    """

    try:
        recorder(facts)
    except Exception:  # noqa: BLE001 - the schedule answer outranks the log write
        return


def _record_failed_leveling(
    recorder: Callable[[LevelingRunFacts], None],
    *,
    snapshot: ScheduleInputSnapshot,
    calculation_context: CalculationContext,
    source: object,
    leveling_input: SchedulerLevelingInput,
    conflicts_before: tuple[Any, ...],
    error: BaseException,
) -> None:
    """Record the attempt the scheduler refused to return.

    A leveled run that ends in ``FINAL_RESOURCE_OVERALLOCATION`` has no result, but
    the unresolved conflicts are exactly what the log is for: "if any resource
    assignment fails leveling, it is noted in the leveling report" (Ch.6 index 302).
    The residual ledger is therefore the pre-run conflicts -- nothing was accepted --
    and the run identity is derived from the failure text, so the same refusal
    replays to the same row instead of accumulating one row per retry.

    Recording here is best-effort: the scheduling error is the authoritative outcome
    of the call and must never be replaced by a logging error.
    """

    try:
        error_text = f"{type(error).__name__}:{error}"[:512]
        recorder(
            LevelingRunFacts(
                outcome="failed",
                snapshot_id=snapshot.snapshot_id,
                snapshot_hash=snapshot.snapshot_hash,
                calculation_identity=calculation_context.calculation_identity,
                calculation_run_identity=_run_identity(
                    snapshot.snapshot_hash,
                    calculation_context.calculation_identity,
                    {"leveling_failure": error_text},
                    leveling_input_identity=_leveling_input_identity(leveling_input),
                ),
                project_id=source.project_id,
                project_revision=source.project_revision,
                mode=source.mode.value,
                leveling_input=leveling_input,
                conflicts_before=tuple(conflicts_before),
                residual_over_allocations=tuple(conflicts_before),
                error=error_text,
            )
        )
    except Exception:  # noqa: BLE001 - the scheduling error outranks a log failure
        return


def _resource_leveling_requested(options: object) -> bool:
    return any(
        getattr(options, name)
        for name in (
            "level_all_resources",
            "level_within_float",
            "min_float_to_preserve",
            "over_allocation_percentage",
            "resource_list",
            "priority_list",
            "preserve_scheduled_early_and_late_dates",
            "recalculate_resource_costs",
        )
    )


def _canonical_result(value: object) -> object:
    if isinstance(value, Mapping):
        return {
            str(key): _canonical_result(item)
            for key, item in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (tuple, list)):
        return [_canonical_result(item) for item in value]
    if hasattr(value, "__dataclass_fields__"):
        return {
            name: _canonical_result(getattr(value, name))
            for name in value.__dataclass_fields__
        }
    if hasattr(value, "value") and not isinstance(value, (str, bytes)):
        raw = getattr(value, "value")
        if isinstance(raw, (str, int, float, bool)):
            return raw
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _leveling_input_identity(leveling_input: SchedulerLevelingInput | None) -> Mapping[str, str] | None:
    if leveling_input is None or not leveling_input.has_bound_provenance:
        return None
    return {
        "source_snapshot_id": str(leveling_input.source_snapshot_id),
        "source_snapshot_hash": str(leveling_input.source_snapshot_hash),
        "source_calculation_identity": str(leveling_input.source_calculation_identity),
        "resource_facts_hash": str(leveling_input.resource_facts_hash),
        "calendar_manifest_hash": str(leveling_input.calendar_manifest_hash),
    }


def _run_identity(
    snapshot_hash: str,
    calculation_identity: str,
    result: object,
    *,
    leveling_input_identity: Mapping[str, str] | None = None,
    resource_dependent_placement: Mapping[str, object] | None = None,
) -> str:
    payload: dict[str, object] = {
        "snapshot_hash": snapshot_hash,
        "calculation_identity": calculation_identity,
        "result": _canonical_result(result),
        "leveling_input_identity": _canonical_result(leveling_input_identity),
    }
    if resource_dependent_placement is not None:
        payload["resource_dependent_placement"] = _canonical_result(
            resource_dependent_placement
        )
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
