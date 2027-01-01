from __future__ import annotations

"""Schedule Query -> authoritative scheduling application adapter."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import json
from typing import Callable, Iterable, Mapping

from construction_pm.backend_p0.schedule_query import ScheduleQueryApplicationService
from construction_pm.backend_p0.errors import BackendApplicationError, ErrorCategory
from construction_pm.backend_p0.models import BackendScope
from construction_pm.application.authorization import AuthorizationContext, AuthorizationPolicy

from construction_pm.control_intelligence.contracts import SourceReference
from construction_pm.control_intelligence.graph import ControlDomain
from construction_pm.control_intelligence.scenario import ScenarioChange
from construction_pm.control_intelligence.query import ScheduleQueryAnswer, ScheduleQueryKind, ScheduleQueryRequest
from construction_pm.leveling_log import LevelingRunFacts, LevelingSink
from construction_pm.schedule_completeness import (
    ScheduleCompletenessError,
    attach_returned_facts,
    attach_stored_count,
    build_completeness_document,
    require_explained,
)
from construction_pm.schedule_evaluator import (
    ScheduleEvaluationError,
    ScheduleEvaluationResult,
    evaluate_schedule_snapshot,
)
from construction_pm.schedule_calculation_context_repository import CalculationContextRepository
from construction_pm.schedule_input_snapshot_repository import ScheduleInputSnapshot, ScheduleInputSnapshotRepository
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.time_schedule import FloatExecutionPolicy
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.leveling_cost_recalculation import LevelingCostInputs
from construction_pm.scheduling.schedule_checks import (
    ASSIGNMENT_COUNT_KEYS,
    build_schedule_check_payload,
    resolve_schedule_check_assignments,
    resolve_schedule_check_baseline,
    resolve_schedule_check_thresholds,
)


@dataclass(frozen=True)
class AuthoritativeScheduleQueryProvider:
    """Executes a query against one immutable schedule snapshot.

    Natural-language interpretation is intentionally outside this adapter.
    The query kind and constraints select deterministic projections of the
    already-calculated schedule result.
    """

    snapshot_repository: ScheduleInputSnapshotRepository
    calendar_registry_factory: Callable[[], CalendarResolverRegistry]
    calculation_context_repository: CalculationContextRepository | None = None
    leveling_input_resolver: Callable[[ScheduleInputSnapshot, CalculationContext, CalendarResolverRegistry, AuthorizationContext], SchedulerLevelingInput | None] | None = None
    # Supplies the persisted assignment and effective-rate facts needed when the
    # snapshot enables post-leveling cost recalculation. The evaluator receives
    # them as immutable LevelingCostInputs and reads no repository itself.
    cost_inputs_resolver: Callable[[ScheduleInputSnapshot, CalculationContext, AuthorizationContext], LevelingCostInputs | None] | None = None
    # Help p. 124's Resource / Cost analysis asks a question no schedule snapshot can answer: whether
    # anything at all is assigned to each activity. Assignment and expense rows keep their own
    # revision-scoped stores, which the composer reads only to validate cross-references and then
    # leaves out of the snapshot (authoritative_schedule_input_composer.py:365-370). This seam supplies
    # the counts at read time as a check-only input: it changes no date, no float and no calculation
    # identity, and an unwired or unauthorized read leaves the analysis reported as unrun rather than
    # putting every activity of the project on the report.
    assignment_facts_resolver: (
        Callable[[BackendScope, AuthorizationContext], Mapping[str, Mapping[str, object]] | None]
        | None
    ) = None
    # Help p. 52's Late Activities analysis asks a second question outside the snapshot: which baseline
    # is the project baseline, and what finish does it give each activity. Both live in their own
    # revision-scoped stores - the slot because an operator assigns a baseline without recapturing it,
    # the windows because a baseline is a frozen copy of the schedule - so the seam reads both and an
    # unwired composition leaves the analysis reported as unrun. Like the seam above it is check-only:
    # no date, no float and no calculation identity is touched.
    baseline_facts_resolver: (
        Callable[[BackendScope, AuthorizationContext], Mapping[str, object] | None] | None
    ) = None
    # Execution-only float settings. The policy can change elapsed time but not
    # a calculated value; the calculation run identity stays identical for any
    # worker count.
    float_execution: FloatExecutionPolicy | None = None
    # Optional leveling-log sink. The evaluator knows what a run did; the tenant,
    # project and actor are request facts that this adapter owns, so the sink arrives
    # scope-free and is bound per request below. ``None`` keeps the pre-SCH-005 path.
    leveling_recorder: LevelingSink | None = None

    # SCH-006's stored half. The calculation must not read a mutable table, so the
    # persisted population size arrives as a callable that the composition root binds
    # to its repository, and is used for one thing only: the completeness number
    # served with an answer. It is never consulted for a calculated value, so two
    # reads of one snapshot still agree. ``(None, reason)`` is a legitimate answer and
    # leaves the stored side reported as unmeasured rather than guessed.
    stored_activity_counter: (
        Callable[[BackendScope], tuple[int | None, str]] | None
    ) = None

    def read_stored_population(
        self, scope: BackendScope
    ) -> tuple[int | None, str] | None:
        """Ask the wired repository how many activities it stores, or say why it cannot."""
        counter = self.stored_activity_counter
        if counter is None:
            return None
        try:
            value = counter(scope)
        except Exception:  # a failed count is a reported gap, never a silent zero
            return (None, "stored_count_read_failed")
        if not isinstance(value, tuple) or len(value) != 2:
            return (None, "stored_count_counter_shape")
        count, source = value
        if count is None:
            return (None, str(source or "stored_count_unavailable"))
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            return (None, "stored_count_not_a_count")
        return (count, str(source or "activity_master_count"))

    def read_schedule_check_assignments(
        self,
        snapshot: ScheduleInputSnapshot,
        auth_context: AuthorizationContext | None,
    ) -> Mapping[str, Mapping[str, int]] | None:
        """Fill the Resource / Cost input for every activity the snapshot carries, or say None.

        ``None`` is the only honest answer when the facts cannot be read - no seam wired, no authorized
        caller, or a store that refused the read - and the check layer turns it into an analysis
        reported as unrun rather than a project-wide finding. The seam names only activities that have
        something assigned; the snapshot's own activity list supplies the zeroes, because Help's pass
        rule needs to know which activities were looked at, not only which ones were mentioned
        (engineering-v26 pages.txt:34446-34453, printed p. 124 of 187).
        """
        resolver = self.assignment_facts_resolver
        if resolver is None or auth_context is None:
            return None
        if (
            auth_context.tenant_id != snapshot.scope.tenant_id
            or auth_context.project_id != snapshot.scope.project_id
        ):
            raise ScheduleEvaluationError("ASSIGNMENT_FACTS_AUTHORIZATION_SCOPE_MISMATCH")
        activity_ids = _snapshot_activity_ids(snapshot)
        try:
            stated = resolver(snapshot.scope, auth_context)
        except Exception:  # an unreadable assignment table is a reported gap, never a silent zero
            return None
        if stated is None:
            return None
        try:
            counts = resolve_schedule_check_assignments(stated)
        except ValueError:  # a seam that answers with an unusable shape has not answered at all
            return None
        return {
            activity_id: counts.get(
                activity_id, dict.fromkeys(ASSIGNMENT_COUNT_KEYS, 0)
            )
            for activity_id in activity_ids
        }

    def read_schedule_check_baseline(
        self,
        snapshot: ScheduleInputSnapshot,
        auth_context: AuthorizationContext | None,
    ) -> Mapping[str, object] | None:
        """The project baseline's finish per activity, or ``None`` when it could not be read.

        Three answers have to stay distinct here, because Help's analysis means something different by
        each: ``None`` is "this caller could not read the baseline", the unrun case (no seam, no
        authorized caller, a refused or failed read); ``{"assigned": False, ...}`` is "this project has
        no project baseline", which the check reports as its own cause; and an ``assigned`` baseline
        with no row for an activity is that activity's no-counterpart case, judged against its planned
        finish (engineering-v26 pages.txt:30742-30749, printed p. 52 of 187). So unlike the Resource /
        Cost read above, an empty ``finishes`` map is a real answer and is passed through as one, and
        nothing here is padded with zeroes - padding would turn "the baseline never covered this
        activity" into "the baseline says no date", which is a different claim about the book.
        """
        resolver = self.baseline_facts_resolver
        if resolver is None or auth_context is None:
            return None
        if (
            auth_context.tenant_id != snapshot.scope.tenant_id
            or auth_context.project_id != snapshot.scope.project_id
        ):
            raise ScheduleEvaluationError("BASELINE_FACTS_AUTHORIZATION_SCOPE_MISMATCH")
        try:
            stated = resolver(snapshot.scope, auth_context)
        except Exception:  # an unreadable baseline table is a reported gap, never a silent zero
            return None
        if stated is None:
            return None
        try:
            return resolve_schedule_check_baseline(stated)
        except ValueError:  # a seam that answers with an unusable shape has not answered at all
            return None

    def bind_leveling_recorder(
        self, auth_context: AuthorizationContext
    ) -> Callable[[LevelingRunFacts], None] | None:
        """Scope the leveling recorder to the request's actor.

        The evaluator must not know who asked: reading the scope out of the
        calculation would make the log a side channel for mutable request state. This
        returns the closure that supplies the scope, or ``None`` when no register is
        wired, so a caller without one behaves exactly as before.
        """

        recorder = self.leveling_recorder
        if recorder is None:
            return None
        tenant_id = auth_context.tenant_id
        project_id = auth_context.project_id
        actor_user_id = auth_context.user_id

        def _record(facts: LevelingRunFacts) -> None:
            recorder(
                facts,
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
            )

        return _record

    def execute(
        self,
        request: ScheduleQueryRequest,
        *,
        calculation_context: CalculationContext | None = None,
        auth_context: AuthorizationContext | None = None,
    ) -> ScheduleQueryAnswer:
        scope = BackendScope(
            request.scope.tenant_id,
            request.scope.project_id,
            request.scope.project_revision,
        )
        snapshot_id = _resolve_snapshot_id(request, calculation_context)
        snapshot = self.snapshot_repository.get(scope, snapshot_id)
        if snapshot is None:
            raise ValueError("SCHEDULE_INPUT_SNAPSHOT_NOT_FOUND")

        if self.calculation_context_repository is not None:
            persisted = self.calculation_context_repository.get(
                scope,
                snapshot.snapshot_id,
                expected_calculation_identity=snapshot.calculation_identity,
            )
            if persisted is None:
                raise ValueError("CALCULATION_CONTEXT_NOT_FOUND")
            calculation_context = persisted.context
        elif calculation_context is None:
            raise ValueError("CALCULATION_CONTEXT_REQUIRED")

        if request.kind is ScheduleQueryKind.SCENARIO:
            _validate_snapshot_context(snapshot, calculation_context)
            source = SourceReference(
                source_id=snapshot.snapshot_id,
                source_type="schedule-input-snapshot",
                locator=f"/schedule/input-snapshots/{snapshot.snapshot_id}",
                revision=request.scope.project_revision,
                content_hash=snapshot.snapshot_hash,
            )
            data = _project_result(request, None, source)
            return ScheduleQueryAnswer(
                query_id=request.query_id,
                scope=request.scope,
                answer_key="schedule.query.result",
                data=data,
                source_refs=(source,),
            )

        try:
            calendar_registry = self.calendar_registry_factory()
            leveling_input = None
            leveling_requested = _snapshot_requests_resource_leveling(snapshot)
            placement_required = _snapshot_has_resource_dependent_facts(snapshot)
            if self.leveling_input_resolver is not None and (
                leveling_requested or placement_required
            ):
                if auth_context is None:
                    raise ScheduleEvaluationError(
                        "LEVELING_AUTHORIZATION_CONTEXT_REQUIRED"
                        if leveling_requested
                        else "RESOURCE_PLACEMENT_AUTHORIZATION_CONTEXT_REQUIRED"
                    )
                if (
                    auth_context.tenant_id != snapshot.scope.tenant_id
                    or auth_context.project_id != snapshot.scope.project_id
                ):
                    raise ScheduleEvaluationError(
                        "LEVELING_AUTHORIZATION_SCOPE_MISMATCH"
                        if leveling_requested
                        else "RESOURCE_PLACEMENT_AUTHORIZATION_SCOPE_MISMATCH"
                    )
                leveling_input = self.leveling_input_resolver(
                    snapshot, calculation_context, calendar_registry, auth_context
                )
                if leveling_input is None:
                    raise ScheduleEvaluationError("SCHEDULE_LEVELING_INPUT_REQUIRED")
                _validate_leveling_input_binding(snapshot, calculation_context, leveling_input)
            elif leveling_requested:
                raise ScheduleEvaluationError("SCHEDULE_LEVELING_INPUT_REQUIRED")
            elif placement_required:
                raise ScheduleEvaluationError("SCHEDULE_RESOURCE_INPUT_REQUIRED")
            cost_inputs = None
            if _snapshot_requests_cost_recalculation(snapshot):
                if self.cost_inputs_resolver is None:
                    raise ScheduleEvaluationError("SCHEDULE_COST_INPUTS_REQUIRED")
                if auth_context is None:
                    raise ScheduleEvaluationError(
                        "LEVELING_AUTHORIZATION_CONTEXT_REQUIRED"
                    )
                cost_inputs = self.cost_inputs_resolver(
                    snapshot, calculation_context, auth_context
                )
                if cost_inputs is None:
                    raise ScheduleEvaluationError("SCHEDULE_COST_INPUTS_REQUIRED")
                _validate_cost_inputs_binding(cost_inputs)
            result = evaluate_schedule_snapshot(
                snapshot,
                calculation_context,
                calendar_registry,
                leveling_input=leveling_input,
                cost_inputs=cost_inputs,
                float_execution=self.float_execution,
                leveling_recorder=(
                    None if auth_context is None
                    else self.bind_leveling_recorder(auth_context)
                ),
                schedule_check_thresholds=_schedule_check_thresholds(request),
                schedule_check_assignments=self.read_schedule_check_assignments(
                    snapshot, auth_context
                ),
                schedule_check_baseline=self.read_schedule_check_baseline(
                    snapshot, auth_context
                ),
            )
            # SCH-006 at the read boundary: a calculation that lost activities from
            # the snapshot it was handed is refused here, so no projection can serve
            # a shorter answer than its own input. The stored table is compared
            # outside this call — rows added after an immutable snapshot was captured
            # are a difference to report, not a defect to refuse a read over.
            if result.schedule_completeness is not None:
                require_explained(result.schedule_completeness)
        except ValueError as exc:
            # Keep fail-closed calculation behavior while translating a core
            # rejection into the stable Schedule Query validation contract.
            # In particular, missing immutable resource-leveling input must
            # not escape the authenticated HTTP boundary as an unhandled error.
            raise BackendApplicationError(
                ErrorCategory.VALIDATION,
                str(exc) or "SCHEDULE_EVALUATION_FAILED",
                "Schedule evaluation could not be completed from the immutable inputs.",
            ) from exc
        source = SourceReference(
            source_id=snapshot.snapshot_id,
            source_type="schedule-calculation",
            locator=f"/schedule/evaluations/{result.calculation_run_identity}",
            revision=request.scope.project_revision,
            content_hash=result.calculation_run_identity,
        )

        data = _project_result(
            request,
            result,
            source,
            stored=self.read_stored_population(scope),
        )
        # The projection is part of the population chain, so the numbers are checked
        # again after it ran: an answer that returned fewer activities than the core
        # produced must not be servable. The rows the answer actually carries are
        # re-measured here rather than trusted from the projection's own build, because
        # the truncation SCH-006 exists to prevent — a page size, a cap, a filter applied
        # on the way out — lands after the envelope was assembled. The stored dimension
        # is excluded on purpose: a table that grew after an immutable snapshot was
        # captured is a difference to publish with the answer, not a defect to refuse a
        # read over.
        served_document = data.get("schedule_completeness") if isinstance(data, Mapping) else None
        if isinstance(served_document, Mapping):
            served_ids = _served_activity_ids(data)
            check_document: Mapping[str, object] = served_document
            if served_ids is not None:
                check_document = attach_returned_facts(
                    served_document,
                    output_ids=result.evaluated_activity_ids,
                    facts_ids=served_ids,
                    selection=served_document.get("returned_facts_scope")
                    == "requested_selection",
                )
            try:
                require_explained(check_document, include_stored=False)
            except ScheduleCompletenessError as exc:
                raise BackendApplicationError(
                    ErrorCategory.VALIDATION,
                    str(exc),
                    "Schedule answer did not return the population its own calculation produced.",
                ) from exc
            if isinstance(data, dict) and served_ids is not None:
                # The served document is the measured one, so a client recomputing the
                # digest from the rows it received arrives at the same number.
                data = {**data, "schedule_completeness": check_document}
        return ScheduleQueryAnswer(
            query_id=request.query_id,
            scope=request.scope,
            answer_key="schedule.query.result",
            data=data,
            source_refs=(source,),
        )


def _date_activity_fact(value, floats) -> dict[str, object]:
    """Project one calculated activity into the read-only FACT contract.

    Scheduled dates remain the authoritative output used by the Gantt. Early
    and late dates, float and criticality come from the same Shared Core
    result; no caller derives them independently.
    """
    return {
        "start": value.start.isoformat(),
        "finish": value.finish.isoformat(),
        "duration": value.duration,
        "remaining_start": (
            None if value.remaining_start is None else value.remaining_start.isoformat()
        ),
        "remaining_finish": (
            None if value.remaining_finish is None else value.remaining_finish.isoformat()
        ),
        "critical": floats.critical,
        "early_start": floats.early_start.isoformat(),
        "early_finish": floats.early_finish.isoformat(),
        "late_start": floats.late_start.isoformat(),
        "late_finish": floats.late_finish.isoformat(),
        "total_float": floats.total_float,
        "free_float": floats.free_float,
        # Multiple Float Paths membership comes from the same shared CPM run;
        # clients never infer a path number from float values.
        "float_path": floats.float_path,
        "float_path_order": floats.float_path_order,
        # WBS Summary activities carry the aggregate of their descendants.
        # Task rows report None because their source Activity row already owns
        # the persisted progress facts.
        "percent_complete": value.percent_complete,
        "status": None if value.status is None else value.status.value,
    }


def _snapshot_requests_resource_leveling(snapshot: ScheduleInputSnapshot) -> bool:
    try:
        payload = json.loads(snapshot.canonical_payload)
        options = payload["schedule_options"]
        mode = payload["mode"]
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT") from exc
    if not isinstance(options, dict):
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT")
    if mode != "DATE_BASED":
        return False
    for name in (
        "level_all_resources",
        "level_within_float",
        "preserve_scheduled_early_and_late_dates",
        "recalculate_resource_costs",
    ):
        if name in options and not isinstance(options[name], bool):
            raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT")
    try:
        min_float = Decimal(str(options.get("min_float_to_preserve", "0")))
        over_allocation = Decimal(str(options.get("over_allocation_percentage", "0")))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT") from exc
    if not min_float.is_finite() or not over_allocation.is_finite():
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT")
    resource_list = options.get("resource_list")
    priority_list = options.get("priority_list")
    if resource_list is not None and not isinstance(resource_list, list):
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT")
    if priority_list is not None and not isinstance(priority_list, list):
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT")
    return (
        bool(options.get("level_all_resources", False))
        or bool(options.get("level_within_float", False))
        or min_float != Decimal("0")
        or over_allocation != Decimal("0")
        or bool(resource_list)
        or bool(priority_list)
        or bool(options.get("recalculate_resource_costs", False))
    )


def _snapshot_requests_cost_recalculation(snapshot: ScheduleInputSnapshot) -> bool:
    """Return the snapshot's post-leveling cost-recalculation option.

    The option is part of the immutable payload, so the provider can demand the
    exact application-bound cost inputs before evaluating instead of letting a
    missing input surface as a generic calculation failure.
    """
    try:
        payload = json.loads(snapshot.canonical_payload)
        options = payload["schedule_options"]
        mode = payload["mode"]
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT") from exc
    if not isinstance(options, dict):
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT")
    if mode != "DATE_BASED":
        return False
    value = options.get("recalculate_resource_costs", False)
    if not isinstance(value, bool):
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT")
    return value


def _validate_cost_inputs_binding(cost_inputs: object) -> None:
    if not isinstance(cost_inputs, LevelingCostInputs):
        raise ScheduleEvaluationError("INVALID_COST_INPUTS")
    if not cost_inputs.assignments or not cost_inputs.resources:
        raise ScheduleEvaluationError("SCHEDULE_COST_INPUTS_EMPTY")


def _snapshot_has_resource_dependent_facts(snapshot: ScheduleInputSnapshot) -> bool:
    """Detect immutable RD assignment facts that require placement output.

    Placement must run even when no resource-leveling option is enabled, so the    provider cannot use the leveling-options switch as its only resource seam.
    """
    try:
        payload = json.loads(snapshot.canonical_payload)
        mode = payload["mode"]
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ScheduleEvaluationError("INVALID_SCHEDULE_OPTIONS_SNAPSHOT") from exc
    if mode != "DATE_BASED":
        return False
    facts = payload.get("resource_dependent_assignment_facts", [])
    if not isinstance(facts, list):
        raise ScheduleEvaluationError("INVALID_RESOURCE_DEPENDENT_ASSIGNMENT_FACTS")
    return bool(facts)


def _snapshot_activity_ids(snapshot: ScheduleInputSnapshot) -> tuple[str, ...]:
    """The activity ids this immutable snapshot carries, for the Resource / Cost base to count over.

    The same ``activities`` list the materializer reads (schedule_snapshot_materializer.py:393-396),
    consulted here for its ids alone: no calculated value comes out of the snapshot payload, so two
    reads of one snapshot still agree on every date and float.
    """
    try:
        payload = json.loads(snapshot.canonical_payload)
        activities = payload["activities"]
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ScheduleEvaluationError("INVALID_SNAPSHOT_ACTIVITIES") from exc
    if not isinstance(activities, list):
        raise ScheduleEvaluationError("INVALID_SNAPSHOT_ACTIVITIES")
    return tuple(
        sorted(
            {
                str(item["id"])
                for item in activities
                if isinstance(item, dict) and item.get("id") is not None
            }
        )
    )


def _validate_leveling_input_binding(
    snapshot: ScheduleInputSnapshot,
    calculation_context: CalculationContext,
    leveling_input: SchedulerLevelingInput,
) -> None:
    if not isinstance(leveling_input, SchedulerLevelingInput):
        raise ScheduleEvaluationError("INVALID_SCHEDULE_LEVELING_INPUT")
    if not leveling_input.has_bound_provenance:
        raise ScheduleEvaluationError("LEVELING_INPUT_PROVENANCE_REQUIRED")
    if leveling_input.source_snapshot_id != snapshot.snapshot_id:
        raise ScheduleEvaluationError("LEVELING_INPUT_SNAPSHOT_ID_MISMATCH")
    if leveling_input.source_snapshot_hash != snapshot.snapshot_hash:
        raise ScheduleEvaluationError("LEVELING_INPUT_SNAPSHOT_HASH_MISMATCH")
    if leveling_input.source_calculation_identity != calculation_context.calculation_identity:
        raise ScheduleEvaluationError("LEVELING_INPUT_CALCULATION_IDENTITY_MISMATCH")


def _diagnostic_payload(
    result: ScheduleEvaluationResult,
    selected_ids: set[str] | None = None,
) -> list[dict[str, object]]:
    """Expose stable CPM diagnostics without resolving them into prose.

    A diagnostic without an activity (for example, a future schedule-wide
    check) always remains visible. Activity-scoped findings follow the selected
    activity set so a filter answer never reports another activity's warning.
    """
    return [
        item.to_payload()
        for item in result.diagnostics
        if item.activity_id is None
        or selected_ids is None
        or item.activity_id in selected_ids
    ]


def _schedule_check_thresholds(request: ScheduleQueryRequest) -> dict[str, object]:
    """The operator's Check Schedule Thresholds settings for this query, if any.

    They travel inside ``constraints`` because they are not a calculation input: Help's option
    changes which activities a check reports, never a date or a float (engineering-v26
    pages.txt:16284-16286, printed p. 36 of 61). An unreadable value is refused with a stable code
    before anything is calculated, so a client is never handed a report counted on defaults it did
    not ask for.
    """
    raw = request.constraints.get("schedule_check_thresholds")
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ValueError("SCHEDULE_CHECK_THRESHOLDS_MUST_BE_AN_OBJECT")
    try:
        return resolve_schedule_check_thresholds(
            {str(key): value for key, value in raw.items()}
        )
    except ValueError as exc:
        raise ValueError(f"SCHEDULE_CHECK_THRESHOLD_INVALID: {exc}") from exc


def _schedule_check_payload(
    result: ScheduleEvaluationResult,
    request: ScheduleQueryRequest,
) -> dict[str, object]:
    """Expose explicit schedule-quality checks for this exact calculation."""
    return build_schedule_check_payload(
        result.schedule_check_findings,
        scope={
            "tenant_id": request.scope.tenant_id,
            "project_id": request.scope.project_id,
            "project_revision": request.scope.project_revision,
        },
        snapshot_id=result.snapshot_id,
        snapshot_hash=result.snapshot_hash,
        calculation_run_identity=result.calculation_run_identity,
        population=result.schedule_check_population,
        not_run=result.schedule_check_analyses,
        rule_populations=result.schedule_check_rule_bases,
        rule_indices=result.schedule_check_rule_indices,
        thresholds=result.schedule_check_thresholds,
    )


def _completeness_block(
    result: ScheduleEvaluationResult,
    request: ScheduleQueryRequest,
    *,
    selected_ids: set[str] | None = None,
    stored: tuple[int | None, str] | None = None,
    facts_ids: Iterable[str] | None = None,
) -> dict[str, object]:
    """Serve SCH-006's population comparison beside the count it counted.

    The full projections answer for every calculated activity, so their completeness
    document is the one the evaluator built at the boundary that owns both sides. A
    FILTER answer deliberately names fewer activities: that is a narrower question,
    not a lost activity, so it is reported as a selection over the evaluator's own
    output and carries the ids the request named that the calculation does not have.

    ``stored`` is the persisted population as read outside the calculation. It is
    folded into the served document, not into the enforced one: a snapshot is
    immutable and the Activity Master is not, so a table that grew after the snapshot
    was captured is a difference to show, not a reason to refuse an answer. What the
    calculation itself lost is still refused, at the read boundary.

    ``facts_ids`` is the population this projection actually returns. An envelope that
    carries no per-activity map (EXPLANATION) passes nothing and its returned-facts
    number stays the calculation's own; a FACT passes the ids it built, so that number
    becomes a measurement of the served answer, and a FILTER marks its subset as
    measured against a selection rather than as a loss.
    """
    document = result.schedule_completeness
    if document is None:
        return {}
    if selected_ids is None:
        served = dict(document)
        if facts_ids is not None:
            served = attach_returned_facts(
                served,
                output_ids=result.evaluated_activity_ids,
                facts_ids=facts_ids,
            )
        if stored is not None:
            served = attach_stored_count(
                served, stored_count=stored[0], stored_count_source=stored[1]
            )
        return served
    calculated = result.evaluated_activity_ids
    projection = build_completeness_document(
        snapshot_ids=calculated,
        output_ids=calculated,
        requested_ids=tuple(sorted(selected_ids & set(calculated))),
        identity=dict(document.get("identity") or {}),
    )
    projection["requested_not_calculated"] = sorted(
        str(item) for item in selected_ids if str(item) not in set(calculated)
    )
    if facts_ids is not None:
        # A FILTER names fewer activities because the request asked it to. The returned
        # side is still measured — that is the number §5 asks for — but a deliberate
        # subset is recorded as a selection, never folded into the loss stages.
        projection = attach_returned_facts(
            projection,
            output_ids=calculated,
            facts_ids=facts_ids,
            selection=True,
        )
    if stored is not None:
        projection["stored_population"] = {
            "count": stored[0],
            "source": stored[1],
            "snapshot": len(calculated),
        }
    return projection


def _project_result(
    request: ScheduleQueryRequest,
    result: ScheduleEvaluationResult | None,
    source: SourceReference,
    *,
    stored: tuple[int | None, str] | None = None,
) -> Mapping[str, object]:
    if request.kind is ScheduleQueryKind.SCENARIO:
        return _project_scenario_proposal(request, source)
    if result is None:
        raise ValueError("SCHEDULE_EVALUATION_RESULT_REQUIRED")
    if result.date_result is not None:
        activities = result.date_result.activities
        placement = (
            None
            if result.resource_dependent_placement is None
            else result.resource_dependent_placement.to_payload()
        )
        if request.kind is ScheduleQueryKind.FACT:
            # Built before the envelope so SCH-006 can measure the population this
            # answer actually returns, instead of restating what the calculation held.
            projected = {
                key: _date_activity_fact(value, result.date_result.floats[key])
                for key, value in sorted(activities.items())
            }
            data: dict[str, object] = {
                "calculation_run_identity": result.calculation_run_identity,
                "project_finish": result.project_finish.isoformat(),
                "activity_count": len(activities),
                "schedule_completeness": _completeness_block(
                    result, request, stored=stored, facts_ids=tuple(projected)
                ),
                "activities": projected,
                "diagnostics": _diagnostic_payload(result),
                "schedule_check": _schedule_check_payload(result, request),
            }
            if placement is not None:
                data["resource_dependent_placement"] = placement
            return data

        if request.kind is ScheduleQueryKind.FILTER:
            requested_ids = request.constraints.get("activity_ids")
            if requested_ids is None:
                selected_ids = set(activities)
            elif isinstance(requested_ids, (list, tuple, set, frozenset)):
                selected_ids = {str(item) for item in requested_ids}
            else:
                raise ValueError("INVALID_SCHEDULE_QUERY_FILTER")
            selected = {
                key: _date_activity_fact(value, result.date_result.floats[key])
                for key, value in sorted(activities.items())
                if key in selected_ids
            }
            filtered: dict[str, object] = {
                "calculation_run_identity": result.calculation_run_identity,
                "activities": selected,
                "count": len(selected),
                "schedule_completeness": _completeness_block(
                    result,
                    request,
                    selected_ids=selected_ids,
                    stored=stored,
                    facts_ids=tuple(selected),
                ),
                "diagnostics": _diagnostic_payload(result, selected_ids),
            }
            if placement is not None:
                filtered["resource_dependent_placement"] = placement
            return filtered

        if request.kind is ScheduleQueryKind.EXPLANATION:
            explanation: dict[str, object] = {
                "calculation_run_identity": result.calculation_run_identity,
                "project_finish": result.project_finish.isoformat(),
                "activity_count": len(activities),
                "schedule_completeness": _completeness_block(result, request, stored=stored),
                "explanation_key": "schedule.query.explanation.calculated_from_snapshot",
                "diagnostics": _diagnostic_payload(result),
                "schedule_check": _schedule_check_payload(result, request),
            }
            if placement is not None:
                explanation["resource_dependent_placement"] = placement
            return explanation

    if result.time_activities is not None:
        if request.kind is ScheduleQueryKind.FACT:
            projected_time = {
                key: {
                    "start": value.start.isoformat(),
                    "finish": value.finish.isoformat(),
                }
                for key, value in sorted(result.time_activities.items())
            }
            return {
                "calculation_run_identity": result.calculation_run_identity,
                "activity_count": len(result.time_activities),
                "schedule_completeness": _completeness_block(
                    result, request, stored=stored, facts_ids=tuple(projected_time)
                ),
                "project_finish": result.project_finish.isoformat(),
                "activities": projected_time,
                "schedule_check": _schedule_check_payload(result, request),
            }

        if request.kind is ScheduleQueryKind.EXPLANATION:
            return {
                "calculation_run_identity": result.calculation_run_identity,
                "project_finish": result.project_finish.isoformat(),
                "activity_count": len(result.time_activities),
                "schedule_completeness": _completeness_block(result, request, stored=stored),
                "schedule_check": _schedule_check_payload(result, request),
                "explanation_key": "schedule.query.explanation.calculated_from_snapshot",
            }

    raise ValueError("UNSUPPORTED_SCHEDULE_QUERY_PROJECTION")


def _served_activity_ids(data: Mapping[str, object]) -> tuple[str, ...] | None:
    """The activity ids an answer will actually carry to the client, or ``None``.

    Every row-carrying projection keys its map by activity id, so the map is the
    population the client can count. Envelopes that carry no map (EXPLANATION,
    SCENARIO) report ``None`` and are checked against the calculation's own numbers
    instead of against a row count that never existed.
    """
    rows = data.get("activities")
    if isinstance(rows, Mapping):
        return tuple(str(key) for key in rows)
    return None


def _resolve_snapshot_id(
    request: ScheduleQueryRequest,
    calculation_context: CalculationContext | None,
) -> str:
    # Persisted-context replay is keyed only by the request's authoritative
    # snapshot_id. Client-supplied CalculationContext metadata must never
    # select a persisted snapshot implicitly.
    del calculation_context
    requested = request.constraints.get("snapshot_id")
    if not isinstance(requested, str) or not requested.strip():
        raise ValueError("SCHEDULE_INPUT_SNAPSHOT_ID_REQUIRED")
    return requested


def _validate_snapshot_context(
    snapshot: ScheduleInputSnapshot,
    calculation_context: CalculationContext,
) -> None:
    if calculation_context.input_snapshot_id != snapshot.snapshot_id:
        raise ValueError("INPUT_SNAPSHOT_ID_MISMATCH")
    if calculation_context.project_id != snapshot.scope.project_id:
        raise ValueError("PROJECT_ID_MISMATCH")
    if calculation_context.project_version != snapshot.scope.project_revision:
        raise ValueError("PROJECT_REVISION_MISMATCH")
    if calculation_context.tenant_id is not None and calculation_context.tenant_id != snapshot.scope.tenant_id:
        raise ValueError("TENANT_ID_MISMATCH")
    if calculation_context.calculation_identity != snapshot.calculation_identity:
        raise ValueError("CALCULATION_IDENTITY_MISMATCH")


def _project_scenario_proposal(request: ScheduleQueryRequest, source: SourceReference) -> Mapping[str, object]:
    raw_changes = request.constraints.get("changes")
    if not isinstance(raw_changes, (list, tuple)) or not raw_changes:
        raise ValueError("SCENARIO_CHANGES_REQUIRED")
    changes: list[ScenarioChange] = []
    for raw in raw_changes:
        if not isinstance(raw, Mapping):
            raise ValueError("INVALID_SCENARIO_CHANGE")
        try:
            change = ScenarioChange(
                change_id=str(raw["change_id"]),
                domain=ControlDomain(str(raw["domain"])),
                entity_type=str(raw["entity_type"]),
                entity_id=str(raw["entity_id"]),
                operation=str(raw["operation"]),
                proposed_value=dict(raw.get("proposed_value", {})),
                source_refs=(source,),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("INVALID_SCENARIO_CHANGE") from exc
        changes.append(change)
    return {
        "scenario_id": request.query_id,
        "purpose_key": request.query_text,
        "authoritative_mutation_allowed": False,
        "proposed_changes": [
            {"change_id": c.change_id, "domain": c.domain.value, "entity_type": c.entity_type,
             "entity_id": c.entity_id, "operation": c.operation, "proposed_value": dict(c.proposed_value)}
            for c in changes
        ],
        "source_ids": [source.source_id],
        "status": "proposal_only",
    }


@dataclass(frozen=True)
class AuthoritativeScheduleQueryApplicationService:
    provider: AuthoritativeScheduleQueryProvider
    authorization_policy: AuthorizationPolicy

    def execute(
        self,
        request: ScheduleQueryRequest,
        *,
        auth_context: AuthorizationContext,
        calculation_context: CalculationContext | None = None,
    ) -> ScheduleQueryAnswer:
        return ScheduleQueryApplicationService(
            _ContextBoundProvider(self.provider, calculation_context),
            self.authorization_policy,
        ).execute(request, auth_context=auth_context)


@dataclass(frozen=True)
class _ContextBoundProvider:
    provider: AuthoritativeScheduleQueryProvider
    calculation_context: CalculationContext | None

    def execute(
        self,
        request: ScheduleQueryRequest,
        *,
        auth_context: AuthorizationContext,
    ) -> ScheduleQueryAnswer:
        return self.provider.execute(
            request,
            calculation_context=self.calculation_context,
            auth_context=auth_context,
        )
