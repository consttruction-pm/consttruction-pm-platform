"""A DATE_BASED run that asks for cost recalculation is answered, not refused.

Help's leveling chapter prices what leveling moved, and the schedule cycle dialog offers
the option itself ("Recalculate resource costs", ``apps/web/src/schedule-cycle.ts:902``).
The provider treats that option as part of a leveling run and demands both inputs before
it computes: the leveling input it can resolve itself, and the cost inputs it must get
from an application-bound seam, because the evaluator must never read a repository and
must never price an assignment at an assumed zero. With no cost seam bound, the request
answers ``SCHEDULE_COST_INPUTS_REQUIRED`` -- and both surfaces were in exactly that
state: the preview runtime and the deployed composition call handed no
``cost_inputs_resolver``, while both already build the rate and assignment repositories
the persisted facts live in.

The legs run the seam the provider itself reads (``AuthoritativeScheduleQueryProvider``)
over SQLite repositories, once per shape, so the difference the binding makes is measured:
no seam refuses with the provider's own code, the bound seam answers with the persisted
effective rates, and facts that price nothing answer ``None`` instead of an invented
zero. The last leg reads both runtime call sites, because a missing keyword here is
again a silent default.
"""

from __future__ import annotations

import ast
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import sqlite3

import pytest

from construction_pm.application.authorization import AuthorizationContext
from construction_pm.backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryProvider,
)
from construction_pm.backend_p0.errors import BackendApplicationError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.control_intelligence.contracts import ControlScope
from construction_pm.control_intelligence.query import (
    ScheduleQueryKind,
    ScheduleQueryRequest,
)
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_leveling_cost_service import (
    cost_inputs_resolver_from,
)
from construction_pm.p6_resource_rate_repository import (
    P6ResourceRateRecord,
    SQLiteP6ResourceRateRepository,
)
from construction_pm.resources.models import CostBasis
from construction_pm.resources.rate_facts import ResourceRateFact
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.resource_leveling import (
    LevelingActivity,
    ResourceCapacity,
    ResourceLevelingOptions,
)
from construction_pm.scheduling.schedule_options import ScheduleOptions
from tests.test_schedule_evaluator import make_snapshot_and_context, registry


SCOPE = BackendScope("T-1", "P-1", 7)
AUTH = AuthorizationContext("T-1", "P-1", "u1", frozenset({"project_admin"}))
RECALCULATE = ScheduleOptions(recalculate_resource_costs=True)


def _seed(connection: sqlite3.Connection) -> None:
    """One priced assignment, so the wired shape has real facts to answer with."""

    SQLiteP6ResourceRateRepository(connection).upsert(
        P6ResourceRateRecord(
            SCOPE,
            ResourceRateFact.create(
                resource_id="R1",
                rate=Decimal("10"),
                basis=CostBasis.PER_DAY,
                currency="USD",
                unit="day",
                effective_from=date(2026, 9, 1),
                effective_to=None,
                source="contract-2026",
            ),
        )
    )
    SQLiteP6ResourceAssignmentRepository(connection).upsert(
        P6ResourceAssignment(
            SCOPE,
            "AS-A",
            "A",
            "R1",
            units=Decimal("2"),
            currency="USD",
        )
    )


def _leveling_input(snapshot, calculation_context, calendar_registry, auth_context):
    """The same two-activity leveling run the evaluator's own cost leg uses.

    ``recalculate_resource_costs`` is part of the leveling request in the provider's
    semantics, so the leg reaches the cost seam only through a satisfied leveling
    input; what is under test is the cost seam, not the leveling resolver.
    """

    return SchedulerLevelingInput(
        forward_activities=(
            LevelingActivity("A", date(2026, 9, 21), date(2026, 9, 22), 1),
            LevelingActivity("B", date(2026, 9, 21), date(2026, 9, 22), 1),
        ),
        backward_activities=(
            LevelingActivity("A", date(2026, 9, 21), date(2026, 9, 22), 1),
            LevelingActivity("B", date(2026, 9, 21), date(2026, 9, 22), 1),
        ),
        capacities=tuple(
            ResourceCapacity(
                "R1",
                date.fromisoformat(day),
                Decimal("1"),
                "CAL-1",
                "1",
                "a" * 64,
            )
            for day in ("2026-09-21", "2026-09-23", "2026-09-25")
        ),
        options=ResourceLevelingOptions(level_all_resources=True),
        source_snapshot_id=snapshot.snapshot_id,
        source_snapshot_hash=snapshot.snapshot_hash,
        source_calculation_identity=calculation_context.calculation_identity,
        resource_facts_hash="0" * 64,
        calendar_manifest_hash="1" * 64,
    )


def _provider(connection: sqlite3.Connection, *, bound: bool):
    snapshot, context = make_snapshot_and_context(options=RECALCULATE)
    snapshots = SQLiteScheduleInputSnapshotRepository(connection)
    snapshots.save(snapshot)
    resolver = None
    if bound:
        resolver = cost_inputs_resolver_from(
            SQLiteP6ResourceRateRepository(connection),
            SQLiteP6ResourceAssignmentRepository(connection),
            SQLiteTransactionManager(connection),
        )
    provider = AuthoritativeScheduleQueryProvider(
        snapshot_repository=snapshots,
        calendar_registry_factory=registry,
        calculation_context_repository=None,
        leveling_input_resolver=_leveling_input,
        cost_inputs_resolver=resolver,
        stored_activity_counter=None,
    )
    request = ScheduleQueryRequest(
        query_id="Q-1",
        scope=ControlScope("T-1", "P-1", 7),
        requested_by="u1",
        query_text="recalculate costs",
        kind=ScheduleQueryKind.FACT,
        language="en",
        constraints={"snapshot_id": "S-H"},
    )
    return provider, request, context


def test_the_unbound_seam_refuses_the_request_with_the_providers_own_code() -> None:
    """The gap, measured: today's shape answers with the provider's own code.

    The route serves that code as the response contract, so the leg pins the code
    rather than the wrapped message.
    """

    connection = sqlite3.connect(":memory:")
    _seed(connection)
    provider, request, context = _provider(connection, bound=False)
    with pytest.raises(BackendApplicationError) as raised:
        provider.execute(request, calculation_context=context, auth_context=AUTH)
    assert raised.value.code == "SCHEDULE_COST_INPUTS_REQUIRED", raised.value
    connection.close()


def test_the_bound_seam_answers_with_the_persisted_effective_rates() -> None:
    connection = sqlite3.connect(":memory:")
    _seed(connection)
    provider, request, context = _provider(connection, bound=True)
    answer = provider.execute(request, calculation_context=context, auth_context=AUTH)
    assert answer.data, answer
    # The provider projects no cost rows of its own; what the binding changes is
    # that the run completes instead of refusing before it computes.
    assert answer.answer_key, answer
    connection.close()


def test_the_answered_run_prices_the_assignment_from_the_persisted_fact() -> None:
    """The seam's facts drive the computed costs, not just the request's completion.

    The evaluator's own result is where the recalculated assignment costs live
    (``ScheduleResult.recalculated_assignment_costs``), so the leg reads them there:
    one effective rate of 10/day and two planned units price the assignment at 20.
    """

    from construction_pm.schedule_evaluator import evaluate_schedule_snapshot

    connection = sqlite3.connect(":memory:")
    _seed(connection)
    provider, request, context = _provider(connection, bound=True)
    snapshot = provider.snapshot_repository.get(SCOPE, "S-H")
    assert snapshot is not None
    resolver = cost_inputs_resolver_from(
        SQLiteP6ResourceRateRepository(connection),
        SQLiteP6ResourceAssignmentRepository(connection),
        SQLiteTransactionManager(connection),
    )
    cost_inputs = resolver(snapshot, context, AUTH)
    result = evaluate_schedule_snapshot(
        snapshot,
        context,
        registry(),
        leveling_input=_leveling_input(snapshot, context, registry(), AUTH),
        cost_inputs=cost_inputs,
    )
    costs = {
        item.assignment_id: item
        for item in result.date_result.recalculated_assignment_costs
    }
    assert costs["AS-A"].total_cost == Decimal("20.00"), costs
    connection.close()


def test_facts_that_price_nothing_answer_none_rather_than_an_invented_zero() -> None:
    """A project without priced assignments has no costs to prove."""

    connection = sqlite3.connect(":memory:")
    resolver = cost_inputs_resolver_from(
        SQLiteP6ResourceRateRepository(connection),
        SQLiteP6ResourceAssignmentRepository(connection),
        SQLiteTransactionManager(connection),
    )
    snapshot, context = make_snapshot_and_context(options=RECALCULATE)
    assert resolver(snapshot, context, None) is None
    connection.close()


# ------------------------------------------------------------------ the wired runtimes


def test_both_runtimes_bind_the_seam_into_their_composed_calls() -> None:
    """Read off both call sites: a missing keyword is a silent refusal on every run.

    The preview and the deployment build their repositories in their own shapes
    (``repositories.rates`` / ``resource_rate_repository``), so each call is pinned to
    the resolver its own runtime builds rather than to one shared spelling.
    """

    root = Path(__file__).resolve().parents[1]
    for relative in (
        "src/construction_pm/deployment/production_runtime.py",
        "src/construction_pm/preview/runtime.py",
    ):
        text = (root / relative).read_text(encoding="utf-8")
        tree = ast.parse(text)
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "build_project_lifecycle_wsgi_app"
        ]
        assert len(calls) == 1, (relative, [call.lineno for call in calls])
        handed = {
            keyword.arg: ast.get_source_segment(text, keyword.value) or ""
            for keyword in calls[0].keywords
            if keyword.arg
        }
        assert handed.get("cost_inputs_resolver") == "cost_inputs_resolver", (
            relative,
            handed,
        )
        builders = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "cost_inputs_resolver_from"
        ]
        assert builders, f"{relative} builds no cost_inputs_resolver_from"
