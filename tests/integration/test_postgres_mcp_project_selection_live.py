"""Migration step 73's project-selection register on a live PostgreSQL server.

``tests/test_mcp_project_selection_persistence.py`` pins the connector's thirteen decisions offline,
against a real file-backed SQLite database: that a selection outlives an access-token rotation
(mandatory case 1), a refresh (2), a second process (3), a second grant, user and tenant (4, 5), that
it cannot reach a project the account is not in (6) or survive a revoked grant or a lost membership
(7, 8), and that concurrent writers settle on one whole row (10). What that file cannot judge is the
dialect. The hosted deployment runs on PostgreSQL, and every claim above is made through SQL that
SQLite and Postgres answer differently: ``?`` placeholders rewritten to ``%s``, an ``ON CONFLICT``
target clause, a ``TEXT`` column that must accept NULL, a three-column primary key. A rewrite that
missed one placeholder would fail on the deployment's first ``cubi/project_select`` and nowhere else.

This file answers the engine question. On a real server, in a schema created for this run and dropped
at the end: the boot creates the relation the stores read (with the columns, types, nullability, key
and index the module declares), a selection committed on one connection is readable on a second one
that shares nothing but the database, re-selecting replaces the row instead of doubling it, a stranger
tenant, user or grant matches nothing, two connections racing one key converge on one whole row, an
idle boot leaves the stored answer alone, and a database where the store already made the relation
converges under the boot rather than colliding with it -- which is the forward-compatibility claim for
a deployment that upgraded its connector before its schema.

The step-16 direct-API lock is asserted conditionally, exactly as the change-claim register leg
(``tests/integration/test_postgres_change_claim_register_live.py``) asserts it: a fresh server has neither
``anon`` nor ``authenticated``, and the unconditional claim (that the step asks for the lock) belongs to
the offline legs. Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise. The file is named
``test_postgres_*.py`` because that is the pattern the ``PostgreSQL Integration`` job selects.
"""

from __future__ import annotations

import os
import threading
import uuid

import pytest

from construction_pm.deployment.migrations import PRODUCTION_STEPS, apply_migrations
from construction_pm.mcp_project_selection import ProjectSelection, PostgresMCPProjectSelectionStore

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

_STEP_VERSION = 73
_STEP_NAME = "mcp-project-selection-register"
_TABLE = "mcp_project_selection"
_COLUMNS = ("tenant_id", "user_id", "grant_id", "project_id", "revision_id", "updated_at")
_KEY = ("tenant_id", "user_id", "grant_id")

_TENANT = "tenant-live-73"
_OTHER_TENANT = "tenant-live-73-other"
_USER = "user-live-73"
_OTHER_USER = "user-live-73-other"


@pytest.fixture()
def deployed():
    """One fresh schema, migrated from scratch, dropped whatever the test concludes.

    Yields the boot connection, a second connection that shares only the database, and the schema name
    so a leg that needs a third or fourth connection can open one against the same search path.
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


def _open(dsn: str, schema: str):
    """A connection to the deployment's engine, in this run's schema, committing each statement.

    ``autocommit`` is what the hosted request path looks like: one statement, one durable fact, no
    session state that a second instance could miss. ``Connection.commit()`` on such a connection is a
    no-op rather than an error, so the store's own commit call is harmless here.
    """

    import psycopg

    return psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")


def _selection(grant_id: str, project_id: str, revision_id: str | None = None, **overrides):
    fields = {
        "tenant_id": _TENANT,
        "user_id": _USER,
        "grant_id": grant_id,
        "project_id": project_id,
        "revision_id": revision_id,
    }
    fields.update(overrides)
    return ProjectSelection(**fields)


def _columns(connection, table: str = _TABLE) -> list[tuple[str, str, str]]:
    return [
        (row[0], row[1], row[2])
        for row in connection.execute(
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND table_name = %s"
            " ORDER BY ordinal_position",
            (table,),
        ).fetchall()
    ]


def _primary_key(connection, table: str = _TABLE) -> list[str]:
    return [
        row[0]
        for row in connection.execute(
            "SELECT a.attname FROM pg_index i"
            " JOIN pg_class c ON c.oid = i.indrelid"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON true"
            " JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum"
            " WHERE n.nspname = current_schema() AND c.relname = %s AND i.indisprimary"
            " ORDER BY k.ord",
            (table,),
        ).fetchall()
    ]


def _indexes(connection, table: str = _TABLE) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT c.relname FROM pg_class c"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " JOIN pg_index i ON i.indexrelid = c.oid"
            " JOIN pg_class t ON t.oid = i.indrelid"
            " WHERE n.nspname = current_schema() AND t.relname = %s",
            (table,),
        ).fetchall()
    }


def _rows(connection, tenant_id: str = _TENANT) -> list[tuple[str, str, str]]:
    return [
        (str(row[0]), str(row[1]), "" if row[2] is None else str(row[2]))
        for row in connection.execute(
            f"SELECT grant_id, project_id, revision_id FROM {_TABLE}"
            " WHERE tenant_id = %s ORDER BY grant_id",
            (tenant_id,),
        ).fetchall()
    ]


def test_the_boot_creates_the_relation_the_stores_read(deployed) -> None:
    """Step 73 runs with the rest of the registry, and what it creates is what the module declares."""

    connection, _other, _dsn, _schema = deployed
    boot = apply_migrations(connection)
    assert not boot.failed, [entry["signature"] for entry in boot.failed]
    assert _STEP_VERSION in [step["version"] for step in boot.applied]
    assert [entry.name for entry in PRODUCTION_STEPS][_STEP_VERSION - 1] == _STEP_NAME
    assert connection.execute(
        "SELECT to_regclass(%s)::text", (_TABLE,)
    ).fetchone()[0] == _TABLE
    # One column per fact, all of them TEXT, and no bind can hit the type mismatch that made the
    # OAuth client registration answer 500: an ISO timestamp binds to a TEXT column.
    assert [name for name, _type, _null in _columns(connection)] == list(_COLUMNS)
    assert {type_ for _name, type_, _null in _columns(connection)} == {"text"}
    assert [
        (name, null) for name, _type, null in _columns(connection) if null == "YES"
    ] == [("revision_id", "YES")], "only the revision is optional"
    # The triple is the key, not a column checked afterwards: that is what makes a replayed family id
    # from another account match nothing rather than match somebody else's row.
    assert _primary_key(connection) == list(_KEY)
    assert "mcp_project_selection_project" in _indexes(connection)


def test_a_selection_committed_here_is_readable_on_another_connection(deployed) -> None:
    """Server state, not session state: the answer to «which project» survives the request that wrote it.

    The pre-fix store was a dict on one ``MCPServer``; a second connection there saw nothing. Here the
    writer and the reader share only the database, which is the shape of a serverless deployment.
    """

    connection, other, _dsn, _schema = deployed
    apply_migrations(connection)
    store = PostgresMCPProjectSelectionStore(connection)
    store.save(_selection("fam-pinned", "project-alpha", "7"))
    # An omitted revision means "the project's current one, read afresh", and must survive as NULL
    # rather than as the empty string a NOT NULL column would have forced.
    store.save(_selection("fam-latest", "project-beta"))

    reader = PostgresMCPProjectSelectionStore(other)
    pinned = reader.load(tenant_id=_TENANT, user_id=_USER, grant_id="fam-pinned")
    assert (pinned.project_id, pinned.revision_id) == ("project-alpha", "7")
    assert pinned.updated_at, "the row says when the choice was made"
    assert reader.load(tenant_id=_TENANT, user_id=_USER, grant_id="fam-latest").revision_id is None
    assert _rows(connection) == [
        ("fam-latest", "project-beta", ""),
        ("fam-pinned", "project-alpha", "7"),
    ]


def test_reselecting_replaces_the_row_instead_of_growing_a_second_one(deployed) -> None:
    """A grant changes its mind; ``ON CONFLICT (tenant, user, grant) DO UPDATE`` is the whole design.

    A dialect slip here (a missing target clause, a rewritten placeholder that missed one ``?``) either
    raises or leaves two rows, and the connector would then read whichever the planner returned.
    """

    connection, other, _dsn, _schema = deployed
    apply_migrations(connection)
    store = PostgresMCPProjectSelectionStore(connection)
    store.save(_selection("fam-switch", "project-alpha", "1"))
    store.save(_selection("fam-switch", "project-beta", "4"))
    store.save(_selection("fam-switch", "project-alpha"))

    row = PostgresMCPProjectSelectionStore(other).load(
        tenant_id=_TENANT, user_id=_USER, grant_id="fam-switch"
    )
    assert (row.project_id, row.revision_id) == ("project-alpha", None)
    assert _rows(connection) == [("fam-switch", "project-alpha", "")]

    store.forget(tenant_id=_TENANT, user_id=_USER, grant_id="fam-switch")
    assert PostgresMCPProjectSelectionStore(other).load(
        tenant_id=_TENANT, user_id=_USER, grant_id="fam-switch"
    ) is None
    assert _rows(connection) == []
    # The self-healing path can run twice: forgetting a row that is already gone is not an error.
    store.forget(tenant_id=_TENANT, user_id=_USER, grant_id="fam-switch")


def test_no_row_answers_a_stranger_tenant_user_or_grant(deployed) -> None:
    """Mandatory case 5 on the engine that serves the deployment: the triple is the whole read.

    Two connectors on one account hold two answers, and an account that shares a project with nobody
    cannot be reached through a family id it never minted.
    """

    connection, other, _dsn, _schema = deployed
    apply_migrations(connection)
    store = PostgresMCPProjectSelectionStore(connection)
    store.save(_selection("fam-a", "project-alpha", "2"))
    store.save(_selection("fam-b", "project-beta", "5", user_id=_OTHER_USER))
    reader = PostgresMCPProjectSelectionStore(other)

    assert reader.load(tenant_id=_TENANT, user_id=_USER, grant_id="fam-a").project_id == (
        "project-alpha"
    )
    assert reader.load(tenant_id=_TENANT, user_id=_OTHER_USER, grant_id="fam-a") is None
    assert reader.load(tenant_id=_OTHER_TENANT, user_id=_USER, grant_id="fam-a") is None
    assert reader.load(tenant_id=_TENANT, user_id=_USER, grant_id="fam-b") is None
    assert reader.load(tenant_id=_OTHER_TENANT, user_id=_OTHER_USER, grant_id="fam-b") is None
    # Each half of the triple is load-bearing: the same person under a different tenant is not a match,
    # and both rows here belong to one tenant, which is what a listing query must never confuse.
    assert _rows(connection) == [
        ("fam-a", "project-alpha", "2"),
        ("fam-b", "project-beta", "5"),
    ]
    assert _rows(connection, _OTHER_TENANT) == []


def test_two_connections_racing_one_grant_settle_on_one_whole_row(deployed) -> None:
    """Mandatory case 10 on the deployment engine: no torn row, no duplicate, no lost write.

    Each thread owns its connection, as separate instances would. ``pg-x``/``pg-y``/``pg-z`` name both
    the project and the revision, so a row that paired one writer's project with the other's revision
    would be visible rather than plausible.
    """

    connection, other, dsn, schema = deployed
    apply_migrations(connection)
    failures: list[BaseException] = []
    started = threading.Barrier(3)

    def race(project: str) -> None:
        own = _open(dsn, schema)
        try:
            racing = PostgresMCPProjectSelectionStore(own)
            started.wait(60)
            for _ in range(6):
                racing.save(_selection("fam-race", project, project))
        except BaseException as exc:  # recorded, then judged on the main thread
            failures.append(exc)
        finally:
            own.close()

    threads = [
        threading.Thread(target=race, args=(name,)) for name in ("pg-x", "pg-y", "pg-z")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)
        assert not thread.is_alive(), "a racing writer is still holding the connection"
    assert not failures, failures

    settled = PostgresMCPProjectSelectionStore(other).load(
        tenant_id=_TENANT, user_id=_USER, grant_id="fam-race"
    )
    assert settled.project_id == settled.revision_id
    assert settled.project_id in {"pg-x", "pg-y", "pg-z"}
    assert connection.execute(
        "SELECT count(*) FROM mcp_project_selection WHERE grant_id = %s", ("fam-race",)
    ).fetchone()[0] == 1


def test_an_idle_boot_leaves_a_stored_selection_alone(deployed) -> None:
    """A redeploy runs the registry again against a table that holds data; nothing is rebuilt or lost."""

    connection, other, _dsn, _schema = deployed
    apply_migrations(connection)
    PostgresMCPProjectSelectionStore(connection).save(_selection("fam-keep", "project-alpha", "9"))

    second = apply_migrations(other)
    assert second.applied == (), [step["version"] for step in second.applied]
    assert not second.failed, [entry["signature"] for entry in second.failed]
    assert PostgresMCPProjectSelectionStore(other).load(
        tenant_id=_TENANT, user_id=_USER, grant_id="fam-keep"
    ).revision_id == "9"


def test_a_relation_the_store_already_made_converges_under_the_boot(deployed) -> None:
    """Forward compatibility: an upgraded connector may create the relation before the schema does.

    The stdio launcher runs ``SQLiteMCPProjectSelectionStore.initialize()`` from its own composition,
    and the same class body serves this engine. A deployment whose table predates step 73 must therefore
    boot cleanly and keep its rows, which is what ``CREATE TABLE IF NOT EXISTS`` plus an identical
    column list buys. A step that diverged from the store's text would either collide or leave a
    relation the writer cannot read.
    """

    connection, other, _dsn, _schema = deployed
    made_by_the_store = PostgresMCPProjectSelectionStore(connection)
    made_by_the_store.initialize()
    made_by_the_store.save(_selection("fam-early", "project-alpha", "3"))

    boot = apply_migrations(connection)
    assert not boot.failed, [entry["signature"] for entry in boot.failed]
    assert _STEP_VERSION in [step["version"] for step in boot.applied]
    assert _primary_key(connection) == list(_KEY)
    assert made_by_the_store.load(tenant_id=_TENANT, user_id=_USER, grant_id="fam-early").revision_id == (
        "3"
    )
    # The boot's own replay is a no-op, and the read path the deployment uses still answers.
    assert apply_migrations(other).applied == ()


def test_the_direct_api_lock_is_asked_for_where_the_client_roles_exist(deployed) -> None:
    """Conditional on the roles, as the register steps before it are: a fresh server has neither.

    The claim this leg carries is that a Supabase-shaped deployment ends up with the restrictive
    policy on this table -- it names which project an account works in -- while a bare server records
    the branch rather than faking the assertion.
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
        # A bare server takes the skip branch: the relation is still there, and the claim that the step
        # *asked* for the lock belongs to the offline legs rather than to a fabricated role.
        assert connection.execute(
            "SELECT to_regclass(%s)::text", (_TABLE,)
        ).fetchone()[0] == _TABLE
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
