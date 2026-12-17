"""The Global Change family mounts on the PostgreSQL deployment, and stays honest offline.

The deployed symptom is measured, not inferred: ``GET /api/projects/<id>/p6/global-changes``
and ``…/p6/global-change-definitions`` answer ``404 ROUTE_NOT_FOUND`` on the Postgres
deployment (read-only probe recorded in ``docs/enterprise/LINE1_CHARTER_AND_UNIT_JOURNAL.md``
§4.1) because ``_build_global_change_routes`` refused any connection that was not a
``sqlite3.Connection``. Help v26 documents this window as a stored feature -- "Change data
globally" (printed p. 46) ends in Commit Changes / Cancel Changes, and "Rearrange Global
change statements" (printed p. 49) makes statement order part of the behaviour -- so an
unmounted window on the deployment is a documented capability missing, not a variant.

These tests need no database. They pin the three decisions the unit makes:

* which repository can carry the family, and that an unrecognised one still gets nothing
  mounted rather than a half-working window;
* that mounting on the deployment creates **no table** at composition time, because boot
  must stay DDL-free and the request connection is not bound yet -- the register arrives
  through migration step 48 instead;
* that the PostgreSQL store joins the request transaction instead of issuing the
  SQLite-only ``BEGIN IMMEDIATE``, while the SQLite store's behavior is unchanged down to
  the statement it emits.

The functional half of the witness (real preview, apply, history, replay, staleness,
tenant isolation) runs against a live PostgreSQL in
``tests/integration/test_postgres_global_change_live.py``.
"""

from __future__ import annotations

import sqlite3
from contextlib import nullcontext
from datetime import datetime, timezone

from construction_pm.activity_master_repository import PostgresActivityMasterRepository
from construction_pm.global_change_definition_persistence import (
    PostgresGlobalChangeDefinitionStore,
    SQLiteGlobalChangeDefinitionStore,
)
from construction_pm.global_change_persistence import (
    PostgresActivityMasterProjectRevisionSource,
    PostgresGlobalChangeStore,
    SQLiteGlobalChangeStore,
    StoredPreview,
    transaction_scope,
)
from construction_pm.http.production_composition import (
    _build_global_change_definition_routes,
    _build_global_change_routes,
    _global_change_backend,
)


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

    The real class is a ``ContextVar`` proxy: it exposes ``execute`` directly and
    delegates everything else -- including ``transaction``, ``commit`` and ``rollback`` --
    to the pooled psycopg connection. It is not a ``sqlite3.Connection`` and, measured
    against psycopg 3.3, has no ``in_transaction`` attribute, which is exactly the hole
    this unit had to close.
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

    def ddl(self) -> list[str]:
        return [s for s in self.statements if "CREATE TABLE" in s.upper()]


class _OtherRepository:
    """A repository this composition does not know: the family must stay unmounted."""

    def __init__(self, connection: object) -> None:
        self.connection = connection


def _activities() -> tuple[PostgresActivityMasterRepository, _FakeRequestConnection]:
    connection = _FakeRequestConnection()
    return PostgresActivityMasterRepository(connection), connection


def _preview() -> StoredPreview:
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    return StoredPreview(
        tenant_id="tenant-compose", project_id="project-compose", token="tok-1",
        plan_sha256="a" * 64, plan_json='{"kind":"global_change_plan"}', actor_id="actor",
        project_revision=7, matched_count=3, unchanged_count=1, affected_count=2,
        rows_json="[]", truncated=False, unsupported_json="[]",
        created_at=now, expires_at=now, state="open",
    )


# ------------------------------------------------------- the mount decision


def test_a_sqlite_connection_still_carries_the_family() -> None:
    """The preview slice is unchanged: same engine, same answer."""

    connection = sqlite3.connect(":memory:")
    try:
        assert _global_change_backend(_SQLiteShim(connection)) == ("sqlite", connection)
    finally:
        connection.close()


class _SQLiteShim:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection


def test_the_deployment_repository_carries_the_family_too() -> None:
    activities, connection = _activities()
    assert _global_change_backend(activities) == ("postgres", connection)


def test_an_unknown_repository_mounts_nothing_rather_than_half_a_window() -> None:
    """A window that can preview but cannot write atomically must not appear at all."""

    assert _global_change_backend(None) is None
    assert _global_change_backend(_OtherRepository(object())) is None
    # An activity repository with no connection to share is the same case.
    assert _global_change_backend(_OtherRepository(None)) is None


def test_both_families_mount_on_the_postgres_repository() -> None:
    activities, _connection = _activities()
    routes = _build_global_change_routes(
        activities=activities, lifecycle_api=None, administration_api=None,
        audit_recorder=None, clock=None,
    )
    definitions = _build_global_change_definition_routes(
        activities=activities, lifecycle_api=None, administration_api=None,
        audit_recorder=None, clock=None,
    )
    assert routes is not None and definitions is not None
    service = routes._service
    assert isinstance(service._store, PostgresGlobalChangeStore)
    assert isinstance(service._revisions, PostgresActivityMasterProjectRevisionSource)
    assert isinstance(definitions._service._store, PostgresGlobalChangeDefinitionStore)


def test_an_unknown_repository_leaves_both_families_unmounted() -> None:
    """The deployed ``ROUTE_NOT_FOUND`` must remain the answer for a repository this
    composition cannot trust, so the mount is a decision and not a coincidence."""

    activities = _OtherRepository(_FakeRequestConnection())
    assert _build_global_change_routes(
        activities=activities, lifecycle_api=None, administration_api=None,
        audit_recorder=None, clock=None,
    ) is None
    assert _build_global_change_definition_routes(
        activities=activities, lifecycle_api=None, administration_api=None,
        audit_recorder=None, clock=None,
    ) is None


# --------------------------------- boot must not create tables or bind a request


def test_mounting_on_the_deployment_issues_no_ddl_and_never_commits() -> None:
    """``production_runtime.py`` forbids DDL at boot, and the request connection is not
    bound yet; migration step 48 owns the schema, composition only wires the service."""

    activities, connection = _activities()
    assert _build_global_change_routes(
        activities=activities, lifecycle_api=None, administration_api=None,
        audit_recorder=None, clock=None,
    ) is not None
    assert _build_global_change_definition_routes(
        activities=activities, lifecycle_api=None, administration_api=None,
        audit_recorder=None, clock=None,
    ) is not None
    assert connection.ddl() == [], connection.ddl()
    assert connection.statements == [], "constructing the routes must not touch the database"
    assert (connection.commits, connection.rollbacks) == (0, 0)


def test_the_sqlite_branch_still_creates_its_own_schema_at_composition() -> None:
    """The preview runtime builds its schema exactly as before -- this unit adds a
    branch, it does not move the SQLite one."""

    connection = sqlite3.connect(":memory:")
    try:
        assert _build_global_change_routes(
            activities=_SQLiteShim(connection), lifecycle_api=None,
            administration_api=None, audit_recorder=None, clock=None,
        ) is not None
        assert _build_global_change_definition_routes(
            activities=_SQLiteShim(connection), lifecycle_api=None,
            administration_api=None, audit_recorder=None, clock=None,
        ) is not None
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {
            "global_change_preview", "global_change_run", "global_change_run_entry",
            "global_change_idempotency", "global_change_project_token",
            "global_change_definition",
        } <= tables
    finally:
        connection.close()


# ------------------------------------------- the dialect half of the transaction


def test_the_postgres_store_joins_the_request_transaction() -> None:
    """psycopg 3.3 has no ``in_transaction`` to test and the request boundary is the only
    committer, so the store must open a psycopg transaction scope and stop there."""

    connection = _FakeRequestConnection()
    PostgresGlobalChangeStore(connection).save_preview(_preview())

    assert connection.transactions_opened == 1
    assert (connection.commits, connection.rollbacks) == (0, 0)
    assert [s for s in connection.statements if s.strip().upper().startswith("INSERT")] == [
        next(s for s in connection.statements if "global_change_preview" in s)
    ]
    joined = "\n".join(connection.statements)
    assert "BEGIN IMMEDIATE" not in joined.upper(), "SQLite syntax cannot run on PostgreSQL"
    assert "?" not in joined, "psycopg binds %s, not ?"
    assert "%s" in joined


def test_the_sqlite_store_still_opens_and_commits_its_own_transaction() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        store = SQLiteGlobalChangeStore(connection)
        store.initialize()
        emitted: list[str] = []
        connection.set_trace_callback(emitted.append)
        store.save_preview(_preview())
        connection.set_trace_callback(None)

        assert "BEGIN IMMEDIATE" in emitted, emitted
        assert any(s.upper().startswith("COMMIT") for s in emitted), emitted
        assert store.get_preview("tenant-compose", "project-compose", "tok-1").affected_count == 2
    finally:
        connection.close()


def test_transaction_scope_leaves_an_unrecognised_connection_alone() -> None:
    """No ``BEGIN`` in a dialect this module does not know; the composition gate is what
    keeps such a repository from being mounted in the first place."""

    class _Opaque:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def execute(self, sql, params=()):
            self.calls.append(sql)
            return _FakeResult()

    opaque = _Opaque()
    with transaction_scope(opaque):
        pass
    assert opaque.calls == []


def test_the_definition_store_binds_case_insensitivity_in_postgres_terms() -> None:
    """``name COLLATE NOCASE`` is SQLite syntax. The PostgreSQL register must refuse the
    same duplicate name through ``lower(name)`` instead, or chunk 621's single stored
    specification per name becomes two rows that answer one name."""

    connection = _FakeRequestConnection()
    store = PostgresGlobalChangeDefinitionStore(connection)
    store.initialize()
    schema = "\n".join(connection.statements)
    assert "lower(name)" in schema, schema
    assert "COLLATE NOCASE" not in schema.upper()
    assert "PRAGMA" not in schema.upper()

    connection.statements.clear()
    connection.transactions_opened = 0
    store.find_by_name(tenant_id="t", name="Night Shift")
    select = connection.statements[-1]
    assert "lower(name) = lower(%s)" in select, select
    assert "COLLATE" not in select.upper()
    assert connection.transactions_opened == 0, "a read opens no transaction of its own"


def test_the_two_dialects_refuse_the_same_duplicate_name() -> None:
    """The rule is Help's ("Multiple instances of global change specifications are not
    stored", printed p. 45); only its spelling may differ by dialect. Pinning both sides
    is what keeps a future edit to one store from quietly relaxing the other."""

    connection = sqlite3.connect(":memory:")
    try:
        sqlite_store = SQLiteGlobalChangeDefinitionStore(connection)
        sqlite_store.initialize()
        statements: list[str] = []
        connection.set_trace_callback(statements.append)
        sqlite_store.find_by_name(tenant_id="t", name="Night Shift")
        connection.set_trace_callback(None)
        assert any("COLLATE NOCASE" in s.upper() for s in statements), statements
    finally:
        connection.close()
