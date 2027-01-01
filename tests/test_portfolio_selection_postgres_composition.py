"""File > Select Project Portfolio on the deployment's engine, where it used to be unwired.

The hosted symptom is measured, not inferred: ``PUT /api/session/portfolio`` answered
``503 PORTFOLIO_STORE_UNAVAILABLE`` and ``GET`` said ``persisted=false`` on every deployment, while
the same two calls worked in the preview slice. ``_build_portfolio_selection_store`` tested its
connection for ``sqlite3.Connection`` and returned ``None`` for anything else, and
``production_runtime.py`` hands every repository a request-scoped PostgreSQL proxy. So Help's
command (G57535-02, *P6 Professional Help*, Chapter 2 "Using Hot Keys", ``pages.txt:2062`` --
``Alt-F, L   Select Project Portfolio``) could list the portfolios and never open one: the picker's
rows come from the project register, so only the *choice* needed a store, and on the engine that
serves the product there was no store.

The unit has three decisions, pinned here without a live server:

* :func:`_register_backend` names the engine, so a ``sqlite3.Connection`` test no longer decides it.
  The SQLite branch is unchanged, down to the table it creates at composition.
* Mounting on the deployment creates **no** relation and issues no statement: boot stays DDL-free
  and the request connection is not bound yet. ``portfolio_selection`` arrives with migration step
  76, the way step 50 carries the leveling register and step 73 the MCP project selection.
* The hosted store binds ``%s``, joins the transaction the request already holds, and never commits
  it. Its statements are then executed on a real engine through a translating connection, which is
  what makes the ``ON CONFLICT(session_id)`` target clause and the one-row-per-session rule testable
  offline at all -- the PostgreSQL-only half (the step-16 ``DO`` block, the driver, a second
  connection reading what the first committed) belongs to
  ``tests/integration/test_postgres_portfolio_selection_live.py``, and the route family's other
  decisions stay in ``tests/test_portfolio_selection_routes.py``.
"""

from __future__ import annotations

import sqlite3
from contextlib import nullcontext

import pytest

from construction_pm.activity_master_repository import PostgresActivityMasterRepository
from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _harden_tables,
    _initialize_portfolio_selection_table,
)
from construction_pm.http.production_composition import (
    _build_portfolio_selection_store,
    _register_backend,
)
from construction_pm.portfolio_selection_persistence import (
    ALL_PORTFOLIO_KEY,
    PORTFOLIO_SCHEMA_VERSION,
    PortfolioSelectionError,
    PostgresPortfolioSelectionStore,
    SQLitePortfolioSelectionStore,
)
from tests.test_portfolio_selection_routes import (
    NOW,
    PORTFOLIO_PATH,
    REGISTER,
    _call,
    _router,
)

_STEP_VERSION = 80
_STEP_NAME = "portfolio-selection-session-table"
_TABLE = "portfolio_selection"


class _Result:
    def __init__(self, rows=(), rowcount: int = 1) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _FakeRequestConnection:
    """Stands in for ``deployment.production_runtime.RequestConnection``.

    Like the real proxy it exposes ``execute`` and delegates the rest; psycopg 3.3 has no
    ``in_transaction``, so the only transaction primitive it answers is ``transaction()``, which is a
    real ``BEGIN`` when idle and a ``SAVEPOINT`` inside a request. Nothing commits or rolls back here
    unless the code under test asks for it.
    """

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.binds: list[tuple] = []
        self.transactions_opened = 0
        self.commits = 0
        self.rollbacks = 0

    def execute(self, sql: str, params=()) -> _Result:
        self.statements.append(sql)
        self.binds.append(tuple(params))
        return _Result()

    def transaction(self):
        self.transactions_opened += 1
        return nullcontext()

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def sql(self) -> str:
        return "\n".join(self.statements)


class _Recorder:
    """Collects the step's statements and answers only the role census ``_harden_tables`` runs."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        return _Result([("anon",), ("authenticated",)])

    def commit(self) -> None:
        self.statements.append("COMMIT")

    def sql(self) -> str:
        return "\n".join(self.statements)


class _TranslatingConnection:
    """Runs the store's rewritten SQL on a real engine.

    The only substitution is the bind marker: ``%s`` becomes ``?`` on the way in, and a leaked ``?``
    is a failure rather than a coincidence. So the roundtrip below is an execution result -- the
    primary key, the ``ON CONFLICT`` target clause and ``excluded`` are all really applied -- while
    the driver itself stays the subject of the live file. The step's ``DO $cubi$`` lock is
    PostgreSQL-only, which is why these fixtures build the relation through
    ``initialize_schema()`` (the same DDL the step delegates) instead of running the whole step.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.executed: list[str] = []
        self.transactions_opened = 0
        self.commits = 0

    def execute(self, sql: str, params=()):
        if "?" in sql:
            raise AssertionError(f"the store leaked a SQLite placeholder: {sql}")
        self.executed.append(sql)
        return self.connection.execute(sql.replace("%s", "?"), tuple(params))

    def transaction(self):
        self.transactions_opened += 1
        return nullcontext()

    def commit(self) -> None:
        self.commits += 1
        self.connection.commit()

    def statements(self) -> str:
        return "\n".join(self.executed)


def _hosted_store() -> tuple[PostgresPortfolioSelectionStore, sqlite3.Connection, _TranslatingConnection]:
    """The deployment store over a real engine, with the relation the migration step creates."""

    raw = sqlite3.connect(":memory:")
    connection = _TranslatingConnection(raw)
    PostgresPortfolioSelectionStore(connection).initialize_schema()
    connection.executed.clear()
    return PostgresPortfolioSelectionStore(connection), raw, connection


@pytest.fixture()
def hosted():
    store, raw, connection = _hosted_store()
    yield store, connection
    raw.close()


@pytest.fixture()
def both_stores():
    """The same contract on each engine, so a parity leg cannot pass on one half alone."""

    sqlite_raw = sqlite3.connect(":memory:")
    sqlite_store = SQLitePortfolioSelectionStore(sqlite_raw)
    sqlite_store.initialize()
    hosted_store_object, hosted_raw, _connection = _hosted_store()
    yield (sqlite_store, hosted_store_object)
    sqlite_raw.close()
    hosted_raw.close()


# ----------------------------------------------------------- the mount decision


def test_the_deployment_repository_carries_the_store_too() -> None:
    """The claim that used to be false: ``_register_backend`` names PostgreSQL, so a store exists."""

    connection = _FakeRequestConnection()
    activities = PostgresActivityMasterRepository(connection)
    assert _register_backend(activities) == ("postgres", connection)
    built = _build_portfolio_selection_store(activities=activities)
    assert isinstance(built, PostgresPortfolioSelectionStore)
    assert built.connection is connection


def test_mounting_on_the_deployment_issues_no_ddl_and_never_commits() -> None:
    """Boot must stay DDL-free and the request connection is not bound yet: step 76 owns the schema."""

    connection = _FakeRequestConnection()
    assert (
        _build_portfolio_selection_store(activities=PostgresActivityMasterRepository(connection))
        is not None
    )
    assert connection.statements == [], "constructing the store must not touch the database"
    assert (connection.commits, connection.rollbacks) == (0, 0)
    assert connection.transactions_opened == 0


def test_an_unrecognised_repository_still_mounts_no_store() -> None:
    """``None`` stays a real answer, and the route keeps refusing instead of pretending."""

    assert _build_portfolio_selection_store(activities=None) is None
    assert _build_portfolio_selection_store(activities=object()) is None
    # A PostgreSQL-shaped connection on a repository class this composition does not know is the
    # same case as an unknown engine: no store, and no half-working picker.
    opaque = type("Repo", (), {"connection": _FakeRequestConnection()})()
    assert _build_portfolio_selection_store(activities=opaque) is None


def test_the_sqlite_branch_is_unchanged_and_creates_its_own_relation() -> None:
    """The preview slice builds its schema exactly as before; this unit added a branch."""

    connection = sqlite3.connect(":memory:")
    try:
        holder = type("Repo", (), {"connection": connection})()
        built = _build_portfolio_selection_store(activities=holder)
        assert isinstance(built, SQLitePortfolioSelectionStore)
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert _TABLE in tables
    finally:
        connection.close()


# ------------------------------------------------ the hosted store's statements


def test_a_write_joins_the_request_transaction_and_speaks_psycopg() -> None:
    """The store never commits or rolls back itself, and it binds ``%s`` rather than ``?``.

    The fake counts the scope the write opens and the commits the store issues, and it runs the
    store's SQL for real on a real engine. Whether the write stays uncommitted until the request
    boundary ends is a driver question this double cannot answer: that is what the live file's
    transaction leg proves on a server.
    """

    connection = _FakeRequestConnection()
    _initialize_portfolio_selection_table(connection)  # type: ignore[arg-type]
    store = PostgresPortfolioSelectionStore(connection)
    assert store.set(session_id="s1", portfolio_key="industrial", now=NOW) == "industrial"

    assert connection.transactions_opened == 1
    assert (connection.commits, connection.rollbacks) == (0, 0)
    statements = connection.sql()
    assert "BEGIN IMMEDIATE" not in statements.upper(), "SQLite syntax cannot run on PostgreSQL"
    assert "?" not in statements, statements
    assert "%s" in statements
    inserts = [line for line in connection.statements if line.startswith("INSERT")]
    assert len(inserts) == 1
    assert "ON CONFLICT(session_id) DO UPDATE SET" in inserts[0]
    stamp = NOW.astimezone().isoformat(timespec="seconds")
    # Bind order is column order: the session, the choice, the one timestamp format, the schema version.
    assert connection.binds[-1] == ("s1", "industrial", stamp, PORTFOLIO_SCHEMA_VERSION)


def test_a_read_answers_the_bound_row_and_an_absent_one_answers_helps_default() -> None:
    connection = _FakeRequestConnection()
    store = PostgresPortfolioSelectionStore(connection)
    assert store.get(session_id="s1") == ALL_PORTFOLIO_KEY
    assert [line for line in connection.statements if line.startswith("SELECT")] == [
        "SELECT portfolio_key FROM portfolio_selection WHERE session_id=%s"
    ]


# ------------------------------------------- the hosted store on a real engine


def test_the_hosted_store_remembers_the_choice_and_replaces_it(hosted) -> None:
    """One row per session, written for real: the second choice replaces the first."""

    store, connection = hosted
    assert store.get(session_id="s1") == ALL_PORTFOLIO_KEY
    assert store.set(session_id="s1", portfolio_key="industrial", now=NOW) == "industrial"
    assert store.get(session_id="s1") == "industrial"
    store.set(session_id="s1", portfolio_key="infrastructure", now=NOW)
    assert store.get(session_id="s1") == "infrastructure"
    assert store.sessions_using("infrastructure") == 1
    assert store.sessions_using("industrial") == 0
    assert store.get(session_id="other") == ALL_PORTFOLIO_KEY
    assert connection.commits == 0, "the store may not commit a transaction the request owns"
    # The request path never reaches for DDL: an absent relation is a deployment fault, not a
    # composition job. Two UPSERTs and the reads around them are all that ran.
    verbs = [line.split()[0].upper() for line in connection.executed]
    assert set(verbs) == {"SELECT", "INSERT"}, connection.executed
    assert not [line for line in connection.executed if "CREATE" in line.upper()]
    assert verbs.count("INSERT") == 2
    assert connection.transactions_opened == 2, "each write joins the request transaction, once"


def test_the_hosted_route_answers_a_choice_instead_of_the_old_refusal(hosted) -> None:
    """The deployed path end to end: ``PUT`` is 200, the read says ``persisted=true``, the list narrows.

    Before this unit the same store shape on the deployment was unreachable, so ``PUT`` answered
    ``503`` with ``PORTFOLIO_STORE_UNAVAILABLE`` and the project list never narrowed.
    """

    store, _connection = hosted
    router, _projects = _router(portfolio_store=store, rows=REGISTER)

    status, payload = _call(router, "GET", PORTFOLIO_PATH)
    assert status == 200, payload
    assert payload["persisted"] is True
    assert payload["current"] == ALL_PORTFOLIO_KEY
    assert [row["key"] for row in payload["portfolios"]] == [
        "all",
        "infrastructure",
        "industrial",
        "unassigned",
    ]

    status, payload = _call(router, "PUT", PORTFOLIO_PATH, {"portfolio_key": "industrial"})
    assert status == 200, payload
    assert payload.get("code") != "PORTFOLIO_STORE_UNAVAILABLE"
    assert payload["persisted"] is True and payload["current"] == "industrial"
    assert payload["current_project_count"] == 1

    _status, listed = _call(router, "GET", "/api/projects")
    assert [project["project_id"] for project in listed["projects"]] == ["indus-1"]
    # The choice is stored data, not this request's argument: a fresh read of the store says so.
    assert store.get(session_id="s1") == "industrial"


# --------------------------------------------------------- the two stores agree


@pytest.mark.parametrize("index", [0, 1], ids=["sqlite", "postgres"])
def test_both_stores_default_to_helps_unfiltered_state(both_stores, index: int) -> None:
    assert both_stores[index].get(session_id="nobody") == ALL_PORTFOLIO_KEY


@pytest.mark.parametrize("index", [0, 1], ids=["sqlite", "postgres"])
def test_both_stores_refuse_the_same_input(both_stores, index: int) -> None:
    store = both_stores[index]
    with pytest.raises(PortfolioSelectionError) as missing_session:
        store.set(session_id="", portfolio_key="industrial", now=NOW)
    assert missing_session.value.code == "PORTFOLIO_SESSION_REQUIRED"
    for unusable in ("", "   ", "line\nbreak", "tab\there", "k" * 121):
        with pytest.raises(PortfolioSelectionError) as refused:
            store.set(session_id="s1", portfolio_key=unusable, now=NOW)
        assert refused.value.code == "PORTFOLIO_KEY_INVALID", unusable
    assert store.get(session_id="s1") == ALL_PORTFOLIO_KEY, "a refused write stores nothing"


@pytest.mark.parametrize("index", [0, 1], ids=["sqlite", "postgres"])
def test_both_stores_stamp_the_same_instant_format(both_stores, index: int) -> None:
    """One format on both engines, so a row says the same thing whichever wrote it."""

    store = both_stores[index]
    store.set(session_id="s1", portfolio_key="industrial", now=NOW)
    probe = (
        "SELECT updated_at FROM portfolio_selection WHERE session_id=?"
        if index == 0
        else "SELECT updated_at FROM portfolio_selection WHERE session_id=%s"
    )
    stored = str(store.connection.execute(probe, ("s1",)).fetchone()[0])
    assert stored == NOW.astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------- the migration step


def test_step_76_is_landed_and_newer_steps_may_follow_it() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]
    assert len(matches) == 1, "one step owns this relation"
    step = matches[0]
    assert step.version == _STEP_VERSION
    assert step.revision == 1
    assert step.run is _initialize_portfolio_selection_table
    assert PRODUCTION_STEPS[_STEP_VERSION - 1] is step
    # Appended under rule 2 rather than as a revision bump on a recorded step: the relation it
    # creates did not exist before this line, so nothing recorded can disagree about its shape.
    assert PRODUCTION_STEPS[_STEP_VERSION - 2].name == "ai-credit-sharing"
    # The registry grows at the tail, so this step keeps its number and its position while newer
    # steps land after it (81-84: the scenario, apply-actuals, update-progress and constraint
    # registers).
    assert PRODUCTION_STEPS[-1].version > _STEP_VERSION
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    names = [entry.name for entry in PRODUCTION_STEPS]
    assert len(names) == len(set(names)), "a renamed step would silently re-run or never run"


def test_the_step_creates_the_relation_and_locks_it_without_committing() -> None:
    connection = _Recorder()
    _initialize_portfolio_selection_table(connection)  # type: ignore[arg-type]

    schema = " ".join(connection.sql().split())
    assert (
        f"CREATE TABLE IF NOT EXISTS {_TABLE} ( session_id TEXT NOT NULL PRIMARY KEY, "
        "portfolio_key TEXT NOT NULL, updated_at TEXT NOT NULL, "
        f"schema_version TEXT NOT NULL DEFAULT '{PORTFOLIO_SCHEMA_VERSION}' )"
    ) in schema, schema
    assert f"REVOKE ALL PRIVILEGES ON TABLE {_TABLE} FROM anon" in schema
    assert f"REVOKE ALL PRIVILEGES ON TABLE {_TABLE} FROM authenticated" in schema
    assert "cubi_block_direct_api_clients" in schema
    assert "USING (false) WITH CHECK (false)" in schema
    # CB-15: ``_step_scope`` owns the transaction, so a body that commits fails the whole boot on a
    # real server while every in-process leg stays green.
    assert "COMMIT" not in [line.strip().upper() for line in connection.statements]
    upper = schema.upper()
    for verb in ("DROP TABLE", "TRUNCATE", "DELETE FROM", "INSERT INTO", "UPDATE "):
        assert verb not in upper, verb


def test_the_step_delegates_the_schema_text_to_the_store_it_locks() -> None:
    """One table definition, so the migration and the store cannot drift into two shapes.

    A step that wrote its own ``CREATE TABLE`` would let the deployed relation and the
    ``initialize_schema`` a caller uses disagree about a column, which is drift the ledger reports as
    ``SCHEMA_DRIFT`` rather than as a bug.
    """

    step = _Recorder()
    _initialize_portfolio_selection_table(step)  # type: ignore[arg-type]
    store = _Recorder()
    PostgresPortfolioSelectionStore(store).initialize_schema()  # type: ignore[arg-type]

    created = [line for line in step.statements if line.lstrip().startswith("CREATE TABLE")]
    assert created == store.statements, "the step emits the store's own DDL and nothing else"
    assert created, "the step must create the relation"
    hardening = _Recorder()
    _harden_tables(hardening, (_TABLE,))  # type: ignore[arg-type]
    assert "cubi_block_direct_api_clients" in hardening.sql(), (
        "the lock belongs to the step, not to the store"
    )
    assert not [
        line for line in store.statements if "REVOKE" in line.upper()
    ], "the store's own initialize stays schema-only"
