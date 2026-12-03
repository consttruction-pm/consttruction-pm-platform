"""The request connection pool must never hand a request a dead socket.

A warm serverless instance is frozen between requests and its PostgreSQL
connection can be closed by the peer while frozen. The pool used to trust
psycopg's ``closed`` flag, which only changes after I/O, so the next request's
first statement raised ``OperationalError`` and the boundary answered ``503``.
"""

from __future__ import annotations

import pytest

from construction_pm.deployment.production_runtime import PostgresConnectionPool


class _FakeConnection:
    def __init__(self, *, usable: bool = True) -> None:
        self.usable = usable
        self.closed = False
        self.broken = False
        self.executed: list[str] = []
        self.rolled_back = 0
        self.close_calls = 0

    def execute(self, sql: str, params: tuple[object, ...] = ()):
        if not self.usable:
            raise RuntimeError("server closed the connection unexpectedly")
        self.executed.append(sql)
        return self

    def fetchone(self):
        return (1,)

    def rollback(self) -> None:
        self.rolled_back += 1

    def close(self) -> None:
        self.close_calls += 1
        self.closed = True


def _pool(max_size: int = 2) -> PostgresConnectionPool:
    return PostgresConnectionPool(
        "postgresql://example/db", max_size=max_size, connect_timeout=1
    )


def test_live_idle_connection_is_reused_after_a_probe() -> None:
    pool = _pool()
    idle = _FakeConnection()
    pool._idle = [idle]
    pool._created = 1

    assert pool.acquire() is idle
    # The probe ran and left the connection in an idle transaction.
    assert idle.executed == ["SELECT 1"]
    assert idle.rolled_back == 1


def test_dead_idle_connection_is_discarded_and_replaced(monkeypatch) -> None:
    pool = _pool()
    dead = _FakeConnection(usable=False)
    pool._idle = [dead]
    pool._created = 1
    fresh = _FakeConnection()

    def _connect():
        return fresh

    monkeypatch.setattr(pool, "_connect", _connect)

    assert pool.acquire() is fresh
    assert dead.close_calls == 1
    # The dead socket freed its slot instead of consuming the pool's budget.
    assert pool._created == 1


def test_closed_connection_is_not_probed(monkeypatch) -> None:
    pool = _pool()
    closed = _FakeConnection()
    closed.closed = True
    pool._idle = [closed]
    pool._created = 1
    fresh = _FakeConnection()
    monkeypatch.setattr(pool, "_connect", lambda: fresh)

    assert pool.acquire() is fresh
    assert closed.executed == []
    assert fresh.executed == []
