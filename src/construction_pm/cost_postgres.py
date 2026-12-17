"""PostgreSQL cost-account register.

The editable Cost API needs cost accounts in PostgreSQL before it can be mounted
in the production composition. Expenses already live in the canonical
``p6_expense`` register (see :mod:`construction_pm.cost_expense_store`); this
module adds the same account contract the preview ``SQLiteCostStore`` implements,
against durable rows.

Semantics are deliberately identical to ``SQLiteCostStore`` accounts:

* ``project_cost_account`` keeps one row per account with an idempotency key,
  a payload fingerprint and a per-record revision;
* ``project_cost_audit`` is append-only and keyed by revision;
* create/update/default/delete are guarded by ``expected_revision`` and the
  caller owns the transaction, exactly like the preview store.

No calculator and no second write path: the API contract is unchanged, only the
adapter's dialect is.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any

from .backend_p0.models import MAX_SAFE_REVISION
from .cost_persistence import (
    CostAccount,
    CostAuditEvent,
    CostIdempotencyReuse,
    CostPersistenceError,
    CostRevisionConflict,
    StoredCostAccount,
    _coerce_datetime,
    _fingerprint,
    _validate_audit,
    account_from_json,
    account_to_json,
    check_cost_revision,
    validate_cost_key,
)

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS project_cost_account (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        account_id TEXT NOT NULL,
        idempotency_key TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        revision BIGINT NOT NULL DEFAULT 1,
        is_default INTEGER NOT NULL DEFAULT 0,
        account_json TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, account_id),
        UNIQUE (tenant_id, project_id, idempotency_key)
    )""",
    """CREATE TABLE IF NOT EXISTS project_cost_audit (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        revision BIGINT NOT NULL,
        event_type TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        reason TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (tenant_id, project_id, entity_type, entity_id, revision)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_project_cost_account_scope "
    "ON project_cost_account(tenant_id, project_id, account_id)",
)


def initialize_cost_account_schema(connection: Any) -> None:
    """Create the account and audit tables additively (idempotent)."""

    for statement in _SCHEMA:
        connection.execute(statement)


def _is_unique_violation(exc: Exception) -> bool:
    """psycopg raises UniqueViolation; keep the message check as a fallback."""

    name = type(exc).__name__.upper()
    if "UNIQUE" in name or "INTEGRITY" in name:
        return True
    message = str(exc).upper()
    return (
        "DUPLICATE KEY" in message
        or "UNIQUE CONSTRAINT" in message
        or "PRIMARY KEY" in message
        or "ALREADY EXISTS" in message
    )


class PostgresCostAccountStore:
    """Durable project-scoped cost-account register for production."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        initialize_cost_account_schema(self.connection)

    # -- cost accounts ----------------------------------------------------
    def create_account(
        self,
        account: CostAccount,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredCostAccount:
        account.validate()
        validate_cost_key(idempotency_key)
        _validate_audit(actor_id, occurred_at)
        self._check_parent(account)
        payload = account.as_dict()
        fingerprint = _fingerprint(payload)
        existing = self.connection.execute(
            "SELECT account_id, fingerprint FROM project_cost_account "
            "WHERE tenant_id=%s AND project_id=%s AND idempotency_key=%s",
            (account.tenant_id, account.project_id, idempotency_key),
        ).fetchone()
        if existing is not None:
            if existing[1] != fingerprint:
                raise CostIdempotencyReuse("COST_IDEMPOTENCY_KEY_REUSE")
            return self.get_account(
                account.tenant_id, account.project_id, str(existing[0])
            )
        if account.is_default:
            self._clear_default(
                account.tenant_id, account.project_id, actor_id, occurred_at
            )
        try:
            self.connection.execute(
                "INSERT INTO project_cost_account "
                "(tenant_id, project_id, account_id, idempotency_key, fingerprint, "
                "revision, is_default, account_json) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    account.tenant_id,
                    account.project_id,
                    account.account_id,
                    idempotency_key,
                    fingerprint,
                    1,
                    1 if account.is_default else 0,
                    account_to_json(account),
                ),
            )
        except Exception as exc:
            if _is_unique_violation(exc):
                raise ValueError("COST_ACCOUNT_ALREADY_EXISTS") from exc
            raise
        self._audit(
            account.tenant_id,
            account.project_id,
            "account",
            account.account_id,
            1,
            "created",
            actor_id,
            occurred_at,
            "",
        )
        return StoredCostAccount(account, 1)

    def get_account(
        self, tenant_id: str, project_id: str, account_id: str
    ) -> StoredCostAccount:
        row = self.connection.execute(
            "SELECT account_json, revision FROM project_cost_account "
            "WHERE tenant_id=%s AND project_id=%s AND account_id=%s",
            (tenant_id, project_id, account_id),
        ).fetchone()
        if row is None:
            raise KeyError("COST_ACCOUNT_NOT_FOUND")
        return StoredCostAccount(account_from_json(str(row[0])), int(row[1]))

    def list_accounts(
        self, tenant_id: str, project_id: str
    ) -> tuple[StoredCostAccount, ...]:
        return tuple(
            StoredCostAccount(account_from_json(str(row[0])), int(row[1]))
            for row in self.connection.execute(
                "SELECT account_json, revision FROM project_cost_account "
                "WHERE tenant_id=%s AND project_id=%s ORDER BY account_id",
                (tenant_id, project_id),
            ).fetchall()
        )

    def update_account(
        self,
        account: CostAccount,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredCostAccount:
        account.validate()
        _validate_audit(actor_id, occurred_at)
        check_cost_revision(expected_revision, "INVALID_EXPECTED_COST_REVISION")
        stored = self.get_account(
            account.tenant_id, account.project_id, account.account_id
        )
        if stored.revision != expected_revision:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        if stored.revision >= MAX_SAFE_REVISION:
            raise CostPersistenceError("COST_REVISION_EXHAUSTED")
        self._check_parent(account)
        if account.is_default:
            self._clear_default(
                account.tenant_id,
                account.project_id,
                actor_id,
                occurred_at,
                except_account_id=account.account_id,
            )
        next_revision = stored.revision + 1
        cursor = self.connection.execute(
            "UPDATE project_cost_account SET revision=%s, is_default=%s, "
            "account_json=%s WHERE tenant_id=%s AND project_id=%s "
            "AND account_id=%s AND revision=%s",
            (
                next_revision,
                1 if account.is_default else 0,
                account_to_json(account),
                account.tenant_id,
                account.project_id,
                account.account_id,
                expected_revision,
            ),
        )
        if getattr(cursor, "rowcount", 1) == 0:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        self._audit(
            account.tenant_id,
            account.project_id,
            "account",
            account.account_id,
            next_revision,
            "updated",
            actor_id,
            occurred_at,
            "",
        )
        return StoredCostAccount(account, next_revision)

    def delete_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> None:
        _validate_audit(actor_id, occurred_at)
        check_cost_revision(expected_revision, "INVALID_EXPECTED_COST_REVISION")
        stored = self.get_account(tenant_id, project_id, account_id)
        if stored.revision != expected_revision:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        if stored.revision >= MAX_SAFE_REVISION:
            raise CostPersistenceError("COST_REVISION_EXHAUSTED")
        children = self.connection.execute(
            "SELECT COUNT(*) FROM project_cost_account "
            "WHERE tenant_id=%s AND project_id=%s "
            "AND (account_json::jsonb->>'parent_account_id')=%s",
            (tenant_id, project_id, account_id),
        ).fetchone()[0]
        if int(children) > 0:
            raise ValueError("COST_ACCOUNT_HAS_CHILDREN")
        next_revision = stored.revision + 1
        self._audit(
            tenant_id,
            project_id,
            "account",
            account_id,
            next_revision,
            "deleted",
            actor_id,
            occurred_at,
            reason,
        )
        self.connection.execute(
            "DELETE FROM project_cost_account "
            "WHERE tenant_id=%s AND project_id=%s AND account_id=%s",
            (tenant_id, project_id, account_id),
        )

    def set_default_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> tuple[StoredCostAccount, ...]:
        _validate_audit(actor_id, occurred_at)
        check_cost_revision(expected_revision, "INVALID_EXPECTED_COST_REVISION")
        stored = self.get_account(tenant_id, project_id, account_id)
        if stored.revision != expected_revision:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        if stored.revision >= MAX_SAFE_REVISION:
            raise CostPersistenceError("COST_REVISION_EXHAUSTED")
        self._clear_default(tenant_id, project_id, actor_id, occurred_at)
        updated = replace(stored.account, is_default=True)
        next_revision = stored.revision + 1
        cursor = self.connection.execute(
            "UPDATE project_cost_account SET revision=%s, is_default=1, "
            "account_json=%s WHERE tenant_id=%s AND project_id=%s "
            "AND account_id=%s AND revision=%s",
            (
                next_revision,
                account_to_json(updated),
                tenant_id,
                project_id,
                account_id,
                expected_revision,
            ),
        )
        if getattr(cursor, "rowcount", 1) == 0:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        self._audit(
            tenant_id,
            project_id,
            "account",
            account_id,
            next_revision,
            "default_changed",
            actor_id,
            occurred_at,
            "",
        )
        return self.list_accounts(tenant_id, project_id)

    def account_history(
        self, tenant_id: str, project_id: str, account_id: str
    ) -> tuple[CostAuditEvent, ...]:
        rows = self.connection.execute(
            "SELECT entity_type, entity_id, revision, event_type, actor_id, "
            "occurred_at, reason FROM project_cost_audit "
            "WHERE tenant_id=%s AND project_id=%s AND entity_type=%s "
            "AND entity_id=%s ORDER BY revision",
            (tenant_id, project_id, "account", account_id),
        ).fetchall()
        if not rows:
            raise KeyError("COST_AUDIT_NOT_FOUND")
        return tuple(
            CostAuditEvent(
                str(row[0]),
                str(row[1]),
                int(row[2]),
                str(row[3]),
                str(row[4]),
                _coerce_datetime(row[5]),
                str(row[6]),
            )
            for row in rows
        )

    # -- helpers ----------------------------------------------------------
    def _check_parent(self, account: CostAccount) -> None:
        if account.parent_account_id is None:
            return
        try:
            parent = self.get_account(
                account.tenant_id, account.project_id, account.parent_account_id
            )
        except KeyError as exc:
            raise ValueError("COST_ACCOUNT_PARENT_NOT_FOUND") from exc
        seen = {account.account_id}
        cursor = parent.account
        while True:
            if cursor.account_id in seen:
                raise ValueError("COST_ACCOUNT_HIERARCHY_CYCLE")
            seen.add(cursor.account_id)
            if cursor.parent_account_id is None:
                break
            try:
                cursor = self.get_account(
                    account.tenant_id, account.project_id, cursor.parent_account_id
                ).account
            except KeyError as exc:
                raise ValueError("COST_ACCOUNT_PARENT_NOT_FOUND") from exc

    def _clear_default(
        self,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        occurred_at: datetime,
        *,
        except_account_id: str | None = None,
    ) -> None:
        rows = self.connection.execute(
            "SELECT account_id, account_json, revision FROM project_cost_account "
            "WHERE tenant_id=%s AND project_id=%s AND is_default=1",
            (tenant_id, project_id),
        ).fetchall()
        for account_id, payload, revision in rows:
            if except_account_id is not None and account_id == except_account_id:
                continue
            current = int(revision)
            if current >= MAX_SAFE_REVISION:
                raise CostPersistenceError("COST_REVISION_EXHAUSTED")
            cleared = replace(account_from_json(str(payload)), is_default=False)
            next_revision = current + 1
            cursor = self.connection.execute(
                "UPDATE project_cost_account SET revision=%s, is_default=0, "
                "account_json=%s WHERE tenant_id=%s AND project_id=%s "
                "AND account_id=%s AND revision=%s",
                (
                    next_revision,
                    account_to_json(cleared),
                    tenant_id,
                    project_id,
                    account_id,
                    current,
                ),
            )
            if getattr(cursor, "rowcount", 1) == 0:
                raise CostRevisionConflict("COST_REVISION_CONFLICT")
            self._audit(
                tenant_id,
                project_id,
                "account",
                str(account_id),
                next_revision,
                "default_cleared",
                actor_id,
                occurred_at,
                "",
            )

    def _audit(
        self,
        tenant_id: str,
        project_id: str,
        entity_type: str,
        entity_id: str,
        revision: int,
        event_type: str,
        actor_id: str,
        occurred_at: datetime,
        reason: str,
    ) -> None:
        self.connection.execute(
            "INSERT INTO project_cost_audit "
            "(tenant_id, project_id, entity_type, entity_id, revision, event_type, "
            "actor_id, occurred_at, reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                tenant_id,
                project_id,
                entity_type,
                entity_id,
                revision,
                event_type,
                actor_id,
                occurred_at.isoformat(),
                reason,
            ),
        )


__all__ = [
    "PostgresCostAccountStore",
    "initialize_cost_account_schema",
]
