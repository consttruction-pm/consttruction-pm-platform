"""The tracking-layout and leveling-log registers mount on the PostgreSQL deployment.

Both families are documented, stored features whose deployed surface was absent, and the
absence was measured rather than inferred: ``_build_tracking_layout_routes`` and
``_build_leveling_log_service`` returned ``None`` for any connection that was not a
``sqlite3.Connection``, so a Postgres-backed deployment never mounted the layout routes
and ran the leveling provider with no recorder.

Help v26 treats both as persisted, not session-local. G57535-02 ch.8 "Tracking Projects"
lists "Save a tracking layout", "Open a tracking layout", "Share a layout with other
users", "Export a tracking layout", "Import a tracking layout" and "Delete a tracking
layout" as procedures (printed pp. 2-3), and the clauses TRK-002 audits -- top and bottom
window visibility, left columns, filter, group/sort, timescale (printed pp. 3-8) -- are
properties of the document those procedures save. G57535-02 ch.6 makes the leveling log
the recorded output of a run ("record your leveling results in a log file", index 301).
A window that answers 404 on the deployment is a documented capability missing.

These tests need no database. They pin:

* one engine decision for all four document registers, so a layout register cannot mount
  on a deployment where the change register cannot;
* that mounting on the deployment creates **no table** at composition time -- boot stays
  DDL-free and the request connection is not bound yet, so the relations arrive through
  migration steps 49 and 50;
* that each PostgreSQL store joins the request transaction instead of issuing SQLite's
  ``BEGIN IMMEDIATE``, while the SQLite store's behavior is unchanged down to the
  statement it emits;
* that the two engines expose the same store surface, so the service cannot reach a
  method only one of them implements;
* that the PostgreSQL DDL is portable -- statement by statement, ``%s``-bound, with no
  ``PRAGMA``, no ``COLLATE NOCASE`` and no ``executescript``.

The functional half of the witness (save/open/share/copy/revisions/import/export/delete,
replay, staleness, tenant isolation, immutability, cross-connection durability) runs
against a live PostgreSQL in ``tests/integration/test_postgres_tracking_layout_live.py``
and ``tests/integration/test_postgres_leveling_log_live.py``.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import nullcontext
from datetime import datetime, timezone

from construction_pm.activity_master_repository import PostgresActivityMasterRepository
from construction_pm.leveling_log_persistence import (
    PostgresLevelingLogStore,
    SQLiteLevelingLogStore,
)
from construction_pm.tracking_layout import layout_from_payload
from construction_pm.tracking_layout_persistence import (
    PostgresTrackingLayoutStore,
    SQLiteTrackingLayoutStore,
)
from construction_pm.http.production_composition import (
    _build_leveling_log_service,
    _build_tracking_layout_routes,
    _global_change_backend,
    _register_backend,
)

NOW = datetime(2026, 12, 9, 9, 0, 0, tzinfo=timezone.utc)


class _FakeResult:
    def __init__(self, rows=(), rowcount: int = 1) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _FakeRequestConnection:
    """Stands in for ``deployment.production_runtime.RequestConnection``.

    The real class is a ``ContextVar`` proxy: it exposes ``execute`` and delegates
    everything else -- ``transaction``, ``commit``, ``rollback`` -- to the pooled psycopg
    connection. It is not a ``sqlite3.Connection`` and psycopg 3.3 gives it no
    ``in_transaction``, which is what ``register_transaction.transaction_scope`` exists to
    handle.
    """

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.transactions_opened = 0
        self.commits = 0
        self.rollbacks = 0

    def execute(self, sql: str, params=()) -> _FakeResult:
        self.statements.append(sql)
        return _FakeResult()

    def transaction(self):
        self.transactions_opened += 1
        return nullcontext()

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def joined(self) -> str:
        return " ".join(" ".join(s.split()) for s in self.statements)


class _SQLiteShim:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection


class _OtherRepository:
    """A repository this composition does not know: nothing may mount on it."""

    def __init__(self, connection: object) -> None:
        self.connection = connection


def _activities() -> tuple[PostgresActivityMasterRepository, _FakeRequestConnection]:
    connection = _FakeRequestConnection()
    return PostgresActivityMasterRepository(connection), connection


def _column(field_id: str, order: int) -> dict:
    return {
        "field_id": field_id,
        "visible": True,
        "order": order,
        "label": None,
        "width": 90.0,
        "alignment": "start",
        "pinned": False,
        "frozen": False,
    }


def _layout(*, layout_id: str = "tl-0001", name: str = "Night layout", revision: int = 0):
    """The same document ``tests/test_tracking_layout_store.py`` writes on SQLite."""

    return layout_from_payload(
        {
            "schema_version": "p6-tracking-layout.v1",
            "kind": "project-table",
            "name": name,
            "available_to": "current-user",
            "revision": revision,
            "top": {
                "pane": "table",
                "visible": True,
                "show_left_columns": True,
                "columns": [_column("activity.id", 0), _column("activity.name", 1)],
            },
            "bottom": {"pane": "hidden", "visible": False, "show_left_columns": False, "columns": []},
            "timescale": {"major": "week", "minor": "day", "date_format": "MM/dd/yyyy"},
        },
        tenant_id="t-compose",
        project_id="p-compose",
        owner_user_id="u-1",
        layout_id=layout_id,
        revision=revision,
        created_by="u-1",
    )


# ------------------------------------------------------- the mount decision


def test_the_shared_decision_answers_for_sqlite_and_for_the_deployment() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        assert _register_backend(_SQLiteShim(connection)) == ("sqlite", connection)
    finally:
        connection.close()

    activities, pg_connection = _activities()
    assert _register_backend(activities) == ("postgres", pg_connection)


def test_an_unknown_repository_mounts_nothing_rather_than_a_forgotten_register() -> None:
    assert _register_backend(None) is None
    assert _register_backend(_OtherRepository(object())) is None
    assert _register_backend(_OtherRepository(None)) is None


def test_the_global_change_alias_and_the_shared_decision_never_disagree() -> None:
    """One rule, four registers: the alias may not drift from what it delegates to."""

    activities, connection = _activities()
    assert _global_change_backend(activities) == _register_backend(activities)
    assert _global_change_backend(_OtherRepository(object())) is None
    sqlite_connection = sqlite3.connect(":memory:")
    try:
        shim = _SQLiteShim(sqlite_connection)
        assert _global_change_backend(shim) == ("sqlite", sqlite_connection)
    finally:
        sqlite_connection.close()


def test_both_registers_mount_on_the_deployment_and_create_no_table_at_composition() -> None:
    activities, connection = _activities()

    routes = _build_tracking_layout_routes(
        activities=activities,
        lifecycle_api=None,
        administration_api=None,
        audit_recorder=None,
        clock=None,
    )
    service = _build_leveling_log_service(
        activities=activities, audit_recorder=None, clock=None
    )

    assert routes is not None
    assert service is not None
    # Boot must stay DDL-free and the request connection is not bound yet, so the only
    # way these relations exist on the deployment is migration steps 49 and 50.
    assert connection.statements == []
    assert connection.commits == 0


def test_an_unrecognised_repository_leaves_both_registers_absent() -> None:
    routes = _build_tracking_layout_routes(
        activities=_OtherRepository(object()),
        lifecycle_api=None,
        administration_api=None,
        audit_recorder=None,
        clock=None,
    )
    service = _build_leveling_log_service(
        activities=_OtherRepository(object()), audit_recorder=None, clock=None
    )
    assert routes is None
    assert service is None


def test_the_sqlite_branch_still_creates_its_relations_at_composition() -> None:
    """The preview slice is unchanged, DDL and all: a restart is a no-op, not a 500."""

    connection = sqlite3.connect(":memory:")
    try:
        _build_tracking_layout_routes(
            activities=_SQLiteShim(connection),
            lifecycle_api=None,
            administration_api=None,
            audit_recorder=None,
            clock=None,
        )
        service = _build_leveling_log_service(
            activities=_SQLiteShim(connection), audit_recorder=None, clock=None
        )
        assert service is not None
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {"tracking_layouts", "tracking_layout_revisions", "leveling_logs"} <= tables
    finally:
        connection.close()


# ------------------------------------------------------- the store surface


def test_both_engines_offer_the_same_store_methods() -> None:
    """The service talks to the contract; a missing method would be a runtime 500."""

    def surface(cls) -> set[str]:
        return {name for name in vars(cls) if not name.startswith("_")}

    assert surface(PostgresTrackingLayoutStore) - {"initialize"} == surface(
        SQLiteTrackingLayoutStore
    ) - {"initialize"}
    assert surface(PostgresLevelingLogStore) - {"initialize"} == surface(
        SQLiteLevelingLogStore
    ) - {"initialize"}


def test_the_leveling_register_offers_no_way_to_rewrite_or_erase_a_run_on_either_engine() -> None:
    # SCH-005's immutability claim is a storage property, so it has to hold on the
    # deployment exactly as it does on SQLite.
    for cls in (SQLiteLevelingLogStore, PostgresLevelingLogStore):
        names = {name.lower() for name in dir(cls)}
        for forbidden in ("update", "delete", "upsert", "remove", "truncate"):
            assert not any(forbidden in name for name in names), (cls.__name__, forbidden)


# ----------------------------------------------- the transaction semantics


def test_the_postgres_tracking_store_joins_the_request_transaction() -> None:
    connection = _FakeRequestConnection()
    store = PostgresTrackingLayoutStore(connection)

    store.save(_layout(), now=NOW)

    assert connection.transactions_opened == 1
    assert connection.commits == 0, "the request boundary is the only committer"
    sql = connection.joined()
    assert "%s" in sql
    assert "?" not in sql
    assert "BEGIN IMMEDIATE" not in sql.upper()
    assert "INSERT INTO tracking_layouts" in sql
    # The head row and its revision entry land in the same transaction.
    assert "INSERT INTO tracking_layout_revisions" in sql


def test_the_sqlite_tracking_store_still_opens_its_own_transaction() -> None:
    connection = sqlite3.connect(":memory:")
    emitted: list[str] = []
    connection.set_trace_callback(lambda statement: emitted.append(statement))
    try:
        subject = SQLiteTrackingLayoutStore(connection)
        subject.initialize()
        subject.save(_layout(), now=NOW)
    finally:
        connection.close()

    joined = " ".join(emitted).upper()
    assert "BEGIN IMMEDIATE" in joined
    assert "COMMIT" in joined


def test_a_refused_tracking_write_leaves_the_request_transaction_open_on_postgres() -> None:
    """A rejected save must not end the request that carried it.

    The stale-revision check raises inside the scope, and the scope opened a savepoint,
    not the request's transaction -- so the boundary can still answer the client.
    """

    connection = _FakeRequestConnection()
    store = PostgresTrackingLayoutStore(connection)
    head = _layout(revision=0)

    def fake_execute(sql, params=()):
        connection.statements.append(sql)
        if sql.strip().upper().startswith("SELECT REVISION"):
            return _FakeResult([(3, "b" * 64, "u-1")])
        return _FakeResult()

    connection.execute = fake_execute  # type: ignore[method-assign]
    from construction_pm.tracking_layout import TrackingLayoutError

    try:
        store.save(head, now=NOW)
    except TrackingLayoutError as exc:
        assert exc.code == "TRACKING_LAYOUT_REVISION_CONFLICT"
    else:  # pragma: no cover - the guard above must fire
        raise AssertionError("a stale revision was accepted")
    assert connection.commits == 0
    assert connection.rollbacks == 0


def test_the_postgres_leveling_store_joins_the_request_transaction() -> None:
    connection = _FakeRequestConnection()
    store = PostgresLevelingLogStore(connection)
    log = _leveling_log()

    stored, created = store.insert(
        log, tenant_id="T-COMPOSE", project_id="P-COMPOSE", actor_user_id="U-1", now=NOW
    )

    assert created is True
    assert str(stored.log_id) == str(log.log_id)
    assert connection.transactions_opened == 1
    assert connection.commits == 0
    sql = connection.joined()
    assert "%s" in sql and "?" not in sql
    assert "BEGIN IMMEDIATE" not in sql.upper()
    assert "INSERT INTO leveling_logs" in sql


def test_the_sqlite_leveling_store_still_opens_its_own_transaction() -> None:
    connection = sqlite3.connect(":memory:")
    emitted: list[str] = []
    connection.set_trace_callback(lambda statement: emitted.append(statement))
    try:
        store = SQLiteLevelingLogStore(connection)
        store.initialize()
        store.insert(
            _leveling_log(),
            tenant_id="T-COMPOSE",
            project_id="P-COMPOSE",
            actor_user_id="U-1",
            now=NOW,
        )
    finally:
        connection.close()

    joined = " ".join(emitted).upper()
    assert "BEGIN IMMEDIATE" in joined
    assert "COMMIT" in joined


def _leveling_log():
    """The same run ``tests/test_leveling_log_persistence.py`` records on SQLite."""

    from construction_pm.leveling_log import RunIdentity, leveling_log_from_run
    from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
    from construction_pm.scheduling.resource_leveling import (
        BackwardLevelingActivity,
        LevelingActivity,
        OverAllocation,
        ResourceCapacity,
        ResourceDemand,
        ResourceLevelingOptions,
    )
    from decimal import Decimal
    from datetime import date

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
    leveling_input = SchedulerLevelingInput(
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
            ResourceCapacity(
                "R-1", date(2026, 10, 19), Decimal("8"), "RC-1", "v1", "b" * 64
            ),
        ),
        options=ResourceLevelingOptions(level_all_resources=True),
    )
    return leveling_log_from_run(
        log_id="ll-" + "c" * 16,
        run=RunIdentity(
            snapshot_id="S-compose",
            snapshot_hash="a" * 64,
            calculation_identity="calc-compose",
            calculation_run_identity="c" * 16,
            project_revision=7,
            mode="DATE_BASED",
        ),
        leveling_input=leveling_input,
        conflicts_before=(
            OverAllocation(
                "R-1",
                date(2026, 10, 19),
                Decimal("16"),
                Decimal("8"),
                Decimal("8"),
                Decimal("8"),
            ),
        ),
    )


# ------------------------------------------------------- the portable DDL


def test_the_postgres_tracking_schema_is_portable_statement_by_statement() -> None:
    connection = _FakeRequestConnection()

    PostgresTrackingLayoutStore(connection).initialize()

    statements = [statement.strip() for statement in connection.statements]
    joined = " ".join(" ".join(statement.split()) for statement in statements)
    upper = joined.upper()
    for statement in statements:
        assert statement.upper().startswith("CREATE"), statement
        assert "?" not in statement
        assert ";" not in statement, "psycopg has no executescript"
    assert "PRAGMA" not in upper
    assert "COLLATE NOCASE" not in upper, "case folding is the register's own name_key"
    assert "EXECUTESCRIPT" not in upper
    assert "CREATE TABLE IF NOT EXISTS tracking_layouts" in joined
    assert "CREATE TABLE IF NOT EXISTS tracking_layout_revisions" in joined
    assert (
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_tracking_layouts_name" in joined
    ), "two owners may keep their own Night, one owner may not"
    assert "BIGINT" in upper, "a layout revision must not stop at INTEGER's range"


def test_the_postgres_leveling_schema_keeps_the_run_identity_unique() -> None:
    connection = _FakeRequestConnection()

    PostgresLevelingLogStore(connection).initialize()

    joined = " ".join(" ".join(s.split()) for s in connection.statements)
    assert "CREATE TABLE IF NOT EXISTS leveling_logs" in joined
    assert (
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_leveling_logs_run" in joined
    ), "a replayed run must have somewhere to collide"
    assert "PRAGMA" not in joined.upper()
    assert "?" not in joined


def test_the_sqlite_tracking_schema_still_creates_its_relations_with_executescript() -> None:
    """The SQLite twin is untouched: same script, same single-call bootstrap."""

    connection = sqlite3.connect(":memory:")
    emitted: list[str] = []
    connection.set_trace_callback(lambda statement: emitted.append(statement))
    try:
        SQLiteTrackingLayoutStore(connection).initialize()
        SQLiteLevelingLogStore(connection).initialize()
    finally:
        connection.close()

    # The trace is the claim: one script per register, the SQLite bootstrap unchanged.
    joined = " ".join(emitted).upper()
    assert "CREATE TABLE IF NOT EXISTS TRACKING_LAYOUTS" in joined
    assert "CREATE TABLE IF NOT EXISTS TRACKING_LAYOUT_REVISIONS" in joined
    assert "CREATE TABLE IF NOT EXISTS LEVELING_LOGS" in joined
