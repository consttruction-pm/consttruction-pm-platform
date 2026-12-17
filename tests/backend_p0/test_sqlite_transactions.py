"""The savepoint frames of ``SQLiteTransactionManager`` when their isolation point is gone.

Several application stores answer a rejected write with ``connection.rollback()``, and a
few commit or release the shared connection they were handed. Either ends the enclosing
transaction from inside a frame that only opened a ``SAVEPOINT``, so that frame's own
savepoint no longer exists when it exits. Before this behaviour was pinned the manager
raised ``OperationalError: no such savepoint`` and
``http/project_lifecycle_routes.py`` reported that raw error as
``ADMIN_REQUEST_INVALID`` - a 400 on a request whose row had in fact been written. The
case was observed while clearing the Admin Preferences password-policy checkbox after a
409 in the same session (ch. 14 printed p. 72 marks that checkbox by default, so
clearing it is the documented administrator action). These tests pin the quiet exit when
the work was accepted, the fail-closed drop when a frame failed, and - so the fix costs
nothing - the nested-savepoint isolation the backend relies on.
"""

from __future__ import annotations

import sqlite3

import pytest

from construction_pm.backend_p0.transactions import SQLiteTransactionManager


def _connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute("CREATE TABLE row_store (id TEXT PRIMARY KEY, note TEXT)")
    return connection


def _insert(connection: sqlite3.Connection, row_id: str, note: str = "") -> None:
    connection.execute("INSERT INTO row_store VALUES (?, ?)", (row_id, note))


def _rows(connection: sqlite3.Connection) -> list[tuple[str, str]]:
    return connection.execute("SELECT id, note FROM row_store ORDER BY id").fetchall()


def test_an_outer_frame_owns_the_transaction_and_commits_it() -> None:
    """The plain case is unchanged: one BEGIN, one commit, no savepoint."""

    connection = _connection()
    manager = SQLiteTransactionManager(connection)

    with manager.transaction():
        _insert(connection, "kept")

    assert _rows(connection) == [("kept", "")]


def test_a_failed_inner_savepoint_keeps_the_outer_work() -> None:
    """The isolation the backend depends on is untouched: a nested frame that raises
    loses only its own rows, and the exception still propagates."""

    connection = _connection()
    manager = SQLiteTransactionManager(connection)

    with manager.transaction():
        _insert(connection, "outer")
        with pytest.raises(RuntimeError):
            with manager.transaction():
                _insert(connection, "inner")
                raise RuntimeError("the nested write was rejected")

    assert _rows(connection) == [("outer", "")]


def test_a_savepoint_whose_transaction_was_committed_below_exits_quietly() -> None:
    """The reported case: the store committed the shared connection, so the frame's
    savepoint is gone and its accepted work must not become an error response."""

    connection = _connection()
    manager = SQLiteTransactionManager(connection)

    with manager.transaction():
        with manager.transaction():
            _insert(connection, "written")
            connection.commit()

    assert _rows(connection) == [("written", "")]
    assert not connection.in_transaction


def test_a_released_savepoint_on_a_failing_frame_drops_the_transaction() -> None:
    """Ancestor released the savepoint (merging the work upward) and the frame then
    failed: with no isolation point left, nothing of that frame is kept."""

    connection = _connection()
    manager = SQLiteTransactionManager(connection)

    with pytest.raises(RuntimeError):
        with manager.transaction():
            with manager.transaction():
                _insert(connection, "partial")
                connection.execute("RELEASE SAVEPOINT backend_p0_sp_1")
                raise RuntimeError("the frame failed after its savepoint was merged")

    assert _rows(connection) == []
    assert not connection.in_transaction


def test_a_rolled_back_transaction_below_the_owner_does_not_raise_again() -> None:
    """A store that answered a conflict by rolling the shared connection back leaves the
    owner frame with nothing to finish; the frame must stay quiet."""

    connection = _connection()
    manager = SQLiteTransactionManager(connection)

    with manager.transaction():
        _insert(connection, "lost")
        connection.rollback()

    assert _rows(connection) == []


def test_an_unrelated_operational_error_still_surfaces() -> None:
    """The guard covers a missing savepoint only; a real SQL fault inside a frame is
    never swallowed."""

    connection = _connection()
    manager = SQLiteTransactionManager(connection)

    with pytest.raises(sqlite3.OperationalError) as error:
        with manager.transaction():
            connection.execute("SELECT * FROM table_that_does_not_exist")

    assert "no such table" in str(error.value)
