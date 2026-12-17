"""Append-only persistence for coaching sessions, in both supported dialects.

The roadmap gives ``start_training_session`` a narrow permission about state: "session progress
*may* be persisted separately" while the reference projects themselves stay read-only. That
sentence decides the shape of this module. There is no UPDATE and no DELETE here. A coaching
session is a journal of whole-versioned records -- version 1 is the plan the pre-flight approved,
each later version is what the learner did -- so "where did I get to" is answered by reading the
newest version rather than by trusting a mutable row, and an abandoned or completed session
remains legible afterwards.

Two rules make the journal trustworthy rather than merely appendable:

*Revision discipline.* Every append names the version it believes is current
(``expected_version``). A stale writer gets ``AI_COACHING_SESSION_STALE_REVISION`` instead of
silently overtwriting a newer one, which is what lets two surfaces (the assistant and a learner's
own client) work against the same session without losing an entry.

*Idempotent replay.* Every append carries an ``idempotency_key``. The same key with the same
request digest replays the stored record; the same key with a different digest is refused with
``AI_COACHING_SESSION_REQUEST_CONFLICT``. A retried tool call therefore cannot produce a second
"lesson completed" entry, and cannot quietly become a different entry either.

The SQLite store creates its own relation because unit tests and the preview deployment own an
ephemeral database; the PostgreSQL store does not, because a deployed schema arrives through
``deployment/migrations.py`` step 54 and startup health must be able to prove the relation exists
rather than discover it on first write.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Mapping, Protocol

SESSION_CONTRACT = "cubi-coaching-session.v1"

#: A session is started, worked through, and then either finished or set aside. Nothing else.
SESSION_STATUSES = ("active", "completed", "stopped")

#: What each appended version says it added, so a reader can follow the journal without
#: re-deriving it from the payload.
ENTRY_KINDS = ("started", "lesson_completed", "status_changed", "note")

#: A session journal is a coaching artifact, not a document store; these limits are what the
#: largest approved playbook can produce with room to spare.
MAX_PLAN_LESSONS = 64
MAX_HISTORY_ENTRIES = 256
DEFAULT_LIST_LIMIT = 50
LIST_LIMIT_MAX = 200

#: The readiness vocabulary the session carries forward from the pre-flight report.
CARRIED_READINESS = ("READY", "READY_WITH_WARNINGS", "BLOCKED")


class CoachingSessionError(ValueError):
    """A session record that cannot be written, replayed or trusted as current."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class CoachingSessionRecord:
    """One whole version of one coaching session."""

    session_id: str
    session_version: int
    tenant_id: str
    actor_user_id: str
    project_code: str
    playbook_version: str
    skill_level: str
    status: str
    readiness: str
    readiness_digest: str
    plan: tuple[str, ...]
    completed: tuple[str, ...]
    entry: Mapping[str, object]
    idempotency_key: str
    recorded_at: datetime
    contract_version: str = SESSION_CONTRACT

    def identity(self) -> dict[str, object]:
        """The fields a replay must reproduce exactly; the timestamp is not one of them.

        ``recorded_at`` legitimately differs when a retried request is served from the journal, so
        including it here would turn an idempotent retry into a conflict.
        """

        return {
            "contract_version": self.contract_version,
            "session_id": self.session_id,
            "session_version": self.session_version,
            "tenant_id": self.tenant_id,
            "actor_user_id": self.actor_user_id,
            "project_code": self.project_code,
            "playbook_version": self.playbook_version,
            "skill_level": self.skill_level,
            "status": self.status,
            "readiness": self.readiness,
            "readiness_digest": self.readiness_digest,
            "plan": list(self.plan),
            "completed": list(self.completed),
            "entry": dict(self.entry),
        }

    def request_digest(self) -> str:
        return hashlib.sha256(
            json.dumps(
                self.identity(), ensure_ascii=False, sort_keys=True, default=str
            ).encode("utf-8")
        ).hexdigest()

    def as_dict(self) -> dict[str, object]:
        return {**self.identity(), "idempotency_key": self.idempotency_key,
                "recorded_at": self.recorded_at.isoformat()}

    def validate(self) -> None:
        for name in (
            "session_id",
            "tenant_id",
            "actor_user_id",
            "project_code",
            "playbook_version",
            "skill_level",
            "idempotency_key",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise CoachingSessionError(f"AI_COACHING_SESSION_{name.upper()}_REQUIRED")
        if (
            isinstance(self.session_version, bool)
            or not isinstance(self.session_version, int)
            or self.session_version < 1
        ):
            raise CoachingSessionError("AI_COACHING_SESSION_VERSION_INVALID")
        if self.session_version > MAX_HISTORY_ENTRIES:
            raise CoachingSessionError("AI_COACHING_SESSION_HISTORY_LIMIT")
        if self.contract_version != SESSION_CONTRACT:
            raise CoachingSessionError("AI_COACHING_SESSION_CONTRACT_UNSUPPORTED")
        if self.status not in SESSION_STATUSES:
            raise CoachingSessionError("AI_COACHING_SESSION_STATUS_UNSUPPORTED")
        if self.readiness not in CARRIED_READINESS:
            raise CoachingSessionError("AI_COACHING_SESSION_READINESS_UNSUPPORTED")
        if not self.readiness_digest or len(self.readiness_digest) < 16:
            raise CoachingSessionError("AI_COACHING_SESSION_READINESS_DIGEST_REQUIRED")
        if not isinstance(self.plan, tuple) or not self.plan:
            raise CoachingSessionError("AI_COACHING_SESSION_PLAN_REQUIRED")
        if len(self.plan) > MAX_PLAN_LESSONS:
            raise CoachingSessionError("AI_COACHING_SESSION_PLAN_TOO_LARGE")
        if len(set(self.plan)) != len(self.plan):
            raise CoachingSessionError("AI_COACHING_SESSION_PLAN_DUPLICATED")
        if not isinstance(self.completed, tuple):
            raise CoachingSessionError("AI_COACHING_SESSION_COMPLETED_INVALID")
        outside = sorted(set(self.completed) - set(self.plan))
        if outside:
            raise CoachingSessionError(
                "AI_COACHING_SESSION_COMPLETED_OUTSIDE_PLAN",
                f"Completed lesson(s) not in the frozen plan: {', '.join(outside)}.",
            )
        if not isinstance(self.entry, Mapping) or not self.entry.get("kind"):
            raise CoachingSessionError("AI_COACHING_SESSION_ENTRY_REQUIRED")
        if self.entry["kind"] not in ENTRY_KINDS:
            raise CoachingSessionError("AI_COACHING_SESSION_ENTRY_KIND_UNSUPPORTED")
        if not isinstance(self.recorded_at, datetime):
            raise CoachingSessionError("AI_COACHING_SESSION_RECORDED_AT_INVALID")
        if self.session_version == 1 and self.entry["kind"] != "started":
            raise CoachingSessionError("AI_COACHING_SESSION_FIRST_ENTRY_NOT_START")
        if self.session_version > 1 and self.entry["kind"] == "started":
            raise CoachingSessionError("AI_COACHING_SESSION_ALREADY_STARTED")


class CoachingSessionStore(Protocol):
    """The register contract: append a version, read the newest, read the journal."""

    def append(
        self, record: CoachingSessionRecord, *, expected_version: int | None = None
    ) -> CoachingSessionRecord: ...

    def get_current(
        self,
        *,
        tenant_id: str,
        session_id: str,
        actor_user_id: str | None = None,
    ) -> CoachingSessionRecord | None: ...

    def history(
        self, *, tenant_id: str, session_id: str, actor_user_id: str | None = None
    ) -> tuple[CoachingSessionRecord, ...]: ...

    def list_sessions(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        project_code: str | None = None,
        status: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[CoachingSessionRecord, ...]: ...


_SCHEMA = """CREATE TABLE IF NOT EXISTS ai_coaching_session_records (
    tenant_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    session_version INTEGER NOT NULL,
    actor_user_id TEXT NOT NULL,
    project_code TEXT NOT NULL,
    playbook_version TEXT NOT NULL,
    skill_level TEXT NOT NULL,
    status TEXT NOT NULL,
    readiness TEXT NOT NULL,
    readiness_digest TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (tenant_id, session_id, session_version)
)"""

_INDEXES: tuple[str, ...] = (
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_ai_coaching_session_idempotency "
    "ON ai_coaching_session_records (tenant_id, idempotency_key)",
    "CREATE INDEX IF NOT EXISTS ix_ai_coaching_session_actor "
    "ON ai_coaching_session_records (tenant_id, actor_user_id, project_code, status)",
    "CREATE INDEX IF NOT EXISTS ix_ai_coaching_session_recent "
    "ON ai_coaching_session_records (tenant_id, session_id, session_version DESC)",
)

#: The same DDL serves both dialects: TEXT and INTEGER exist in SQLite and PostgreSQL, and the
#: journal needs no dialect-specific type to hold a versioned record.
_PG_SCHEMA: tuple[str, ...] = (_SCHEMA, *_INDEXES)


def _encode(record: CoachingSessionRecord) -> str:
    return json.dumps(
        record.as_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _decode(payload: object) -> CoachingSessionRecord:
    try:
        raw = json.loads(str(payload))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise CoachingSessionError("INVALID_STORED_AI_COACHING_SESSION") from exc
    if not isinstance(raw, dict):
        raise CoachingSessionError("INVALID_STORED_AI_COACHING_SESSION")
    try:
        return CoachingSessionRecord(
            session_id=str(raw["session_id"]),
            session_version=int(raw["session_version"]),
            tenant_id=str(raw["tenant_id"]),
            actor_user_id=str(raw["actor_user_id"]),
            project_code=str(raw["project_code"]),
            playbook_version=str(raw["playbook_version"]),
            skill_level=str(raw["skill_level"]),
            status=str(raw["status"]),
            readiness=str(raw["readiness"]),
            readiness_digest=str(raw["readiness_digest"]),
            plan=tuple(str(item) for item in raw["plan"]),
            completed=tuple(str(item) for item in raw["completed"]),
            entry=dict(raw["entry"]),
            idempotency_key=str(raw["idempotency_key"]),
            recorded_at=datetime.fromisoformat(str(raw["recorded_at"])),
            contract_version=str(raw["contract_version"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise CoachingSessionError("INVALID_STORED_AI_COACHING_SESSION") from exc


class _StoreBase:
    """Shared journal logic; the dialect is only placeholders and DDL."""

    placeholder = "?"
    statements: tuple[str, ...] = (_SCHEMA, *_INDEXES)

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        for statement in self.statements:
            self.connection.execute(statement)

    def current_version(
        self, *, tenant_id: str, session_id: str, actor_user_id: str | None = None
    ) -> int:
        if not tenant_id or not session_id:
            raise CoachingSessionError("AI_COACHING_SESSION_SCOPE_REQUIRED")
        p = self.placeholder
        clause = ""
        params: list[object] = [tenant_id, session_id]
        if actor_user_id:
            clause = f" AND actor_user_id = {p}"
            params.append(actor_user_id)
        row = self.connection.execute(
            "SELECT MAX(session_version) FROM ai_coaching_session_records "
            f"WHERE tenant_id = {p} AND session_id = {p}{clause}",
            tuple(params),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    def append(
        self, record: CoachingSessionRecord, *, expected_version: int | None = None
    ) -> CoachingSessionRecord:
        """Write one version, or replay it. Never rewrites a version already stored."""

        if not isinstance(record, CoachingSessionRecord):
            raise CoachingSessionError("AI_COACHING_SESSION_RECORD_REQUIRED")
        record.validate()
        p = self.placeholder
        payload = _encode(record)

        existing = self.connection.execute(
            "SELECT payload_json, request_digest FROM ai_coaching_session_records "
            f"WHERE tenant_id = {p} AND idempotency_key = {p}",
            (record.tenant_id, record.idempotency_key),
        ).fetchone()
        if existing is not None:
            stored = _decode(existing[0])
            if str(existing[1]) != record.request_digest():
                raise CoachingSessionError(
                    "AI_COACHING_SESSION_REQUEST_CONFLICT",
                    "That idempotency key already produced a different session entry.",
                )
            return stored

        if expected_version is not None and expected_version != record.session_version - 1:
            raise CoachingSessionError(
                "AI_COACHING_SESSION_EXPECTED_VERSION_MISMATCH",
                f"Append claims the session is at version {expected_version}; this record is "
                f"version {record.session_version}.",
            )
        highest = self.current_version(
            tenant_id=record.tenant_id,
            session_id=record.session_id,
            actor_user_id=record.actor_user_id,
        )
        if record.session_version != highest + 1:
            raise CoachingSessionError(
                "AI_COACHING_SESSION_STALE_REVISION",
                f"The newest stored version of this session is {highest}; a version "
                f"{record.session_version} append is stale or out of order.",
            )

        self.connection.execute(
            "INSERT INTO ai_coaching_session_records "
            "(tenant_id, session_id, session_version, actor_user_id, project_code, "
            "playbook_version, skill_level, status, readiness, readiness_digest, "
            "idempotency_key, request_digest, recorded_at, payload_json) "
            f"VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p}) "
            "ON CONFLICT (tenant_id, session_id, session_version) DO NOTHING",
            (
                record.tenant_id,
                record.session_id,
                record.session_version,
                record.actor_user_id,
                record.project_code,
                record.playbook_version,
                record.skill_level,
                record.status,
                record.readiness,
                record.readiness_digest,
                record.idempotency_key,
                record.request_digest(),
                record.recorded_at.isoformat(),
                payload,
            ),
        )
        row = self.connection.execute(
            "SELECT payload_json FROM ai_coaching_session_records "
            f"WHERE tenant_id = {p} AND session_id = {p} AND session_version = {p}",
            (record.tenant_id, record.session_id, record.session_version),
        ).fetchone()
        if row is None:
            raise CoachingSessionError("AI_COACHING_SESSION_APPEND_NOT_PERSISTED")
        if str(row[0]) != payload:
            raise CoachingSessionError("AI_COACHING_SESSION_VERSION_CONFLICT")
        return record

    def get_current(
        self,
        *,
        tenant_id: str,
        session_id: str,
        actor_user_id: str | None = None,
    ) -> CoachingSessionRecord | None:
        if not tenant_id or not session_id:
            raise CoachingSessionError("AI_COACHING_SESSION_SCOPE_REQUIRED")
        p = self.placeholder
        clause = ""
        params: list[object] = [tenant_id, session_id]
        if actor_user_id:
            clause = f" AND actor_user_id = {p}"
            params.append(actor_user_id)
        rows = self.connection.execute(
            "SELECT payload_json FROM ai_coaching_session_records "
            f"WHERE tenant_id = {p} AND session_id = {p}{clause} "
            "ORDER BY session_version DESC LIMIT 1",
            tuple(params),
        ).fetchall()
        return _decode(rows[0][0]) if rows else None

    def history(
        self, *, tenant_id: str, session_id: str, actor_user_id: str | None = None
    ) -> tuple[CoachingSessionRecord, ...]:
        if not tenant_id or not session_id:
            raise CoachingSessionError("AI_COACHING_SESSION_SCOPE_REQUIRED")
        p = self.placeholder
        clause = ""
        params: list[object] = [tenant_id, session_id]
        if actor_user_id:
            clause = f" AND actor_user_id = {p}"
            params.append(actor_user_id)
        rows = self.connection.execute(
            "SELECT payload_json FROM ai_coaching_session_records "
            f"WHERE tenant_id = {p} AND session_id = {p}{clause} "
            "ORDER BY session_version ASC",
            tuple(params),
        ).fetchall()
        return tuple(_decode(row[0]) for row in rows)

    def list_sessions(
        self,
        *,
        tenant_id: str,
        actor_user_id: str,
        project_code: str | None = None,
        status: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[CoachingSessionRecord, ...]:
        """The newest version of each of this actor's sessions, most recently written first."""

        if not tenant_id or not actor_user_id:
            raise CoachingSessionError("AI_COACHING_SESSION_SCOPE_REQUIRED")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= LIST_LIMIT_MAX:
            raise CoachingSessionError("AI_COACHING_SESSION_LIMIT_INVALID")
        p = self.placeholder
        predicates = [f"tenant_id = {p}", f"actor_user_id = {p}"]
        params: list[object] = [tenant_id, actor_user_id]
        if project_code:
            predicates.append(f"project_code = {p}")
            params.append(project_code)
        if status:
            if status not in SESSION_STATUSES:
                raise CoachingSessionError("AI_COACHING_SESSION_STATUS_UNSUPPORTED")
            predicates.append(f"status = {p}")
            params.append(status)
        rows = self.connection.execute(
            "SELECT payload_json FROM ai_coaching_session_records s "
            "WHERE " + " AND ".join(predicates) + f" AND session_version = ("
            "SELECT MAX(session_version) FROM ai_coaching_session_records n "
            "WHERE n.tenant_id = s.tenant_id AND n.session_id = s.session_id"
            f" AND n.actor_user_id = {p}) "
            "ORDER BY recorded_at DESC, session_id DESC LIMIT " + str(int(limit)),
            tuple(params) + (actor_user_id,),
        ).fetchall()
        return tuple(_decode(row[0]) for row in rows)


class SQLiteCoachingSessionStore(_StoreBase):
    """SQLite journal; the caller owns the transaction, the store owns no commit."""

    placeholder = "?"

    def __init__(self, connection: sqlite3.Connection) -> None:
        super().__init__(connection)
        self.initialize()


class PostgresCoachingSessionStore(_StoreBase):
    """PostgreSQL journal.

    ``initialize()`` is available for the migration step and tests, and is deliberately not
    called from ``__init__``: a deployed database must already carry this relation, and a store
    that quietly created it at composition time would make the health check unable to tell a
    migrated database from an un-migrated one.
    """

    placeholder = "%s"
    statements = _PG_SCHEMA

    def __init__(self, connection: object) -> None:
        super().__init__(connection)


def session_readiness_digest(report_payload: Mapping[str, object]) -> str:
    """Digest the pre-flight answer a session was started against.

    The session carries this instead of a copy of the report, so a later read can prove which
    readiness facts the plan was approved on without re-running the pre-flight and quietly
    re-deciding them.
    """

    if not isinstance(report_payload, Mapping) or not report_payload:
        raise CoachingSessionError("AI_COACHING_SESSION_READINESS_REPORT_REQUIRED")
    return hashlib.sha256(
        json.dumps(
            report_payload, ensure_ascii=False, sort_keys=True, default=str
        ).encode("utf-8")
    ).hexdigest()


__all__ = [
    "CARRIED_READINESS",
    "DEFAULT_LIST_LIMIT",
    "ENTRY_KINDS",
    "LIST_LIMIT_MAX",
    "MAX_HISTORY_ENTRIES",
    "MAX_PLAN_LESSONS",
    "PostgresCoachingSessionStore",
    "SQLiteCoachingSessionStore",
    "CoachingSessionError",
    "CoachingSessionRecord",
    "CoachingSessionStore",
    "SESSION_CONTRACT",
    "SESSION_STATUSES",
    "session_readiness_digest",
]
