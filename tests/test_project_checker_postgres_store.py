"""The Project Checker register on the deployed engine: one schema, two stores, no committed side.

``check_compliance`` cites a stored report, so the register row is the capability's evidence. On the
deployment that row is written with psycopg inside the execution transaction --
``build_compliance_tools`` refuses a checker whose connection differs from the transaction's, precisely
so a cited report and its register row commit together -- which is why ``PostgresProjectCheckerRunStore``
issues no ``commit`` and no DDL of its own while the app is being assembled (CB-15), and why the
relation arrives from migration step 63. ``tests/test_migrations_project_checker_register.py`` pins the
step; this file pins the store: that the five validation refusals are shared, that a report written by
one store reads back through the other, and that only the server's unique violation becomes a conflict.

The fake connection here translates ``%s`` onto a real SQLite handle and knows no checker SQL of its
own, so every statement the Postgres store emits is executed by a real engine against the shared DDL.
That covers the shapes; ``tests/integration/test_postgres_project_checker_live.py`` covers psycopg.
"""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from construction_pm.project_checker import CONTRACT_VERSION, build_report, digest_of
from construction_pm.project_checker_persistence import (
    MAX_LIST_LIMIT,
    PostgresProjectCheckerRunStore,
    ProjectCheckerPersistenceError,
    SQLiteProjectCheckerRunStore,
)

_TENANT = "tenant-checker-63"
_PROJECT = "project-checker-63"


class _ServerError(Exception):
    """Shaped like a psycopg ``DatabaseError``: the register keys its conflict on ``sqlstate``."""

    def __init__(self, sqlstate: str) -> None:
        super().__init__(f"server said {sqlstate}")
        self.sqlstate = sqlstate


class _FakePsycopg:
    """A psycopg-shaped façade over a real SQLite handle, translating only the bind style."""

    def __init__(self, delegate: sqlite3.Connection) -> None:
        self.delegate = delegate
        self.statements: list[tuple[str, tuple]] = []
        self.commits = 0
        self.failure: tuple[str, Exception] | None = None

    def execute(self, sql: str, params: Any = ()) -> Any:
        assert "?" not in sql, f"psycopg binds %s, never ?:\n{sql}"
        self.statements.append((sql, tuple(params)))
        if self.failure is not None and sql.strip().upper().startswith(self.failure[0].upper()):
            raise self.failure[1]
        return self.delegate.execute(sql.replace("%s", "?"), params)

    def commit(self) -> None:
        self.commits += 1
        self.delegate.commit()

    def failing(self, prefix: str, error: Exception) -> None:
        self.failure = (prefix, error)

    def clear_failure(self) -> None:
        self.failure = None

    def statements_text(self) -> str:
        return "\n".join(sql for sql, _ in self.statements)


@pytest.fixture
def document() -> dict[str, Any]:
    """A real report document, digest and all, built over an empty database.

    Hand-writing the shape would let this file drift from the contract ``build_report`` publishes; a
    document from the builder cannot, and every rule landing in ``table_absent`` keeps the fixture small.
    """

    scratch = sqlite3.connect(":memory:")
    try:
        report = build_report(
            scratch,
            tenant_id=_TENANT,
            project_ids=[_PROJECT],
            generated_at=None,
        )
    finally:
        scratch.close()
    report["run_id"] = "run-63-0001"
    return report


@pytest.fixture
def sqlite_store() -> SQLiteProjectCheckerRunStore:
    connection = sqlite3.connect(":memory:")
    store = SQLiteProjectCheckerRunStore(connection)
    store.initialize()
    yield store
    connection.close()


@pytest.fixture
def postgres() -> _FakePsycopg:
    connection = sqlite3.connect(":memory:")
    handle = _FakePsycopg(connection)
    PostgresProjectCheckerRunStore(handle).initialize()
    yield handle
    connection.close()


@pytest.fixture
def postgres_store(postgres: _FakePsycopg) -> PostgresProjectCheckerRunStore:
    return PostgresProjectCheckerRunStore(postgres)


# --------------------------------------------------------------------------- #
# the CB-15 discipline                                                         #
# --------------------------------------------------------------------------- #


def test_the_constructor_answers_nothing_on_the_request_scoped_connection() -> None:
    class _Proxy:
        def execute(self, sql, params=()):  # noqa: ANN001
            raise AssertionError(f"composition must not touch the connection: {sql}")

        def commit(self) -> None:
            raise AssertionError("composition must not commit")

    # The SQLite store runs a PRAGMA from its constructor and DDL plus a commit from ``initialize``;
    # on the deployed proxy that is ``REQUEST_CONNECTION_MISSING`` at app build time, every route down.
    store = PostgresProjectCheckerRunStore(_Proxy())
    assert store.connection is not None


def test_initialize_is_schema_only_and_carries_no_sqlite_only_statement(
    postgres: _FakePsycopg,
) -> None:
    statements = postgres.statements_text()
    assert "CREATE TABLE IF NOT EXISTS project_checker_runs" in statements
    assert "CREATE TABLE IF NOT EXISTS project_checker_run_projects" in statements
    assert "idx_project_checker_runs_recent" in statements
    assert "idx_project_checker_run_projects_project" in statements
    joined = statements.upper()
    assert "PRAGMA" not in joined
    assert not any(sql.strip().upper().startswith("INSERT") for sql, _ in postgres.statements)
    assert postgres.commits == 0


# --------------------------------------------------------------------------- #
# the refusals are shared, not re-invented                                     #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("engine", ["sqlite", "postgres"])
def test_an_unverifiable_report_is_refused_before_it_is_written(
    engine: str, document: dict[str, Any], request: pytest.FixtureRequest
) -> None:
    store = (
        request.getfixturevalue("sqlite_store")
        if engine == "sqlite"
        else request.getfixturevalue("postgres_store")
    )
    cases = [
        ("PROJECT_CHECKER_TENANT_REQUIRED", {"tenant_id": ""}),
        ("PROJECT_CHECKER_RUN_ID_REQUIRED", {"run_id": "  "}),
        ("PROJECT_CHECKER_CONTRACT_MISMATCH", {"contract": "cubi-project-checker.v0"}),
        ("PROJECT_CHECKER_DIGEST_REQUIRED", {"digest": ""}),
        ("PROJECT_CHECKER_DIGEST_MISMATCH", {"totals": {"violations": 9}}),
    ]
    for code, override in cases:
        broken = dict(document)
        broken.update(override)
        if engine == "postgres":
            request.getfixturevalue("postgres").statements.clear()
        with pytest.raises(ProjectCheckerPersistenceError) as refusal:
            store.insert(broken, actor_user_id="u-1")
        assert refusal.value.code == code, (engine, code)
    if engine == "postgres":
        handle = request.getfixturevalue("postgres")
        assert not [
            sql for sql, _ in handle.statements if sql.strip().upper().startswith("INSERT INTO")
        ]


@pytest.mark.parametrize("engine", ["sqlite", "postgres"])
def test_the_list_limit_guard_is_the_same_number_on_both_engines(
    engine: str, request: pytest.FixtureRequest
) -> None:
    store = (
        request.getfixturevalue("sqlite_store")
        if engine == "sqlite"
        else request.getfixturevalue("postgres_store")
    )
    for limit in (0, MAX_LIST_LIMIT + 1):
        with pytest.raises(ProjectCheckerPersistenceError) as refusal:
            store.list(_TENANT, limit=limit)
        assert refusal.value.code == "PROJECT_CHECKER_LIMIT_OUT_OF_RANGE"


# --------------------------------------------------------------------------- #
# one row, read either way                                                     #
# --------------------------------------------------------------------------- #


def test_a_run_written_by_one_store_reads_back_through_the_other(
    document: dict[str, Any],
) -> None:
    # One database, both stores: the shared column tuple is what makes this true rather than plausible,
    # since each store writes into a relation built from the same four statements and reads it with the
    # same summary mapping. The second ``initialize()`` is also the claim that the DDL converges rather
    # than colliding -- step 63 replays it onto a database the SQLite register already made.
    handle = sqlite3.connect(":memory:")
    sqlite_store = SQLiteProjectCheckerRunStore(handle)
    sqlite_store.initialize()
    postgres_handle = _FakePsycopg(handle)
    postgres_store = PostgresProjectCheckerRunStore(postgres_handle)
    postgres_store.initialize()
    try:
        written = postgres_store.insert(document, actor_user_id="u-audit")
        assert written["digest"] == document["digest"]
        assert written["projects"] == (_PROJECT,)

        assert sqlite_store.summary(_TENANT, "run-63-0001") == written
        assert sqlite_store.get(_TENANT, "run-63-0001") == document
        assert sqlite_store.list(_TENANT) == (written,)
        assert sqlite_store.find(_TENANT, document["digest"])["run_id"] == "run-63-0001"

        other = dict(document)
        other["run_id"] = "run-63-0002"
        other["digest"] = digest_of(other)
        second = sqlite_store.insert(other, actor_user_id="u-other")
        assert postgres_store.summary(_TENANT, "run-63-0002") == second
        assert postgres_store.get(_TENANT, "run-63-0002") == other
        assert {row["run_id"] for row in postgres_store.list(_TENANT)} == {
            "run-63-0001",
            "run-63-0002",
        }
        # Newest first, and the run id breaks a tie: both fixture rows carry one generated_at, so an
        # engine that ordered by the timestamp alone would put them either way.
        assert [row["run_id"] for row in postgres_store.list(_TENANT, project_id=_PROJECT)] == [
            "run-63-0002",
            "run-63-0001",
        ]
        assert postgres_store.list(_TENANT, project_id="other-project") == ()
        # The retry through the *other* store must find the row rather than write a second one.
        assert postgres_store.insert(other, actor_user_id="u-other") == second
    finally:
        handle.close()


def test_the_insert_binds_one_value_per_column_and_never_commits(
    postgres_store: PostgresProjectCheckerRunStore,
    postgres: _FakePsycopg,
    document: dict[str, Any],
) -> None:
    postgres_store.insert(document, actor_user_id="u-audit")
    inserts = [
        (sql, params)
        for sql, params in postgres.statements
        if sql.strip().upper().startswith("INSERT INTO PROJECT_CHECKER_RUNS ")
    ]
    assert len(inserts) == 1
    sql, params = inserts[0]
    assert sql.count("%s") == 19, sql
    assert len(params) == 19, params
    assert params[0] == _TENANT and params[1] == "run-63-0001"
    assert params[2] == "u-audit"
    assert params[-2] == document["digest"]
    # The child rows are the project list, one per project the run covered.
    children = [
        params
        for sql, params in postgres.statements
        if sql.strip().upper().startswith("INSERT INTO PROJECT_CHECKER_RUN_PROJECTS")
    ]
    assert [entry[-1] for entry in children] == [_PROJECT]
    # The write belongs to the execution transaction, which commits the run and the action together.
    assert postgres.commits == 0


def test_a_retry_of_the_same_report_writes_the_row_once(
    postgres_store: PostgresProjectCheckerRunStore,
    postgres: _FakePsycopg,
    document: dict[str, Any],
) -> None:
    first = postgres_store.insert(document, actor_user_id="u-audit")
    again = postgres_store.insert(document, actor_user_id="u-audit")
    assert again == first
    assert len([sql for sql, _ in postgres.statements if "INSERT INTO project_checker_runs" in sql]) == 1


def test_re_using_a_run_id_for_different_findings_is_refused(
    postgres_store: PostgresProjectCheckerRunStore, document: dict[str, Any]
) -> None:
    postgres_store.insert(document, actor_user_id="u-audit")
    changed = dict(document)
    changed["overview"] = [{"group": "business_rule", "violations": 4}]
    changed["digest"] = digest_of(changed)
    with pytest.raises(ProjectCheckerPersistenceError) as refusal:
        postgres_store.insert(changed, actor_user_id="u-audit")
    assert refusal.value.code == "PROJECT_CHECKER_RUN_ID_CONFLICT"


def test_only_the_unique_violation_becomes_a_conflict(
    postgres_store: PostgresProjectCheckerRunStore,
    postgres: _FakePsycopg,
    document: dict[str, Any],
) -> None:
    # A concurrent retry reaches the server's key, not the digest read. Negative control beside it:
    # a missing relation must not be reported as somebody else's duplicate run.
    postgres.failing("INSERT INTO project_checker_runs", _ServerError("23505"))
    with pytest.raises(ProjectCheckerPersistenceError) as refusal:
        postgres_store.insert(document, actor_user_id="u-audit")
    assert refusal.value.code == "PROJECT_CHECKER_RUN_ID_CONFLICT"

    postgres.clear_failure()
    postgres.failing("INSERT INTO project_checker_runs", _ServerError("42P01"))
    with pytest.raises(_ServerError):
        postgres_store.insert(document, actor_user_id="u-audit")


def test_a_stored_report_that_no_longer_adds_up_is_reported_not_served(
    postgres_store: PostgresProjectCheckerRunStore,
    postgres: _FakePsycopg,
    document: dict[str, Any],
) -> None:
    postgres_store.insert(document, actor_user_id="u-audit")
    postgres.delegate.execute(
        "UPDATE project_checker_runs SET payload = ? WHERE run_id = ?",
        ('{"contract": "' + CONTRACT_VERSION + '"}', "run-63-0001"),
    )
    with pytest.raises(ProjectCheckerPersistenceError) as refusal:
        postgres_store.get(_TENANT, "run-63-0001")
    assert refusal.value.code == "PROJECT_CHECKER_DIGEST_MISMATCH"


def test_an_empty_run_id_is_refused_on_read_as_well_as_on_write(
    postgres_store: PostgresProjectCheckerRunStore,
    sqlite_store: SQLiteProjectCheckerRunStore,
) -> None:
    for store in (postgres_store, sqlite_store):
        with pytest.raises(ProjectCheckerPersistenceError) as refusal:
            store.get(_TENANT, "   ")
        assert refusal.value.code == "PROJECT_CHECKER_RUN_ID_REQUIRED"
        assert store.get(_TENANT, "run-that-was-never-stored") is None
        assert store.find(_TENANT, "0" * 64) is None
