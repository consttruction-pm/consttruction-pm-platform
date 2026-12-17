from __future__ import annotations

"""SCH-006 — the stored half of the population chain, measured without listing rows.

The acceptance text is the matrix's SCH-006 row plus matrix §5, which requires
comparing the source project revision, the persisted schedule-eligible activity
count, the input snapshot activity count, the evaluator output activity count and the
number of returned facts, and forbids an arbitrary constant from truncating any of
them. Four of those five numbers were already reachable; the persisted one existed
only as "call ``list`` and count the objects", which is exactly the read the scale
witness had to pay for. A ``COUNT`` over the same predicate gives the number without
the rows, and a repository that cannot answer leaves the stored side reported as
unmeasured instead of silently zero.

The other thing this file holds is the read boundary's refusal. ``require_explained``
already existed as a function nothing called outside its own tests, which meant a
calculation that lost an activity still served a well-formed, shorter answer. The
query adapter now enforces it before projecting, so an unexplained shortfall becomes
a refused read. The stored table is folded in afterwards: rows added after an
immutable snapshot was captured are a difference to show, not a defect to refuse a
read over.
"""

import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    PostgresActivityMasterRepository,
    SQLiteActivityMasterRepository,
    persisted_activity_count,
    persisted_activity_ids,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    Permission,
    RoleBasedAuthorizationPolicy,
)
from construction_pm.backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryApplicationService,
    AuthoritativeScheduleQueryProvider,
)
from construction_pm.backend_p0.errors import BackendApplicationError, ErrorCategory
from construction_pm.backend_p0.models import BackendScope
from construction_pm.control_intelligence.contracts import ControlScope
from construction_pm.control_intelligence.query import (
    ScheduleQueryKind,
    ScheduleQueryRequest,
)
from construction_pm.schedule_completeness import (
    REFUSAL_UNEXPLAINED_SHORTFALL,
    REASON_TYPE_OUT_OF_CPM_NETWORK,
    REASON_UNEXPLAINED_SHORTFALL,
    STAGE_STORED_TO_SNAPSHOT,
    attach_stored_count,
    build_completeness_document,
    require_explained,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.scheduling.activity import Activity, ActivityType
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
)
from construction_pm.scheduling.time_duration import DurationUnit


def scope(revision: int = 7) -> BackendScope:
    return BackendScope("T-1", "P-1", revision)


def stored_activity(activity_id: str, revision: int = 7) -> ActivityMaster:
    return ActivityMaster(
        scope(revision),
        activity_id,
        Decimal("2"),
        DurationUnit.WORKING_DAY,
        date(2026, 9, 21),
        0,
        None,
    )


class RecordingConnection:
    """Stands in for a psycopg connection so the Postgres predicate can be inspected."""

    def __init__(self, rows: tuple[object, ...] = ((0,),)) -> None:
        self.rows = rows
        self.statements: list[tuple[str, tuple[object, ...]]] = []

    def execute(self, sql: str, params: tuple[object, ...] = ()) -> "RecordingConnection":
        self.statements.append((sql, params))
        return self

    def fetchone(self) -> tuple[object, ...]:
        return self.rows[0]  # type: ignore[return-value]

    def fetchall(self) -> list[tuple[object, ...]]:
        return list(self.rows)


# --------------------------------------------------------------------------
# the repository-side count


def test_count_is_the_same_population_list_returns():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteActivityMasterRepository(connection)
    for index in range(1, 26):
        repo.save(stored_activity(f"A-{index:03d}"))
    # A row stamped at another revision is not part of this scope's population, and
    # a count that quietly included it would disagree with list() by exactly one.
    repo.save(stored_activity("A-900", revision=8))

    assert repo.count(scope()) == 25
    assert repo.count(scope()) == len(repo.list(scope()))
    assert repo.count(scope(8)) == 1


def test_count_does_not_depend_on_the_row_read():
    """The count must survive a repository that cannot hand back rows.

    If ``count`` were implemented as ``len(self.list(scope))`` this test would fail,
    which is the point: §5's objection is to the read, not only to the number.
    """
    connection = sqlite3.connect(":memory:")
    repo = SQLiteActivityMasterRepository(connection)
    for index in range(3):
        repo.save(stored_activity(f"A-{index}"))

    def refuse(_scope: BackendScope) -> tuple[()]:
        raise AssertionError("the stored count must not materialise activity rows")

    repo.list = refuse  # type: ignore[method-assign]

    assert repo.count(scope()) == 3


def test_count_scales_past_any_constant_the_projections_might_use():
    """A few hundred rows is cheap to hold in memory and proves no fixed cap is involved."""
    connection = sqlite3.connect(":memory:")
    repo = SQLiteActivityMasterRepository(connection)
    for index in range(640):
        repo.save(stored_activity(f"A-{index:04d}"))

    assert repo.count(scope()) == 640
    assert repo.count(scope()) > 200  # the constants §5 names must not be a ceiling


def test_postgres_count_uses_the_same_predicate_and_no_limit():
    connection = RecordingConnection(rows=((412,),))
    repo = PostgresActivityMasterRepository(connection)

    assert repo.count(scope(11)) == 412
    sql, params = connection.statements[-1]
    assert "COUNT(*)" in sql
    assert "tenant_id=%s" in sql and "project_id=%s" in sql
    assert "project_revision=%s" in sql
    assert "LIMIT" not in sql.upper()
    assert params == ("T-1", "P-1", 11)


def test_persisted_count_reports_a_repository_that_cannot_answer():
    class RowsOnly:
        def list(self, _scope: BackendScope) -> tuple[()]:
            return ()

    count, source = persisted_activity_count(RowsOnly(), scope())

    assert count is None
    assert source == "repository_without_count"
    assert persisted_activity_count(None, scope()) == (None, "repository_without_count")


def test_persisted_count_rejects_an_answer_that_is_not_a_count():
    class Bool:
        def count(self, _scope: BackendScope) -> bool:
            return True

    class Negative:
        def count(self, _scope: BackendScope) -> int:
            return -1

    assert persisted_activity_count(Bool(), scope())[1] == "repository_count_not_an_integer"
    assert persisted_activity_count(Negative(), scope())[1] == "repository_count_negative"


def test_persisted_ids_name_the_population_a_count_only_sizes():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteActivityMasterRepository(connection)
    for activity_id in ("A-2", "A-1", "A-3"):
        repo.save(stored_activity(activity_id))

    assert persisted_activity_ids(repo, scope()) == ("A-1", "A-2", "A-3")


# --------------------------------------------------------------------------
# folding the stored number into an evaluator document


def evaluator_document(
    *,
    snapshot_ids: tuple[str, ...] = ("A-1", "A-2", "A-3"),
    output_ids: tuple[str, ...] | None = None,
    stored_ids: tuple[str, ...] | None = None,
) -> dict[str, object]:
    return build_completeness_document(
        snapshot_ids=snapshot_ids,
        output_ids=output_ids if output_ids is not None else snapshot_ids,
        stored_ids=stored_ids,
        activities={activity_id: object() for activity_id in snapshot_ids},
        identity={"calculation_run_identity": "run-1"},
    )


def test_attach_stored_count_completes_the_chain_without_touching_the_calculation():
    document = evaluator_document()
    assert document["counts"]["stored"] is None
    assert document["stored_count_source"] == "not_supplied"

    served = attach_stored_count(
        document, stored_count=3, stored_count_source="activity_master_count"
    )

    assert served["counts"]["stored"] == 3
    assert served["equality"]["stored_equals_snapshot"] is True
    assert served["unnamed_stored_shortfall"] == 0
    assert served["consistent"] is True
    assert served["stored_count_source"] == "activity_master_count"
    # The chain the evaluator owns is untouched: only the stored side moved.
    assert served["counts"]["snapshot"] == document["counts"]["snapshot"]
    assert served["counts"]["output"] == document["counts"]["output"]
    assert served["digest"] != document["digest"]


def test_attach_stored_count_keeps_a_shortfall_anonymous_instead_of_inventing_ids():
    """A count can say how many are missing; naming them needs the ids, which were not read."""
    served = attach_stored_count(
        evaluator_document(), stored_count=2_100, stored_count_source="activity_master_count"
    )

    assert served["unnamed_stored_shortfall"] == 2_097
    assert served["excluded"] == []
    assert served["unexplained_activity_ids"] == []
    assert served["consistent"] is False
    assert served["equality"]["stored_equals_snapshot"] is False
    with pytest.raises(Exception) as refused:
        require_explained(served)
    assert "unnamed" in str(refused.value)


def test_attach_stored_count_never_overwrites_a_stored_id_set():
    """Ids are stronger evidence than a size, so a later count must not demote them."""
    document = build_completeness_document(
        snapshot_ids=("A-1", "A-2"),
        output_ids=("A-1", "A-2"),
        stored_ids=("A-1", "A-2", "A-3"),
        activities={"A-1": object(), "A-2": object(), "A-3": object()},
    )
    before = dict(document)

    served = attach_stored_count(
        document, stored_count=99, stored_count_source="activity_master_count"
    )

    assert served["counts"]["stored"] == before["counts"]["stored"]
    assert served["excluded"] == before["excluded"]
    assert served["digest"] == before["digest"]


def test_a_stored_id_set_attributes_a_left_activity_by_type():
    """The identified path stays the one that names why an activity left."""
    loe = SimpleNamespace(id="L-1", activity_type=ActivityType.LEVEL_OF_EFFORT)
    document = build_completeness_document(
        snapshot_ids=("A-1",),
        output_ids=("A-1",),
        stored_ids=("A-1", "L-1"),
        activities={"A-1": object(), "L-1": loe},
    )

    assert document["counts"]["stored"] == 2
    assert [item["reason_code"] for item in document["excluded"]] == [
        REASON_TYPE_OUT_OF_CPM_NETWORK
    ]
    assert [item["stage"] for item in document["excluded"]] == [
        STAGE_STORED_TO_SNAPSHOT
    ]
    require_explained(document)


# --------------------------------------------------------------------------
# the query adapter: served numbers and the refused read


def snapshot_fixture() -> tuple[SQLiteScheduleInputSnapshotRepository, CalculationContext]:
    connection = sqlite3.connect(":memory:")
    repo = SQLiteScheduleInputSnapshotRepository(connection)
    calendar = CalendarReference("CAL-1", "1")
    source = AuthoritativeScheduleInput(
        snapshot_id="S-STORED",
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=calendar,
        activities=(Activity("A", 2), Activity("B", 3)),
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
        input_snapshot_id="S-STORED",
        tenant_id="T-1",
    )
    repo.save(build_snapshot(source, context, datetime(2026, 9, 30, tzinfo=timezone.utc)))
    return repo, context


def registry() -> CalendarResolverRegistry:
    return CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )


def execute_with(
    provider: AuthoritativeScheduleQueryProvider, context: CalculationContext
) -> dict[str, object]:
    service = AuthoritativeScheduleQueryApplicationService(
        provider,
        RoleBasedAuthorizationPolicy(
            {"viewer": frozenset({Permission.PROJECT_READ})}
        ),
    )
    request = ScheduleQueryRequest(
        "Q-STORED",
        ControlScope("T-1", "P-1", 9),
        "user-1",
        "show schedule",
        kind=ScheduleQueryKind.FACT,
        constraints={"snapshot_id": "S-STORED"},
    )
    auth = AuthorizationContext("T-1", "P-1", "user-1", frozenset({"viewer"}))
    answer = service.execute(request, auth_context=auth, calculation_context=context)
    return dict(answer.data)


def test_served_completeness_names_the_stored_population_when_a_counter_is_wired():
    repo, context = snapshot_fixture()
    calls: list[BackendScope] = []

    def counter(requested_scope: BackendScope) -> tuple[int | None, str]:
        calls.append(requested_scope)
        return (2_100, "activity_master_count")

    provider = AuthoritativeScheduleQueryProvider(
        repo, lambda: registry(), stored_activity_counter=counter
    )

    data = execute_with(provider, context)
    document = data["schedule_completeness"]

    assert calls == [BackendScope("T-1", "P-1", 9)]
    assert document["counts"]["stored"] == 2_100
    assert document["stored_count_source"] == "activity_master_count"
    # The snapshot carried two activities; the stored table claims more, and the
    # document says so instead of letting the smaller number stand unremarked.
    assert document["unnamed_stored_shortfall"] == 2_098
    assert document["consistent"] is False
    # The fourth number — the evaluator's own output — is still what it was.
    assert document["counts"]["output"] == 2
    assert document["activity_count"] == data["activity_count"] == 2


def test_served_completeness_reports_an_unmeasurable_stored_side_as_unmeasured():
    repo, context = snapshot_fixture()
    provider = AuthoritativeScheduleQueryProvider(
        repo,
        lambda: registry(),
        stored_activity_counter=lambda _scope: (None, "repository_without_count"),
    )

    document = execute_with(provider, context)["schedule_completeness"]

    assert document["counts"]["stored"] is None
    assert document["stored_count_source"] == "repository_without_count"
    assert document["unnamed_stored_shortfall"] == 0
    # An unknown stored population is a gap in the evidence, not a shortfall in the
    # calculation: the numbers the evaluator owns still agree.
    assert document["equality"]["snapshot_equals_output"] is True


def test_an_unwired_provider_serves_the_document_unchanged():
    repo, context = snapshot_fixture()
    provider = AuthoritativeScheduleQueryProvider(repo, lambda: registry())

    document = execute_with(provider, context)["schedule_completeness"]

    assert document["counts"]["stored"] is None
    assert document["stored_count_source"] == "not_supplied"


def test_a_broken_counter_degrades_to_an_unmeasured_stored_side():
    repo, context = snapshot_fixture()

    def explode(_scope: BackendScope) -> tuple[int, str]:
        raise RuntimeError("database unavailable")

    provider = AuthoritativeScheduleQueryProvider(
        repo, lambda: registry(), stored_activity_counter=explode
    )

    document = execute_with(provider, context)["schedule_completeness"]

    assert document["counts"]["stored"] is None
    assert document["stored_count_source"] == "stored_count_read_failed"


def test_the_read_is_refused_when_the_calculation_loses_an_activity():
    """The refusal SCH-006 exists for: a short answer must not be servable.

    A real evaluator does not currently drop an activity without a type reason, so
    the shortfall is supplied at the seam where the result is produced. The assertion
    is about the boundary: what it does with a document that names an unexplained id.
    """
    repo, context = snapshot_fixture()
    provider = AuthoritativeScheduleQueryProvider(repo, lambda: registry())
    shortfall = evaluator_document(
        snapshot_ids=("A", "B", "GONE"), output_ids=("A", "B")
    )
    assert [item["reason_code"] for item in shortfall["excluded"]] == [
        REASON_UNEXPLAINED_SHORTFALL
    ]
    stub = SimpleNamespace(
        schedule_completeness=shortfall,
        snapshot_id="S-STORED",
        snapshot_hash="h",
        calculation_run_identity="run-1",
        evaluated_activity_ids=("A", "B"),
    )

    with patch(
        "construction_pm.backend_p0.authoritative_schedule_query.evaluate_schedule_snapshot",
        return_value=stub,
    ):
        with pytest.raises(BackendApplicationError) as refused:
            execute_with(provider, context)

    # The refusal is a served error, not a silent short answer: it carries the code,
    # the size of the hole and the id that fell out of it.
    assert refused.value.code.startswith(REFUSAL_UNEXPLAINED_SHORTFALL)
    assert "GONE" in refused.value.code
    assert refused.value.category is ErrorCategory.VALIDATION
