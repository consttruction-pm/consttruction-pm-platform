"""Migration step 60's field-operation register on a live PostgreSQL server.

``tests/test_migrations_field_operation_register.py`` pins the ledger offline and
``tests/test_field_operations_postgres_repository.py`` pins the protocol, but neither proves the
claim the capability rests on: that a logged field event written through ``field.log_event`` is
server state on the engine the deployment runs. Before step 60 a deployed database had no
``field_operation`` relation at all, so the write failed on a missing table; this file reproduces
that absence and retires it.

Lives under ``tests/integration/test_postgres_*.py`` so the ``PostgreSQL Integration`` job selects
it. Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise. All work happens in a schema
created for the run and dropped afterwards.
"""

from __future__ import annotations

import os
import uuid

import pytest

from construction_pm.deployment.migrations import apply_migrations

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

_STEP_VERSION = 60
_TENANT = "tenant-live-60"
_PROJECT = "project-live-60"


def _operation(**overrides):
    from construction_pm.field_operations import FieldOperation, FieldOperationType

    values = {
        "tenant_id": _TENANT,
        "project_id": _PROJECT,
        "operation_id": "fo-daily-live",
        "revision": 0,
        "operation_type": FieldOperationType.DAILY_LOG,
        "occurred_at": "2026-12-18T07:40:00+03:30",
        "actor_id": "u-site-inspector",
        "payload": {"crew": 6, "note": "pour B1 slab", "weather": "clear"},
        "location_ref": "grid C-4",
    }
    values.update(overrides)
    return FieldOperation(**values)


def test_a_deployed_database_answers_a_logged_event_and_replays_it() -> None:
    import psycopg

    from construction_pm.field_operations import (
        FieldOperationConflict,
        FieldOperationService,
        PostgresFieldOperationRepository,
    )

    schema = f"cubi_step60_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')

        boot = apply_migrations(connection)
        assert not boot.failed, [entry["signature"] for entry in boot.failed]
        assert _STEP_VERSION in [step["version"] for step in boot.applied]
        for relation in ("field_operation", "field_operation_audit"):
            assert (
                connection.execute("SELECT to_regclass(%s)::text", (relation,)).fetchone()[0]
                == relation
            )

        repository = PostgresFieldOperationRepository(connection)
        service = FieldOperationService(repository)
        written = service.upsert(
            _operation(), expected_revision=0, idempotency_key="exec-live-60"
        )
        assert written.revision == 0

        # Same key, same fingerprint: the replay returns the stored event and journals it once.
        replay = service.upsert(_operation(), expected_revision=0, idempotency_key="exec-live-60")
        assert replay == written
        assert connection.execute(
            "SELECT count(*) FROM field_operation_audit WHERE idempotency_key=%s",
            ("exec-live-60",),
        ).fetchone()[0] == 1

        # A spent key carried with a different body is a reuse conflict, not a second event.
        with pytest.raises(FieldOperationConflict):
            service.upsert(
                _operation(payload={"crew": 9}),
                expected_revision=0,
                idempotency_key="exec-live-60",
            )

        # Another connection reads the same row: the payload survived as JSON on the server.
        reader = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
        try:
            read_back = PostgresFieldOperationRepository(reader).get(
                _TENANT, _PROJECT, "fo-daily-live"
            )
            assert read_back is not None
            assert dict(read_back.payload) == {"crew": 6, "note": "pour B1 slab", "weather": "clear"}
            assert read_back.occurred_at == "2026-12-18T07:40:00+03:30"
            assert read_back.location_ref == "grid C-4"
            assert (
                PostgresFieldOperationRepository(reader).get(
                    "tenant-live-60-other", _PROJECT, "fo-daily-live"
                )
                is None
            )
        finally:
            reader.close()

        # The register holds data now, so an idle boot must not touch it again.
        assert apply_migrations(connection).applied == ()
        assert connection.execute("SELECT count(*) FROM field_operation").fetchone()[0] == 1

        # Step-16 locking is conditional on the Supabase client roles, which a fresh server lacks;
        # the unconditional claim -- that the step, not the store, applies it -- is pinned offline.
        client_roles = [
            row[0]
            for row in connection.execute(
                "SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')"
            ).fetchall()
        ]
        if client_roles:
            secured = {
                row[0]
                for row in connection.execute(
                    "SELECT c.relname FROM pg_class c"
                    " JOIN pg_namespace n ON n.oid = c.relnamespace"
                    " JOIN pg_policy p ON p.polrelid = c.oid"
                    " WHERE n.nspname = current_schema()"
                    " AND p.polname = 'cubi_block_direct_api_clients'"
                ).fetchall()
            }
            assert {"field_operation", "field_operation_audit"} <= secured, secured
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
