from __future__ import annotations

import json
import sqlite3
from datetime import date
from decimal import Decimal
from typing import Any

from .errors import OptimisticLockError
from .models import Record, record_id, resource_type
from .repository import BackendP0Repository, StoredRecord

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS backend_p0_schema_version (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS backend_p0_records (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    record_type TEXT NOT NULL,
    record_id TEXT NOT NULL,
    contract_version TEXT NOT NULL,
    project_revision INTEGER NOT NULL,
    record_revision INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, record_type, record_id)
);
CREATE INDEX IF NOT EXISTS idx_backend_p0_project
    ON backend_p0_records (tenant_id, project_id, record_type, project_revision);
"""


class SQLiteBackendP0Repository(BackendP0Repository):
    """Durable P0 persistence; application layer owns transaction boundaries."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.executescript(SCHEMA_SQL)
        self.connection.execute(
            "INSERT INTO backend_p0_schema_version (id, version) VALUES (1, ?) "
            "ON CONFLICT(id) DO UPDATE SET version=excluded.version",
            (SCHEMA_VERSION,),
        )
        self.connection.commit()

    def save(self, record: Record, expected_revision: int | None = None) -> StoredRecord:
        record.validate()
        rtype = resource_type(record)
        rid = record_id(record)
        payload = record.as_dict()
        scope = record.scope
        audit = record.audit

        row = self.connection.execute(
            "SELECT record_revision FROM backend_p0_records "
            "WHERE tenant_id=? AND project_id=? AND record_type=? AND record_id=?",
            (scope.tenant_id, scope.project_id, rtype, rid),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise OptimisticLockError(
                    f"Record does not exist: expected revision {expected_revision}"
                )
            revision = 1
            self.connection.execute(
                "INSERT INTO backend_p0_records "
                "(tenant_id, project_id, record_type, record_id, contract_version, "
                "project_revision, record_revision, status, created_by, created_at, updated_at, payload_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    scope.tenant_id,
                    scope.project_id,
                    rtype,
                    rid,
                    payload["contract_version"],
                    scope.project_revision,
                    revision,
                    _record_status(payload),
                    audit.created_by,
                    audit.created_at.isoformat(),
                    audit.updated_at.isoformat(),
                    json.dumps(payload, sort_keys=True, separators=(",", ":"), default=_json_default),
                ),
            )
            return StoredRecord(record, revision)

        current_revision = int(row[0])
        if expected_revision is None:
            raise OptimisticLockError("expected_revision is required for an update")
        if expected_revision != current_revision:
            raise OptimisticLockError(
                f"Stale record revision: expected {expected_revision}, current {current_revision}"
            )
        revision = current_revision + 1
        cursor = self.connection.execute(
            "UPDATE backend_p0_records SET contract_version=?, project_revision=?, record_revision=?, "
            "status=?, created_by=?, created_at=?, updated_at=?, payload_json=? "
            "WHERE tenant_id=? AND project_id=? AND record_type=? AND record_id=? AND record_revision=?",
            (
                payload["contract_version"],
                scope.project_revision,
                revision,
                _record_status(payload),
                audit.created_by,
                audit.created_at.isoformat(),
                audit.updated_at.isoformat(),
                json.dumps(payload, sort_keys=True, separators=(",", ":"), default=_json_default),
                scope.tenant_id,
                scope.project_id,
                rtype,
                rid,
                expected_revision,
            ),
        )
        if cursor.rowcount != 1:
            raise OptimisticLockError("Concurrent record update detected")
        return StoredRecord(record, revision)

    def get(self, tenant_id: str, project_id: str, record_type: str, record_id: str) -> StoredRecord | None:
        row = self.connection.execute(
            "SELECT payload_json, record_revision FROM backend_p0_records "
            "WHERE tenant_id=? AND project_id=? AND record_type=? AND record_id=?",
            (tenant_id, project_id, record_type, record_id),
        ).fetchone()
        if row is None:
            return None
        return StoredRecord(_record_from_payload(json.loads(row[0])), int(row[1]))

    def list_records(self, tenant_id: str, project_id: str, record_types: tuple[str, ...] = ()) -> tuple[StoredRecord, ...]:
        if record_types:
            placeholders = ",".join("?" for _ in record_types)
            rows = self.connection.execute(
                "SELECT payload_json, record_revision FROM backend_p0_records "
                f"WHERE tenant_id=? AND project_id=? AND record_type IN ({placeholders}) "
                "ORDER BY record_type, record_id",
                (tenant_id, project_id, *record_types),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT payload_json, record_revision FROM backend_p0_records "
                "WHERE tenant_id=? AND project_id=? ORDER BY record_type, record_id",
                (tenant_id, project_id),
            ).fetchall()
        return tuple(StoredRecord(_record_from_payload(json.loads(payload)), int(revision)) for payload, revision in rows)



class PostgresBackendP0Repository(BackendP0Repository):
    """The P0 record register on the engine a deployment actually runs.

    ``SQLiteBackendP0Repository`` was the only durable implementation of the protocol, and its
    constructor runs ``executescript`` plus a commit. On ``ProductionRuntime`` that connection
    object is the request-scoped proxy, so a statement issued while ``get_runtime()`` is still
    building the WSGI app raises ``REQUEST_CONNECTION_MISSING`` and takes every route down -- the
    CB-15 failure shape. This class holds the connection without touching it, binds ``%s`` for
    psycopg, and takes its schema from ``initialize()``, which migration step 62 calls, so the
    relations arrive on boot rather than on a click path.

    Same four-part key, same JSON payload text, same revision rules as the SQLite register, so the
    procurement tools (``procurement.bid_read`` and its two siblings) and the P0 HTTP boundary read
    one register instead of two stores that can disagree about a quote. ``_record_from_payload`` is
    shared with the SQLite path deliberately: a row written by either store has to be readable by
    the other, and one decoder is what makes that true rather than a hope.

    Deliberately absent: ``persist`` and any commit. The application layer owns the transaction
    boundary, and on the request-scoped proxy a repository that commits would end a transaction the
    migration or the route is still composing.
    """

    _SCHEMA_LOCK = "cubi-backend-p0-schema-v1"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        # Two instances booting against an empty schema can both reach ``CREATE TABLE IF NOT
        # EXISTS`` and one receives a duplicate-object error, so the cold start is serialized the
        # way the change-claim and field-operation registers serialize theirs.
        self.connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (self._SCHEMA_LOCK,)
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS backend_p0_schema_version (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                version INTEGER NOT NULL
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS backend_p0_records (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                record_type TEXT NOT NULL,
                record_id TEXT NOT NULL,
                contract_version TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                record_revision INTEGER NOT NULL,
                status TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, record_type, record_id)
            )"""
        )
        # A bid read lists one project's quotes and comparisons, which is exactly the prefix this
        # index covers; without it the deployed register degrades to a sequential scan of every
        # tenant's procurement rows.
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_backend_p0_project "
            "ON backend_p0_records (tenant_id, project_id, record_type, project_revision)"
        )
        self.connection.execute(
            "INSERT INTO backend_p0_schema_version (id, version) VALUES (1, %s) "
            "ON CONFLICT (id) DO UPDATE SET version=excluded.version",
            (SCHEMA_VERSION,),
        )

    def save(self, record: Record, expected_revision: int | None = None) -> StoredRecord:
        record.validate()
        rtype = resource_type(record)
        rid = record_id(record)
        payload = record.as_dict()
        scope = record.scope
        audit = record.audit
        body = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), default=_json_default
        )

        row = self.connection.execute(
            "SELECT record_revision FROM backend_p0_records "
            "WHERE tenant_id=%s AND project_id=%s AND record_type=%s AND record_id=%s",
            (scope.tenant_id, scope.project_id, rtype, rid),
        ).fetchone()
        if row is None:
            if expected_revision not in (None, 0):
                raise OptimisticLockError(
                    f"Record does not exist: expected revision {expected_revision}"
                )
            self.connection.execute(
                "INSERT INTO backend_p0_records "
                "(tenant_id, project_id, record_type, record_id, contract_version, "
                "project_revision, record_revision, status, created_by, created_at, updated_at, "
                "payload_json) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    scope.tenant_id,
                    scope.project_id,
                    rtype,
                    rid,
                    payload["contract_version"],
                    scope.project_revision,
                    1,
                    _record_status(payload),
                    audit.created_by,
                    audit.created_at.isoformat(),
                    audit.updated_at.isoformat(),
                    body,
                ),
            )
            return StoredRecord(record, 1)

        current_revision = int(row[0])
        if expected_revision is None:
            raise OptimisticLockError("expected_revision is required for an update")
        if expected_revision != current_revision:
            raise OptimisticLockError(
                f"Stale record revision: expected {expected_revision}, current {current_revision}"
            )
        revision = current_revision + 1
        cursor = self.connection.execute(
            "UPDATE backend_p0_records SET contract_version=%s, project_revision=%s, "
            "record_revision=%s, status=%s, created_by=%s, created_at=%s, updated_at=%s, "
            "payload_json=%s "
            "WHERE tenant_id=%s AND project_id=%s AND record_type=%s AND record_id=%s "
            "AND record_revision=%s",
            (
                payload["contract_version"],
                scope.project_revision,
                revision,
                _record_status(payload),
                audit.created_by,
                audit.created_at.isoformat(),
                audit.updated_at.isoformat(),
                body,
                scope.tenant_id,
                scope.project_id,
                rtype,
                rid,
                expected_revision,
            ),
        )
        if cursor.rowcount != 1:
            raise OptimisticLockError("Concurrent record update detected")
        return StoredRecord(record, revision)

    def get(
        self, tenant_id: str, project_id: str, record_type: str, record_id: str
    ) -> StoredRecord | None:
        row = self.connection.execute(
            "SELECT payload_json, record_revision FROM backend_p0_records "
            "WHERE tenant_id=%s AND project_id=%s AND record_type=%s AND record_id=%s",
            (tenant_id, project_id, record_type, record_id),
        ).fetchone()
        if row is None:
            return None
        return StoredRecord(_record_from_payload(json.loads(str(row[0]))), int(row[1]))

    def list_records(
        self, tenant_id: str, project_id: str, record_types: tuple[str, ...] = ()
    ) -> tuple[StoredRecord, ...]:
        if record_types:
            placeholders = ", ".join("%s" for _ in record_types)
            rows = self.connection.execute(
                "SELECT payload_json, record_revision FROM backend_p0_records "
                f"WHERE tenant_id=%s AND project_id=%s AND record_type IN ({placeholders}) "
                "ORDER BY record_type, record_id",
                (tenant_id, project_id, *record_types),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT payload_json, record_revision FROM backend_p0_records "
                "WHERE tenant_id=%s AND project_id=%s ORDER BY record_type, record_id",
                (tenant_id, project_id),
            ).fetchall()
        return tuple(
            StoredRecord(_record_from_payload(json.loads(str(payload))), int(revision))
            for payload, revision in rows
        )


def _record_status(payload: dict) -> str:
    status = payload.get("status")
    if isinstance(status, str):
        return status
    attendance_status = payload.get("attendance_status")
    if isinstance(attendance_status, str):
        return attendance_status
    raise ValueError("Record payload does not expose a persistence status")


def _json_default(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _day(value: object) -> date:
    """Read back the calendar day a ``date`` field was written with.

    ``ProcurementQuote.valid_until`` is declared a ``date``, but the model checks it with
    ``isinstance(value, date)``, which also admits a ``datetime``. Such a row serializes as
    ``2027-01-15T00:00:00+00:00``, and ``date.fromisoformat`` refuses that text -- so one write of an
    instant makes every later read of the whole register raise, and the row cannot be repaired. The
    day the record means is recovered from the text instead of losing it.
    """

    head = value[:10] if isinstance(value, str) and len(value) > 10 else value
    return date.fromisoformat(head)  # type: ignore[arg-type]


def _record_from_payload(payload: dict) -> Record:
    from datetime import date, datetime
    from .models import (
        AuditMetadata,
        BackendScope,
        ChangeNotice,
        EvidenceRef,
        FieldDailyLog,
        FieldDailyLogEntry,
        FieldIssue,
        ProcurementRFQ,
        ProcurementRFQItem,
        FieldActivityAllocation,
        FieldTimecard,
        EquipmentStatusReport,
        FieldInspectionItem,
        FieldInspection,
        QualityRecord,
        SafetyObservation,
        PunchItem,
        ChangeCase,
        ClaimRecord,
        ProcurementQuoteItem,
        ProcurementQuote,
        ProcurementBidComparisonEntry,
        ProcurementBidComparison,
        PurchaseOrderItem,
        PurchaseOrder,
        ProcurementCommitment,
        ProcurementDeliveryItem,
        ProcurementDelivery,
    )

    scope_data = payload["scope"]
    scope = BackendScope(
        scope_data["tenant_id"],
        scope_data["project_id"],
        int(scope_data["project_revision"]),
    )
    a = payload["audit"]
    audit = AuditMetadata(
        created_by=a["created_by"],
        created_at=datetime.fromisoformat(a["created_at"]),
        updated_at=datetime.fromisoformat(a["updated_at"]),
        correlation_id=a.get("correlation_id"),
        source=a.get("source"),
    )
    evidence = tuple(EvidenceRef(**item) for item in payload.get("evidence_refs", []))
    if payload["contract_version"] == "field-daily-log.v1":
        entries = tuple(
            FieldDailyLogEntry(
                entry_id=item["entry_id"],
                category=item["category"],
                text_key=item["text_key"],
                activity_ids=tuple(item.get("activity_ids", [])),
                resource_ids=tuple(item.get("resource_ids", [])),
                quantity=None if item.get("quantity") is None else Decimal(str(item["quantity"])),
                unit=item.get("unit"),
                attributes=item.get("attributes", {}),
            )
            for item in payload["entries"]
        )
        return FieldDailyLog(
            log_id=payload["log_id"],
            scope=scope,
            log_date=date.fromisoformat(payload["log_date"]),
            location_key=payload["location_key"],
            status=payload["status"],
            entries=entries,
            audit=audit,
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "field-issue.v1":
        return FieldIssue(
            issue_id=payload["issue_id"],
            scope=scope,
            category=payload["category"],
            severity=payload["severity"],
            status=payload["status"],
            title_key=payload["title_key"],
            reported_by=payload["reported_by"],
            audit=audit,
            detail_key=payload.get("detail_key"),
            location_key=payload.get("location_key"),
            activity_ids=tuple(payload.get("activity_ids", [])),
            evidence_refs=evidence,
            attributes=payload.get("attributes", {}),
        )
    if payload["contract_version"] == "change-notice.v1":
        return ChangeNotice(
            notice_id=payload["notice_id"],
            scope=scope,
            notice_type=payload["notice_type"],
            status=payload["status"],
            title_key=payload["title_key"],
            submitted_by=payload["submitted_by"],
            audit=audit,
            detail_key=payload.get("detail_key"),
            notice_date=date.fromisoformat(payload["notice_date"]) if payload.get("notice_date") else None,
            schedule_refs=tuple(payload.get("schedule_refs", [])),
            cost_refs=tuple(payload.get("cost_refs", [])),
            dependency_refs=tuple(payload.get("dependency_refs", [])),
            evidence_refs=evidence,
            approval_required=payload.get("approval_required", True),
            attributes=payload.get("attributes", {}),
        )



    if payload["contract_version"] == "change-case.v1":
        return ChangeCase(
            change_id=payload["change_id"],
            scope=scope,
            change_type=payload["change_type"],
            status=payload["status"],
            title_key=payload["title_key"],
            initiated_by=payload["initiated_by"],
            audit=audit,
            detail_key=payload.get("detail_key"),
            originating_notice_id=payload.get("originating_notice_id"),
            schedule_refs=tuple(payload.get("schedule_refs", [])),
            cost_refs=tuple(payload.get("cost_refs", [])),
            dependency_refs=tuple(payload.get("dependency_refs", [])),
            impact_link_ids=tuple(payload.get("impact_link_ids", [])),
            implementation_activity_ids=tuple(payload.get("implementation_activity_ids", [])),
            approval_required=payload.get("approval_required", True),
            approved_by=payload.get("approved_by"),
            approved_at=datetime.fromisoformat(payload["approved_at"]) if payload.get("approved_at") else None,
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "claim-record.v1":
        return ClaimRecord(
            claim_id=payload["claim_id"],
            scope=scope,
            claim_type=payload["claim_type"],
            status=payload["status"],
            title_key=payload["title_key"],
            submitted_by=payload["submitted_by"],
            audit=audit,
            detail_key=payload.get("detail_key"),
            originating_notice_id=payload.get("originating_notice_id"),
            change_id=payload.get("change_id"),
            schedule_refs=tuple(payload.get("schedule_refs", [])),
            cost_refs=tuple(payload.get("cost_refs", [])),
            impact_link_ids=tuple(payload.get("impact_link_ids", [])),
            entitlement_reference=payload.get("entitlement_reference"),
            quantum_reference=payload.get("quantum_reference"),
            decision_reference=payload.get("decision_reference"),
            approval_required=payload.get("approval_required", True),
            decided_by=payload.get("decided_by"),
            decided_at=datetime.fromisoformat(payload["decided_at"]) if payload.get("decided_at") else None,
            evidence_refs=evidence,
        )

    if payload["contract_version"] == "procurement-quote.v1":
        items = tuple(
            ProcurementQuoteItem(
                item_id=item["item_id"],
                description_key=item["description_key"],
                quantity=Decimal(str(item["quantity"])),
                unit=item["unit"],
                unit_price=Decimal(str(item["unit_price"])),
                lead_time_days=item.get("lead_time_days"),
                activity_ids=tuple(item.get("activity_ids", [])),
                attributes=item.get("attributes", {}),
            )
            for item in payload.get("items", [])
        )
        return ProcurementQuote(
            quote_id=payload["quote_id"],
            scope=scope,
            rfq_id=payload["rfq_id"],
            supplier_id=payload["supplier_id"],
            status=payload["status"],
            currency=payload["currency"],
            valid_until=_day(payload["valid_until"]),
            items=items,
            audit=audit,
            delivery_terms_key=payload.get("delivery_terms_key"),
            payment_terms_key=payload.get("payment_terms_key"),
            notes_key=payload.get("notes_key"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "procurement-bid-comparison.v1":
        entries = tuple(
            ProcurementBidComparisonEntry(
                quote_id=item["quote_id"],
                supplier_id=item["supplier_id"],
                compliance_status=item["compliance_status"],
                evaluator_notes_key=item.get("evaluator_notes_key"),
                technical_reference=item.get("technical_reference"),
                commercial_reference=item.get("commercial_reference"),
            )
            for item in payload.get("entries", [])
        )
        return ProcurementBidComparison(
            comparison_id=payload["comparison_id"],
            scope=scope,
            rfq_id=payload["rfq_id"],
            status=payload["status"],
            entries=entries,
            audit=audit,
            selected_quote_id=payload.get("selected_quote_id"),
            selected_supplier_id=payload.get("selected_supplier_id"),
            decision_reference=payload.get("decision_reference"),
            approved_by=payload.get("approved_by"),
            approved_at=datetime.fromisoformat(payload["approved_at"]) if payload.get("approved_at") else None,
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "purchase-order.v1":
        items = tuple(
            PurchaseOrderItem(
                item_id=item["item_id"],
                description_key=item["description_key"],
                quantity=Decimal(str(item["quantity"])),
                unit=item["unit"],
                unit_price=Decimal(str(item["unit_price"])),
                activity_ids=tuple(item.get("activity_ids", [])),
                delivery_location_key=item.get("delivery_location_key"),
            )
            for item in payload.get("items", [])
        )
        return PurchaseOrder(
            po_id=payload["po_id"],
            scope=scope,
            supplier_id=payload["supplier_id"],
            status=payload["status"],
            currency=payload["currency"],
            items=items,
            audit=audit,
            rfq_id=payload.get("rfq_id"),
            quote_id=payload.get("quote_id"),
            order_date=date.fromisoformat(payload["order_date"]) if payload.get("order_date") else None,
            required_delivery_date=date.fromisoformat(payload["required_delivery_date"]) if payload.get("required_delivery_date") else None,
            commitment_id=payload.get("commitment_id"),
            approval_reference=payload.get("approval_reference"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "procurement-commitment.v1":
        return ProcurementCommitment(
            commitment_id=payload["commitment_id"],
            scope=scope,
            status=payload["status"],
            supplier_id=payload["supplier_id"],
            currency=payload["currency"],
            committed_amount=Decimal(str(payload["committed_amount"])),
            audit=audit,
            po_id=payload.get("po_id"),
            cost_refs=tuple(payload.get("cost_refs", [])),
            activity_ids=tuple(payload.get("activity_ids", [])),
            release_reference=payload.get("release_reference"),
            notes_key=payload.get("notes_key"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "procurement-delivery.v1":
        items = tuple(
            ProcurementDeliveryItem(
                item_id=item["item_id"],
                quantity_received=Decimal(str(item["quantity_received"])),
                unit=item["unit"],
                inspection_id=item.get("inspection_id"),
                punch_id=item.get("punch_id"),
                acceptance_status=item.get("acceptance_status", "pending"),
            )
            for item in payload.get("items", [])
        )
        return ProcurementDelivery(
            delivery_id=payload["delivery_id"],
            scope=scope,
            po_id=payload["po_id"],
            supplier_id=payload["supplier_id"],
            status=payload["status"],
            delivery_date=date.fromisoformat(payload["delivery_date"]),
            items=items,
            audit=audit,
            location_key=payload.get("location_key"),
            receipt_reference=payload.get("receipt_reference"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "field-inspection.v1":
        checklist = tuple(
            FieldInspectionItem(
                item_id=item["item_id"],
                criterion_key=item["criterion_key"],
                result=item["result"],
                comment_key=item.get("comment_key"),
            )
            for item in payload.get("checklist", [])
        )
        return FieldInspection(
            inspection_id=payload["inspection_id"],
            scope=scope,
            inspection_type_key=payload["inspection_type_key"],
            subject_type=payload["subject_type"],
            subject_id=payload["subject_id"],
            inspection_date=date.fromisoformat(payload["inspection_date"]),
            inspector_id=payload["inspector_id"],
            status=payload["status"],
            result=payload["result"],
            checklist=checklist,
            audit=audit,
            location_key=payload.get("location_key"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "quality-record.v1":
        return QualityRecord(
            record_id=payload["record_id"],
            scope=scope,
            category_key=payload["category_key"],
            severity=payload["severity"],
            status=payload["status"],
            title_key=payload["title_key"],
            reported_by=payload["reported_by"],
            audit=audit,
            detail_key=payload.get("detail_key"),
            location_key=payload.get("location_key"),
            activity_ids=tuple(payload.get("activity_ids", [])),
            inspection_id=payload.get("inspection_id"),
            specification_reference=payload.get("specification_reference"),
            corrective_action_key=payload.get("corrective_action_key"),
            disposition_key=payload.get("disposition_key"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "safety-observation.v1":
        return SafetyObservation(
            observation_id=payload["observation_id"],
            scope=scope,
            category_key=payload["category_key"],
            severity=payload["severity"],
            status=payload["status"],
            title_key=payload["title_key"],
            observed_by=payload["observed_by"],
            audit=audit,
            location_key=payload.get("location_key"),
            activity_ids=tuple(payload.get("activity_ids", [])),
            immediate_action_key=payload.get("immediate_action_key"),
            root_cause_key=payload.get("root_cause_key"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "punch-item.v1":
        return PunchItem(
            punch_id=payload["punch_id"],
            scope=scope,
            category_key=payload["category_key"],
            priority=payload["priority"],
            status=payload["status"],
            title_key=payload["title_key"],
            reported_by=payload["reported_by"],
            audit=audit,
            location_key=payload.get("location_key"),
            activity_ids=tuple(payload.get("activity_ids", [])),
            responsible_party_id=payload.get("responsible_party_id"),
            due_date=date.fromisoformat(payload["due_date"]) if payload.get("due_date") else None,
            verification_by=payload.get("verification_by"),
            closeout_code_key=payload.get("closeout_code_key"),
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "field-timecard.v1":
        allocations = tuple(
            FieldActivityAllocation(
                activity_id=item["activity_id"],
                quantity=Decimal(str(item["quantity"])),
                unit=item["unit"],
            )
            for item in payload.get("activity_allocations", [])
        )
        return FieldTimecard(
            timecard_id=payload["timecard_id"],
            scope=scope,
            person_id=payload["person_id"],
            log_date=date.fromisoformat(payload["log_date"]),
            workplace_key=payload["workplace_key"],
            attendance_status=payload["attendance_status"],
            audit=audit,
            start_at=datetime.fromisoformat(payload["start_at"]) if payload.get("start_at") else None,
            end_at=datetime.fromisoformat(payload["end_at"]) if payload.get("end_at") else None,
            activity_allocations=allocations,
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "equipment-status-report.v1":
        allocations = tuple(
            FieldActivityAllocation(
                activity_id=item["activity_id"],
                quantity=Decimal(str(item["quantity"])),
                unit=item["unit"],
            )
            for item in payload.get("activity_allocations", [])
        )
        return EquipmentStatusReport(
            report_id=payload["report_id"],
            scope=scope,
            equipment_id=payload["equipment_id"],
            report_date=date.fromisoformat(payload["report_date"]),
            workplace_key=payload["workplace_key"],
            status=payload["status"],
            reported_by=payload["reported_by"],
            audit=audit,
            breakdown_cause_key=payload.get("breakdown_cause_key"),
            activity_allocations=allocations,
            meter_hours=Decimal(str(payload["meter_hours"])) if payload.get("meter_hours") is not None else None,
            evidence_refs=evidence,
        )
    if payload["contract_version"] == "procurement-rfq.v1":
        items = tuple(
            ProcurementRFQItem(
                item_id=item["item_id"],
                description_key=item["description_key"],
                quantity=Decimal(str(item["quantity"])),
                unit=item["unit"],
                activity_ids=tuple(item.get("activity_ids", [])),
                attributes=item.get("attributes", {}),
            )
            for item in payload["items"]
        )
        return ProcurementRFQ(
            rfq_id=payload["rfq_id"],
            scope=scope,
            status=payload["status"],
            title_key=payload["title_key"],
            requested_by=payload["requested_by"],
            items=items,
            supplier_ids=tuple(payload.get("supplier_ids", [])),
            audit=audit,
            due_at=datetime.fromisoformat(payload["due_at"]) if payload.get("due_at") else None,
            attributes=payload.get("attributes", {}),
        )
    raise ValueError(f"Unsupported contract version: {payload['contract_version']}")
