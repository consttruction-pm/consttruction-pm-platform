"""The 503 boundary must be attributable and must retry a lost connection.

Production answered 26 requests with ``503 SERVICE_UNAVAILABLE`` between
08:32:11Z and 08:37:27Z on 2026-12-09 while 217 requests on the same instance
succeeded. The old boundary printed only ``cubi: request failed
(OperationalError)``, which cannot distinguish a connection ceiling (53300)
from a reaped socket (08006) or a server restart (57P01). These tests pin the
secret-free diagnostic line and the single idempotent retry.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import pytest

from construction_pm.deployment import production_runtime as pr
from construction_pm.deployment.production_runtime import (
    ProductionRuntime,
    _error_signature,
    _is_transient_connection_error,
)


class _Operational(Exception):
    """Stand-in for ``psycopg.OperationalError`` (class name is the signal)."""

    def __init__(self, message: str = "", *, sqlstate: str = "") -> None:
        super().__init__(message)
        if sqlstate:
            self.sqlstate = sqlstate


class _Pool:
    def stats(self) -> dict[str, int]:
        return {"max": 2, "pooled": 2, "live": 3, "idle": 0}


def _runtime(app: Any) -> ProductionRuntime:
    runtime = ProductionRuntime.__new__(ProductionRuntime)
    runtime.pool = _Pool()  # type: ignore[assignment]
    runtime.web_app = app

    @contextmanager
    def _request() -> Iterator[None]:
        yield

    runtime._request = _request  # type: ignore[method-assign]
    return runtime


def _start_response_holder():
    calls: list[tuple[str, list[tuple[str, str]]]] = []

    def start_response(status: str, headers: list[tuple[str, str]]) -> Any:
        calls.append((status, headers))
        return lambda data: None

    return start_response, calls


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(
        pr.time, "sleep", lambda seconds: slept.append(seconds), raising=True
    )
    yield slept


def test_signature_reports_sqlstate_without_the_message() -> None:
    error = _Operational(
        'connection to server at "db.internal.supabase.co" failed: '
        "FATAL: sorry, too many clients already",
        sqlstate="53300",
    )

    signature = _error_signature(error)

    assert signature == "_Operational:53300"
    for secret in ("db.internal.supabase.co", "postgres", "password", "too many clients"):
        assert secret not in signature


def test_signature_walks_the_cause_chain() -> None:
    cause = _Operational("socket closed", sqlstate="08006")
    error = RuntimeError("request failed")
    error.__cause__ = cause

    assert _error_signature(error) == "RuntimeError|_Operational:08006"


def test_only_connection_class_failures_are_transient() -> None:
    import psycopg

    assert _is_transient_connection_error(_Operational("ceiling", sqlstate="53300"))
    assert _is_transient_connection_error(_Operational("shutdown", sqlstate="57P01"))
    assert _is_transient_connection_error(_Operational("dropped", sqlstate="08006"))
    # The real psycopg classes carry no SQLSTATE for a socket close or a connect
    # timeout, so the class itself has to be enough.
    assert _is_transient_connection_error(psycopg.OperationalError("connection already closed"))
    assert _is_transient_connection_error(psycopg.InterfaceError("connection not open"))
    assert not _is_transient_connection_error(_Operational("nope", sqlstate="23505"))
    assert not _is_transient_connection_error(ValueError("bug"))
    # A definite non-connection SQLSTATE on the raised error is never retried,
    # even when an inner cause looks like a connection failure: only idempotent
    # methods reach the retry, and a 23505 replay would be a second write.
    mixed = _Operational("constraint", sqlstate="23505")
    mixed.__cause__ = psycopg.OperationalError("connection already closed")
    assert _is_transient_connection_error(mixed) is False


def test_idempotent_request_is_retried_once_after_a_lost_connection(
    capsys: pytest.CaptureFixture[str],
) -> None:
    attempts: list[int] = []

    def app(environ: Any, start_response: Any) -> list[bytes]:
        attempts.append(len(attempts) + 1)
        if len(attempts) == 1:
            raise _Operational("connection to server failed", sqlstate="08006")
        start_response("200 OK", [("Content-Type", "application/json")])
        return [b"{}"]

    runtime = _runtime(app)
    start_response, calls = _start_response_holder()

    body = runtime({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/session"}, start_response)

    assert body == [b"{}"]
    assert len(attempts) == 2
    assert calls[0][0] == "200 OK"
    logged = capsys.readouterr().err
    assert "cubi: request failed (_Operational) signature=_Operational:08006" in logged
    assert "method=GET path=/api/session" in logged
    assert "attempt=1 retry=1" in logged
    assert "live=3 pooled=2 idle=0 max=2" in logged
    assert "connection to server failed" not in logged


def test_write_is_never_retried(capsys: pytest.CaptureFixture[str]) -> None:
    attempts: list[int] = []

    def app(environ: Any, start_response: Any) -> list[bytes]:
        attempts.append(1)
        raise _Operational("peer closed", sqlstate="08006")

    runtime = _runtime(app)
    start_response, calls = _start_response_holder()

    body = runtime(
        {"REQUEST_METHOD": "POST", "PATH_INFO": "/api/projects"}, start_response
    )

    assert body == [b'{"code":"SERVICE_UNAVAILABLE","status":"not_ready"}']
    assert len(attempts) == 1
    assert calls[0][0] == "503 Service Unavailable"
    assert "attempt=1 retry=0" in capsys.readouterr().err


def test_non_transient_failure_is_not_retried(capsys: pytest.CaptureFixture[str]) -> None:
    attempts: list[int] = []

    def app(environ: Any, start_response: Any) -> list[bytes]:
        attempts.append(1)
        raise _Operational("duplicate key", sqlstate="23505")

    runtime = _runtime(app)
    start_response, calls = _start_response_holder()

    runtime({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/projects"}, start_response)

    assert len(attempts) == 1
    assert calls[0][0] == "503 Service Unavailable"
    assert "signature=_Operational:23505" in capsys.readouterr().err


def test_request_that_already_started_a_response_is_not_replayed() -> None:
    attempts: list[int] = []

    def app(environ: Any, start_response: Any) -> list[bytes]:
        attempts.append(1)
        start_response("200 OK", [("Content-Type", "application/json")])
        raise _Operational("commit failed", sqlstate="08006")

    runtime = _runtime(app)
    start_response, calls = _start_response_holder()

    body = runtime({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/session"}, start_response)

    # The app already put headers on the wire, so replaying it would double the
    # side effects; the boundary still fails closed with the 503 body.
    assert len(attempts) == 1
    assert body == [b'{"code":"SERVICE_UNAVAILABLE","status":"not_ready"}']
    assert [status for status, _headers in calls] == ["200 OK", "503 Service Unavailable"]


# --- connect-time refusals state no SQLSTATE --------------------------------
# libpq raises a connection failure from its error text with no PGresult behind
# it, so ``sqlstate`` and ``pgcode`` are both empty for exactly the failure the
# 08:32Z window needs attributed. Both strings below are the verbatim output of a
# refusal reproduced against a local PostgreSQL 16 cluster whose role carries
# ``CONNECTION LIMIT 2``; the reason token is recovered from such phrases.

CEILING_MESSAGE = (
    'connection failed: connection to server at "127.0.0.1", port 55579 failed: '
    'FATAL:  too many connections for role "probe_lim"'
)
AUTH_MESSAGE = (
    'connection failed: connection to server at "db.internal.supabase.co", port 5432 failed: '
    'FATAL:  password authentication failed for user "postgres"'
)


def test_role_ceiling_refusal_is_attributed_from_its_message() -> None:
    import psycopg

    error = psycopg.OperationalError(CEILING_MESSAGE)
    # The gap this test pins: a real connect-time refusal carries no SQLSTATE.
    assert not getattr(error, "sqlstate", "")

    signature = _error_signature(error)

    assert signature == "OperationalError:53300:role-connection-limit"
    assert _is_transient_connection_error(error)
    for secret in ("127.0.0.1", "55579", "probe_lim"):
        assert secret not in signature


def test_server_wide_and_startup_refusals_get_their_own_tokens() -> None:
    import psycopg

    cases = {
        "FATAL:  sorry, too many clients already": "53300:server-connection-limit",
        'FATAL:  too many connections for database "cubi"': (
            "53300:database-connection-limit"
        ),
        "FATAL:  remaining connection slots are reserved for non-replication "
        "superuser connections": "53300:connection-slots-reserved",
        "FATAL:  the database system is starting up": "57P03:server-starting",
        "FATAL:  the database system is shutting down": "57P01:server-shutting-down",
        "server closed the connection unexpectedly": "08006:peer-closed",
        "could not connect to server: Connection refused": "08001:connect-refused",
    }

    for text, token in cases.items():
        signature = _error_signature(psycopg.OperationalError(text))
        assert signature == f"OperationalError:{token}", text


def test_configuration_refusals_are_attributed_but_never_replayed() -> None:
    import psycopg

    auth = psycopg.OperationalError(AUTH_MESSAGE)

    assert _error_signature(auth) == "OperationalError:28P01:authentication-failed"
    assert _is_transient_connection_error(auth) is False
    unknown = psycopg.OperationalError('FATAL:  database "cubi" does not exist')
    assert _error_signature(unknown) == "OperationalError:3D000:database-unknown"
    assert _is_transient_connection_error(unknown) is False


def test_ceiling_refusal_reaches_the_log_with_its_recovered_reason(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import psycopg

    attempts: list[int] = []

    def app(environ: Any, start_response: Any) -> list[bytes]:
        attempts.append(1)
        if len(attempts) == 1:
            raise psycopg.OperationalError(CEILING_MESSAGE)
        start_response("200 OK", [("Content-Type", "application/json")])
        return [b"{}"]

    runtime = _runtime(app)
    start_response, calls = _start_response_holder()

    runtime({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/session"}, start_response)

    assert len(attempts) == 2
    assert calls[-1][0] == "200 OK"
    error_log = capsys.readouterr().err
    assert "signature=OperationalError:53300:role-connection-limit" in error_log
    assert "attempt=1 retry=1" in error_log
    assert "probe_lim" not in error_log
