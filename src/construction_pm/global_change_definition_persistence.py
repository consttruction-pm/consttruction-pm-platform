"""Storage for saved Global Change specifications (see ``global_change_definition.py``).

The store keeps the document the dialog saves and nothing else: no previews, no
runs, no activity rows. Those are the v1 engine's tables
(``global_change_preview``, ``global_change_run``, ``global_change_run_entry``,
``global_change_idempotency``, ``global_change_project_token`` in
``global_change_persistence.py``) and this module does not read or write them.

Schema is created the same way the v1 store creates its own -- ``initialize()``
with ``CREATE TABLE IF NOT EXISTS`` -- so mounting the register adds tables and
never rewrites an existing one.

Two rules are enforced in SQL because they are the two a document can violate
without anyone noticing:

* ``global_change_definition_name_uk`` makes a specification name unique inside a
  tenant, case-insensitively. chunk 621 of the Help says "Multiple instances of
  global change specifications are not stored", and a register that let two rows
  answer to one name would make "Open" ambiguous.
* every mutation is compare-and-set on ``revision``: an update or delete that does
  not carry the row's current revision changes zero rows and the service turns
  that into ``GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT`` rather than guessing
  which of the two documents the user meant.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator, Mapping, Protocol

from .global_change_definition import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
    DEFINITION_ID_PREFIX,
    DEFINITION_ID_BYTES,
)
from .global_change_persistence import canonical_json, transaction_scope

import secrets

TABLE_DEFINITION = "global_change_definition"

_DEFINITION_COLUMNS = (
    "tenant_id",
    "definition_id",
    "name",
    "subject",
    "available_to",
    "shared_with",
    "created_by",
    "updated_by",
    "created_at",
    "updated_at",
    "revision",
    "statements_json",
)


def new_definition_id() -> str:
    return DEFINITION_ID_PREFIX + secrets.token_hex(DEFINITION_ID_BYTES)


class GlobalChangeDefinitionStore(Protocol):
    """What the service needs from a store; SQLite is the preview implementation."""

    def initialize(self) -> None: ...

    def insert(self, row: Mapping[str, Any]) -> None: ...

    def get(self, *, tenant_id: str, definition_id: str) -> dict[str, Any] | None: ...

    def find_by_name(
        self, *, tenant_id: str, name: str, except_definition_id: str = ""
    ) -> dict[str, Any] | None: ...

    def list_visible(
        self, *, tenant_id: str, actor_id: str, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[dict[str, Any]]: ...

    def update(
        self,
        *,
        tenant_id: str,
        definition_id: str,
        expected_revision: int,
        values: Mapping[str, Any],
    ) -> bool: ...

    def delete(self, *, tenant_id: str, definition_id: str, expected_revision: int) -> bool: ...


def _row_to_dict(row: sqlite3.Row | tuple[Any, ...]) -> dict[str, Any]:
    if isinstance(row, sqlite3.Row):
        return {key: row[key] for key in row.keys()}
    return dict(zip(_DEFINITION_COLUMNS, row))


class SQLiteGlobalChangeDefinitionStore:
    """The preview twin's store: one table, ordered statement JSON per row."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        """Own the transaction only when the caller does not already own one.

        Same frame as ``SQLiteGlobalChangeStore._transaction``: a write issued
        inside an outer transaction must not commit it, and a write issued alone
        must be durable before the response goes out. Without this a specification
        saved through a composed request could answer 200 for rows that were never
        committed (DEC-610).

        The rule is :func:`transaction_scope` now, so the PostgreSQL twin can share it;
        for a ``sqlite3.Connection`` that function is this body.
        """

        with transaction_scope(self.connection):
            yield

    def initialize(self) -> None:
        schema_was_in_transaction = self.connection.in_transaction
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute(
            f"""CREATE TABLE IF NOT EXISTS {TABLE_DEFINITION} (
                tenant_id TEXT NOT NULL,
                definition_id TEXT NOT NULL,
                name TEXT NOT NULL,
                subject TEXT NOT NULL,
                available_to TEXT NOT NULL,
                shared_with TEXT NOT NULL,
                created_by TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                revision INTEGER NOT NULL,
                statements_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, definition_id)
            )"""
        )
        self.connection.execute(
            f"""CREATE UNIQUE INDEX IF NOT EXISTS {TABLE_DEFINITION}_name_uk
                ON {TABLE_DEFINITION} (tenant_id, name COLLATE NOCASE)"""
        )
        self.connection.execute(
            f"""CREATE INDEX IF NOT EXISTS {TABLE_DEFINITION}_updated
                ON {TABLE_DEFINITION} (tenant_id, updated_at DESC)"""
        )
        if not schema_was_in_transaction and self.connection.in_transaction:
            self.connection.commit()

    def insert(self, row: Mapping[str, Any]) -> None:
        statements = row.get("statements")
        payload = row.get("statements_json")
        if payload is None:
            payload = canonical_json(list(statements or []))
        values = (
            row["tenant_id"],
            row["definition_id"],
            row["name"],
            row["subject"],
            row["available_to"],
            row.get("shared_with", ""),
            row["created_by"],
            row.get("updated_by", "") or row["created_by"],
            row["created_at"],
            row["updated_at"],
            int(row.get("revision", 1)),
            payload,
        )
        with self._transaction():
            self.connection.execute(
                f"INSERT INTO {TABLE_DEFINITION} "
                f"({', '.join(_DEFINITION_COLUMNS)}) "
                f"VALUES ({', '.join('?' * len(_DEFINITION_COLUMNS))})",
                values,
            )

    def _select(self, where: str, params: tuple[Any, ...], *, limit: int = 0) -> list[dict[str, Any]]:
        sql = f"SELECT {', '.join(_DEFINITION_COLUMNS)} FROM {TABLE_DEFINITION} WHERE {where}"
        if limit:
            sql += f" LIMIT {int(limit)}"
        cursor = self.connection.execute(sql, params)
        return [_row_to_dict(row) for row in cursor.fetchall()]

    def get(self, *, tenant_id: str, definition_id: str) -> dict[str, Any] | None:
        rows = self._select(
            "tenant_id = ? AND definition_id = ?", (tenant_id, definition_id), limit=1
        )
        return rows[0] if rows else None

    def find_by_name(
        self, *, tenant_id: str, name: str, except_definition_id: str = ""
    ) -> dict[str, Any] | None:
        where = "tenant_id = ? AND name = ? COLLATE NOCASE"
        params: list[Any] = [tenant_id, name]
        if except_definition_id:
            where += " AND definition_id <> ?"
            params.append(except_definition_id)
        rows = self._select(where, tuple(params), limit=1)
        return rows[0] if rows else None

    def list_visible(
        self, *, tenant_id: str, actor_id: str, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[dict[str, Any]]:
        """The register the Open box can show: own, shared-to-me, or everyone's.

        The filter mirrors :meth:`GlobalChangeDefinition.visible_to` in SQL so a
        caller cannot fetch rows it then has to be told not to read.
        """

        bounded = max(1, min(int(limit or DEFAULT_LIST_LIMIT), MAX_LIST_LIMIT))
        return self._select(
            "tenant_id = ? AND ("
            " created_by = ?"
            " OR available_to = 'all-users'"
            " OR (available_to = 'another-user' AND shared_with = ?)"
            " ) ORDER BY updated_at DESC, definition_id ASC",
            (tenant_id, actor_id, actor_id),
            limit=bounded,
        )

    def update(
        self,
        *,
        tenant_id: str,
        definition_id: str,
        expected_revision: int,
        values: Mapping[str, Any],
    ) -> bool:
        # The identity columns are never updatable; a rewrite of tenant or id would
        # be a different row, not a revision of this one.
        guarded = {"tenant_id", "definition_id", "revision"}
        columns = [key for key in values if key in _DEFINITION_COLUMNS and key not in guarded]
        if not columns:
            return False
        assignments = ", ".join(f"{column} = ?" for column in columns)
        params: list[Any] = [values[column] for column in columns]
        params.extend([tenant_id, definition_id, expected_revision])
        with self._transaction():
            cursor = self.connection.execute(
                f"UPDATE {TABLE_DEFINITION} SET {assignments}, revision = revision + 1 "
                "WHERE tenant_id = ? AND definition_id = ? AND revision = ?",
                params,
            )
            return cursor.rowcount == 1

    def delete(self, *, tenant_id: str, definition_id: str, expected_revision: int) -> bool:
        with self._transaction():
            cursor = self.connection.execute(
                f"DELETE FROM {TABLE_DEFINITION} "
                "WHERE tenant_id = ? AND definition_id = ? AND revision = ?",
                (tenant_id, definition_id, expected_revision),
            )
            return cursor.rowcount == 1


class PostgresGlobalChangeDefinitionStore:
    """The same register on the deployment's request connection.

    No rule of the SQLite store is weakened here; two things are written differently
    because the dialect is:

    * Name uniqueness ignores case in both engines, but ``name COLLATE NOCASE`` is
      SQLite syntax. The index is the expression ``lower(name)`` instead and
      :meth:`find_by_name` compares ``lower(name) = lower(%s)``, so two specifications
      that differ only in case still cannot both exist (chunk 621's "Open" must stay
      unambiguous).
    * The transaction: :func:`transaction_scope` joins the request's transaction -- or
      opens one on a bare connection -- instead of issuing ``BEGIN IMMEDIATE``, which
      PostgreSQL does not have. A specification saved through a composed request is
      durable because the request boundary commits it, never because this store did.

    The table arrives through ``deployment/migrations.py``; route composition must not
    issue DDL, so :meth:`initialize` is called by that step and by tests.
    """

    def __init__(self, connection: object) -> None:
        self.connection = connection

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with transaction_scope(self.connection):
            yield

    def initialize(self) -> None:
        for statement in (
            f"""CREATE TABLE IF NOT EXISTS {TABLE_DEFINITION} (
                tenant_id TEXT NOT NULL,
                definition_id TEXT NOT NULL,
                name TEXT NOT NULL,
                subject TEXT NOT NULL,
                available_to TEXT NOT NULL,
                shared_with TEXT NOT NULL,
                created_by TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                revision BIGINT NOT NULL,
                statements_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, definition_id)
            )""",
            f"""CREATE UNIQUE INDEX IF NOT EXISTS {TABLE_DEFINITION}_name_uk
                ON {TABLE_DEFINITION} (tenant_id, lower(name))""",
            f"""CREATE INDEX IF NOT EXISTS {TABLE_DEFINITION}_updated
                ON {TABLE_DEFINITION} (tenant_id, updated_at DESC)""",
        ):
            self.connection.execute(statement)

    def insert(self, row: Mapping[str, Any]) -> None:
        statements = row.get("statements")
        payload = row.get("statements_json")
        if payload is None:
            payload = canonical_json(list(statements or []))
        values = (
            row["tenant_id"],
            row["definition_id"],
            row["name"],
            row["subject"],
            row["available_to"],
            row.get("shared_with", ""),
            row["created_by"],
            row.get("updated_by", "") or row["created_by"],
            row["created_at"],
            row["updated_at"],
            int(row.get("revision", 1)),
            payload,
        )
        with self._transaction():
            self.connection.execute(
                f"INSERT INTO {TABLE_DEFINITION} "
                f"({', '.join(_DEFINITION_COLUMNS)}) "
                f"VALUES ({', '.join('%s' for _ in _DEFINITION_COLUMNS)})",
                values,
            )

    def _select(self, where: str, params: tuple[Any, ...], *, limit: int = 0) -> list[dict[str, Any]]:
        sql = f"SELECT {', '.join(_DEFINITION_COLUMNS)} FROM {TABLE_DEFINITION} WHERE {where}"
        if limit:
            sql += f" LIMIT {int(limit)}"
        cursor = self.connection.execute(sql, params)
        return [_row_to_dict(row) for row in cursor.fetchall()]

    def get(self, *, tenant_id: str, definition_id: str) -> dict[str, Any] | None:
        rows = self._select(
            "tenant_id = %s AND definition_id = %s", (tenant_id, definition_id), limit=1
        )
        return rows[0] if rows else None

    def find_by_name(
        self, *, tenant_id: str, name: str, except_definition_id: str = ""
    ) -> dict[str, Any] | None:
        where = "tenant_id = %s AND lower(name) = lower(%s)"
        params: list[Any] = [tenant_id, name]
        if except_definition_id:
            where += " AND definition_id <> %s"
            params.append(except_definition_id)
        rows = self._select(where, tuple(params), limit=1)
        return rows[0] if rows else None

    def list_visible(
        self, *, tenant_id: str, actor_id: str, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[dict[str, Any]]:
        """Visibility decided in SQL, exactly as the SQLite reader does it."""

        bounded = max(1, min(int(limit or DEFAULT_LIST_LIMIT), MAX_LIST_LIMIT))
        return self._select(
            "tenant_id = %s AND ("
            " created_by = %s"
            " OR available_to = 'all-users'"
            " OR (available_to = 'another-user' AND shared_with = %s)"
            " ) ORDER BY updated_at DESC, definition_id ASC",
            (tenant_id, actor_id, actor_id),
            limit=bounded,
        )

    def update(
        self,
        *,
        tenant_id: str,
        definition_id: str,
        expected_revision: int,
        values: Mapping[str, Any],
    ) -> bool:
        guarded = {"tenant_id", "definition_id", "revision"}
        columns = [key for key in values if key in _DEFINITION_COLUMNS and key not in guarded]
        if not columns:
            return False
        assignments = ", ".join(f"{column} = %s" for column in columns)
        params: list[Any] = [values[column] for column in columns]
        params.extend([tenant_id, definition_id, expected_revision])
        with self._transaction():
            cursor = self.connection.execute(
                f"UPDATE {TABLE_DEFINITION} SET {assignments}, revision = revision + 1 "
                "WHERE tenant_id = %s AND definition_id = %s AND revision = %s",
                params,
            )
            return cursor.rowcount == 1

    def delete(self, *, tenant_id: str, definition_id: str, expected_revision: int) -> bool:
        with self._transaction():
            cursor = self.connection.execute(
                f"DELETE FROM {TABLE_DEFINITION} "
                "WHERE tenant_id = %s AND definition_id = %s AND revision = %s",
                (tenant_id, definition_id, expected_revision),
            )
            return cursor.rowcount == 1
