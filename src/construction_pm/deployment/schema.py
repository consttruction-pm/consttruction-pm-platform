"""Idempotent PostgreSQL schema bootstrap for the production runtime.

The bootstrap is a versioned migration registry: every step is additive
(``CREATE ... IF NOT EXISTS`` and additive ``ALTER``), the applied versions are
recorded in ``cubi_schema_migration`` and a structural fingerprint detects a
database that no longer matches the code. It never drops, truncates or rewrites
a row, so provisioning an existing database is safe.

See :mod:`construction_pm.deployment.migrations` for the registry, the ledger
contract and the drift policy.
"""

from __future__ import annotations

from typing import Any

from .migrations import (
    MigrationReport,
    apply_migrations,
    current_state,
    schema_fingerprint,
)

__all__ = [
    "SCHEMA_BOOTSTRAP_LOCK_KEY",
    "MigrationReport",
    "current_state",
    "initialize_production_schema",
    "schema_fingerprint",
]

# Stable key for the transaction-scoped advisory lock that serializes the
# bootstrap itself. Without it, two cold instances of the same deployment can
# read the same ledger, both run the new step's DDL, and one of them fails on a
# catalog unique index or on the ledger insert — taking every route of that
# instance to the 503 boundary until it is recycled.
SCHEMA_BOOTSTRAP_LOCK_KEY = 0x4355424953434845  # "CUBISCH" as a 64-bit key


def initialize_production_schema(connection: Any) -> MigrationReport:
    """Apply every pending migration and return what happened.

    The caller owns the surrounding transaction and must commit after a
    successful run; a failed step leaves the bootstrap unapplied. The advisory
    lock is transaction-scoped, so the caller's commit or rollback releases it.
    """

    connection.execute(
        "SELECT pg_advisory_xact_lock(%s)", (SCHEMA_BOOTSTRAP_LOCK_KEY,)
    )
    return apply_migrations(connection)
