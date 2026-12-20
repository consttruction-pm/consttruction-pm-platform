"""Scenario (Reflection) persistence: source link, what-if runs, merge journal.

P6 v26 has no "scenario" object, only *reflection projects* (Help G57535-02,
pdf pages 281-284 of 647). The sheet's chapter "Creating and Using Reflections"
defines one: "A reflection is a copy of a project" (printed p.19, corpus 15355).
Two facts from that text drive this schema:

* A reflection "contains a link to the source project" and stays independently
  editable, so the link is stored once at creation and never rewritten. The
  reflection is itself a project, so its schedule data lives in the ordinary
  ``wbs_master``/``activity_master``/``relationship_master`` tables under its own
  ``project_id`` — this module deliberately stores no schedule copy.
* Merging "merge selected changes into the source project" is a revision-sensitive
  operation, so every difference report and every merge is recorded with the
  revisions it was computed against. That is what lets a stale comparison be
  refused instead of silently applied.

The tables here therefore hold only what the project store cannot express: the
source link (``scenario_reflection``), the immutable comparison results
(``scenario_run``) and the merge journal (``scenario_merge``).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, replace
from datetime import datetime
from hashlib import sha256
from typing import Any, Mapping, Protocol, Sequence

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION


SCENARIO_PERSISTENCE_VERSION = "scenario-persistence.v1"

SCENARIO_OPEN = "open"
SCENARIO_MERGED = "merged"
SCENARIO_STATUSES = frozenset({SCENARIO_OPEN, SCENARIO_MERGED})

RUN_DIFFERENCE = "difference"
RUN_MERGE = "merge"
RUN_STATUSES = frozenset({RUN_DIFFERENCE, RUN_MERGE})


class ScenarioPersistenceError(ValueError):
    """Raised when a scenario record is invalid or conflicts with storage."""


def _require_identifier(value: str, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ScenarioPersistenceError(code)
    return value.strip()


def _require_revision(value: int, code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ScenarioPersistenceError(code)
    if value > MAX_SAFE_REVISION:
        raise ScenarioPersistenceError(code)
    return value


def _require_timestamp(value: datetime, code: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ScenarioPersistenceError(code)
    return value


def canonical_json(payload: Mapping[str, Any]) -> str:
    """Deterministic JSON encoding so a stored run has a stable hash."""

    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def payload_digest(payload: Mapping[str, Any]) -> str:
    return sha256(canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ScenarioRecord:
    """The reflection-to-source link. Immutable except for ``status``.

    ``source_revision`` is the project revision the copy was taken at. Later
    comparisons re-read the source at its own current revision, so this value
    records the baseline of the reflection rather than an upper bound.
    """

    tenant_id: str
    project_id: str
    source_tenant_id: str
    source_project_id: str
    source_revision: int
    created_by: str
    created_at: datetime
    status: str = SCENARIO_OPEN
    merged_at: datetime | None = None
    merged_by: str | None = None

    def validate(self) -> None:
        for name in ("tenant_id", "project_id", "source_tenant_id", "source_project_id", "created_by"):
            _require_identifier(getattr(self, name), f"SCENARIO_INVALID_{name.upper()}")
        _require_revision(self.source_revision, "SCENARIO_INVALID_SOURCE_REVISION")
        _require_timestamp(self.created_at, "SCENARIO_INVALID_CREATED_AT")
        if self.status not in SCENARIO_STATUSES:
            raise ScenarioPersistenceError("SCENARIO_INVALID_STATUS")
        if self.status == SCENARIO_MERGED:
            if self.merged_at is None or not _optional_actor(self.merged_by):
                raise ScenarioPersistenceError("SCENARIO_INVALID_MERGE_STAMP")
            _require_timestamp(self.merged_at, "SCENARIO_INVALID_MERGED_AT")
        elif self.merged_at is not None or self.merged_by is not None:
            raise ScenarioPersistenceError("SCENARIO_INVALID_MERGE_STAMP")
        if (self.tenant_id, self.project_id) == (self.source_tenant_id, self.source_project_id):
            # A project cannot be its own reflection: merge would be a
            # self-copy and the difference report would be meaningless.
            raise ScenarioPersistenceError("SCENARIO_SELF_REFERENCE")

    def as_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "project_id": self.project_id,
            "source_tenant_id": self.source_tenant_id,
            "source_project_id": self.source_project_id,
            "source_revision": self.source_revision,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
            "status": self.status,
            "merged_at": None if self.merged_at is None else self.merged_at.isoformat(),
            "merged_by": self.merged_by,
        }


def _optional_actor(value: str | None) -> bool:
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class ScenarioRun:
    """One immutable comparison (or merge) outcome pinned to two revisions.

    ``base_revision`` is the source project revision and ``target_revision`` the
    reflection project revision the payload was computed from. Re-running a
    difference report at different revisions produces a new run instead of
    overwriting history, which is what lets a merge refuse a stale comparison
    (CMP-01, docs/architecture/PROJECT_COMPARISON_AND_VARIANCE_ANALYSIS.md).
    """

    run_id: str
    tenant_id: str
    scenario_project_id: str
    kind: str
    base_project_id: str
    base_revision: int
    target_revision: int
    created_by: str
    created_at: datetime
    payload: Mapping[str, Any]
    result_hash: str = ""

    def validate(self) -> None:
        _require_identifier(self.run_id, "SCENARIO_INVALID_RUN_ID")
        for name in ("tenant_id", "scenario_project_id", "base_project_id", "created_by"):
            _require_identifier(getattr(self, name), f"SCENARIO_INVALID_{name.upper()}")
        if self.kind not in RUN_STATUSES:
            raise ScenarioPersistenceError("SCENARIO_INVALID_RUN_KIND")
        _require_revision(self.base_revision, "SCENARIO_INVALID_BASE_REVISION")
        _require_revision(self.target_revision, "SCENARIO_INVALID_TARGET_REVISION")
        _require_timestamp(self.created_at, "SCENARIO_INVALID_CREATED_AT")
        if not isinstance(self.payload, Mapping):
            raise ScenarioPersistenceError("SCENARIO_INVALID_RUN_PAYLOAD")

    def computed_hash(self) -> str:
        return payload_digest(self.payload)

    def as_dict(self) -> dict[str, Any]:
        """Transport view of the run identity, without the payload body.

        The payload is served by :meth:`ScenarioRepository.get_run` instead, so
        listing runs stays cheap and ``result_hash`` remains what proves the
        stored payload has not been rewritten.
        """

        return {
            "run_id": self.run_id,
            "tenant_id": self.tenant_id,
            "scenario_project_id": self.scenario_project_id,
            "kind": self.kind,
            "base_project_id": self.base_project_id,
            "base_revision": self.base_revision,
            "target_revision": self.target_revision,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
            "result_hash": self.result_hash or self.computed_hash(),
        }


@dataclass(frozen=True)
class ScenarioMergeJournal:
    """Append-only record of what a merge attempt changed.

    ``outcome`` is ``applied`` or ``failed``. The journal keeps the per-record
    results so a partially applied merge carries the log the sheet promises on
    failure (p.25, corpus 15694-15695: "creating the prmReflectionMerge.log file"
    in the temporary directory), and so the source revision the merge was guarded
    against stays visible after the source moves on.
    """

    merge_id: str
    tenant_id: str
    scenario_project_id: str
    source_project_id: str
    source_revision_before: int
    source_revision_after: int | None
    reflection_revision: int
    actor_user_id: str
    recorded_at: datetime
    outcome: str
    run_id: str
    detail: Mapping[str, Any]

    def validate(self) -> None:
        _require_identifier(self.merge_id, "SCENARIO_INVALID_MERGE_ID")
        for name in ("tenant_id", "scenario_project_id", "source_project_id", "actor_user_id", "run_id"):
            _require_identifier(getattr(self, name), f"SCENARIO_INVALID_{name.upper()}")
        _require_revision(self.source_revision_before, "SCENARIO_INVALID_SOURCE_REVISION")
        _require_revision(self.reflection_revision, "SCENARIO_INVALID_TARGET_REVISION")
        if self.source_revision_after is not None:
            _require_revision(self.source_revision_after, "SCENARIO_INVALID_SOURCE_REVISION")
        _require_timestamp(self.recorded_at, "SCENARIO_INVALID_RECORDED_AT")
        if self.outcome not in {"applied", "failed"}:
            raise ScenarioPersistenceError("SCENARIO_INVALID_MERGE_OUTCOME")
        if not isinstance(self.detail, Mapping):
            raise ScenarioPersistenceError("SCENARIO_INVALID_MERGE_DETAIL")


_MERGE_COLUMNS = (
    "merge_id,tenant_id,scenario_project_id,source_project_id,"
    "source_revision_before,source_revision_after,reflection_revision,"
    "actor_user_id,recorded_at,outcome,run_id,detail_json"
)


class ScenarioRepository(Protocol):
    """Storage boundary for reflection links, runs and the merge journal."""

    def get(self, tenant_id: str, project_id: str) -> ScenarioRecord | None: ...

    def list_for_tenant(self, tenant_id: str) -> tuple[ScenarioRecord, ...]: ...

    def list_for_source(self, tenant_id: str, source_project_id: str) -> tuple[ScenarioRecord, ...]: ...

    def insert(self, record: ScenarioRecord) -> ScenarioRecord: ...

    def mark_merged(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        merged_at: datetime,
        expected_status: str = SCENARIO_OPEN,
    ) -> ScenarioRecord: ...

    def reopen(
        self,
        *,
        tenant_id: str,
        project_id: str,
        expected_status: str = SCENARIO_MERGED,
    ) -> ScenarioRecord: ...

    def get_run(self, tenant_id: str, run_id: str) -> ScenarioRun | None: ...

    def list_runs(
        self, tenant_id: str, scenario_project_id: str, *, kind: str | None = None
    ) -> tuple[ScenarioRun, ...]: ...

    def insert_run(self, run: ScenarioRun) -> ScenarioRun: ...

    def latest_run(self, tenant_id: str, scenario_project_id: str, *, kind: str) -> ScenarioRun | None: ...

    def insert_merge(self, merge: ScenarioMergeJournal) -> ScenarioMergeJournal: ...

    def list_merges(self, tenant_id: str, scenario_project_id: str) -> tuple[ScenarioMergeJournal, ...]: ...


def _same_run(existing: "ScenarioRun", stored: "ScenarioRun") -> bool:
    """Whether a re-insert describes the run that is already stored.

    A run's payload lives as Python structure in memory and as JSON in the row, so
    a tuple and the list it round-trips to are the same evidence. Plain dataclass
    equality would report an idempotent recomputation as an attempt to rewrite
    immutable results.
    """

    return replace(existing, payload=None) == replace(stored, payload=None) and (
        canonical_json(existing.payload) == canonical_json(stored.payload)
    )


class SQLiteScenarioRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        was_in_transaction = self.connection.in_transaction
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS scenario_reflection (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                source_tenant_id TEXT NOT NULL,
                source_project_id TEXT NOT NULL,
                source_revision INTEGER NOT NULL CHECK (source_revision >= 0),
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','merged')),
                merged_at TEXT,
                merged_by TEXT,
                PRIMARY KEY (tenant_id, project_id)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS ix_scenario_reflection_source
               ON scenario_reflection (tenant_id, source_project_id, project_id)"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS scenario_run (
                run_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                scenario_project_id TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('difference','merge')),
                base_project_id TEXT NOT NULL,
                base_revision INTEGER NOT NULL CHECK (base_revision >= 0),
                target_revision INTEGER NOT NULL CHECK (target_revision >= 0),
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                result_hash TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, run_id)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS ix_scenario_run_scenario
               ON scenario_run (tenant_id, scenario_project_id, kind, created_at, run_id)"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS scenario_merge (
                merge_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                scenario_project_id TEXT NOT NULL,
                source_project_id TEXT NOT NULL,
                source_revision_before INTEGER NOT NULL CHECK (source_revision_before >= 0),
                source_revision_after INTEGER,
                reflection_revision INTEGER NOT NULL CHECK (reflection_revision >= 0),
                actor_user_id TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                outcome TEXT NOT NULL CHECK (outcome IN ('applied','failed')),
                run_id TEXT NOT NULL,
                detail_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, merge_id)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS ix_scenario_merge_scenario
               ON scenario_merge (tenant_id, scenario_project_id, recorded_at, merge_id)"""
        )
        if not was_in_transaction:
            self.connection.commit()

    def _begin(self) -> bool:
        """Start a write transaction unless the caller already owns one.

        A merge applies many record writes under one transaction, so a scenario
        write must never commit or roll back a transaction it did not open.
        """

        owns = not self.connection.in_transaction
        if owns:
            self.connection.execute("BEGIN IMMEDIATE")
        return owns

    def _finish(self, owns: bool, *, ok: bool) -> None:
        if not owns:
            return
        if ok:
            self.connection.commit()
        elif self.connection.in_transaction:
            self.connection.rollback()

    def get(self, tenant_id: str, project_id: str) -> ScenarioRecord | None:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        project_id = _require_identifier(project_id, "SCENARIO_INVALID_PROJECT_ID")
        row = self.connection.execute(
            "SELECT source_tenant_id, source_project_id, source_revision, created_by,"
            " created_at, status, merged_at, merged_by"
            " FROM scenario_reflection WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return None
        return _record_from_row(tenant_id, project_id, row)

    def list_for_tenant(self, tenant_id: str) -> tuple[ScenarioRecord, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        rows = self.connection.execute(
            "SELECT project_id, source_tenant_id, source_project_id, source_revision,"
            " created_by, created_at, status, merged_at, merged_by"
            " FROM scenario_reflection WHERE tenant_id=? ORDER BY created_at, project_id",
            (tenant_id,),
        ).fetchall()
        return tuple(_record_from_row(tenant_id, str(row[0]), row[1:]) for row in rows)

    def list_for_source(self, tenant_id: str, source_project_id: str) -> tuple[ScenarioRecord, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        source_project_id = _require_identifier(
            source_project_id, "SCENARIO_INVALID_SOURCE_PROJECT_ID"
        )
        rows = self.connection.execute(
            "SELECT project_id, source_tenant_id, source_project_id, source_revision,"
            " created_by, created_at, status, merged_at, merged_by"
            " FROM scenario_reflection WHERE tenant_id=? AND source_project_id=?"
            " ORDER BY created_at, project_id",
            (tenant_id, source_project_id),
        ).fetchall()
        return tuple(_record_from_row(tenant_id, str(row[0]), row[1:]) for row in rows)

    def insert(self, record: ScenarioRecord) -> ScenarioRecord:
        record.validate()
        owns = self._begin()
        try:
            existing = self.get(record.tenant_id, record.project_id)
            if existing is not None:
                self._finish(owns, ok=True)
                if existing == record:
                    return existing
                raise ScenarioPersistenceError("SCENARIO_ALREADY_EXISTS")
            self.connection.execute(
                "INSERT INTO scenario_reflection (tenant_id, project_id, source_tenant_id,"
                " source_project_id, source_revision, created_by, created_at, status,"
                " merged_at, merged_by) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    record.tenant_id,
                    record.project_id,
                    record.source_tenant_id,
                    record.source_project_id,
                    record.source_revision,
                    record.created_by,
                    record.created_at.isoformat(),
                    record.status,
                    None if record.merged_at is None else record.merged_at.isoformat(),
                    record.merged_by,
                ),
            )
            stored = self.get(record.tenant_id, record.project_id)
            if stored is None or stored != record:
                raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
            self._finish(owns, ok=True)
            return stored
        except BaseException:
            self._finish(owns, ok=False)
            raise

    def mark_merged(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        merged_at: datetime,
        expected_status: str = SCENARIO_OPEN,
    ) -> ScenarioRecord:
        current = self.get(tenant_id, project_id)
        if current is None:
            raise ScenarioPersistenceError("SCENARIO_NOT_FOUND")
        _require_timestamp(merged_at, "SCENARIO_INVALID_MERGED_AT")
        if current.status != expected_status:
            raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
        updated = replace(
            current,
            status=SCENARIO_MERGED,
            merged_at=merged_at,
            merged_by=_require_identifier(actor_user_id, "SCENARIO_INVALID_CREATED_BY"),
        )
        updated.validate()
        owns = self._begin()
        try:
            cursor = self.connection.execute(
                "UPDATE scenario_reflection SET status='merged', merged_at=?, merged_by=?"
                " WHERE tenant_id=? AND project_id=? AND status=?",
                (
                    merged_at.isoformat(),
                    updated.merged_by,
                    current.tenant_id,
                    current.project_id,
                    expected_status,
                ),
            )
            if cursor.rowcount != 1:
                raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
            stored = self.get(current.tenant_id, current.project_id)
            if stored is None or stored != updated:
                raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
            self._finish(owns, ok=True)
            return stored
        except BaseException:
            self._finish(owns, ok=False)
            raise

    def reopen(
        self,
        *,
        tenant_id: str,
        project_id: str,
        expected_status: str = SCENARIO_MERGED,
    ) -> ScenarioRecord:
        """Return a merged link to ``open`` after a Replace-reflection refresh.

        Help's ``Replace reflection`` outcome brings the reflection back as an updated
        reflection of the source after the merge. CUBI has no project delete (DEC-003),
        so the same reflection project is refreshed in place and its link reopens; the
        merge journal keeps the applied record (DEC-021).
        """
        current = self.get(tenant_id, project_id)
        if current is None:
            raise ScenarioPersistenceError("SCENARIO_NOT_FOUND")
        if current.status != expected_status:
            raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
        updated = replace(current, status=SCENARIO_OPEN, merged_at=None, merged_by=None)
        updated.validate()
        owns = self._begin()
        try:
            cursor = self.connection.execute(
                "UPDATE scenario_reflection SET status='open', merged_at=NULL, merged_by=NULL"
                " WHERE tenant_id=? AND project_id=? AND status=?",
                (current.tenant_id, current.project_id, expected_status),
            )
            if cursor.rowcount != 1:
                raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
            stored = self.get(current.tenant_id, current.project_id)
            if stored is None or stored != updated:
                raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
            self._finish(owns, ok=True)
            return stored
        except BaseException:
            self._finish(owns, ok=False)
            raise

    def get_run(self, tenant_id: str, run_id: str) -> ScenarioRun | None:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        row = self.connection.execute(
            f"SELECT scenario_project_id, kind, base_project_id, base_revision,"
            f" target_revision, created_by, created_at, result_hash, payload_json"
            f" FROM scenario_run WHERE tenant_id=? AND run_id=?",
            (tenant_id, _require_identifier(run_id, "SCENARIO_INVALID_RUN_ID")),
        ).fetchone()
        if row is None:
            return None
        return _run_from_row(tenant_id, run_id, row)

    def list_runs(
        self, tenant_id: str, scenario_project_id: str, *, kind: str | None = None
    ) -> tuple[ScenarioRun, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        scenario_project_id = _require_identifier(
            scenario_project_id, "SCENARIO_INVALID_PROJECT_ID"
        )
        sql = (
            "SELECT run_id, scenario_project_id, kind, base_project_id, base_revision,"
            " target_revision, created_by, created_at, result_hash, payload_json"
            " FROM scenario_run WHERE tenant_id=? AND scenario_project_id=?"
        )
        params: list[object] = [tenant_id, scenario_project_id]
        if kind is not None:
            if kind not in RUN_STATUSES:
                raise ScenarioPersistenceError("SCENARIO_INVALID_RUN_KIND")
            sql += " AND kind=?"
            params.append(kind)
        sql += " ORDER BY created_at, run_id"
        rows = self.connection.execute(sql, tuple(params)).fetchall()
        return tuple(_run_from_row(tenant_id, str(row[0]), row[1:]) for row in rows)

    def latest_run(self, tenant_id: str, scenario_project_id: str, *, kind: str) -> ScenarioRun | None:
        runs = self.list_runs(tenant_id, scenario_project_id, kind=kind)
        return None if not runs else runs[-1]

    def insert_run(self, run: ScenarioRun) -> ScenarioRun:
        run.validate()
        digest = run.computed_hash()
        if run.result_hash and run.result_hash != digest:
            raise ScenarioPersistenceError("SCENARIO_RUN_HASH_MISMATCH")
        stored = replace(run, result_hash=digest)
        owns = self._begin()
        try:
            # The existence check must sit inside the write transaction. Two
            # connections recomputing the same comparison race the old
            # check-then-insert window: both saw no row, both INSERTed, and the
            # loser died on the primary key (surfaced downstream as
            # SCENARIO_RUN_WRITE_FAILED) instead of recognising its own run.
            # BEGIN IMMEDIATE serialises writers, so the loser now observes the
            # winner's committed row and the idempotency contract below holds.
            existing = self.get_run(stored.tenant_id, stored.run_id)
            if existing is not None:
                # Nothing was written on this path: close the write transaction
                # before handing the stored run back (or refusing). Returning
                # inside the open BEGIN IMMEDIATE leaked the transaction — the
                # caller kept the write lock for the rest of its lifetime and
                # every later write landed in a transaction nothing committed.
                self._finish(owns, ok=True)
                if _same_run(existing, stored):
                    return existing
                # A difference run is immutable evidence; a recomputation must be a
                # new run so an earlier comparison can still be replayed.
                raise ScenarioPersistenceError("SCENARIO_RUN_IMMUTABLE")
            self.connection.execute(
                "INSERT INTO scenario_run (run_id, tenant_id, scenario_project_id, kind,"
                " base_project_id, base_revision, target_revision, created_by, created_at,"
                " result_hash, payload_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    stored.run_id,
                    stored.tenant_id,
                    stored.scenario_project_id,
                    stored.kind,
                    stored.base_project_id,
                    stored.base_revision,
                    stored.target_revision,
                    stored.created_by,
                    stored.created_at.isoformat(),
                    stored.result_hash,
                    canonical_json(stored.payload),
                ),
            )
            readback = self.get_run(stored.tenant_id, stored.run_id)
            if readback is None or readback.result_hash != stored.result_hash:
                raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
            self._finish(owns, ok=True)
            return readback
        except sqlite3.IntegrityError as exc:
            # Belt-and-braces for a caller whose outer transaction is not an
            # IMMEDIATE write lock: classify exactly like the pre-check above
            # instead of surfacing a raw constraint failure.
            self._finish(owns, ok=False)
            existing = self.get_run(stored.tenant_id, stored.run_id)
            if existing is not None and _same_run(existing, stored):
                return existing
            if existing is not None:
                raise ScenarioPersistenceError("SCENARIO_RUN_IMMUTABLE") from exc
            raise
        except BaseException:
            self._finish(owns, ok=False)
            raise

    def insert_merge(self, merge: ScenarioMergeJournal) -> ScenarioMergeJournal:
        merge.validate()
        existing = self.connection.execute(
            f"SELECT detail_json, outcome FROM scenario_merge WHERE tenant_id=? AND merge_id=?",
            (merge.tenant_id, merge.merge_id),
        ).fetchone()
        if existing is not None:
            if str(existing[0]) == canonical_json(merge.detail) and str(existing[1]) == merge.outcome:
                return merge
            raise ScenarioPersistenceError("SCENARIO_MERGE_IMMUTABLE")
        owns = self._begin()
        try:
            self.connection.execute(
                "INSERT INTO scenario_merge (merge_id, tenant_id, scenario_project_id,"
                " source_project_id, source_revision_before, source_revision_after,"
                " reflection_revision, actor_user_id, recorded_at, outcome, run_id, detail_json)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    merge.merge_id,
                    merge.tenant_id,
                    merge.scenario_project_id,
                    merge.source_project_id,
                    merge.source_revision_before,
                    merge.source_revision_after,
                    merge.reflection_revision,
                    merge.actor_user_id,
                    merge.recorded_at.isoformat(),
                    merge.outcome,
                    merge.run_id,
                    canonical_json(merge.detail),
                ),
            )
            readback = self.connection.execute(
                f"SELECT outcome FROM scenario_merge WHERE tenant_id=? AND merge_id=?",
                (merge.tenant_id, merge.merge_id),
            ).fetchone()
            if readback is None or str(readback[0]) != merge.outcome:
                raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
            self._finish(owns, ok=True)
            return merge
        except BaseException:
            self._finish(owns, ok=False)
            raise

    def list_merges(self, tenant_id: str, scenario_project_id: str) -> tuple[ScenarioMergeJournal, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        scenario_project_id = _require_identifier(
            scenario_project_id, "SCENARIO_INVALID_PROJECT_ID"
        )
        rows = self.connection.execute(
            f"SELECT {_MERGE_COLUMNS} FROM scenario_merge"
            " WHERE tenant_id=? AND scenario_project_id=? ORDER BY recorded_at, merge_id",
            (tenant_id, scenario_project_id),
        ).fetchall()
        return tuple(_merge_from_row(row) for row in rows)


class PostgresScenarioRepository:
    """PostgreSQL adapter for the same scenario contract.

    The caller owns PostgreSQL transactions; this adapter only commits nothing.
    """

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS scenario_reflection (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                source_tenant_id TEXT NOT NULL,
                source_project_id TEXT NOT NULL,
                source_revision BIGINT NOT NULL CHECK (source_revision >= 0),
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','merged')),
                merged_at TEXT,
                merged_by TEXT,
                PRIMARY KEY (tenant_id, project_id)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS ix_scenario_reflection_source
               ON scenario_reflection (tenant_id, source_project_id, project_id)"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS scenario_run (
                run_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                scenario_project_id TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('difference','merge')),
                base_project_id TEXT NOT NULL,
                base_revision BIGINT NOT NULL CHECK (base_revision >= 0),
                target_revision BIGINT NOT NULL CHECK (target_revision >= 0),
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                result_hash TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, run_id)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS ix_scenario_run_scenario
               ON scenario_run (tenant_id, scenario_project_id, kind, created_at, run_id)"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS scenario_merge (
                merge_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                scenario_project_id TEXT NOT NULL,
                source_project_id TEXT NOT NULL,
                source_revision_before BIGINT NOT NULL CHECK (source_revision_before >= 0),
                source_revision_after BIGINT,
                reflection_revision BIGINT NOT NULL CHECK (reflection_revision >= 0),
                actor_user_id TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                outcome TEXT NOT NULL CHECK (outcome IN ('applied','failed')),
                run_id TEXT NOT NULL,
                detail_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, merge_id)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS ix_scenario_merge_scenario
               ON scenario_merge (tenant_id, scenario_project_id, recorded_at, merge_id)"""
        )

    def get(self, tenant_id: str, project_id: str) -> ScenarioRecord | None:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        project_id = _require_identifier(project_id, "SCENARIO_INVALID_PROJECT_ID")
        row = self.connection.execute(
            "SELECT source_tenant_id, source_project_id, source_revision, created_by,"
            " created_at, status, merged_at, merged_by"
            " FROM scenario_reflection WHERE tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return None
        return _record_from_row(tenant_id, project_id, row)

    def list_for_tenant(self, tenant_id: str) -> tuple[ScenarioRecord, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        rows = self.connection.execute(
            "SELECT project_id, source_tenant_id, source_project_id, source_revision,"
            " created_by, created_at, status, merged_at, merged_by"
            " FROM scenario_reflection WHERE tenant_id=%s ORDER BY created_at, project_id",
            (tenant_id,),
        ).fetchall()
        return tuple(_record_from_row(tenant_id, str(row[0]), row[1:]) for row in rows)

    def list_for_source(self, tenant_id: str, source_project_id: str) -> tuple[ScenarioRecord, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        source_project_id = _require_identifier(
            source_project_id, "SCENARIO_INVALID_SOURCE_PROJECT_ID"
        )
        rows = self.connection.execute(
            "SELECT project_id, source_tenant_id, source_project_id, source_revision,"
            " created_by, created_at, status, merged_at, merged_by"
            " FROM scenario_reflection WHERE tenant_id=%s AND source_project_id=%s"
            " ORDER BY created_at, project_id",
            (tenant_id, source_project_id),
        ).fetchall()
        return tuple(_record_from_row(tenant_id, str(row[0]), row[1:]) for row in rows)

    def insert(self, record: ScenarioRecord) -> ScenarioRecord:
        record.validate()
        existing = self.get(record.tenant_id, record.project_id)
        if existing is not None:
            if existing == record:
                return existing
            raise ScenarioPersistenceError("SCENARIO_ALREADY_EXISTS")
        self.connection.execute(
            "INSERT INTO scenario_reflection (tenant_id, project_id, source_tenant_id,"
            " source_project_id, source_revision, created_by, created_at, status,"
            " merged_at, merged_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                record.tenant_id,
                record.project_id,
                record.source_tenant_id,
                record.source_project_id,
                record.source_revision,
                record.created_by,
                record.created_at.isoformat(),
                record.status,
                None if record.merged_at is None else record.merged_at.isoformat(),
                record.merged_by,
            ),
        )
        stored = self.get(record.tenant_id, record.project_id)
        if stored is None or stored != record:
            raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
        return stored

    def mark_merged(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        merged_at: datetime,
        expected_status: str = SCENARIO_OPEN,
    ) -> ScenarioRecord:
        current = self.get(tenant_id, project_id)
        if current is None:
            raise ScenarioPersistenceError("SCENARIO_NOT_FOUND")
        _require_timestamp(merged_at, "SCENARIO_INVALID_MERGED_AT")
        if current.status != expected_status:
            raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
        updated = replace(
            current,
            status=SCENARIO_MERGED,
            merged_at=merged_at,
            merged_by=_require_identifier(actor_user_id, "SCENARIO_INVALID_CREATED_BY"),
        )
        updated.validate()
        cursor = self.connection.execute(
            "UPDATE scenario_reflection SET status='merged', merged_at=%s, merged_by=%s"
            " WHERE tenant_id=%s AND project_id=%s AND status=%s",
            (
                merged_at.isoformat(),
                updated.merged_by,
                current.tenant_id,
                current.project_id,
                expected_status,
            ),
        )
        if cursor.rowcount != 1:
            raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
        stored = self.get(current.tenant_id, current.project_id)
        if stored is None or stored != updated:
            raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
        return stored

    def reopen(
        self,
        *,
        tenant_id: str,
        project_id: str,
        expected_status: str = SCENARIO_MERGED,
    ) -> ScenarioRecord:
        """Return a merged link to ``open``; see the SQLite implementation (DEC-021)."""
        current = self.get(tenant_id, project_id)
        if current is None:
            raise ScenarioPersistenceError("SCENARIO_NOT_FOUND")
        if current.status != expected_status:
            raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
        updated = replace(current, status=SCENARIO_OPEN, merged_at=None, merged_by=None)
        updated.validate()
        cursor = self.connection.execute(
            "UPDATE scenario_reflection SET status='open', merged_at=NULL, merged_by=NULL"
            " WHERE tenant_id=%s AND project_id=%s AND status=%s",
            (current.tenant_id, current.project_id, expected_status),
        )
        if cursor.rowcount != 1:
            raise ScenarioPersistenceError("SCENARIO_STATE_CONFLICT")
        stored = self.get(current.tenant_id, current.project_id)
        if stored is None or stored != updated:
            raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
        return stored

    def get_run(self, tenant_id: str, run_id: str) -> ScenarioRun | None:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        row = self.connection.execute(
            "SELECT scenario_project_id, kind, base_project_id, base_revision,"
            " target_revision, created_by, created_at, result_hash, payload_json"
            " FROM scenario_run WHERE tenant_id=%s AND run_id=%s",
            (tenant_id, _require_identifier(run_id, "SCENARIO_INVALID_RUN_ID")),
        ).fetchone()
        if row is None:
            return None
        return _run_from_row(tenant_id, run_id, row)

    def list_runs(
        self, tenant_id: str, scenario_project_id: str, *, kind: str | None = None
    ) -> tuple[ScenarioRun, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        scenario_project_id = _require_identifier(
            scenario_project_id, "SCENARIO_INVALID_PROJECT_ID"
        )
        sql = (
            "SELECT run_id, scenario_project_id, kind, base_project_id, base_revision,"
            " target_revision, created_by, created_at, result_hash, payload_json"
            " FROM scenario_run WHERE tenant_id=%s AND scenario_project_id=%s"
        )
        params: list[object] = [tenant_id, scenario_project_id]
        if kind is not None:
            if kind not in RUN_STATUSES:
                raise ScenarioPersistenceError("SCENARIO_INVALID_RUN_KIND")
            sql += " AND kind=%s"
            params.append(kind)
        sql += " ORDER BY created_at, run_id"
        rows = self.connection.execute(sql, tuple(params)).fetchall()
        return tuple(_run_from_row(tenant_id, str(row[0]), row[1:]) for row in rows)

    def latest_run(self, tenant_id: str, scenario_project_id: str, *, kind: str) -> ScenarioRun | None:
        runs = self.list_runs(tenant_id, scenario_project_id, kind=kind)
        return None if not runs else runs[-1]

    def insert_run(self, run: ScenarioRun) -> ScenarioRun:
        run.validate()
        digest = run.computed_hash()
        if run.result_hash and run.result_hash != digest:
            raise ScenarioPersistenceError("SCENARIO_RUN_HASH_MISMATCH")
        stored = replace(run, result_hash=digest)
        existing = self.get_run(stored.tenant_id, stored.run_id)
        if existing is not None:
            if _same_run(existing, stored):
                return existing
            raise ScenarioPersistenceError("SCENARIO_RUN_IMMUTABLE")
        # A concurrent identical recomputation can still win the primary key
        # between the pre-check and the INSERT. Under the adapter contract the
        # caller owns the surrounding transaction, so guard the INSERT with a
        # savepoint: without it the unique violation would abort the caller's
        # whole transaction. On conflict, classify exactly like the pre-check —
        # identical content is an idempotent replay, anything else is immutable
        # evidence that must not be rewritten.
        self.connection.execute("SAVEPOINT scenario_run_insert")
        try:
            self.connection.execute(
                "INSERT INTO scenario_run (run_id, tenant_id, scenario_project_id, kind,"
                " base_project_id, base_revision, target_revision, created_by, created_at,"
                " result_hash, payload_json) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    stored.run_id,
                    stored.tenant_id,
                    stored.scenario_project_id,
                    stored.kind,
                    stored.base_project_id,
                    stored.base_revision,
                    stored.target_revision,
                    stored.created_by,
                    stored.created_at.isoformat(),
                    stored.result_hash,
                    canonical_json(stored.payload),
                ),
            )
        except Exception as exc:
            self.connection.execute("ROLLBACK TO SAVEPOINT scenario_run_insert")
            self.connection.execute("RELEASE SAVEPOINT scenario_run_insert")
            if type(exc).__name__ != "UniqueViolation":
                raise
            existing = self.get_run(stored.tenant_id, stored.run_id)
            if existing is not None and _same_run(existing, stored):
                return existing
            raise ScenarioPersistenceError("SCENARIO_RUN_IMMUTABLE") from exc
        self.connection.execute("RELEASE SAVEPOINT scenario_run_insert")
        readback = self.get_run(stored.tenant_id, stored.run_id)
        if readback is None or readback.result_hash != stored.result_hash:
            raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
        return readback

    def insert_merge(self, merge: ScenarioMergeJournal) -> ScenarioMergeJournal:
        merge.validate()
        existing = self.connection.execute(
            "SELECT detail_json, outcome FROM scenario_merge WHERE tenant_id=%s AND merge_id=%s",
            (merge.tenant_id, merge.merge_id),
        ).fetchone()
        if existing is not None:
            if str(existing[0]) == canonical_json(merge.detail) and str(existing[1]) == merge.outcome:
                return merge
            raise ScenarioPersistenceError("SCENARIO_MERGE_IMMUTABLE")
        self.connection.execute(
            "INSERT INTO scenario_merge (merge_id, tenant_id, scenario_project_id,"
            " source_project_id, source_revision_before, source_revision_after,"
            " reflection_revision, actor_user_id, recorded_at, outcome, run_id, detail_json)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                merge.merge_id,
                merge.tenant_id,
                merge.scenario_project_id,
                merge.source_project_id,
                merge.source_revision_before,
                merge.source_revision_after,
                merge.reflection_revision,
                merge.actor_user_id,
                merge.recorded_at.isoformat(),
                merge.outcome,
                merge.run_id,
                canonical_json(merge.detail),
            ),
        )
        readback = self.connection.execute(
            "SELECT outcome FROM scenario_merge WHERE tenant_id=%s AND merge_id=%s",
            (merge.tenant_id, merge.merge_id),
        ).fetchone()
        if readback is None or str(readback[0]) != merge.outcome:
            raise ScenarioPersistenceError("SCENARIO_READBACK_MISMATCH")
        return merge

    def list_merges(self, tenant_id: str, scenario_project_id: str) -> tuple[ScenarioMergeJournal, ...]:
        tenant_id = _require_identifier(tenant_id, "SCENARIO_INVALID_TENANT_ID")
        scenario_project_id = _require_identifier(
            scenario_project_id, "SCENARIO_INVALID_PROJECT_ID"
        )
        rows = self.connection.execute(
            f"SELECT {_MERGE_COLUMNS} FROM scenario_merge"
            " WHERE tenant_id=%s AND scenario_project_id=%s ORDER BY recorded_at, merge_id",
            (tenant_id, scenario_project_id),
        ).fetchall()
        return tuple(_merge_from_row(row) for row in rows)


def _decode_timestamp(value: object, code: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise ScenarioPersistenceError(code) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ScenarioPersistenceError(code)
    return parsed


def _decode_payload(value: object, code: str) -> dict[str, Any]:
    try:
        parsed = json.loads(str(value))
    except (TypeError, ValueError) as exc:
        raise ScenarioPersistenceError(code) from exc
    if not isinstance(parsed, dict):
        raise ScenarioPersistenceError(code)
    return parsed


def _record_from_row(tenant_id: str, project_id: str, row: Sequence[object]) -> ScenarioRecord:
    try:
        record = ScenarioRecord(
            tenant_id=tenant_id,
            project_id=project_id,
            source_tenant_id=str(row[0]),
            source_project_id=str(row[1]),
            source_revision=int(row[2]),
            created_by=str(row[3]),
            created_at=_decode_timestamp(row[4], "SCENARIO_INVALID_CREATED_AT"),
            status=str(row[5] or SCENARIO_OPEN),
            merged_at=(
                None if row[6] is None else _decode_timestamp(row[6], "SCENARIO_INVALID_MERGED_AT")
            ),
            merged_by=None if row[7] is None else str(row[7]),
        )
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise ScenarioPersistenceError("SCENARIO_INVALID_STORED_RECORD") from exc
    record.validate()
    return record


def _run_from_row(tenant_id: str, run_id: str, row: Sequence[object]) -> ScenarioRun:
    try:
        run = ScenarioRun(
            run_id=run_id,
            tenant_id=tenant_id,
            scenario_project_id=str(row[0]),
            kind=str(row[1]),
            base_project_id=str(row[2]),
            base_revision=int(row[3]),
            target_revision=int(row[4]),
            created_by=str(row[5]),
            created_at=_decode_timestamp(row[6], "SCENARIO_INVALID_CREATED_AT"),
            payload=_decode_payload(row[8], "SCENARIO_INVALID_STORED_RUN_PAYLOAD"),
            result_hash=str(row[7]),
        )
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise ScenarioPersistenceError("SCENARIO_INVALID_STORED_RUN") from exc
    run.validate()
    if run.result_hash != run.computed_hash():
        raise ScenarioPersistenceError("SCENARIO_RUN_HASH_MISMATCH")
    return run


def _merge_from_row(row: Sequence[object]) -> ScenarioMergeJournal:
    try:
        merge = ScenarioMergeJournal(
            merge_id=str(row[0]),
            tenant_id=str(row[1]),
            scenario_project_id=str(row[2]),
            source_project_id=str(row[3]),
            source_revision_before=int(row[4]),
            source_revision_after=None if row[5] is None else int(row[5]),
            reflection_revision=int(row[6]),
            actor_user_id=str(row[7]),
            recorded_at=_decode_timestamp(row[8], "SCENARIO_INVALID_RECORDED_AT"),
            outcome=str(row[9]),
            run_id=str(row[10]),
            detail=_decode_payload(row[11], "SCENARIO_INVALID_STORED_MERGE_DETAIL"),
        )
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise ScenarioPersistenceError("SCENARIO_INVALID_STORED_MERGE") from exc
    merge.validate()
    return merge


def scenario_scope(record: ScenarioRecord, revision: int) -> BackendScope:
    """Scope of the reflection's own schedule data."""
    return BackendScope(record.tenant_id, record.project_id, revision)


__all__ = [
    "RUN_DIFFERENCE",
    "RUN_MERGE",
    "RUN_STATUSES",
    "SCENARIO_MERGED",
    "SCENARIO_OPEN",
    "SCENARIO_PERSISTENCE_VERSION",
    "SCENARIO_STATUSES",
    "PostgresScenarioRepository",
    "ScenarioMergeJournal",
    "ScenarioPersistenceError",
    "ScenarioRecord",
    "ScenarioRepository",
    "ScenarioRun",
    "SQLiteScenarioRepository",
    "canonical_json",
    "payload_digest",
    "scenario_scope",
]
