from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol


class FieldOperationType(str, Enum):
    DAILY_LOG = "daily_log"
    ISSUE = "issue"
    OBSERVATION = "observation"
    INSPECTION = "inspection"
    QUALITY = "quality"
    SAFETY = "safety"
    PUNCH = "punch"
    PHOTO = "photo"


class FieldOperationError(ValueError):
    pass


class FieldOperationConflict(FieldOperationError):
    pass


@dataclass(frozen=True)
class FieldOperation:
    tenant_id: str
    project_id: str
    operation_id: str
    revision: int
    operation_type: FieldOperationType
    occurred_at: str
    actor_id: str
    payload: Mapping[str, object]
    location_ref: str | None = None

    def fingerprint(self) -> str:
        canonical = json.dumps(
            {
                "tenant_id": self.tenant_id,
                "project_id": self.project_id,
                "operation_id": self.operation_id,
                "revision": self.revision,
                "operation_type": self.operation_type.value,
                "occurred_at": self.occurred_at,
                "actor_id": self.actor_id,
                "location_ref": self.location_ref,
                "payload": dict(self.payload),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return sha256(canonical.encode("utf-8")).hexdigest()

    def validate(self) -> None:
        for name, value in (
            ("tenant_id", self.tenant_id),
            ("project_id", self.project_id),
            ("operation_id", self.operation_id),
            ("occurred_at", self.occurred_at),
            ("actor_id", self.actor_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise FieldOperationError(f"INVALID_FIELD_OPERATION_{name.upper()}")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 0:
            raise FieldOperationError("INVALID_FIELD_OPERATION_REVISION")
        if not isinstance(self.operation_type, FieldOperationType):
            raise FieldOperationError("INVALID_FIELD_OPERATION_TYPE")
        if not isinstance(self.payload, Mapping):
            raise FieldOperationError("INVALID_FIELD_OPERATION_PAYLOAD")


@dataclass(frozen=True)
class FieldOperationAudit:
    tenant_id: str
    project_id: str
    operation_id: str
    revision: int
    actor_id: str
    idempotency_key: str
    fingerprint: str


class FieldOperationRepository(Protocol):
    def get(self, tenant_id: str, project_id: str, operation_id: str) -> FieldOperation | None: ...
    def put(self, operation: FieldOperation) -> None: ...
    def append_audit(self, audit: FieldOperationAudit) -> None: ...
    def get_idempotency(self, tenant_id: str, project_id: str, key: str) -> FieldOperationAudit | None: ...
    def put_idempotency(self, audit: FieldOperationAudit) -> None: ...


class InMemoryFieldOperationRepository:
    def __init__(self) -> None:
        self.operations: dict[tuple[str, str, str], FieldOperation] = {}
        self.audits: list[FieldOperationAudit] = []
        self.idempotency: dict[tuple[str, str, str], FieldOperationAudit] = {}

    def get(self, tenant_id, project_id, operation_id):
        return self.operations.get((tenant_id, project_id, operation_id))

    def put(self, operation):
        operation.validate()
        self.operations[(operation.tenant_id, operation.project_id, operation.operation_id)] = operation

    def append_audit(self, audit):
        self.audits.append(audit)

    def get_idempotency(self, tenant_id, project_id, key):
        return self.idempotency.get((tenant_id, project_id, key))

    def put_idempotency(self, audit):
        self.idempotency[(audit.tenant_id, audit.project_id, audit.idempotency_key)] = audit



class SQLiteFieldOperationRepository:
    """Durable repository for field operations, over one SQLite connection.

    The in-memory repository proves the service contract; this one persists the
    same records and the same append-only idempotency/audit trail so a logged
    event survives the process and can be read back, which is what the
    log_field_event capability promises.
    """

    def __init__(self, connection) -> None:
        self.connection = connection
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS field_operation (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                operation_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                operation_type TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                location_ref TEXT,
                PRIMARY KEY (tenant_id, project_id, operation_id)
            )
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS field_operation_audit (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                operation_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                actor_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                UNIQUE (tenant_id, project_id, idempotency_key)
            )
            """
        )

    def get(self, tenant_id: str, project_id: str, operation_id: str) -> FieldOperation | None:
        row = self.connection.execute(
            "SELECT revision, operation_type, occurred_at, actor_id, payload_json, location_ref "
            "FROM field_operation WHERE tenant_id=? AND project_id=? AND operation_id=?",
            (tenant_id, project_id, operation_id),
        ).fetchone()
        if row is None:
            return None
        return FieldOperation(
            tenant_id=tenant_id,
            project_id=project_id,
            operation_id=operation_id,
            revision=int(row[0]),
            operation_type=FieldOperationType(row[1]),
            occurred_at=str(row[2]),
            actor_id=str(row[3]),
            payload=json.loads(str(row[4])),
            location_ref=row[5],
        )

    def put(self, operation: FieldOperation) -> None:
        operation.validate()
        self.connection.execute(
            "INSERT INTO field_operation "
            "(tenant_id, project_id, operation_id, revision, operation_type, occurred_at, "
            " actor_id, payload_json, location_ref) VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(tenant_id, project_id, operation_id) DO UPDATE SET "
            "revision=excluded.revision, operation_type=excluded.operation_type, "
            "occurred_at=excluded.occurred_at, actor_id=excluded.actor_id, "
            "payload_json=excluded.payload_json, location_ref=excluded.location_ref",
            (
                operation.tenant_id,
                operation.project_id,
                operation.operation_id,
                operation.revision,
                operation.operation_type.value,
                operation.occurred_at,
                operation.actor_id,
                json.dumps(dict(operation.payload), sort_keys=True, separators=(",", ":")),
                operation.location_ref,
            ),
        )

    def append_audit(self, audit: FieldOperationAudit) -> None:
        self.connection.execute(
            "INSERT INTO field_operation_audit "
            "(tenant_id, project_id, operation_id, revision, actor_id, idempotency_key, "
            " fingerprint, recorded_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                audit.tenant_id,
                audit.project_id,
                audit.operation_id,
                audit.revision,
                audit.actor_id,
                audit.idempotency_key,
                audit.fingerprint,
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    def get_idempotency(self, tenant_id: str, project_id: str, key: str) -> FieldOperationAudit | None:
        row = self.connection.execute(
            "SELECT operation_id, revision, actor_id, idempotency_key, fingerprint "
            "FROM field_operation_audit WHERE tenant_id=? AND project_id=? AND idempotency_key=?",
            (tenant_id, project_id, key),
        ).fetchone()
        if row is None:
            return None
        return FieldOperationAudit(
            tenant_id, project_id, str(row[0]), int(row[1]), str(row[2]), str(row[3]), str(row[4])
        )

    def put_idempotency(self, audit: FieldOperationAudit) -> None:
        # append_audit already stores the idempotency row; a second insert would
        # violate the unique key, so this is intentionally a no-op here.
        return None


class FieldOperationService:
    def __init__(self, repository: FieldOperationRepository) -> None:
        self.repository = repository

    def upsert(
        self,
        operation: FieldOperation,
        *,
        expected_revision: int,
        idempotency_key: str,
    ) -> FieldOperation:
        operation.validate()
        if operation.revision != expected_revision:
            raise FieldOperationConflict("FIELD_OPERATION_REVISION_CONFLICT")

        existing_key = self.repository.get_idempotency(
            operation.tenant_id, operation.project_id, idempotency_key
        )
        if existing_key is not None:
            if existing_key.fingerprint != operation.fingerprint():
                raise FieldOperationConflict("FIELD_OPERATION_IDEMPOTENCY_KEY_REUSE")
            existing = self.repository.get(
                operation.tenant_id, operation.project_id, operation.operation_id
            )
            if existing is None:
                raise FieldOperationConflict("FIELD_OPERATION_IDEMPOTENCY_RECORD_MISSING")
            return existing

        current = self.repository.get(
            operation.tenant_id, operation.project_id, operation.operation_id
        )
        actual_revision = 0 if current is None else current.revision
        if actual_revision != expected_revision:
            raise FieldOperationConflict("FIELD_OPERATION_REVISION_CONFLICT")

        self.repository.put(operation)
        audit = FieldOperationAudit(
            operation.tenant_id,
            operation.project_id,
            operation.operation_id,
            operation.revision,
            operation.actor_id,
            idempotency_key,
            operation.fingerprint(),
        )
        self.repository.append_audit(audit)
        self.repository.put_idempotency(audit)
        return operation


class FieldOperationIdempotencyReuse(FieldOperationConflict):
    pass


class FieldOperationRevisionConflict(FieldOperationConflict):
    pass


@dataclass(frozen=True)
class StoredFieldOperation:
    operation: FieldOperation
    project_revision: int


class FieldOperationConnection(Protocol):
    def execute(self, sql: str, params: tuple[Any, ...] = ()): ...


@dataclass
class PostgresFieldOperationStore:
    connection: FieldOperationConnection

    def initialize(self) -> None:
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS project_field_operation_revisions "
            "(tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, revision BIGINT NOT NULL, "
            "PRIMARY KEY (tenant_id, project_id))"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS project_field_operations "
            "(tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, operation_id TEXT NOT NULL, "
            "idempotency_key TEXT NOT NULL, fingerprint TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "operation_json TEXT NOT NULL, PRIMARY KEY (tenant_id, project_id, operation_id), "
            "UNIQUE (tenant_id, project_id, idempotency_key))"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS project_field_operation_audit "
            "(tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, operation_id TEXT NOT NULL, "
            "project_revision BIGINT NOT NULL, actor_id TEXT NOT NULL, idempotency_key TEXT NOT NULL, "
            "occurred_at TEXT NOT NULL, PRIMARY KEY (tenant_id, project_id, operation_id, project_revision))"
        )

    def ensure_project(self, tenant_id: str, project_id: str) -> None:
        self.connection.execute(
            "INSERT INTO project_field_operation_revisions (tenant_id, project_id, revision) "
            "VALUES (%s,%s,0) ON CONFLICT (tenant_id, project_id) DO NOTHING",
            (tenant_id, project_id),
        )

    def persist(
        self,
        operation: FieldOperation,
        *,
        expected_project_revision: int,
        idempotency_key: str,
    ) -> StoredFieldOperation:
        operation.validate()
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise FieldOperationError("INVALID_FIELD_OPERATION_IDEMPOTENCY_KEY")

        row = self.connection.execute(
            "SELECT revision FROM project_field_operation_revisions "
            "WHERE tenant_id=%s AND project_id=%s FOR UPDATE",
            (operation.tenant_id, operation.project_id),
        ).fetchone()
        if row is None:
            raise FieldOperationError("FIELD_OPERATION_PROJECT_NOT_INITIALIZED")

        existing = self._find_idempotency(
            operation.tenant_id, operation.project_id, idempotency_key
        )
        fingerprint = operation.fingerprint()
        if existing is not None:
            old_fingerprint, old_json, old_revision = existing
            if old_fingerprint != fingerprint:
                raise FieldOperationIdempotencyReuse(
                    "FIELD_OPERATION_IDEMPOTENCY_KEY_REUSE"
                )
            return StoredFieldOperation(_from_json(old_json), old_revision)

        current = row[0]
        if current != expected_project_revision:
            raise FieldOperationRevisionConflict(
                f"FIELD_OPERATION_REVISION_CONFLICT expected={expected_project_revision} actual={current}"
            )

        next_revision = current + 1
        payload = json.dumps(
            {
                "tenant_id": operation.tenant_id,
                "project_id": operation.project_id,
                "operation_id": operation.operation_id,
                "revision": operation.revision,
                "operation_type": operation.operation_type.value,
                "occurred_at": operation.occurred_at,
                "actor_id": operation.actor_id,
                "location_ref": operation.location_ref,
                "payload": dict(operation.payload),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        self.connection.execute(
            "UPDATE project_field_operation_revisions SET revision=%s "
            "WHERE tenant_id=%s AND project_id=%s AND revision=%s",
            (next_revision, operation.tenant_id, operation.project_id, current),
        )
        self.connection.execute(
            "INSERT INTO project_field_operations "
            "(tenant_id, project_id, operation_id, idempotency_key, fingerprint, project_revision, operation_json) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                operation.tenant_id,
                operation.project_id,
                operation.operation_id,
                idempotency_key,
                fingerprint,
                next_revision,
                payload,
            ),
        )
        self.connection.execute(
            "INSERT INTO project_field_operation_audit "
            "(tenant_id, project_id, operation_id, project_revision, actor_id, idempotency_key, occurred_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                operation.tenant_id,
                operation.project_id,
                operation.operation_id,
                next_revision,
                operation.actor_id,
                idempotency_key,
                operation.occurred_at,
            ),
        )
        return StoredFieldOperation(operation, next_revision)

    def get(self, tenant_id: str, project_id: str, operation_id: str) -> StoredFieldOperation | None:
        row = self.connection.execute(
            "SELECT operation_json, project_revision FROM project_field_operations "
            "WHERE tenant_id=%s AND project_id=%s AND operation_id=%s",
            (tenant_id, project_id, operation_id),
        ).fetchone()
        if row is None:
            return None
        return StoredFieldOperation(_from_json(row[0]), row[1])

    def _find_idempotency(self, tenant_id: str, project_id: str, key: str):
        row = self.connection.execute(
            "SELECT fingerprint, operation_json, project_revision "
            "FROM project_field_operations "
            "WHERE tenant_id=%s AND project_id=%s AND idempotency_key=%s",
            (tenant_id, project_id, key),
        ).fetchone()
        return None if row is None else (row[0], row[1], row[2])


class PostgresFieldOperationRepository:
    """The canonical field-operation register on a Postgres deployment.

    ``FieldOperationService`` talks to a five-method repository protocol and only
    ``InMemoryFieldOperationRepository`` and ``SQLiteFieldOperationRepository``
    implement it, so a deployed runtime could not compose the service at all and
    ``field.log_event`` stayed out of its registry while preview and the stdio
    connector answered it. This class serves the same service over the same two
    relations the SQLite register uses, with the same keys, so a logged event
    survives the process in the deployment as well.

    ``__init__`` deliberately holds only the connection. On the production
    runtime that object is the request-scoped proxy, so a statement issued while
    ``get_runtime()`` is still building the WSGI app raises
    ``REQUEST_CONNECTION_MISSING`` and takes every route down; the schema is
    created by ``initialize()``, which migration step 60 calls, exactly as the
    coaching and enterprise-task registers do.

    ``PostgresFieldOperationStore`` above is the older P0 persistence path: it
    mints its own project-revision counter and requires the idempotency key at
    insert time, which the service's ``put``/``append_audit`` split cannot supply.
    It is not this register and stays untouched by it.
    """

    _SCHEMA_LOCK = "cubi-field-operation-schema-v1"

    def __init__(self, connection: FieldOperationConnection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        # Two instances booting against an empty schema can both reach
        # ``CREATE TABLE IF NOT EXISTS`` and one receives a duplicate-object
        # error, so the cold-start setup is serialized the way the enterprise-task
        # register serializes its own.
        self.connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (self._SCHEMA_LOCK,),
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS field_operation (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                operation_id TEXT NOT NULL,
                revision BIGINT NOT NULL,
                operation_type TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                location_ref TEXT,
                PRIMARY KEY (tenant_id, project_id, operation_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS field_operation_audit (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                operation_id TEXT NOT NULL,
                revision BIGINT NOT NULL,
                actor_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                recorded_at TIMESTAMPTZ NOT NULL,
                UNIQUE (tenant_id, project_id, idempotency_key)
            )"""
        )

    def get(
        self, tenant_id: str, project_id: str, operation_id: str
    ) -> FieldOperation | None:
        row = self.connection.execute(
            "SELECT revision, operation_type, occurred_at, actor_id, payload_json, location_ref "
            "FROM field_operation WHERE tenant_id=%s AND project_id=%s AND operation_id=%s",
            (tenant_id, project_id, operation_id),
        ).fetchone()
        if row is None:
            return None
        return FieldOperation(
            tenant_id=tenant_id,
            project_id=project_id,
            operation_id=operation_id,
            revision=int(row[0]),
            operation_type=FieldOperationType(str(row[1])),
            occurred_at=str(row[2]),
            actor_id=str(row[3]),
            payload=json.loads(str(row[4])),
            location_ref=row[5],
        )

    def put(self, operation: FieldOperation) -> None:
        operation.validate()
        self.connection.execute(
            "INSERT INTO field_operation "
            "(tenant_id, project_id, operation_id, revision, operation_type, occurred_at, "
            " actor_id, payload_json, location_ref) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT(tenant_id, project_id, operation_id) DO UPDATE SET "
            "revision=excluded.revision, operation_type=excluded.operation_type, "
            "occurred_at=excluded.occurred_at, actor_id=excluded.actor_id, "
            "payload_json=excluded.payload_json, location_ref=excluded.location_ref",
            (
                operation.tenant_id,
                operation.project_id,
                operation.operation_id,
                operation.revision,
                operation.operation_type.value,
                operation.occurred_at,
                operation.actor_id,
                json.dumps(dict(operation.payload), sort_keys=True, separators=(",", ":")),
                operation.location_ref,
            ),
        )

    def append_audit(self, audit: FieldOperationAudit) -> None:
        self.connection.execute(
            "INSERT INTO field_operation_audit "
            "(tenant_id, project_id, operation_id, revision, actor_id, idempotency_key, "
            " fingerprint, recorded_at) VALUES (%s,%s,%s,%s,%s,%s,%s,now())",
            (
                audit.tenant_id,
                audit.project_id,
                audit.operation_id,
                audit.revision,
                audit.actor_id,
                audit.idempotency_key,
                audit.fingerprint,
            ),
        )

    def get_idempotency(
        self, tenant_id: str, project_id: str, key: str
    ) -> FieldOperationAudit | None:
        row = self.connection.execute(
            "SELECT operation_id, revision, actor_id, idempotency_key, fingerprint "
            "FROM field_operation_audit WHERE tenant_id=%s AND project_id=%s AND idempotency_key=%s",
            (tenant_id, project_id, key),
        ).fetchone()
        if row is None:
            return None
        return FieldOperationAudit(
            tenant_id, project_id, str(row[0]), int(row[1]), str(row[2]), str(row[3]), str(row[4])
        )

    def put_idempotency(self, audit: FieldOperationAudit) -> None:
        # append_audit already stores the row the unique key guards; a second
        # insert would violate it, so this stays the SQLite repository's no-op.
        return None


def _from_json(payload: str) -> FieldOperation:
    data = json.loads(payload)
    return FieldOperation(
        tenant_id=data["tenant_id"],
        project_id=data["project_id"],
        operation_id=data["operation_id"],
        revision=int(data["revision"]),
        operation_type=FieldOperationType(data["operation_type"]),
        occurred_at=data["occurred_at"],
        actor_id=data["actor_id"],
        location_ref=data.get("location_ref"),
        payload=dict(data["payload"]),
    )
