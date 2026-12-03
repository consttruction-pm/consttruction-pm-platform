"""Personal and organization-scoped Enterprise Workbench HTTP surface.

The production runtime owns dedicated PostgreSQL repositories for dashboards
and organization access. The Preview adapter provides the same observable
scope rules on SQLite:

* personal records belong only to their authenticated creator;
* organization records require a membership in that exact organization;
* project-linked records require a grant on that exact project;
* account-wide roles never become implicit organization or project grants;
* writes are revision-checked, idempotency-aware and audit-recorded;
* collection reads never accept a client-supplied tenant.

It intentionally does not calculate Engineering facts. Portlet, indicator and
trend routes report ``ENGINEERING_SOURCE_NOT_CONNECTED`` until a versioned
source route exists. This is a preview adapter, not a production concurrency
implementation.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import traceback
from datetime import datetime, timezone
from typing import Callable, Mapping, Sequence
from urllib.parse import parse_qs, unquote
from uuid import uuid4

from .application.project_lifecycle import ProjectLifecycleError, SessionError

_KINDS = {
    "organizations",
    "users",
    "teams",
    "memberships",
    "invitations",
    "roles",
    "grants",
    "workflows",
    "approvals",
    "feedback",
    "portfolios",
    "decisions",
    "dashboards",
    "risks",
    "documents",
    "eps",
    "timesheets",
    "notifications",
    "settings",
    "forms",
    "directory",
    "contracts",
    "contract_packages",
    "procurement",
    "vendors",
    "change_requests",
    "communication",
    "responsibilities",
    "milestones",
}
_ADMIN_KINDS = {
    "organizations", "users", "teams", "memberships", "invitations", "roles", "grants",
    "settings", "forms",
}
_IMMUTABLE_FIELDS = {"record_id", "tenant_id", "kind", "created_at", "created_by_user_id", "revision"}
_REQUIRED_FIELDS = {
    "organizations": ("name",),
    "users": ("display_name",),
    "teams": ("name",),
    "memberships": ("team_id", "user_id", "role"),
    "invitations": ("email", "role"),
    "roles": ("name", "scope"),
    "grants": ("subject_id", "resource_id", "role"),
    "workflows": ("name", "steps"),
    "approvals": ("title",),
    "feedback": ("title",),
    "portfolios": ("name",),
    "decisions": ("title",),
    "dashboards": ("title",),
    "risks": ("title",),
    "documents": ("title",),
    "eps": ("name",),
    "timesheets": ("user_id", "work_date", "hours"),
    "notifications": ("title",),
    "settings": ("key",),
    "forms": ("name", "fields"),
    "directory": ("display_name",),
    "contracts": ("contract_name",),
    "contract_packages": ("package_name",),
    "procurement": ("item_description",),
    "vendors": ("vendor_name",),
    "change_requests": ("title",),
    "communication": ("subject",),
    "responsibilities": ("obs_id", "role"),
    "milestones": ("milestone_name",),
}
_ID_PREFIX = {
    "organizations": "org",
    "users": "usr",
    "teams": "team",
    "memberships": "mem",
    "invitations": "inv",
    "roles": "role",
    "grants": "grant",
    "workflows": "wf",
    "approvals": "apv",
    "feedback": "fb",
    "portfolios": "pf",
    "decisions": "dec",
    "dashboards": "dash",
    "risks": "risk",
    "documents": "doc",
    "eps": "eps",
    "timesheets": "ts",
    "notifications": "ntf",
    "settings": "set",
    "forms": "form",
    "directory": "dir",
    "contracts": "ctr",
    "contract_packages": "pkg",
    "procurement": "prc",
    "vendors": "ven",
    "change_requests": "cr",
    "communication": "comm",
    "responsibilities": "ram",
    "milestones": "ms",
}


class EnterpriseApiError(ValueError):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


class EnterpriseWorkbenchStore:
    """Record store with revisions, soft delete, audit and idempotency.

    The SQL is written with ``?`` placeholders and the dialect subclass swaps
    them for its driver's marker, so the record contract is identical over
    SQLite (preview) and PostgreSQL (production).
    """

    placeholder = "?"
    _commit_enabled = True

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def _execute(self, sql: str, params: tuple[object, ...] = ()):
        if self.placeholder != "?":
            sql = sql.replace("?", self.placeholder)
        return self.connection.execute(sql, params)

    def _commit(self) -> None:
        if self._commit_enabled:
            self.connection.commit()

    def initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS enterprise_records (
                tenant_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                record_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                created_by_user_id TEXT NOT NULL,
                deleted_at TEXT,
                PRIMARY KEY (tenant_id, kind, record_id)
            );
            CREATE TABLE IF NOT EXISTS enterprise_idempotency (
                tenant_id TEXT NOT NULL,
                operation TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                record_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                PRIMARY KEY (tenant_id, operation, idempotency_key)
            );
            CREATE TABLE IF NOT EXISTS enterprise_audit (
                tenant_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                action TEXT NOT NULL,
                target_kind TEXT NOT NULL,
                target_id TEXT NOT NULL,
                decision TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                detail_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, event_id)
            );
            CREATE TABLE IF NOT EXISTS enterprise_approval_decisions (
                tenant_id TEXT NOT NULL,
                approval_id TEXT NOT NULL,
                decision_id TEXT NOT NULL,
                expected_revision INTEGER NOT NULL,
                decision TEXT NOT NULL,
                comment TEXT,
                actor_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, approval_id, decision_id)
            );
            """
        )
        self._commit()

    def seed_preview_fixtures(self, tenant_id: str, users: Sequence[Mapping[str, object]]) -> None:
        """Seed static access catalogue and identity rows once.

        Only tenant identity, the role catalogue and a starter team are seeded.
        Tasks, approvals, workflows, invitations and grants stay empty so the
        operator exercises real writes rather than reading sample work items.
        """
        existing = self._execute(
            "SELECT COUNT(*) FROM enterprise_records WHERE tenant_id=?",
            (tenant_id,),
        ).fetchone()
        if existing is not None and int(existing[0]) > 0:
            return
        now = _iso(_now())
        actor = str(users[0]["user_id"]) if users else "preview-admin"
        personal_organization_id = f"org-{hashlib.sha256(tenant_id.encode()).hexdigest()[:12]}"
        rows: list[tuple[str, str, str, dict[str, object]]] = []
        rows.append(
            (
                "organizations",
                personal_organization_id,
                "CUBI Preview Organization",
                {"name": "CUBI Preview Organization", "kind": "tenant", "status": "active", "demo": True},
            )
        )
        for user in users:
            rows.append(
                (
                    "users",
                    f"usr-{str(user['user_id'])}",
                    str(user.get("display_name") or user["user_id"]),
                    {
                        "display_name": str(user.get("display_name") or user["user_id"]),
                        "email": user.get("email"),
                        "user_id": str(user["user_id"]),
                        "organization_id": personal_organization_id,
                        "roles": list(user.get("roles") or ()),
                        "status": "active",
                        "demo": True,
                    },
                )
            )
        for role_id, name, scope, permissions in (
            ("enterprise_viewer", "Enterprise viewer", "tenant_read", ["read"]),
            ("enterprise_user", "Enterprise user", "tenant_contribute", ["read", "write"]),
            ("enterprise_admin", "Enterprise administrator", "tenant_admin", ["read", "write", "admin"]),
        ):
            rows.append(
                (
                    "roles",
                    f"role-{role_id}",
                    name,
                    {"name": name, "role_id": role_id, "organization_id": personal_organization_id, "scope": scope, "permissions": permissions, "status": "active", "demo": True},
                )
            )
        rows.append(
            (
                "teams",
                "team-preview-delivery",
                "Preview Delivery",
                {"name": "Preview Delivery", "organization_id": personal_organization_id, "status": "active", "demo": True},
            )
        )
        for kind, record_id, _label, payload in rows:
            self._execute(
                "INSERT INTO enterprise_records "
                "(tenant_id, kind, record_id, revision, payload_json, created_at, updated_at, created_by_user_id) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT (tenant_id, kind, record_id) DO NOTHING",
                (tenant_id, kind, record_id, 1, json.dumps(payload, sort_keys=True, ensure_ascii=False), now, None, actor),
            )
        self._audit(tenant_id, actor, "seed", "organizations", tenant_id, detail={"demo": True})
        self._commit()

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def _fingerprint(payload: Mapping[str, object], kind: str) -> str:
        body = {key: value for key, value in payload.items() if key not in {"record_id", "revision", "created_at", "updated_at"}}
        return hashlib.sha256(
            json.dumps({"kind": kind, "payload": body}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()

    def _audit(
        self,
        tenant_id: str,
        actor_id: str,
        action: str,
        kind: str,
        record_id: str,
        decision: str = "allowed",
        detail: Mapping[str, object] | None = None,
    ) -> None:
        self._execute(
            "INSERT INTO enterprise_audit "
            "(tenant_id, event_id, actor_id, action, target_kind, target_id, decision, occurred_at, detail_json) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                tenant_id,
                f"evt-{uuid4().hex}",
                actor_id,
                action,
                kind,
                record_id,
                decision,
                _iso(_now()),
                json.dumps(detail or {}, sort_keys=True, ensure_ascii=False),
            ),
        )

    @staticmethod
    def _row(row: tuple) -> dict[str, object]:
        payload = json.loads(row[4])
        payload["tenant_id"] = row[0]
        payload["kind"] = row[1]
        payload["record_id"] = row[2]
        payload["revision"] = int(row[3])
        payload["created_at"] = row[5]
        payload["updated_at"] = row[6]
        payload["created_by_user_id"] = row[7]
        payload["deleted_at"] = row[8]
        return payload

    def get(self, tenant_id: str, kind: str, record_id: str, *, include_deleted: bool = False) -> dict[str, object]:
        row = self._execute(
            "SELECT tenant_id, kind, record_id, revision, payload_json, created_at, updated_at, "
            "created_by_user_id, deleted_at FROM enterprise_records "
            "WHERE tenant_id=? AND kind=? AND record_id=?",
            (tenant_id, kind, record_id),
        ).fetchone()
        if row is None:
            raise EnterpriseApiError(404, "ENTERPRISE_RECORD_NOT_FOUND")
        if row[8] is not None and not include_deleted:
            raise EnterpriseApiError(404, "ENTERPRISE_RECORD_NOT_FOUND")
        return self._row(row)

    def list(
        self,
        tenant_id: str,
        kind: str,
        *,
        status: str | None = None,
        project_id: str | None = None,
        search: str | None = None,
        limit: int = 100,
        include_deleted: bool = False,
    ) -> tuple[dict[str, object], ...]:
        clauses = ["tenant_id=?", "kind=?"]
        params: list[object] = [tenant_id, kind]
        if not include_deleted:
            clauses.append("deleted_at IS NULL")
        rows = self._execute(
            "SELECT tenant_id, kind, record_id, revision, payload_json, created_at, updated_at, "
            "created_by_user_id, deleted_at FROM enterprise_records WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at DESC, record_id ASC LIMIT ?",
            (*params, max(1, min(limit, 500))),
        ).fetchall()
        items = [self._row(row) for row in rows]
        if status:
            items = [item for item in items if str(item.get("status", "")) == status]
        if project_id:
            items = [item for item in items if str(item.get("project_id", "")) == project_id]
        if search:
            needle = search.casefold()
            items = [
                item
                for item in items
                if needle in json.dumps(item, ensure_ascii=False, sort_keys=True).casefold()
            ]
        return tuple(items)

    def create(
        self,
        tenant_id: str,
        kind: str,
        payload: Mapping[str, object],
        *,
        actor_id: str,
        idempotency_key: str | None,
    ) -> dict[str, object]:
        fingerprint = self._fingerprint(payload, kind)
        if idempotency_key:
            existing = self._execute(
                "SELECT record_id, fingerprint FROM enterprise_idempotency "
                "WHERE tenant_id=? AND operation=? AND idempotency_key=?",
                (tenant_id, kind, idempotency_key),
            ).fetchone()
            if existing is not None:
                if str(existing[1]) != fingerprint:
                    raise EnterpriseApiError(409, "IDEMPOTENCY_KEY_REUSE")
                return self.get(tenant_id, kind, str(existing[0]))
        record_id = f"{_ID_PREFIX[kind]}-{uuid4().hex}"
        now = _iso(_now())
        stored = {**payload, "status": payload.get("status", "active")}
        self._execute(
            "INSERT INTO enterprise_records "
            "(tenant_id, kind, record_id, revision, payload_json, created_at, updated_at, created_by_user_id) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (tenant_id, kind, record_id, 1, json.dumps(stored, sort_keys=True, ensure_ascii=False), now, None, actor_id),
        )
        if idempotency_key:
            self._execute(
                "INSERT INTO enterprise_idempotency (tenant_id, operation, idempotency_key, record_id, fingerprint) "
                "VALUES (?,?,?,?,?)",
                (tenant_id, kind, idempotency_key, record_id, fingerprint),
            )
        self._audit(tenant_id, actor_id, "create", kind, record_id, detail={"revision": 1})
        self._commit()
        return self.get(tenant_id, kind, record_id)

    def ensure_record(
        self,
        tenant_id: str,
        kind: str,
        record_id: str,
        payload: Mapping[str, object],
        *,
        actor_id: str,
    ) -> bool:
        """Insert a record with a caller-chosen stable id, or leave it alone.

        This is the import path: the id comes from the source system so a
        restart can never duplicate a row, and an operator edit is never
        overwritten because an existing row is returned untouched. The record
        is audited exactly like a created one.
        """
        if kind not in _KINDS:
            raise EnterpriseApiError(404, "UNKNOWN_KIND")
        existing = self._execute(
            "SELECT 1 FROM enterprise_records WHERE tenant_id=? AND kind=? AND record_id=?",
            (tenant_id, kind, record_id),
        ).fetchone()
        if existing is not None:
            return False
        now = _iso(_now())
        stored = {**payload, "status": payload.get("status", "active")}
        self._execute(
            "INSERT INTO enterprise_records "
            "(tenant_id, kind, record_id, revision, payload_json, created_at, updated_at, created_by_user_id) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                tenant_id,
                kind,
                record_id,
                1,
                json.dumps(stored, sort_keys=True, ensure_ascii=False, default=str),
                now,
                None,
                actor_id,
            ),
        )
        self._audit(tenant_id, actor_id, "import", kind, record_id, detail={"revision": 1})
        self._commit()
        return True

    def update(
        self,
        tenant_id: str,
        kind: str,
        record_id: str,
        payload: Mapping[str, object],
        *,
        actor_id: str,
        expected_revision: int,
    ) -> dict[str, object]:
        current = self.get(tenant_id, kind, record_id, include_deleted=True)
        if int(current["revision"]) != expected_revision:
            raise EnterpriseApiError(409, "REVISION_CONFLICT")
        immutable = set(payload) & _IMMUTABLE_FIELDS
        if immutable:
            raise EnterpriseApiError(400, "IMMUTABLE_FIELDS")
        merged = {
            key: value
            for key, value in current.items()
            if key not in {"tenant_id", "kind", "record_id", "revision", "created_at", "updated_at", "created_by_user_id", "deleted_at"}
        }
        merged.update(payload)
        merged["status"] = payload.get("status", str(current.get("status", "active")))
        now = _iso(_now())
        self._execute(
            "UPDATE enterprise_records SET revision=?, payload_json=?, updated_at=? "
            "WHERE tenant_id=? AND kind=? AND record_id=? AND revision=?",
            (
                expected_revision + 1,
                json.dumps(merged, sort_keys=True, ensure_ascii=False),
                now,
                tenant_id,
                kind,
                record_id,
                expected_revision,
            ),
        )
        self._audit(tenant_id, actor_id, "update", kind, record_id, detail={"revision": expected_revision + 1})
        self._commit()
        return self.get(tenant_id, kind, record_id, include_deleted=True)

    def delete(
        self, tenant_id: str, kind: str, record_id: str, *, actor_id: str, expected_revision: int
    ) -> dict[str, object]:
        current = self.get(tenant_id, kind, record_id)
        if int(current["revision"]) != expected_revision:
            raise EnterpriseApiError(409, "REVISION_CONFLICT")
        now = _iso(_now())
        self._execute(
            "UPDATE enterprise_records SET revision=?, deleted_at=?, updated_at=? "
            "WHERE tenant_id=? AND kind=? AND record_id=? AND revision=?",
            (expected_revision + 1, now, now, tenant_id, kind, record_id, expected_revision),
        )
        self._audit(tenant_id, actor_id, "delete", kind, record_id, detail={"revision": expected_revision + 1})
        self._commit()
        return self.get(tenant_id, kind, record_id, include_deleted=True)

    def restore(
        self, tenant_id: str, kind: str, record_id: str, *, actor_id: str, expected_revision: int
    ) -> dict[str, object]:
        current = self.get(tenant_id, kind, record_id, include_deleted=True)
        if current["deleted_at"] is None:
            raise EnterpriseApiError(409, "RECORD_NOT_DELETED")
        if int(current["revision"]) != expected_revision:
            raise EnterpriseApiError(409, "REVISION_CONFLICT")
        now = _iso(_now())
        self._execute(
            "UPDATE enterprise_records SET revision=?, deleted_at=NULL, updated_at=? "
            "WHERE tenant_id=? AND kind=? AND record_id=? AND revision=?",
            (expected_revision + 1, now, tenant_id, kind, record_id, expected_revision),
        )
        self._audit(tenant_id, actor_id, "restore", kind, record_id, detail={"revision": expected_revision + 1})
        self._commit()
        return self.get(tenant_id, kind, record_id)

    def audit(self, tenant_id: str, limit: int = 200) -> tuple[dict[str, object], ...]:
        rows = self._execute(
            "SELECT event_id, actor_id, action, target_kind, target_id, decision, occurred_at, detail_json "
            "FROM enterprise_audit WHERE tenant_id=? ORDER BY occurred_at DESC LIMIT ?",
            (tenant_id, max(1, min(limit, 500))),
        ).fetchall()
        return tuple(
            {
                "event_id": row[0],
                "actor_id": row[1],
                "action": row[2],
                "target_kind": row[3],
                "target_id": row[4],
                "decision": row[5],
                "occurred_at": row[6],
                "detail": json.loads(row[7]),
            }
            for row in rows
        )

    def record_decision(
        self,
        tenant_id: str,
        approval_id: str,
        payload: Mapping[str, object],
        *,
        actor_id: str,
        idempotency_key: str,
    ) -> dict[str, object]:
        approval = self.get(tenant_id, "approvals", approval_id)
        expected = payload.get("expected_revision")
        if isinstance(expected, bool) or not isinstance(expected, int):
            raise EnterpriseApiError(400, "EXPECTED_REVISION_REQUIRED")
        decision = str(payload.get("decision", "")).strip()
        if decision not in {"approve", "reject", "request_changes"}:
            raise EnterpriseApiError(400, "DECISION_INVALID")
        fingerprint = hashlib.sha256(
            json.dumps(
                {"approval_id": approval_id, "expected": expected, "decision": decision, "comment": payload.get("comment")},
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        existing = self._execute(
            "SELECT record_id, fingerprint FROM enterprise_idempotency "
            "WHERE tenant_id=? AND operation=? AND idempotency_key=?",
            (tenant_id, f"approval-decision:{approval_id}", idempotency_key),
        ).fetchone()
        if existing is not None:
            # A decision is a one-shot act. Replaying the key is rejected even
            # when the payload matches, so an approval cannot be recorded twice.
            raise EnterpriseApiError(409, "DUPLICATE_DECISION")
        if int(approval["revision"]) != expected:
            raise EnterpriseApiError(409, "STALE_REVISION")
        decision_id = f"dsc-{uuid4().hex}"
        now = _iso(_now())
        self._execute(
            "INSERT INTO enterprise_approval_decisions "
            "(tenant_id, approval_id, decision_id, expected_revision, decision, comment, actor_id, occurred_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (tenant_id, approval_id, decision_id, expected, decision, payload.get("comment"), actor_id, now),
        )
        self._execute(
            "INSERT INTO enterprise_idempotency (tenant_id, operation, idempotency_key, record_id, fingerprint) "
            "VALUES (?,?,?,?,?)",
            (tenant_id, f"approval-decision:{approval_id}", idempotency_key, decision_id, fingerprint),
        )
        next_status = {"approve": "approved", "reject": "rejected", "request_changes": "changes_requested"}[decision]
        merged = {
            key: value
            for key, value in approval.items()
            if key not in {"tenant_id", "kind", "record_id", "revision", "created_at", "updated_at", "created_by_user_id", "deleted_at"}
        }
        merged["status"] = next_status
        self._execute(
            "UPDATE enterprise_records SET revision=?, payload_json=?, updated_at=? "
            "WHERE tenant_id=? AND kind=? AND record_id=? AND revision=?",
            (
                expected + 1,
                json.dumps(merged, sort_keys=True, ensure_ascii=False),
                now,
                tenant_id,
                "approvals",
                approval_id,
                expected,
            ),
        )
        self._audit(tenant_id, actor_id, "decision", "approvals", approval_id, detail={"decision": decision, "revision": expected + 1})
        self._commit()
        return self._decision(tenant_id, approval_id, decision_id)

    def _decision(self, tenant_id: str, approval_id: str, decision_id: str) -> dict[str, object]:
        row = self._execute(
            "SELECT decision_id, expected_revision, decision, comment, actor_id, occurred_at "
            "FROM enterprise_approval_decisions WHERE tenant_id=? AND approval_id=? AND decision_id=?",
            (tenant_id, approval_id, decision_id),
        ).fetchone()
        if row is None:
            raise EnterpriseApiError(404, "DECISION_NOT_FOUND")
        return {
            "decision_id": row[0],
            "approval_id": approval_id,
            "expected_revision": int(row[1]),
            "decision": row[2],
            "comment": row[3],
            "actor_id": row[4],
            "occurred_at": row[5],
        }

    def decisions(self, tenant_id: str, approval_id: str) -> tuple[dict[str, object], ...]:
        rows = self._execute(
            "SELECT decision_id FROM enterprise_approval_decisions WHERE tenant_id=? AND approval_id=? "
            "ORDER BY occurred_at DESC",
            (tenant_id, approval_id),
        ).fetchall()
        return tuple(self._decision(tenant_id, approval_id, str(row[0])) for row in rows)

    def publish_workflow(
        self, tenant_id: str, workflow_id: str, payload: Mapping[str, object], *, actor_id: str, expected_revision: int
    ) -> dict[str, object]:
        current = self.get(tenant_id, "workflows", workflow_id)
        if int(current["revision"]) != expected_revision:
            raise EnterpriseApiError(409, "REVISION_CONFLICT")
        steps = payload.get("steps", current.get("steps"))
        transitions = payload.get("transitions", current.get("transitions", []))
        errors = _validate_workflow(steps, transitions)
        if errors:
            raise EnterpriseApiError(400, "WORKFLOW_INVALID:" + ";".join(errors))
        version = int(current.get("published_version", 0)) + 1
        merged = {
            key: value
            for key, value in current.items()
            if key not in {"tenant_id", "kind", "record_id", "revision", "created_at", "updated_at", "created_by_user_id", "deleted_at"}
        }
        merged.update({"steps": steps, "transitions": transitions, "status": "published", "published_version": version})
        now = _iso(_now())
        self._execute(
            "UPDATE enterprise_records SET revision=?, payload_json=?, updated_at=? "
            "WHERE tenant_id=? AND kind=? AND record_id=? AND revision=?",
            (
                expected_revision + 1,
                json.dumps(merged, sort_keys=True, ensure_ascii=False),
                now,
                tenant_id,
                "workflows",
                workflow_id,
                expected_revision,
            ),
        )
        self._audit(tenant_id, actor_id, "publish", "workflows", workflow_id, detail={"version": version, "revision": expected_revision + 1})
        self._commit()
        return self.get(tenant_id, "workflows", workflow_id)


class PostgresEnterpriseWorkbenchStore(EnterpriseWorkbenchStore):
    """Durable Enterprise register over PostgreSQL.

    Same rows, revisions and audit trail as the preview store. The caller owns
    the transaction (the request or the importer), so this class never commits.
    """

    placeholder = "%s"
    _commit_enabled = False

    def initialize(self) -> None:
        for statement in (
            """CREATE TABLE IF NOT EXISTS enterprise_records (
                tenant_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                record_id TEXT NOT NULL,
                revision BIGINT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                created_by_user_id TEXT NOT NULL,
                deleted_at TEXT,
                PRIMARY KEY (tenant_id, kind, record_id)
            )""",
            "CREATE INDEX IF NOT EXISTS idx_enterprise_records_kind "
            "ON enterprise_records (tenant_id, kind, created_at DESC)",
            """CREATE TABLE IF NOT EXISTS enterprise_idempotency (
                tenant_id TEXT NOT NULL,
                operation TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                record_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                PRIMARY KEY (tenant_id, operation, idempotency_key)
            )""",
            """CREATE TABLE IF NOT EXISTS enterprise_audit (
                tenant_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                action TEXT NOT NULL,
                target_kind TEXT NOT NULL,
                target_id TEXT NOT NULL,
                decision TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                detail_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, event_id)
            )""",
            """CREATE TABLE IF NOT EXISTS enterprise_approval_decisions (
                tenant_id TEXT NOT NULL,
                approval_id TEXT NOT NULL,
                decision_id TEXT NOT NULL,
                expected_revision BIGINT NOT NULL,
                decision TEXT NOT NULL,
                comment TEXT,
                actor_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, approval_id, decision_id)
            )""",
        ):
            self.connection.execute(statement)


def _validate_workflow(steps: object, transitions: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(steps, list) or len(steps) < 2:
        return ["at least two steps are required"]
    if not isinstance(transitions, list):
        return ["transitions must be a list"]
    ids: list[str] = []
    for step in steps:
        if not isinstance(step, dict) or not str(step.get("id", "")).strip() or not str(step.get("name", "")).strip():
            errors.append("every step needs an id and name")
            continue
        ids.append(str(step["id"]))
    if len(set(ids)) != len(ids):
        errors.append("step ids must be unique")
    if not any(isinstance(step, dict) and step.get("terminal") for step in steps):
        errors.append("at least one terminal step is required")
    seen: set[tuple[str, str]] = set()
    for transition in transitions:
        if not isinstance(transition, dict):
            errors.append("transition must be an object")
            continue
        source, target = str(transition.get("from", "")), str(transition.get("to", ""))
        if source not in ids or target not in ids:
            errors.append("transition references a missing step")
        if source == target:
            errors.append("a step cannot transition to itself")
        if (source, target) in seen:
            errors.append("duplicate transition")
        seen.add((source, target))
    if ids:
        reachable = {ids[0]}
        changed = True
        while changed:
            changed = False
            for transition in transitions:
                if not isinstance(transition, dict):
                    continue
                if transition.get("from") in reachable and transition.get("to") not in reachable:
                    reachable.add(transition.get("to"))
                    changed = True
        for step in steps:
            if isinstance(step, dict) and step.get("id") not in reachable:
                errors.append(f"step {step.get('id')} is unreachable")
    return list(dict.fromkeys(errors))


class EnterpriseWorkbenchHttpMiddleware:
    """Authenticated /api/enterprise/* surface for the preview runtime."""

    def __init__(self, app: Callable, lifecycle_api: object, store: EnterpriseWorkbenchStore) -> None:
        self._app = app
        self._lifecycle = lifecycle_api
        self._store = store

    def __call__(self, environ: Mapping[str, object], start_response: Callable):
        path = str(environ.get("PATH_INFO", "/") or "/")
        if not self._owns(path):
            return self._app(environ, start_response)
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        try:
            status, payload = self._handle(method, path, environ)
        except EnterpriseApiError as exc:
            status, payload = exc.status, {"code": exc.code}
        except SessionError:
            status, payload = 401, {"code": "SESSION_REQUIRED"}
        except (ProjectLifecycleError, PermissionError):
            status, payload = 403, {"code": "ENTERPRISE_ACCESS_DENIED"}
        except Exception:
            traceback.print_exc()
            status, payload = 500, {"code": "ENTERPRISE_INTERNAL_ERROR"}
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        reason = {
            200: "OK", 201: "Created", 400: "Bad Request", 401: "Unauthorized",
            403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed", 409: "Conflict",
            500: "Internal Server Error", 503: "Service Unavailable",
        }.get(status, "OK")
        start_response(
            f"{status} {reason}",
            [
                ("Content-Type", "application/json; charset=utf-8"),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )
        return [body]

    @staticmethod
    def _owns(path: str) -> bool:
        if not path.startswith("/api/enterprise/"):
            return False
        # The mature Task API middleware owns its own routes.
        return not (path == "/api/enterprise/tasks" or path.startswith("/api/enterprise/tasks/"))

    def _handle(self, method: str, path: str, environ: Mapping[str, object]):
        session_id = self._session_id(environ)
        session = self._session(environ)
        parts = [unquote(part) for part in path.strip("/").split("/")]
        if len(parts) < 3:
            raise EnterpriseApiError(404, "ROUTE_NOT_FOUND")
        kind = parts[2]
        if kind in {"portlets", "portfolio", "evm"}:
            return 503, {"code": "ENGINEERING_SOURCE_NOT_CONNECTED"}
        if kind == "audit":
            if method != "GET":
                raise EnterpriseApiError(405, "METHOD_NOT_ALLOWED")
            items = [
                item for item in self._store.audit(session.tenant_id, limit=500)
                if "global_admin" in frozenset(getattr(session, "roles", ()))
                or item.get("actor_id") == session.user_id
            ]
            return 200, {"contract_version": "cubi-enterprise-audit.v1", "items": items}
        if kind not in _KINDS:
            raise EnterpriseApiError(404, "ROUTE_NOT_FOUND")
        if len(parts) == 3:
            if method == "GET":
                query = parse_qs(str(environ.get("QUERY_STRING", "") or ""), keep_blank_values=False)
                requested_limit = int(_one(query, "limit") or 100)
                requested_limit = max(1, min(requested_limit, 500))
                items = self._store.list(
                    session.tenant_id,
                    kind,
                    status=_one(query, "status"),
                    project_id=_one(query, "project_id"),
                    search=_one(query, "q"),
                    limit=500,
                    include_deleted=_one(query, "include_deleted") in {"1", "true", "yes"},
                )
                visible = [
                    item for item in items
                    if self._record_authorized(session_id, session, kind, item, write=False)
                ]
                return 200, {
                    "contract_version": f"cubi-enterprise-{kind}.v1",
                    "items": visible[:requested_limit],
                    "next_cursor": None,
                }
            if method == "POST":
                payload = self._body(environ)
                self._validate_payload(kind, payload)
                self._authorize_new_record(session_id, session, kind, payload)
                record = self._store.create(
                    session.tenant_id,
                    kind,
                    payload,
                    actor_id=session.user_id,
                    idempotency_key=_header(environ, "Idempotency-Key"),
                )
                return 201, {"record": record}
            raise EnterpriseApiError(405, "METHOD_NOT_ALLOWED")
        record_id = parts[3]
        if len(parts) == 5:
            action = parts[4]
            if kind == "approvals" and action == "decisions":
                approval = self._store.get(session.tenant_id, "approvals", record_id)
                if method == "GET":
                    self._require_record_access(session_id, session, "approvals", approval, write=False)
                    return 200, {"contract_version": "cubi-enterprise-approval-decisions.v1", "items": list(self._store.decisions(session.tenant_id, record_id))}
                if method == "POST":
                    self._require_record_access(session_id, session, "approvals", approval, write=True)
                    key = _header(environ, "Idempotency-Key")
                    if not key:
                        raise EnterpriseApiError(400, "IDEMPOTENCY_KEY_REQUIRED")
                    decision = self._store.record_decision(
                        session.tenant_id, record_id, self._body(environ), actor_id=session.user_id, idempotency_key=key
                    )
                    return 201, {"decision": decision}
                raise EnterpriseApiError(405, "METHOD_NOT_ALLOWED")
            if kind == "workflows" and action == "publish":
                if method != "POST":
                    raise EnterpriseApiError(405, "METHOD_NOT_ALLOWED")
                workflow = self._store.get(session.tenant_id, "workflows", record_id)
                self._require_record_access(session_id, session, "workflows", workflow, write=True)
                payload = self._body(environ)
                expected = payload.get("expected_revision")
                if isinstance(expected, bool) or not isinstance(expected, int):
                    raise EnterpriseApiError(400, "EXPECTED_REVISION_REQUIRED")
                record = self._store.publish_workflow(
                    session.tenant_id, record_id, payload, actor_id=session.user_id, expected_revision=expected
                )
                return 200, {"record": record}
            if action == "restore":
                if method != "POST":
                    raise EnterpriseApiError(405, "METHOD_NOT_ALLOWED")
                record = self._store.get(session.tenant_id, kind, record_id, include_deleted=True)
                self._require_record_access(session_id, session, kind, record, write=True)
                expected = self._body(environ).get("expected_revision")
                if isinstance(expected, bool) or not isinstance(expected, int):
                    raise EnterpriseApiError(400, "EXPECTED_REVISION_REQUIRED")
                restored = self._store.restore(
                    session.tenant_id, kind, record_id, actor_id=session.user_id, expected_revision=expected
                )
                return 200, {"record": restored}
            raise EnterpriseApiError(404, "ROUTE_NOT_FOUND")
        if len(parts) == 4:
            if method == "GET":
                record = self._store.get(session.tenant_id, kind, record_id)
                self._require_record_access(session_id, session, kind, record, write=False)
                return 200, {"record": record}
            if method == "PATCH":
                current = self._store.get(session.tenant_id, kind, record_id)
                self._require_record_access(session_id, session, kind, current, write=True)
                payload = self._body(environ)
                expected = payload.pop("expected_revision", None)
                if isinstance(expected, bool) or not isinstance(expected, int):
                    raise EnterpriseApiError(400, "EXPECTED_REVISION_REQUIRED")
                for scope_field in ("organization_id", "org_id", "project_id"):
                    if scope_field in payload and payload[scope_field] != current.get(scope_field):
                        raise EnterpriseApiError(403, "RECORD_SCOPE_IMMUTABLE")
                self._validate_kind_fields(kind, payload)
                record = self._store.update(
                    session.tenant_id, kind, record_id, payload, actor_id=session.user_id, expected_revision=expected
                )
                return 200, {"record": record}
            if method == "DELETE":
                current = self._store.get(session.tenant_id, kind, record_id)
                self._require_record_access(session_id, session, kind, current, write=True)
                expected = self._body_or_empty(environ).get("expected_revision")
                if isinstance(expected, bool) or not isinstance(expected, int):
                    raise EnterpriseApiError(400, "EXPECTED_REVISION_REQUIRED")
                record = self._store.delete(
                    session.tenant_id, kind, record_id, actor_id=session.user_id, expected_revision=expected
                )
                return 200, {"record": record}
            raise EnterpriseApiError(405, "METHOD_NOT_ALLOWED")
        raise EnterpriseApiError(404, "ROUTE_NOT_FOUND")

    @staticmethod
    def _session_id(environ: Mapping[str, object]) -> str:
        from http.cookies import SimpleCookie
        cookie = SimpleCookie()
        try:
            cookie.load(str(environ.get("HTTP_COOKIE", "") or ""))
        except Exception:
            cookie = SimpleCookie()
        morsel = cookie.get("cp_session")
        if morsel is None or not morsel.value:
            raise EnterpriseApiError(401, "SESSION_REQUIRED")
        return morsel.value

    def _session(self, environ: Mapping[str, object]):
        session_id = self._session_id(environ)
        try:
            session = self._lifecycle.get_session(session_id, now=_now())
        except (ProjectLifecycleError, SessionError) as exc:
            raise EnterpriseApiError(401, "SESSION_REQUIRED") from exc
        if session is None or not getattr(session, "tenant_id", None) or not getattr(session, "user_id", None):
            raise EnterpriseApiError(401, "SESSION_REQUIRED")
        return session

    def _organization_role(self, session: object, organization_id: str) -> str | None:
        if "global_admin" in frozenset(getattr(session, "roles", ())):
            return "owner"
        try:
            organization = self._store.get(session.tenant_id, "organizations", organization_id)
        except EnterpriseApiError:
            return None
        if organization.get("created_by_user_id") == session.user_id:
            return "owner"
        memberships = self._store.list(session.tenant_id, "memberships", limit=500)
        for membership in memberships:
            member_org = membership.get("organization_id") or membership.get("org_id")
            if not member_org and isinstance(membership.get("team_id"), str):
                try:
                    team = self._store.get(session.tenant_id, "teams", str(membership["team_id"]))
                    member_org = team.get("organization_id") or team.get("org_id")
                except EnterpriseApiError:
                    member_org = None
            if (
                str(member_org or "") == organization_id
                and str(membership.get("user_id") or "") == session.user_id
                and str(membership.get("status", "active")) == "active"
            ):
                role = str(membership.get("role") or "viewer")
                if role in {"owner", "admin", "project_manager", "approver", "field_worker", "member", "viewer"}:
                    return role
        return None

    def _scope_organization_id(self, kind: str, record: Mapping[str, object]) -> str | None:
        value = record.get("organization_id") or record.get("org_id")
        if isinstance(value, str) and value.strip():
            return value.strip()
        team_id = record.get("team_id")
        if isinstance(team_id, str) and team_id.strip():
            try:
                team = self._store.get(str(record.get("tenant_id") or ""), "teams", team_id)
            except EnterpriseApiError:
                return None
            value = team.get("organization_id") or team.get("org_id")
            return value.strip() if isinstance(value, str) and value.strip() else None
        if kind == "organizations":
            record_id = record.get("record_id")
            return record_id if isinstance(record_id, str) else None
        return None

    def _project_access(self, session_id: str, project_id: str, *, write: bool) -> bool:
        from .application.authorization import AuthorizationError, Permission
        try:
            self._lifecycle.authorize_project(
                session_id,
                project_id,
                Permission.PROJECT_WRITE if write else Permission.PROJECT_READ,
                now=_now(),
            )
            return True
        except (ProjectLifecycleError, SessionError, AuthorizationError):
            return False

    def _record_authorized(
        self, session_id: str, session: object, kind: str,
        record: Mapping[str, object], *, write: bool,
    ) -> bool:
        if "global_admin" in frozenset(getattr(session, "roles", ())):
            return True
        project_id = record.get("project_id")
        if isinstance(project_id, str) and project_id.strip():
            return self._project_access(session_id, project_id.strip(), write=write)
        organization_id = self._scope_organization_id(kind, record)
        if organization_id:
            role = self._organization_role(session, organization_id)
            if role is None:
                return False
            if not write:
                return True
            if role in {"owner", "admin"}:
                return True
            if role == "project_manager":
                return kind not in _ADMIN_KINDS
            if role == "approver":
                return kind == "approvals"
            if role == "field_worker":
                return kind in {"timesheets", "feedback", "communication"}
            if role == "member":
                return kind in {"documents", "communication", "feedback", "timesheets"}
            return False
        return record.get("created_by_user_id") == session.user_id

    def _project_admin_access(self, session_id: str, project_id: str) -> bool:
        from .application.authorization import AuthorizationError, Permission
        try:
            self._lifecycle.authorize_project(
                session_id,
                project_id,
                Permission.PROJECT_ADMIN,
                now=_now(),
            )
            return True
        except (ProjectLifecycleError, SessionError, AuthorizationError):
            return False

    def _authorize_new_record(
        self, session_id: str, session: object, kind: str, payload: Mapping[str, object]
    ) -> None:
        if "global_admin" in frozenset(getattr(session, "roles", ())):
            return
        project_id = payload.get("project_id")
        if kind == "memberships":
            scoped_ids = payload.get("scope_project_ids", [])
            if not isinstance(scoped_ids, list):
                raise EnterpriseApiError(400, "MEMBERSHIP_PROJECT_SCOPE_INVALID")
            for scoped_id in scoped_ids:
                if not isinstance(scoped_id, str) or not scoped_id.strip():
                    raise EnterpriseApiError(400, "MEMBERSHIP_PROJECT_SCOPE_INVALID")
                if not self._project_admin_access(session_id, scoped_id):
                    raise EnterpriseApiError(403, "PROJECT_SCOPE_GRANT_NOT_AUTHORIZED")
        if isinstance(project_id, str) and project_id.strip():
            if not self._project_access(session_id, project_id.strip(), write=True):
                raise EnterpriseApiError(403, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
            return
        organization_id = payload.get("organization_id") or payload.get("org_id")
        if organization_id is None and isinstance(payload.get("team_id"), str):
            team_id = str(payload["team_id"])
            try:
                team = self._store.get(session.tenant_id, "teams", team_id)
            except EnterpriseApiError:
                raise EnterpriseApiError(404, "ENTERPRISE_TEAM_NOT_FOUND") from None
            organization_id = team.get("organization_id") or team.get("org_id")
        if isinstance(organization_id, str) and organization_id.strip():
            role = self._organization_role(session, organization_id.strip())
            if role in {"owner", "admin"}:
                return
            if role == "project_manager" and kind not in _ADMIN_KINDS:
                return
            if role == "approver" and kind == "approvals":
                return
            if role == "field_worker" and kind in {"timesheets", "feedback", "communication"}:
                return
            if role == "member" and kind in {"documents", "communication", "feedback", "timesheets"}:
                return
            raise EnterpriseApiError(403, "ENTERPRISE_ORGANIZATION_ACCESS_DENIED")
        # No organization/project parent means the record belongs to the
        # authenticated user's personal Enterprise workspace.
        return

    def _require_record_access(
        self, session_id: str, session: object, kind: str,
        record: Mapping[str, object], *, write: bool,
    ) -> None:
        if not self._record_authorized(session_id, session, kind, record, write=write):
            raise EnterpriseApiError(403, "ENTERPRISE_RECORD_ACCESS_DENIED")

    @staticmethod
    def _validate_payload(kind: str, payload: Mapping[str, object]) -> None:
        tenant = payload.get("tenant_id")
        if tenant is not None:
            # Tenant is always derived from the session; the client may not
            # choose or override it.
            raise EnterpriseApiError(403, "TENANT_IS_CLIENT_CONTROLLED")
        for field in _REQUIRED_FIELDS.get(kind, ()):
            value = payload.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                raise EnterpriseApiError(400, f"{field.upper()}_REQUIRED")
        if kind == "memberships":
            if str(payload.get("role")) not in {
                "owner", "admin", "project_manager", "approver", "field_worker", "member", "viewer",
            }:
                raise EnterpriseApiError(400, "MEMBERSHIP_ROLE_INVALID")
            project_role = str(payload.get("project_role") or "viewer")
            if project_role not in {"viewer", "planner", "project_admin"}:
                raise EnterpriseApiError(400, "MEMBERSHIP_PROJECT_ROLE_INVALID")
            project_ids = payload.get("scope_project_ids", [])
            if (
                not isinstance(project_ids, list)
                or len(project_ids) > 500
                or any(not isinstance(item, str) or not item.strip() for item in project_ids)
                or len(set(project_ids)) != len(project_ids)
            ):
                raise EnterpriseApiError(400, "MEMBERSHIP_PROJECT_SCOPE_INVALID")
        email = payload.get("email")
        if isinstance(email, str) and not email.strip():
            # Forms submit untouched optional text fields as "". A blank email
            # means "not provided", not an invalid address.
            email = None
        if email is not None and (not isinstance(email, str) or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email)):
            raise EnterpriseApiError(400, "EMAIL_INVALID")
        EnterpriseWorkbenchHttpMiddleware._validate_kind_fields(kind, payload)

    @staticmethod
    def _validate_kind_fields(kind: str, payload: Mapping[str, object]) -> None:
        """Validate the fields that would corrupt a record if written.

        Called for both create and patch, so an edit cannot bypass a rule that
        creation enforces.
        """
        if kind == "risks":
            risk_type = str(payload.get("risk_type", "risk"))
            if risk_type not in {"risk", "issue"}:
                raise EnterpriseApiError(400, "RISK_TYPE_INVALID")
            severity = payload.get("severity")
            if severity is not None and str(severity) not in {"low", "medium", "high", "critical"}:
                raise EnterpriseApiError(400, "SEVERITY_INVALID")
        if kind == "timesheets":
            if "hours" in payload:
                hours = payload.get("hours")
                if isinstance(hours, bool) or not isinstance(hours, (int, float)) or not 0 < float(hours) <= 24:
                    raise EnterpriseApiError(400, "HOURS_INVALID")
            if "work_date" in payload:
                work_date = str(payload.get("work_date", ""))
                if not re.match(r"^\d{4}-\d{2}-\d{2}$", work_date):
                    raise EnterpriseApiError(400, "WORK_DATE_INVALID")
                try:
                    datetime.strptime(work_date, "%Y-%m-%d")
                except ValueError:
                    raise EnterpriseApiError(400, "WORK_DATE_INVALID") from None
        if kind == "forms" and "fields" in payload:
            fields = payload.get("fields")
            if not isinstance(fields, list) or not fields:
                raise EnterpriseApiError(400, "FORM_FIELDS_REQUIRED")
            if any(not isinstance(field, dict) or not str(field.get("name", "")).strip() for field in fields):
                raise EnterpriseApiError(400, "FORM_FIELD_INVALID")

    @staticmethod
    def _body(environ: Mapping[str, object]) -> dict[str, object]:
        import json as _json

        raw = _body_bytes(environ)
        if not raw:
            return {}
        try:
            payload = _json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, _json.JSONDecodeError) as exc:
            raise EnterpriseApiError(400, "INVALID_JSON") from exc
        if not isinstance(payload, dict):
            raise EnterpriseApiError(400, "INVALID_JSON")
        return payload

    @staticmethod
    def _body_or_empty(environ: Mapping[str, object]) -> dict[str, object]:
        try:
            return EnterpriseWorkbenchHttpMiddleware._body(environ)
        except EnterpriseApiError:
            return {}


def _body_bytes(environ: Mapping[str, object]) -> bytes:
    try:
        length = int(str(environ.get("CONTENT_LENGTH", "") or "0"))
    except ValueError:
        return b""
    if length <= 0 or length > 1_048_576:
        return b""
    stream = environ.get("wsgi.input")
    raw = stream.read(length) if hasattr(stream, "read") else b""
    return raw or b""


def _header(environ: Mapping[str, object], name: str) -> str | None:
    key = "HTTP_" + name.upper().replace("-", "_")
    value = str(environ.get(key, "") or "").strip()
    return value or None


def _one(query: Mapping[str, list[str]], key: str) -> str | None:
    values = query.get(key) or []
    if len(values) != 1:
        return None
    value = values[0].strip()
    return value or None
