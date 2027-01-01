from datetime import date, datetime, timezone
from decimal import Decimal
import sqlite3
from unittest.mock import patch

from construction_pm.application.authorization import AuthorizationContext, Permission, RoleBasedAuthorizationPolicy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryApplicationService,
    AuthoritativeScheduleQueryProvider,
    _snapshot_requests_resource_leveling,
)
from construction_pm.control_intelligence.contracts import ControlScope
from construction_pm.control_intelligence.query import ScheduleQueryRequest
from construction_pm.schedule_calculation_context_repository import SQLiteCalculationContextRepository, build_persisted_context
from construction_pm.schedule_input_snapshot_repository import SQLiteScheduleInputSnapshotRepository, build_snapshot
from construction_pm.scheduling.activity import Activity, ActivityStatus, ActivityType
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleInput, AuthoritativeScheduleMode
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.calendar_context import CalendarReference, CalendarResolverRegistry
from construction_pm.scheduling.constraints import ActivityConstraint, ConstraintType
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.relationships import Relationship, RelationshipType
from construction_pm.scheduling.resource_dependent import (
    ResourceDependentDemandPeriod,
    ResourceDependentDriverFact,
)
from construction_pm.scheduling.resource_leveling import (
    BackwardLevelingActivity,
    LevelingActivity,
    ResourceCapacity,
    ResourceDemand,
    ResourceLevelingOptions,
)
from construction_pm.scheduling.schedule_options import ScheduleOptions

#: "the caller said nothing about coverage" versus "the baseline holds no rows", for ``_baseline_facts``.
_UNSET = object()


def test_query_executes_real_snapshot_evaluation():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-I",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(Activity("A", 2),),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00", input_snapshot_id="S-I", tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))

    registry = CalendarResolverRegistry(day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())})
    resolver_calls = []
    provider = AuthoritativeScheduleQueryProvider(
        repo, lambda: registry,
        leveling_input_resolver=lambda *_: resolver_calls.append("unexpected"),
    )
    service = AuthoritativeScheduleQueryApplicationService(
        provider,
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest("Q-I", ControlScope("T-1", "P-1", 9), "user-1", "show schedule", constraints={"snapshot_id": "S-I"})
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))

    answer = service.execute(request, auth_context=auth, calculation_context=context)
    assert answer.data["activity_count"] == 1
    assert answer.data["project_finish"] == "2026-09-22"
    assert isinstance(answer.data["activities"]["A"]["critical"], bool)
    assert resolver_calls == []
    assert answer.source_refs[0].source_id == "S-I"


def test_query_requires_authorized_resource_input_for_resource_dependent_facts():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    fact = ResourceDependentDriverFact(
        assignment_id="AS-RD",
        activity_id="RD-1",
        resource_id="R-1",
        calendar_id="RC-1",
        calendar_version="v1",
        unit_of_measure="labor-unit",
        planned_units=Decimal("8"),
        is_driving=True,
        units_per_time=Decimal("4"),
        units_per_time_period="day",
        hours_per_units_time_period=Decimal("8"),
        demand_periods=(
            ResourceDependentDemandPeriod(date(2026, 9, 21), Decimal("4")),
        ),
    )
    source = AuthoritativeScheduleInput(
        snapshot_id="S-RD-ONLY",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(
            Activity(
                "RD-1",
                2,
                activity_type=ActivityType.RESOURCE_DEPENDENT,
                resource_dependent_input_hash="a" * 64,
            ),
        ),
        relationships=(),
        activity_calendar_assignments=(),
        resource_dependent_assignment_facts=(fact,),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00", input_snapshot_id="S-RD-ONLY", tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())})
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-RD-ONLY", ControlScope("T-1", "P-1", 9), "user-1", "show schedule",
        constraints={"snapshot_id": "S-RD-ONLY"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))

    try:
        service.execute(request, auth_context=auth, calculation_context=context)
    except Exception as exc:
        assert getattr(exc, "code", None) == "SCHEDULE_RESOURCE_INPUT_REQUIRED"
    else:
        raise AssertionError(
            "provider evaluated resource-dependent facts without authorized resource input"
        )


def test_query_runs_leveling_only_with_snapshot_bound_resource_inputs():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    start = date(2026, 9, 21)
    end = date(2026, 9, 22)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-LEVEL", tenant_id="T-1", project_id="P-1", project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED, project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2),), relationships=(), activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(level_all_resources=True), project_start=start,
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00", input_snapshot_id="S-LEVEL", tenant_id="T-1",
    )
    snapshot = build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc))
    repo.save(snapshot)
    registry = CalendarResolverRegistry(day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())})
    demand = ResourceDemand("R-1", start, Decimal("4"), "A")
    leveling = SchedulerLevelingInput(
        forward_activities=(LevelingActivity("A", start, end, 0, (demand,)),),
        backward_activities=(BackwardLevelingActivity("A", start, end, start, end, (demand,)),),
        capacities=(ResourceCapacity("R-1", start, Decimal("8"), "RC-1", "v1", "a" * 64),),
        options=ResourceLevelingOptions(level_all_resources=True),
        source_snapshot_id=snapshot.snapshot_id, source_snapshot_hash=snapshot.snapshot_hash,
        source_calculation_identity=context.calculation_identity,
        resource_facts_hash="b" * 64, calendar_manifest_hash="c" * 64,
    )
    calls = []
    def resolve_leveling_input(loaded_snapshot, loaded_context, loaded_registry, loaded_auth_context):
        calls.append((loaded_snapshot.snapshot_hash, loaded_context.calculation_identity, loaded_registry, loaded_auth_context))
        return leveling

    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(
            repo, lambda: registry, leveling_input_resolver=resolve_leveling_input
        ),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-LEVEL", ControlScope("T-1", "P-1", 9), "user-1", "show schedule",
        constraints={"snapshot_id": "S-LEVEL"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))

    answer = service.execute(request, auth_context=auth, calculation_context=context)
    assert calls and calls[0][0] == snapshot.snapshot_hash
    assert calls[0][3] == auth
    assert answer.data["activity_count"] == 1
    assert answer.data["project_finish"] == "2026-09-22"
    assert answer.data["calculation_run_identity"]


def test_query_rejects_leveling_input_from_a_different_snapshot():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-BIND", tenant_id="T-1", project_id="P-1", project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED, project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 1),), relationships=(), activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(level_all_resources=True),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00", input_snapshot_id="S-BIND", tenant_id="T-1",
    )
    snapshot = build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc))
    repo.save(snapshot)
    stale = SchedulerLevelingInput(
        forward_activities=(LevelingActivity("A", date(2026, 9, 21), date(2026, 9, 21), 0),),
        backward_activities=(BackwardLevelingActivity(
            "A", date(2026, 9, 21), date(2026, 9, 21), date(2026, 9, 21), date(2026, 9, 21)
        ),),
        capacities=(ResourceCapacity("R-1", date(2026, 9, 21), Decimal("8"), "RC-1", "v1", "a" * 64),),
        options=ResourceLevelingOptions(level_all_resources=True),
        source_snapshot_id="STALE", source_snapshot_hash="d" * 64,
        source_calculation_identity=context.calculation_identity,
        resource_facts_hash="b" * 64, calendar_manifest_hash="c" * 64,
    )
    registry = CalendarResolverRegistry(day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())})
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(
            repo, lambda: registry, leveling_input_resolver=lambda *_: stale
        ),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-BIND", ControlScope("T-1", "P-1", 9), "user-1", "show schedule",
        constraints={"snapshot_id": "S-BIND"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    try:
        service.execute(request, auth_context=auth, calculation_context=context)
    except Exception as exc:
        assert getattr(exc, "code", None) == "LEVELING_INPUT_SNAPSHOT_ID_MISMATCH"
    else:
        raise AssertionError("provider accepted resource inputs bound to a different snapshot")


def test_filter_projection_selects_explicit_activity_ids():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-F",
        tenant_id="T-1", project_id="P-1", project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 1), Activity("B", 1)),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00", input_snapshot_id="S-F", tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())})
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-F", ControlScope("T-1", "P-1", 9), "user-1", "filter",
        kind=__import__("construction_pm.control_intelligence.query", fromlist=["ScheduleQueryKind"]).ScheduleQueryKind.FILTER,
        constraints={"activity_ids": ["B"], "snapshot_id": "S-F"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    answer = service.execute(request, auth_context=auth, calculation_context=context)
    assert list(answer.data["activities"]) == ["B"]
    assert isinstance(answer.data["activities"]["B"]["critical"], bool)


def test_scenario_projection_does_not_invoke_scheduler():
    from construction_pm.backend_p0 import authoritative_schedule_query
    from construction_pm.control_intelligence.query import ScheduleQueryKind

    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-SKIP",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 1),),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-SKIP",
        tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-SKIP",
        ControlScope("T-1", "P-1", 9),
        "user-1",
        "scenario purpose",
        kind=ScheduleQueryKind.SCENARIO,
        constraints={
            "snapshot_id": "S-SKIP",
            "changes": [
                {
                    "change_id": "C-1",
                    "domain": "schedule",
                    "entity_type": "activity",
                    "entity_id": "A",
                    "operation": "set_duration",
                    "proposed_value": {"duration": 3},
                }
            ]
        },
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))

    with patch.object(
        authoritative_schedule_query,
        "evaluate_schedule_snapshot",
        side_effect=AssertionError("scenario proposals must not invoke CPM evaluation"),
    ):
        answer = service.execute(
            request,
            auth_context=auth,
            calculation_context=context,
        )

    assert answer.data["status"] == "proposal_only"
    assert answer.data["authoritative_mutation_allowed"] is False
    assert answer.source_refs[0].source_id == "S-SKIP"
    assert answer.source_refs[0].source_type == "schedule-input-snapshot"
    assert answer.source_refs[0].content_hash is not None


def test_scenario_projection_is_proposal_only_and_traceable():
    from construction_pm.control_intelligence.query import ScheduleQueryKind

    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-S", tenant_id="T-1", project_id="P-1", project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 1),),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00", input_snapshot_id="S-S", tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())})
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-S", ControlScope("T-1", "P-1", 9), "user-1", "scenario purpose",
        kind=ScheduleQueryKind.SCENARIO,
        constraints={"snapshot_id": "S-S", "changes": [{"change_id": "C-1", "domain": "schedule", "entity_type": "activity",
                                  "entity_id": "A", "operation": "set_duration", "proposed_value": {"duration": 3}}]},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    answer = service.execute(request, auth_context=auth, calculation_context=context)
    assert answer.data["status"] == "proposal_only"
    assert answer.data["authoritative_mutation_allowed"] is False
    assert answer.data["proposed_changes"][0]["entity_id"] == "A"
    assert answer.source_refs[0].source_id == "S-S"


def test_query_resolves_authoritative_context_from_persisted_state():
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-PERSISTED",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(Activity("A", 2),),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    persisted_context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-PERSISTED",
        tenant_id="T-1",
        actor_id="authoritative-actor",
    )
    snapshot = build_snapshot(
        source,
        persisted_context,
        datetime(2026, 9, 30, tzinfo=timezone.utc),
    )
    snapshot_repo.save(snapshot)
    context_repo.save(build_persisted_context(
        BackendScope("T-1", "P-1", 9),
        persisted_context,
    ))

    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    provider = AuthoritativeScheduleQueryProvider(
        snapshot_repo,
        lambda: registry,
        calculation_context_repository=context_repo,
    )
    service = AuthoritativeScheduleQueryApplicationService(
        provider,
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-PERSISTED",
        ControlScope("T-1", "P-1", 9),
        "user-1",
        "show schedule",
        constraints={"snapshot_id": "S-PERSISTED"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))

    answer = service.execute(
        request,
        auth_context=auth,
        calculation_context=None,
    )
    assert answer.data["calculation_run_identity"]
    assert answer.data["project_finish"] == "2026-09-22"


def test_persisted_replay_requires_request_snapshot_id_only():
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-CONTEXT-ONLY",
        tenant_id="T-1",
    )
    provider = AuthoritativeScheduleQueryProvider(
        snapshot_repo,
        lambda: CalendarResolverRegistry(),
        calculation_context_repository=context_repo,
    )
    service = AuthoritativeScheduleQueryApplicationService(
        provider,
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))

    for constraints in (
        {"input_snapshot_id": "S-CONTEXT-ONLY"},
        {"snapshot_id": "   "},
        {},
    ):
        request = ScheduleQueryRequest(
            "Q-REQUIRE-SNAPSHOT-ID",
            ControlScope("T-1", "P-1", 9),
            "user-1",
            "show schedule",
            constraints=constraints,
        )
        try:
            service.execute(
                request,
                auth_context=auth,
                calculation_context=context,
            )
        except ValueError as exc:
            assert str(exc) == "SCHEDULE_INPUT_SNAPSHOT_ID_REQUIRED"
        else:
            raise AssertionError("persisted replay accepted a non-authoritative lookup identifier")


def test_query_ignores_client_calculation_metadata_when_persisted_context_exists():
    conn = sqlite3.connect(":memory:")
    snapshot_repo = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-TRUST",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(Activity("A", 2),),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    authoritative = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-TRUST",
        tenant_id="T-1",
        actor_id="authoritative-actor",
    )
    snapshot_repo.save(
        build_snapshot(
            source,
            authoritative,
            datetime(2026, 9, 30, tzinfo=timezone.utc),
        )
    )
    context_repo.save(build_persisted_context(
        BackendScope("T-1", "P-1", 9),
        authoritative,
    ))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    provider = AuthoritativeScheduleQueryProvider(
        snapshot_repo,
        lambda: registry,
        calculation_context_repository=context_repo,
    )
    service = AuthoritativeScheduleQueryApplicationService(
        provider,
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-TRUST",
        ControlScope("T-1", "P-1", 9),
        "user-1",
        "show schedule",
        constraints={"snapshot_id": "S-TRUST"},
    )
    spoofed = CalculationContext(
        **{
            **authoritative.to_dict(),
            "calendar_id": "CLIENT-SPOOFED",
            "rules_version": "client-spoofed-rules",
            "engine_version": "client-spoofed-engine",
        }
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    answer = service.execute(
        request,
        auth_context=auth,
        calculation_context=spoofed,
    )
    assert answer.data["project_finish"] == "2026-09-22"



def test_preserve_scheduled_dates_option_does_not_enable_resource_leveling_by_itself():
    from types import SimpleNamespace
    import json

    snapshot = SimpleNamespace(
        canonical_payload=json.dumps({
            "mode": "DATE_BASED",
            "schedule_options": {
                "level_all_resources": False,
                "level_within_float": False,
                "preserve_scheduled_early_and_late_dates": True,
                "min_float_to_preserve": 0,
                "over_allocation_percentage": 0,
                "resource_list": None,
                "priority_list": None,
            },
        })
    )

    assert _snapshot_requests_resource_leveling(snapshot) is False


def test_resource_leveling_activation_options_still_request_leveling():
    from types import SimpleNamespace
    import json

    snapshot = SimpleNamespace(
        canonical_payload=json.dumps({
            "mode": "DATE_BASED",
            "schedule_options": {
                "level_all_resources": True,
                "preserve_scheduled_early_and_late_dates": False,
            },
        })
    )

    assert _snapshot_requests_resource_leveling(snapshot) is True


def _negative_float_query_service(
    snapshot_id: str = "S-NF", *, activities=None, schedule_options=None, **provider_kwargs
):
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id=snapshot_id,
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=tuple(activities) if activities is not None else (Activity("A", 5), Activity("B", 1)),
        relationships=(),
        activity_calendar_assignments=(),
        schedule_options=schedule_options or ScheduleOptions(),
        project_start=date(2026, 9, 21),
        project_finish=date(2026, 9, 23),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id=snapshot_id,
        tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry, **provider_kwargs),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    return service, context


def test_query_exposes_negative_float_diagnostic_in_fact_and_explanation():
    from construction_pm.control_intelligence.query import ScheduleQueryKind

    service, context = _negative_float_query_service("S-NF-FACT")
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    scope = ControlScope("T-1", "P-1", 9)

    fact = service.execute(
        ScheduleQueryRequest(
            "Q-NF-F",
            scope,
            "user-1",
            "show negative float",
            constraints={"snapshot_id": "S-NF-FACT"},
        ),
        auth_context=auth,
        calculation_context=context,
    )
    findings = fact.data["diagnostics"]
    assert [item["code"] for item in findings] == ["NEGATIVE_FLOAT"]
    assert findings[0]["activity_id"] == "A"
    assert findings[0]["severity"] == "WARNING"

    check = fact.data["schedule_check"]
    assert check["contract_version"] == "p6-schedule-check.v1"
    assert check["snapshot_id"] == "S-NF-FACT"
    # The denominators the Check Schedule report divides by (Help p.34).
    assert check["population"] == {"activities": 2, "relationships": 0}
    assert check["counts"] == {
        "total": 5,
        "ERROR": 0,
        "WARNING": 5,
        "INFO": 0,
    }
    rule_counts = {rule["rule_id"]: rule["count"] for rule in check["rules"]}
    assert rule_counts == {
        "NEGATIVE_FLOAT": 1,
        "OPEN_START": 2,
        "OPEN_FINISH": 2,
        "ACTIVITY_CONSTRAINT": 0,
        "MANDATORY_CONSTRAINT": 0,
        "NEGATIVE_LAG": 0,
        "POSITIVE_LAG": 0,
        "LONG_LAG": 0,
        "NON_FINISH_TO_START": 0,
        "OUT_OF_SEQUENCE": 0,
        "DANGLING_START": 0,
        "DANGLING_FINISH": 0,
    }
    # The analysis with no data date to divide by is named, not counted as clean. So are the two
    # analyses whose number the operator owns: Help prints a default for Long Lags only, and a zero
    # count for an unset Large Float would read as "checked and clean". Resource / Cost joins them
    # because this provider was built with no assignment read at all, and Late Activities because it
    # was built with no baseline read - the honest answers for a composition that cannot see those
    # tables, tested below with each one wired.
    assert [entry["rule_id"] for entry in check["not_run"]] == [
        "BASELINE_EXECUTION_INDEX",
        "INVALID_PROGRESS_DATE",
        "LARGE_DURATION",
        "LARGE_FLOAT",
        "LATE_ACTIVITIES",
        "MISSING_BASELINE",
        "RESOURCE_COST",
    ]
    assert check["thresholds"] == {"LONG_LAG_WORKING_DAYS": "44"}
    assert [item["rule_id"] for item in check["findings"] if item["activity_id"] == "A"] == [
        "NEGATIVE_FLOAT",
        "OPEN_START",
        "OPEN_FINISH",
    ]

    # The operator's values travel on the query itself. Help puts all three numbers under one
    # option (engineering-v26 pages.txt:16284-16286), so a run that is given them stops reporting
    # those analyses as unread and the payload says which set it counted with.
    from construction_pm.backend_p0.errors import BackendApplicationError

    with_values = service.execute(
        ScheduleQueryRequest(
            "Q-NF-THRESHOLDS",
            scope,
            "user-1",
            "check schedule with thresholds",
            constraints={
                "snapshot_id": "S-NF-FACT",
                "schedule_check_thresholds": {
                    "LARGE_FLOAT_WORKING_DAYS": 1000,
                    "LARGE_DURATION_WORKING_DAYS": 2,
                },
            },
        ),
        auth_context=auth,
        calculation_context=context,
    ).data["schedule_check"]
    assert with_values["thresholds"] == {
        "LONG_LAG_WORKING_DAYS": "44",
        "LARGE_FLOAT_WORKING_DAYS": "1000",
        "LARGE_DURATION_WORKING_DAYS": "2",
    }
    assert [entry["rule_id"] for entry in with_values["not_run"]] == [
        "BASELINE_EXECUTION_INDEX",
        "INVALID_PROGRESS_DATE",
        "LATE_ACTIVITIES",
        "MISSING_BASELINE",
        "RESOURCE_COST",
    ]
    rows = {rule["rule_id"]: rule for rule in with_values["rules"]}
    # Activity A is 5 working days and B is 1, so only A clears a value of 2. No activity holds a
    # thousand days of float, so Large Float reports a measured zero over a base of both activities -
    # a different claim from the unanalyzed row the same query produced without a value.
    assert rows["LARGE_DURATION"] == {
        "rule_id": "LARGE_DURATION",
        "severity": "WARNING",
        "count": 1,
        "analysed": 2,
    }
    assert rows["LARGE_FLOAT"]["count"] == 0
    assert rows["LARGE_FLOAT"]["analysed"] == 2
    assert [
        item["details"]["remaining_duration"]
        for item in with_values["findings"]
        if item["rule_id"] == "LARGE_DURATION"
    ] == ["5"]

    # A value the engine cannot read refuses the query instead of quietly keeping the default, so a
    # report can never claim a percentage the server did not apply.
    try:
        service.execute(
            ScheduleQueryRequest(
                "Q-NF-BADTH",
                scope,
                "user-1",
                "check schedule with a bad threshold",
                constraints={
                    "snapshot_id": "S-NF-FACT",
                    "schedule_check_thresholds": {"LARGE_FLOAT_WORKING_DAYS": "twelve"},
                },
            ),
            auth_context=auth,
            calculation_context=context,
        )
    except BackendApplicationError as exc:
        assert exc.code.startswith("SCHEDULE_CHECK_THRESHOLD_INVALID")
    else:
        raise AssertionError("an unreadable threshold was accepted")

    explanation = service.execute(
        ScheduleQueryRequest(
            "Q-NF-E",
            scope,
            "user-1",
            "explain negative float",
            kind=ScheduleQueryKind.EXPLANATION,
            constraints={"snapshot_id": "S-NF-FACT"},
        ),
        auth_context=auth,
        calculation_context=context,
    )
    assert [item["code"] for item in explanation.data["diagnostics"]] == [
        "NEGATIVE_FLOAT"
    ]


def _assignment_facts(**counts_by_activity):
    """A seam that answers Help p. 124's question the way the assignment tables would.

    Each activity is given the three counts the resource, role and expense reads add up to; an
    activity left out of the call is one the tables name nothing about.
    """

    def resolver(scope, auth_context):
        return {
            activity_id: {
                "resource_count": value[0],
                "role_count": value[1],
                "expense_count": value[2],
            }
            for activity_id, value in counts_by_activity.items()
        }

    return resolver


def _baseline_facts(baseline_id="BL-1", assigned=True, covered=_UNSET, **finishes_by_activity):
    """A seam that answers Help p. 52's questions the way the two baseline stores would.

    ``finishes_by_activity`` maps an activity to the ISO planned finish its baseline row carries; an
    activity left out is one the captured baseline never covered, which is the case Help wrote the
    second clause of the pass rule for. ``assigned=False`` states the other answer: this project has no
    project baseline at all. ``covered`` is the list of ids the baseline holds rows for, which the real
    read always states; it defaults to the activities with windows, and passing ``None`` reproduces a
    caller that reads dates only - the state in which the two baseline analyses report themselves unrun.
    """

    def resolver(scope, auth_context):
        facts = {
            "assigned": assigned,
            "baseline_id": baseline_id if assigned else None,
            "finishes": dict(finishes_by_activity),
        }
        if covered is not None:
            facts["covered"] = sorted(finishes_by_activity) if covered is _UNSET else list(covered)
        return facts

    return resolver


def test_resource_cost_analysis_waits_for_an_assignment_read():
    """A composition that cannot see the assignment tables reports the analysis, never a zero."""
    service, context = _negative_float_query_service("S-NF-NOASSIGN")
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    scope = ControlScope("T-1", "P-1", 9)

    check = service.execute(
        ScheduleQueryRequest(
            "Q-ASSIGN-OFF", scope, "user-1", "check schedule", constraints={"snapshot_id": "S-NF-NOASSIGN"}
        ),
        auth_context=auth,
        calculation_context=context,
    ).data["schedule_check"]

    assert [entry["rule_id"] for entry in check["not_run"] if entry["rule_id"] == "RESOURCE_COST"] == [
        "RESOURCE_COST"
    ]
    assert "no resource, role, or expense assignment facts" in " ".join(
        entry["reason"] for entry in check["not_run"]
    )
    # An unrun analysis is absent from ``rules``: a row counting zero of these two activities would
    # tell the reader every activity is assigned, which is the opposite of what was measured.
    assert "RESOURCE_COST" not in {rule["rule_id"] for rule in check["rules"]}


def test_assignment_read_answers_the_resource_cost_row_without_touching_the_calculation():
    """The injected facts change one report row and nothing the scheduler computed."""
    plain, plain_context = _negative_float_query_service("S-NF-ASSIGN")
    wired, wired_context = _negative_float_query_service(
        "S-NF-ASSIGN", assignment_facts_resolver=_assignment_facts(A=(1, 0, 0))
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    scope = ControlScope("T-1", "P-1", 9)

    def run(service, query_id):
        return service.execute(
            ScheduleQueryRequest(
                query_id, scope, "user-1", "check schedule", constraints={"snapshot_id": "S-NF-ASSIGN"}
            ),
            auth_context=auth,
            calculation_context=plain_context if service is plain else wired_context,
        ).data

    answered = run(wired, "Q-ASSIGN-ON")
    check = answered["schedule_check"]
    rows = {rule["rule_id"]: rule for rule in check["rules"]}
    # A carries a resource, so it passes. B is named by no assignment row, and the snapshot's own
    # activity list turns that silence into an explicit zero rather than an unknown.
    assert rows["RESOURCE_COST"] == {
        "rule_id": "RESOURCE_COST",
        "severity": "WARNING",
        "count": 1,
        "analysed": 2,
    }
    finding = [item for item in check["findings"] if item["rule_id"] == "RESOURCE_COST"]
    assert [item["activity_id"] for item in finding] == ["B"]
    assert finding[0]["details"] == {
        "resource_count": 0,
        "role_count": 0,
        "expense_count": 0,
        "activity_type": "Task Dependent",
        "status": "Not Started",
    }
    assert [entry["rule_id"] for entry in check["not_run"]] == [
        "BASELINE_EXECUTION_INDEX",
        "INVALID_PROGRESS_DATE",
        "LARGE_DURATION",
        "LARGE_FLOAT",
        "LATE_ACTIVITIES",
        "MISSING_BASELINE",
    ]

    # The strongest claim a check-only input can make: the calculation itself is untouched. Same
    # snapshot, same identity, same dates and floats - only the report row was added.
    unasked = run(plain, "Q-ASSIGN-OFF2")
    assert answered["calculation_run_identity"] == unasked["calculation_run_identity"]
    assert {key: value for key, value in check.items() if key not in {"rules", "not_run", "findings", "counts"}} == {
        key: value
        for key, value in unasked["schedule_check"].items()
        if key not in {"rules", "not_run", "findings", "counts"}
    }
    assert {rule["rule_id"] for rule in unasked["schedule_check"]["rules"]} < {
        rule["rule_id"] for rule in check["rules"]
    }


def test_assignment_read_that_fails_or_answers_badly_is_a_reported_gap():
    """An unreadable table must not read as a project where nothing is assigned."""
    def refusing(scope, auth_context):
        raise RuntimeError("p6_resource_assignment is not reachable")

    def lying(scope, auth_context):
        return {"A": {"resource_count": "many", "role_count": 0, "expense_count": 0}}

    def silent(scope, auth_context):
        return None

    for broken in (refusing, lying, silent):
        service, context = _negative_float_query_service(
            "S-NF-BROKEN", assignment_facts_resolver=broken
        )
        check = service.execute(
            ScheduleQueryRequest(
                "Q-ASSIGN-BROKEN",
                ControlScope("T-1", "P-1", 9),
                "user-1",
                "check schedule",
                constraints={"snapshot_id": "S-NF-BROKEN"},
            ),
            auth_context=AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"})),
            calculation_context=context,
        ).data["schedule_check"]
        assert [entry["rule_id"] for entry in check["not_run"] if entry["rule_id"] == "RESOURCE_COST"] == [
            "RESOURCE_COST"
        ], broken.__name__
        assert "RESOURCE_COST" not in {rule["rule_id"] for rule in check["rules"]}, broken.__name__


def test_assignment_read_refuses_a_scope_it_was_not_granted():
    """The seam is handed the snapshot's scope, so an actor from elsewhere is refused before any read."""
    from construction_pm.backend_p0.authoritative_schedule_query import (
        AuthoritativeScheduleQueryProvider,
    )
    from construction_pm.schedule_evaluator import ScheduleEvaluationError
    from types import SimpleNamespace
    import json

    provider = AuthoritativeScheduleQueryProvider(
        None, lambda: None, assignment_facts_resolver=_assignment_facts(A=(1, 0, 0))
    )
    snapshot = SimpleNamespace(
        scope=ControlScope("T-1", "P-1", 9),
        canonical_payload=json.dumps({"activities": [{"id": "A"}, {"id": "B"}]}),
    )
    elsewhere = AuthorizationContext("T-1", "P-2", "user-1", frozenset({"viewer"}))
    try:
        provider.read_schedule_check_assignments(snapshot, elsewhere)
    except ScheduleEvaluationError as exc:
        assert "ASSIGNMENT_FACTS_AUTHORIZATION_SCOPE_MISMATCH" in str(exc)
    else:
        raise AssertionError("an out-of-scope assignment read was allowed")

    # No authorized caller means no read, which is the same reported gap as no seam at all.
    assert provider.read_schedule_check_assignments(snapshot, None) is None

    # With the right caller the snapshot's activity list supplies the zeros the pass rule needs.
    granted = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    assert provider.read_schedule_check_assignments(snapshot, granted) == {
        "A": {"resource_count": 1, "role_count": 0, "expense_count": 0},
        "B": {"resource_count": 0, "role_count": 0, "expense_count": 0},
    }


def test_late_activities_analysis_waits_for_a_baseline_read():
    """A composition that cannot see the baseline tables reports the analysis, never a clean sheet."""
    service, context = _negative_float_query_service("S-NF-NOBASELINE")
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    scope = ControlScope("T-1", "P-1", 9)

    check = service.execute(
        ScheduleQueryRequest(
            "Q-BASELINE-OFF",
            scope,
            "user-1",
            "check schedule",
            constraints={"snapshot_id": "S-NF-NOBASELINE"},
        ),
        auth_context=auth,
        calculation_context=context,
    ).data["schedule_check"]

    assert [entry["rule_id"] for entry in check["not_run"] if entry["rule_id"] == "LATE_ACTIVITIES"] == [
        "LATE_ACTIVITIES"
    ]
    assert "no project baseline facts" in " ".join(
        entry["reason"] for entry in check["not_run"]
    )
    # Absent from ``rules`` rather than zero: a row saying none of these two activities is late would
    # be the cleaner answer than the one that was measured.
    assert "LATE_ACTIVITIES" not in {rule["rule_id"] for rule in check["rules"]}


def test_baseline_read_answers_the_late_activities_row_without_touching_the_calculation():
    """The injected baseline changes one report row and nothing the scheduler computed."""
    late, _ = _negative_float_query_service(
        "S-NF-BASELINE", baseline_facts_resolver=_baseline_facts(A="2020-01-01")
    )
    on_time, _ = _negative_float_query_service(
        "S-NF-BASELINE", baseline_facts_resolver=_baseline_facts(A="2030-01-01", B="2030-01-01")
    )
    plain, plain_context = _negative_float_query_service("S-NF-BASELINE")
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    scope = ControlScope("T-1", "P-1", 9)

    def run(service, query_id):
        return service.execute(
            ScheduleQueryRequest(
                query_id, scope, "user-1", "check schedule",
                constraints={"snapshot_id": "S-NF-BASELINE"},
            ),
            auth_context=auth,
            calculation_context=plain_context,
        ).data

    answered = run(late, "Q-BASELINE-LATE")
    check = answered["schedule_check"]
    rows = {rule["rule_id"]: rule for rule in check["rules"]}
    # A is judged and is late; B is in no baseline row and states no planned finish, so it leaves both
    # halves of the fraction instead of passing quietly.
    assert rows["LATE_ACTIVITIES"] == {
        "rule_id": "LATE_ACTIVITIES",
        "severity": "WARNING",
        "count": 1,
        "analysed": 1,
    }
    finding = [item for item in check["findings"] if item["rule_id"] == "LATE_ACTIVITIES"]
    assert [item["activity_id"] for item in finding] == ["A"]
    assert finding[0]["details"]["case"] == "LATER_THAN_BASELINE_FINISH"
    assert finding[0]["details"]["baseline_id"] == "BL-1"
    # The reference is the baseline's own date, echoed back so the operator can see what was compared.
    assert finding[0]["details"]["reference_finish"] == "2020-01-01"
    assert finding[0]["details"]["scheduled_finish"] > "2020-01-01"

    # The same seam with a baseline nobody could be late against: the analysis still runs, and now it
    # really does say zero over two activities.
    clean = run(on_time, "Q-BASELINE-CLEAN")["schedule_check"]
    clean_rows = {rule["rule_id"]: rule for rule in clean["rules"]}
    assert clean_rows["LATE_ACTIVITIES"]["count"] == 0
    assert clean_rows["LATE_ACTIVITIES"]["analysed"] == 2

    # Check-only in the strongest sense: same snapshot, same calculation identity, same dates.
    unasked = run(plain, "Q-BASELINE-PLAIN")
    assert answered["calculation_run_identity"] == unasked["calculation_run_identity"]
    assert {key: value for key, value in check.items() if key not in {"rules", "not_run", "findings", "counts"}} == {
        key: value
        for key, value in unasked["schedule_check"].items()
        if key not in {"rules", "not_run", "findings", "counts"}
    }


def test_baseline_read_answers_the_two_baseline_rows_on_the_served_query():
    """Help ch.6's Baseline row and BEI ride the same read, on the same served answer.

    The two analyses answer different questions from the same seam: which activities the assigned
    baseline holds no row for (engineering-v26 pages.txt:16235, :16293-16294), and the index Help
    states as two counts (:30750-30764). The index is the one row in the sheet that is not a share of
    findings, so its terms have to travel with it - a reader that divided findings by the base would
    publish the complement and call it BEI.
    """
    service, context = _negative_float_query_service(
        "S-NF-BOTH",
        activities=(
            Activity(
                "A",
                5,
                status=ActivityStatus.COMPLETED,
                actual_start=date(2026, 9, 21),
                actual_finish=date(2026, 9, 25),
                remaining_duration=0,
                percent_complete=100,
            ),
            Activity("B", 1),
            # Added after the capture: the baseline row for Z9 belongs to an activity the project no
            # longer describes, and C is the one the baseline never covered.
            Activity("C", 2),
        ),
        schedule_options=ScheduleOptions(data_date=date(2026, 10, 1)),
        baseline_facts_resolver=_baseline_facts(
            A="2026-09-25", B="2026-09-28", Z9="2026-09-26", covered=["A", "B", "Z9"]
        ),
    )
    check = service.execute(
        ScheduleQueryRequest(
            "Q-BASELINE-BOTH",
            ControlScope("T-1", "P-1", 9),
            "user-1",
            "check schedule",
            constraints={"snapshot_id": "S-NF-BOTH"},
        ),
        auth_context=AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"})),
        calculation_context=context,
    ).data["schedule_check"]
    rows = {rule["rule_id"]: rule for rule in check["rules"]}

    # One activity has no baseline row. It states no terms of its own: it is a plain count.
    assert rows["MISSING_BASELINE"] == {
        "rule_id": "MISSING_BASELINE",
        "severity": "WARNING",
        "count": 1,
    }
    missing = [item for item in check["findings"] if item["rule_id"] == "MISSING_BASELINE"]
    assert [item["activity_id"] for item in missing] == ["C"]
    assert missing[0]["details"]["baseline_id"] == "BL-1"

    # A and B were due by the data date, and only A is completed: the index is 1 over 2, while the
    # single outstanding activity is the finding. Z9 is out of the denominator because the project the
    # snapshot describes has no such activity - it would otherwise be counted against nothing forever.
    assert rows["BASELINE_EXECUTION_INDEX"] == {
        "rule_id": "BASELINE_EXECUTION_INDEX",
        "severity": "WARNING",
        "count": 1,
        "numerator": 1,
        "denominator": 2,
        "analysed": 2,
    }
    bei = [item for item in check["findings"] if item["rule_id"] == "BASELINE_EXECUTION_INDEX"]
    assert [item["activity_id"] for item in bei] == ["B"]
    assert bei[0]["details"] == {
        "case": "BASELINE_ACTIVITY_NOT_COMPLETED",
        "baseline_finish": "2026-09-28",
        "data_date": "2026-10-01",
        "baseline_id": "BL-1",
        "bei_numerator": 1,
        "bei_denominator": 2,
        "status": "Not Started",
    }
    # Both rows ran, so neither is in the census of analyses that had nothing to read.
    unanalyzed = [entry["rule_id"] for entry in check["not_run"]]
    assert "MISSING_BASELINE" not in unanalyzed
    assert "BASELINE_EXECUTION_INDEX" not in unanalyzed


def test_baseline_read_that_fails_or_answers_badly_is_a_reported_gap():
    """An unreadable baseline must not read as a project that is on time against nothing."""
    def refusing(scope, auth_context):
        raise RuntimeError("p6_baseline_activity is not reachable")

    def lying(scope, auth_context):
        return {"assigned": True, "baseline_id": None, "finishes": {}}

    def silent(scope, auth_context):
        return None

    for broken in (refusing, lying, silent):
        service, context = _negative_float_query_service(
            "S-NF-BROKENBASELINE", baseline_facts_resolver=broken
        )
        check = service.execute(
            ScheduleQueryRequest(
                "Q-BASELINE-BROKEN",
                ControlScope("T-1", "P-1", 9),
                "user-1",
                "check schedule",
                constraints={"snapshot_id": "S-NF-BROKENBASELINE"},
            ),
            auth_context=AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"})),
            calculation_context=context,
        ).data["schedule_check"]
        assert [entry["rule_id"] for entry in check["not_run"] if entry["rule_id"] == "LATE_ACTIVITIES"] == [
            "LATE_ACTIVITIES"
        ], broken.__name__
        assert "LATE_ACTIVITIES" not in {rule["rule_id"] for rule in check["rules"]}, broken.__name__


def test_a_project_without_an_assigned_baseline_says_so_on_its_own():
    """``assigned: False`` is a project fact, and the sheet has to name it as one.

    Reporting it with the "no facts were given" wording would tell the operator the read broke; saying
    the analysis ran over zero activities would tell them the project is on time.
    """
    service, context = _negative_float_query_service(
        "S-NF-UNASSIGNED",
        baseline_facts_resolver=_baseline_facts(assigned=False),
    )
    check = service.execute(
        ScheduleQueryRequest(
            "Q-BASELINE-NONE",
            ControlScope("T-1", "P-1", 9),
            "user-1",
            "check schedule",
            constraints={"snapshot_id": "S-NF-UNASSIGNED"},
        ),
        auth_context=AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"})),
        calculation_context=context,
    ).data["schedule_check"]

    gap = {entry["rule_id"]: entry["reason"] for entry in check["not_run"]}
    assert "no project baseline assigned" in gap["LATE_ACTIVITIES"]
    assert "given no project baseline facts" not in gap["LATE_ACTIVITIES"]
    assert "LATE_ACTIVITIES" not in {rule["rule_id"] for rule in check["rules"]}


def test_baseline_read_refuses_a_scope_it_was_not_granted():
    """The seam is handed the snapshot's scope, so an actor from elsewhere never reaches the stores."""
    from construction_pm.backend_p0.authoritative_schedule_query import (
        AuthoritativeScheduleQueryProvider,
    )
    from construction_pm.schedule_evaluator import ScheduleEvaluationError
    from types import SimpleNamespace
    import json

    provider = AuthoritativeScheduleQueryProvider(
        None, lambda: None, baseline_facts_resolver=_baseline_facts(A="2020-01-01")
    )
    snapshot = SimpleNamespace(
        scope=ControlScope("T-1", "P-1", 9),
        canonical_payload=json.dumps({"activities": [{"id": "A"}, {"id": "B"}]}),
    )
    elsewhere = AuthorizationContext("T-1", "P-2", "user-1", frozenset({"viewer"}))
    try:
        provider.read_schedule_check_baseline(snapshot, elsewhere)
    except ScheduleEvaluationError as exc:
        assert "BASELINE_FACTS_AUTHORIZATION_SCOPE_MISMATCH" in str(exc)
    else:
        raise AssertionError("an out-of-scope baseline read was allowed")

    # No authorized caller means no read, which is the same reported gap as no seam at all.
    assert provider.read_schedule_check_baseline(snapshot, None) is None

    # With the right caller the answer is the check's own shape, dates parsed and all.
    granted = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    assert provider.read_schedule_check_baseline(snapshot, granted) == {
        "assigned": True,
        "baseline_id": "BL-1",
        "finishes": {"A": date(2020, 1, 1)},
        "covered": {"A"},
    }


def test_filter_projection_scopes_diagnostics_to_selected_activity():
    from construction_pm.control_intelligence.query import ScheduleQueryKind

    service, context = _negative_float_query_service("S-NF-FILTER")
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    scope = ControlScope("T-1", "P-1", 9)

    def run(query_id: str, activity_ids: list[str]):
        return service.execute(
            ScheduleQueryRequest(
                query_id,
                scope,
                "user-1",
                "filter",
                kind=ScheduleQueryKind.FILTER,
                constraints={
                    "activity_ids": activity_ids,
                    "snapshot_id": "S-NF-FILTER",
                },
            ),
            auth_context=auth,
            calculation_context=context,
        )

    selected_a = run("Q-NF-FA", ["A"])
    assert [item["code"] for item in selected_a.data["diagnostics"]] == [
        "NEGATIVE_FLOAT"
    ]

    # B has float under the same constraint, so its answer must not inherit A's
    # activity-scoped warning.
    selected_b = run("Q-NF-FB", ["B"])
    assert selected_b.data["diagnostics"] == []


def test_query_translates_infeasible_snapshot_into_stable_validation_code():
    from construction_pm.backend_p0.errors import BackendApplicationError

    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-INFEASIBLE-QUERY",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(Activity("A", 2),),
        relationships=(),
        activity_calendar_assignments=(),
        constraints=(
            ActivityConstraint(
                "A", ConstraintType.START_NO_EARLIER_THAN, date(2026, 9, 25)
            ),
            ActivityConstraint(
                "A", ConstraintType.START_NO_LATER_THAN, date(2026, 9, 22)
            ),
        ),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-INFEASIBLE-QUERY",
        tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )

    request = ScheduleQueryRequest(
        "Q-INFEASIBLE",
        ControlScope("T-1", "P-1", 9),
        "user-1",
        "show schedule",
        constraints={"snapshot_id": "S-INFEASIBLE-QUERY"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    try:
        service.execute(request, auth_context=auth, calculation_context=context)
    except BackendApplicationError as exc:
        assert exc.code == "SCHEDULE_INFEASIBLE:CONSTRAINT_WINDOW_EMPTY"
    else:
        raise AssertionError("infeasible snapshot was accepted")


def test_query_exposes_wbs_summary_aggregated_progress_from_persisted_ancestry():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-WBS-PROGRESS",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(
            Activity(
                "DONE",
                2,
                actual_start=date(2026, 11, 2),
                actual_finish=date(2026, 11, 3),
                remaining_duration=0,
                percent_complete=100,
                status=ActivityStatus.COMPLETED,
                wbs_id="W-CHILD",
                wbs_ancestry=("W-ROOT",),
            ),
            Activity(
                "HALF",
                4,
                actual_start=date(2026, 11, 2),
                remaining_duration=2,
                percent_complete=50,
                status=ActivityStatus.IN_PROGRESS,
                wbs_id="W-ROOT",
            ),
            Activity("NEW", 3, wbs_id="W-ROOT"),
            Activity(
                "WBS",
                0,
                activity_type=ActivityType.WBS_SUMMARY,
                wbs_id="W-ROOT",
            ),
        ),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 11, 2),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-WBS-PROGRESS",
        tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-WBS-PROGRESS",
        ControlScope("T-1", "P-1", 9),
        "user-1",
        "wbs summary progress",
        constraints={"snapshot_id": "S-WBS-PROGRESS"},
    )
    answer = service.execute(
        request,
        auth_context=AuthorizationContext(
            "T-1", "P-1", "user-1", frozenset({"viewer"})
        ),
        calculation_context=context,
    )

    summary = answer.data["activities"]["WBS"]
    # (100 + 50 + 0) / 3 over the same and subordinate WBS descendants.
    assert summary["percent_complete"] == 50.0
    assert summary["status"] == "In Progress"
    # Task rows do not duplicate persisted progress in the schedule answer.
    assert answer.data["activities"]["NEW"]["percent_complete"] is None
    assert answer.data["activities"]["NEW"]["status"] is None


def test_persisted_start_and_finish_milestones_place_successors_from_their_event():
    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-MILESTONES",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(
            Activity(
                "SM",
                0,
                activity_type=ActivityType.START_MILESTONE,
                wbs_id="W-ROOT",
            ),
            Activity("A", 3, wbs_id="W-ROOT"),
            Activity(
                "FM",
                0,
                activity_type=ActivityType.FINISH_MILESTONE,
                wbs_id="W-ROOT",
            ),
        ),
        relationships=(
            Relationship("SM", "A", RelationshipType.FS),
            Relationship("A", "FM", RelationshipType.FS),
        ),
        activity_calendar_assignments=(),
        project_start=date(2026, 11, 2),
    )
    context = CalculationContext(
        project_id="P-1",
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00",
        input_snapshot_id="S-MILESTONES",
        tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(repo, lambda: registry),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    request = ScheduleQueryRequest(
        "Q-MILESTONES",
        ControlScope("T-1", "P-1", 9),
        "user-1",
        "milestone placement",
        constraints={"snapshot_id": "S-MILESTONES"},
    )
    answer = service.execute(
        request,
        auth_context=AuthorizationContext(
            "T-1", "P-1", "user-1", frozenset({"viewer"})
        ),
        calculation_context=context,
    )

    facts = answer.data["activities"]
    assert (facts["SM"]["start"], facts["SM"]["finish"]) == (
        "2026-11-02",
        "2026-11-02",
    )
    assert (facts["A"]["start"], facts["A"]["finish"]) == (
        "2026-11-03",
        "2026-11-05",
    )
    assert (facts["FM"]["start"], facts["FM"]["finish"]) == (
        "2026-11-06",
        "2026-11-06",
    )


def _cost_recalculation_case():
    from construction_pm.resources.models import CostBasis, Resource, ResourceRate, ResourceType
    from construction_pm.scheduling.leveling_cost_recalculation import (
        LevelingCostAssignment,
        LevelingCostInputs,
    )
    from construction_pm.scheduling.schedule_options import PriorityListItem, PrioritySortOrder

    conn = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    start = date(2026, 9, 21)
    end = date(2026, 9, 22)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-COST", tenant_id="T-1", project_id="P-1", project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED, project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A", 2),), relationships=(), activity_calendar_assignments=(),
        schedule_options=ScheduleOptions(
            level_all_resources=True,
            preserve_scheduled_early_and_late_dates=True,
            recalculate_resource_costs=True,
            priority_list=(
                PriorityListItem("activity_priority", PrioritySortOrder.ASCENDING),
            ),
        ),
        project_start=start,
    )
    context = CalculationContext(
        project_id="P-1", project_version=9, calendar_id="CAL-1", calendar_version="1",
        rules_version="rules-1", engine_version="engine-1", timezone="UTC",
        calculation_timestamp="2026-09-30T00:00:00+00:00", input_snapshot_id="S-COST", tenant_id="T-1",
    )
    snapshot = build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc))
    repo.save(snapshot)
    registry = CalendarResolverRegistry(day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())})
    demand = ResourceDemand("R-1", start, Decimal("4"), "A")
    leveling = SchedulerLevelingInput(
        forward_activities=(LevelingActivity("A", start, end, 0, (demand,)),),
        backward_activities=(BackwardLevelingActivity("A", start, end, start, end, (demand,)),),
        capacities=(ResourceCapacity("R-1", start, Decimal("8"), "RC-1", "v1", "a" * 64),),
        options=ResourceLevelingOptions(level_all_resources=True),
        source_snapshot_id=snapshot.snapshot_id, source_snapshot_hash=snapshot.snapshot_hash,
        source_calculation_identity=context.calculation_identity,
        resource_facts_hash="b" * 64, calendar_manifest_hash="c" * 64,
    )
    cost_inputs = LevelingCostInputs(
        assignments=(LevelingCostAssignment("AS-A", "A", "R-1", Decimal("4")),),
        resources={
            "R-1": Resource(
                id="R-1", code="R-1", name="Labor", resource_type=ResourceType.LABOR,
                unit="day",
                rates=[ResourceRate(Decimal("10"), CostBasis.PER_DAY, "USD", effective_from=start)],
            )
        },
    )
    request = ScheduleQueryRequest(
        "Q-COST", ControlScope("T-1", "P-1", 9), "user-1", "show schedule",
        constraints={"snapshot_id": "S-COST"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    return conn, repo, registry, leveling, cost_inputs, request, auth, context, snapshot


def _cost_error_code(exc):
    return getattr(exc, "code", None) or str(exc)


def test_query_requires_bound_cost_inputs_when_snapshot_recalculates_costs():
    conn, repo, registry, leveling, _cost_inputs, request, auth, context, _snapshot = (
        _cost_recalculation_case()
    )
    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(
            repo, lambda: registry, leveling_input_resolver=lambda *_: leveling
        ),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )
    try:
        service.execute(request, auth_context=auth, calculation_context=context)
    except Exception as exc:
        assert _cost_error_code(exc) == "SCHEDULE_COST_INPUTS_REQUIRED", exc
    else:
        raise AssertionError(
            "provider evaluated a cost-recalculation snapshot without cost inputs"
        )
    conn.close()


def test_query_passes_application_bound_cost_inputs_to_the_evaluator():
    conn, repo, registry, leveling, cost_inputs, request, auth, context, snapshot = (
        _cost_recalculation_case()
    )
    calls = []

    def resolve_cost_inputs(loaded_snapshot, loaded_context, loaded_auth_context):
        calls.append(
            (
                loaded_snapshot.snapshot_hash,
                loaded_context.calculation_identity,
                loaded_auth_context,
            )
        )
        return cost_inputs

    service = AuthoritativeScheduleQueryApplicationService(
        AuthoritativeScheduleQueryProvider(
            repo,
            lambda: registry,
            leveling_input_resolver=lambda *_: leveling,
            cost_inputs_resolver=resolve_cost_inputs,
        ),
        RoleBasedAuthorizationPolicy({"viewer": frozenset({Permission.PROJECT_READ})}),
    )

    answer = service.execute(request, auth_context=auth, calculation_context=context)

    assert calls == [(snapshot.snapshot_hash, context.calculation_identity, auth)]
    assert answer.data["activity_count"] == 1
    assert answer.data["project_finish"] == "2026-09-22"
    conn.close()
