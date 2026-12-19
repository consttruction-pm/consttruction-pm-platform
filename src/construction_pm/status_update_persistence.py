"""Where a status update survives its request (PCT-001).

:mod:`construction_pm.status_update` decides what a reviewer may do; this module keeps the
answer. Three relations, because Ch.11 prints three kinds of durable fact:

* the submitted update itself — "project managers can require that updates made to activities
  must be approved before they are applied" (printed "Page 6 of 31"), i.e. the proposed Old/New
  pairs and the workflow state, which outlive the request that recorded them;
* the review rows, because the Reviewers card (printed "Page 170 of 187") reports "the reviewers
  who are required to take action on the status update, and the reviewers who have already
  approved the status update" — a per-reviewer history, not one field on the update;
* the discussion entries, because the thread "is saved with the status update" and the same
  chapter's procedure posts to it ("…then click Post", printed "Page 8 of 31").

Like the top-down register (TOOLS-006), the deployed half is pinned to a migration step —
step 66 here — because a Vercel/Neon deployment runs no boot DDL: without that step the window
lists nothing and every Approve answers that the update was never submitted.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Mapping, Sequence

from .backend_p0.models import BackendScope
from .status_update import (
    DiscussionEntry,
    StatusFieldChange,
    StatusReview,
    StatusUpdate,
    STATUS_UPDATE_CONTRACT_VERSION,
)

STATUS_UPDATE_TABLES = (
    "status_update_record",
    "status_update_review",
    "status_update_discussion",
)

RECORD_COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "project_id",
    "update_id",
    "activity_id",
    "activity_name",
    "wbs_id",
    "resource_id",
    "submitted_user",
    "submitted_at",
    "state",
    "approval_rule",
    "reviewer_ids_json",
    "required_reviewer_ids_json",
    "changes_json",
    "hold_reason",
    "rejection_comments",
    "notify_submitter",
    "held_at",
    "rejected_at",
    "applied_at",
    "overridden_at",
    "applied_revision",
    "contract_version",
)

REVIEW_COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "project_id",
    "review_id",
    "update_id",
    "reviewer_id",
    "action",
    "acted_at",
    "detail_json",
    "contract_version",
)

DISCUSSION_COLUMNS: tuple[str, ...] = (
    "tenant_id",
    "project_id",
    "update_id",
    "entry_id",
    "author",
    "body",
    "posted_at",
    "contract_version",
)


class StatusUpdatePersistenceError(ValueError):
    """A row the register cannot accept or cannot read back."""

    def __init__(self, code: str, detail: Mapping[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": dict(self.detail)}


# --------------------------------------------------------------------------- DDL


_RECORD_DDL = """CREATE TABLE IF NOT EXISTS status_update_record (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    update_id TEXT NOT NULL,
    activity_id TEXT NOT NULL,
    activity_name TEXT NOT NULL,
    wbs_id TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    submitted_user TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    state TEXT NOT NULL,
    approval_rule TEXT NOT NULL,
    reviewer_ids_json TEXT NOT NULL,
    required_reviewer_ids_json TEXT NOT NULL,
    changes_json TEXT NOT NULL,
    hold_reason TEXT NOT NULL,
    rejection_comments TEXT NOT NULL,
    notify_submitter TEXT NOT NULL,
    held_at TEXT NOT NULL,
    rejected_at TEXT NOT NULL,
    applied_at TEXT NOT NULL,
    overridden_at TEXT NOT NULL,
    applied_revision BIGINT,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, update_id)
)"""

# The review row is keyed by a digest of (update, reviewer, action, instant) rather than a
# sequence: two different Hold actions a second apart are two rows, and the same action
# replayed by a retried request lands on one row. That is the idempotency the window needs
# when a card is clicked twice, and it is the same shape the change-claim register chose.
_REVIEW_DDL = """CREATE TABLE IF NOT EXISTS status_update_review (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    review_id TEXT NOT NULL,
    update_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    action TEXT NOT NULL,
    acted_at TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, review_id)
)"""

_DISCUSSION_DDL = """CREATE TABLE IF NOT EXISTS status_update_discussion (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    update_id TEXT NOT NULL,
    entry_id TEXT NOT NULL,
    author TEXT NOT NULL,
    body TEXT NOT NULL,
    posted_at TEXT NOT NULL,
    contract_version TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, update_id, entry_id)
)"""

_RECORD_SELECT = "SELECT " + ", ".join(RECORD_COLUMNS) + " FROM status_update_record WHERE "
_REVIEW_SELECT = "SELECT " + ", ".join(REVIEW_COLUMNS) + " FROM status_update_review WHERE "
_DISCUSSION_SELECT = (
    "SELECT " + ", ".join(DISCUSSION_COLUMNS) + " FROM status_update_discussion WHERE "
)


def _insert_sql(table: str, columns: Sequence[str], placeholder: str, updates: Sequence[str]) -> str:
    key = (
        "tenant_id, project_id, update_id, entry_id"
        if table.endswith("discussion")
        else "tenant_id, project_id, update_id"
        if table.endswith("record")
        else "tenant_id, project_id, review_id"
    )
    set_clause = ", ".join(f"{column}=excluded.{column}" for column in updates)
    return (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
        f"({', '.join([placeholder] * len(columns))}) "
        f"ON CONFLICT({key}) DO UPDATE SET {set_clause}"
    )


# --------------------------------------------------------------------------- row codecs


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes"}


def _dump(values: Iterable[Any]) -> str:
    return json.dumps([str(value) for value in values], ensure_ascii=False)


def _load_list(raw: Any) -> tuple[str, ...]:
    if raw in (None, ""):
        return ()
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise StatusUpdatePersistenceError("INVALID_JSON_LIST") from exc
    if not isinstance(data, list):
        raise StatusUpdatePersistenceError("INVALID_JSON_LIST")
    return tuple(str(item) for item in data)


def _dump_changes(changes: Sequence[StatusFieldChange]) -> str:
    return json.dumps(
        [
            {
                "field": change.field,
                "old": change.old,
                "new": change.new,
                "override": change.override,
                "rejection_reason": change.rejection_reason,
            }
            for change in changes
        ],
        ensure_ascii=False,
    )


def _load_changes(raw: Any) -> tuple[StatusFieldChange, ...]:
    try:
        rows = json.loads(raw or "[]")
    except (TypeError, ValueError) as exc:
        raise StatusUpdatePersistenceError("INVALID_CHANGE_SET") from exc
    if not isinstance(rows, list) or not rows:
        raise StatusUpdatePersistenceError("INVALID_CHANGE_SET")
    out: list[StatusFieldChange] = []
    for row in rows:
        if not isinstance(row, Mapping):
            raise StatusUpdatePersistenceError("INVALID_CHANGE_SET")
        out.append(
            StatusFieldChange(
                field=str(row.get("field") or ""),
                old=None if row.get("old") is None else str(row.get("old")),
                new=None if row.get("new") is None else str(row.get("new")),
                override=None if row.get("override") is None else str(row.get("override")),
                rejection_reason=_text(row.get("rejection_reason")),
            )
        )
    return tuple(out)


def _review_id(review: StatusReview) -> str:
    digest = hashlib.sha1(
        "|".join(
            (review.update_id, review.reviewer_id, review.action, review.acted_at)
        ).encode("utf-8")
    ).hexdigest()
    return "SUR-" + digest[:20]


def _record_values(update: StatusUpdate) -> tuple[Any, ...]:
    return (
        update.tenant_id,
        update.project_id,
        update.update_id,
        update.activity_id,
        update.activity_name,
        update.wbs_id,
        update.resource_id,
        update.submitted_user,
        update.submitted_at,
        update.state,
        update.approval_rule,
        _dump(update.reviewer_ids),
        _dump(update.required_reviewer_ids),
        _dump_changes(update.changes),
        update.hold_reason,
        update.rejection_comments,
        "true" if update.notify_submitter else "false",
        update.held_at,
        update.rejected_at,
        update.applied_at,
        update.overridden_at,
        update.applied_revision,
        update.contract_version,
    )


def _record_from_row(row: Sequence[Any]) -> StatusUpdate:
    return StatusUpdate(
        scope=BackendScope(str(row[0]), str(row[1]), 0),
        update_id=str(row[2]),
        activity_id=str(row[3]),
        activity_name=str(row[4]),
        wbs_id=str(row[5]),
        resource_id=str(row[6]),
        submitted_user=str(row[7]),
        submitted_at=str(row[8]),
        state=str(row[9]),
        reviewer_ids=_load_list(row[11]),
        required_reviewer_ids=_load_list(row[12]),
        approval_rule=str(row[10]),
        changes=_load_changes(row[13]),
        hold_reason=str(row[14]),
        rejection_comments=str(row[15]),
        notify_submitter=_bool(row[16]),
        held_at=str(row[17]),
        rejected_at=str(row[18]),
        applied_at=str(row[19]),
        overridden_at=str(row[20]),
        applied_revision=None if row[21] is None else int(row[21]),
        contract_version=str(row[22]),
    )


def _review_from_row(row: Sequence[Any]) -> StatusReview:
    try:
        detail = json.loads(row[7] or "{}")
    except (TypeError, ValueError) as exc:
        raise StatusUpdatePersistenceError("INVALID_REVIEW_DETAIL") from exc
    return StatusReview(
        scope=BackendScope(str(row[0]), str(row[1]), 0),
        update_id=str(row[3]),
        reviewer_id=str(row[4]),
        action=str(row[5]),
        acted_at=str(row[6]),
        detail=detail if isinstance(detail, Mapping) else {},
    )


def _discussion_from_row(row: Sequence[Any]) -> DiscussionEntry:
    return DiscussionEntry(
        scope=BackendScope(str(row[0]), str(row[1]), 0),
        update_id=str(row[2]),
        entry_id=str(row[3]),
        author=str(row[4]),
        body=str(row[5]),
        posted_at=str(row[6]),
    )


# --------------------------------------------------------------------------- in memory


class InMemoryStatusUpdateRegister:
    """The register for a runtime with no database: the same decisions, kept in dictionaries."""

    def __init__(self) -> None:
        self._updates: dict[tuple[str, str, str], StatusUpdate] = {}
        self._reviews: dict[tuple[str, str, str], StatusReview] = {}
        self._threads: dict[tuple[str, str, str, str], DiscussionEntry] = {}

    def updates(self, tenant_id: str, project_id: str) -> list[StatusUpdate]:
        rows = [
            update
            for (tenant, project, _), update in self._updates.items()
            if tenant == tenant_id and project == project_id
        ]
        return sorted(rows, key=lambda item: (item.submitted_at, item.update_id))

    def get_update(self, tenant_id: str, project_id: str, update_id: str) -> StatusUpdate | None:
        return self._updates.get((tenant_id, project_id, update_id))

    def save_update(self, update: StatusUpdate) -> StatusUpdate:
        update.validate()
        self._updates[(update.tenant_id, update.project_id, update.update_id)] = update
        return update

    def reviews(self, tenant_id: str, project_id: str, update_id: str) -> list[StatusReview]:
        rows = [
            review
            for (tenant, project, _), review in self._reviews.items()
            if tenant == tenant_id and project == project_id and review.update_id == update_id
        ]
        return sorted(rows, key=lambda item: (item.acted_at, item.reviewer_id, item.action))

    def save_review(self, review: StatusReview) -> StatusReview:
        review.validate()
        ident = _review_id(review)
        self._reviews[(review.tenant_id, review.project_id, ident)] = review
        return review

    def discussions(self, tenant_id: str, project_id: str, update_id: str) -> list[DiscussionEntry]:
        rows = [
            entry
            for (tenant, project, ident, _), entry in self._threads.items()
            if tenant == tenant_id and project == project_id and ident == update_id
        ]
        return sorted(rows, key=lambda item: (item.posted_at, item.entry_id))

    def save_discussion(self, entry: DiscussionEntry) -> DiscussionEntry:
        entry.validate()
        self._threads[(entry.tenant_id, entry.project_id, entry.update_id, entry.entry_id)] = entry
        return entry


# --------------------------------------------------------------------------- SQLite


class SQLiteStatusUpdateRegister:
    """The register over one SQLite connection (preview runtime, tests, stdio connector)."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection
        self.connection.execute(_RECORD_DDL)
        self.connection.execute(_REVIEW_DDL)
        self.connection.execute(_DISCUSSION_DDL)

    def updates(self, tenant_id: str, project_id: str) -> list[StatusUpdate]:
        rows = self.connection.execute(
            _RECORD_SELECT + "tenant_id=? AND project_id=? ORDER BY submitted_at, update_id",
            (tenant_id, project_id),
        ).fetchall()
        return [_record_from_row(row) for row in rows]

    def get_update(self, tenant_id: str, project_id: str, update_id: str) -> StatusUpdate | None:
        row = self.connection.execute(
            _RECORD_SELECT + "tenant_id=? AND project_id=? AND update_id=?",
            (tenant_id, project_id, update_id),
        ).fetchone()
        return None if row is None else _record_from_row(row)

    def save_update(self, update: StatusUpdate) -> StatusUpdate:
        update.validate()
        self.connection.execute(
            _insert_sql(
                "status_update_record",
                RECORD_COLUMNS,
                "?",
                RECORD_COLUMNS[3:],
            ),
            _record_values(update),
        )
        return update

    def reviews(self, tenant_id: str, project_id: str, update_id: str) -> list[StatusReview]:
        rows = self.connection.execute(
            _REVIEW_SELECT
            + "tenant_id=? AND project_id=? AND update_id=? ORDER BY acted_at, review_id",
            (tenant_id, project_id, update_id),
        ).fetchall()
        return [_review_from_row(row) for row in rows]

    def save_review(self, review: StatusReview) -> StatusReview:
        review.validate()
        self.connection.execute(
            _insert_sql("status_update_review", REVIEW_COLUMNS, "?", ("detail_json",)),
            (
                review.tenant_id,
                review.project_id,
                _review_id(review),
                review.update_id,
                review.reviewer_id,
                review.action,
                review.acted_at,
                json.dumps(dict(review.detail), ensure_ascii=False, default=str),
                STATUS_UPDATE_CONTRACT_VERSION,
            ),
        )
        return review

    def discussions(self, tenant_id: str, project_id: str, update_id: str) -> list[DiscussionEntry]:
        rows = self.connection.execute(
            _DISCUSSION_SELECT
            + "tenant_id=? AND project_id=? AND update_id=? ORDER BY posted_at, entry_id",
            (tenant_id, project_id, update_id),
        ).fetchall()
        return [_discussion_from_row(row) for row in rows]

    def save_discussion(self, entry: DiscussionEntry) -> DiscussionEntry:
        entry.validate()
        self.connection.execute(
            _insert_sql(
                "status_update_discussion", DISCUSSION_COLUMNS, "?", ("author", "body", "posted_at")
            ),
            (
                entry.tenant_id,
                entry.project_id,
                entry.update_id,
                entry.entry_id,
                entry.author,
                entry.body,
                entry.posted_at,
                STATUS_UPDATE_CONTRACT_VERSION,
            ),
        )
        return entry


# --------------------------------------------------------------------------- Postgres


class PostgresStatusUpdateRegister:
    """The same three relations on a deployed Postgres database.

    ``__init__`` holds only the connection: on the production runtime that object is the
    request-scoped proxy, so issuing DDL while the WSGI app is still being composed raises
    ``REQUEST_CONNECTION_MISSING`` and takes every route down. Migration step 66 calls
    :meth:`initialize`. The DDL text is shared with SQLite — TEXT and BIGINT are valid in both —
    so the deployed and preview tables cannot drift into two dialects.
    """

    _SCHEMA_LOCK = "cubi-status-update-schema-v1"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        # Two instances booting against an empty schema can both reach CREATE TABLE IF NOT
        # EXISTS and one receives a duplicate-object error, so the cold start is serialized.
        self.connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (self._SCHEMA_LOCK,)
        )
        self.connection.execute(_RECORD_DDL)
        self.connection.execute(_REVIEW_DDL)
        self.connection.execute(_DISCUSSION_DDL)

    def updates(self, tenant_id: str, project_id: str) -> list[StatusUpdate]:
        rows = self.connection.execute(
            _RECORD_SELECT + "tenant_id=%s AND project_id=%s ORDER BY submitted_at, update_id",
            (tenant_id, project_id),
        ).fetchall()
        return [_record_from_row(row) for row in rows]

    def get_update(self, tenant_id: str, project_id: str, update_id: str) -> StatusUpdate | None:
        row = self.connection.execute(
            _RECORD_SELECT + "tenant_id=%s AND project_id=%s AND update_id=%s",
            (tenant_id, project_id, update_id),
        ).fetchone()
        return None if row is None else _record_from_row(row)

    def save_update(self, update: StatusUpdate) -> StatusUpdate:
        update.validate()
        self.connection.execute(
            _insert_sql(
                "status_update_record",
                RECORD_COLUMNS,
                "%s",
                RECORD_COLUMNS[3:],
            ),
            _record_values(update),
        )
        return update

    def reviews(self, tenant_id: str, project_id: str, update_id: str) -> list[StatusReview]:
        rows = self.connection.execute(
            _REVIEW_SELECT
            + "tenant_id=%s AND project_id=%s AND update_id=%s ORDER BY acted_at, review_id",
            (tenant_id, project_id, update_id),
        ).fetchall()
        return [_review_from_row(row) for row in rows]

    def save_review(self, review: StatusReview) -> StatusReview:
        review.validate()
        self.connection.execute(
            _insert_sql("status_update_review", REVIEW_COLUMNS, "%s", ("detail_json",)),
            (
                review.tenant_id,
                review.project_id,
                _review_id(review),
                review.update_id,
                review.reviewer_id,
                review.action,
                review.acted_at,
                json.dumps(dict(review.detail), ensure_ascii=False, default=str),
                STATUS_UPDATE_CONTRACT_VERSION,
            ),
        )
        return review

    def discussions(self, tenant_id: str, project_id: str, update_id: str) -> list[DiscussionEntry]:
        rows = self.connection.execute(
            _DISCUSSION_SELECT
            + "tenant_id=%s AND project_id=%s AND update_id=%s ORDER BY posted_at, entry_id",
            (tenant_id, project_id, update_id),
        ).fetchall()
        return [_discussion_from_row(row) for row in rows]

    def save_discussion(self, entry: DiscussionEntry) -> DiscussionEntry:
        entry.validate()
        self.connection.execute(
            _insert_sql(
                "status_update_discussion",
                DISCUSSION_COLUMNS,
                "%s",
                ("author", "body", "posted_at"),
            ),
            (
                entry.tenant_id,
                entry.project_id,
                entry.update_id,
                entry.entry_id,
                entry.author,
                entry.body,
                entry.posted_at,
                STATUS_UPDATE_CONTRACT_VERSION,
            ),
        )
        return entry


__all__ = [
    "DISCUSSION_COLUMNS",
    "RECORD_COLUMNS",
    "REVIEW_COLUMNS",
    "STATUS_UPDATE_TABLES",
    "InMemoryStatusUpdateRegister",
    "PostgresStatusUpdateRegister",
    "SQLiteStatusUpdateRegister",
    "StatusUpdatePersistenceError",
]
