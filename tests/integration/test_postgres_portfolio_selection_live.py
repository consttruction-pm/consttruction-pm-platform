"""Migration step 76's portfolio-selection table on a live PostgreSQL server.

``tests/test_portfolio_selection_postgres_composition.py`` pins the unit offline, against a real
engine reached through a bind-marker translation: that the hosted store speaks ``%s``, joins the
request transaction, keeps one row per session, stamps one instant format, and refuses the same
input the SQLite store refuses. What that file cannot judge is the driver. The deployment runs on
PostgreSQL, and every claim above travels through SQL the two engines answer differently: ``?``
rewritten to ``%s``, an ``ON CONFLICT`` target clause with ``excluded``, a ``TEXT`` column holding an
ISO timestamp with a UTC offset, the step-16 ``DO $cubi$`` lock that has no SQLite reading at all. A
rewrite that missed one placeholder would fail on the deployment's first ``PUT
/api/session/portfolio`` and nowhere else -- which is precisely the shape of the CB-15 and
OAuth-type faults this registry keeps recording.

This file answers the engine question. On a real server, in a schema created for this run and dropped
at the end: the boot creates the relation the store reads (columns, types, nullability, key), a choice
committed on one connection is readable on a second that shares nothing but the database, re-choosing
replaces the row instead of doubling it, a session id nobody chose matches nothing, a write joins the
request transaction rather than ending it, an idle boot leaves the stored choice alone, and a database
where the store already made the relation converges under the boot. The step-16 lock is asserted
conditionally, exactly as step 73's file asserts it, because a fresh server has neither client role.

Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise. The file is named ``test_postgres_*.py``
because that is the pattern the ``PostgreSQL Integration`` job selects.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from construction_pm.deployment.migrations import PRODUCTION_STEPS, apply_migrations
from construction_pm.portfolio_selection_persistence import (
    ALL_PORTFOLIO_KEY,
    PORTFOLIO_SCHEMA_VERSION,
    PostgresPortfolioSelectionStore,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

_STEP_VERSION = 76
_STEP_NAME = "portfolio-selection-session-table"
_TABLE = "portfolio_selection"
_COLUMNS = ("session_id", "portfolio_key", "updated_at", "schema_version")
_KEY = ("session_id",)

_NOW = datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc)
# The two ids differ at a plain letter, so ``ORDER BY session_id`` below means the same thing
# under every collation a deployment may set -- this file exists to judge engine differences,
# and a prefix pair would be one.
_SESSION = "session-live-76-a"
_OTHER_SESSION = "session-live-76-b"


@pytest.fixture()
def deployed():
    """One fresh schema, migrated from scratch, dropped whatever the test concludes.

    Yields the boot connection, a second connection that shares only the database, and the DSN plus
    the schema name, so a leg that needs a transactional third connection can open one.
    """

    psycopg = pytest.importorskip("psycopg")
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    schema = f"cubi_step{_STEP_VERSION}_{uuid.uuid4().hex[:12]}"
    admin = psycopg.connect(dsn, autocommit=True)
    admin.execute(f'CREATE SCHEMA "{schema}"')
    connection = _open(dsn, schema)
    other = _open(dsn, schema)
    try:
        yield connection, other, dsn, schema
    finally:
        other.close()
        connection.close()
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()


def _open(dsn: str, schema: str, *, autocommit: bool = True):
    """A connection to the deployment's engine, in this run's schema.

    ``autocommit`` is what the hosted request path looks like from the outside: one statement, one
    durable fact, no session state a second instance could miss. ``Connection.commit()`` on such a
    connection is a no-op rather than an error, so a store that commits is harmless here -- which is
    why the legs below also open a transactional connection, where it is not.
    """

    import psycopg

    return psycopg.connect(
        dsn, autocommit=autocommit, options=f"-c search_path={schema}"
    )


def _columns(connection) -> list[tuple[str, str, str]]:
    return [
        (str(row[0]), str(row[1]), str(row[2]))
        for row in connection.execute(
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND table_name = %s"
            " ORDER BY ordinal_position",
            (_TABLE,),
        ).fetchall()
    ]


def _primary_key(connection) -> list[str]:
    return [
        str(row[0])
        for row in connection.execute(
            "SELECT a.attname FROM pg_index i"
            " JOIN pg_class c ON c.oid = i.indrelid"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON true"
            " JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum"
            " WHERE n.nspname = current_schema() AND c.relname = %s AND i.indisprimary"
            " ORDER BY k.ord",
            (_TABLE,),
        ).fetchall()
    ]


def _rows(connection) -> list[tuple[str, str, str]]:
    return [
        (str(row[0]), str(row[1]), str(row[2]))
        for row in connection.execute(
            f"SELECT session_id, portfolio_key, schema_version FROM {_TABLE}"
            " ORDER BY session_id"
        ).fetchall()
    ]


def test_the_boot_creates_the_relation_the_stores_read(deployed) -> None:
    """Step 76 runs with the rest of the registry, and what it creates is what the module declares."""

    connection, _other, _dsn, _schema = deployed
    boot = apply_migrations(connection)
    assert not boot.failed, [entry["signature"] for entry in boot.failed]
    assert _STEP_VERSION in [step["version"] for step in boot.applied]
    assert [entry.name for entry in PRODUCTION_STEPS][_STEP_VERSION - 1] == _STEP_NAME
    assert connection.execute("SELECT to_regclass(%s)::text", (_TABLE,)).fetchone()[0] == _TABLE
    # One column per fact, all TEXT: an ISO timestamp binds to a TEXT column rather than to the
    # timestamptz that made the OAuth client registration answer 500.
    assert [name for name, _type, _null in _columns(connection)] == list(_COLUMNS)
    assert {type_ for _name, type_, _null in _columns(connection)} == {"text"}
    assert [null for _name, _type, null in _columns(connection)] == ["NO"] * len(_COLUMNS), (
        "a preference row is complete or absent, never half"
    )
    assert _primary_key(connection) == list(_KEY)


def test_a_choice_committed_here_is_readable_on_another_connection(deployed) -> None:
    """Server state, not session state: the Open Project list narrows the same way on the next request.

    The writer and the reader share only the database, which is the shape of a serverless deployment
    where the next request reaches another instance entirely.
    """

    connection, other, _dsn, _schema = deployed
    apply_migrations(connection)
    PostgresPortfolioSelectionStore(connection).set(
        session_id=_SESSION, portfolio_key="industrial", now=_NOW
    )

    reader = PostgresPortfolioSelectionStore(other)
    assert reader.get(session_id=_SESSION) == "industrial"
    assert reader.get(session_id="session-never-set") == ALL_PORTFOLIO_KEY, (
        "no row is Help's unfiltered state, not an error"
    )
    row = connection.execute(
        f"SELECT updated_at, schema_version FROM {_TABLE} WHERE session_id = %s", (_SESSION,)
    ).fetchone()
    assert _NOW.astimezone().isoformat(timespec="seconds") in str(row[0])
    assert str(row[1]) == PORTFOLIO_SCHEMA_VERSION


def test_choosing_again_replaces_the_row_instead_of_growing_a_second_one(deployed) -> None:
    """A session changes its mind; ``ON CONFLICT (session_id) DO UPDATE`` is the whole design.

    A dialect slip here -- a missing target clause, a rewritten placeholder that missed one ``?`` --
    either raises or leaves two rows, and the read would then return whichever the planner chose.
    """

    connection, other, _dsn, _schema = deployed
    apply_migrations(connection)
    store = PostgresPortfolioSelectionStore(connection)
    store.set(session_id=_SESSION, portfolio_key="industrial", now=_NOW)
    store.set(session_id=_SESSION, portfolio_key="infrastructure", now=_NOW)
    store.set(session_id=_OTHER_SESSION, portfolio_key="all", now=_NOW)

    assert PostgresPortfolioSelectionStore(other).get(session_id=_SESSION) == "infrastructure"
    assert _rows(connection) == [
        (_SESSION, "infrastructure", PORTFOLIO_SCHEMA_VERSION),
        (_OTHER_SESSION, "all", PORTFOLIO_SCHEMA_VERSION),
    ]
    # ``sessions_using`` counts sessions, not writes: the retired portfolio holds nobody.
    assert store.sessions_using("infrastructure") == 1
    assert store.sessions_using("industrial") == 0


def test_a_write_joins_the_request_transaction_instead_of_ending_it(deployed) -> None:
    """The hosted request path is one transaction: the picker's write must survive inside it and be
    discarded with it, without closing the transaction the boundary opened.

    The leg models the request exactly as it is shaped in the deployment. ``production_runtime``
    binds a pooled connection with ``autocommit=False`` and is the only thing that commits or rolls
    it back, and the route reads the project list on that connection before it writes the choice
    (``_handle_session_portfolio`` calls ``list_projects`` first). By the time the store writes, the
    request transaction is therefore already open, and
    :func:`~construction_pm.register_transaction.transaction_scope` joins it as a ``SAVEPOINT``
    instead of opening one of its own -- which matters, because a scope that found the connection
    idle would open a real ``BEGIN`` and commit it on exit, and the write would then outlive a
    request that failed afterwards.

    What this leg buys: an uncommitted request shows nothing to another connection, a committed one
    shows exactly one row, and a rolled-back request leaves the earlier stored choice rather than a
    torn half-write. ``with connection:`` is SQLite's idiom and would be a commit here.
    """

    connection, other, dsn, schema = deployed
    apply_migrations(connection)
    PostgresPortfolioSelectionStore(connection).set(
        session_id=_SESSION, portfolio_key="industrial", now=_NOW
    )

    request = _open(dsn, schema, autocommit=False)
    try:
        store = PostgresPortfolioSelectionStore(request)
        # The route's read comes first, and it is what opens the request transaction.
        assert store.get(session_id=_SESSION) == "industrial"
        store.set(session_id=_SESSION, portfolio_key="infrastructure", now=_NOW)
        assert PostgresPortfolioSelectionStore(other).get(session_id=_SESSION) == "industrial"
        request.commit()
        assert PostgresPortfolioSelectionStore(other).get(session_id=_SESSION) == "infrastructure"

        # A second write inside a request that never commits: the savepoint is released, the outer
        # transaction is not ended, and discarding the request discards only the request.
        assert store.get(session_id=_SESSION) == "infrastructure"
        store.set(session_id=_SESSION, portfolio_key="industrial", now=_NOW)
        assert PostgresPortfolioSelectionStore(other).get(session_id=_SESSION) == "infrastructure"
        request.rollback()
        assert PostgresPortfolioSelectionStore(other).get(session_id=_SESSION) == "infrastructure"
        assert _rows(connection) == [(_SESSION, "infrastructure", PORTFOLIO_SCHEMA_VERSION)]
    finally:
        request.close()


def test_an_idle_boot_leaves_a_stored_choice_alone(deployed) -> None:
    """A redeploy runs the registry again against a table that holds data; nothing is rebuilt or lost."""

    connection, other, _dsn, _schema = deployed
    apply_migrations(connection)
    PostgresPortfolioSelectionStore(connection).set(
        session_id=_SESSION, portfolio_key="industrial", now=_NOW
    )

    second = apply_migrations(other)
    assert second.applied == (), [step["version"] for step in second.applied]
    assert not second.failed, [entry["signature"] for entry in second.failed]
    assert PostgresPortfolioSelectionStore(other).get(session_id=_SESSION) == "industrial"


def test_a_relation_the_store_already_made_converges_under_the_boot(deployed) -> None:
    """Forward compatibility: a caller may create the relation before the schema does.

    The preview slice runs ``initialize()`` from its composition, and a deployment that adopted this
    table outside the registry would otherwise collide with step 76 or boot a relation the writer
    cannot read. ``CREATE TABLE IF NOT EXISTS`` plus one shared column list is what makes the boot
    converge instead, and the stored choice survives it.
    """

    connection, other, _dsn, _schema = deployed
    made_by_the_store = PostgresPortfolioSelectionStore(connection)
    made_by_the_store.initialize()
    made_by_the_store.set(session_id=_SESSION, portfolio_key="infrastructure", now=_NOW)

    boot = apply_migrations(connection)
    assert not boot.failed, [entry["signature"] for entry in boot.failed]
    assert _STEP_VERSION in [step["version"] for step in boot.applied]
    assert _primary_key(connection) == list(_KEY)
    assert made_by_the_store.get(session_id=_SESSION) == "infrastructure"
    assert apply_migrations(other).applied == ()


def test_the_direct_api_lock_is_asked_for_where_the_client_roles_exist(deployed) -> None:
    """Conditional on the roles, as the register steps before it are: a fresh server has neither.

    The claim this leg carries is that a Supabase-shaped deployment ends up with the restrictive
    policy on this table -- a row says which project set an account was looking at -- while a bare
    server records the branch rather than faking the assertion.
    """

    connection, _other, _dsn, _schema = deployed
    apply_migrations(connection)
    client_roles = [
        str(row[0])
        for row in connection.execute(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')"
        ).fetchall()
    ]
    if not client_roles:
        assert connection.execute("SELECT to_regclass(%s)::text", (_TABLE,)).fetchone()[0] == (
            _TABLE
        )
        return
    secured = {
        str(row[0])
        for row in connection.execute(
            "SELECT c.relname FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " JOIN pg_policy p ON p.polrelid = c.oid"
            " WHERE n.nspname = current_schema()"
            " AND p.polname = 'cubi_block_direct_api_clients'"
        ).fetchall()
    }
    assert _TABLE in secured, secured
