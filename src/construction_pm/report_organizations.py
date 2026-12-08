"""Report groups and report batches over the project report register.

The Engineering Help defines two organisation surfaces on top of a report
register: *Report Groups* (a named outline used to organise global and project
reports) and *Batch Reports* (a named, ordered list of reports that is run as
one unit). CUBI's register is project-scoped, so groups and batches are
project-scoped rows over the same store; the global scope the Help describes is
not seeded and stays announced rather than invented.

The storage contract is CAS-on-revision like the report schedules: every write
carries ``expected_revision`` and the store appends an audit row into the same
``project_report_audit`` table the definitions and schedules use. Running a
batch is not part of this module: :class:`report_api.ReportAPI.run_batch` walks
the members through the same application path a single report uses, so a batch
run produces the same immutable ``ReportRun`` rows.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Protocol

from .api_errors import APIError, authorization_error, conflict_error, validation_error
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .report_persistence import ReportAuditEvent, ReportStore


class ReportOrganizationError(ValueError):
    pass


class ReportOrganizationRevisionConflict(ReportOrganizationError):
    pass


class ReportOrganizationAuthorizationError(ReportOrganizationError):
    pass


def _required_text(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReportOrganizationError(code)
    return value


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class ReportGroup:
    """One named row of the report group outline."""

    tenant_id: str
    project_id: str
    group_id: str
    name: str
    parent_id: str | None = None
    position: int = 0
    revision: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def validate(self) -> None:
        _required_text(self.tenant_id, "REPORT_GROUP_TENANT_REQUIRED")
        _required_text(self.project_id, "REPORT_GROUP_PROJECT_REQUIRED")
        _required_text(self.group_id, "REPORT_GROUP_ID_REQUIRED")
        _required_text(self.name, "REPORT_GROUP_NAME_REQUIRED")
        if self.parent_id is not None:
            _required_text(self.parent_id, "REPORT_GROUP_PARENT_INVALID")
            if self.parent_id == self.group_id:
                raise ReportOrganizationError("REPORT_GROUP_PARENT_CYCLE")
        if isinstance(self.position, bool) or not isinstance(self.position, int):
            raise ReportOrganizationError("REPORT_GROUP_POSITION_INVALID")
        if self.position < 0:
            raise ReportOrganizationError("REPORT_GROUP_POSITION_INVALID")

    def as_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "group_id": self.group_id,
            "name": self.name,
            "parent_id": self.parent_id,
            "position": self.position,
            "revision": self.revision,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


@dataclass(frozen=True)
class ReportBatch:
    """One named, ordered list of register reports run as a unit."""

    tenant_id: str
    project_id: str
    batch_id: str
    name: str
    report_ids: tuple[str, ...] = ()
    revision: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def validate(self) -> None:
        _required_text(self.tenant_id, "REPORT_BATCH_TENANT_REQUIRED")
        _required_text(self.project_id, "REPORT_BATCH_PROJECT_REQUIRED")
        _required_text(self.batch_id, "REPORT_BATCH_ID_REQUIRED")
        _required_text(self.name, "REPORT_BATCH_NAME_REQUIRED")
        seen: set[str] = set()
        for item in self.report_ids:
            _required_text(item, "REPORT_BATCH_MEMBER_INVALID")
            if item in seen:
                raise ReportOrganizationError("REPORT_BATCH_MEMBER_DUPLICATE")
            seen.add(item)
        if not self.report_ids:
            raise ReportOrganizationError("REPORT_BATCH_MEMBERS_REQUIRED")

    def as_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "batch_id": self.batch_id,
            "name": self.name,
            "report_ids": list(self.report_ids),
            "revision": self.revision,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


@dataclass(frozen=True)
class ReportBatchRunResult:
    """One member's outcome of a batch run."""

    report_id: str
    status: str
    run_id: str | None = None
    row_count: int | None = None
    error_code: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "status": self.status,
            "run_id": self.run_id,
            "row_count": self.row_count,
            "error_code": self.error_code,
        }


class ReportOrganizationStore(Protocol):
    def list_groups(self, tenant_id: str, project_id: str) -> tuple[ReportGroup, ...]: ...
    def get_group(self, tenant_id: str, project_id: str, group_id: str) -> ReportGroup: ...
    def create_group(self, group: ReportGroup, *, actor_id: str, occurred_at: datetime) -> ReportGroup: ...
    def update_group(
        self, group: ReportGroup, *, expected_revision: int, actor_id: str, occurred_at: datetime
    ) -> ReportGroup: ...
    def delete_group(
        self,
        *,
        tenant_id: str,
        project_id: str,
        group_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None: ...
    def list_batches(self, tenant_id: str, project_id: str) -> tuple[ReportBatch, ...]: ...
    def get_batch(self, tenant_id: str, project_id: str, batch_id: str) -> ReportBatch: ...
    def create_batch(self, batch: ReportBatch, *, actor_id: str, occurred_at: datetime) -> ReportBatch: ...
    def update_batch(
        self, batch: ReportBatch, *, expected_revision: int, actor_id: str, occurred_at: datetime
    ) -> ReportBatch: ...
    def delete_batch(
        self,
        *,
        tenant_id: str,
        project_id: str,
        batch_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None: ...


_GROUP_COLUMNS = (
    "tenant_id, project_id, group_id, name, parent_id, position, revision, created_at, updated_at"
)


def _group_from_row(row: tuple[Any, ...]) -> ReportGroup:
    return ReportGroup(
        tenant_id=str(row[0]),
        project_id=str(row[1]),
        group_id=str(row[2]),
        name=str(row[3]),
        parent_id=None if row[4] is None else str(row[4]),
        position=int(row[5]),
        revision=int(row[6]),
        created_at=datetime.fromisoformat(str(row[7])),
        updated_at=datetime.fromisoformat(str(row[8])),
    )


def _batch_from_row(row: tuple[Any, ...]) -> ReportBatch:
    raw = json.loads(str(row[4]))
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise ReportOrganizationError("REPORT_BATCH_MEMBERS_INVALID")
    return ReportBatch(
        tenant_id=str(row[0]),
        project_id=str(row[1]),
        batch_id=str(row[2]),
        name=str(row[3]),
        report_ids=tuple(raw),
        revision=int(row[5]),
        created_at=datetime.fromisoformat(str(row[6])),
        updated_at=datetime.fromisoformat(str(row[7])),
    )


class ReportOrganizationService:
    """Authorization and CAS boundary for groups and batches."""

    def __init__(
        self,
        store: ReportOrganizationStore,
        reports: ReportStore,
        policy: AuthorizationPolicy,
        transaction_manager,
    ) -> None:
        self.store = store
        self.reports = reports
        self.policy = policy
        self.transaction_manager = transaction_manager

    # -- groups ------------------------------------------------------------
    def list_groups(self, *, tenant_id: str, project_id: str, context: AuthorizationContext) -> tuple[ReportGroup, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.list_groups(tenant_id, project_id)

    def get_group(self, *, tenant_id: str, project_id: str, group_id: str, context: AuthorizationContext) -> ReportGroup:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.get_group(tenant_id, project_id, group_id)

    def create_group(
        self,
        group: ReportGroup,
        *,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> ReportGroup:
        self._authorize_write(group.tenant_id, group.project_id, context, actor_id)
        group.validate()
        if group.parent_id is not None:
            self.store.get_group(group.tenant_id, group.project_id, group.parent_id)
        prepared = replace(group, revision=1, created_at=occurred_at, updated_at=occurred_at)
        with self.transaction_manager.transaction():
            return self.store.create_group(prepared, actor_id=actor_id, occurred_at=occurred_at)

    def update_group(
        self,
        group: ReportGroup,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> ReportGroup:
        self._authorize_write(group.tenant_id, group.project_id, context, actor_id)
        group.validate()
        current = self.store.get_group(group.tenant_id, group.project_id, group.group_id)
        if group.parent_id is not None:
            parent = self.store.get_group(group.tenant_id, group.project_id, group.parent_id)
            if parent.group_id == current.group_id:
                raise ReportOrganizationError("REPORT_GROUP_PARENT_CYCLE")
            # A group may never become a descendant of itself: walk up from the
            # new parent and refuse when the moved group is on that path.
            walker: ReportGroup | None = parent
            while walker is not None:
                if walker.group_id == current.group_id:
                    raise ReportOrganizationError("REPORT_GROUP_PARENT_CYCLE")
                walker = (
                    None
                    if walker.parent_id is None
                    else self.store.get_group(group.tenant_id, group.project_id, walker.parent_id)
                )
        prepared = replace(group, revision=current.revision, updated_at=occurred_at)
        with self.transaction_manager.transaction():
            return self.store.update_group(
                prepared, expected_revision=expected_revision, actor_id=actor_id, occurred_at=occurred_at
            )

    def delete_group(
        self,
        *,
        tenant_id: str,
        project_id: str,
        group_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        self._authorize_write(tenant_id, project_id, context, actor_id)
        current = self.store.get_group(tenant_id, project_id, group_id)
        for sibling in self.store.list_groups(tenant_id, project_id):
            if sibling.parent_id == current.group_id:
                raise ReportOrganizationError("REPORT_GROUP_NOT_EMPTY")
        with self.transaction_manager.transaction():
            self.store.delete_group(
                tenant_id=tenant_id,
                project_id=project_id,
                group_id=group_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    # -- batches -----------------------------------------------------------
    def list_batches(self, *, tenant_id: str, project_id: str, context: AuthorizationContext) -> tuple[ReportBatch, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.list_batches(tenant_id, project_id)

    def get_batch(self, *, tenant_id: str, project_id: str, batch_id: str, context: AuthorizationContext) -> ReportBatch:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.get_batch(tenant_id, project_id, batch_id)

    def create_batch(
        self,
        batch: ReportBatch,
        *,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> ReportBatch:
        self._authorize_write(batch.tenant_id, batch.project_id, context, actor_id)
        batch.validate()
        self._assert_members_known(batch)
        prepared = replace(batch, revision=1, created_at=occurred_at, updated_at=occurred_at)
        with self.transaction_manager.transaction():
            return self.store.create_batch(prepared, actor_id=actor_id, occurred_at=occurred_at)

    def update_batch(
        self,
        batch: ReportBatch,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> ReportBatch:
        self._authorize_write(batch.tenant_id, batch.project_id, context, actor_id)
        batch.validate()
        self.store.get_batch(batch.tenant_id, batch.project_id, batch.batch_id)
        self._assert_members_known(batch)
        prepared = replace(batch, updated_at=occurred_at)
        with self.transaction_manager.transaction():
            return self.store.update_batch(
                prepared, expected_revision=expected_revision, actor_id=actor_id, occurred_at=occurred_at
            )

    def delete_batch(
        self,
        *,
        tenant_id: str,
        project_id: str,
        batch_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        self._authorize_write(tenant_id, project_id, context, actor_id)
        self.store.get_batch(tenant_id, project_id, batch_id)
        with self.transaction_manager.transaction():
            self.store.delete_batch(
                tenant_id=tenant_id,
                project_id=project_id,
                batch_id=batch_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def _assert_members_known(self, batch: ReportBatch) -> None:
        for report_id in batch.report_ids:
            self.reports.get_definition(batch.tenant_id, batch.project_id, report_id)

    def _check(self, context, tenant_id: str, project_id: str, permission: Permission) -> None:
        if tenant_id != context.tenant_id or project_id != context.project_id:
            raise ReportOrganizationAuthorizationError("REPORT_ORGANIZATION_CROSS_SCOPE_ACCESS")
        if not self.policy.is_allowed(context, permission):
            raise ReportOrganizationAuthorizationError("REPORT_ORGANIZATION_PERMISSION_DENIED")

    def _authorize_write(self, tenant_id: str, project_id: str, context, actor_id: str) -> None:
        if actor_id != context.user_id:
            raise ReportOrganizationAuthorizationError("REPORT_ORGANIZATION_ACTOR_MISMATCH")
        self._check(context, tenant_id, project_id, Permission.PROJECT_WRITE)

    @staticmethod
    def error_dto(exc: Exception) -> APIError:
        if isinstance(exc, KeyError):
            code = str(exc.args[0]) if exc.args else "REPORT_ORGANIZATION_NOT_FOUND"
            return validation_error(code, code)
        if isinstance(exc, ReportOrganizationRevisionConflict):
            return conflict_error("REPORT_ORGANIZATION_REVISION_CONFLICT", str(exc), retryable=True)
        if isinstance(exc, ReportOrganizationAuthorizationError):
            return authorization_error(str(exc), str(exc))
        if isinstance(exc, ReportOrganizationError):
            code = str(exc)
            if code.endswith("_ALREADY_EXISTS") or code == "REPORT_GROUP_NOT_EMPTY":
                return conflict_error(code, code)
            return validation_error(code, code)
        return validation_error("REPORT_ORGANIZATION_REQUEST_INVALID", str(exc))


class _OrganizationAuditMixin:
    """Shared audit writing for the SQLite and Postgres organization stores."""

    connection: Any
    placeholder: str = "?"

    def _audit_group(
        self,
        group: ReportGroup,
        event_type: str,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> None:
        self._audit_row(
            group.tenant_id, group.project_id, "report_group", group.group_id,
            event_type, actor_id, occurred_at, reason,
        )

    def _audit_batch(
        self,
        batch: ReportBatch,
        event_type: str,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> None:
        self._audit_row(
            batch.tenant_id, batch.project_id, "report_batch", batch.batch_id,
            event_type, actor_id, occurred_at, reason,
        )

    def _audit_row(
        self,
        tenant_id: str,
        project_id: str,
        entity_type: str,
        entity_id: str,
        event_type: str,
        actor_id: str,
        occurred_at: datetime,
        reason: str,
    ) -> None:
        # Same append-only audit table the definitions and schedules use; the
        # revision is the next free one for this entity (a deleted and
        # re-created id restarts its own row revision at 1).
        ph = self.placeholder
        row = self.connection.execute(
            f"""SELECT COALESCE(MAX(revision), 0) + 1
                FROM project_report_audit
                WHERE tenant_id = {ph} AND project_id = {ph}
                  AND entity_type = {ph} AND entity_id = {ph}""",
            (tenant_id, project_id, entity_type, entity_id),
        ).fetchone()
        revision = int(row[0]) if row is not None else 1
        self.connection.execute(
            f"""INSERT INTO project_report_audit
                (tenant_id, project_id, entity_type, entity_id, revision,
                 event_type, actor_id, occurred_at, reason)
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})""",
            (
                tenant_id, project_id, entity_type, entity_id, revision,
                event_type, actor_id, occurred_at.isoformat(), reason,
            ),
        )


def _validate_revision(expected_revision: object) -> int:
    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
        raise ReportOrganizationError("INVALID_EXPECTED_ORGANIZATION_REVISION")
    return int(expected_revision)


class SQLiteReportOrganizationStore(_OrganizationAuditMixin):
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_report_group (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                group_id TEXT NOT NULL,
                name TEXT NOT NULL,
                parent_id TEXT,
                position INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, group_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_report_batch (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                batch_id TEXT NOT NULL,
                name TEXT NOT NULL,
                report_ids_json TEXT NOT NULL,
                revision INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, batch_id)
            )"""
        )
        self.connection.commit()

    # -- groups ------------------------------------------------------------
    def list_groups(self, tenant_id: str, project_id: str) -> tuple[ReportGroup, ...]:
        rows = self.connection.execute(
            f"""SELECT {_GROUP_COLUMNS} FROM project_report_group
                WHERE tenant_id = ? AND project_id = ?
                ORDER BY position, group_id""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(_group_from_row(row) for row in rows)

    def get_group(self, tenant_id: str, project_id: str, group_id: str) -> ReportGroup:
        row = self.connection.execute(
            f"""SELECT {_GROUP_COLUMNS} FROM project_report_group
                WHERE tenant_id = ? AND project_id = ? AND group_id = ?""",
            (tenant_id, project_id, group_id),
        ).fetchone()
        if row is None:
            raise KeyError("REPORT_GROUP_NOT_FOUND")
        return _group_from_row(row)

    def create_group(self, group: ReportGroup, *, actor_id: str, occurred_at: datetime) -> ReportGroup:
        group.validate()
        if self.connection.execute(
            """SELECT 1 FROM project_report_group
               WHERE tenant_id = ? AND project_id = ? AND group_id = ?""",
            (group.tenant_id, group.project_id, group.group_id),
        ).fetchone() is not None:
            raise ReportOrganizationError("REPORT_GROUP_ALREADY_EXISTS")
        self.connection.execute(
            f"""INSERT INTO project_report_group ({_GROUP_COLUMNS})
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                group.tenant_id, group.project_id, group.group_id, group.name,
                group.parent_id, group.position, 1,
                occurred_at.astimezone(timezone.utc).isoformat(),
                occurred_at.astimezone(timezone.utc).isoformat(),
            ),
        )
        self._audit_group(group, "created", actor_id, occurred_at)
        return self.get_group(group.tenant_id, group.project_id, group.group_id)

    def update_group(
        self, group: ReportGroup, *, expected_revision: int, actor_id: str, occurred_at: datetime
    ) -> ReportGroup:
        group.validate()
        expected = _validate_revision(expected_revision)
        current = self.get_group(group.tenant_id, group.project_id, group.group_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_GROUP_REVISION_CONFLICT")
        self.connection.execute(
            """UPDATE project_report_group
               SET name = ?, parent_id = ?, position = ?, revision = ?, updated_at = ?
               WHERE tenant_id = ? AND project_id = ? AND group_id = ?""",
            (
                group.name, group.parent_id, group.position, current.revision + 1,
                occurred_at.astimezone(timezone.utc).isoformat(),
                group.tenant_id, group.project_id, group.group_id,
            ),
        )
        self._audit_group(group, "updated", actor_id, occurred_at)
        return self.get_group(group.tenant_id, group.project_id, group.group_id)

    def delete_group(
        self,
        *,
        tenant_id: str,
        project_id: str,
        group_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        expected = _validate_revision(expected_revision)
        current = self.get_group(tenant_id, project_id, group_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_GROUP_REVISION_CONFLICT")
        self.connection.execute(
            """DELETE FROM project_report_group
               WHERE tenant_id = ? AND project_id = ? AND group_id = ?""",
            (tenant_id, project_id, group_id),
        )
        self._audit_group(current, "deleted", actor_id, occurred_at)

    # -- batches -----------------------------------------------------------
    _BATCH_COLUMNS = (
        "tenant_id, project_id, batch_id, name, report_ids_json, revision, created_at, updated_at"
    )

    def list_batches(self, tenant_id: str, project_id: str) -> tuple[ReportBatch, ...]:
        rows = self.connection.execute(
            f"""SELECT {self._BATCH_COLUMNS} FROM project_report_batch
                WHERE tenant_id = ? AND project_id = ?
                ORDER BY batch_id""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(_batch_from_row(row) for row in rows)

    def get_batch(self, tenant_id: str, project_id: str, batch_id: str) -> ReportBatch:
        row = self.connection.execute(
            f"""SELECT {self._BATCH_COLUMNS} FROM project_report_batch
                WHERE tenant_id = ? AND project_id = ? AND batch_id = ?""",
            (tenant_id, project_id, batch_id),
        ).fetchone()
        if row is None:
            raise KeyError("REPORT_BATCH_NOT_FOUND")
        return _batch_from_row(row)

    def create_batch(self, batch: ReportBatch, *, actor_id: str, occurred_at: datetime) -> ReportBatch:
        batch.validate()
        if self.connection.execute(
            """SELECT 1 FROM project_report_batch
               WHERE tenant_id = ? AND project_id = ? AND batch_id = ?""",
            (batch.tenant_id, batch.project_id, batch.batch_id),
        ).fetchone() is not None:
            raise ReportOrganizationError("REPORT_BATCH_ALREADY_EXISTS")
        stamp = occurred_at.astimezone(timezone.utc).isoformat()
        self.connection.execute(
            f"""INSERT INTO project_report_batch ({self._BATCH_COLUMNS})
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                batch.tenant_id, batch.project_id, batch.batch_id, batch.name,
                json.dumps(list(batch.report_ids), ensure_ascii=False), 1, stamp, stamp,
            ),
        )
        self._audit_batch(batch, "created", actor_id, occurred_at)
        return self.get_batch(batch.tenant_id, batch.project_id, batch.batch_id)

    def update_batch(
        self, batch: ReportBatch, *, expected_revision: int, actor_id: str, occurred_at: datetime
    ) -> ReportBatch:
        batch.validate()
        expected = _validate_revision(expected_revision)
        current = self.get_batch(batch.tenant_id, batch.project_id, batch.batch_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_BATCH_REVISION_CONFLICT")
        self.connection.execute(
            """UPDATE project_report_batch
               SET name = ?, report_ids_json = ?, revision = ?, updated_at = ?
               WHERE tenant_id = ? AND project_id = ? AND batch_id = ?""",
            (
                batch.name,
                json.dumps(list(batch.report_ids), ensure_ascii=False),
                current.revision + 1,
                occurred_at.astimezone(timezone.utc).isoformat(),
                batch.tenant_id, batch.project_id, batch.batch_id,
            ),
        )
        self._audit_batch(batch, "updated", actor_id, occurred_at)
        return self.get_batch(batch.tenant_id, batch.project_id, batch.batch_id)

    def delete_batch(
        self,
        *,
        tenant_id: str,
        project_id: str,
        batch_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        expected = _validate_revision(expected_revision)
        current = self.get_batch(tenant_id, project_id, batch_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_BATCH_REVISION_CONFLICT")
        self.connection.execute(
            """DELETE FROM project_report_batch
               WHERE tenant_id = ? AND project_id = ? AND batch_id = ?""",
            (tenant_id, project_id, batch_id),
        )
        self._audit_batch(current, "deleted", actor_id, occurred_at)


class PostgresReportOrganizationStore(_OrganizationAuditMixin):
    """PostgreSQL twin of :class:`SQLiteReportOrganizationStore`.

    The store never commits implicitly; the caller's transaction owns
    visibility, exactly like the other Postgres report stores.
    """

    placeholder = "%s"

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_report_group (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                group_id TEXT NOT NULL,
                name TEXT NOT NULL,
                parent_id TEXT,
                position INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, group_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_report_batch (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                batch_id TEXT NOT NULL,
                name TEXT NOT NULL,
                report_ids_json TEXT NOT NULL,
                revision INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, batch_id)
            )"""
        )

    def list_groups(self, tenant_id: str, project_id: str) -> tuple[ReportGroup, ...]:
        ph = self.placeholder
        rows = self.connection.execute(
            f"""SELECT {_GROUP_COLUMNS} FROM project_report_group
                WHERE tenant_id = {ph} AND project_id = {ph}
                ORDER BY position, group_id""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(_group_from_row(row) for row in rows)

    def get_group(self, tenant_id: str, project_id: str, group_id: str) -> ReportGroup:
        ph = self.placeholder
        row = self.connection.execute(
            f"""SELECT {_GROUP_COLUMNS} FROM project_report_group
                WHERE tenant_id = {ph} AND project_id = {ph} AND group_id = {ph}""",
            (tenant_id, project_id, group_id),
        ).fetchone()
        if row is None:
            raise KeyError("REPORT_GROUP_NOT_FOUND")
        return _group_from_row(row)

    def create_group(self, group: ReportGroup, *, actor_id: str, occurred_at: datetime) -> ReportGroup:
        ph = self.placeholder
        group.validate()
        if self.connection.execute(
            f"""SELECT 1 FROM project_report_group
                WHERE tenant_id = {ph} AND project_id = {ph} AND group_id = {ph}""",
            (group.tenant_id, group.project_id, group.group_id),
        ).fetchone() is not None:
            raise ReportOrganizationError("REPORT_GROUP_ALREADY_EXISTS")
        stamp = occurred_at.astimezone(timezone.utc).isoformat()
        self.connection.execute(
            f"""INSERT INTO project_report_group ({_GROUP_COLUMNS})
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})""",
            (
                group.tenant_id, group.project_id, group.group_id, group.name,
                group.parent_id, group.position, 1, stamp, stamp,
            ),
        )
        self._audit_group(group, "created", actor_id, occurred_at)
        return self.get_group(group.tenant_id, group.project_id, group.group_id)

    def update_group(
        self, group: ReportGroup, *, expected_revision: int, actor_id: str, occurred_at: datetime
    ) -> ReportGroup:
        ph = self.placeholder
        group.validate()
        expected = _validate_revision(expected_revision)
        current = self.get_group(group.tenant_id, group.project_id, group.group_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_GROUP_REVISION_CONFLICT")
        self.connection.execute(
            f"""UPDATE project_report_group
                SET name = {ph}, parent_id = {ph}, position = {ph},
                    revision = {ph}, updated_at = {ph}
                WHERE tenant_id = {ph} AND project_id = {ph} AND group_id = {ph}""",
            (
                group.name, group.parent_id, group.position, current.revision + 1,
                occurred_at.astimezone(timezone.utc).isoformat(),
                group.tenant_id, group.project_id, group.group_id,
            ),
        )
        self._audit_group(group, "updated", actor_id, occurred_at)
        return self.get_group(group.tenant_id, group.project_id, group.group_id)

    def delete_group(
        self,
        *,
        tenant_id: str,
        project_id: str,
        group_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        ph = self.placeholder
        expected = _validate_revision(expected_revision)
        current = self.get_group(tenant_id, project_id, group_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_GROUP_REVISION_CONFLICT")
        self.connection.execute(
            f"""DELETE FROM project_report_group
                WHERE tenant_id = {ph} AND project_id = {ph} AND group_id = {ph}""",
            (tenant_id, project_id, group_id),
        )
        self._audit_group(current, "deleted", actor_id, occurred_at)

    def list_batches(self, tenant_id: str, project_id: str) -> tuple[ReportBatch, ...]:
        ph = self.placeholder
        rows = self.connection.execute(
            f"""SELECT tenant_id, project_id, batch_id, name, report_ids_json,
                       revision, created_at, updated_at
                FROM project_report_batch
                WHERE tenant_id = {ph} AND project_id = {ph}
                ORDER BY batch_id""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(_batch_from_row(row) for row in rows)

    def get_batch(self, tenant_id: str, project_id: str, batch_id: str) -> ReportBatch:
        ph = self.placeholder
        row = self.connection.execute(
            f"""SELECT tenant_id, project_id, batch_id, name, report_ids_json,
                       revision, created_at, updated_at
                FROM project_report_batch
                WHERE tenant_id = {ph} AND project_id = {ph} AND batch_id = {ph}""",
            (tenant_id, project_id, batch_id),
        ).fetchone()
        if row is None:
            raise KeyError("REPORT_BATCH_NOT_FOUND")
        return _batch_from_row(row)

    def create_batch(self, batch: ReportBatch, *, actor_id: str, occurred_at: datetime) -> ReportBatch:
        ph = self.placeholder
        batch.validate()
        if self.connection.execute(
            f"""SELECT 1 FROM project_report_batch
                WHERE tenant_id = {ph} AND project_id = {ph} AND batch_id = {ph}""",
            (batch.tenant_id, batch.project_id, batch.batch_id),
        ).fetchone() is not None:
            raise ReportOrganizationError("REPORT_BATCH_ALREADY_EXISTS")
        stamp = occurred_at.astimezone(timezone.utc).isoformat()
        self.connection.execute(
            f"""INSERT INTO project_report_batch
                (tenant_id, project_id, batch_id, name, report_ids_json,
                 revision, created_at, updated_at)
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})""",
            (
                batch.tenant_id, batch.project_id, batch.batch_id, batch.name,
                json.dumps(list(batch.report_ids), ensure_ascii=False), 1, stamp, stamp,
            ),
        )
        self._audit_batch(batch, "created", actor_id, occurred_at)
        return self.get_batch(batch.tenant_id, batch.project_id, batch.batch_id)

    def update_batch(
        self, batch: ReportBatch, *, expected_revision: int, actor_id: str, occurred_at: datetime
    ) -> ReportBatch:
        ph = self.placeholder
        batch.validate()
        expected = _validate_revision(expected_revision)
        current = self.get_batch(batch.tenant_id, batch.project_id, batch.batch_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_BATCH_REVISION_CONFLICT")
        self.connection.execute(
            f"""UPDATE project_report_batch
                SET name = {ph}, report_ids_json = {ph}, revision = {ph}, updated_at = {ph}
                WHERE tenant_id = {ph} AND project_id = {ph} AND batch_id = {ph}""",
            (
                batch.name,
                json.dumps(list(batch.report_ids), ensure_ascii=False),
                current.revision + 1,
                occurred_at.astimezone(timezone.utc).isoformat(),
                batch.tenant_id, batch.project_id, batch.batch_id,
            ),
        )
        self._audit_batch(batch, "updated", actor_id, occurred_at)
        return self.get_batch(batch.tenant_id, batch.project_id, batch.batch_id)

    def delete_batch(
        self,
        *,
        tenant_id: str,
        project_id: str,
        batch_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        ph = self.placeholder
        expected = _validate_revision(expected_revision)
        current = self.get_batch(tenant_id, project_id, batch_id)
        if current.revision != expected:
            raise ReportOrganizationRevisionConflict("REPORT_BATCH_REVISION_CONFLICT")
        self.connection.execute(
            f"""DELETE FROM project_report_batch
                WHERE tenant_id = {ph} AND project_id = {ph} AND batch_id = {ph}""",
            (tenant_id, project_id, batch_id),
        )
        self._audit_batch(current, "deleted", actor_id, occurred_at)


def organization_history(
    store_reports: Any,
    *,
    tenant_id: str,
    project_id: str,
    entity_type: str,
    entity_id: str,
) -> tuple[ReportAuditEvent, ...]:
    """Read audit rows for one group or batch through the report store."""
    return store_reports.history(tenant_id, project_id, entity_type, entity_id)


__all__ = [
    "ReportBatch",
    "ReportBatchRunResult",
    "ReportGroup",
    "ReportOrganizationAuthorizationError",
    "ReportOrganizationError",
    "ReportOrganizationRevisionConflict",
    "ReportOrganizationService",
    "ReportOrganizationStore",
    "PostgresReportOrganizationStore",
    "SQLiteReportOrganizationStore",
]
