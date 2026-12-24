"""Durable storage for OAuth 2.1 clients, codes, tokens and standing consent.

The layout mirrors :mod:`construction_pm.identity_session` on purpose: one shared
SQL body with a per-engine ``placeholder``, an opaque credential whose SHA-256
hash is the only thing stored, and a SQLite store for the local preview and the
STDIO server alongside a Postgres store for production.

Single use is enforced where it matters. An authorization code is spent by a
conditional update, so two concurrent redeemers cannot both win, and the row that
loses reports ``invalid_grant``. A refresh token is spent the same way by its
family, so a stolen token cannot be replayed after the real client rotated it.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

from .oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    OAuthClient,
    OAuthError,
    hash_credential,
)


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _time(value: Any) -> datetime:
    if isinstance(value, datetime):
        raw = value
    else:
        raw = datetime.fromisoformat(str(value))
    if raw.tzinfo is None:
        raw = raw.replace(tzinfo=timezone.utc)
    return raw.astimezone(timezone.utc)


def _dump(values: Iterable[str]) -> str:
    return json.dumps(sorted(str(value) for value in values), separators=(",", ":"))


def _load(raw: Any) -> tuple[str, ...]:
    data = json.loads(raw) if raw else []
    if not isinstance(data, list):
        raise OAuthError("invalid_grant", description="Stored scope is unreadable")
    return tuple(str(item) for item in data)


_TABLES_SQLITE = """
CREATE TABLE IF NOT EXISTS oauth_clients (
    client_id TEXT PRIMARY KEY,
    client_name TEXT NOT NULL,
    redirect_uris_json TEXT NOT NULL,
    grant_types_json TEXT NOT NULL,
    response_types_json TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    token_endpoint_auth_method TEXT NOT NULL,
    confidential INTEGER NOT NULL DEFAULT 0,
    secret_hash TEXT,
    created_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS oauth_authorization_code (
    code_hash TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    session_token_hash TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    redirect_uri TEXT NOT NULL,
    code_challenge TEXT NOT NULL,
    code_challenge_method TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    consumed_at TEXT
);
CREATE INDEX IF NOT EXISTS oauth_code_session
    ON oauth_authorization_code (session_token_hash, expires_at);
CREATE TABLE IF NOT EXISTS oauth_token (
    token_hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    family_id TEXT NOT NULL,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    session_token_hash TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS oauth_token_lookup
    ON oauth_token (kind, family_id);
CREATE INDEX IF NOT EXISTS oauth_token_grant
    ON oauth_token (user_id, client_id);
CREATE INDEX IF NOT EXISTS oauth_token_session
    ON oauth_token (session_token_hash);
CREATE TABLE IF NOT EXISTS oauth_client_consent (
    user_id TEXT NOT NULL,
    client_id TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    granted_at TEXT NOT NULL,
    revoked_at TEXT,
    PRIMARY KEY (user_id, client_id)
);
"""

_COLUMNS = (
    "client_id",
    "client_name",
    "redirect_uris_json",
    "grant_types_json",
    "response_types_json",
    "scope_json",
    "token_endpoint_auth_method",
    "confidential",
    "secret_hash",
    "created_at",
    "revoked_at",
)

_TOKEN_COLUMNS = (
    "token_hash",
    "kind",
    "family_id",
    "client_id",
    "user_id",
    "tenant_id",
    "session_token_hash",
    "scope_json",
    "issued_at",
    "expires_at",
    "revoked_at",
)


class _SqlOAuthStore:
    """Shared OAuth grant storage for SQLite and PostgreSQL."""

    placeholder = "?"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        raise NotImplementedError

    def _sql(self, statement: str) -> str:
        if self.placeholder == "?":
            return statement
        return statement.replace("?", self.placeholder)

    def _one(self, statement: str, params: tuple[Any, ...]) -> Any:
        return self.connection.execute(self._sql(statement), params).fetchone()

    def _all(self, statement: str, params: tuple[Any, ...]) -> list[Any]:
        return list(self.connection.execute(self._sql(statement), params).fetchall())

    # -- clients ----------------------------------------------------------
    def save_client(self, client: OAuthClient, *, secret_hash: str | None) -> None:
        existing = self.find_client(client.client_id)
        if existing is not None and existing[0].client_id == client.client_id:
            raise OAuthError("invalid_client", description="client_id already registered")
        self.connection.execute(
            self._sql(
                "INSERT INTO oauth_clients ("
                + ", ".join(_COLUMNS)
                + ") VALUES ("
                + ", ".join(["?"] * len(_COLUMNS))
                + ")"
            ),
            (
                client.client_id,
                client.client_name,
                _dump(client.redirect_uris),
                _dump(client.grant_types),
                _dump(client.response_types),
                _dump(client.scopes),
                client.token_endpoint_auth_method,
                # Bound as a real bool, not ``1 if ... else 0``: the SQLite column is INTEGER and
                # swallows an integer, but PostgreSQL declares ``confidential BOOLEAN`` below and has no
                # assignment cast from the ``int2`` psycopg 3 gives a Python int, so an integer bind
                # makes the operator registration fail with 42804 -> a 500 on the auth surface. SQLite
                # binds a bool as 1/0, so one value serves both dialects.
                bool(client.confidential),
                secret_hash,
                client.created_at or _iso(datetime.now(timezone.utc)),
                client.revoked_at,
            ),
        )
        self.connection.commit()

    def find_client(self, client_id: str) -> tuple[OAuthClient, str | None] | None:
        row = self._one(
            "SELECT " + ", ".join(_COLUMNS) + " FROM oauth_clients WHERE client_id=?",
            (client_id,),
        )
        if row is None:
            return None
        mapping = dict(zip(_COLUMNS, row))
        client = OAuthClient(
            client_id=str(mapping["client_id"]),
            client_name=str(mapping["client_name"]),
            redirect_uris=_load(mapping["redirect_uris_json"]),
            grant_types=_load(mapping["grant_types_json"]),
            response_types=_load(mapping["response_types_json"]),
            scopes=_load(mapping["scope_json"]),
            token_endpoint_auth_method=str(mapping["token_endpoint_auth_method"]),
            confidential=bool(mapping["confidential"]),
            created_at=str(mapping["created_at"]),
            revoked_at=str(mapping["revoked_at"]) if mapping["revoked_at"] else None,
        )
        return client, (str(mapping["secret_hash"]) if mapping["secret_hash"] else None)

    def revoke_client(self, client_id: str, *, now: datetime) -> bool:
        cursor = self.connection.execute(
            self._sql(
                "UPDATE oauth_clients SET revoked_at=? WHERE client_id=? AND revoked_at IS NULL"
            ),
            (_iso(now), client_id),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    # -- codes ------------------------------------------------------------
    def save_code(
        self,
        *,
        code_hash: str,
        client_id: str,
        user_id: str,
        tenant_id: str,
        session_token_hash: str,
        scopes: Sequence[str],
        redirect_uri: str,
        code_challenge: str,
        code_challenge_method: str,
        issued_at: datetime,
        expires_at: datetime,
    ) -> None:
        self.connection.execute(
            self._sql(
                "INSERT INTO oauth_authorization_code (code_hash, client_id, user_id, "
                "tenant_id, session_token_hash, scope_json, redirect_uri, code_challenge, "
                "code_challenge_method, issued_at, expires_at, consumed_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)"
            ),
            (
                code_hash,
                client_id,
                user_id,
                tenant_id,
                session_token_hash,
                _dump(scopes),
                redirect_uri,
                code_challenge,
                code_challenge_method,
                _iso(issued_at),
                _iso(expires_at),
            ),
        )
        self.connection.commit()

    def consume_code(self, *, code_hash: str, now: datetime) -> dict[str, Any] | None:
        """Spend one code exactly once and return what it was bound to."""

        cursor = self.connection.execute(
            self._sql(
                "UPDATE oauth_authorization_code SET consumed_at=? "
                "WHERE code_hash=? AND consumed_at IS NULL AND expires_at>?"
            ),
            (_iso(now), code_hash, _iso(now)),
        )
        if cursor.rowcount != 1:
            self.connection.rollback()
            return None
        row = self._one(
            "SELECT client_id, user_id, tenant_id, session_token_hash, scope_json, "
            "redirect_uri, code_challenge, code_challenge_method FROM oauth_authorization_code "
            "WHERE code_hash=?",
            (code_hash,),
        )
        self.connection.commit()
        if row is None:
            return None
        return {
            "client_id": str(row[0]),
            "user_id": str(row[1]),
            "tenant_id": str(row[2]),
            "session_token_hash": str(row[3]),
            "scopes": _load(row[4]),
            "redirect_uri": str(row[5]),
            "code_challenge": str(row[6]),
            "code_challenge_method": str(row[7]),
        }

    # -- tokens -----------------------------------------------------------
    def save_token(
        self,
        *,
        kind: str,
        token_hash_value: str,
        family_id: str,
        client_id: str,
        user_id: str,
        tenant_id: str,
        session_token_hash: str,
        scopes: Sequence[str],
        issued_at: datetime,
        expires_at: datetime,
        replaced_by: str | None = None,
    ) -> None:
        if kind not in {"access", "refresh"}:
            raise OAuthError("invalid_request", description="Unknown credential kind")
        self.connection.execute(
            self._sql(
                "INSERT INTO oauth_token ("
                + ", ".join(_TOKEN_COLUMNS)
                + ") VALUES ("
                + ", ".join(["?"] * len(_TOKEN_COLUMNS))
                + ")"
            ),
            (
                token_hash_value,
                kind,
                family_id,
                client_id,
                user_id,
                tenant_id,
                session_token_hash,
                _dump(scopes),
                _iso(issued_at),
                _iso(expires_at),
                None,
            ),
        )
        self.connection.commit()

    def find_token(self, *, kind: str, token_hash_value: str) -> dict[str, Any] | None:
        row = self._one(
            "SELECT family_id, client_id, user_id, tenant_id, session_token_hash, "
            "scope_json, issued_at, expires_at, revoked_at FROM oauth_token "
            "WHERE kind=? AND token_hash=?",
            (kind, token_hash_value),
        )
        if row is None:
            return None
        return {
            "token_hash": token_hash_value,
            "kind": kind,
            "family_id": str(row[0]),
            "client_id": str(row[1]),
            "user_id": str(row[2]),
            "tenant_id": str(row[3]),
            "session_token_hash": str(row[4]),
            "scopes": _load(row[5]),
            "issued_at": _time(row[6]),
            "expires_at": _time(row[7]),
            "revoked_at": _time(row[8]) if row[8] else None,
        }

    def revoke_token(self, *, kind: str, token_hash_value: str, now: datetime) -> bool:
        cursor = self.connection.execute(
            self._sql(
                "UPDATE oauth_token SET revoked_at=? "
                "WHERE kind=? AND token_hash=? AND revoked_at IS NULL"
            ),
            (_iso(now), kind, token_hash_value),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    def revoke_family(self, *, family_id: str, now: datetime) -> int:
        cursor = self.connection.execute(
            self._sql(
                "UPDATE oauth_token SET revoked_at=? WHERE family_id=? AND revoked_at IS NULL"
            ),
            (_iso(now), family_id),
        )
        self.connection.commit()
        return cursor.rowcount

    def revoke_tokens_for_grant(self, *, user_id: str, client_id: str, now: datetime) -> int:
        cursor = self.connection.execute(
            self._sql(
                "UPDATE oauth_token SET revoked_at=? "
                "WHERE user_id=? AND client_id=? AND revoked_at IS NULL"
            ),
            (_iso(now), user_id, client_id),
        )
        self.connection.commit()
        return cursor.rowcount

    def revoke_tokens_for_session(self, *, session_token_hash: str, now: datetime) -> int:
        """End every credential a logout produced, across all connectors."""

        cursor = self.connection.execute(
            self._sql(
                "UPDATE oauth_token SET revoked_at=? "
                "WHERE session_token_hash=? AND revoked_at IS NULL"
            ),
            (_iso(now), session_token_hash),
        )
        self.connection.commit()
        return cursor.rowcount

    # -- consent ----------------------------------------------------------
    def find_consent(self, *, user_id: str, client_id: str) -> tuple[str, ...] | None:
        row = self._one(
            "SELECT scope_json FROM oauth_client_consent "
            "WHERE user_id=? AND client_id=? AND revoked_at IS NULL",
            (user_id, client_id),
        )
        if row is None:
            return None
        return _load(row[0])

    def save_consent(
        self, *, user_id: str, client_id: str, scopes: Sequence[str], granted_at: datetime
    ) -> None:
        self.connection.execute(
            self._sql(
                "INSERT INTO oauth_client_consent (user_id, client_id, scope_json, granted_at, "
                "revoked_at) VALUES (?, ?, ?, ?, NULL) "
                "ON CONFLICT(user_id, client_id) DO UPDATE SET "
                "scope_json=excluded.scope_json, granted_at=excluded.granted_at, "
                "revoked_at=NULL"
            ),
            (user_id, client_id, _dump(scopes), _iso(granted_at)),
        )
        self.connection.commit()

    def revoke_consent(self, *, user_id: str, client_id: str, now: datetime) -> bool:
        cursor = self.connection.execute(
            self._sql(
                "UPDATE oauth_client_consent SET revoked_at=? "
                "WHERE user_id=? AND client_id=? AND revoked_at IS NULL"
            ),
            (_iso(now), user_id, client_id),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    def list_consent(self, *, user_id: str) -> tuple[dict[str, Any], ...]:
        rows = self._all(
            "SELECT client_id, scope_json, granted_at FROM oauth_client_consent "
            "WHERE user_id=? AND revoked_at IS NULL ORDER BY granted_at",
            (user_id,),
        )
        return tuple(
            {
                "client_id": str(row[0]),
                "scopes": list(_load(row[1])),
                "granted_at": str(row[2]),
            }
            for row in rows
        )

    def purge_expired(self, *, now: datetime) -> int:
        """Drop spent codes and long-dead tokens; consent and clients are kept."""

        cutoff = _iso(now)
        total = 0
        for statement, params in (
            (
                "DELETE FROM oauth_authorization_code "
                "WHERE expires_at<? OR consumed_at IS NOT NULL",
                (cutoff,),
            ),
            (
                "DELETE FROM oauth_token WHERE expires_at<? OR revoked_at IS NOT NULL",
                (cutoff,),
            ),
        ):
            total += self.connection.execute(self._sql(statement), params).rowcount
        self.connection.commit()
        return total


class SQLiteOAuthStore(_SqlOAuthStore):
    """Grant storage for the local preview and the STDIO MCP server."""

    placeholder = "?"

    def __init__(self, connection: sqlite3.Connection) -> None:
        super().__init__(connection)

    def initialize(self) -> None:
        self.connection.executescript(_TABLES_SQLITE)
        self.connection.commit()


class PostgresOAuthStore(_SqlOAuthStore):
    """Grant storage for the production runtime.

    Timestamps are ``TIMESTAMPTZ``; the ISO strings the shared queries bind are
    what Postgres parses, and reads come back as datetimes that ``_time`` accepts.
    """

    placeholder = "%s"

    def initialize(self) -> None:
        for statement in (
            """
            CREATE TABLE IF NOT EXISTS oauth_clients (
                client_id TEXT PRIMARY KEY,
                client_name TEXT NOT NULL,
                redirect_uris_json TEXT NOT NULL,
                grant_types_json TEXT NOT NULL,
                response_types_json TEXT NOT NULL,
                scope_json TEXT NOT NULL,
                token_endpoint_auth_method TEXT NOT NULL,
                confidential BOOLEAN NOT NULL DEFAULT FALSE,
                secret_hash TEXT,
                created_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS oauth_authorization_code (
                code_hash TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                session_token_hash TEXT NOT NULL,
                scope_json TEXT NOT NULL,
                redirect_uri TEXT NOT NULL,
                code_challenge TEXT NOT NULL,
                code_challenge_method TEXT NOT NULL,
                issued_at TIMESTAMPTZ NOT NULL,
                expires_at TIMESTAMPTZ NOT NULL,
                consumed_at TIMESTAMPTZ
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS oauth_code_session
                ON oauth_authorization_code (session_token_hash, expires_at)
            """,
            """
            CREATE TABLE IF NOT EXISTS oauth_token (
                token_hash TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                family_id TEXT NOT NULL,
                client_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                session_token_hash TEXT NOT NULL,
                scope_json TEXT NOT NULL,
                issued_at TIMESTAMPTZ NOT NULL,
                expires_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS oauth_token_lookup
                ON oauth_token (kind, family_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS oauth_token_grant
                ON oauth_token (user_id, client_id)
            """,
            """
            CREATE INDEX IF NOT EXISTS oauth_token_session
                ON oauth_token (session_token_hash)
            """,
            """
            CREATE TABLE IF NOT EXISTS oauth_client_consent (
                user_id TEXT NOT NULL,
                client_id TEXT NOT NULL,
                scope_json TEXT NOT NULL,
                granted_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ,
                PRIMARY KEY (user_id, client_id)
            )
            """,
        ):
            self.connection.execute(statement)


__all__ = [
    "ACCESS_TOKEN_PREFIX",
    "PostgresOAuthStore",
    "SQLiteOAuthStore",
    "hash_credential",
]
