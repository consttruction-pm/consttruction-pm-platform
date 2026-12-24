"""The operator registration that answers 500 on the served deployment, pinned with and without a server.

``POST /api/oauth/admin/register`` returned HTTP 500 ``{"error": "server_error"}`` on the served
preview while every route-level test in ``tests/test_oauth_routes.py`` stayed green. The split is the
dialect, not the logic. ``_SqlOAuthStore.save_client`` shares one INSERT between the two stores, but the
table it writes is not the same shape on both sides: the SQLite DDL declares ``confidential INTEGER NOT
NULL DEFAULT 0`` (``oauth_store.py:64``) and the PostgreSQL DDL declares ``confidential BOOLEAN NOT NULL
DEFAULT FALSE`` (``oauth_store.py:514``), while the bind was ``1 if client.confidential else 0``. psycopg
3 types a Python ``int`` as ``int2`` (``psycopg/types/numeric.py:123``), and PostgreSQL has no assignment
cast from an integer to ``boolean``, so the INSERT raises ``42804 DatatypeMismatch`` and the OAuth
transport's catch-all (``http/oauth_routes.py`` ``except Exception``) turns it into exactly that 500. The
rest of the same statement is unaffected because psycopg 3 sends ``str`` as ``unknown``, which is why the
ISO timestamps into ``TIMESTAMPTZ`` columns work - and why the SQLite-only tests cannot see either
problem, since ``BOOLEAN`` there has numeric affinity and swallows an integer.

The platform's own convention is the control group: every other PostgreSQL flag in this repository is
declared INTEGER and bound as an integer (``cost_postgres.py:52``, ``administration_persistence.py:1991``),
so ``oauth_clients`` is the one table where the shared statement and the created column disagree. The fix
therefore stays on the bind rather than widening the DDL: an existing deployment already has the column
as BOOLEAN, and ``CREATE TABLE IF NOT EXISTS`` would never alter it.

Two witnesses follow. The first needs no server and fails on any bind that does not match the column
types the store itself creates, so a future BOOLEAN column is covered too. The second runs the real
``PostgresOAuthStore`` against a real PostgreSQL when a DSN is configured (CI provides one) and skips
otherwise.
"""

import inspect
import os
import uuid
from datetime import datetime, timezone

import pytest

from construction_pm.oauth_authorization import OAuthClient
from construction_pm.oauth_store import _COLUMNS, PostgresOAuthStore

CALLBACK = "http://127.0.0.1:52425/oauth/callback"


def _client(**overrides) -> OAuthClient:
    fields = dict(
        client_id="cubi-probe-connector",
        client_name="Probe connector",
        redirect_uris=(CALLBACK,),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    fields.update(overrides)
    return OAuthClient(**fields)


class _Recorder:
    """Records the statements a store would run, so the bind types can be inspected directly."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, statement, params=()):
        self.calls.append((statement, tuple(params)))
        return self

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    def commit(self) -> None:
        pass

    def insert_into(self, table: str) -> tuple[str, tuple]:
        for statement, params in self.calls:
            if statement.startswith(f"INSERT INTO {table}"):
                return statement, params
        raise AssertionError(f"no INSERT into {table} was attempted: {self.calls}")


def _declared_column_types(table: str) -> dict[str, str]:
    """The column types ``PostgresOAuthStore.initialize()`` actually creates for ``table``."""

    source = inspect.getsource(PostgresOAuthStore.initialize)
    body = source.split(f"CREATE TABLE IF NOT EXISTS {table} (", 1)[1].split("\n            )", 1)[0]
    declared: dict[str, str] = {}
    for line in body.splitlines():
        words = line.strip().rstrip(",").split()
        if len(words) >= 2 and words[0].upper() not in {"PRIMARY", "UNIQUE", "CONSTRAINT", "CHECK"}:
            declared[words[0]] = words[1].upper()
    return declared


@pytest.mark.parametrize("confidential", [False, True])
def test_save_client_binds_values_postgres_will_accept(confidential: bool) -> None:
    """Every bound value must match the type of the column the same store creates.

    PostgreSQL rejects an integer-typed parameter for a BOOLEAN column (42804), which is what the
    served registration died on; SQLite accepts it silently, which is why no SQLite test caught it.
    """

    recorder = _Recorder()
    client = _client(
        confidential=confidential,
        token_endpoint_auth_method="client_secret_post" if confidential else "none",
    )
    PostgresOAuthStore(recorder).save_client(client, secret_hash=None)

    _statement, params = recorder.insert_into("oauth_clients")
    declared = _declared_column_types("oauth_clients")
    assert len(params) == len(_COLUMNS)
    offenders = []
    for column, value in zip(_COLUMNS, params):
        if value is None:
            continue
        kind = declared[column]
        if kind == "BOOLEAN" and not isinstance(value, bool):
            offenders.append(f"{column} is BOOLEAN, bound {type(value).__name__} {value!r}")
        elif kind in {"TEXT", "VARCHAR"} and not isinstance(value, str):
            offenders.append(f"{column} is {kind}, bound {type(value).__name__} {value!r}")
        elif kind.startswith("TIMESTAMP") and not isinstance(value, str):
            offenders.append(f"{column} is {kind}, bound {type(value).__name__} {value!r}")
    assert not offenders, (
        "oauth_clients bind types disagree with the PostgreSQL DDL: " + "; ".join(offenders)
    )


def test_sqlite_and_postgres_share_one_confidential_reading() -> None:
    """The INTEGER-vs-BOOLEAN difference must not leak into how the flag is read back.

    ``find_client`` coerces with ``bool(...)``, so SQLite's 1/0 and PostgreSQL's t/f both answer a bool;
    a bind that only works on one side would make this assertion meaningless rather than red, so the
    recorded SQLite bind is checked to be a bool too.
    """

    from construction_pm.oauth_store import SQLiteOAuthStore

    recorder = _Recorder()
    SQLiteOAuthStore(recorder).save_client(_client(), secret_hash=None)
    _statement, params = recorder.insert_into("oauth_clients")
    stored = dict(zip(_COLUMNS, params))
    assert isinstance(stored["confidential"], bool)
    assert bool(stored["confidential"]) is False


def _connection():
    dsn = os.getenv("P6_TEST_POSTGRES_DSN") or os.getenv("CONSTRUCTION_PM_POSTGRES_DSN")
    if not dsn:
        pytest.skip("PostgreSQL DSN is not configured")
    psycopg = pytest.importorskip("psycopg")
    return psycopg.connect(dsn)


@pytest.mark.postgres
def test_public_operator_client_round_trips_on_real_postgres() -> None:
    """The served registration, end to end, against the engine the deployment uses."""

    public_id = f"cubi-probe-{uuid.uuid4().hex[:12]}"
    secret_id = f"cubi-probe-{uuid.uuid4().hex[:12]}-conf"
    with _connection() as connection:
        store = PostgresOAuthStore(connection)
        store.initialize()
        try:
            store.save_client(_client(client_id=public_id), secret_hash=None)
            found, secret_hash = store.find_client(public_id)
            assert found.confidential is False
            assert secret_hash is None
            assert found.redirect_uris == (CALLBACK,)
            assert list(found.scopes)

            store.save_client(
                _client(
                    client_id=secret_id,
                    confidential=True,
                    token_endpoint_auth_method="client_secret_post",
                ),
                secret_hash="probe$hash",
            )
            stored, stored_hash = store.find_client(secret_id)
            assert stored.confidential is True
            assert stored_hash == "probe$hash"

            with pytest.raises(Exception):
                store.save_client(_client(client_id=public_id), secret_hash=None)
        finally:
            for client_id in (public_id, secret_id):
                connection.execute("DELETE FROM oauth_clients WHERE client_id=%s", (client_id,))
            connection.commit()
