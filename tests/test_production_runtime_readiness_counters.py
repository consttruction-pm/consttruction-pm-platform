"""Readiness must report connection pressure, not just a green light.

Between 08:32:11Z and 08:37:27Z on 2026-12-09 the production instance answered new
requests with ``503`` while `/api/health/ready` stayed healthy, and the only trace of
the connection layer was a runtime log line. Vercel's hobby plan retains those logs for
roughly 40 minutes, so the window could later be counted but never attributed. These
tests pin the four pool counters into the readiness body on every path, and pin that
the counters can never carry connection secrets or break the probe.
"""

from __future__ import annotations

from typing import Any

import pytest

from construction_pm.deployment.production_runtime import ProductionRuntime

COUNTERS = {"max": 2, "pooled": 1, "live": 2, "idle": 0}


class _Report:
    ok = True
    ledger_version = 47
    table_count = 141
    drift: dict[str, Any] = {"structural": []}


class _Connection:
    def __init__(self, *, broken: bool = False) -> None:
        self.broken = broken
        self.rolled_back = False

    def execute(self, sql: str) -> "_Connection":
        if self.broken:
            raise RuntimeError("server closed the connection unexpectedly")
        return self

    def fetchone(self) -> tuple[int]:
        return (1,)

    def rollback(self) -> None:
        self.rolled_back = True


class _Pool:
    def __init__(
        self, *, acquire_error: Exception | None = None, probe_broken: bool = False
    ) -> None:
        self.acquire_error = acquire_error
        self.probe_broken = probe_broken
        self.released: list[tuple[_Connection, bool]] = []

    def stats(self) -> dict[str, int]:
        return dict(COUNTERS)

    def acquire(self) -> _Connection:
        if self.acquire_error is not None:
            raise self.acquire_error
        return _Connection(broken=self.probe_broken)

    def release(self, connection: _Connection, *, healthy: bool) -> None:
        self.released.append((connection, healthy))


class _BrokenPool(_Pool):
    def stats(self) -> dict[str, int]:
        raise RuntimeError('connection to server at "db.internal" FATAL: bad user')


def _runtime(
    *,
    pool: Any = None,
    initialize_error: Exception | None = None,
) -> ProductionRuntime:
    runtime = ProductionRuntime.__new__(ProductionRuntime)
    if pool is None:
        pool = _Pool()
    runtime.pool = pool  # type: ignore[assignment]
    runtime.migration_report = _Report()  # type: ignore[attr-defined]

    def _initialize() -> None:
        if initialize_error is not None:
            raise initialize_error

    runtime._initialize = _initialize  # type: ignore[method-assign]
    return runtime


def _error_log(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().err


def test_ready_payload_carries_the_counters() -> None:
    runtime = _runtime()

    payload = runtime._readiness()

    assert payload["status"] == "ready"
    assert payload["pool"] == COUNTERS
    assert payload["schema"]["version"] == 47


def test_acquire_failure_reports_counters_in_body_and_log(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import psycopg

    pool = _Pool(
        acquire_error=psycopg.OperationalError(
            'connection failed: connection to server at "127.0.0.1", port 55579 failed: '
            'FATAL:  too many connections for role "probe_lim"'
        )
    )

    payload = _runtime(pool=pool)._readiness()

    assert payload["status"] == "not_ready"
    assert payload["pool"] == COUNTERS
    logged = _error_log(capsys)
    assert "cubi: readiness acquire failed" in logged
    assert "signature=OperationalError:53300:role-connection-limit" in logged
    assert "'live': 2" in logged


def test_probe_failure_reports_counters_and_discards_the_connection(
    capsys: pytest.CaptureFixture[str],
) -> None:
    pool = _Pool(probe_broken=True)
    runtime = _runtime(pool=pool)

    payload = runtime._readiness()

    assert payload["status"] == "not_ready"
    assert payload["pool"] == COUNTERS
    assert [healthy for _conn, healthy in pool.released] == [False]
    logged = _error_log(capsys)
    assert "cubi: readiness probe failed (RuntimeError)" in logged
    # The reason token is recovered from the message even though a plain
    # RuntimeError carries no SQLSTATE attribute.
    assert "signature=RuntimeError:08006:peer-closed" in logged
    assert "'live': 2" in logged


def test_initialization_failure_still_reports_pressure() -> None:
    payload = _runtime(initialize_error=RuntimeError("migration step 47 failed"))._readiness()

    assert payload["status"] == "not_ready"
    assert payload["pool"] == COUNTERS
    # Every path answers the same mapping. What the last successful boot recorded stays true
    # after a later boot fails - the failure is carried by ``status`` and the counters, not by
    # blanking fields a witness has already learned to read.
    assert set(payload["schema"]) == {"version", "tables", "drift", "migration"}
    assert payload["schema"]["version"] == 47
    assert payload["schema"]["tables"] == 141


def test_counters_never_break_readiness() -> None:
    payload = _runtime(pool=_BrokenPool())._readiness()

    # A failing stats() degrades to an absent-pressure reading, never a red probe.
    assert payload["status"] == "ready"
    assert payload["pool"] == {}


def test_a_structural_explanation_reaches_the_readiness_body_unchanged() -> None:
    class _Drift(_Report):
        drift: dict[str, Any] = {
            "policy": "report",
            "structural": ["structure"],
            "recorded_hash": "421eb7f3d904642b",
            "current_hash": "0bf5edcddbf59896",
            "structural_diff": {
                "status": "named",
                "added": ["cubi_timesheet"],
                "removed": [],
                "changed": ["cubi_activity"],
            },
        }

    runtime = _runtime()
    runtime.migration_report = _Drift()  # type: ignore[attr-defined]

    payload = runtime._readiness()

    # Readiness forwards the report's mapping verbatim, so the operator who reads
    # /api/health/ready sees which objects moved instead of two hashes with no names,
    # and an explained divergence under the report policy stays ready.
    assert payload["status"] == "ready"
    assert payload["schema"]["drift"] == _Drift.drift
    assert payload["schema"]["drift"]["structural_diff"]["added"] == ["cubi_timesheet"]


def test_counters_carry_only_the_four_integers() -> None:
    payload = _runtime()._readiness()

    pool = payload["pool"]
    assert set(pool) == {"max", "pooled", "live", "idle"}
    assert all(isinstance(value, int) for value in pool.values())


def test_readiness_body_never_leaks_connection_material() -> None:
    import psycopg

    pool = _Pool(
        acquire_error=psycopg.OperationalError(
            'connection failed: connection to server at "db.internal.supabase.co", '
            'port 5432 failed: FATAL:  password authentication failed for user "postgres"'
        )
    )

    payload = _runtime(pool=pool)._readiness()
    body = str(payload)

    assert payload["pool"] == COUNTERS
    for secret in ("db.internal.supabase.co", "5432", "postgres", "supabase"):
        assert secret not in body
