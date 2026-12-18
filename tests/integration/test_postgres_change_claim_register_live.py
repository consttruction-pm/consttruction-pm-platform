"""Migration step 61's change-claim register on a live PostgreSQL server.

``tests/test_migrations_change_claim_register.py`` pins the ledger decisions offline (which step
emits which relation, that the body is schema-only, that the direct-API lock belongs to the step),
and ``tests/test_change_claims_postgres_repository.py`` pins the protocol surface. Neither can
judge what this file does: that a drafted claim written through the service the MCP tool calls is
*server state* -- committed on one connection, readable on another, replayed to the same record by
the same idempotency key, invisible to a second tenant, and left alone by an idle boot.

The file lives under ``tests/integration/test_postgres_*.py`` because that is the pattern the
``PostgreSQL Integration`` job selects; a live leg anywhere else is skipped by every runner that
has no DSN and never reached by the one runner that has one.

Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise. Everything happens inside a schema
created for this run and dropped at the end, so no register belonging to another line or tenant is
touched.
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

_STEP_VERSION = 61
_TENANT = "tenant-live-61"
_PROJECT = "project-live-61"


def _draft(**overrides):
    from construction_pm.change_claims import (
        ChangeClaim,
        ChangeClaimStatus,
        ChangeClaimType,
    )

    values = {
        "tenant_id": _TENANT,
        "project_id": _PROJECT,
        "resource_id": "cc-variation-live",
        "revision": 0,
        "resource_type": ChangeClaimType.VARIATION,
        "status": ChangeClaimStatus.DRAFT,
        "actor_id": "u-contract-manager",
        "occurred_at": "2026-12-18T09:15:00+03:30",
        "payload": {
            "reason": "groundwater encountered at level B1",
            "impact_assumption": "14 day extension",
            "estimated_value": "182000 USD",
        },
        "evidence_refs": ("photo-2291", "rfi-77"),
    }
    values.update(overrides)
    return ChangeClaim(**values)


def test_a_deployed_database_answers_a_draft_and_replays_it() -> None:
    import psycopg

    from construction_pm.change_claims import (
        ChangeClaimConflict,
        ChangeClaimService,
        ChangeClaimStatus,
        PostgresChangeClaimRepository,
    )

    schema = f"cubi_step61_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')

        # A fresh deployment: the whole registry runs, and step 61 is among the applied steps.
        boot = apply_migrations(connection)
        assert not boot.failed, [entry["signature"] for entry in boot.failed]
        assert _STEP_VERSION in [step["version"] for step in boot.applied]
        for relation in ("change_claim", "change_claim_audit"):
            assert (
                connection.execute("SELECT to_regclass(%s)::text", (relation,)).fetchone()[0]
                == relation
            )

        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = current_schema() AND table_name = 'change_claim'"
                " ORDER BY ordinal_position"
            ).fetchall()
        ]
        assert columns[:3] == ["tenant_id", "project_id", "resource_id"], columns

        service = ChangeClaimService(PostgresChangeClaimRepository(connection))
        written = service.upsert(_draft(), expected_revision=0, idempotency_key="exec-live-61")
        assert written.status is ChangeClaimStatus.DRAFT

        # The replay that makes an approved execution safe to retry: same key, same record, one
        # audit row. ``persist`` stays off the repository because the service owns this boundary.
        replay = service.upsert(_draft(), expected_revision=0, idempotency_key="exec-live-61")
        assert replay == written
        assert connection.execute(
            "SELECT count(*) FROM change_claim_audit WHERE idempotency_key=%s",
            ("exec-live-61",),
        ).fetchone()[0] == 1

        with pytest.raises(ChangeClaimConflict):
            service.upsert(
                _draft(payload={"reason": "different cause"}),
                expected_revision=0,
                idempotency_key="exec-live-61",
            )
        with pytest.raises(ChangeClaimConflict):
            service.upsert(
                _draft(resource_id="cc-notice-live"),
                expected_revision=7,
                idempotency_key="exec-live-62",
            )

        # A second connection reads the same row: the draft really is in the database, with the
        # offset timestamp and the evidence references back intact.
        reader = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
        try:
            read_back = PostgresChangeClaimRepository(reader).get(
                _TENANT, _PROJECT, "cc-variation-live"
            )
            assert read_back == written
            assert read_back.occurred_at == "2026-12-18T09:15:00+03:30"
            assert read_back.evidence_refs == ("photo-2291", "rfi-77")
            assert (
                PostgresChangeClaimRepository(reader).get(
                    "tenant-live-61-other", _PROJECT, "cc-variation-live"
                )
                is None
            )
        finally:
            reader.close()

        # The register holds data now, so an idle boot must not touch it again.
        assert apply_migrations(connection).applied == ()
        assert connection.execute("SELECT count(*) FROM change_claim").fetchone()[0] == 1

        # The step-16 lock is conditional on the Supabase client roles existing, which a fresh
        # server has neither of; the unconditional claim is that the step asked for it, which the
        # offline negative control pins. Here the live branch is recorded, not assumed.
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
            assert {"change_claim", "change_claim_audit"} <= secured, secured
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
