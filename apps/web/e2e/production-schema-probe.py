#!/usr/bin/env python3
"""Postgres side of the AUTH-001 witness: prove where the credential writes landed.

A witness that rotates a password in a shared database cannot claim it touched
nothing else. This probe answers that with the server's own numbers: a fingerprint
of the schema the earlier runs used, the row counts inside the schema the probe
created, and (in ``drop`` mode) the removal of that schema when the run is over.

Usage:
    python production-schema-probe.py <dsn> <schema> <mode>
        fingerprint - hash of identity rows in public plus the probe schema's counts
        drop        - DROP SCHEMA IF EXISTS <schema> CASCADE, then re-fingerprint

Output is one JSON object on stdout. Nothing here writes outside ``<schema>``.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys

IDENTITY_TABLES = ("identity_users", "identity_sessions", "identity_login_attempts")
SCHEMA_NAME = re.compile(r"^[a-z][a-z0-9_]{1,40}$")


def _digest(rows: list[tuple[object, ...]]) -> str:
    joined = ";".join("|".join(str(value) for value in row) for row in rows)
    return hashlib.md5(joined.encode("utf-8")).hexdigest() if joined else "empty"


def _table_rows(connection, schema: str, table: str) -> list[tuple[object, ...]]:
    """The identity rows of one schema, ordered so the digest is comparable.

    ``password_hash`` is included deliberately: the claim under test is that a
    rotation re-hashed the row inside the probe schema and left the shared
    schema's hash byte-for-byte where it was.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f'SELECT email, password_hash, active FROM "{schema}"."{table}" ORDER BY email'
            )
            return [tuple(row) for row in cursor.fetchall()]
    except Exception:  # a schema without the table has no rows to compare
        connection.rollback()
        return []


def _count(connection, schema: str, table: str) -> int | None:
    try:
        with connection.cursor() as cursor:
            cursor.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"')
            row = cursor.fetchone()
            return int(row[0]) if row else 0
    except Exception:
        connection.rollback()
        return None


def _fingerprint(connection, schema: str) -> dict[str, object]:
    return {
        "public": {
            "rows": {name: len(_table_rows(connection, "public", name)) for name in IDENTITY_TABLES},
            "digest": {name: _digest(_table_rows(connection, "public", name)) for name in IDENTITY_TABLES},
        },
        "probe": {
            "schema": schema,
            "rows": {name: _count(connection, schema, name) for name in IDENTITY_TABLES},
            "digest": {name: _digest(_table_rows(connection, schema, name)) for name in IDENTITY_TABLES},
        },
    }


def main() -> int:
    if len(sys.argv) != 4:
        print(json.dumps({"error": "usage: <dsn> <schema> <fingerprint|drop>"}))
        return 2
    dsn, schema, mode = sys.argv[1], sys.argv[2], sys.argv[3]
    # The name is interpolated into DDL, so it is validated rather than quoted and hoped for.
    if not SCHEMA_NAME.match(schema):
        print(json.dumps({"error": f"refusing schema name {schema!r}"}))
        return 2
    import psycopg

    connection = psycopg.connect(dsn, autocommit=(mode == "drop"))
    try:
        report = _fingerprint(connection, schema)
        if mode == "drop":
            with connection.cursor() as cursor:
                cursor.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            report["dropped"] = schema
            connection.commit()
            remaining = _count(connection, schema, "identity_users")
            report["probe_after_drop"] = {"identity_users": remaining}
        elif mode != "fingerprint":
            return 2
        print(json.dumps(report, sort_keys=True))
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
