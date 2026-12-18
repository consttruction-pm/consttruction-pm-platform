"""Migration step 62's procurement register on a live PostgreSQL server.

``tests/test_migrations_procurement_register.py`` pins the ledger offline and
``tests/test_backend_p0_postgres_repository.py`` pins the protocol, but neither proves the claim the
three procurement capabilities rest on: that an RFQ and a supplier's quote written through the
canonical ``BackendP0Repository`` are server state on the engine the deployment runs. Before step 62
a deployed database had no ``backend_p0_records`` relation at all, so ``procurement.bid_read`` could
not have answered even if the registry had carried it; this file reproduces that absence and retires
it.

Lives under ``tests/integration/test_postgres_*.py`` so the ``PostgreSQL Integration`` job selects it.
Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise. All work happens in a schema created for
the run and dropped afterwards.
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

_STEP_VERSION = 62
_TENANT = "tenant-live-62"
_OTHER_TENANT = "tenant-live-62-other"
_PROJECT = "project-live-62"


def _rfq(**overrides):
    from datetime import datetime, timezone
    from decimal import Decimal

    from construction_pm.backend_p0.models import (
        AuditMetadata,
        BackendScope,
        ProcurementRFQ,
        ProcurementRFQItem,
    )

    scope = BackendScope(
        overrides.pop("tenant_id", _TENANT),
        overrides.pop("project_id", _PROJECT),
        overrides.pop("project_revision", 11),
    )
    now = datetime(2026, 12, 18, 6, 20, tzinfo=timezone.utc)
    values = {
        "rfq_id": "rfq-rebar-q1",
        "scope": scope,
        "status": "issued",
        "title_key": "rfq.title.rebar.q1",
        "requested_by": "u-procurement",
        "items": (
            ProcurementRFQItem(
                item_id="line-1",
                description_key="rebar.b500.16mm",
                quantity=Decimal("240.5"),
                unit="t",
                activity_ids=("a-foundation", "a-slab-b2"),
                attributes={"grade": "B500"},
            ),
        ),
        "supplier_ids": ("sup-alco", "sup-steelco"),
        "audit": AuditMetadata(
            created_by="u-procurement", created_at=now, updated_at=now, source="assistant"
        ),
        "due_at": datetime(2026, 12, 30, 17, 0, tzinfo=timezone.utc),
        "attributes": {"cubi.ai/bidComparisonPolicy": {"approved": True, "weights": {"price": 60}}},
    }
    values.update(overrides)
    return ProcurementRFQ(**values)


def _quote(**overrides):
    from datetime import date, datetime, timezone
    from decimal import Decimal

    from construction_pm.backend_p0.models import (
        AuditMetadata,
        BackendScope,
        EvidenceRef,
        ProcurementQuote,
        ProcurementQuoteItem,
    )

    scope = BackendScope(
        overrides.pop("tenant_id", _TENANT),
        overrides.pop("project_id", _PROJECT),
        overrides.pop("project_revision", 11),
    )
    now = datetime(2026, 12, 18, 6, 25, tzinfo=timezone.utc)
    values = {
        "quote_id": "q-alco-1",
        "scope": scope,
        "rfq_id": "rfq-rebar-q1",
        "supplier_id": "sup-alco",
        "status": "submitted",
        "currency": "IRR",
        "valid_until": date(2027, 1, 15),
        "items": (
            ProcurementQuoteItem(
                item_id="line-1",
                description_key="rebar.b500.16mm",
                quantity=Decimal("240.5"),
                unit="t",
                unit_price=Decimal("61500000"),
                lead_time_days=14,
                activity_ids=("a-foundation",),
            ),
        ),
        "audit": AuditMetadata(
            created_by="u-supplier", created_at=now, updated_at=now, source="portal"
        ),
        "evidence_refs": (
            EvidenceRef(
                source_id="doc-2291", source_type="document", locator="quote/alco-1.pdf", revision=3
            ),
        ),
    }
    values.update(overrides)
    return ProcurementQuote(**values)


def test_a_deployed_database_holds_the_register_the_bid_tools_read() -> None:
    import psycopg

    from construction_pm.backend_p0.errors import OptimisticLockError
    from construction_pm.backend_p0.models import ProcurementQuote, ProcurementRFQ
    from construction_pm.backend_p0.persistence import PostgresBackendP0Repository

    schema = f"cubi_step62_{uuid.uuid4().hex[:12]}"
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    admin = psycopg.connect(dsn, autocommit=True)
    try:
        admin.execute(f'CREATE SCHEMA "{schema}"')

        boot = apply_migrations(connection)
        assert not boot.failed, [entry["signature"] for entry in boot.failed]
        assert _STEP_VERSION in [step["version"] for step in boot.applied]
        for relation in ("backend_p0_schema_version", "backend_p0_records"):
            assert (
                connection.execute("SELECT to_regclass(%s)::text", (relation,)).fetchone()[0]
                == relation
            )

        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_name = 'backend_p0_records' ORDER BY ordinal_position"
            ).fetchall()
        ]
        # The four-part key is what lets one supplier's quote and its RFQ share a table.
        assert columns[:4] == ["tenant_id", "project_id", "record_type", "record_id"], columns
        assert "payload_json" in columns

        repository = PostgresBackendP0Repository(connection)
        stored = repository.save(_rfq())
        assert stored.record_revision == 1
        quote = repository.save(_quote())
        assert quote.record_revision == 1

        # A revision bump updates the row in place rather than appending a second one.
        bumped = repository.save(_rfq(status="awarded"), expected_revision=1)
        assert bumped.record_revision == 2
        assert connection.execute("SELECT count(*) FROM backend_p0_records").fetchone()[0] == 2
        with pytest.raises(OptimisticLockError, match="Stale record revision"):
            repository.save(_rfq(status="closed"), expected_revision=1)

        # Another connection reads both rows: the commercial payload survived as JSON on the server.
        reader = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
        try:
            read_back = PostgresBackendP0Repository(reader).get(
                _TENANT, _PROJECT, "procurement_rfq", "rfq-rebar-q1"
            )
            assert read_back is not None
            assert read_back.record_revision == 2
            record = read_back.record
            assert isinstance(record, ProcurementRFQ)
            assert record.status == "awarded"
            assert record.supplier_ids == ("sup-alco", "sup-steelco")
            # Decimal survives as text, never as a float, and the offset instant comes back intact.
            from decimal import Decimal

            assert record.items[0].quantity == Decimal("240.5")
            assert record.items[0].activity_ids == ("a-foundation", "a-slab-b2")
            assert record.items[0].attributes == {"grade": "B500"}
            assert record.due_at.strftime("%Y-%m-%dT%H:%M") == "2026-12-30T17:00"
            assert record.attributes["cubi.ai/bidComparisonPolicy"]["weights"] == {"price": 60}

            listed = PostgresBackendP0Repository(reader).list_records(
                _TENANT, _PROJECT, ("procurement_rfq", "procurement_quote")
            )
            # The server orders by the row key, not by the types the caller passed, so the quote
            # precedes its RFQ: "procurement_quote" sorts before "procurement_rfq". The bid tools
            # query one type per read, which is why this never surfaced in their output.
            assert [type(item.record).__name__ for item in listed] == [
                "ProcurementQuote",
                "ProcurementRFQ",
            ]
            assert [item.record_revision for item in listed] == [1, 2]
            quoted, rfq = listed[0].record, listed[1].record
            assert isinstance(quoted, ProcurementQuote)
            assert isinstance(rfq, ProcurementRFQ)
            assert rfq.status == "awarded"
            assert quoted.valid_until.isoformat() == "2027-01-15"
            assert str(quoted.items[0].unit_price) == "61500000"
            assert quoted.evidence_refs[0].source_id == "doc-2291"

            # A row written for one tenant is invisible to another, on the same project and ids.
            assert (
                PostgresBackendP0Repository(reader).get(
                    _OTHER_TENANT, _PROJECT, "procurement_rfq", "rfq-rebar-q1"
                )
                is None
            )
            assert PostgresBackendP0Repository(reader).list_records(_OTHER_TENANT, _PROJECT) == ()
        finally:
            reader.close()

        # The register holds data now, so an idle boot must not touch it again.
        assert apply_migrations(connection).applied == ()
        assert connection.execute("SELECT count(*) FROM backend_p0_records").fetchone()[0] == 2
        assert connection.execute(
            "SELECT version FROM backend_p0_schema_version WHERE id = 1"
        ).fetchone()[0] == 1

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
            assert {"backend_p0_records", "backend_p0_schema_version"} <= secured, secured
    finally:
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        connection.close()
        admin.close()
