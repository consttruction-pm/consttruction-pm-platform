"""The Global Change window on a live PostgreSQL server: it works, and the batch is atomic.

The DSN-free tests (``tests/test_global_change_postgres_composition.py``,
``tests/test_migrations_global_change_registers.py``) pin the decisions. This file is the
functional witness the charter asks for -- "شاهد عملکردی واقعی روی هد (UI/HTTP/DB، نه ادعا)"
-- and judges the four things a fake connection cannot:

* migration step 48 really runs on a real server and its DDL is accepted and idempotent;
* a preview/apply round trip writes the register the History surface reads back, visibly
  from a *second* connection, so the rows are server state and not session state;
* the apply batch is all-or-nothing inside the request's own transaction, which is the
  whole reason ``transaction_scope`` exists -- psycopg 3.3 has no ``in_transaction`` to
  ask about, and ``BEGIN IMMEDIATE`` is not portable syntax;
* the specification register keeps its two guarantees in PostgreSQL dialect: a name is
  stored once per tenant however it was typed, and an edit needs the revision it saw.

Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise, exactly like every other
``test_postgres_*_live.py``. Tenant ids are unique per run, so a sibling suite on the same
server cannot be the reason a count looks wrong, and nothing outside these tenants is
written.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    PostgresActivityMasterRepository,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.deployment.migrations import _initialize_global_change_registers
from construction_pm.global_change_api import (
    CONTRACT_VERSION,
    GlobalChangeError,
    GlobalChangeService,
)
from construction_pm.global_change_definition import definition_document_from_request
from construction_pm.global_change_definition_api import GlobalChangeDefinitionService
from construction_pm.global_change_definition_persistence import (
    PostgresGlobalChangeDefinitionStore,
)
from construction_pm.global_change_persistence import (
    PostgresActivityMasterProjectRevisionSource,
    PostgresGlobalChangeStore,
)
from construction_pm.scheduling.activity import ActivityStatus, ActivityType
from construction_pm.scheduling.time_duration import DurationUnit


pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

ACTIVITY_COUNT = 5
ORIGINAL_DURATION = Decimal("4")
REVISION = 7
ACTOR = "planner-live"

# Help v26, printed p. 46: what "Commit Changes" applied has to be traceable to "its
# original state", which is exactly the before/after pair the run entries store.
STATEMENT = {
    "filter": {
        "match": "all",
        "conditions": [{"field": "activity_type", "operator": "equals", "value": "Task Dependent"}],
    },
    "action": {
        "kind": "assign",
        "assignments": [{"field": "duration_value", "operator": "add", "value": "2"}],
    },
}


def connect():
    import psycopg

    return psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"])


class FixedClock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def now(self) -> datetime:
        return self.moment

    def advance(self, delta: timedelta) -> None:
        self.moment = self.moment + delta


def _activity(scope: BackendScope, index: int) -> ActivityMaster:
    return ActivityMaster(
        scope=scope,
        activity_id=f"A-{index:03d}",
        duration_value=ORIGINAL_DURATION,
        duration_unit=DurationUnit.WORKING_DAY,
        actual_start=date(2026, 9, 21),
        record_revision=0,
        expected_finish=date(2026, 9, 30),
        percent_complete=0.0,
        name=f"Global change target {index}",
        activity_type=ActivityType.TASK_DEPENDENT,
        status=ActivityStatus.NOT_STARTED,
    )


def _plan(**overrides) -> dict:
    payload = {
        "contract_version": CONTRACT_VERSION,
        "subject": "activities",
        "filter": dict(STATEMENT["filter"]),
        "action": dict(STATEMENT["action"]),
        "expected_revision": REVISION,
        "preview_limit": 50,
    }
    payload.update(overrides)
    return payload


@contextmanager
def _request(connection):
    """One request boundary, the way ``production_runtime`` runs it.

    The boundary opens the transaction and is the only thing that ends it, so every store
    write inside has to join it as a savepoint. Leaving the block normally commits;
    raising rolls the whole request back -- which is the case two of these tests need.
    """

    with connection.transaction():
        yield connection


def _environment(
    connection, tenant_id: str, project_id: str, *, activities: int = ACTIVITY_COUNT, seed: bool = True
):
    """Create the registers through the migration step, seed one project, and wire the
    family exactly as route composition does -- no DDL in the composed part, because the
    deployment's boot already ran step 48.

    ``seed=False`` is the read-back side: a second connection that attaches to a project
    the first one filled must not try to create those rows again.
    """

    repo = PostgresActivityMasterRepository(connection)
    repo.initialize()
    _initialize_global_change_registers(connection)
    connection.commit()
    scope = BackendScope(tenant_id, project_id, REVISION)
    if seed:
        with _request(connection):
            for index in range(1, activities + 1):
                repo.save(_activity(scope, index), expected_revision=0)
    clock = FixedClock(datetime(2026, 12, 9, 12, 0, 0))
    store = PostgresGlobalChangeStore(connection)
    return type(
        "Env",
        (),
        {
            "connection": connection,
            "activities": repo,
            "store": store,
            "scope": scope,
            "clock": clock,
            "service": GlobalChangeService(
                activities=repo,
                store=store,
                revisions=PostgresActivityMasterProjectRevisionSource(connection),
                clock=clock,
            ),
            "definitions": GlobalChangeDefinitionService(
                store=PostgresGlobalChangeDefinitionStore(connection),
                clock=clock,
                audit_recorder=None,
            ),
        },
    )()


def _tenant() -> str:
    return f"util001-{uuid4().hex[:12]}"


def _durations(env) -> dict[str, Decimal]:
    return {a.activity_id: a.duration_value for a in env.activities.list(env.scope)}


# ---------------------------------------------------------------- the register itself


def test_step_48_runs_on_a_real_server_and_is_idempotent() -> None:
    connection = connect()
    try:
        _environment(connection, _tenant(), "p-registers", activities=1)
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_name LIKE %s",
                ("global_change%",),
            ).fetchall()
        }
        assert {
            "global_change_preview", "global_change_run", "global_change_run_entry",
            "global_change_idempotency", "global_change_project_token",
            "global_change_definition",
        } <= tables, tables
        # Idempotent: a boot onto a converged database re-runs nothing and errors nothing.
        _initialize_global_change_registers(connection)
        connection.commit()
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT indexname FROM pg_indexes WHERE indexname LIKE %s",
                ("global_change%",),
            ).fetchall()
        }
        assert {"global_change_run_order", "global_change_definition_name_uk"} <= indexes, indexes
    finally:
        connection.close()


# ------------------------------------------------- the preview/apply round trip survives


def test_apply_writes_the_history_the_next_connection_can_read() -> None:
    tenant, project = _tenant(), "p-apply"
    connection = connect()
    try:
        env = _environment(connection, tenant, project)
        with _request(connection):
            preview = env.service.preview(
                tenant_id=tenant, project_id=project, actor_id=ACTOR, plan=_plan()
            )
        assert preview["matched_count"] == ACTIVITY_COUNT
        assert preview["affected_count"] == ACTIVITY_COUNT

        with _request(connection):
            run = env.service.apply(
                tenant_id=tenant, project_id=project, actor_id=ACTOR,
                preview_token=str(preview["preview_token"]),
            )
        assert run["status"] == "applied"
        assert run["affected_count"] == ACTIVITY_COUNT
        expected_ids = set(_durations(env))
    finally:
        connection.close()

    # A different connection: the run, the entries and the changed durations are all
    # server state, which is what the deployed History window reads.
    verifier = connect()
    try:
        other = _environment(verifier, tenant, project, seed=False)
        runs = other.service.list_runs(tenant_id=tenant, project_id=project)
        assert [entry["run_id"] for entry in runs] == [run["run_id"]]
        detail = other.service.read_run(
            tenant_id=tenant, project_id=project, run_id=str(run["run_id"])
        )
        assert len(detail["entries"]) == ACTIVITY_COUNT
        first = detail["entries"][0]
        assert first["before"]["duration_value"] == "4"
        assert first["after"]["duration_value"] == "6"
        assert first["new_record_revision"] == first["previous_record_revision"] + 1
        assert _durations(other) == {
            activity_id: Decimal("6") for activity_id in expected_ids
        }
        assert detail["plan"]["action"]["assignments"][0]["field"] == "duration_value"
    finally:
        verifier.close()


def test_a_refused_request_boundary_leaves_no_run_and_no_change() -> None:
    """The guarantee ``transaction_scope`` exists to keep on PostgreSQL.

    The store must not commit its own work: if it did, a request that failed after
    ``apply`` -- an audit write, a later statement, a client disconnect -- would leave a
    committed half-batch the operator never saw a preview of.
    """

    class _BoundaryRefused(RuntimeError):
        pass

    tenant, project = _tenant(), "p-rollback"
    connection = connect()
    try:
        env = _environment(connection, tenant, project)
        expected_ids = set(_durations(env))
        with pytest.raises(_BoundaryRefused):
            with _request(connection):
                preview = env.service.preview(
                    tenant_id=tenant, project_id=project, actor_id=ACTOR, plan=_plan()
                )
                env.service.apply(
                    tenant_id=tenant, project_id=project, actor_id=ACTOR,
                    preview_token=str(preview["preview_token"]),
                )
                raise _BoundaryRefused("the request failed after the batch")
    finally:
        connection.close()

    verifier = connect()
    try:
        other = _environment(verifier, tenant, project, seed=False)
        assert other.service.list_runs(tenant_id=tenant, project_id=project) == []
        assert set(_durations(other)) == expected_ids
        assert all(value == ORIGINAL_DURATION for value in _durations(other).values())
    finally:
        verifier.close()


def test_a_batch_that_cannot_be_recorded_is_not_applied_in_part() -> None:
    """Same guarantee from the other side: the activities are saved first, so a failure
    while writing the run has to undo those saves rather than leave rows whose change no
    History entry explains."""

    tenant, project = _tenant(), "p-partial"
    connection = connect()
    try:
        env = _environment(connection, tenant, project)
        with _request(connection):
            preview = env.service.preview(
                tenant_id=tenant, project_id=project, actor_id=ACTOR, plan=_plan()
            )

        def _unavailable(run):
            raise RuntimeError("register unavailable")

        env.store.save_run = _unavailable  # type: ignore[method-assign]
        with pytest.raises(GlobalChangeError) as refusal:
            with _request(connection):
                env.service.apply(
                    tenant_id=tenant, project_id=project, actor_id=ACTOR,
                    preview_token=str(preview["preview_token"]),
                )
        assert refusal.value.code == "GLOBAL_CHANGE_APPLY_FAILED"
        assert refusal.value.status == 500
    finally:
        connection.close()

    verifier = connect()
    try:
        other = _environment(verifier, tenant, project, seed=False)
        assert all(value == ORIGINAL_DURATION for value in _durations(other).values())
        assert other.service.list_runs(tenant_id=tenant, project_id=project) == []
    finally:
        verifier.close()


# ------------------------------------------------------------- replays, staleness, expiry


def test_the_same_idempotency_key_replays_the_first_run() -> None:
    """Commit Changes is one action; a client retry must not add the duration twice."""

    tenant, project = _tenant(), "p-idempotent"
    key = f"idem-{uuid4().hex[:8]}"
    connection = connect()
    try:
        env = _environment(connection, tenant, project)
        with _request(connection):
            preview = env.service.preview(
                tenant_id=tenant, project_id=project, actor_id=ACTOR, plan=_plan()
            )
            first = env.service.apply(
                tenant_id=tenant, project_id=project, actor_id=ACTOR,
                preview_token=str(preview["preview_token"]), idempotency_key=key,
            )
        with _request(connection):
            replay = env.service.apply(
                tenant_id=tenant, project_id=project, actor_id=ACTOR,
                preview_token=str(preview["preview_token"]), idempotency_key=key,
            )
        assert replay["replayed"] is True
        assert replay["run_id"] == first["run_id"]
        assert len(env.service.list_runs(tenant_id=tenant, project_id=project)) == 1
        assert all(value == Decimal("6") for value in _durations(env).values())
    finally:
        connection.close()


def test_a_spent_token_a_moved_row_and_an_expired_window_are_all_refused() -> None:
    tenant, project = _tenant(), "p-refusals"
    connection = connect()
    try:
        env = _environment(connection, tenant, project)
        with _request(connection):
            preview = env.service.preview(
                tenant_id=tenant, project_id=project, actor_id=ACTOR, plan=_plan()
            )
            env.service.apply(
                tenant_id=tenant, project_id=project, actor_id=ACTOR,
                preview_token=str(preview["preview_token"]),
            )

        # Same token, no idempotency key: committing one preview twice is refused.
        with pytest.raises(GlobalChangeError) as spent:
            with _request(connection):
                env.service.apply(
                    tenant_id=tenant, project_id=project, actor_id=ACTOR,
                    preview_token=str(preview["preview_token"]),
                )
        assert spent.value.code == "GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED"

        # A row edited after the preview: apply refuses rather than writing a value the
        # operator never saw in the Global Change Report.
        with _request(connection):
            second = env.service.preview(
                tenant_id=tenant, project_id=project, actor_id=ACTOR, plan=_plan()
            )
        target = next(a for a in env.activities.list(env.scope) if a.activity_id == "A-003")
        with _request(connection):
            env.activities.save(
                replace(target, duration_value=Decimal("11")),
                expected_revision=target.record_revision,
            )
        with pytest.raises(GlobalChangeError) as moved:
            with _request(connection):
                env.service.apply(
                    tenant_id=tenant, project_id=project, actor_id=ACTOR,
                    preview_token=str(second["preview_token"]),
                )
        assert moved.value.code == "GLOBAL_CHANGE_PREVIEW_STALE"

        # The window is time-bound: 15 minutes after it was taken, it cannot be spent.
        with _request(connection):
            third = env.service.preview(
                tenant_id=tenant, project_id=project, actor_id=ACTOR, plan=_plan()
            )
        env.clock.advance(timedelta(hours=2))
        with pytest.raises(GlobalChangeError) as expired:
            with _request(connection):
                env.service.apply(
                    tenant_id=tenant, project_id=project, actor_id=ACTOR,
                    preview_token=str(third["preview_token"]),
                )
        assert expired.value.code == "GLOBAL_CHANGE_PREVIEW_EXPIRED"
    finally:
        connection.close()


# -------------------------------------------------------------------- tenant separation


def test_one_tenant_cannot_see_or_spend_another_s_run() -> None:
    tenant_a, tenant_b, project = _tenant(), _tenant(), "p-shared-name"
    connection = connect()
    try:
        env_a = _environment(connection, tenant_a, project)
        env_b = _environment(connection, tenant_b, project)
        with _request(connection):
            preview = env_a.service.preview(
                tenant_id=tenant_a, project_id=project, actor_id=ACTOR, plan=_plan()
            )
            run = env_a.service.apply(
                tenant_id=tenant_a, project_id=project, actor_id=ACTOR,
                preview_token=str(preview["preview_token"]),
            )

        assert env_b.service.list_runs(tenant_id=tenant_b, project_id=project) == []
        with pytest.raises(GlobalChangeError) as unread:
            env_b.service.read_run(
                tenant_id=tenant_b, project_id=project, run_id=str(run["run_id"])
            )
        assert unread.value.code == "GLOBAL_CHANGE_RUN_NOT_FOUND"
        # The other tenant's rows are untouched, and its window cannot borrow the token.
        assert all(value == ORIGINAL_DURATION for value in _durations(env_b).values())
        with pytest.raises(GlobalChangeError) as foreign:
            env_b.service.apply(
                tenant_id=tenant_b, project_id=project, actor_id=ACTOR,
                preview_token=str(preview["preview_token"]),
            )
        assert foreign.value.code == "GLOBAL_CHANGE_PREVIEW_UNKNOWN"
    finally:
        connection.close()


# ------------------------------------------------------- the stored specification


def test_the_specification_register_round_trips_in_postgres_terms() -> None:
    tenant = _tenant()
    connection = connect()
    try:
        env = _environment(connection, tenant, "p-definitions", activities=1)
        document = {"name": "Delay sweep", "statements": [dict(STATEMENT)]}
        with _request(connection):
            created = env.definitions.save_definition(
                tenant_id=tenant, actor_id=ACTOR, document=document
            )
        assert created["revision"] == 1
        definition_id = str(created["definition_id"])

        listed = env.definitions.list_definitions(tenant_id=tenant, actor_id=ACTOR)
        assert [row["definition_id"] for row in listed["definitions"]] == [definition_id]

        # "Multiple instances of global change specifications are not stored" (printed
        # p. 45), in a dialect where ``COLLATE NOCASE`` does not exist: the refusal comes
        # from ``lower(name)``, so retyping the case is still the same name.
        with pytest.raises(GlobalChangeError) as clash:
            with _request(connection):
                env.definitions.save_definition(
                    tenant_id=tenant,
                    actor_id=ACTOR,
                    document={"name": "delay SWEEP", "statements": [dict(STATEMENT)]},
                )
        assert clash.value.code == "GLOBAL_CHANGE_DEFINITION_NAME_TAKEN"

        # An edit needs the revision it read.
        with _request(connection):
            edited = env.definitions.update_definition(
                tenant_id=tenant,
                actor_id=ACTOR,
                definition_id=definition_id,
                expected_revision=1,
                document=document,
            )
        assert edited["revision"] == 2
        with pytest.raises(GlobalChangeError) as stale_edit:
            with _request(connection):
                env.definitions.update_definition(
                    tenant_id=tenant,
                    actor_id=ACTOR,
                    definition_id=definition_id,
                    expected_revision=1,
                    document=document,
                )
        assert stale_edit.value.code == "GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT"
        assert env.definitions.open_definition(
            tenant_id=tenant, actor_id=ACTOR, definition_id=definition_id
        )["revision"] == 2

        with _request(connection):
            env.definitions.delete_definition(
                tenant_id=tenant,
                actor_id=ACTOR,
                definition_id=definition_id,
                expected_revision=2,
            )
        assert env.definitions.list_definitions(tenant_id=tenant, actor_id=ACTOR)["definitions"] == []
        # The name is free again, which is what a deleted row means for the register.
        with _request(connection):
            again = env.definitions.save_definition(
                tenant_id=tenant, actor_id=ACTOR, document=document
            )
        assert again["name"] == "Delay sweep"
    finally:
        connection.close()
