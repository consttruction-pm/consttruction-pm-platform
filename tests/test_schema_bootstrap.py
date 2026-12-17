"""The schema bootstrap must serialize concurrent cold starts.

A deployment can receive several first requests at once. Without a lock every
instance reads the same ledger, runs the pending DDL and one of them fails on a
catalog unique index or on the ledger insert; the failure is raised from
``_initialize`` and the request boundary answers every route with 503 until the
instance is recycled. These tests pin the lock that prevents that race.
"""

from __future__ import annotations

from construction_pm.deployment import schema
from construction_pm.deployment.migrations import MigrationReport


class _RecordingConnection:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        self.calls.append((sql, tuple(params)))
        return None


def test_bootstrap_takes_an_advisory_lock_before_running_any_migration(
    monkeypatch,
) -> None:
    connection = _RecordingConnection()
    migrated: list[list[tuple[str, tuple]]] = []

    def fake_apply_migrations(target):
        migrated.append(list(target.calls))
        return MigrationReport(ledger_version=27)

    monkeypatch.setattr(schema, "apply_migrations", fake_apply_migrations)

    report = schema.initialize_production_schema(connection)

    assert report.ledger_version == 27
    assert len(connection.calls) == 1
    statement, params = connection.calls[0]
    assert statement == "SELECT pg_advisory_xact_lock(%s)"
    assert params == (schema.SCHEMA_BOOTSTRAP_LOCK_KEY,)
    # The lock is acquired before the registry runs, and it is released by the
    # caller's commit because it is transaction-scoped.
    assert migrated == [connection.calls]


def test_bootstrap_lock_key_is_a_stable_signed_64_bit_value() -> None:
    key = schema.SCHEMA_BOOTSTRAP_LOCK_KEY
    assert -2**63 <= key < 2**63
    assert key == 0x4355424953434845
