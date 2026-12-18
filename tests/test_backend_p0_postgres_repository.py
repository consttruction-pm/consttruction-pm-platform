"""The Postgres procurement register serves the same protocol SQLite does.

``procurement.bid_read``, ``procurement.bid_compare`` and ``procurement.bid_policy_read`` are built
over ``BidToolDependencies``, whose ``repository`` is the canonical ``BackendP0Repository`` the P0
HTTP boundary also uses. Only ``InMemoryBackendP0Repository`` and ``SQLiteBackendP0Repository``
implemented it, and the SQLite one runs ``executescript`` plus a commit inside ``__init__``, so
``production_runtime`` passed ``bids=None`` and the deployed registry lacked the three capabilities
while preview and the stdio connector answered them
(src/construction_pm/deployment/production_runtime.py). These tests pin the Postgres repository
against that protocol.

The fake connection models ``backend_p0_records`` rather than merely recording statements, so the
interesting claims -- a revision bump, a stale write refused, a foreign tenant blind, one register
agreeing with the SQLite one -- are executed instead of asserted about SQL text. The parity test at
the end is the reason this file exists: the deployment and the preview must not be able to disagree
about a supplier's quote, and one shared decoder plus the same four-part key is what makes that true.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from construction_pm.ai_action_bid_tools import BID_TOOL_NAMES, build_bid_dependencies
from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.backend_p0.errors import OptimisticLockError
from construction_pm.backend_p0.models import (
    AuditMetadata,
    BackendScope,
    EvidenceRef,
    ProcurementQuote,
    ProcurementQuoteItem,
    ProcurementRFQ,
    ProcurementRFQItem,
)
from construction_pm.backend_p0.persistence import (
    PostgresBackendP0Repository,
    SQLiteBackendP0Repository,
)
from construction_pm.backend_p0.repository import BackendP0Repository
from construction_pm.deployment import production_runtime as pr

TENANT = "tenant-a"
OTHER_TENANT = "tenant-b"
PROJECT = "project-1"
RFQ = "rfq-2291"
RECORD_TYPE = "procurement_rfq"

_SELECT_REVISION = "SELECT record_revision FROM backend_p0_records"
_SELECT_PAYLOAD = "SELECT payload_json, record_revision FROM backend_p0_records"


def _now() -> datetime:
    return datetime(2026, 12, 18, 9, 40, tzinfo=timezone.utc)


def _rfq(**overrides: Any) -> ProcurementRFQ:
    scope = BackendScope(
        overrides.pop("tenant_id", TENANT),
        overrides.pop("project_id", PROJECT),
        overrides.pop("project_revision", 7),
    )
    audit = overrides.pop("audit", None) or AuditMetadata(
        created_by="u-procurement", created_at=_now(), updated_at=_now(), source="assistant"
    )
    items = overrides.pop("items", None) or (
        ProcurementRFQItem(
            item_id="line-1",
            description_key="rebar.b500.16mm",
            quantity=Decimal("240.5"),
            unit="t",
            activity_ids=("a-foundation",),
            attributes={"grade": "B500"},
        ),
    )
    values: dict[str, Any] = {
        "rfq_id": RFQ,
        "scope": scope,
        "status": "issued",
        "title_key": "rfq.title.rebar.q1",
        "requested_by": "u-procurement",
        "items": items,
        "supplier_ids": ("sup-alco", "sup-steelco"),
        "audit": audit,
        "due_at": datetime(2026, 12, 30, 17, 0, tzinfo=timezone.utc),
        "attributes": {"cubi.ai/bidComparisonPolicy": {"approved": True}},
    }
    values.update(overrides)
    return ProcurementRFQ(**values)


def _quote(**overrides: Any) -> ProcurementQuote:
    """One supplier's answer to ``_rfq()``: the record a bid read actually lists."""

    scope = BackendScope(
        overrides.pop("tenant_id", TENANT),
        overrides.pop("project_id", PROJECT),
        overrides.pop("project_revision", 7),
    )
    values: dict[str, Any] = {
        "quote_id": "q-alco",
        "scope": scope,
        "rfq_id": RFQ,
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
            created_by="u-supplier", created_at=_now(), updated_at=_now(), source="portal"
        ),
        "evidence_refs": (
            EvidenceRef(
                source_id="doc-2291", source_type="document", locator="quote/alco-1.pdf", revision=3
            ),
        ),
    }
    values.update(overrides)
    return ProcurementQuote(**values)


class _Result:
    def __init__(self, rows: list[Any] = (), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _FakePostgres:
    """One relation, its four-part primary key, and the revision guard the UPDATE carries."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        self.statements: list[tuple[str, tuple]] = []
        self.schema_version: int | None = None
        self.created: list[str] = []
        # Stands in for a second writer that lands between this repository's read and its UPDATE,
        # which is the only way the rowcount guard below the revision comparison can be reached.
        self.race_after_select: Any = None

    @property
    def last_sql(self) -> str:
        return self.statements[-1][0]

    @property
    def last_params(self) -> tuple:
        return self.statements[-1][1]

    def execute(self, sql: str, params: tuple = ()) -> _Result:
        self.statements.append((sql, tuple(params)))
        statement = " ".join(sql.split())
        if statement.startswith("SELECT pg_advisory_xact_lock"):
            return _Result([(None,)])
        if statement.startswith("CREATE TABLE IF NOT EXISTS backend_p0_records"):
            self.created.append("backend_p0_records")
            return _Result()
        if statement.startswith("CREATE TABLE IF NOT EXISTS backend_p0_schema_version"):
            self.created.append("backend_p0_schema_version")
            return _Result()
        if statement.startswith("CREATE INDEX IF NOT EXISTS idx_backend_p0_project"):
            self.created.append("idx_backend_p0_project")
            return _Result()
        if statement.startswith("INSERT INTO backend_p0_schema_version"):
            self.schema_version = int(params[0])
            return _Result()
        if statement.startswith(_SELECT_REVISION):
            row = self.rows.get(tuple(params[:4]))
            if row is None:
                return _Result([])
            revision = row["record_revision"]
            if self.race_after_select is not None:
                self.race_after_select(row)
            return _Result([(revision,)])
        if statement.startswith("INSERT INTO backend_p0_records"):
            key = tuple(params[:4])
            self.rows[key] = dict(
                zip(
                    (
                        "tenant_id",
                        "project_id",
                        "record_type",
                        "record_id",
                        "contract_version",
                        "project_revision",
                        "record_revision",
                        "status",
                        "created_by",
                        "created_at",
                        "updated_at",
                        "payload_json",
                    ),
                    params,
                )
            )
            self.rows[key]["payload"] = json.loads(params[11])
            return _Result(rowcount=1)
        if statement.startswith("UPDATE backend_p0_records SET"):
            key = tuple(params[8:12])
            row = self.rows.get(key)
            if row is None or row["record_revision"] != int(params[12]):
                return _Result(rowcount=0)
            row.update(
                contract_version=params[0],
                project_revision=params[1],
                record_revision=params[2],
                status=params[3],
                created_by=params[4],
                created_at=params[5],
                updated_at=params[6],
                payload_json=params[7],
            )
            row["payload"] = json.loads(params[7])
            return _Result(rowcount=1)
        if statement.startswith(_SELECT_PAYLOAD):
            # Each candidate carries the columns the statement orders by, so the sequence a caller
            # sees follows ``ORDER BY record_type, record_id`` off the row key rather than off any
            # payload field. A payload-derived sort key happened to agree for these two models and
            # hid the real contract from every offline run.
            if " IN (" in statement:
                types = params[2:]
                found = [
                    (key[2], key[3], row["payload_json"], row["record_revision"])
                    for key, row in self.rows.items()
                    if key[0] == params[0]
                    and key[1] == params[1]
                    and key[2] in types
                ]
            elif len(params) == 2:
                found = [
                    (key[2], key[3], row["payload_json"], row["record_revision"])
                    for key, row in self.rows.items()
                    if key[0] == params[0] and key[1] == params[1]
                ]
            else:
                row = self.rows.get(tuple(params[:4]))
                found = (
                    []
                    if row is None
                    else [
                        (params[2], params[3], row["payload_json"], row["record_revision"])
                    ]
                )
            found.sort(key=lambda item: (item[0], item[1]))
            return _Result([(payload, revision) for _, _, payload, revision in found])
        raise AssertionError(f"unhandled statement: {statement[:120]}")


def _repository() -> tuple[PostgresBackendP0Repository, _FakePostgres]:
    connection = _FakePostgres()
    return PostgresBackendP0Repository(connection), connection


def _protocol_members() -> set[str]:
    attrs = getattr(BackendP0Repository, "__protocol_attrs__", None)
    if attrs is not None:  # typing exposes this from 3.12; CI runs the 3.11 matrix floor.
        return set(attrs)
    return {
        name
        for name, value in vars(BackendP0Repository).items()
        if not name.startswith("_") and callable(value)
    }


def test_the_repository_serves_the_protocol_the_tools_need() -> None:
    members = _protocol_members()
    assert members == {"save", "get", "list_records"}
    for name in members:
        assert callable(getattr(PostgresBackendP0Repository, name)), name
    # The application layer owns the transaction, so this register must not offer to end it.
    assert not hasattr(PostgresBackendP0Repository, "persist")
    assert not hasattr(PostgresBackendP0Repository, "commit")


def test_the_constructor_holds_the_connection_without_touching_it() -> None:
    # CB-15: on the production runtime this object is the request-scoped proxy, so a statement
    # issued while the WSGI app is being built raises REQUEST_CONNECTION_MISSING for every route.
    repository, connection = _repository()
    assert repository.connection is connection
    assert connection.statements == []


def test_initialize_emits_only_psycopg_portable_schema() -> None:
    repository, connection = _repository()

    repository.initialize()

    assert connection.created == [
        "backend_p0_schema_version",
        "backend_p0_records",
        "idx_backend_p0_project",
    ]
    assert connection.schema_version == 1
    # The cold start is serialized, and it is the first statement so two booting instances cannot
    # both reach CREATE TABLE on an empty schema.
    assert "pg_advisory_xact_lock" in connection.statements[0][0]
    text = "\n".join(sql for sql, _ in connection.statements)
    assert "ON CONFLICT (id) DO UPDATE SET version=excluded.version" in text
    assert "PRAGMA" not in text.upper()
    assert "executescript" not in text
    assert not any("?" in sql for sql, _ in connection.statements), "psycopg binds %s, not ?"
    # Schema only: nothing about a tenant's records is written by a converging boot.
    for sql, _ in connection.statements:
        assert not sql.strip().upper().startswith("INSERT INTO backend_p0_records")


def test_a_new_record_lands_at_revision_one() -> None:
    repository, connection = _repository()

    stored = repository.save(_rfq())

    assert stored.record_revision == 1
    assert stored.record.rfq_id == RFQ
    assert connection.last_sql.startswith("INSERT INTO backend_p0_records")
    assert connection.last_params[:4] == (TENANT, PROJECT, RECORD_TYPE, RFQ)
    assert connection.last_params[4] == "procurement-rfq.v1"
    assert connection.last_params[5] == 7  # the project revision the scope carries
    assert connection.last_params[6] == 1
    assert connection.last_params[7] == "issued"
    assert len(connection.last_params) == 12


def test_an_absent_record_with_an_expected_revision_is_refused() -> None:
    repository, _ = _repository()

    # A caller that believes it holds revision 4 must not silently create the record instead.
    with pytest.raises(OptimisticLockError, match="Record does not exist"):
        repository.save(_rfq(), expected_revision=4)


def test_an_update_bumps_the_revision_and_keeps_one_row() -> None:
    repository, connection = _repository()
    repository.save(_rfq())

    stored = repository.save(_rfq(status="closed"), expected_revision=1)

    assert stored.record_revision == 2
    assert stored.record.status == "closed"
    assert len(connection.rows) == 1
    assert connection.last_sql.startswith("UPDATE backend_p0_records SET")
    assert connection.rows[(TENANT, PROJECT, RECORD_TYPE, RFQ)]["status"] == "closed"


def test_an_update_without_an_expected_revision_is_refused() -> None:
    repository, _ = _repository()
    repository.save(_rfq())

    with pytest.raises(OptimisticLockError, match="expected_revision is required for an update"):
        repository.save(_rfq(status="closed"))


def test_a_stale_expected_revision_is_refused() -> None:
    repository, connection = _repository()
    repository.save(_rfq())
    repository.save(_rfq(status="closed"), expected_revision=1)

    with pytest.raises(OptimisticLockError, match="Stale record revision: expected 1, current 2"):
        repository.save(_rfq(status="awarded"), expected_revision=1)
    assert connection.rows[(TENANT, PROJECT, RECORD_TYPE, RFQ)]["status"] == "closed"


def test_a_row_that_moved_under_the_update_is_refused() -> None:
    # Negative control for the WHERE clause: the UPDATE compares the revision it read, so a writer
    # that lands between the read and the statement makes it affect zero rows rather than quietly
    # overwriting. The repository's own comparison cannot catch this -- it saw revision 1.
    repository, connection = _repository()
    repository.save(_rfq())
    connection.race_after_select = lambda row: row.update(record_revision=41)

    with pytest.raises(OptimisticLockError, match="Concurrent record update detected"):
        repository.save(_rfq(status="awarded"), expected_revision=1)
    assert connection.rows[(TENANT, PROJECT, RECORD_TYPE, RFQ)]["status"] == "issued"


def test_a_read_rebuilds_the_model_from_the_stored_json() -> None:
    repository, _ = _repository()
    repository.save(_rfq())

    stored = repository.get(TENANT, PROJECT, RECORD_TYPE, RFQ)

    assert stored is not None
    record = stored.record
    assert isinstance(record, ProcurementRFQ)
    assert stored.record_revision == 1
    assert record.scope.tenant_id == TENANT
    assert record.supplier_ids == ("sup-alco", "sup-steelco")
    # Decimal survives as text, not as a float: a quote's quantity is a commercial figure.
    assert record.items[0].quantity == Decimal("240.5")
    assert record.items[0].attributes == {"grade": "B500"}
    assert record.due_at == datetime(2026, 12, 30, 17, 0, tzinfo=timezone.utc)
    assert record.attributes == {"cubi.ai/bidComparisonPolicy": {"approved": True}}


def test_a_foreign_tenant_cannot_see_the_row() -> None:
    repository, _ = _repository()
    repository.save(_rfq())

    assert repository.get(OTHER_TENANT, PROJECT, RECORD_TYPE, RFQ) is None
    assert repository.get(TENANT, "project-other", RECORD_TYPE, RFQ) is None
    assert repository.list_records(OTHER_TENANT, PROJECT) == ()


def test_a_bid_read_filters_by_record_type_and_stays_scoped() -> None:
    repository, connection = _repository()
    repository.save(_rfq())
    repository.save(_quote())

    stored = repository.list_records(
        TENANT, PROJECT, ("procurement_rfq", "procurement_quote")
    )

    assert [type(item.record).__name__ for item in stored] == [
        "ProcurementQuote",
        "ProcurementRFQ",
    ]
    assert connection.last_params == (TENANT, PROJECT, "procurement_rfq", "procurement_quote")
    assert connection.last_sql.count("%s") == 4
    assert "ORDER BY record_type, record_id" in connection.last_sql


def test_the_listing_order_is_the_sql_contract_not_the_callers_order() -> None:
    # The sequence is lexical over the row key, so a quote precedes its RFQ whichever way the caller
    # lists the types. The bid tools query one type per read (ai_action_bid_tools.py:244), which is
    # why nothing in their behaviour ever exposed this -- and why the deployed live leg, the first
    # run against a real server, was the one that contradicted the assumption.
    postgres, _ = _repository()
    sqlite = SQLiteBackendP0Repository(sqlite3.connect(":memory:", check_same_thread=False))
    for store in (postgres, sqlite):
        store.save(_rfq())
        store.save(_quote())
    ordered = ["ProcurementQuote", "ProcurementRFQ"]

    assert [
        type(item.record).__name__
        for item in postgres.list_records(TENANT, PROJECT, ("procurement_rfq", "procurement_quote"))
    ] == ordered
    assert [
        type(item.record).__name__
        for item in postgres.list_records(TENANT, PROJECT, ("procurement_quote", "procurement_rfq"))
    ] == ordered
    assert [
        type(item.record).__name__
        for item in sqlite.list_records(TENANT, PROJECT, ("procurement_rfq", "procurement_quote"))
    ] == ordered
    assert [type(item.record).__name__ for item in postgres.list_records(TENANT, PROJECT)] == ordered


def test_an_unfiltered_list_is_still_scoped_to_one_project() -> None:
    repository, connection = _repository()
    repository.save(_rfq())
    repository.save(_rfq(tenant_id=OTHER_TENANT))

    stored = repository.list_records(TENANT, PROJECT)

    assert [item.record.rfq_id for item in stored] == [RFQ]
    assert connection.last_params == (TENANT, PROJECT)
    assert " IN (" not in connection.last_sql


def test_a_validity_written_as_an_instant_still_reads_as_a_day() -> None:
    # ``ProcurementQuote.valid_until`` is a ``date`` but the model checks it with isinstance(value,
    # date), which admits a datetime. One such write used to poison every later read of the whole
    # register; the shared decoder is what recovers the day, and the Postgres path uses it too.
    repository, _ = _repository()
    repository.save(
        _quote(
            quote_id="q-steelco",
            supplier_id="sup-steelco",
            valid_until=datetime(2027, 1, 15, 0, 0, tzinfo=timezone.utc),  # type: ignore[arg-type]
        )
    )

    stored = repository.get(TENANT, PROJECT, "procurement_quote", "q-steelco")

    assert stored is not None
    assert stored.record.valid_until == date(2027, 1, 15)


def test_the_two_stores_agree_on_the_same_records() -> None:
    # The capability claim is that the assistant and the P0 boundary read one register. Same
    # scenario through each store: same revision sequence, same decoded model, same listing.
    postgres, _ = _repository()
    sqlite = SQLiteBackendP0Repository(sqlite3.connect(":memory:", check_same_thread=False))
    first = _rfq()
    second = _rfq(status="awarded")

    postgres_revisions = [
        postgres.save(first).record_revision,
        postgres.save(second, expected_revision=1).record_revision,
    ]
    sqlite_revisions = [
        sqlite.save(first).record_revision,
        sqlite.save(second, expected_revision=1).record_revision,
    ]
    assert postgres_revisions == sqlite_revisions == [1, 2]

    postgres_read = postgres.get(TENANT, PROJECT, RECORD_TYPE, RFQ)
    sqlite_read = sqlite.get(TENANT, PROJECT, RECORD_TYPE, RFQ)
    assert postgres_read is not None and sqlite_read is not None
    assert postgres_read.record == sqlite_read.record
    assert postgres_read.record_revision == sqlite_read.record_revision
    assert [type(item.record).__name__ for item in postgres.list_records(TENANT, PROJECT)] == [
        type(item.record).__name__ for item in sqlite.list_records(TENANT, PROJECT)
    ]

    with pytest.raises(OptimisticLockError, match="Stale record revision"):
        postgres.save(first, expected_revision=5)
    with pytest.raises(OptimisticLockError, match="Stale record revision"):
        sqlite.save(first, expected_revision=5)
    with pytest.raises(OptimisticLockError, match="expected_revision is required"):
        postgres.save(second)
    with pytest.raises(OptimisticLockError, match="expected_revision is required"):
        sqlite.save(second)


def test_the_registry_answers_the_three_procurement_capabilities() -> None:
    repository, _ = _repository()
    dependencies = build_bid_dependencies(
        repository=repository,
        administration=object(),  # type: ignore[arg-type]
        authorization_policy=object(),  # type: ignore[arg-type]
    )

    names = sorted(
        tool.tool_name
        for tool in build_ai_action_tools(
            idempotency_store=object(),  # type: ignore[arg-type]
            transaction_manager=object(),
            bids=dependencies,
        )
    )
    assert names == sorted(BID_TOOL_NAMES)
    # Without the register the family registers nothing at all -- absent, not stubbed -- and this
    # call, which supplies no other capability, cannot even build a registry. That refusal is the
    # shipped guard against a mounted registry silently answering for a capability it lacks.
    with pytest.raises(AIActionRuntimeError, match="AI_ACTION_TOOL_REGISTRY_EMPTY"):
        build_ai_action_tools(
            idempotency_store=object(),  # type: ignore[arg-type]
            transaction_manager=object(),
            bids=None,
        )


def test_production_composes_the_register_instead_of_passing_none() -> None:
    # The one guard against a silent revert to the absent capability: the deployed composition must
    # build the Postgres register and hand its dependencies to the single registry.
    source = Path(pr.__file__).read_text(encoding="utf-8")
    assert "PostgresBackendP0Repository(connection)" in source
    assert "bids=ai_bid_dependencies" in source
    assert "bids=None" not in source
    # The currency side is the deployment's own service, not a second store.
    assert "AdministrationApplicationService(\n                administration_store" in source
