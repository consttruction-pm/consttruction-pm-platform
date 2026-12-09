"""The Leveling Log register on a live PostgreSQL server: one immutable row per run.

``tests/test_leveling_log_postgres_composition.py`` and
``tests/test_migrations_leveling_log_registers.py`` pin the decisions offline (which
repository may mount the register, that composition issues no DDL, that step 50 is
schema-only). This file is the functional witness the charter asks for -- «شاهد عملکردی
واقعی روی هد (UI/HTTP/DB، نه ادعا)» -- and judges what a fake connection cannot:

* migration step 50 really runs on a real server and its DDL is accepted and idempotent;
* a logged run is server state: committed through one connection, readable through
  another, by log id and by run identity, with the document's clauses back intact;
* the durability rules hold in PostgreSQL dialect: a resubmitted identical run replays
  instead of doubling the register, two documents for one run are a conflict, a reused log
  id is refused, and the history pages newest-first with the verdict filter applied;
* nothing half-lands. A refused insert leaves no row, and a request whose boundary is
  rolled back leaves neither the row it wrote nor the conflict it resolved.

Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise, exactly like every other
``test_postgres_*_live.py``. Tenant and project ids are unique per run and every count is
scoped by tenant, so a sibling suite on the same server cannot be the reason a number
looks wrong, and nothing outside these tenants is written.
"""

from __future__ import annotations

import hashlib
import os
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from construction_pm.deployment.migrations import _initialize_leveling_log_register
from construction_pm.leveling_log import (
    LevelingLogError,
    RunIdentity,
    leveling_log_from_run,
)
from construction_pm.leveling_log_persistence import (
    LIST_LIMIT_MAX,
    PostgresLevelingLogStore,
)
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.resource_leveling import (
    BackwardLevelingActivity,
    LevelingActivity,
    OverAllocation,
    ResourceCapacity,
    ResourceDemand,
    ResourceLevelingOptions,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

SNAPSHOT_HASH = "a" * 64
BASE_TIME = datetime(2026, 12, 9, 6, 0, 0, tzinfo=timezone.utc)


def connect():
    import psycopg

    return psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"])


@contextmanager
def _request(connection):
    """One request boundary, the way ``production_runtime`` runs it.

    The deployment opens a transaction per request and is the only committer, so the
    store's ``transaction_scope`` lands inside it as a savepoint. Emulating the boundary is
    what makes the savepoint behavior a witness rather than an assertion.
    """

    with connection.transaction():
        yield connection


def _leveling_input(*, with_capacity: bool = True) -> SchedulerLevelingInput:
    rows = (
        LevelingActivity(
            activity_id="A",
            start=date(2026, 10, 19),
            finish=date(2026, 10, 19),
            total_float=4,
            resource_demands=(ResourceDemand("R-1", date(2026, 10, 19), Decimal("8")),),
        ),
        LevelingActivity(
            activity_id="B",
            start=date(2026, 10, 19),
            finish=date(2026, 10, 19),
            total_float=0,
            resource_demands=(ResourceDemand("R-1", date(2026, 10, 19), Decimal("8")),),
        ),
    )
    return SchedulerLevelingInput(
        forward_activities=rows,
        backward_activities=tuple(
            BackwardLevelingActivity(
                activity_id=row.activity_id,
                early_start=row.start,
                early_finish=row.finish,
                late_start=row.start,
                late_finish=row.finish,
                resource_demands=row.resource_demands,
                total_float=row.total_float,
            )
            for row in rows
        ),
        capacities=(
            (ResourceCapacity("R-1", date(2026, 10, 19), Decimal("8"), "RC-1", "v1", "b" * 64),)
            if with_capacity
            else ()
        ),
        options=ResourceLevelingOptions(level_all_resources=True),
    )


def _conflict(excess: str = "8") -> OverAllocation:
    value = Decimal(excess)
    return OverAllocation(
        "R-1", date(2026, 10, 19), Decimal("8") + value, Decimal("8"), Decimal("8"), value
    )


def _log_id(hex_digit: str) -> str:
    """A log id is 16 hex characters, exactly as the service derives one."""

    return "ll-" + hex_digit * 16


def _log(run_hex: str, **overrides):
    kwargs = {
        "log_id": _log_id(run_hex),
        "run": RunIdentity(
            snapshot_id=f"S-{run_hex}",
            snapshot_hash=SNAPSHOT_HASH,
            calculation_identity=f"calc-{run_hex}",
            calculation_run_identity=run_hex * 16,
            project_revision=7,
            mode="DATE_BASED",
        ),
        "leveling_input": _leveling_input(),
        "conflicts_before": (_conflict(),),
    }
    kwargs.update(overrides)
    return leveling_log_from_run(**kwargs)


def _scope() -> tuple[str, str]:
    return f"sch005-{uuid4().hex[:10]}", f"project-{uuid4().hex[:6]}"


class _Environment:
    """One tenant+project with the register created the way the deployment creates it."""

    def __init__(self, connection, tenant_id: str, project_id: str) -> None:
        self.connection = connection
        self.tenant_id = tenant_id
        self.project_id = project_id
        self.store = PostgresLevelingLogStore(connection)

    def insert(self, log, *, actor: str = "u-1", at: datetime = BASE_TIME):
        with _request(self.connection):
            result = self.store.insert(
                log,
                tenant_id=self.tenant_id,
                project_id=self.project_id,
                actor_user_id=actor,
                now=at,
            )
        self.connection.commit()
        return result


def _environment(connection=None):
    owned = connection is None
    connection = connection or connect()
    tenant_id, project_id = _scope()
    _initialize_leveling_log_register(connection)
    connection.commit()
    return _Environment(connection, tenant_id, project_id), owned


def _rows(connection, sql: str, params=()):
    return connection.execute(sql, params).fetchall()


def _count(connection, *, tenant_id: str, run_identity: str | None = None, log_id: str | None = None) -> int:
    """Rows the register holds inside one tenant for one run or one log id.

    Both halves matter. The register outlives the run and sibling suites reuse these fixed
    ids, so a count taken on ``log_id`` alone would blame a leftover row on the behavior
    under test -- which is precisely the isolation the witness has to prove, not assume.
    """

    sql = "SELECT count(*) FROM leveling_logs WHERE tenant_id = %s"
    args: list[object] = [tenant_id]
    if run_identity is not None:
        sql += " AND calculation_run_identity = %s"
        args.append(run_identity)
    if log_id is not None:
        sql += " AND log_id = %s"
        args.append(log_id)
    return int(str(connection.execute(sql, tuple(args)).fetchone()[0]))


def _columns(connection) -> dict[str, str]:
    return {
        str(row[0]): str(row[1])
        for row in _rows(
            connection,
            "SELECT column_name, data_type FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND table_name = 'leveling_logs'",
        )
    }


# ------------------------------------------------------------------ the register


def test_step_50_lands_the_register_on_a_real_server_and_is_idempotent() -> None:
    connection = connect()
    try:
        _initialize_leveling_log_register(connection)
        connection.commit()
        _initialize_leveling_log_register(connection)  # a restart, not a rebuild
        connection.commit()

        tables = {
            str(row[0])
            for row in _rows(
                connection,
                "SELECT table_name FROM information_schema.tables"
                " WHERE table_schema = current_schema() AND table_name = 'leveling_logs'",
            )
        }
        assert tables == {"leveling_logs"}
        indexes = {
            str(row[0])
            for row in _rows(
                connection,
                "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
                " AND tablename = 'leveling_logs'",
            )
        }
        # ``ix_leveling_logs_run`` is the constraint the replay rule depends on, not a
        # convenience: without it two rows could claim one calculation.
        assert {
            "ix_leveling_logs_run",
            "ix_leveling_logs_recent",
            "ix_leveling_logs_verdict",
            "leveling_logs_pkey",
        } <= indexes, indexes

        columns = _columns(connection)
        assert columns["project_revision"] == "bigint", columns["project_revision"]
        assert columns["document_json"] == "text"
        assert columns["calculation_run_identity"] == "text"
        # Every clause the register filters or orders by is NOT NULL, so an index scan can
        # never silently skip a row that simply forgot to say.
        nullable = {
            str(row[0])
            for row in _rows(
                connection,
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema() AND table_name = 'leveling_logs'"
                " AND is_nullable = 'YES'",
            )
        }
        assert nullable == set(), nullable
    finally:
        connection.close()


# ------------------------------------------------------------------ durability


def test_a_logged_run_is_server_state_visible_from_a_second_connection() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    try:
        log = _log("1")
        stored, created = environment.insert(log)
        assert created is True

        reader = connect()
        try:
            other = PostgresLevelingLogStore(reader)
            fetched, logged_at = other.get(
                tenant_id=environment.tenant_id, project_id=environment.project_id, log_id=log.log_id
            )
            # The stamp the register recorded is the read's second element. ``LevelingLog``
            # keeps the caller's own ``logged_at`` field, which ``leveling_log_from_run``
            # leaves unset here, so the column -- not the document -- is what says when the
            # run was recorded. Asserting it through the document would pin the wrong half.
            assert logged_at == BASE_TIME.isoformat()
            assert fetched.canonical() == log.canonical()
            by_run = other.find_by_run(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                calculation_run_identity=log.run.calculation_run_identity,
            )
            assert by_run is not None and by_run[0].log_id == log.log_id
            # The clauses P6's log is for (Ch.6, index 301-302): what the run saw, what it
            # moved, what it could not resolve.
            assert fetched.run.snapshot_id == "S-1"
            assert fetched.run.project_revision == 7
            assert fetched.run.mode == "DATE_BASED"
            assert fetched.feasibility.verdict == "feasible"
            assert fetched.feasibility.conflict_count == 1
            assert len(fetched.conflicts) == 1
            assert str(fetched.conflicts[0].excess) == "8"
            row = _rows(
                reader,
                "SELECT logged_by, canonical_sha256, verdict, conflict_count FROM leveling_logs"
                " WHERE tenant_id = %s AND log_id = %s",
                (environment.tenant_id, log.log_id),
            )[0]
            assert str(row[0]) == "u-1"
            assert str(row[1]) == hashlib.sha256(log.canonical().encode("utf-8")).hexdigest()
            assert str(row[2]) == "feasible"
            assert int(str(row[3])) == 1
            # Scope lives in the columns, never inside the portable document.
            import json

            assert "tenant_id" not in json.loads(
                str(
                    _rows(
                        reader,
                        "SELECT document_json FROM leveling_logs WHERE tenant_id = %s AND log_id = %s",
                        (environment.tenant_id, log.log_id),
                    )[0][0]
                )
            )
        finally:
            reader.close()
    finally:
        connection.close()


# ------------------------------------------------------------------ the run rules


def test_a_resubmitted_identical_run_replays_and_costs_no_second_row() -> None:
    connection = connect()
    environment, _owned = _environment(connection)
    log = _log("2")
    try:
        first, created = environment.insert(log, at=BASE_TIME)
        later, replayed = environment.insert(_log("2"), at=BASE_TIME + timedelta(minutes=5))

        assert created is True and replayed is False
        assert later.log_id == first.log_id
        # The stored row wins over the retry, including its timestamp: the register records
        # the run that happened, not the request that re-evaluated it five minutes later.
        kept, stamp = environment.store.find_by_run(
            tenant_id=environment.tenant_id,
            project_id=environment.project_id,
            calculation_run_identity=log.run.calculation_run_identity,
        )
        assert stamp == BASE_TIME.isoformat(), stamp
        assert kept is not None and kept.canonical() == log.canonical()
        assert _rows(
            connection,
            "SELECT logged_by FROM leveling_logs WHERE tenant_id = %s AND log_id = %s",
            (environment.tenant_id, log.log_id),
        )[0][0] == "u-1"
        assert _count(
            connection, tenant_id=environment.tenant_id, run_identity=log.run.calculation_run_identity
        ) == 1
        assert _count(connection, tenant_id=environment.tenant_id, log_id=log.log_id) == 1
    finally:
        connection.close()


def test_two_documents_for_one_run_are_a_conflict_and_the_request_stays_usable() -> None:
    """Same run identity, different content: two code paths disagreeing about one result.

    The register refuses rather than keeping both, and the refusal is a savepoint inside
    the request, so the window can still read the row that is there.
    """

    connection = connect()
    environment, _owned = _environment(connection)
    original = _log("3")
    competing = _log("3", log_id=_log_id("d"), conflicts_before=(_conflict("4"),))
    assert competing.log_id != original.log_id
    assert original.canonical() != competing.canonical()
    try:
        environment.insert(original)
        with _request(connection):
            with pytest.raises(LevelingLogError) as refused:
                environment.store.insert(
                    competing,
                    tenant_id=environment.tenant_id,
                    project_id=environment.project_id,
                    actor_user_id="u-2",
                    now=BASE_TIME + timedelta(minutes=1),
                )
            assert refused.value.code == "LEVELING_LOG_RUN_CONFLICT"
            assert refused.value.status == 409
            # Still usable after the savepoint rolled back -- this is what
            # ``transaction_scope`` exists to give PostgreSQL.
            kept, _at = environment.store.get(
                tenant_id=environment.tenant_id, project_id=environment.project_id, log_id=original.log_id
            )
        connection.commit()

        assert kept.canonical() == original.canonical()
        assert _count(connection, tenant_id=environment.tenant_id, log_id=competing.log_id) == 0
        assert _count(
            connection, tenant_id=environment.tenant_id, run_identity=competing.run.calculation_run_identity
        ) == 1
    finally:
        connection.close()


def test_a_reused_log_id_for_another_run_is_refused() -> None:
    """The primary key is (tenant, project, log_id); a second run cannot take a name that
    already records one calculation."""

    connection = connect()
    environment, _owned = _environment(connection)
    taken = _log("4")
    squatter = _log("5", log_id=taken.log_id)
    try:
        environment.insert(taken)
        with pytest.raises(LevelingLogError) as refused:
            environment.insert(squatter)
        assert refused.value.code == "LEVELING_LOG_ID_TAKEN"
        assert refused.value.status == 409
        assert _count(connection, tenant_id=environment.tenant_id, log_id=taken.log_id) == 1
        assert _count(
            connection, tenant_id=environment.tenant_id, run_identity=squatter.run.calculation_run_identity
        ) == 0
    finally:
        connection.close()


# ------------------------------------------------------------------ the history


def test_the_history_is_newest_first_and_the_verdict_filter_narrows_it() -> None:
    """Ch.6's log file is read as a history: the latest run on top, and a run that failed
    leveling findable among the ones that did not."""

    connection = connect()
    environment, _owned = _environment(connection)
    feasible = _log("6")
    over = _log("7", residual_over_allocations=(_conflict("4"),))
    second = _log("8")
    try:
        environment.insert(feasible, at=BASE_TIME)
        environment.insert(over, at=BASE_TIME + timedelta(minutes=1))
        environment.insert(second, at=BASE_TIME + timedelta(minutes=2))

        assert over.feasibility.verdict == "over-allocated"
        listed = environment.store.list_logs(
            tenant_id=environment.tenant_id, project_id=environment.project_id
        )
        assert [log.log_id for log, _at in listed] == [second.log_id, over.log_id, feasible.log_id]
        assert [stamp for _log_, stamp in listed] == [
            (BASE_TIME + timedelta(minutes=2)).isoformat(),
            (BASE_TIME + timedelta(minutes=1)).isoformat(),
            BASE_TIME.isoformat(),
        ]
        assert [log.feasibility.verdict for log, _at in listed] == [
            "feasible",
            "over-allocated",
            "feasible",
        ]

        filtered = environment.store.list_logs(
            tenant_id=environment.tenant_id,
            project_id=environment.project_id,
            verdict="over-allocated",
            limit=10,
        )
        assert [log.log_id for log, _at in filtered] == [over.log_id]
        assert filtered[0][0].feasibility.residual_over_allocations

        # A page boundary is honoured in the dialect, not just in Python: PostgreSQL needs
        # LIMIT in the SQL or the whole register arrives for a two-row window.
        paged = environment.store.list_logs(
            tenant_id=environment.tenant_id, project_id=environment.project_id, limit=2
        )
        assert [log.log_id for log, _at in paged] == [second.log_id, over.log_id]

        for bad in (0, LIST_LIMIT_MAX + 1, "10"):
            with pytest.raises(LevelingLogError) as refused:
                environment.store.list_logs(
                    tenant_id=environment.tenant_id,
                    project_id=environment.project_id,
                    limit=bad,  # type: ignore[arg-type]
                )
            assert refused.value.code == "LEVELING_LOG_LIMIT"
    finally:
        connection.close()


# ------------------------------------------------------------------ the boundary


def test_a_refused_request_boundary_leaves_no_log() -> None:
    """The register is the record of a run that happened. A request that gave up must not
    leave a row behind that says otherwise."""

    connection = connect()
    environment, _owned = _environment(connection)
    log = _log("9")
    try:
        with _request(connection):
            environment.store.insert(
                log,
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                actor_user_id="u-1",
                now=BASE_TIME,
            )
            raise RuntimeError("the window gave up before the boundary committed")
    except RuntimeError:
        connection.rollback()

    assert _count(connection, tenant_id=environment.tenant_id, log_id=log.log_id) == 0
    assert (
        environment.store.find_by_run(
            tenant_id=environment.tenant_id,
            project_id=environment.project_id,
            calculation_run_identity=log.run.calculation_run_identity,
        )
        is None
    )


def test_a_row_written_alongside_the_schedule_write_is_atomic_with_it() -> None:
    """One request writes the leveled schedule and its log; the log cannot survive the
    schedule it describes.

    This is the reason ``_transaction`` joins the caller's transaction instead of issuing
    its own ``BEGIN``: on PostgreSQL an independent write would commit on its own terms.
    """

    connection = connect()
    environment, _owned = _environment(connection)
    log = _log("a")
    try:
        with _request(connection):
            environment.store.insert(
                log,
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                actor_user_id="u-1",
                now=BASE_TIME,
            )
            # Same boundary, second statement: the row is already readable inside it.
            inside = environment.store.find_by_run(
                tenant_id=environment.tenant_id,
                project_id=environment.project_id,
                calculation_run_identity=log.run.calculation_run_identity,
            )
            assert inside is not None
        connection.commit()
        assert _count(connection, tenant_id=environment.tenant_id, log_id=log.log_id) == 1

        # A second run in the same boundary is refused mid-flight; the boundary rolls back
        # to its savepoint and the committed log is untouched, which is the whole point of
        # joining the request rather than issuing an independent ``BEGIN``.
        competing = _log("c", conflicts_before=(_conflict("2"),))
        with pytest.raises(RuntimeError):
            with _request(connection):
                environment.store.insert(
                    competing,
                    tenant_id=environment.tenant_id,
                    project_id=environment.project_id,
                    actor_user_id="u-1",
                    now=BASE_TIME + timedelta(minutes=3),
                )
                raise RuntimeError("the schedule write behind the log failed")
        connection.rollback()
        # The log write went with the failed half of the request instead of committing on
        # its own terms, and the run that was already recorded is untouched.
        assert _count(connection, tenant_id=environment.tenant_id, log_id=competing.log_id) == 0
        assert _count(connection, tenant_id=environment.tenant_id, log_id=log.log_id) == 1
    finally:
        connection.close()


# ------------------------------------------------------------------ isolation


def test_two_tenants_record_the_same_run_without_seeing_each_other() -> None:
    """Identical ids in another tenant must not answer this tenant's reads, and the register
    must not merge them."""

    connection = connect()
    environment, _owned = _environment(connection)
    other_tenant, other_project = _scope()
    _initialize_leveling_log_register(connection)
    connection.commit()
    log = _log("b")
    try:
        environment.insert(log)
        other = PostgresLevelingLogStore(connection)
        with _request(connection):
            other.insert(
                log,
                tenant_id=other_tenant,
                project_id=other_project,
                actor_user_id="u-9",
                now=BASE_TIME + timedelta(minutes=1),
            )
        connection.commit()

        mine, _stamp = environment.store.get(
            tenant_id=environment.tenant_id, project_id=environment.project_id, log_id=log.log_id
        )
        theirs, _other_stamp = other.get(
            tenant_id=other_tenant, project_id=other_project, log_id=log.log_id
        )
        assert mine.run.calculation_run_identity == theirs.run.calculation_run_identity
        assert (
            _rows(
                connection,
                "SELECT logged_by FROM leveling_logs WHERE tenant_id = %s AND log_id = %s",
                (environment.tenant_id, log.log_id),
            )[0][0]
            == "u-1"
        )
        assert (
            _rows(
                connection,
                "SELECT logged_by FROM leveling_logs WHERE tenant_id = %s AND log_id = %s",
                (other_tenant, log.log_id),
            )[0][0]
            == "u-9"
        )

        # A stranger tenant, same project id: the row does not exist there.
        stranger, _strange_project = _scope()
        with pytest.raises(LevelingLogError) as foreign:
            other.get(tenant_id=stranger, project_id=other_project, log_id=log.log_id)
        assert foreign.value.code == "LEVELING_LOG_NOT_FOUND"
        assert foreign.value.status == 404
        assert other.find_by_run(
            tenant_id=stranger,
            project_id=other_project,
            calculation_run_identity=log.run.calculation_run_identity,
        ) is None
        assert environment.store.list_logs(tenant_id=stranger, project_id=other_project) == ()
    finally:
        connection.close()


def test_an_unscoped_read_is_refused_before_the_database_is_asked() -> None:
    """No tenant or no project is not "everything": the register has no global view, so a
    missing scope is an authorization-shaped error rather than a cross-tenant scan."""

    connection = connect()
    environment, _owned = _environment(connection)
    statements: list[str] = []

    class _Spy:
        """Wraps the connection so the test can see whether any SQL was issued."""

        def __init__(self, inner) -> None:
            self.inner = inner

        def execute(self, sql, params=()):
            statements.append(sql)
            return self.inner.execute(sql, params)

    subject = PostgresLevelingLogStore(_Spy(connection))
    try:
        for kwargs in (
            {"tenant_id": "", "project_id": environment.project_id},
            {"tenant_id": environment.tenant_id, "project_id": ""},
        ):
            with pytest.raises(LevelingLogError) as refused:
                subject.get(log_id="ll-nope", **kwargs)
            assert refused.value.code == "LEVELING_LOG_SCOPE_REQUIRED"
            assert refused.value.status == 403
            with pytest.raises(LevelingLogError) as refused:
                subject.list_logs(**kwargs)
            assert refused.value.code == "LEVELING_LOG_SCOPE_REQUIRED"
            with pytest.raises(LevelingLogError) as refused:
                subject.find_by_run(calculation_run_identity="x" * 16, **kwargs)
            assert refused.value.code == "LEVELING_LOG_SCOPE_REQUIRED"
        # Rejected as a scope problem before a statement was ever sent: no cross-tenant
        # scan, not even one that would return nothing.
        assert statements == [], statements
    finally:
        connection.close()
