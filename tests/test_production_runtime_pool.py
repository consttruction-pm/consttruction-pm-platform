"""The request connection pool must never hand a request a dead socket.

A warm serverless instance is frozen between requests and its PostgreSQL
connection can be closed by the peer while frozen. The pool used to trust
psycopg's ``closed`` flag, which only changes after I/O, so the next request's
first statement raised ``OperationalError`` and the boundary answered ``503``.
"""

from __future__ import annotations

import threading
import time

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


# --- connection budget -----------------------------------------------------
# The 08:32-08:37Z production window failed 26 requests with OperationalError
# while already-open connections kept serving. Every request past ``max_size``
# used to open an untracked server connection, so a parallel report fan-out
# could push PostgreSQL past its connection ceiling. The pool now counts and
# bounds those burst connections.


def _counting_pool(max_size: int = 1):
    pool = _pool(max_size=max_size)
    opened: list[_FakeConnection] = []

    def _connect() -> _FakeConnection:
        connection = _FakeConnection()
        opened.append(connection)
        return connection

    pool._connect = _connect  # type: ignore[method-assign]
    return pool, opened


def test_overflow_connections_are_counted_in_stats() -> None:
    pool, opened = _counting_pool(max_size=1)

    first = pool.acquire()   # pooled slot
    second = pool.acquire()  # burst slot, charged to the overflow budget

    assert len(opened) == 2
    assert pool.stats() == {"max": 1, "pooled": 1, "live": 2, "idle": 0}
    assert first is not second


def test_overflow_connection_is_closed_instead_of_parked() -> None:
    pool, opened = _counting_pool(max_size=1)
    pooled = pool.acquire()
    overflow = pool.acquire()

    pool.release(overflow, healthy=True)
    pool.release(pooled, healthy=True)

    # The burst connection returns its server slot with its request; only the
    # pooled one stays warm.
    assert overflow.close_calls == 1
    assert pooled.close_calls == 0
    assert pool.stats() == {"max": 1, "pooled": 1, "live": 1, "idle": 1}


def test_released_slot_is_preferred_over_another_new_connection() -> None:
    pool, opened = _counting_pool(max_size=1)
    pooled = pool.acquire()
    overflow = pool.acquire()  # pool + overflow budget are now busy

    def _release_later() -> None:
        time.sleep(0.05)
        pool.release(pooled, healthy=True)

    thread = threading.Thread(target=_release_later)
    thread.start()
    try:
        third = pool.acquire()
    finally:
        thread.join()

    # The wait for a free slot beat the deadline, so no third connection opened.
    assert third is pooled
    assert len(opened) == 2


def test_budget_still_falls_back_to_a_connection_after_the_wait() -> None:
    pool, opened = _counting_pool(max_size=1)
    pool._SLOT_WAIT_SECONDS = 0.0  # type: ignore[attr-defined]
    pool.acquire()
    pool.acquire()

    third = pool.acquire()

    # Damping must never turn a slow request into a failed one.
    assert third is not None
    assert len(opened) == 3
    pool.release(third, healthy=True)
    assert pool.stats()["live"] == 2


def test_unhealthy_pooled_connection_frees_its_slot() -> None:
    pool, _opened = _counting_pool(max_size=2)
    first = pool.acquire()
    second = pool.acquire()
    pool.release(first, healthy=False)
    pool.release(second, healthy=False)

    assert pool.stats() == {"max": 2, "pooled": 0, "live": 0, "idle": 0}
