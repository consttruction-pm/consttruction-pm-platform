from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION
from .p6_field_registry import P6FieldDefinition, P6FieldType


class P6FieldRegistryPersistenceError(ValueError):
    """Raised when persisted P6 field-registry state is invalid or conflicting."""


@dataclass(frozen=True)
class PersistedP6Field:
    scope: BackendScope
    registry_version: str
    field: P6FieldDefinition

    def validate(self) -> None:
        self.scope.validate()
        if self.registry_version != "p6-field-registry.v1":
            raise P6FieldRegistryPersistenceError("UNSUPPORTED_REGISTRY_VERSION")
        self.field.__post_init__()


class P6FieldRegistryRepository(Protocol):
    def upsert_field(self, record: PersistedP6Field) -> PersistedP6Field: ...
    def get_field(
        self,
        scope: BackendScope,
        registry_version: str,
        field_id: str,
    ) -> PersistedP6Field | None: ...
    def list_fields(
        self,
        scope: BackendScope,
        registry_version: str,
        subject_area: str | None = None,
    ) -> tuple[PersistedP6Field, ...]: ...
    def has_any_field(
        self,
        scope: BackendScope,
        registry_version: str,
    ) -> bool: ...
    def ensure_catalog(
        self,
        scope: BackendScope,
        registry_version: str,
        definitions: object,
    ) -> None: ...


class SQLiteP6FieldRegistryRepository:
    """Tenant/project/revision-scoped persistence for shared P6 field metadata."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS p6_field_registry (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                registry_version TEXT NOT NULL,
                field_id TEXT NOT NULL,
                subject_area TEXT NOT NULL,
                p6_field TEXT NOT NULL,
                display_name TEXT NOT NULL,
                data_type TEXT NOT NULL,
                writable INTEGER NOT NULL,
                computed INTEGER NOT NULL,
                unit TEXT,
                reference_url TEXT NOT NULL,
                read_only INTEGER,
                filterable INTEGER,
                orderable INTEGER,
                nullable INTEGER,
                disposition TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (
                    tenant_id, project_id, registry_version, field_id
                )
            );
            CREATE INDEX IF NOT EXISTS idx_p6_field_registry_scope_subject
                ON p6_field_registry (
                    tenant_id, project_id, registry_version, subject_area, field_id
                );
            """
        )
        columns = {
            row[1]
            for row in self.connection.execute("PRAGMA table_info(p6_field_registry)").fetchall()
        }
        migrations = {
            "reference_url": "ALTER TABLE p6_field_registry ADD COLUMN reference_url TEXT",
            "read_only": "ALTER TABLE p6_field_registry ADD COLUMN read_only INTEGER",
            "filterable": "ALTER TABLE p6_field_registry ADD COLUMN filterable INTEGER",
            "orderable": "ALTER TABLE p6_field_registry ADD COLUMN orderable INTEGER",
            "nullable": "ALTER TABLE p6_field_registry ADD COLUMN nullable INTEGER",
            "disposition": "ALTER TABLE p6_field_registry ADD COLUMN disposition TEXT",
        }
        for column, statement in migrations.items():
            if column not in columns:
                self.connection.execute(statement)
        self.connection.execute("UPDATE p6_field_registry SET reference_url='https://docs.oracle.com/cd/F51303_01/English/Integration/p6_pro_api_reference/FieldSummary.html' WHERE reference_url IS NULL")
        self.connection.execute("UPDATE p6_field_registry SET disposition='seeded_not_certified' WHERE disposition IS NULL")
        self.connection.commit()

    def upsert_field(self, record: PersistedP6Field) -> PersistedP6Field:
        record.validate()
        payload = json.dumps(_record_payload(record), sort_keys=True, separators=(",", ":"))
        row = self.connection.execute(
            """
            SELECT project_revision, payload_json
            FROM p6_field_registry
            WHERE tenant_id=? AND project_id=? AND registry_version=? AND field_id=?
            """,
            (
                record.scope.tenant_id,
                record.scope.project_id,
                record.registry_version,
                record.field.field_id,
            ),
        ).fetchone()
        if row is not None:
            if int(row[0]) != record.scope.project_revision:
                raise P6FieldRegistryPersistenceError("REVISION_CONFLICT")
            if row[1] != payload:
                raise P6FieldRegistryPersistenceError("IMMUTABLE_FIELD_DEFINITION")
            return record

        self.connection.execute(
            """
            INSERT INTO p6_field_registry (
                tenant_id, project_id, project_revision, registry_version,
                field_id, subject_area, p6_field, display_name, data_type,
                writable, computed, unit, reference_url, read_only,
                filterable, orderable, nullable, disposition, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.scope.tenant_id,
                record.scope.project_id,
                record.scope.project_revision,
                record.registry_version,
                record.field.field_id,
                record.field.subject_area,
                record.field.p6_field,
                record.field.display_name,
                record.field.data_type.value,
                int(record.field.writable),
                int(record.field.computed),
                record.field.unit,
                record.field.reference_url,
                _optional_bool_int(record.field.read_only),
                _optional_bool_int(record.field.filterable),
                _optional_bool_int(record.field.orderable),
                _optional_bool_int(record.field.nullable),
                record.field.disposition,
                payload,
            ),
        )
        return record

    def get_field(
        self,
        scope: BackendScope,
        registry_version: str,
        field_id: str,
    ) -> PersistedP6Field | None:
        scope.validate()
        _validate_version_and_field_id(registry_version, field_id)
        row = self.connection.execute(
            """
            SELECT project_revision, field_id, subject_area, p6_field,
                   display_name, data_type, writable, computed, unit,
                   reference_url, read_only, filterable, orderable, nullable, disposition
            FROM p6_field_registry
            WHERE tenant_id=? AND project_id=? AND registry_version=? AND field_id=?
            """,
            (
                scope.tenant_id,
                scope.project_id,
                registry_version,
                field_id,
            ),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6FieldRegistryPersistenceError("REVISION_CONFLICT")
        return _record_from_row(scope, registry_version, row)

    def list_fields(
        self,
        scope: BackendScope,
        registry_version: str,
        subject_area: str | None = None,
    ) -> tuple[PersistedP6Field, ...]:
        scope.validate()
        _validate_registry_version(registry_version)
        if subject_area is not None and (
            not isinstance(subject_area, str) or not subject_area.strip()
        ):
            raise P6FieldRegistryPersistenceError("INVALID_SUBJECT_AREA")

        query = """
            SELECT project_revision, field_id, subject_area, p6_field,
                   display_name, data_type, writable, computed, unit,
                   reference_url, read_only, filterable, orderable, nullable, disposition
            FROM p6_field_registry
            WHERE tenant_id=? AND project_id=? AND registry_version=? AND project_revision=?
        """
        params: tuple[object, ...] = (
            scope.tenant_id,
            scope.project_id,
            registry_version,
            scope.project_revision,
        )
        if subject_area is not None:
            query += " AND subject_area=?"
            params += (subject_area,)
        query += " ORDER BY field_id"
        rows = self.connection.execute(query, params).fetchall()
        return tuple(_record_from_row(scope, registry_version, row) for row in rows)

    def has_any_field(
        self,
        scope: BackendScope,
        registry_version: str,
    ) -> bool:
        """Whether the scope has any persisted field at *any* revision.

        The registry is populated from the canonical catalogue exactly once per
        project. Checking across revisions distinguishes a project that was
        never seeded from one whose rows belong to a different project revision,
        so the initializer never fabricates or overwrites a definition.
        """

        scope.validate()
        _validate_registry_version(registry_version)
        row = self.connection.execute(
            "SELECT 1 FROM p6_field_registry "
            "WHERE tenant_id=? AND project_id=? AND registry_version=? LIMIT 1",
            (scope.tenant_id, scope.project_id, registry_version),
        ).fetchone()
        return row is not None

    def ensure_catalog(
        self,
        scope: BackendScope,
        registry_version: str,
        definitions: object,
    ) -> None:
        """Insert or re-scope each catalogue definition to the current revision.

        A definition that already exists at an older project revision (after a
        status change bumped ``revision``) is re-pointed at the current revision
        instead of raising ``REVISION_CONFLICT``; its immutable definition is
        never rewritten. A project revision never changes the field meaning, so
        this keeps the registry readable across status transitions.
        """

        scope.validate()
        _validate_registry_version(registry_version)
        for definition in definitions:  # type: ignore[union-attr]
            record = PersistedP6Field(scope, registry_version, definition)
            try:
                self.upsert_field(record)
            except P6FieldRegistryPersistenceError as error:
                if str(error) != "REVISION_CONFLICT":
                    raise
                self.connection.execute(
                    "UPDATE p6_field_registry SET project_revision=? "
                    "WHERE tenant_id=? AND project_id=? AND registry_version=? "
                    "AND field_id=?",
                    (
                        scope.project_revision,
                        scope.tenant_id,
                        scope.project_id,
                        registry_version,
                        definition.field_id,
                    ),
                )


class PostgresP6FieldRegistryRepository(P6FieldRegistryRepository):
    """PostgreSQL persistence for the authoritative P6 field registry."""

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS p6_field_registry (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                registry_version TEXT NOT NULL,
                field_id TEXT NOT NULL,
                subject_area TEXT NOT NULL,
                p6_field TEXT NOT NULL,
                display_name TEXT NOT NULL,
                data_type TEXT NOT NULL,
                writable BOOLEAN NOT NULL,
                computed BOOLEAN NOT NULL,
                unit TEXT,
                reference_url TEXT NOT NULL,
                read_only BOOLEAN,
                filterable BOOLEAN,
                orderable BOOLEAN,
                nullable BOOLEAN,
                disposition TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, registry_version, field_id)
            )
            """
        )
        for statement in (
            "ALTER TABLE p6_field_registry ADD COLUMN IF NOT EXISTS reference_url TEXT",
            "ALTER TABLE p6_field_registry ADD COLUMN IF NOT EXISTS read_only BOOLEAN",
            "ALTER TABLE p6_field_registry ADD COLUMN IF NOT EXISTS filterable BOOLEAN",
            "ALTER TABLE p6_field_registry ADD COLUMN IF NOT EXISTS orderable BOOLEAN",
            "ALTER TABLE p6_field_registry ADD COLUMN IF NOT EXISTS nullable BOOLEAN",
            "ALTER TABLE p6_field_registry ADD COLUMN IF NOT EXISTS disposition TEXT",
            "UPDATE p6_field_registry SET reference_url='https://docs.oracle.com/cd/F51303_01/English/Integration/p6_pro_api_reference/FieldSummary.html' WHERE reference_url IS NULL",
            "UPDATE p6_field_registry SET disposition='seeded_not_certified' WHERE disposition IS NULL",
        ):
            self.connection.execute(statement)
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_p6_field_registry_scope_subject
            ON p6_field_registry (
                tenant_id, project_id, registry_version, subject_area, field_id
            )
            """
        )

    def upsert_field(self, record: PersistedP6Field) -> PersistedP6Field:
        record.validate()
        payload = json.dumps(_record_payload(record), sort_keys=True, separators=(",", ":"))
        row = self.connection.execute(
            """
            SELECT project_revision, payload_json
            FROM p6_field_registry
            WHERE tenant_id=%s AND project_id=%s
              AND registry_version=%s AND field_id=%s
            """,
            (record.scope.tenant_id, record.scope.project_id,
             record.registry_version, record.field.field_id),
        ).fetchone()
        if row is not None:
            if int(row[0]) != record.scope.project_revision:
                raise P6FieldRegistryPersistenceError("REVISION_CONFLICT")
            if row[1] != payload:
                raise P6FieldRegistryPersistenceError("IMMUTABLE_FIELD_DEFINITION")
            return record
        self.connection.execute(
            """
            INSERT INTO p6_field_registry (
                tenant_id, project_id, project_revision, registry_version,
                field_id, subject_area, p6_field, display_name, data_type,
                writable, computed, unit, reference_url, read_only,
                filterable, orderable, nullable, disposition, payload_json
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (tenant_id,project_id,registry_version,field_id) DO NOTHING
            """,
            (record.scope.tenant_id, record.scope.project_id,
             record.scope.project_revision, record.registry_version,
             record.field.field_id, record.field.subject_area,
             record.field.p6_field, record.field.display_name,
             record.field.data_type.value, record.field.writable,
             record.field.computed, record.field.unit, record.field.reference_url,
             record.field.read_only, record.field.filterable, record.field.orderable,
             record.field.nullable, record.field.disposition, payload),
        )
        row = self.connection.execute(
            """
            SELECT project_revision, payload_json
            FROM p6_field_registry
            WHERE tenant_id=%s AND project_id=%s
              AND registry_version=%s AND field_id=%s
            """,
            (record.scope.tenant_id, record.scope.project_id,
             record.registry_version, record.field.field_id),
        ).fetchone()
        if row is None:
            raise P6FieldRegistryPersistenceError("FIELD_INSERT_FAILED")
        if int(row[0]) != record.scope.project_revision:
            raise P6FieldRegistryPersistenceError("REVISION_CONFLICT")
        if row[1] != payload:
            raise P6FieldRegistryPersistenceError("IMMUTABLE_FIELD_DEFINITION")
        return record

    def get_field(self, scope: BackendScope, registry_version: str, field_id: str) -> PersistedP6Field | None:
        scope.validate()
        _validate_version_and_field_id(registry_version, field_id)
        row = self.connection.execute(
            """
            SELECT project_revision, field_id, subject_area, p6_field,
                   display_name, data_type, writable, computed, unit,
                   reference_url, read_only, filterable, orderable, nullable, disposition
            FROM p6_field_registry
            WHERE tenant_id=%s AND project_id=%s
              AND registry_version=%s AND field_id=%s
            """,
            (scope.tenant_id, scope.project_id, registry_version, field_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6FieldRegistryPersistenceError("REVISION_CONFLICT")
        return _record_from_row(scope, registry_version, row)

    def list_fields(
        self, scope: BackendScope, registry_version: str, subject_area: str | None = None
    ) -> tuple[PersistedP6Field, ...]:
        scope.validate()
        _validate_registry_version(registry_version)
        if subject_area is not None and (
            not isinstance(subject_area, str) or not subject_area.strip()
        ):
            raise P6FieldRegistryPersistenceError("INVALID_SUBJECT_AREA")
        query = """
            SELECT project_revision, field_id, subject_area, p6_field,
                   display_name, data_type, writable, computed, unit,
                   reference_url, read_only, filterable, orderable, nullable, disposition
            FROM p6_field_registry
            WHERE tenant_id=%s AND project_id=%s
              AND registry_version=%s AND project_revision=%s
        """
        params: tuple[object, ...] = (
            scope.tenant_id, scope.project_id, registry_version, scope.project_revision
        )
        if subject_area is not None:
            query += " AND subject_area=%s"
            params += (subject_area,)
        rows = self.connection.execute(query + " ORDER BY field_id", params).fetchall()
        return tuple(_record_from_row(scope, registry_version, row) for row in rows)

    def has_any_field(
        self,
        scope: BackendScope,
        registry_version: str,
    ) -> bool:
        scope.validate()
        _validate_registry_version(registry_version)
        row = self.connection.execute(
            "SELECT 1 FROM p6_field_registry "
            "WHERE tenant_id=%s AND project_id=%s AND registry_version=%s LIMIT 1",
            (scope.tenant_id, scope.project_id, registry_version),
        ).fetchone()
        return row is not None

    def ensure_catalog(
        self,
        scope: BackendScope,
        registry_version: str,
        definitions: object,
    ) -> None:
        scope.validate()
        _validate_registry_version(registry_version)
        for definition in definitions:  # type: ignore[union-attr]
            record = PersistedP6Field(scope, registry_version, definition)
            try:
                self.upsert_field(record)
            except P6FieldRegistryPersistenceError as error:
                if str(error) != "REVISION_CONFLICT":
                    raise
                # Same immutable definition now scoped to a newer project
                # revision: re-point it instead of dropping it from the read.
                self.connection.execute(
                    "UPDATE p6_field_registry SET project_revision=%s "
                    "WHERE tenant_id=%s AND project_id=%s AND registry_version=%s "
                    "AND field_id=%s",
                    (
                        scope.project_revision,
                        scope.tenant_id,
                        scope.project_id,
                        registry_version,
                        definition.field_id,
                    ),
                )


@dataclass(frozen=True)
class P6FieldRegistryApplicationService:
    repository: P6FieldRegistryRepository
    transaction_manager: object
    # Optional one-time materializer for the canonical catalogue and default
    # layout. It runs inside the read transaction so a scope that was never
    # seeded (for example a project created through the production lifecycle)
    # reads real fields instead of an empty registry. Both the preview and the
    # deployed runtime set it: preview seeds eagerly at project creation, and the
    # initializer then only backfills catalogue entries added after that seed.
    presentation_initializer: object | None = None

    def save_field(self, record: PersistedP6Field) -> PersistedP6Field:
        record.validate()
        with self.transaction_manager.transaction():
            return self.repository.upsert_field(record)

    def read_field(
        self,
        scope: BackendScope,
        registry_version: str,
        field_id: str,
    ) -> PersistedP6Field | None:
        with self.transaction_manager.transaction():
            return self.repository.get_field(scope, registry_version, field_id)

    def list_fields(
        self,
        scope: BackendScope,
        registry_version: str,
        subject_area: str | None = None,
    ) -> tuple[PersistedP6Field, ...]:
        with self.transaction_manager.transaction():
            if self.presentation_initializer is not None:
                self.presentation_initializer(scope)
            return self.repository.list_fields(scope, registry_version, subject_area)


def _validate_registry_version(value: str) -> None:
    if value != "p6-field-registry.v1":
        raise P6FieldRegistryPersistenceError("UNSUPPORTED_REGISTRY_VERSION")


def _validate_version_and_field_id(registry_version: str, field_id: str) -> None:
    _validate_registry_version(registry_version)
    if not isinstance(field_id, str) or not field_id.strip():
        raise P6FieldRegistryPersistenceError("INVALID_FIELD_ID")


def _record_payload(record: PersistedP6Field) -> dict[str, object]:
    return {
        "scope": {
            "tenant_id": record.scope.tenant_id,
            "project_id": record.scope.project_id,
            "project_revision": record.scope.project_revision,
        },
        "registry_version": record.registry_version,
        "field": {
            "field_id": record.field.field_id,
            "subject_area": record.field.subject_area,
            "p6_field": record.field.p6_field,
            "display_name": record.field.display_name,
            "data_type": record.field.data_type.value,
            "writable": record.field.writable,
            "computed": record.field.computed,
            "unit": record.field.unit,
            "reference_url": record.field.reference_url,
            "read_only": record.field.read_only,
            "filterable": record.field.filterable,
            "orderable": record.field.orderable,
            "nullable": record.field.nullable,
            "disposition": record.field.disposition,
        },
    }


def _optional_bool_int(value: bool | None) -> int | None:
    return None if value is None else int(value)


def _optional_bool(value: object) -> bool | None:
    return None if value is None else bool(value)


def _record_from_row(
    scope: BackendScope,
    registry_version: str,
    row: tuple[object, ...],
) -> PersistedP6Field:
    (project_revision, field_id, subject_area, p6_field, display_name, data_type,
     writable, computed, unit, reference_url, read_only, filterable, orderable,
     nullable, disposition) = row
    revision = int(project_revision)
    if revision < 0 or revision > MAX_SAFE_REVISION:
        raise P6FieldRegistryPersistenceError("INVALID_PROJECT_REVISION")
    try:
        field = P6FieldDefinition(
            field_id=str(field_id),
            subject_area=str(subject_area),
            p6_field=str(p6_field),
            display_name=str(display_name),
            data_type=P6FieldType(str(data_type)),
            writable=bool(writable),
            computed=bool(computed),
            unit=None if unit is None else str(unit),
            reference_url=str(reference_url),
            read_only=_optional_bool(read_only),
            filterable=_optional_bool(filterable),
            orderable=_optional_bool(orderable),
            nullable=_optional_bool(nullable),
            disposition=str(disposition),
        )
    except (TypeError, ValueError) as exc:
        raise P6FieldRegistryPersistenceError("INVALID_STORED_FIELD") from exc
    record = PersistedP6Field(scope=scope, registry_version=registry_version, field=field)
    record.validate()
    return record

