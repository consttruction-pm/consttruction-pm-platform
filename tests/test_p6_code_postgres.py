"""The tenant-wide code read on the engine the deployment runs.

Two kinds of leg live here on purpose.

The scripted legs need no database. They hand the repository a connection that records the
statement and answers with the column shape `PostgresP6CodeRepository` selects, so the claim
they test - that `list()` returns the definitions it read, and not the implicit `None` a body
that stops at an `if` returns - is judged on every `test (3.11|3.12|3.13)` leg in CI, with no
DSN anywhere in sight. A fix covered only by a live leg is a fix gated only where the runner
happens to have a server: that is how the SQLite/Postgres split in this file's subject class
stayed shut for three months (`dfe3b70b92`, 2026-09-28) while the sibling assignment repository's
own list was exercised on both engines (tests/test_p6_code_assignment_postgres.py:72,84).

The `postgres`-marked legs then repeat the claim against a real server, because a scripted
connection cannot prove the SQL is valid, cannot prove `ORDER BY code_id` orders, and cannot
prove the tenant and revision filters hold. They skip on a box without `P6_TEST_POSTGRES_DSN`,
and that skip is a booked fact rather than a pass: the decision entry for this unit states which
legs ran where.
"""

import json
import os
import sqlite3
import uuid

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_code_repository import (
    P6CodeDefinition,
    P6CodePersistenceError,
    P6CodeValue,
    PostgresP6CodeRepository,
    SQLiteP6CodeRepository,
)


def _row(code_id: str, revision: int = 1, subject_area: str = "Activity") -> tuple:
    payload = [["a", "A", None], ["b", "B", "second"]]
    return (
        revision,
        code_id,
        code_id.title(),
        subject_area,
        "PROJECT",
        "k",
        json.dumps(payload, separators=(",", ":")),
    )


class _ScriptedConnection:
    """Answers a SELECT with rows and records every statement, so a leg can read the SQL back."""

    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def execute(self, query, params=None):
        self.calls.append((query, params))
        rows = list(self.rows)

        class _Cursor:
            def fetchall(self):
                return rows

            def fetchone(self):
                return rows[0] if rows else None

        return _Cursor()


def _definition(scope: BackendScope, code_id: str = "ACT_TYPE", name: str = "Activity Type") -> P6CodeDefinition:
    return P6CodeDefinition(
        scope,
        code_id,
        name,
        "Activity",
        "PROJECT",
        "project-1",
        (P6CodeValue("a", "Task", "a task"), P6CodeValue("b", "Milestone")),
    )


# ------------------------------------------------------------ scripted legs: no DSN, run on every test job


def test_scripted_postgres_list_returns_definitions_not_none():
    repo = PostgresP6CodeRepository(_ScriptedConnection([_row("ACT_TYPE"), _row("DISC_TYPE")]))
    result = repo.list(BackendScope("t", "p", 1))
    assert result is not None, "list() answered None, which every caller unpacks and crashes on"
    assert isinstance(result, tuple)
    assert [item.code_id for item in result] == ["ACT_TYPE", "DISC_TYPE"]
    # The row shape is read, not guessed: values_json has to come back as real values.
    assert [v.value for v in result[0].values] == ["A", "B"]
    assert [v.description for v in result[0].values] == [None, "second"]


def test_scripted_postgres_list_bounds_the_query_on_revision_and_orders():
    conn = _ScriptedConnection([_row("ACT_TYPE")])
    PostgresP6CodeRepository(conn).list(BackendScope("tenant-x", "project-y", 7))
    query, params = conn.calls[-1]
    assert params == ("tenant-x", "project-y", 7), params
    assert "ORDER BY code_id" in query, query
    assert "project_revision=%s" in query, query


def test_scripted_postgres_list_refuses_a_blank_subject_area_like_sqlite_does():
    with pytest.raises(P6CodePersistenceError, match="INVALID_SUBJECT_AREA"):
        PostgresP6CodeRepository(_ScriptedConnection([])).list(BackendScope("t", "p", 1), subject_area="   ")
    with pytest.raises(P6CodePersistenceError, match="INVALID_SUBJECT_AREA"):
        SQLiteP6CodeRepository(sqlite3.connect(":memory:")).list(BackendScope("t", "p", 1), subject_area="")


def test_scripted_postgres_list_of_nothing_is_an_empty_tuple():
    result = PostgresP6CodeRepository(_ScriptedConnection([])).list(BackendScope("t", "p", 1))
    assert result == (), result


# ------------------------------------------------------------ live legs: a real server, or they skip


def _dsn():
    dsn = os.getenv("P6_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("P6_TEST_POSTGRES_DSN is not configured")
    psycopg = pytest.importorskip("psycopg")
    return dsn, psycopg


@pytest.mark.postgres
def test_postgres_list_returns_the_definitions_it_stored():
    dsn, psycopg = _dsn()
    suffix = uuid.uuid4().hex
    scope = BackendScope(f"tenant-list-{suffix}", f"project-list-{suffix}", 1)
    with psycopg.connect(dsn) as connection:
        repo = PostgresP6CodeRepository(connection)
        repo.initialize()
        assert repo.list(scope) == ()
        repo.upsert(_definition(scope, "ACT_TYPE"))
        repo.upsert(_definition(scope, "DISC_TYPE", "Discipline Type"))
        listed = repo.list(scope)
        assert [item.code_id for item in listed] == ["ACT_TYPE", "DISC_TYPE"]
        # A filter that silently ignores its argument is the same class of lie as None.
        assert [item.code_id for item in repo.list(scope, subject_area="Activity")] == ["ACT_TYPE", "DISC_TYPE"]
        assert repo.list(scope, subject_area="Resource") == ()
        with pytest.raises(P6CodePersistenceError, match="INVALID_SUBJECT_AREA"):
            repo.list(scope, subject_area=" ")
        connection.rollback()


@pytest.mark.postgres
def test_postgres_list_is_scoped_by_tenant_and_revision():
    dsn, psycopg = _dsn()
    suffix = uuid.uuid4().hex
    scope = BackendScope(f"tenant-scope-{suffix}", f"project-scope-{suffix}", 1)
    other_tenant = BackendScope(f"other-{suffix}", scope.project_id, 1)
    with psycopg.connect(dsn) as connection:
        repo = PostgresP6CodeRepository(connection)
        repo.initialize()
        repo.upsert(_definition(scope))
        assert repo.list(scope) != ()
        assert repo.list(other_tenant) == ()
        assert repo.list(BackendScope(scope.tenant_id, scope.project_id, 2)) == ()
        connection.rollback()


@pytest.mark.postgres
def test_postgres_and_sqlite_list_agree_on_the_same_records():
    """The cross-engine claim this repair rests on: same rows in, same definitions out."""

    dsn, psycopg = _dsn()
    suffix = uuid.uuid4().hex
    scope = BackendScope(f"tenant-pair-{suffix}", f"project-pair-{suffix}", 1)
    items = (_definition(scope, "ACT_TYPE"), _definition(scope, "DISC_TYPE", "Discipline Type"))
    with psycopg.connect(dsn) as connection:
        repo = PostgresP6CodeRepository(connection)
        repo.initialize()
        for item in items:
            repo.upsert(item)
        postgres_rows = repo.list(scope)
        connection.rollback()

    lite = SQLiteP6CodeRepository(sqlite3.connect(":memory:"))
    for item in items:
        lite.upsert(item)

    assert postgres_rows == lite.list(scope), postgres_rows
    assert [v.description for v in postgres_rows[0].values] == ["a task", None]


# -------------------------------------------------- scripted legs for the edit verb (D-739)


def _stored_row(revision=7, name="Activity Type", subject_area="Activity", scope_kind="PROJECT",
                scope_key="project-1", values=(["a", "Task", "a task", "#0000FF"],)):
    """The six columns `update` selects, in the order it reads them."""

    return (revision, name, subject_area, scope_kind, scope_key,
            json.dumps(values, separators=(",", ":")))


def _edited() -> P6CodeDefinition:
    """The same row the scripted read describes, with its name and one colour changed."""

    return P6CodeDefinition(
        BackendScope("t", "p", 7), "ACT_TYPE", "Activity Kind", "Activity", "PROJECT", "project-1",
        (P6CodeValue("a", "Task", "a task", "#FF8800"), P6CodeValue("b", "Milestone")),
    )


def _updates(conn):
    return [query for query, _ in conn.calls if query.strip().startswith("UPDATE")]


def test_scripted_postgres_update_binds_the_key_and_stores_the_colour():
    """The engine the deployment runs has to write the edited row, not merely read it.

    The UPDATE sets name and values_json and binds tenant, project and code_id - the revision is
    compared, never written, so a shared row keeps the revision every project reads it at.
    """

    conn = _ScriptedConnection([_stored_row()])
    assert PostgresP6CodeRepository(conn).update(_edited()).name == "Activity Kind"
    assert len(_updates(conn)) == 1, conn.calls
    query, params = conn.calls[-1]
    assert "SET name=%s" in query and "values_json=%s" in query, query
    assert params[0] == "Activity Kind"
    assert json.loads(params[1]) == [["a", "Task", "a task", "#FF8800"],
                                     ["b", "Milestone", None, "#0000FF"]]
    assert params[2:] == ("t", "p", "ACT_TYPE"), params
    # The read that precedes it is bounded on the same three columns the UPDATE binds.
    assert conn.calls[0][1] == ("t", "p", "ACT_TYPE"), conn.calls[0][1]


def test_scripted_postgres_update_refuses_before_it_writes():
    """Each of the three refusals answers with no UPDATE statement in the log.

    A half-applied edit is worse than a refused one: the row would carry the new name and the old
    values, and the window has no way to notice.
    """

    missing = _ScriptedConnection([])
    with pytest.raises(P6CodePersistenceError, match="CODE_DEFINITION_NOT_FOUND"):
        PostgresP6CodeRepository(missing).update(_edited())
    assert _updates(missing) == []

    moved = _ScriptedConnection([_stored_row(subject_area="Resource")])
    with pytest.raises(P6CodePersistenceError, match="IMMUTABLE_CODE_IDENTITY"):
        PostgresP6CodeRepository(moved).update(_edited())
    assert _updates(moved) == []

    stale = _ScriptedConnection([_stored_row(revision=8)])
    with pytest.raises(P6CodePersistenceError, match="REVISION_CONFLICT"):
        PostgresP6CodeRepository(stale).update(_edited())
    assert _updates(stale) == []


def test_scripted_postgres_update_serialises_what_sqlite_stores():
    """One rule, two engines, byte for byte: the guard is shared, the placeholders are not.

    `_update_guard` exists so this cannot drift. A row that reads back differently per engine is the
    class of bug this file's headline leg found in `list()`, and a colour makes it visible in the
    payload rather than only in a return type.
    """

    lite_conn = sqlite3.connect(":memory:")
    lite = SQLiteP6CodeRepository(lite_conn)
    scope = BackendScope("t", "p", 7)
    lite.upsert(_definition(scope, "ACT_TYPE"))
    lite.update(_edited())
    stored = lite_conn.execute(
        "SELECT values_json FROM p6_code_definition WHERE code_id='ACT_TYPE'"
    ).fetchone()[0]

    conn = _ScriptedConnection([_stored_row()])
    PostgresP6CodeRepository(conn).update(_edited())
    assert conn.calls[-1][1][1] == stored, (conn.calls[-1][1][1], stored)
